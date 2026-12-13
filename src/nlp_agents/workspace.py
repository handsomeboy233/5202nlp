"""Per-agent text workspace with explicit filesystem confinement.

This is path confinement inside the current process, not a Docker or OS-level
security sandbox. A malicious process running with the same host permissions is
outside this boundary.
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path, PurePosixPath

TEXT_SUFFIXES = frozenset({".md", ".txt"})
PYTHON_SUFFIX = ".py"
ARTIFACT_SUFFIXES = frozenset({".py", ".md", ".txt"})
PYTHON_CHUNK_MAX_BYTES = 4096
PYTHON_SOURCE_MAX_BYTES = 64 * 1024
DEFAULT_MAX_FILE_BYTES = 64 * 1024
_AGENT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_WINDOWS_DRIVE_RE = re.compile(r"[A-Za-z]:")
_SHA256_RE = re.compile(r"[0-9A-Fa-f]{64}\Z")


class WorkspaceError(ValueError):
    """A rejected workspace operation with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "workspace_error"):
        super().__init__(message)
        self.code = code


def html_export_digest(agent_dir: Path, relative: object) -> str | None:
    """Check an existing slide export under the same path rules as the renderer."""
    if not isinstance(relative, str) or not relative or "\x00" in relative or "\\" in relative:
        return None
    parts = relative.split("/")
    if _WINDOWS_DRIVE_RE.match(relative) or any(not part or part.startswith(".") for part in parts):
        return None
    try:
        if agent_dir.parent.is_symlink() or agent_dir.is_symlink():
            return None
        candidate = agent_dir
        for part in parts:
            candidate /= part
            if candidate.is_symlink():
                return None
        if candidate.suffix.lower() != ".html" or not candidate.is_file():
            return None
        resolved = candidate.resolve(strict=True)
        if not resolved.is_relative_to(agent_dir.resolve(strict=True)):
            return None
        with resolved.open("rb") as handle:
            return hashlib.file_digest(handle, "sha256").hexdigest()
    except (OSError, RuntimeError):
        return None


def source_manifest(agent_dir: Path) -> list[dict]:
    """Hash regular, in-bounds source files without returning their content."""
    entries = []
    if agent_dir.parent.is_symlink() or agent_dir.is_symlink() or not agent_dir.is_dir():
        return entries
    try:
        paths = sorted(agent_dir.rglob("*"))
    except OSError:
        return entries
    for path in paths:
        if (
            path.suffix.lower() not in ARTIFACT_SUFFIXES
            or path.is_symlink()
            or any(
                part.startswith(".") or "\\" in part for part in path.relative_to(agent_dir).parts
            )
        ):
            continue
        try:
            resolved = path.resolve(strict=True)
            if not resolved.is_relative_to(agent_dir.resolve()) or not resolved.is_file():
                continue
            with resolved.open("rb") as handle:
                data = handle.read(DEFAULT_MAX_FILE_BYTES + 1)
        except (OSError, RuntimeError):
            continue
        if len(data) > DEFAULT_MAX_FILE_BYTES:
            continue
        entries.append(
            {
                "path": path.relative_to(agent_dir).as_posix(),
                "format": "python" if path.suffix.lower() == ".py" else "text",
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    return entries


class Workspace:
    """A text-only workspace rooted at ``root / agent_id``.

    Relative paths may address nested files. Absolute paths, traversal,
    symlink escapes, unsupported suffixes and oversized files are rejected.
    """

    def __init__(
        self,
        root: str | Path,
        agent_id: str,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    ):
        if not isinstance(agent_id, str) or not _AGENT_ID_RE.fullmatch(agent_id):
            raise WorkspaceError(
                "agent_id must match [A-Za-z0-9][A-Za-z0-9_-]{0,63}",
                code="invalid_agent_id",
            )
        if (
            not isinstance(max_file_bytes, int)
            or isinstance(max_file_bytes, bool)
            or max_file_bytes < 1
        ):
            raise WorkspaceError(
                "max_file_bytes must be a positive integer",
                code="invalid_limit",
            )

        root_path = Path(root).expanduser().resolve(strict=False)
        try:
            root_path.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as exc:
            raise WorkspaceError(f"Cannot create workspace root: {exc}", code="root_error") from exc
        if not root_path.is_dir():
            raise WorkspaceError("Workspace root is not a directory", code="root_error")

        self.root = root_path.resolve()
        self.agent_id = agent_id
        self.max_file_bytes = max_file_bytes
        agent_dir = self.root / agent_id
        if agent_dir.is_symlink():
            # A redirected agent directory would break per-agent separation.
            raise WorkspaceError("Agent directory must not be a symlink", code="path_escape")
        try:
            agent_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot create agent workspace: {exc}", code="agent_dir_error"
            ) from exc

        resolved_agent_dir = agent_dir.resolve()
        if not resolved_agent_dir.is_relative_to(self.root):
            raise WorkspaceError("Agent directory escapes the workspace root", code="path_escape")
        self.agent_dir = resolved_agent_dir

    def _relative_path(self, raw_path: str) -> PurePosixPath:
        if not isinstance(raw_path, str) or not raw_path:
            raise WorkspaceError("path must be a non-empty string", code="invalid_path")
        if "\x00" in raw_path or "\\" in raw_path:
            raise WorkspaceError("path contains unsupported characters", code="invalid_path")

        path = PurePosixPath(raw_path)
        if path.is_absolute() or raw_path.startswith("/") or _WINDOWS_DRIVE_RE.match(raw_path):
            raise WorkspaceError("Absolute paths are not allowed", code="absolute_path")

        parts = raw_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise WorkspaceError("Path traversal is not allowed", code="path_escape")
        if path.parts != tuple(parts):
            raise WorkspaceError("Path is not a normalized relative path", code="invalid_path")
        if path.suffix.lower() not in TEXT_SUFFIXES:
            raise WorkspaceError("Only .md and .txt files are allowed", code="invalid_suffix")
        return path

    def _resolve(self, path: PurePosixPath) -> Path:
        candidate = self.agent_dir.joinpath(*path.parts)
        try:
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise WorkspaceError("Path cannot be resolved", code="invalid_path") from exc

        if not resolved.is_relative_to(self.agent_dir):
            raise WorkspaceError("Path escapes the agent workspace", code="path_escape")
        # A symlink must not turn an allowed .md/.txt name into another file type.
        if resolved.suffix.lower() not in TEXT_SUFFIXES:
            raise WorkspaceError("Only .md and .txt files are allowed", code="invalid_suffix")
        return resolved

    def _existing_file(self, path: PurePosixPath, resolved: Path) -> Path:
        try:
            status = resolved.stat()
        except FileNotFoundError as exc:
            raise WorkspaceError(
                f"File does not exist: {path.as_posix()}", code="not_found"
            ) from exc
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot read file metadata: {path.as_posix()}", code="io_error"
            ) from exc
        if not resolved.is_file():
            raise WorkspaceError(f"Not a regular file: {path.as_posix()}", code="not_a_file")
        if status.st_size > self.max_file_bytes:
            raise WorkspaceError(f"File exceeds {self.max_file_bytes} bytes", code="file_too_large")
        return resolved

    def _validated_content(self, content: str) -> bytes:
        if not isinstance(content, str):
            raise WorkspaceError("content must be a string", code="invalid_content")
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise WorkspaceError("content is not valid UTF-8", code="invalid_content") from exc
        if len(data) > self.max_file_bytes:
            raise WorkspaceError(
                f"Content exceeds {self.max_file_bytes} bytes", code="file_too_large"
            )
        return data

    def _python_relative_path(self, raw_path: str) -> PurePosixPath:
        """Validate a .py source path, including hidden-path rejection."""
        if not isinstance(raw_path, str) or not raw_path:
            raise WorkspaceError("path must be a non-empty string", code="invalid_path")
        if "\x00" in raw_path or "\\" in raw_path:
            raise WorkspaceError("path contains unsupported characters", code="invalid_path")

        path = PurePosixPath(raw_path)
        if path.is_absolute() or raw_path.startswith("/") or _WINDOWS_DRIVE_RE.match(raw_path):
            raise WorkspaceError("Absolute paths are not allowed", code="absolute_path")

        parts = raw_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise WorkspaceError("Path traversal is not allowed", code="path_escape")
        if any(part.startswith(".") for part in parts):
            raise WorkspaceError("Hidden paths are not allowed", code="hidden_path")
        if path.parts != tuple(parts):
            raise WorkspaceError("Path is not a normalized relative path", code="invalid_path")
        if path.suffix != PYTHON_SUFFIX:
            raise WorkspaceError("Only .py files are allowed", code="invalid_suffix")
        return path

    def _python_resolve(self, path: PurePosixPath) -> Path:
        """Resolve without following any symlink component, including intermediates."""
        current = self.agent_dir
        for part in path.parts:
            current = current / part
            try:
                if current.is_symlink():
                    raise WorkspaceError("Symbolic links are not allowed", code="symlink_escape")
            except OSError as exc:
                raise WorkspaceError("Path cannot be inspected", code="invalid_path") from exc

        try:
            resolved = current.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise WorkspaceError("Path cannot be resolved", code="invalid_path") from exc
        if not resolved.is_relative_to(self.agent_dir):
            raise WorkspaceError("Path escapes the agent workspace", code="path_escape")
        if resolved.suffix != PYTHON_SUFFIX:
            raise WorkspaceError("Only .py files are allowed", code="invalid_suffix")
        return resolved

    def _python_chunk(self, content: str) -> bytes:
        if not isinstance(content, str):
            raise WorkspaceError("content must be a string", code="invalid_content")
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise WorkspaceError("content is not valid UTF-8", code="invalid_content") from exc
        if len(data) > PYTHON_CHUNK_MAX_BYTES:
            raise WorkspaceError(
                f"Source chunk exceeds {PYTHON_CHUNK_MAX_BYTES} bytes",
                code="chunk_too_large",
            )
        return data

    @staticmethod
    def _expected_sha256(value: str | None, *, required: bool) -> str | None:
        if value is None:
            if required:
                raise WorkspaceError(
                    "expected_sha256 is required to append", code="invalid_expected_sha"
                )
            return None
        if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
            raise WorkspaceError(
                "expected_sha256 must be a 64-character hex SHA-256", code="invalid_expected_sha"
            )
        return value.lower()

    def _python_existing_file(self, path: PurePosixPath, resolved: Path) -> None:
        try:
            status = resolved.stat()
        except FileNotFoundError as exc:
            raise WorkspaceError(
                f"File does not exist: {path.as_posix()}", code="not_found"
            ) from exc
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot read file metadata: {path.as_posix()}", code="io_error"
            ) from exc
        if not resolved.is_file():
            raise WorkspaceError(f"Not a regular file: {path.as_posix()}", code="not_a_file")
        if status.st_size > PYTHON_SOURCE_MAX_BYTES:
            raise WorkspaceError(
                f"File exceeds {PYTHON_SOURCE_MAX_BYTES} bytes", code="file_too_large"
            )

    def _read_python_bytes(self, path: PurePosixPath, resolved: Path) -> bytes:
        self._python_existing_file(path, resolved)
        try:
            with resolved.open("rb") as handle:
                data = handle.read(PYTHON_SOURCE_MAX_BYTES + 1)
        except OSError as exc:
            raise WorkspaceError(f"Cannot read file: {path.as_posix()}", code="io_error") from exc
        if len(data) > PYTHON_SOURCE_MAX_BYTES:
            raise WorkspaceError(
                f"File exceeds {PYTHON_SOURCE_MAX_BYTES} bytes", code="file_too_large"
            )
        return data

    @staticmethod
    def _decode_python(path: PurePosixPath, data: bytes) -> str:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError(
                f"File is not valid UTF-8 text: {path.as_posix()}", code="not_text"
            ) from exc

    def _atomic_python_write(self, path: PurePosixPath, resolved: Path, data: bytes) -> None:
        temporary_name: str | None = None
        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            descriptor, temporary_name = tempfile.mkstemp(
                prefix=".nlp-python-", suffix=".tmp", dir=resolved.parent
            )
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary_name, resolved)
            temporary_name = None
        except OSError as exc:
            raise WorkspaceError(f"Cannot write file: {path.as_posix()}", code="io_error") from exc
        finally:
            if temporary_name is not None:
                try:
                    os.unlink(temporary_name)
                except OSError:
                    pass

    def read_python(self, path: str) -> dict:
        """Return bounded source content plus the SHA-256 of the exact bytes read."""
        relative = self._python_relative_path(path)
        resolved = self._python_resolve(relative)
        data = self._read_python_bytes(relative, resolved)
        return {
            "path": relative.as_posix(),
            "content": self._decode_python(relative, data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        }

    def write_python(self, path: str, content: str, expected_sha256: str | None = None) -> dict:
        """Create a source file, or overwrite it only with its exact current hash."""
        relative = self._python_relative_path(path)
        data = self._python_chunk(content)
        resolved = self._python_resolve(relative)
        expected = self._expected_sha256(expected_sha256, required=False)
        if resolved.exists():
            self._python_existing_file(relative, resolved)
            existing = self._read_python_bytes(relative, resolved)
            if expected is None:
                raise WorkspaceError(
                    "File already exists; overwriting requires expected_sha256",
                    code="already_exists",
                )
            if hashlib.sha256(existing).hexdigest() != expected:
                raise WorkspaceError(
                    "expected_sha256 does not match the existing file", code="hash_mismatch"
                )
        elif expected is not None:
            raise WorkspaceError(f"File does not exist: {relative.as_posix()}", code="not_found")

        self._atomic_python_write(relative, resolved, data)
        return {
            "path": relative.as_posix(),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        }

    def append_python(self, path: str, content: str, expected_sha256: str) -> dict:
        """Append a source chunk only if the caller has the exact current hash."""
        relative = self._python_relative_path(path)
        data = self._python_chunk(content)
        expected = self._expected_sha256(expected_sha256, required=True)
        resolved = self._python_resolve(relative)
        existing = self._read_python_bytes(relative, resolved)
        self._decode_python(relative, existing)
        if hashlib.sha256(existing).hexdigest() != expected:
            raise WorkspaceError(
                "expected_sha256 does not match the existing file", code="hash_mismatch"
            )
        combined = existing + data
        if len(combined) > PYTHON_SOURCE_MAX_BYTES:
            raise WorkspaceError(
                f"File exceeds {PYTHON_SOURCE_MAX_BYTES} bytes", code="file_too_large"
            )
        self._atomic_python_write(relative, resolved, combined)
        return {
            "path": relative.as_posix(),
            "sha256": hashlib.sha256(combined).hexdigest(),
            "size_bytes": len(combined),
        }

    def read_text(self, path: str) -> dict:
        relative = self._relative_path(path)
        resolved = self._existing_file(relative, self._resolve(relative))
        try:
            content = resolved.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("File is not valid UTF-8 text", code="not_text") from exc
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot read file: {relative.as_posix()}", code="io_error"
            ) from exc
        return {
            "path": relative.as_posix(),
            "content": content,
            "size_bytes": len(content.encode("utf-8")),
        }

    def write_text(self, path: str, content: str) -> dict:
        relative = self._relative_path(path)
        data = self._validated_content(content)
        resolved = self._resolve(relative)
        existed = resolved.exists()
        if existed and not resolved.is_file():
            raise WorkspaceError(f"Not a regular file: {relative.as_posix()}", code="not_a_file")
        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            resolved.write_text(content, encoding="utf-8")
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot write file: {relative.as_posix()}", code="io_error"
            ) from exc
        return {
            "path": relative.as_posix(),
            "size_bytes": len(data),
            "created": not existed,
        }

    def update_text(self, path: str, content: str) -> dict:
        relative = self._relative_path(path)
        data = self._validated_content(content)
        resolved = self._existing_file(relative, self._resolve(relative))
        try:
            resolved.write_text(content, encoding="utf-8")
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot update file: {relative.as_posix()}", code="io_error"
            ) from exc
        return {"path": relative.as_posix(), "size_bytes": len(data), "updated": True}

    def delete_file(self, path: str) -> dict:
        relative = self._relative_path(path)
        resolved = self._existing_file(relative, self._resolve(relative))
        try:
            resolved.unlink()
        except FileNotFoundError as exc:
            raise WorkspaceError(
                f"File does not exist: {relative.as_posix()}", code="not_found"
            ) from exc
        except OSError as exc:
            raise WorkspaceError(
                f"Cannot delete file: {relative.as_posix()}", code="io_error"
            ) from exc
        return {"path": relative.as_posix(), "deleted": True}

    def _artifact_relative_path(self, raw_path: str) -> PurePosixPath:
        """Validate one transferable file path without widening the text tools."""
        if not isinstance(raw_path, str) or not raw_path:
            raise WorkspaceError("path must be a non-empty string", code="invalid_path")
        if "\x00" in raw_path or "\\" in raw_path:
            raise WorkspaceError("path contains unsupported characters", code="invalid_path")

        path = PurePosixPath(raw_path)
        if path.is_absolute() or raw_path.startswith("/") or _WINDOWS_DRIVE_RE.match(raw_path):
            raise WorkspaceError("Absolute paths are not allowed", code="absolute_path")

        parts = raw_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise WorkspaceError("Path traversal is not allowed", code="path_escape")
        if any(part.startswith(".") for part in parts):
            raise WorkspaceError("Hidden paths are not allowed", code="hidden_path")
        if path.parts != tuple(parts):
            raise WorkspaceError("Path is not a normalized relative path", code="invalid_path")
        if path.suffix.lower() not in ARTIFACT_SUFFIXES:
            raise WorkspaceError("Only .py, .md and .txt files are allowed", code="invalid_suffix")
        return path

    def _artifact_resolve(self, path: PurePosixPath) -> Path:
        """Reject symlinks in every component before reading or installing a file."""
        current = self.agent_dir
        for part in path.parts:
            current = current / part
            try:
                if current.is_symlink():
                    raise WorkspaceError("Symbolic links are not allowed", code="symlink_escape")
            except OSError as exc:
                raise WorkspaceError("Path cannot be inspected", code="invalid_path") from exc

        try:
            resolved = current.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise WorkspaceError("Path cannot be resolved", code="invalid_path") from exc
        if not resolved.is_relative_to(self.agent_dir):
            raise WorkspaceError("Path escapes the agent workspace", code="path_escape")
        if resolved.suffix.lower() not in ARTIFACT_SUFFIXES:
            raise WorkspaceError("Only .py, .md and .txt files are allowed", code="invalid_suffix")
        return resolved

    def _read_artifact_bytes(self, path: PurePosixPath, resolved: Path) -> bytes:
        self._existing_file(path, resolved)
        try:
            with resolved.open("rb") as handle:
                data = handle.read(DEFAULT_MAX_FILE_BYTES + 1)
        except OSError as exc:
            raise WorkspaceError(f"Cannot read file: {path.as_posix()}", code="io_error") from exc
        if len(data) > DEFAULT_MAX_FILE_BYTES:
            raise WorkspaceError(
                f"File exceeds {DEFAULT_MAX_FILE_BYTES} bytes", code="file_too_large"
            )
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError(
                f"File is not valid UTF-8 text: {path.as_posix()}", code="not_text"
            ) from exc
        return data

    def read_artifact_source(self, path: str) -> dict:
        """Read one existing `.py`/`.md`/`.txt` file for publishing, without execution."""
        relative = self._artifact_relative_path(path)
        resolved = self._artifact_resolve(relative)
        data = self._read_artifact_bytes(relative, resolved)
        return {
            "path": relative.as_posix(),
            "content": data.decode("utf-8"),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        }

    def write_artifact_copy(
        self,
        destination: str,
        data: bytes,
        expected_sha256: str,
        *,
        expected_suffix: str | None = None,
    ) -> dict:
        """Install verified bytes without overwriting an existing different file."""
        if not isinstance(data, bytes):
            raise WorkspaceError("artifact data must be bytes", code="invalid_content")
        if len(data) > DEFAULT_MAX_FILE_BYTES:
            raise WorkspaceError(
                f"Artifact exceeds {DEFAULT_MAX_FILE_BYTES} bytes", code="file_too_large"
            )
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise WorkspaceError("Artifact is not valid UTF-8 text", code="not_text") from exc
        if not isinstance(expected_sha256, str) or not _SHA256_RE.fullmatch(expected_sha256):
            raise WorkspaceError("Artifact sha256 is invalid", code="invalid_expected_sha")
        digest = hashlib.sha256(data).hexdigest()
        if digest != expected_sha256.lower():
            raise WorkspaceError("Artifact digest does not match", code="hash_mismatch")

        relative = self._artifact_relative_path(destination)
        if expected_suffix is not None and relative.suffix.lower() != str(expected_suffix).lower():
            raise WorkspaceError(
                "Destination suffix must match the artifact", code="artifact_type_mismatch"
            )
        resolved = self._artifact_resolve(relative)
        if resolved.exists():
            existing = self._read_artifact_bytes(relative, resolved)
            if existing == data:
                return {
                    "path": relative.as_posix(),
                    "sha256": digest,
                    "size_bytes": len(data),
                    "created": False,
                    "idempotent": True,
                }
            raise WorkspaceError(
                f"File already exists: {relative.as_posix()}", code="already_exists"
            )

        created = False
        try:
            resolved.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(resolved, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            created = True
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        except FileExistsError as exc:
            raise WorkspaceError(
                f"File already exists: {relative.as_posix()}", code="already_exists"
            ) from exc
        except OSError as exc:
            if created:
                try:
                    resolved.unlink()
                except OSError:
                    pass
            raise WorkspaceError(
                f"Cannot import file: {relative.as_posix()}", code="io_error"
            ) from exc
        return {
            "path": relative.as_posix(),
            "sha256": digest,
            "size_bytes": len(data),
            "created": True,
            "idempotent": False,
        }

    def list_files(self) -> dict:
        files: list[dict] = []
        try:
            candidates = sorted(self.agent_dir.rglob("*"))
        except OSError as exc:
            raise WorkspaceError("Cannot list workspace", code="io_error") from exc

        for candidate in candidates:
            try:
                resolved = candidate.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if not resolved.is_relative_to(self.agent_dir) or not resolved.is_file():
                continue
            if (
                candidate.suffix.lower() not in TEXT_SUFFIXES
                or resolved.suffix.lower() not in TEXT_SUFFIXES
            ):
                continue
            try:
                size = resolved.stat().st_size
            except OSError:
                continue
            files.append(
                {
                    "path": candidate.relative_to(self.agent_dir).as_posix(),
                    "size_bytes": size,
                }
            )
        files.sort(key=lambda item: item["path"])
        return {"files": files, "count": len(files)}
