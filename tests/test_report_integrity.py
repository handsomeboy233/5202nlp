"""Keep course reports traceable to the right checkout, review and files."""

import subprocess
from pathlib import Path

import pytest
from test_rolling_metrics import delivered as delivered  # noqa: PLC0414

from nlp_agents import evaluation, team


@pytest.mark.parametrize("layout", ["source", "wheel", "nested", "untracked"])
def test_code_identity_requires_own_versioned_source_tree(tmp_path, monkeypatch, layout):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    folder = {
        "source": "src",
        "wheel": ".venv/lib/python3.12/site-packages",
        "nested": "vendor/other/src",
        "untracked": "src",
    }[layout]
    path = tmp_path / folder / "nlp_agents"
    path.mkdir(parents=True)
    for module in (team, evaluation):
        target = path / Path(module.__file__).name
        target.write_text("# fixture")
        monkeypatch.setattr(module, "__file__", str(target))
    if layout != "untracked":
        git("add", "-f", folder)
    git(
        "-c",
        "user.name=fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "Local test fixture",
    )
    expected = git("rev-parse", "HEAD") if layout == "source" else None
    assert evaluation._current_commit()[0] == expected
    assert team._recorded_code_metadata()["commit"] == expected
