"""Docker-backed Python execution bound to exactly one agent workspace.

The sandbox runs the Docker CLI with a fixed argument list (never a shell) and
feeds Python source through stdin. It is one layer of defence, not a proof of
complete protection: the container shares the host kernel and the Docker daemon
remains a privileged host service. Do not run untrusted code without an
independent threat model.
"""

from __future__ import annotations

import os
import re
import selectors
import subprocess
import time
import uuid
from dataclasses import dataclass

from nlp_agents.limits import valid_positive_float
from nlp_agents.workspace import Workspace

DEFAULT_DOCKER_IMAGE = "python:3.12-slim"
DEFAULT_TIMEOUT_SECONDS = 10.0
DEFAULT_MAX_CODE_BYTES = 64 * 1024
DEFAULT_MAX_OUTPUT_BYTES = 16 * 1024
DEFAULT_MEMORY = "128m"
DEFAULT_CPUS = 0.5
DEFAULT_PIDS_LIMIT = 64
DEFAULT_CLEANUP_TIMEOUT_SECONDS = 10.0
TRUNCATION_MARKER = "\n[output truncated by sandbox]\n"
_MISSING_IMAGE_MARKERS = (
    "unable to find image",
    "no such image",
    "manifest unknown",
    "pull access denied",
)
_IMAGE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,254}\Z")
_MEMORY_RE = re.compile(r"[1-9][0-9]*[bkmgBKMG]?\Z")
_CONTAINER_NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
_SOCKET_PATH = "/var/run/docker.sock"


class SandboxError(ValueError):
    """A rejected sandbox configuration or execution failure with a stable code."""

    def __init__(self, message: str, code: str = "sandbox_error"):
        super().__init__(message)
        self.code = code


@dataclass
class _ProcessOutcome:
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    stdout_truncated: bool
    stderr_truncated: bool


def validate_image(image: str) -> str:
    """Validate a Docker image reference without ever invoking a shell or pulling."""
    if not isinstance(image, str) or not _IMAGE_RE.fullmatch(image):
        raise SandboxError(
            "Docker image must be a non-empty image reference without whitespace",
            code="invalid_image",
        )
    return image


def docker_pull_command(image: str, docker: str = "docker") -> list[str]:
    """Return the explicit, separate image-setup command (never run implicitly)."""
    validate_image(image)
    _validate_executable(docker)
    return [docker, "pull", image]


def _validate_executable(docker: str) -> str:
    if (
        not isinstance(docker, str)
        or not docker
        or docker.startswith("-")
        or "\x00" in docker
        or "\n" in docker
    ):
        raise SandboxError("Docker executable is invalid", code="invalid_docker_cli")
    return docker


def _positive_float(name: str, value: object) -> float:
    if not valid_positive_float(value):
        raise SandboxError(f"{name} must be a positive number", code="invalid_config")
    return float(value)


def _positive_int(name: str, value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise SandboxError(f"{name} must be a positive integer", code="invalid_config")
    return value


def _validated_memory(value: str) -> str:
    if not isinstance(value, str) or not _MEMORY_RE.fullmatch(value):
        raise SandboxError("memory limit must look like 128m, 512m or 1g", code="invalid_config")
    return value


def _container_user() -> str:
    getuid = getattr(os, "getuid", None)
    getgid = getattr(os, "getgid", None)
    uid = getuid() if callable(getuid) else 65534
    gid = getgid() if callable(getgid) else 65534
    if uid == 0:
        # Never turn the container into an additional root context.
        return "65534:65534"
    return f"{uid}:{gid}"


def _append_bounded(buffer: bytearray, chunk: bytes, limit: int) -> bool:
    """Append at most ``limit`` bytes; return True once additional data was dropped."""
    remaining = limit - len(buffer)
    if remaining <= 0:
        return True
    buffer.extend(chunk[:remaining])
    return len(chunk) > remaining


def _decoded(buffer: bytearray, truncated: bool) -> str:
    text = bytes(buffer).decode("utf-8", errors="replace")
    if truncated:
        return f"{text}{TRUNCATION_MARKER}"
    return text


class DockerSandbox:
    """Run Python source inside a deliberately constrained Docker container.

    All execution is bound to ``workspace.agent_dir``, mounted at ``/workspace``.
    No other host path is mounted and no host environment variable is forwarded.
    """

    def __init__(
        self,
        workspace: Workspace,
        *,
        image: str = DEFAULT_DOCKER_IMAGE,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        max_code_bytes: int = DEFAULT_MAX_CODE_BYTES,
        max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
        memory: str = DEFAULT_MEMORY,
        cpus: float = DEFAULT_CPUS,
        pids_limit: int = DEFAULT_PIDS_LIMIT,
        docker: str = "docker",
        read_only_workspace: bool = False,
    ):
        if not isinstance(workspace, Workspace):
            raise SandboxError("A Workspace is required", code="invalid_workspace")
        if not isinstance(read_only_workspace, bool):
            raise SandboxError("read_only_workspace must be a boolean", code="invalid_config")
        self.workspace = workspace
        self.image = validate_image(image)
        self.timeout = _positive_float("timeout", timeout)
        self.max_code_bytes = _positive_int("max_code_bytes", max_code_bytes)
        self.max_output_bytes = _positive_int("max_output_bytes", max_output_bytes)
        self.memory = _validated_memory(memory)
        self.cpus = _positive_float("cpus", cpus)
        if self.cpus > 64:
            raise SandboxError("cpus limit is unreasonably large", code="invalid_config")
        self.pids_limit = _positive_int("pids_limit", pids_limit)
        self.docker = _validate_executable(docker)
        self.read_only_workspace = read_only_workspace

    def setup_command(self) -> list[str]:
        return docker_pull_command(self.image, self.docker)

    def _validated_mount_source(self) -> str:
        """Re-resolve the agent directory immediately before constructing the mount."""
        workspace = self.workspace
        expected = workspace.root / workspace.agent_id
        try:
            if expected.is_symlink():
                raise SandboxError(
                    "Agent workspace directory is a symlink; refusing to mount it",
                    code="path_escape",
                )
            if not expected.is_dir():
                raise SandboxError("Agent workspace directory is missing", code="workspace_missing")
            resolved = expected.resolve(strict=True)
        except OSError as exc:
            raise SandboxError(
                "Agent workspace cannot be resolved", code="workspace_missing"
            ) from exc

        if resolved != workspace.agent_dir:
            raise SandboxError(
                "Agent workspace path changed after it was created", code="path_escape"
            )
        if not resolved.is_relative_to(workspace.root) or resolved == workspace.root:
            raise SandboxError("Agent workspace escapes the workspace root", code="path_escape")
        if workspace.agent_dir.is_symlink():
            raise SandboxError("Agent workspace must not be a symlink", code="path_escape")

        source = str(resolved)
        if "," in source or "\n" in source or "\x00" in source:
            raise SandboxError(
                "Workspace path contains characters unsupported by Docker mounts",
                code="invalid_mount",
            )
        if source == _SOCKET_PATH or source.endswith("/docker.sock"):
            raise SandboxError("Refusing to mount a Docker socket", code="invalid_mount")
        return source

    def build_command(self, container_name: str) -> list[str]:
        """Build the exact Docker CLI argument list. Python code is never an argv item."""
        if not isinstance(container_name, str) or not _CONTAINER_NAME_RE.fullmatch(container_name):
            raise SandboxError("Invalid generated container name", code="invalid_container_name")
        source = self._validated_mount_source()
        mount = f"type=bind,source={source},target=/workspace"
        if self.read_only_workspace:
            mount = f"{mount},readonly"
        return [
            self.docker,
            "run",
            "--rm",
            "--interactive",
            "--pull=never",
            "--name",
            container_name,
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--user",
            _container_user(),
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=16m",
            "--memory",
            self.memory,
            "--memory-swap",
            self.memory,
            "--cpus",
            str(self.cpus),
            "--pids-limit",
            str(self.pids_limit),
            "--mount",
            mount,
            "--workdir",
            "/workspace",
            "--env",
            "HOME=/tmp",
            "--env",
            "PYTHONUNBUFFERED=1",
            "--entrypoint",
            "python",
            self.image,
            "-",
        ]

    @staticmethod
    def _new_container_name() -> str:
        return f"nlp-sandbox-{uuid.uuid4().hex[:20]}"

    def _validate_code(self, code: str) -> bytes:
        if not isinstance(code, str):
            raise SandboxError("code must be a string", code="invalid_code")
        try:
            encoded = code.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise SandboxError("code is not valid UTF-8", code="invalid_code") from exc
        if len(encoded) > self.max_code_bytes:
            raise SandboxError(f"code exceeds {self.max_code_bytes} bytes", code="code_too_large")
        return encoded

    def _cleanup_container(self, container_name: str) -> bool:
        """Force-remove a timed-out container by its unique generated name."""
        command = [self.docker, "rm", "--force", container_name]
        try:
            completed = subprocess.run(
                command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=DEFAULT_CLEANUP_TIMEOUT_SECONDS,
                check=False,
                shell=False,
            )
        except (OSError, subprocess.SubprocessError):
            return False
        combined = f"{completed.stdout or ''}\n{completed.stderr or ''}"
        return completed.returncode == 0 or "No such container" in combined

    def _run_process(
        self,
        command: list[str],
        stdin_bytes: bytes,
        timeout: float,
        max_output_bytes: int,
    ) -> _ProcessOutcome:
        """Run a process while draining bounded stdout/stderr concurrently with stdin."""
        process = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            close_fds=True,
            start_new_session=True,
            shell=False,
        )
        if process.stdin is None or process.stdout is None or process.stderr is None:
            process.kill()
            raise SandboxError("Failed to create sandbox process pipes", code="docker_error")

        selector = selectors.DefaultSelector()
        stdout_buffer = bytearray()
        stderr_buffer = bytearray()
        stdout_truncated = False
        stderr_truncated = False
        timed_out = False
        stdin_view = memoryview(stdin_bytes)
        stdin_offset = 0
        exit_code: int | None = None

        def close_stream(stream) -> None:
            try:
                selector.unregister(stream)
            except (KeyError, ValueError):
                pass
            try:
                stream.close()
            except OSError:
                pass

        try:
            for stream in (process.stdin, process.stdout, process.stderr):
                os.set_blocking(stream.fileno(), False)
            selector.register(process.stdout, selectors.EVENT_READ)
            selector.register(process.stderr, selectors.EVENT_READ)
            if stdin_view:
                selector.register(process.stdin, selectors.EVENT_WRITE)
            else:
                close_stream(process.stdin)

            deadline = time.monotonic() + timeout
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    timed_out = True
                    break
                ready = selector.select(min(remaining, 0.1))
                for key, _ in ready:
                    stream = key.fileobj
                    if stream is process.stdin:
                        if stdin_offset >= len(stdin_view):
                            close_stream(stream)
                            continue
                        try:
                            written = os.write(
                                stream.fileno(),
                                stdin_view[stdin_offset : stdin_offset + 65536],
                            )
                        except BlockingIOError:
                            continue
                        except (BrokenPipeError, OSError):
                            close_stream(stream)
                            continue
                        stdin_offset += written
                        if stdin_offset >= len(stdin_view):
                            close_stream(stream)
                    elif stream is process.stdout:
                        try:
                            chunk = os.read(stream.fileno(), 65536)
                        except BlockingIOError:
                            continue
                        except OSError:
                            close_stream(stream)
                            continue
                        if not chunk:
                            close_stream(stream)
                        else:
                            if _append_bounded(stdout_buffer, chunk, max_output_bytes):
                                stdout_truncated = True
                    elif stream is process.stderr:
                        try:
                            chunk = os.read(stream.fileno(), 65536)
                        except BlockingIOError:
                            continue
                        except OSError:
                            close_stream(stream)
                            continue
                        if not chunk:
                            close_stream(stream)
                        else:
                            if _append_bounded(stderr_buffer, chunk, max_output_bytes):
                                stderr_truncated = True

            if timed_out:
                try:
                    process.kill()
                except OSError:
                    pass
                try:
                    exit_code = process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    exit_code = None
            else:
                remaining = max(0.1, deadline - time.monotonic())
                try:
                    exit_code = process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    try:
                        process.kill()
                    except OSError:
                        pass
                    try:
                        exit_code = process.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        exit_code = None
        finally:
            for stream in (process.stdin, process.stdout, process.stderr):
                try:
                    if stream is not None and not stream.closed:
                        stream.close()
                except OSError:
                    pass
            selector.close()
            if process.poll() is None:
                try:
                    process.kill()
                    process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    pass

        return _ProcessOutcome(
            exit_code=exit_code,
            stdout=_decoded(stdout_buffer, stdout_truncated),
            stderr=_decoded(stderr_buffer, stderr_truncated),
            timed_out=timed_out,
            stdout_truncated=stdout_truncated,
            stderr_truncated=stderr_truncated,
        )

    def run(self, code: str) -> dict:
        """Execute Python source supplied as a string via stdin.

        Returns a structured result with exit code, bounded output, timeout and
        truncation flags, and duration. Configuration/workspace errors raise
        ``SandboxError``; a missing cached image is returned as a structured
        ``image_unavailable`` result with an actionable pull command.
        """
        stdin_bytes = self._validate_code(code)
        container_name = self._new_container_name()
        command = self.build_command(container_name)
        started = time.perf_counter()
        try:
            outcome = self._run_process(
                command,
                stdin_bytes,
                self.timeout,
                self.max_output_bytes,
            )
        except FileNotFoundError as exc:
            raise SandboxError(
                f"Docker CLI not found ({self.docker!r}); install Docker or configure "
                "the sandbox Docker executable",
                code="docker_unavailable",
            ) from exc
        except OSError as exc:
            self._cleanup_container(container_name)
            raise SandboxError(
                "Docker execution failed before completion", code="docker_error"
            ) from exc

        cleanup_ok: bool | None = None
        if outcome.timed_out:
            cleanup_ok = self._cleanup_container(container_name)

        duration = time.perf_counter() - started
        result = {
            "image": self.image,
            "container_name": container_name,
            "read_only_workspace": self.read_only_workspace,
            "exit_code": outcome.exit_code,
            "stdout": outcome.stdout,
            "stderr": outcome.stderr,
            "timed_out": outcome.timed_out,
            "timeout_seconds": self.timeout,
            "stdout_truncated": outcome.stdout_truncated,
            "stderr_truncated": outcome.stderr_truncated,
            "truncated": outcome.stdout_truncated or outcome.stderr_truncated,
            "duration_seconds": round(duration, 6),
            "cleanup_performed": outcome.timed_out,
            "cleanup_ok": cleanup_ok,
        }
        if outcome.timed_out:
            result["error"] = (
                f"Sandbox execution exceeded {self.timeout:g} seconds; "
                "the container was force-removed"
            )
            result["code"] = "timeout"
            result["ok"] = False
            return result

        lowered = outcome.stderr.casefold()
        if any(marker in lowered for marker in _MISSING_IMAGE_MARKERS):
            result["error"] = (
                f"Docker image {self.image!r} is not available locally. "
                f"Run: docker pull {self.image}"
            )
            result["code"] = "image_unavailable"
            result["ok"] = False
            return result

        result["ok"] = outcome.exit_code == 0
        return result
