"""POSIX privacy checks use a non-restrictive host umask and synthetic records."""

import os

import pytest
from test_audit_regression import make
from test_audit_regression import source as source  # noqa: PLC0414 - shared pytest fixture

from nlp_agents import git_service, web_research
from nlp_agents.team import _atomic_write_bytes

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX mode bits")


@pytest.fixture
def private_paths(source):
    previous = os.umask(0o022)
    try:
        runtime = make(source)
        runtime.start_task("1")
        store = runtime.memory_store("lead")
        store.add_candidate(
            source_task_id="1", lesson="private", keywords=["review"], evidence=["fixture"]
        )
        transcript = runtime.session_path.with_suffix(".md")
        runtime.export_markdown(transcript)
        published = runtime.service_root / "artifacts" / "demo.txt"
        _atomic_write_bytes(published, b"private", read_only=True)
        git = runtime.service_root / "git" / "meta.json"
        web = runtime.service_root / "web" / "usage.json"
        git_service._atomic_write(git, "{}")
        web_research._atomic_write(web, "{}")
        return {
            "session": runtime.session_path,
            "transcript": transcript,
            "workspaces": runtime.workspaces["lead"].agent_dir.parent,
            "memory": store.path,
            "memory_dir": store.path.parent,
            "published": published,
            "git": git,
            "web": web,
        }
    finally:
        os.umask(previous)


@pytest.mark.parametrize(
    "name", ["session", "transcript", "workspaces", "memory", "memory_dir", "published", "git", "web"]
)
def test_session_files_are_private_even_with_a_standard_host_umask(private_paths, name):
    path = private_paths[name]
    mode = path.stat().st_mode & 0o777
    assert mode == (0o700 if path.is_dir() else 0o400 if name == "published" else 0o600)


def test_direct_workspace_and_session_lock_are_owner_only(tmp_path, private_paths):
    from nlp_agents.workspace import Workspace

    previous = os.umask(0o022)
    try:
        workspace = Workspace(tmp_path / "separate", "reviewer")
    finally:
        os.umask(previous)
    session = private_paths["session"]
    assert session.with_name(f".{session.name}.lock").stat().st_mode & 0o777 == 0o600
    assert workspace.root.stat().st_mode & 0o777 == 0o700
    assert workspace.agent_dir.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("action", ["write_text", "update_text"])
@pytest.mark.parametrize("fault", ["fsync", "replace"])
def test_text_save_fault_keeps_the_previous_draft(tmp_path, monkeypatch, action, fault):
    from nlp_agents.workspace import Workspace, WorkspaceError

    workspace = Workspace(tmp_path, "editor")
    workspace.write_text("draft.md", "previous\n")

    def fail(*args):
        raise OSError("synthetic storage failure")

    monkeypatch.setattr(os, fault, fail)
    with pytest.raises(WorkspaceError) as caught:
        getattr(workspace, action)("draft.md", "new text\n")
    assert caught.value.code == "io_error"
    assert workspace.read_text("draft.md")["content"] == "previous\n"
    assert [p.name for p in workspace.agent_dir.iterdir()] == ["draft.md"]


@pytest.mark.parametrize("action", ["write_text", "update_text"])
def test_private_text_saves_do_not_alter_another_link_to_the_previous_version(tmp_path, action):
    from nlp_agents.workspace import Workspace

    workspace = Workspace(tmp_path, "editor")
    previous = os.umask(0o022)
    try:
        workspace.write_text("draft.md", "v1")
        draft = workspace.agent_dir / "draft.md"
        backup = tmp_path / "backup.md"
        backup.hardlink_to(draft)
        getattr(workspace, action)("draft.md", "改稿\n")
        assert backup.read_text() == "v1"
        assert draft.read_bytes() == "改稿\n".encode()
        assert draft.stat().st_mode & 0o777 == 0o600
    finally:
        os.umask(previous)
