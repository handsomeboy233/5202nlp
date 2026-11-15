import json
import os

import pytest

from nlp_agents.collaboration import (
    CollaborationBus,
    CollaborationError,
    run_two_agent_demo,
)
from nlp_agents.workspace import Workspace, WorkspaceError


class FakeDockerSandbox:
    image = "fake:latest"

    def __init__(self, coder_workspace, result=None):
        self.coder_workspace = coder_workspace
        self.calls = []
        self.result = result

    def run(self, code):
        self.calls.append(code)
        if self.result is not None:
            return self.result
        self.coder_workspace.write_text("result.txt", "Docker sandbox delegation works.\n")
        self.coder_workspace.write_text("private-coder-note.txt", "This file stays private.\n")
        return {
            "image": self.image,
            "exit_code": 0,
            "stdout": "result.txt written\n",
            "stderr": "",
            "timed_out": False,
            "truncated": False,
            "duration_seconds": 0.01,
        }


def make_bus(tmp_path, **kwargs):
    bus = CollaborationBus(**kwargs)
    workspaces = {agent_id: Workspace(tmp_path / "runs", agent_id) for agent_id in ("a", "b", "c")}
    for agent_id, workspace in workspaces.items():
        bus.register(agent_id, workspace)
    return bus, workspaces


def publish_example(bus, workspaces):
    workspaces["a"].write_text("result.txt", "alpha beta gamma delta\n")
    return bus.publish_artifact("a", "result.txt", ["b"])


def test_full_two_agent_fixture_imports_only_the_published_artifact(tmp_path):
    coordinator = Workspace(tmp_path / "runs", "coordinator")
    coder = Workspace(tmp_path / "runs", "coder")
    sandbox = FakeDockerSandbox(coder)

    result = run_two_agent_demo(coordinator, coder, sandbox)

    assert result["verified"] is True
    assert result["status"] == "ok"
    assert result["fixture"] is True
    assert result["autonomous"] is False
    assert result["mode"] == "offline"
    assert result["model_calls"] == 2
    assert sandbox.calls and "result.txt" in sandbox.calls[0]

    event_types = [event["type"] for event in result["events"]]
    assert event_types == [
        "task",
        "artifact_published",
        "message",
        "artifact_imported",
        "message",
    ]
    for event in result["events"]:
        assert {"type", "sender", "recipient", "task_id", "status"} <= set(event)
    assert result["events"][0] == {
        "type": "task",
        "sender": "coordinator",
        "recipient": "coder",
        "task_id": "task-1",
        "status": "assigned",
        "task": result["task"],
        "depth": 0,
        "hop": 1,
    }

    published = result["artifacts"]["published"]
    assert published["owner"] == "coder"
    assert published["path"] == "result.txt"
    assert published["type"] == "text/plain"
    assert published["size_bytes"] == len(b"Docker sandbox delegation works.\n")
    assert published["authorized_importers"] == ["coordinator"]
    assert result["artifacts"]["import"] == {
        "path": "imports/result.txt",
        "present": True,
    }
    assert result["artifacts"]["summary"]["present"] is True

    coordinator_files = {item["path"] for item in coordinator.list_files()["files"]}
    assert coordinator_files == {"imports/result.txt", "summary.md"}
    assert "result.txt" not in coordinator_files
    assert "private-coder-note.txt" not in coordinator_files
    coder_files = {item["path"] for item in coder.list_files()["files"]}
    assert coder_files == {"result.txt", "private-coder-note.txt"}
    assert "summary.md" not in coder_files

    summary = coordinator.read_text("summary.md")["content"]
    assert "Task ID: task-1" in summary
    assert "Verified word count: 4" in summary
    assert published["sha256"] in summary
    assert all(check["passed"] for check in result["checks"])

    # Private provider messages are not leaked into the shared event trace.
    encoded_events = json.dumps(result["events"])
    assert "Fixture coder" not in encoded_events
    assert result["inboxes"]["coordinator"]
    assert result["inboxes"]["coder"]
    assert result["inboxes"]["coordinator"][0]["type"] == "artifact_published"
    assert result["inboxes"]["coder"][0]["type"] == "task"


def test_sandbox_failure_is_reported_with_events_and_no_artifact(tmp_path):
    coordinator = Workspace(tmp_path / "runs", "coordinator")
    coder = Workspace(tmp_path / "runs", "coder")
    sandbox = FakeDockerSandbox(
        coder,
        result={
            "image": "fake:latest",
            "exit_code": 125,
            "stdout": "",
            "stderr": "Unable to find image locally",
            "timed_out": False,
            "truncated": False,
            "error": "Docker image 'fake:latest' is not available locally. Run: docker pull fake:latest",
            "code": "image_unavailable",
        },
    )

    result = run_two_agent_demo(coordinator, coder, sandbox)

    assert result["verified"] is False
    assert result["status"] == "failed"
    assert result["code"] == "image_unavailable"
    assert "docker pull" in result["error"]
    assert [event["type"] for event in result["events"]] == ["task"]
    assert result["artifacts"]["published"] is None
    assert result["artifacts"]["import"]["present"] is False
    assert result["checks"][0] == {"name": "delegation_completed", "passed": False}


def test_unknown_self_cyclic_depth_and_hop_delegation_are_rejected(tmp_path):
    bus, _ = make_bus(tmp_path, max_depth=1, max_hops=1)

    with pytest.raises(CollaborationError) as unknown:
        bus.delegate_task("a", "ghost", "task")
    assert unknown.value.code == "unknown_agent"

    with pytest.raises(CollaborationError) as unknown_sender:
        bus.delegate_task("ghost", "b", "task")
    assert unknown_sender.value.code == "unknown_agent"

    with pytest.raises(CollaborationError) as self_delegation:
        bus.delegate_task("a", "a", "task")
    assert self_delegation.value.code == "self_delegation"

    with pytest.raises(CollaborationError) as cyclic:
        bus.delegate_task("b", "a", "task", chain=("a", "b"))
    assert cyclic.value.code == "cyclic_delegation"

    with pytest.raises(CollaborationError) as too_deep:
        bus.delegate_task("a", "b", "task", depth=1)
    assert too_deep.value.code == "delegation_depth"

    event = bus.delegate_task("a", "b", "first task")
    assert event["status"] == "assigned"
    with pytest.raises(CollaborationError) as too_many_hops:
        bus.delegate_task("a", "c", "second task")
    assert too_many_hops.value.code == "delegation_hops"


def test_nested_delegation_scope_detects_cycles_without_manual_chain(tmp_path):
    bus, _ = make_bus(tmp_path)

    with bus.delegation("a", "b", "root task"):
        allowed = bus.delegate_task("b", "c", "nested task", chain=("a", "b"))
        assert allowed["sender"] == "b"
        with pytest.raises(CollaborationError) as cyclic:
            bus.delegate_task("b", "a", "cycle task")
    assert cyclic.value.code == "cyclic_delegation"


def test_unknown_and_duplicate_agents_are_rejected(tmp_path):
    bus = CollaborationBus()
    workspace = Workspace(tmp_path / "runs", "agent-a")
    bus.register("agent-a", workspace)

    with pytest.raises(CollaborationError) as duplicate:
        bus.register("agent-a", workspace)
    assert duplicate.value.code == "duplicate_agent"

    with pytest.raises(CollaborationError) as mismatch:
        bus.register("other", workspace)
    assert mismatch.value.code == "agent_mismatch"

    with pytest.raises(CollaborationError) as inbox:
        bus.inbox("ghost")
    assert inbox.value.code == "unknown_agent"


def test_messages_route_only_to_the_recipient_inbox(tmp_path):
    bus, _ = make_bus(tmp_path)
    event = bus.send_message("a", "b", "task-1", "working", "private note")

    assert event["type"] == "message"
    assert bus.inbox("b") == [event]
    assert bus.inbox("a") == []
    assert bus.inbox("c") == []


def test_artifact_import_requires_explicit_authorization(tmp_path):
    bus, workspaces = make_bus(tmp_path)
    descriptor = publish_example(bus, workspaces)

    with pytest.raises(CollaborationError) as unauthorized:
        bus.import_artifact("c", descriptor)
    assert unauthorized.value.code == "unauthorized_artifact"

    imported = bus.import_artifact("b", descriptor)
    assert imported["target_path"] == "result.txt"
    assert workspaces["b"].read_text("result.txt")["content"] == "alpha beta gamma delta\n"
    assert workspaces["c"].list_files()["files"] == []
    assert bus.events[-1]["type"] == "artifact_imported"
    assert bus.events[-1]["sender"] == "a"
    assert bus.events[-1]["recipient"] == "b"


def test_artifact_owner_cannot_authorize_itself_and_unknown_importers_fail(tmp_path):
    bus, workspaces = make_bus(tmp_path)
    workspaces["a"].write_text("result.txt", "alpha\n")

    with pytest.raises(CollaborationError) as itself:
        bus.publish_artifact("a", "result.txt", ["a"])
    assert itself.value.code == "artifact_self_import"

    with pytest.raises(CollaborationError) as unknown:
        bus.publish_artifact("a", "result.txt", ["ghost"])
    assert unknown.value.code == "unknown_agent"

    with pytest.raises(CollaborationError) as empty:
        bus.publish_artifact("a", "result.txt", [])
    assert empty.value.code == "invalid_importers"


def test_artifact_descriptor_tampering_is_rejected(tmp_path):
    bus, workspaces = make_bus(tmp_path)
    descriptor = publish_example(bus, workspaces)
    tampered = dict(descriptor)
    tampered["sha256"] = "0" * 64

    with pytest.raises(CollaborationError) as integrity:
        bus.import_artifact("b", tampered)
    assert integrity.value.code == "artifact_integrity"

    with pytest.raises(CollaborationError) as unknown:
        bus.import_artifact("b", "artifact-does-not-exist")
    assert unknown.value.code == "unknown_artifact"


def test_artifact_paths_and_import_targets_reject_escapes(tmp_path):
    bus, workspaces = make_bus(tmp_path)
    workspaces["a"].write_text("result.txt", "alpha\n")
    descriptor = bus.publish_artifact("a", "result.txt", ["b"])

    with pytest.raises(CollaborationError) as target_escape:
        bus.import_artifact("b", descriptor, target_path="../escape.txt")
    assert target_escape.value.code == "artifact_path_escape"

    with pytest.raises(CollaborationError) as bad_suffix:
        bus.import_artifact("b", descriptor, target_path="imports/result.json")
    assert bad_suffix.value.code == "invalid_artifact_type"

    with pytest.raises(CollaborationError) as publish_escape:
        bus.publish_artifact("a", "../outside.txt", ["b"])
    assert publish_escape.value.code == "artifact_path_escape"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_symlinked_artifact_escape_is_rejected(tmp_path):
    bus, workspaces = make_bus(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("host secret", encoding="utf-8")
    os.symlink(outside, workspaces["a"].agent_dir / "leak.txt")

    with pytest.raises(WorkspaceError) as escape:
        bus.publish_artifact("a", "leak.txt", ["b"])
    assert escape.value.code == "path_escape"


def test_artifact_size_limit_is_enforced(tmp_path):
    bus = CollaborationBus(max_artifact_bytes=4)
    workspace = Workspace(tmp_path / "runs", "a")
    other = Workspace(tmp_path / "runs", "b")
    bus.register("a", workspace)
    bus.register("b", other)
    workspace.write_text("result.txt", "12345")

    with pytest.raises(CollaborationError) as oversized:
        bus.publish_artifact("a", "result.txt", ["b"])
    assert oversized.value.code == "artifact_too_large"


def test_invalid_task_and_message_payloads_are_rejected(tmp_path):
    bus, _ = make_bus(tmp_path)

    with pytest.raises(CollaborationError) as empty:
        bus.delegate_task("a", "b", "")
    assert empty.value.code == "invalid_task"

    with pytest.raises(CollaborationError) as task_id:
        bus.delegate_task("a", "b", "task", "bad task id")
    assert task_id.value.code == "invalid_task_id"

    with pytest.raises(CollaborationError) as status:
        bus.send_message("a", "b", "task-1", "", "content")
    assert status.value.code == "invalid_status"
