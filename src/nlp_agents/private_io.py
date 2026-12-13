"""Atomic persistence for private session bytes and exported transcripts."""

import contextlib
import os
import tempfile
from pathlib import Path


def replace_private(path: Path, data: bytes, *, read_only: bool = False) -> None:
    """Create a user-only temporary file, then atomically install it on the same filesystem."""
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".private-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if read_only:
            os.chmod(temp, 0o400)
        os.replace(temp, path)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temp)
