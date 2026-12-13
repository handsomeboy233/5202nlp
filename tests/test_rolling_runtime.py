"""Offline checks for resuming, branching, and concurrent session writers."""

import hashlib
import json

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


def test_failed_update_blocks_finish_even_after_confirmation(source):
    scripts = {
        "lead": [
            batch(
                call("update_text", path="missing.txt", content="v1"),
                call("ask_human", question="Next?"),
                done(),
            ),
            batch(call("write_text", path="missing.txt", content="v2"), done()),
        ]
    }
    r = make(source, scripts=scripts)
    r.start_task("1")
    rid = r.step()["pending_request_id"]
    fresh = TeamRuntime.load(r.session_path, provider_factory=provider(scripts))
    assert fresh.reply(rid, "Continue")["status"] == "continue"
    assert not fresh.state["tasks"]["1"]["delivered"]
    assert fresh.step()["status"] == "delivered"
    assert (fresh.workspaces["lead"].agent_dir / "missing.txt").read_text() == "v2"


@pytest.mark.parametrize("approve", [True, False])
def test_failed_or_rejected_execution_requires_another_turn(source, approve):
    class Sandbox:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            return {"ok": False, "exit_code": 1, "timed_out": False}

    scripts = {
        "lead": [
            batch(
                call("execute_python", code="print(1)"), call("ask_human", question="Next?"), done()
            ),
            batch(done("Execution unavailable.")),
        ]
    }
    r = make(source, scripts=scripts, sandbox_factory=Sandbox, require_execution_approval=True)
    r.start_task("1")
    rid = r.step()["pending_request_id"]
    assert r.reply(rid, approve=approve, reject=not approve)["status"] == "waiting_human"
    fresh = TeamRuntime.load(r.session_path, provider_factory=provider(scripts))
    assert (
        fresh.reply(fresh.state["pending_human"]["request_id"], "Continue")["status"] == "continue"
    )
    assert fresh.step()["status"] == "delivered"


@pytest.mark.parametrize("fault", ["duplicate", "unicode"])
def test_invalid_batch_has_no_side_effects(source, fault):
    invalid = batch(
        call("write_text", path="invalid.txt", content="1"),
        done("bad" + chr(0xD800) if fault == "unicode" else "done"),
    )
    if fault == "duplicate":
        invalid["tool_calls"][1]["id"] = invalid["tool_calls"][0]["id"]
    r = make(source, scripts={"lead": [invalid]})
    r.start_task("1")
    assert r.step()["status"] == "failed"
    assert not (r.workspaces["lead"].agent_dir / "invalid.txt").exists()


def test_invalid_question_recorded_as_failed_tool(source):
    r = make(source, scripts={"lead": [batch(call("ask_human", question=""), done())]})
    r.start_task("1")
    assert r.step()["status"] == "continue"
    assert [
        (e.get("tool"), e["status"])
        for e in r.state["event_log"]
        if e["type"] == "tool_observation"
    ] == [("ask_human", "error"), ("finish_task", "error")]


@pytest.mark.parametrize("siblings", [True, False])
def test_blank_delegation_result_does_not_lose_work(source, siblings):
    jobs = [delegate(), delegate("editor")] if siblings else [delegate()]
    scripts = {
        "lead": [batch(*jobs), batch(done())],
        "checker": [{"role": "assistant", "content": "   "}, batch(done())],
        "editor": [batch(done())],
    }
    r = make(source, scripts=scripts)
    r.start_task("1")
    assert r.run()["status"] == ("failed" if siblings else "idle")
    fresh = TeamRuntime.load(r.session_path, provider_factory=provider(scripts))
    if siblings:
        fresh.retry_task("1", "Empty response")
    assert fresh.run()["status"] == "delivered"
    assert all(row["returned_at"] for row in fresh.list_subtasks())


@pytest.mark.parametrize("mode", ["direct", "after_question", "approval"])
def test_interrupted_execution_not_replayed_or_silently_skipped(source, mode):
    attempts = []

    class Interrupted:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            attempts.append(code)
            raise KeyboardInterrupt

    calls = [call("execute_python", code="print(1)"), done()]
    if mode == "after_question":
        calls.insert(0, call("ask_human", question="Proceed?"))
    scripts = {"lead": [batch(*calls), batch(done("should not run"))]}
    r = make(
        source,
        scripts=scripts,
        require_execution_approval=mode == "approval",
        sandbox_factory=Interrupted,
    )
    r.start_task("1")
    with pytest.raises(KeyboardInterrupt):
        if mode == "direct":
            r.step()
        else:
            rid = r.step()["pending_request_id"]
            r.reply(rid, "Proceed", approve=mode == "approval")
    with pytest.raises(TeamError) as err:
        r.send_human_message("unrelated message")
    assert err.value.code == "stale_session"
    fresh = TeamRuntime.load(
        r.session_path, provider_factory=provider(scripts), sandbox_factory=Interrupted
    )
    if mode == "approval":
        assert fresh.step()["status"] == "waiting_human"
        assert fresh.state["pending_human"]["execution_claimed_at"]
    else:
        assert fresh.step()["status"] == "failed"
        assert fresh.state["last_error"]["code"] == "interrupted_batch"
    assert attempts == ["print(1)"]
    assert fresh.state["budget"]["requests_used"] == 1


def test_provider_cannot_step_same_session_recursively(source):
    r = make(source)

    class Recursive:
        def respond(self, messages, tools):
            with pytest.raises(TeamError) as err:
                r.step()
            assert err.value.code == "session_busy"
            return batch(done())

    r.provider_factory = lambda *_: Recursive()
    r.start_task("1")
    assert r.step()["status"] == "delivered"
    assert r.state["budget"]["requests_used"] == 1


def test_recovered_wave_advances_own_failed_position(source):
    scripts = {
        "lead": [batch(delegate(), delegate("editor")), batch(done())],
        "checker": [{"finish_reason": "length"}, batch(done("checker recovered"))],
        "editor": [batch(done("editor done"))],
    }
    r = make(source, scripts=scripts, max_requests=8)
    r.start_task("1")
    r.step()
    assert r.step_wave()[0]["status"] == "failed"
    fresh = TeamRuntime.load(r.session_path, provider_factory=provider(scripts))
    fresh.retry_task("1", "Retry with larger cap", max_output_tokens=1024)
    assert [e["status"] for e in fresh.step_wave()] == ["subtask_completed", "subtask_completed"]
    assert fresh.step()["status"] == "delivered"


@pytest.mark.parametrize("action", ["question", "approval"])
def test_interrupted_batch_keeps_confirmed_results_for_explicit_retry(source, monkeypatch, action):
    executions = []
    received = []

    class Sandbox:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            executions.append(code)
            return {"ok": True, "exit_code": 0, "stdout": "previous-result-671"}

    class Capture:
        def respond(self, messages, tools):
            received.extend(messages)
            return batch(done())

    action_call = (
        call("ask_human", question="Where?")
        if action == "question"
        else call("execute_python", code="print(1)")
    )
    actions = batch(action_call, call("write_text", path="tail.txt", content="later"), done())
    r = make(
        source,
        scripts={"lead": [actions]},
        require_execution_approval=True,
        sandbox_factory=Sandbox,
    )
    r.start_task("1")
    rid = r.step()["pending_request_id"]

    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(r, "_process_batch", interrupt)
    with pytest.raises(KeyboardInterrupt):
        if action == "question":
            r.reply(rid, "Room D317")
        else:
            r.reply(rid, approve=True)
    recovered = TeamRuntime.load(
        r.session_path, provider_factory=lambda *_: Capture(), sandbox_factory=Sandbox
    )
    assert recovered.step()["status"] == "failed"
    assert recovered.step()["status"] == "failed"
    assert not received
    recovered.retry_task("1", "Reviewed the prior actions.")
    assert recovered.step()["status"] == "delivered"
    results = [m for m in received if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in results] == [c["id"] for c in actions["tool_calls"]]
    expected = "Room D317" if action == "question" else "previous-result-671"
    assert expected in results[0]["content"]
    assert all(json.loads(m["content"])["outcome"] == "unknown" for m in results[1:])
    assert executions == ([] if action == "question" else ["print(1)"])
    assert not (recovered.workspaces["lead"].agent_dir / "tail.txt").exists()
    assert all(
        expected not in str(a["messages"])
        for name, a in recovered.state["agents"].items()
        if name != "lead"
    )


@pytest.mark.parametrize("side", ["source", "target"])
@pytest.mark.parametrize("operation", ["force", "other_writer", "nested"])
def test_import_requires_current_exclusive_access_to_both_sessions(source, side, operation):
    from contextlib import nullcontext

    from nlp_agents.memory_transfer import reuse_validated_memory

    runs = {name: make(source, f"{name}/run.json") for name in ("source", "target")}
    store = runs["source"].memory_store("lead")
    record = store.add_candidate(
        source_task_id="1", lesson="Review hours", keywords=["hours"], evidence=["fixture"]
    )
    store.validate(record["id"], "checked")
    selected = runs[side]
    if operation == "force":
        make(source, f"{side}/run.json", force=True)
        lock = nullcontext()
        expected = "stale_session"
    else:
        owner = TeamRuntime.load(selected.session_path) if operation == "other_writer" else selected
        lock = owner._writer()
        expected = "session_busy"
    with lock, pytest.raises(TeamError) as error:
        reuse_validated_memory(runs["source"], runs["target"])
    assert error.value.code == expected
    assert not runs["target"].memory_store("lead").records()
    if operation != "force":
        assert reuse_validated_memory(runs["source"], runs["target"])["lead"] == 1


@pytest.mark.parametrize("approval", [False, True])
def test_unattended_docker_stays_read_only_on_cli_reload(source, approval):
    run = make(source, require_execution_approval=approval)
    for runtime in (run, TeamRuntime.load(run.session_path)):
        for sandbox in runtime.sandboxes.values():
            assert sandbox.read_only_workspace is (not approval)
            command = sandbox.build_command("nlp-regression")
            assert command[command.index("--mount") + 1].endswith(",readonly") is (not approval)


def test_web_policy_is_preserved_when_reloading_outside_web(source):
    from test_audit_regression import app_for

    app, record = app_for(source, {})
    web = app._load_runtime(record, with_factory=False)
    assert web.sandboxes["lead"].read_only_workspace
    cli = TeamRuntime.load(record.session_path)
    assert cli.sandboxes["lead"].read_only_workspace


def test_live_provider_factory_cannot_switch_models_within_a_session(source):
    sent = []

    class Substitute:
        model = "different"

        def respond(self, messages, tools):
            sent.append(1)
            return batch(done())

    run = make(source, provider_name="school", allow_live=True)
    run.state["provider"]["model"] = "original"
    run.provider_factory = lambda *_: Substitute()
    run.start_task("1")
    outcome = run.step()
    assert not sent
    assert outcome["status"] == "failed"
    assert run.state["tasks"]["1"]["error"]["code"] == "provider_mismatch"
    assert run.state["provider"]["model"] == "original"


def test_first_live_model_is_saved_before_the_transport_runs(source):
    seen = []

    class SyntheticGateway:
        model = "chosen-model"

        def respond(self, messages, tools):
            saved = TeamRuntime.load(run.session_path)
            seen.append(saved.state["provider"].get("model"))
            return batch(done())

    run = make(source, provider_name="school", allow_live=True)
    run.provider_factory = lambda *_: SyntheticGateway()
    run.start_task("1")
    run.step()
    assert seen == ["chosen-model"]
