import os

import pytest

from nlp_agents.workspace import Workspace, WorkspaceError


def make_workspace(tmp_path, agent_id="agent-a", **kwargs):
    return Workspace(tmp_path / "runs", agent_id, **kwargs)


def assert_error(call, code):
    with pytest.raises(WorkspaceError) as excinfo:
        call()
    assert excinfo.value.code == code


def test_crud_and_list(tmp_path):
    workspace = make_workspace(tmp_path)
    path = "notes/nested.txt"

    written = workspace.write_text(path, "first version\n")
    assert written["created"] is True
    assert written["size_bytes"] == len(b"first version\n")
    assert (workspace.agent_dir / path).read_text(encoding="utf-8") == "first version\n"

    read = workspace.read_text(path)
    assert read["content"] == "first version\n"
    assert read["size_bytes"] == written["size_bytes"]

    updated = workspace.update_text(path, "second version\n")
    assert updated["updated"] is True
    assert workspace.read_text(path)["content"] == "second version\n"

    listing = workspace.list_files()
    assert listing["count"] == 1
    assert listing["files"] == [{"path": path, "size_bytes": len(b"second version\n")}]

    deleted = workspace.delete_file(path)
    assert deleted == {"path": path, "deleted": True}
    assert not (workspace.agent_dir / path).exists()
    assert workspace.list_files() == {"files": [], "count": 0}


def test_update_and_delete_missing_are_structured_workspace_errors(tmp_path):
    workspace = make_workspace(tmp_path)

    assert_error(lambda: workspace.read_text("missing.md"), "not_found")
    assert_error(lambda: workspace.update_text("missing.md", "x"), "not_found")
    assert_error(lambda: workspace.delete_file("missing.txt"), "not_found")


def test_write_overwrites_but_update_never_creates(tmp_path):
    workspace = make_workspace(tmp_path)

    workspace.write_text("same.txt", "one")
    workspace.write_text("same.txt", "two")
    assert workspace.read_text("same.txt")["content"] == "two"

    assert_error(lambda: workspace.update_text("new.txt", "no create"), "not_found")
    assert not (workspace.agent_dir / "new.txt").exists()


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "C:/outside.md",
        "../outside.md",
        "nested/../../outside.md",
        "./notes.md",
        "nested//notes.md",
        "nested\\..\\outside.md",
    ],
)
def test_absolute_and_traversal_paths_are_rejected(tmp_path, path):
    workspace = make_workspace(tmp_path)
    with pytest.raises(WorkspaceError):
        workspace.write_text(path, "nope")


@pytest.mark.parametrize("path", ["notes.json", "notes.py", "notes", "notes.md.bak"])
def test_non_text_suffixes_are_rejected(tmp_path, path):
    workspace = make_workspace(tmp_path)
    assert_error(lambda: workspace.write_text(path, "nope"), "invalid_suffix")
    assert_error(lambda: workspace.read_text(path), "invalid_suffix")


def test_read_and_write_oversized_files_are_rejected(tmp_path):
    workspace = make_workspace(tmp_path, max_file_bytes=8)

    assert_error(lambda: workspace.write_text("small.txt", "x" * 9), "file_too_large")

    (workspace.agent_dir / "big.txt").write_text("x" * 9, encoding="utf-8")
    assert_error(lambda: workspace.read_text("big.txt"), "file_too_large")


def test_invalid_utf8_is_rejected(tmp_path):
    workspace = make_workspace(tmp_path)
    (workspace.agent_dir / "binary.txt").write_bytes(b"\xff\xfe")

    assert_error(lambda: workspace.read_text("binary.txt"), "not_text")


@pytest.mark.parametrize(
    "agent_id",
    ["", ".", "..", "../escape", "a/b", "a b", "a.b", "-hidden", "a" * 65, "ümlaut"],
)
def test_invalid_agent_ids_are_rejected(tmp_path, agent_id):
    with pytest.raises(WorkspaceError) as excinfo:
        Workspace(tmp_path / "runs", agent_id)
    assert excinfo.value.code == "invalid_agent_id"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_symlink_file_escape_is_rejected(tmp_path):
    workspace = make_workspace(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    secret = outside / "secret.md"
    secret.write_text("host secret", encoding="utf-8")
    os.symlink(secret, workspace.agent_dir / "leak.md")

    assert_error(lambda: workspace.read_text("leak.md"), "path_escape")
    assert_error(lambda: workspace.write_text("leak.md", "overwrite"), "path_escape")
    assert_error(lambda: workspace.update_text("leak.md", "overwrite"), "path_escape")
    assert_error(lambda: workspace.delete_file("leak.md"), "path_escape")
    assert secret.read_text(encoding="utf-8") == "host secret"
    assert workspace.list_files()["files"] == []


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_intermediate_directory_symlink_escape_is_rejected(tmp_path):
    workspace = make_workspace(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.md").write_text("host secret", encoding="utf-8")
    os.symlink(outside, workspace.agent_dir / "escape_dir", target_is_directory=True)

    assert_error(lambda: workspace.read_text("escape_dir/secret.md"), "path_escape")
    assert_error(lambda: workspace.write_text("escape_dir/new.md", "nope"), "path_escape")
    assert not (outside / "new.md").exists()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_agent_directory_symlink_is_rejected(tmp_path):
    root = tmp_path / "runs"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    os.symlink(outside, root / "agent-a", target_is_directory=True)

    with pytest.raises(WorkspaceError) as excinfo:
        Workspace(root, "agent-a")
    assert excinfo.value.code == "path_escape"


def test_per_agent_workspaces_are_separate(tmp_path):
    root = tmp_path / "runs"
    first = Workspace(root, "agent-a")
    second = Workspace(root, "agent-b")

    first.write_text("shared.md", "only for agent-a")
    assert second.list_files() == {"files": [], "count": 0}
    assert_error(lambda: second.read_text("shared.md"), "not_found")
    assert_error(lambda: second.write_text("../agent-a/shared.md", "escape"), "path_escape")


def test_list_files_only_includes_text_files(tmp_path):
    workspace = make_workspace(tmp_path)
    workspace.write_text("z.txt", "z")
    workspace.write_text("nested/a.md", "a")
    (workspace.agent_dir / "ignored.json").write_text("{}", encoding="utf-8")

    listing = workspace.list_files()
    assert [item["path"] for item in listing["files"]] == ["nested/a.md", "z.txt"]
