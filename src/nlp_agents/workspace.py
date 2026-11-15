"""Per-agent text workspace with explicit filesystem confinement.

This is path confinement inside the current process, not a Docker or OS-level
security sandbox. A malicious process running with the same host permissions is
outside this boundary.
"""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath

TEXT_SUFFIXES = frozenset({".md", ".txt"})
DEFAULT_MAX_FILE_BYTES = 64 * 1024
_AGENT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_WINDOWS_DRIVE_RE = re.compile(r"[A-Za-z]:")


class WorkspaceError(ValueError):
    """A rejected workspace operation with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "workspace_error"):
        super().__init__(message)
        self.code = code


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
            root_path.mkdir(parents=True, exist_ok=True)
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
            agent_dir.mkdir(parents=True, exist_ok=True)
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
