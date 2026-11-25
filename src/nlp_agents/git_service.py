"""Host-controlled Git snapshots and fixed-branch pushes.

Agents never run Git inside their own repositories. The service owns a separate
bare repository under session service storage, outside every Docker-mounted
agent workspace. It builds commits with plumbing commands and a sanitised
environment, so repository hooks, filters, attributes and config from agent
content are never executed.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from nlp_agents.workspace import Workspace

DEFAULT_BRANCH = "main"
DEFAULT_MAX_FILE_BYTES = 128 * 1024
DEFAULT_MAX_FILES = 64
DEFAULT_MAX_TOTAL_BYTES = 1024 * 1024
MAX_MESSAGE_CHARS = 500
MAX_PATH_CHARS = 240
DEFAULT_AUTHOR_NAME = "NLP Agent Platform"
DEFAULT_AUTHOR_EMAIL = "noreply@nlp-agent-platform.invalid"
TOKEN_ENV = "NLP_GITHUB_TOKEN"
GIT_TEXT_SUFFIXES = frozenset(
    {
        ".md",
        ".txt",
        ".py",
        ".json",
        ".csv",
        ".tsv",
        ".yaml",
        ".yml",
        ".toml",
        ".ini",
        ".cfg",
        ".sql",
        ".js",
        ".ts",
        ".css",
        ".html",
        ".htm",
        ".xml",
        ".sh",
        ".r",
        ".java",
        ".go",
        ".rs",
        ".c",
        ".h",
        ".cpp",
        ".hpp",
    }
)
_OWNER_REPO_RE = re.compile(
    r"^/(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,38}))/"
    r"(?P<repo>[A-Za-z0-9_.-]{1,100})\.git$"
)
_BRANCH_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}\Z")
_SHA_RE = re.compile(r"[0-9a-f]{40,64}\Z")
_DRIVE_RE = re.compile(r"[A-Za-z]:")


class GitServiceError(ValueError):
    """A rejected or failed Git service operation with a stable code."""

    def __init__(self, message: str, code: str = "git_error"):
        super().__init__(message)
        self.code = code


def _positive_int(name: str, value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise GitServiceError(f"{name} must be a positive integer", "invalid_config")
    return value


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise GitServiceError("Git service state path must not be a symlink", "symlink_escape")
    temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        try:
            if temporary.exists():
                temporary.unlink()
        except OSError:
            pass


def validate_remote_url(value: str | None) -> str | None:
    """Accept only a credential-free HTTPS github.com owner/repo.git URL."""
    if value is None:
        return None
    if not isinstance(value, str) or not value or len(value) > 300:
        raise GitServiceError("Git remote URL is invalid", "invalid_remote")
    try:
        parsed = urlsplit(value)
    except ValueError as exc:
        raise GitServiceError("Git remote URL is invalid", "invalid_remote") from exc
    if parsed.scheme != "https":
        raise GitServiceError("Git remote must use HTTPS", "invalid_remote")
    if parsed.username is not None or parsed.password is not None:
        raise GitServiceError("Git remote URL credentials are not allowed", "url_credentials")
    if parsed.query or parsed.fragment:
        raise GitServiceError("Git remote URL must not have query or fragment", "invalid_remote")
    if parsed.hostname != "github.com":
        raise GitServiceError("Git remote host must be github.com", "invalid_remote")
    if not _OWNER_REPO_RE.fullmatch(parsed.path):
        raise GitServiceError(
            "Git remote must be https://github.com/<owner>/<repo>.git", "invalid_remote"
        )
    return value


def validate_branch(value: str) -> str:
    """Return a full, safe ``refs/heads/...`` target branch."""
    if not isinstance(value, str) or not value.strip():
        raise GitServiceError("Git target branch is invalid", "invalid_branch")
    branch = value.strip()
    branch = branch.removeprefix("refs/heads/")
    if not _BRANCH_RE.fullmatch(branch):
        raise GitServiceError("Git target branch is invalid", "invalid_branch")
    parts = branch.split("/")
    if any(
        part in {"", ".", ".."} or part.startswith(".") or part.endswith(".lock") for part in parts
    ):
        raise GitServiceError("Git target branch is unsafe", "invalid_branch")
    if ".." in branch or "@{" in branch or "//" in branch:
        raise GitServiceError("Git target branch is unsafe", "invalid_branch")
    return f"refs/heads/{branch}"


def _process_fields(result: object) -> tuple[int, str, str]:
    if isinstance(result, dict):
        code = result.get("returncode", result.get("return_code", 1))
        stdout = result.get("stdout", "")
        stderr = result.get("stderr", "")
    else:
        code = getattr(result, "returncode", 1)
        stdout = getattr(result, "stdout", "")
        stderr = getattr(result, "stderr", "")
    if isinstance(stdout, bytes):
        stdout = stdout.decode("utf-8", errors="replace")
    if isinstance(stderr, bytes):
        stderr = stderr.decode("utf-8", errors="replace")
    return int(code), str(stdout), str(stderr)


class GitWorkspaceService:
    """Session-global bare repository, safe snapshots and approved pushes."""

    def __init__(
        self,
        storage_dir: str | Path,
        *,
        remote_url: str | None = None,
        branch: str = DEFAULT_BRANCH,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
        max_files: int = DEFAULT_MAX_FILES,
        max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
        author_name: str = DEFAULT_AUTHOR_NAME,
        author_email: str = DEFAULT_AUTHOR_EMAIL,
        git: str = "git",
        push_transport: Callable[[list[str], dict[str, str], float], object] | None = None,
        transport: Callable[[list[str], dict[str, str], float], object] | None = None,
        timeout: float = 30.0,
        token: str | None = None,
        allow_env_token: bool = True,
    ):
        self.storage_dir = Path(storage_dir).expanduser().resolve(strict=False)
        if self.storage_dir.is_symlink():
            raise GitServiceError("Git service storage must not be a symlink", "symlink_escape")
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.remote_url = validate_remote_url(remote_url)
        self.target_branch = validate_branch(branch)
        if token is not None:
            if (
                not isinstance(token, str)
                or not token.strip()
                or len(token) > 4096
                or any(marker in token for marker in ("\n", "\r", "\x00"))
            ):
                raise GitServiceError("Git credential is invalid", "invalid_config")
            token = token.strip()
        if not isinstance(allow_env_token, bool):
            raise GitServiceError("allow_env_token must be boolean", "invalid_config")
        self._token = token
        self.allow_env_token = allow_env_token
        self.max_file_bytes = _positive_int("max_file_bytes", max_file_bytes)
        self.max_files = _positive_int("max_files", max_files)
        self.max_total_bytes = _positive_int("max_total_bytes", max_total_bytes)
        self.author_name = self._safe_identity(author_name, "author_name")
        self.author_email = self._safe_identity(author_email, "author_email")
        if not isinstance(git, str) or not git or "\x00" in git or "\n" in git:
            raise GitServiceError("Git executable is invalid", "invalid_git")
        self.git = git
        self.push_transport = push_transport if push_transport is not None else transport
        self.timeout = _positive_int("timeout", int(timeout))
        self.repository = self.storage_dir / "repository.git"
        self.state_path = self.storage_dir / "state.json"
        self.hooks_dir = self.storage_dir / "empty-hooks"
        self._home = self.storage_dir / "home"
        self.hooks_dir.mkdir(parents=True, exist_ok=True)
        self._home.mkdir(parents=True, exist_ok=True)
        if self.repository.is_symlink():
            raise GitServiceError("Git repository path must not be a symlink", "symlink_escape")
        if self.state_path.is_symlink():
            raise GitServiceError("Git state path must not be a symlink", "symlink_escape")
        self._state = self._load_state()
        self._initialized = self.repository.is_dir()

    @staticmethod
    def _safe_identity(value: object, name: str) -> str:
        if (
            not isinstance(value, str)
            or not value.strip()
            or len(value) > 120
            or any(marker in value for marker in ("\n", "\r", "\x00", "<", ">"))
        ):
            raise GitServiceError(f"{name} is invalid", "invalid_config")
        return value.strip()

    def _load_state(self) -> dict:
        if not self.state_path.exists():
            return {
                "schema_version": 1,
                "remote_url": self.remote_url,
                "target_branch": self.target_branch,
                "commits": [],
                "pushes": [],
                "updated_at": _now(),
            }
        try:
            payload = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GitServiceError("Git service state is unreadable", "invalid_state") from exc
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise GitServiceError("Git service state is invalid", "invalid_state")
        for key in ("commits", "pushes"):
            if not isinstance(payload.get(key), list):
                raise GitServiceError("Git service state is invalid", "invalid_state")
        payload["remote_url"] = self.remote_url
        payload["target_branch"] = self.target_branch
        return payload

    def _save_state(self) -> None:
        self._state["remote_url"] = self.remote_url
        self._state["target_branch"] = self.target_branch
        self._state["updated_at"] = _now()
        _atomic_write(
            self.state_path,
            json.dumps(self._state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        )

    def _env(self) -> dict[str, str]:
        return {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
            "HOME": str(self._home),
            "XDG_CONFIG_HOME": str(self._home),
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_ASKPASS": "/bin/false",
            "SSH_ASKPASS": "/bin/false",
            "GIT_SSH_COMMAND": "/bin/false",
            "GIT_ALLOW_PROTOCOL": "https",
            "GIT_OPTIONAL_LOCKS": "0",
        }

    def _base_command(self) -> list[str]:
        return [
            self.git,
            "--git-dir",
            str(self.repository),
            "-c",
            f"core.hooksPath={self.hooks_dir}",
            "-c",
            "core.fsmonitor=false",
        ]

    def _run(
        self,
        args: Sequence[str],
        *,
        input_bytes: bytes | None = None,
        env_extra: dict[str, str] | None = None,
        transport: Callable[[list[str], dict[str, str], float], object] | None = None,
    ) -> tuple[int, str, str]:
        command = [*self._base_command(), *args]
        env = self._env()
        if env_extra:
            env.update(env_extra)
        try:
            if transport is not None:
                result = transport(command, env, float(self.timeout))
            else:
                result = subprocess.run(
                    command,
                    input=input_bytes,
                    capture_output=True,
                    shell=False,
                    check=False,
                    timeout=self.timeout,
                    env=env,
                )
        except FileNotFoundError as exc:
            raise GitServiceError(
                "Git executable is unavailable; install git on the host", "git_unavailable"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise GitServiceError("Git operation timed out", "git_timeout") from exc
        except OSError as exc:
            raise GitServiceError("Git operation failed", "git_error") from exc
        return _process_fields(result)

    def _ensure_repository(self) -> None:
        if self._initialized:
            return
        try:
            self.repository.parent.mkdir(parents=True, exist_ok=True)
            result = subprocess.run(
                [
                    self.git,
                    "-c",
                    f"core.hooksPath={self.hooks_dir}",
                    "init",
                    "--bare",
                    "--quiet",
                    str(self.repository),
                ],
                capture_output=True,
                shell=False,
                check=False,
                timeout=self.timeout,
                env=self._env(),
            )
        except FileNotFoundError as exc:
            raise GitServiceError(
                "Git executable is unavailable; install git on the host", "git_unavailable"
            ) from exc
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitServiceError("Git repository could not be initialized", "git_error") from exc
        code, _, _stderr = _process_fields(result)
        if code != 0:
            raise GitServiceError("Git repository could not be initialized", "git_error")
        self._initialized = True
        if self.remote_url:
            self._configure_remote()

    def _configure_remote(self) -> None:
        assert self.remote_url is not None
        code, stdout, _ = self._run(["remote"])
        if code != 0:
            raise GitServiceError("Git remote configuration failed", "git_error")
        if "origin" in stdout.split():
            current_code, current, _ = self._run(["remote", "get-url", "origin"])
            if current_code != 0 or current.strip() != self.remote_url:
                raise GitServiceError("Git origin does not match configured remote", "git_error")
            return
        code, _, _ = self._run(["remote", "add", "origin", self.remote_url])
        if code != 0:
            raise GitServiceError("Git remote configuration failed", "git_error")

    def status(self) -> dict:
        commits = self._state.get("commits", [])
        pushes = self._state.get("pushes", [])
        return {
            "enabled": True,
            "remote_url": self.remote_url,
            "target_branch": self.target_branch,
            "snapshot_count": len(commits),
            "last_commit": commits[-1]["sha"] if commits else None,
            "push_count": len(pushes),
            "last_push": pushes[-1] if pushes else None,
            "max_file_bytes": self.max_file_bytes,
            "max_files": self.max_files,
            "max_total_bytes": self.max_total_bytes,
            "storage": str(self.storage_dir),
        }

    def push_preview(self, commit_sha: str) -> dict:
        """Freeze exactly what a human approval would authorize."""
        record = self._known_commit(commit_sha)
        files = self._commit_paths(record["sha"])
        removed_files: list[str] = []
        published = self._last_published_commit()
        if published is not None:
            published_files = set(self._commit_paths(published))
            removed_files = sorted(published_files.difference(files))
        return {
            "tool": "git_push",
            "commit": record["sha"],
            "remote_url": self.remote_url,
            "target_branch": self.target_branch,
            "files": files,
            "removed_files": removed_files,
            "message": record.get("message"),
        }

    def _commit_paths(self, commit_sha: str) -> list[str]:
        """List exact paths from the real commit tree, never file contents."""
        self._ensure_repository()
        code, stdout, _stderr = self._run(
            [
                "-c",
                "core.quotePath=false",
                "ls-tree",
                "-r",
                "-z",
                "--name-only",
                "--full-tree",
                commit_sha,
            ]
        )
        if code != 0:
            raise GitServiceError("Git commit files are unreadable", "git_error")
        return [path for path in stdout.split("\0") if path]

    def _validate_path(self, raw: object) -> PurePosixPath:
        if not isinstance(raw, str) or not raw or len(raw) > MAX_PATH_CHARS:
            raise GitServiceError("Snapshot path is invalid", "invalid_path")
        if "\x00" in raw or "\\" in raw or raw.startswith("/") or _DRIVE_RE.match(raw):
            raise GitServiceError("Snapshot path must be relative", "invalid_path")
        path = PurePosixPath(raw)
        parts = raw.split("/")
        if path.parts != tuple(parts) or any(part in {"", ".", ".."} for part in parts):
            raise GitServiceError("Snapshot path traversal is not allowed", "path_escape")
        if any(part.startswith(".") for part in parts):
            raise GitServiceError("Hidden and .git paths are not allowed", "hidden_path")
        if path.suffix.lower() not in GIT_TEXT_SUFFIXES:
            raise GitServiceError(
                "Snapshot file suffix is not an accepted text suffix", "invalid_suffix"
            )
        return path

    def _read_safe_file(self, workspace: Workspace, path: PurePosixPath) -> tuple[bytes, str]:
        candidate = workspace.agent_dir.joinpath(*path.parts)
        current = workspace.agent_dir
        for part in path.parts:
            current = current / part
            if current.is_symlink():
                raise GitServiceError("Snapshot paths must not be symlinks", "symlink_escape")
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise GitServiceError("Snapshot file cannot be resolved", "path_escape") from exc
        if not resolved.is_relative_to(workspace.agent_dir):
            raise GitServiceError("Snapshot file escapes the agent workspace", "path_escape")
        if not resolved.is_file():
            raise GitServiceError("Snapshot path is not a regular file", "not_a_file")
        try:
            size = resolved.stat().st_size
        except OSError as exc:
            raise GitServiceError("Snapshot file metadata is unreadable", "io_error") from exc
        if size > self.max_file_bytes:
            raise GitServiceError("Snapshot file exceeds the per-file byte limit", "file_too_large")
        try:
            data = resolved.read_bytes()
        except OSError as exc:
            raise GitServiceError("Snapshot file is unreadable", "io_error") from exc
        if b"\x00" in data:
            raise GitServiceError("Snapshot files must be plain text", "not_text")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise GitServiceError("Snapshot files must be UTF-8 text", "not_text") from exc
        return data, text[:200]

    def snapshot_commit(self, workspace: Workspace, paths: Sequence[str], message: str) -> dict:
        if not isinstance(workspace, Workspace):
            raise GitServiceError("A Workspace is required", "invalid_workspace")
        if not isinstance(paths, (list, tuple)) or not paths:
            raise GitServiceError("paths must be a non-empty list", "invalid_paths")
        if len(paths) > self.max_files:
            raise GitServiceError("Too many snapshot paths", "too_many_files")
        if (
            not isinstance(message, str)
            or not message.strip()
            or len(message) > MAX_MESSAGE_CHARS
            or "\x00" in message
        ):
            raise GitServiceError("Commit message is invalid", "invalid_message")
        message = message.strip()
        validated: list[tuple[PurePosixPath, bytes]] = []
        total = 0
        seen: set[str] = set()
        for raw in paths:
            path = self._validate_path(raw)
            key = path.as_posix()
            if key in seen:
                raise GitServiceError("Duplicate snapshot path", "duplicate_path")
            seen.add(key)
            data, _ = self._read_safe_file(workspace, path)
            total += len(data)
            if total > self.max_total_bytes:
                raise GitServiceError("Snapshot exceeds the total byte limit", "total_too_large")
            validated.append((path, data))
        self._ensure_repository()
        manifest = []
        for path, data in validated:
            code, stdout, _stderr = self._run(
                ["hash-object", "-w", "--stdin", "--no-filters"],
                input_bytes=data,
            )
            if code != 0:
                raise GitServiceError("Git blob creation failed", "git_error")
            blob = stdout.strip()
            if not _SHA_RE.fullmatch(blob):
                raise GitServiceError("Git returned an invalid blob id", "git_error")
            manifest.append(
                {
                    "path": path.as_posix(),
                    "size_bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "blob": blob,
                }
            )
        # A controlled temporary index builds nested trees without checkouts,
        # filters, hooks or any agent repository config.
        with tempfile.TemporaryDirectory(dir=self.storage_dir, prefix="index-") as index_directory:
            index_path = str(Path(index_directory) / "index")
            for path, data in validated:
                blob = next(item["blob"] for item in manifest if item["path"] == path.as_posix())
                code, _, _ = self._run(
                    ["update-index", "--add", "--cacheinfo", "100644", blob, path.as_posix()],
                    env_extra={"GIT_INDEX_FILE": index_path},
                )
                if code != 0:
                    raise GitServiceError("Git index update failed", "git_error")
            code, tree, _ = self._run(["write-tree"], env_extra={"GIT_INDEX_FILE": index_path})
        tree = tree.strip()
        if code != 0 or not _SHA_RE.fullmatch(tree):
            raise GitServiceError("Git tree creation failed", "git_error")
        manifest.sort(key=lambda item: item["path"])
        parent = self._snapshot_parent()
        commit_args = ["commit-tree", tree, "-F", "-"]
        if parent:
            commit_args[2:2] = ["-p", parent]
        date = _now()
        code, commit, _ = self._run(
            commit_args,
            input_bytes=message.encode("utf-8"),
            env_extra={
                "GIT_AUTHOR_NAME": self.author_name,
                "GIT_AUTHOR_EMAIL": self.author_email,
                "GIT_COMMITTER_NAME": self.author_name,
                "GIT_COMMITTER_EMAIL": self.author_email,
                "GIT_AUTHOR_DATE": date,
                "GIT_COMMITTER_DATE": date,
            },
        )
        commit = commit.strip()
        if code != 0 or not _SHA_RE.fullmatch(commit):
            raise GitServiceError("Git commit creation failed", "git_error")
        code, _, _ = self._run(["update-ref", "refs/nlp/snapshots", commit])
        if code != 0:
            raise GitServiceError("Git snapshot ref update failed", "git_error")
        record = {
            "sha": commit,
            "tree": tree,
            "parent": parent,
            "message": message,
            "author": f"{self.author_name} <{self.author_email}>",
            "created_at": date,
            "manifest": manifest,
        }
        self._state["commits"].append(record)
        self._save_state()
        return {
            "status": "committed",
            "commit": commit,
            "tree": tree,
            "parent": parent,
            "target_branch": self.target_branch,
            "manifest": manifest,
            "author": record["author"],
            "message": message,
        }

    def _head_commit(self) -> str | None:
        code, stdout, _ = self._run(["rev-parse", "--verify", "refs/nlp/snapshots^{commit}"])
        value = stdout.strip()
        if code == 0 and _SHA_RE.fullmatch(value):
            return value
        return None

    def _last_published_commit(self) -> str | None:
        """Return the latest successful push for this exact remote and branch."""
        if self.remote_url is None:
            return None
        for record in reversed(self._state.get("pushes", [])):
            if (
                isinstance(record, dict)
                and record.get("status") == "pushed"
                and record.get("remote_url") == self.remote_url
                and record.get("target_branch") == self.target_branch
                and isinstance(record.get("commit"), str)
                and _SHA_RE.fullmatch(record["commit"])
            ):
                return record["commit"]
        return None

    def _snapshot_parent(self) -> str | None:
        if self.remote_url is not None:
            # Remote-delivered history only follows commits a human approved and
            # the host recorded as successfully pushed. Unapproved local
            # snapshots must never become ancestors by accident.
            return self._last_published_commit()
        return self._head_commit()

    def _commit_parents(self, commit_sha: str) -> list[str]:
        self._ensure_repository()
        code, stdout, _stderr = self._run(["rev-list", "--parents", "-n", "1", commit_sha])
        if code != 0:
            raise GitServiceError("Git commit history is unreadable", "git_error")
        rows = [line.split() for line in stdout.splitlines() if line.strip()]
        if len(rows) != 1 or not rows[0] or rows[0][0] != commit_sha:
            raise GitServiceError("Git commit history is unreadable", "git_error")
        parents = rows[0][1:]
        if any(not _SHA_RE.fullmatch(parent) for parent in parents):
            raise GitServiceError("Git commit history is unreadable", "git_error")
        return parents

    def _validate_published_parent(self, commit_sha: str) -> None:
        published = self._last_published_commit()
        if published is not None and commit_sha == published:
            # Retrying the commit that is already the approved branch tip is safe.
            return
        parents = self._commit_parents(commit_sha)
        if published is None:
            if parents:
                raise GitServiceError(
                    "Snapshot has a parent that was never approved for publication; "
                    "create a fresh snapshot from the approved branch",
                    "stale_snapshot",
                )
            return
        if parents != [published]:
            raise GitServiceError(
                "Snapshot is not based on the last approved published commit; "
                "create a fresh snapshot from the approved branch",
                "stale_snapshot",
            )

    def _known_commit(self, commit_sha: object) -> dict:
        if not isinstance(commit_sha, str) or not _SHA_RE.fullmatch(commit_sha):
            raise GitServiceError("commit_sha must be a full commit hash", "invalid_commit")
        for record in reversed(self._state.get("commits", [])):
            if record.get("sha") == commit_sha:
                return record
        raise GitServiceError("commit_sha is not a service snapshot", "unknown_commit")

    def push(
        self,
        commit_sha: str,
        *,
        expected_branch: str | None = None,
        expected_remote_url: str | None = None,
    ) -> dict:
        record = self._known_commit(commit_sha)
        if expected_branch is not None and validate_branch(expected_branch) != self.target_branch:
            raise GitServiceError(
                "Push target branch does not match approval preview", "approval_mismatch"
            )
        if expected_remote_url is not None and expected_remote_url != self.remote_url:
            raise GitServiceError(
                "Push remote does not match approval preview", "approval_mismatch"
            )
        if self.remote_url is None:
            raise GitServiceError(
                "Git push requires an explicit GitHub remote at session initialization",
                "git_remote_unconfigured",
            )
        self._validate_published_parent(record["sha"])
        token = self._token
        if token is None and self.allow_env_token:
            token = os.environ.get(TOKEN_ENV)
        if not token:
            message = (
                f"GitHub push requires {TOKEN_ENV} in the host environment; no token was stored"
                if self.allow_env_token
                else "GitHub push requires a host-provided credential; no token was stored"
            )
            raise GitServiceError(message, "git_credentials_missing")
        self._ensure_repository()
        auth = base64.b64encode(f"x-access-token:{token}".encode()).decode("ascii")
        env_extra = {
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.https://github.com/.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {auth}",
        }
        command = [
            *self._base_command(),
            "push",
            "--porcelain",
            "--no-follow-tags",
            "origin",
            f"{record['sha']}:{self.target_branch}",
        ]
        try:
            if self.push_transport is not None:
                result = self.push_transport(command, {**self._env(), **env_extra}, self.timeout)
            else:
                result = subprocess.run(
                    command,
                    capture_output=True,
                    shell=False,
                    check=False,
                    timeout=self.timeout,
                    env={**self._env(), **env_extra},
                )
        except FileNotFoundError as exc:
            raise GitServiceError(
                "Git executable is unavailable; install git on the host", "git_unavailable"
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise GitServiceError("Git push timed out", "git_timeout") from exc
        except OSError as exc:
            raise GitServiceError("Git push failed", "git_push_failed") from exc
        code, stdout, stderr = _process_fields(result)
        if code != 0:
            detail = f"{stdout}\n{stderr}".strip().replace(auth, "***").replace(token, "***")[:2000]
            message = "Git push failed"
            if detail:
                message = f"{message}: {detail}"
            raise GitServiceError(message, "git_push_failed")
        push_record = {
            "commit": record["sha"],
            "target_branch": self.target_branch,
            "remote_url": self.remote_url,
            "pushed_at": _now(),
            "status": "pushed",
        }
        self._state["pushes"].append(push_record)
        self._save_state()
        return {
            "status": "pushed",
            "commit": record["sha"],
            "target_branch": self.target_branch,
            "remote_url": self.remote_url,
            "note": "Fixed branch push only; no force, delete or arbitrary refspec.",
        }

    def install_remote(self) -> None:
        """Explicitly configure the validated remote without pushing anything."""
        if self.remote_url is None:
            raise GitServiceError("No Git remote was configured", "git_remote_unconfigured")
        self._ensure_repository()
        self._configure_remote()

    # Convenient aliases matching the tool names used by the runtime.
    def git_snapshot_commit(self, workspace: Workspace, paths: Sequence[str], message: str) -> dict:
        return self.snapshot_commit(workspace, paths, message)

    def git_push(self, commit_sha: str, **kwargs: object) -> dict:
        return self.push(commit_sha, **kwargs)


GitService = GitWorkspaceService


def _schema(properties: dict, required: list[str]) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


def git_tool_definitions() -> list[dict]:
    """Provider-facing tool definitions; only injected when Git is enabled."""
    return [
        {
            "type": "function",
            "function": {
                "name": "git_snapshot_commit",
                "description": (
                    "Create a host-controlled local Git commit from explicitly selected "
                    "plain-text files in this agent's workspace. Hidden/.git paths, traversal, "
                    "symlinks, unsupported suffixes and oversized files are rejected. No hooks, "
                    "filters or agent repository config run."
                ),
                "parameters": _schema(
                    {
                        "paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Relative plain-text paths to snapshot.",
                        },
                        "message": {
                            "type": "string",
                            "description": "Commit message, at most 500 characters.",
                        },
                    },
                    ["paths", "message"],
                ),
            },
        },
        {
            "type": "function",
            "function": {
                "name": "git_push",
                "description": (
                    "Request pushing one existing local snapshot commit to the fixed configured "
                    "GitHub branch. A human must approve every push; no force, delete or arbitrary "
                    "refspec is supported."
                ),
                "parameters": _schema(
                    {
                        "commit_sha": {
                            "type": "string",
                            "description": "Full commit hash returned by git_snapshot_commit.",
                        }
                    },
                    ["commit_sha"],
                ),
            },
        },
    ]


__all__ = [
    "DEFAULT_AUTHOR_EMAIL",
    "DEFAULT_AUTHOR_NAME",
    "GIT_TEXT_SUFFIXES",
    "TOKEN_ENV",
    "GitService",
    "GitServiceError",
    "GitWorkspaceService",
    "git_tool_definitions",
    "validate_branch",
    "validate_remote_url",
]
