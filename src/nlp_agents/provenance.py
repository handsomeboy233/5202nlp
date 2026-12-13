"""Identify the platform checkout without borrowing an enclosing project's HEAD."""

import os
import re
import subprocess
from pathlib import Path


def checkout_revision(module: str) -> tuple[str | None, str]:
    unavailable = (None, "unavailable")
    try:
        path = Path(module).resolve()
        package = path.parent
        root = package.parent.parent
        if (
            package.name != "nlp_agents"
            or package.parent.name != "src"
            or not (root / ".git").exists()
        ):
            return unavailable
        result = subprocess.run(
            ["git", "rev-parse", "--show-toplevel", "HEAD", f"HEAD:src/nlp_agents/{path.name}"],
            cwd=root,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if result.returncode == 0:
            top, commit, blob = result.stdout.splitlines()
            if Path(top).resolve() == root and all(
                re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", value) for value in (commit, blob)
            ):
                return commit, "git_rev_parse"
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        pass
    return unavailable
