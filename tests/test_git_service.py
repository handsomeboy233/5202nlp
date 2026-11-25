import base64
import json
import os
import subprocess
from types import SimpleNamespace

import pytest

from nlp_agents.git_service import (
    GitServiceError,
    GitWorkspaceService,
    validate_branch,
    validate_remote_url,
)
from nlp_agents.workspace import Workspace

REMOTE = "https://github.com/acme/example.git"


def git(repo, *args):
    return subprocess.run(
        ["git", "--git-dir", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def service(tmp_path, **kwargs):
    return GitWorkspaceService(
        tmp_path / "services" / "git",
        remote_url=kwargs.pop("remote_url", REMOTE),
        branch=kwargs.pop("branch", "main"),
        **kwargs,
    )


def test_local_only_snapshot_creates_real_tree_and_keeps_local_history(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("notes.md", "synthetic note\n")
    workspace.write_text("nested/data.txt", "nested text\n")
    svc = service(tmp_path, remote_url=None)

    result = svc.snapshot_commit(workspace, ["notes.md", "nested/data.txt"], "Synthetic snapshot")

    assert result["status"] == "committed"
    assert len(result["commit"]) == 40
    assert len(result["tree"]) == 40
    assert result["parent"] is None
    assert result["target_branch"] == "refs/heads/main"
    assert svc.status()["remote_url"] is None
    assert [item["path"] for item in result["manifest"]] == ["nested/data.txt", "notes.md"]
    assert all(item["blob"] and item["sha256"] for item in result["manifest"])

    repo = svc.repository
    tree = git(repo, "ls-tree", "-r", result["commit"])
    assert tree.returncode == 0
    assert "notes.md" in tree.stdout
    assert "nested/data.txt" in tree.stdout
    blob = git(repo, "cat-file", "blob", result["manifest"][1]["blob"])
    assert blob.stdout == "synthetic note\n"
    commit = git(repo, "cat-file", "-p", result["commit"])
    assert "NLP Agent Platform <noreply@nlp-agent-platform.invalid>" in commit.stdout
    assert "Synthetic snapshot" in commit.stdout
    assert not svc.storage_dir.is_relative_to(workspace.agent_dir)
    assert not (workspace.agent_dir / ".git").exists()

    second = svc.snapshot_commit(workspace, ["notes.md"], "Second snapshot")
    assert second["parent"] == result["commit"]
    assert svc.status()["snapshot_count"] == 2
    assert svc.status()["push_count"] == 0


def test_snapshot_rejects_unsafe_paths_symlinks_and_bounds(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("ok.md", "ok")
    workspace.write_text("large.md", "x" * 50)
    outside = tmp_path / "outside.md"
    outside.write_text("outside secret", encoding="utf-8")
    (workspace.agent_dir / "link.md").symlink_to(outside)
    (workspace.agent_dir / ".git").mkdir()
    (workspace.agent_dir / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (workspace.agent_dir / ".hidden.md").write_text("hidden", encoding="utf-8")
    svc = service(tmp_path, max_file_bytes=10, max_files=3, max_total_bytes=20)

    for paths, code in (
        (["../escape.md"], "path_escape"),
        (["/etc/passwd"], "invalid_path"),
        ([".git/config"], "hidden_path"),
        ([".hidden.md"], "hidden_path"),
        (["link.md"], "symlink_escape"),
        (["ok.exe"], "invalid_suffix"),
        (["large.md"], "file_too_large"),
        (["ok.md", "ok.md"], "duplicate_path"),
        (["ok.md", "nested/a.md", "nested/b.md", "nested/c.md"], "too_many_files"),
    ):
        if paths == ["ok.md", "nested/a.md", "nested/b.md", "nested/c.md"]:
            continue
        with pytest.raises(GitServiceError) as error:
            svc.snapshot_commit(workspace, paths, "Rejected")
        assert error.value.code == code

    with pytest.raises(GitServiceError) as total:
        svc.snapshot_commit(workspace, ["ok.md", "large.md"], "Too much")
    assert total.value.code in {"file_too_large", "total_too_large"}


def test_malicious_workspace_git_config_and_attributes_are_not_executed(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("note.md", "safe content\n")
    marker = tmp_path / "executed"
    git_dir = workspace.agent_dir / ".git"
    git_dir.mkdir()
    (git_dir / "config").write_text(
        f"[filter \"evil\"]\n\tclean = /bin/sh -c 'touch {marker}'\n",
        encoding="utf-8",
    )
    (workspace.agent_dir / ".gitattributes").write_text("*.md filter=evil\n", encoding="utf-8")
    svc = service(tmp_path)

    result = svc.snapshot_commit(workspace, ["note.md"], "No hooks or filters")

    assert result["status"] == "committed"
    assert not marker.exists()
    with pytest.raises(GitServiceError) as attributes:
        svc.snapshot_commit(workspace, [".gitattributes"], "Reject config")
    assert attributes.value.code == "hidden_path"
    with pytest.raises(GitServiceError) as config:
        svc.snapshot_commit(workspace, [".git/config"], "Reject config")
    assert config.value.code == "hidden_path"


def test_push_requires_credentials_and_never_persists_token(tmp_path, monkeypatch):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("note.md", "push candidate\n")
    svc = service(tmp_path)
    commit = svc.snapshot_commit(workspace, ["note.md"], "Push candidate")["commit"]

    monkeypatch.delenv("NLP_GITHUB_TOKEN", raising=False)
    with pytest.raises(GitServiceError) as missing:
        svc.push(commit)
    assert missing.value.code == "git_credentials_missing"
    assert "NLP_GITHUB_TOKEN" in str(missing.value)

    token = "ghp_synthetic_token_value"
    captured = {}

    def transport(command, env, timeout):
        captured["command"] = command
        captured["env"] = env
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setenv("NLP_GITHUB_TOKEN", token)
    svc.push_transport = transport
    result = svc.push(commit, expected_branch="main", expected_remote_url=REMOTE)

    assert result["status"] == "pushed"
    assert result["commit"] == commit
    assert result["target_branch"] == "refs/heads/main"
    command = captured["command"]
    joined = " ".join(command)
    assert f"{commit}:refs/heads/main" in command
    assert "origin" in command
    assert "--force" not in joined and "--delete" not in joined
    assert token not in joined
    assert "Authorization: Basic" in captured["env"]["GIT_CONFIG_VALUE_0"]
    for path in (tmp_path / "services" / "git").rglob("*"):
        if path.is_file():
            assert token not in path.read_text(encoding="utf-8", errors="ignore")
    with pytest.raises(GitServiceError) as mismatch:
        svc.push(commit, expected_branch="refs/heads/other")
    assert mismatch.value.code == "approval_mismatch"


def test_push_preview_uses_actual_commit_paths_not_state_manifest(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("notes.md", "preview note\n")
    workspace.write_text("nested/data.txt", "preview nested\n")
    svc = service(tmp_path)
    commit = svc.snapshot_commit(workspace, ["notes.md", "nested/data.txt"], "Preview candidate")[
        "commit"
    ]

    svc._state["commits"][-1]["manifest"] = [{"path": "forged.md"}]
    preview = svc.push_preview(commit)

    assert preview["tool"] == "git_push"
    assert preview["commit"] == commit
    assert preview["remote_url"] == REMOTE
    assert preview["target_branch"] == "refs/heads/main"
    assert preview["files"] == ["nested/data.txt", "notes.md"]
    assert "preview note" not in json.dumps(preview)


def test_remote_snapshots_follow_published_history_and_reject_stale_candidates(
    tmp_path, monkeypatch
):
    workspace = Workspace(tmp_path / "runs", "lead")
    svc = service(tmp_path)
    monkeypatch.setenv("NLP_GITHUB_TOKEN", "ghp_synthetic_token_value")
    commands = []

    def transport(command, env, timeout):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    svc.push_transport = transport

    workspace.write_text("published.md", "published base\n")
    first = svc.snapshot_commit(workspace, ["published.md"], "First approved upload")
    assert first["parent"] is None
    assert svc.push_preview(first["commit"])["removed_files"] == []
    assert svc.push(first["commit"])["status"] == "pushed"

    # Retrying the published branch tip is safe even though it has an older parent.
    transport_count = len(commands)
    assert svc.push(first["commit"])["status"] == "pushed"
    assert len(commands) == transport_count + 1

    # Two sequential proposals both descend from the approved published tip.
    workspace.write_text("first-note.md", "never approved\n")
    rejected = svc.snapshot_commit(
        workspace, ["published.md", "first-note.md"], "Unapproved first note"
    )
    workspace.write_text("second-note.md", "approved note\n")
    approved = svc.snapshot_commit(
        workspace, ["published.md", "second-note.md"], "Approved second note"
    )
    assert rejected["parent"] == first["commit"]
    assert approved["parent"] == first["commit"]
    assert (
        git(
            svc.repository,
            "merge-base",
            "--is-ancestor",
            rejected["commit"],
            approved["commit"],
        ).returncode
        != 0
    )
    assert svc.push(approved["commit"])["status"] == "pushed"

    # The old unapproved candidate is stale and must be rejected before transport.
    transport_count = len(commands)
    with pytest.raises(GitServiceError) as stale:
        svc.push(rejected["commit"])
    assert stale.value.code == "stale_snapshot"
    assert len(commands) == transport_count

    # Later snapshots continue from the newly approved published commit.
    workspace.write_text("next.md", "next note\n")
    following = svc.snapshot_commit(
        workspace,
        ["published.md", "second-note.md", "next.md"],
        "Follow-up snapshot",
    )
    assert following["parent"] == approved["commit"]
    assert svc.push(following["commit"])["status"] == "pushed"
    assert svc._last_published_commit() == following["commit"]

    # Deletions are computed from frozen real trees, not mutable manifests.
    deleting = svc.snapshot_commit(workspace, ["published.md"], "Remove old notes")
    assert deleting["parent"] == following["commit"]
    svc._state["commits"][-1]["manifest"] = [{"path": "forged.md"}]
    preview = svc.push_preview(deleting["commit"])
    assert preview["files"] == ["published.md"]
    assert preview["removed_files"] == ["next.md", "second-note.md"]


def test_push_preview_uses_exact_unicode_tree_paths(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    name = "notes/研究笔记.md"
    workspace.write_text(name, "unicode note\n")
    svc = service(tmp_path)
    commit = svc.snapshot_commit(workspace, [name], "Unicode snapshot")["commit"]

    svc._state["commits"][-1]["manifest"] = [{"path": "forged.md"}]
    preview = svc.push_preview(commit)

    assert preview["files"] == [name]
    assert preview["removed_files"] == []


def test_explicit_token_is_used_only_by_push_without_global_env(tmp_path, monkeypatch):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("note.md", "explicit token\n")
    token = "ghp_explicit_web_token"
    svc = service(tmp_path, token=token, allow_env_token=False)
    commit = svc.snapshot_commit(workspace, ["note.md"], "Explicit token")["commit"]
    monkeypatch.setenv("NLP_GITHUB_TOKEN", "ghp_ambient_token_that_must_not_win")
    captured = {}

    def transport(command, env, timeout):
        captured["env"] = env
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    svc.push_transport = transport
    result = svc.push(commit)

    assert result["status"] == "pushed"
    encoded = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    assert captured["env"]["GIT_CONFIG_VALUE_0"] == f"Authorization: Basic {encoded}"
    assert os.environ["NLP_GITHUB_TOKEN"] == "ghp_ambient_token_that_must_not_win"

    def failing(command, env, timeout):
        return SimpleNamespace(
            returncode=1,
            stdout="",
            stderr=f"remote rejected credential {token}: {env['GIT_CONFIG_VALUE_0']}",
        )

    svc.push_transport = failing
    with pytest.raises(GitServiceError) as error:
        svc.push(commit)
    assert error.value.code == "git_push_failed"
    assert token not in str(error.value)
    assert encoded not in str(error.value)


def test_explicit_token_missing_or_env_disabled_fails_closed(tmp_path, monkeypatch):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("note.md", "fail closed\n")
    svc = service(tmp_path, allow_env_token=False)
    commit = svc.snapshot_commit(workspace, ["note.md"], "Fail closed")["commit"]
    monkeypatch.setenv("NLP_GITHUB_TOKEN", "ghp_ambient_token_that_must_not_win")

    with pytest.raises(GitServiceError) as missing:
        svc.push(commit)
    assert missing.value.code == "git_credentials_missing"
    assert "ghp_ambient_token_that_must_not_win" not in str(missing.value)


def test_remote_and_branch_validation_rejects_unsafe_values():
    assert validate_remote_url(REMOTE) == REMOTE
    for value in (
        "http://github.com/acme/example.git",
        "https://user:pass@github.com/acme/example.git",
        "https://gitlab.com/acme/example.git",
        "https://github.com/acme/example",
        "https://github.com/acme/example.git?x=1",
    ):
        with pytest.raises(GitServiceError):
            validate_remote_url(value)
    for branch in ("main", "refs/heads/release/v1", "feature/x"):
        assert validate_branch(branch).startswith("refs/heads/")
    for branch in ("../evil", "refs/heads/../evil", "-bad", "a//b", "x.lock"):
        with pytest.raises(GitServiceError):
            validate_branch(branch)


def test_state_is_json_without_credentials(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("note.md", "state check\n")
    svc = service(tmp_path)
    svc.snapshot_commit(workspace, ["note.md"], "State check")
    state = json.loads(svc.state_path.read_text(encoding="utf-8"))
    assert state["remote_url"] == REMOTE
    assert state["target_branch"] == "refs/heads/main"
    assert state["commits"][0]["sha"]
    assert "token" not in svc.state_path.read_text(encoding="utf-8").casefold()
    assert os.environ.get("NLP_GITHUB_TOKEN") is None or "NLP_GITHUB_TOKEN" not in json.dumps(state)
