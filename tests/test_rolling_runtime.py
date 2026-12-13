"""Offline checks for resuming, branching, and concurrent session writers."""

import hashlib

import pytest
from test_audit_regression import batch, call, delegate, done, make, provider
from test_audit_regression import source as source  # noqa: PLC0414 - shared pytest fixture

from nlp_agents.team import TeamError, TeamRuntime


def test_new_reader_can_observe_but_cannot_step_during_inference(source):
    runtime = make(source)
    rejected = []

    class InFlight:
        def respond(self, messages, tools):
            other = TeamRuntime.load(
                runtime.session_path, provider_factory=provider({"lead": [batch(done())]})
            )
            assert other.state["budget"]["requests_used"] == 1
            try:
                other.step()
            except TeamError as exc:
                rejected.append(exc.code)
            return batch(done())

    runtime.provider_factory = lambda *_: InFlight()
    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"
    assert rejected == ["session_busy"]
    assert TeamRuntime.load(runtime.session_path).state["budget"]["requests_used"] == 1


def test_approval_cannot_be_rejected_during_execution(source):
    attempts = []

    class Running:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            observer = TeamRuntime.load(runtime.session_path)
            try:
                observer.reply(request_id, reject=True)
            except TeamError as exc:
                attempts.append(exc.code)
            return {"ok": True, "exit_code": 0, "timed_out": False}

    runtime = make(
        source,
        scripts={"lead": [batch(call("execute_python", code="print(1)"), done())]},
        sandbox_factory=Running,
        require_execution_approval=True,
    )
    runtime.start_task("1")
    request_id = runtime.step()["pending_request_id"]
    assert runtime.reply(request_id, approve=True)["status"] == "delivered"
    assert attempts == ["session_busy"]


@pytest.mark.parametrize("op", ["validate", "revoke"])
def test_stale_session_does_not_mutate_memory(source, op):
    r = make(source)
    r.start_task("1")
    r.step()
    r.accept_task("1", "verified independently")
    store = r.memory_store("lead")
    entry = store.add_candidate(
        source_task_id="1",
        lesson="Double check opening time",
        keywords=["Library"],
        evidence=["notice"],
    )
    if op == "revoke":
        r.validate_memory("lead", entry["id"], "reviewed")
    before = store.records()
    stale = TeamRuntime.load(r.session_path)
    r.start_task("2")
    with pytest.raises(TeamError) as err:
        getattr(stale, op + "_memory")("lead", entry["id"], "stale user decision")
    assert err.value.code == "stale_session"
    assert store.records() == before


@pytest.mark.parametrize("wave", [False, True])
def test_siblings_wait_for_explicit_retry_of_failed_child(source, wave):
    r = make(
        source,
        scripts={
            "lead": [batch(delegate(), delegate("editor"), delegate("clerk")), batch(done())],
            "checker": [{}, batch(done())],
            "editor": [batch(done())],
            "clerk": [batch(done())],
        },
    )
    r.start_task("1")
    r.step()
    assert r.step()["status"] == "failed"
    result = r.step_wave() if wave else [r.step()]
    assert [e["status"] for e in result] == ["failed"]
    assert r.state["budget"]["requests_used"] == 2
    r.retry_task("1", "Retry after invalid provider reply")
    assert r.run()["status"] == "delivered"


@pytest.mark.parametrize("limit", ["max_steps", "max_requests"])
def test_manual_step_preserves_unfinished_turn_at_budget_limit(source, limit):
    r = make(source, scripts={"lead": [batch(call("list_files")), batch(done())]}, **{limit: 1})
    r.start_task("1")
    assert r.step()["status"] == "continue"
    item = r.state["active_item"]
    assert item is not None
    assert r.step()["status"] == "budget_exhausted"
    saved = TeamRuntime.load(r.session_path).state
    assert saved["active_item"] == item
    assert saved["budget"]["requests_used"] == 1


def test_nested_jobs_with_same_role_return_separate_results(source):
    r = make(
        source,
        scripts={
            "lead": [batch(delegate(), delegate()), batch(done())],
            "checker": [batch(delegate("clerk")), batch(done("second")), batch(done("first"))],
            "clerk": [batch(done())],
        },
    )
    r.start_task("1")
    assert r.run()["status"] == "delivered"
    events = r.state["event_log"]
    requested = {e["event_id"] for e in events if e["type"] == "delegation"}
    completed = [e["delegation_id"] for e in events if e["type"] == "subtask_completed"]
    assert len(requested) == len(completed) == 3
    assert requested == set(completed)


def test_runtime_does_not_verify_symlinked_html_export(source):
    r = make(source)
    root = r.workspaces["lead"].agent_dir
    (root / "report.html").write_bytes(b"hello")
    (root / "alias.html").symlink_to("report.html")
    r.state["exports"] = [
        {"agent_id": "lead", "path": "alias.html", "sha256": hashlib.sha256(b"hello").hexdigest()}
    ]
    entry = next(e for e in r._artifact_manifest()["lead"] if e["path"] == "alias.html")
    assert not entry["hash_matches"]
