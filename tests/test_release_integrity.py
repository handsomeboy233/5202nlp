"""Check archived metadata and verify Git's exact byte order independently."""

import hashlib
import json
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

CHECK = runpy.run_path(str(Path(__file__).resolve().parents[1] / "experiments/verify_release.py"))


def test_archived_release_links():
    index = CHECK["check_ledgers"]()
    assert len(index["mid"]) == 6
    assert len(index["classroom"]) == 8
    assert sum(r["outcome"] == "stopped" for r in index["classroom"]) == 2
    assert sum(r["assisted_revision"] for r in index["classroom"]) == 1


def test_recount_checks_visible_numbers_and_standalone_marker(tmp_path, monkeypatch):
    check = CHECK["check_article_files"]
    monkeypatch.setitem(check.__globals__, "RESULTS", tmp_path)
    folder = tmp_path / "example"
    folder.mkdir()
    data = b"# Report 2\n\n*MOCK* mockery !\n"
    (folder / "test.md").write_bytes(data)
    digest = hashlib.sha256(data).hexdigest()
    row = {
        "record": "summary.json",
        "section": None,
        "folder": "example",
        "files": {"test.md": digest},
    }
    good = {
        "bytes": len(data),
        "sha256": digest,
        "whitespace_fields": 6,
        "fields_with_letters_or_digits": 4,
        "mock_label": True,
    }
    for delta in ({}, {"fields_with_letters_or_digits": 5}, {"mock_label": False}):
        (tmp_path / row["record"]).write_text(json.dumps({"artifacts": [good | delta]}))
        if not delta:
            check(tmp_path, row)
        else:
            with pytest.raises(ValueError, match="test.md"):
                check(tmp_path, row)


def test_tree_hash_matches_git_and_detects_changed_missing_extra_or_symlink(tmp_path):
    if not shutil.which("git"):
        pytest.skip("requires Git")
    database = tmp_path / "objects.git"
    root = tmp_path / "materials"
    directory = root / "task"
    (directory / "lib").mkdir(parents=True)
    files = {"lib.py": b"x\n", "lib/a.py": b"", "lib1.md": b"notes\n"}
    for name, body in files.items():
        (directory / name).write_bytes(body)
    subprocess.run(["git", "init", "-q", "--bare", str(database)], check=True)
    git = [
        "git",
        "--git-dir",
        str(database),
        "--work-tree",
        str(directory),
        "-c",
        "core.autocrlf=false",
    ]
    subprocess.run([*git, "add", "-f", "."], check=True, cwd=directory)
    tree = subprocess.check_output([*git, "write-tree"], text=True, cwd=directory).strip()
    row = {
        "tree": tree,
        "folder": "task",
        "files": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()},
    }
    index = {"mid": [row], "classroom": [], "maintenance": {"files": {}}}
    verify = CHECK["verify_artifacts"]
    assert verify(root, index) == 3
    extra = root / "extra"
    extra.write_bytes(b"x\n")
    with pytest.raises(ValueError, match="extra"):
        verify(root, index)
    extra.unlink()
    source = directory / "lib.py"
    source.write_bytes(b"x\r\n")
    with pytest.raises(ValueError, match="lib.py"):
        verify(root, index)
    source.unlink()
    with pytest.raises(ValueError, match="lib.py"):
        verify(root, index)
    source.symlink_to(directory / "lib/a.py")
    with pytest.raises(ValueError, match="lib.py"):
        verify(root, index)
