"""Offline contract checks. No real model, push, or access to existing workspaces."""

import json

import pytest

from nlp_agents.evaluation import evaluate
from nlp_agents.providers import CallBudget
from nlp_agents.team import ScriptedTeamProvider, TeamError, TeamRuntime
from nlp_agents.team_web import ChatApplication

SID = "scenario_1_library"
ROLES = ("lead", "checker", "editor", "clerk")


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "source"
    d = root / SID
    d.mkdir(parents=True)
    text = "# Scenario 1: Library\n\n| Agent ID | Role |\n|---|---|\n"
    text += "".join("| " + r + " | " + r.title() + " |\n" for r in ROLES)
    text += "".join(f"\n## {r.title()} ({r})\n\n```text\nAct as {r}.\n```\n" for r in ROLES)
    (d / "01_role_initialization.md").write_text(text)
    names = []
    for n in [1, 2]:
        names.append(f"0{n + 1}_task_{n}.md")
        (d / names[-1]).write_text(
            f"# Scenario 1, Task {n}: Task {n}\n\n```text\nLibrary test {n}\n```\n"
        )
    (root / "evaluation_suite.json").write_text(
        json.dumps({"name": "Review", "scenarios": {SID: names}})
    )
    return root


def call(name, **args):
    return (name, args)


def batch(*tools):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": f"id{n}-{k}",
                "type": "function",
                "function": {"name": k, "arguments": json.dumps(v)},
            }
            for n, (k, v) in enumerate(tools)
        ],
    }


def done(value="Delivered"):
    return call("finish_task", summary=value)


def delegate(to="checker"):
    return call("delegate_task", recipient=to, task="Independently check a short sentence.")


def provider(scripts):
    def factory(role, state, budget):
        return ScriptedTeamProvider(role, scripts.get(role, []), state)

    return factory


def make(source, path="run/session.json", scripts=None, **kw):
    return TeamRuntime.create(
        source.parent / path,
        source,
        SID,
        provider_factory=provider(scripts or {"lead": [batch(done())]}),
        **kw,
    )


def app_for(source, scripts):
    app = ChatApplication(
        source, source.parent / "app", allow_live=True, provider_factory=provider(scripts)
    )
    snap = app.create_session(
        {"profile": SID, "task": "Library test 1", "provider": "school", "max_requests": 4}
    )
    return app, app.records[snap["id"]]


def test_01_do_not_drop_queued_delegation_on_batch_finish(source):
    r = make(
        source,
        scripts={
            "lead": [batch(delegate(), done()), batch(done())],
            "checker": [batch(done("checked"))],
        },
    )
    r.start_task("1")
    r.run()
    assert (r.state["agents"]["checker"]["turns"], r.state["tasks"]["1"]["delivered"]) == (1, True)


def test_02_wait_for_nested_delegation_before_root_continuation(source):
    scripts = {
        "lead": [batch(delegate("checker"), delegate("editor")), batch(done())],
        "checker": [batch(done())],
        "editor": [batch(delegate("clerk")), batch(done())],
        "clerk": [batch(done())],
    }
    r = make(source, scripts=scripts)
    r.start_task("1")
    r.run()
    assert len([j for j in r.list_subtasks() if j["returned_at"]]) == 3


def test_03_event_status_should_reflect_failed_tool(source):
    r = make(source, scripts={"lead": [batch(call("read_text", path="missing.txt"))]})
    r.start_task("1")
    r.step()
    assert json.loads(r.state["agents"]["lead"]["messages"][-1]["content"])["code"] == "not_found"
    assert [e["status"] for e in r.state["event_log"] if e["type"] == "tool_observation"] == [
        "error"
    ]


def test_04_human_approval_is_not_execution_success(source):
    class Broken:
        image = "mock"

        def __init__(self, workspace):
            pass

        def run(self, code):
            return {
                "ok": False,
                "exit_code": 1,
                "timed_out": False,
                "stdout": "",
                "stderr": "error",
            }

    r = make(
        source,
        scripts={"lead": [batch(call("execute_python", code="raise ValueError()"))]},
        require_execution_approval=True,
        sandbox_factory=Broken,
    )
    r.start_task("1")
    pending = r.step()
    r.reply(pending["pending_request_id"], approve=True)
    assert [e["status"] for e in r.state["event_log"] if e["type"] == "tool_approval"] == [
        "approved"
    ]
    assert [e["status"] for e in r.state["event_log"] if e["type"] == "tool_observation"] == [
        "error"
    ]


def test_05_preserve_session_memory_isolation(source):
    a = make(source, "pair/A.json")
    a.start_task("1")
    assert a.step()["status"] == "delivered"
    a.accept_task("1", "Reviewed only in session A")
    row = a.memory_store("lead").add_candidate(
        source_task_id="1", lesson="SESSION_A_ONLY", keywords=["Library"], evidence=["example"]
    )
    a.validate_memory("lead", row["id"], "matched")
    b = make(source, "pair/B.json")
    b.start_task("1")
    assert "SESSION_A_ONLY" not in b._experience_context("lead", "1", b.state["queue"][0])


def test_06_same_folder_similarly_named_sessions_have_independent_files(source):
    a = make(source, "pair/A.1.json")
    a.workspaces["lead"].write_text("private.txt", "Only for first run")
    b = make(source, "pair/A_1.json")
    assert b.workspaces["lead"].list_files()["files"] == []


def test_07_reject_duplicate_stale_approval(source):
    calls = []

    class Recorder:
        image = "mock"

        def __init__(self, workspace):
            pass

        def run(self, code):
            calls.append(code)
            return {"ok": True, "exit_code": 0, "timed_out": False, "stdout": "", "stderr": ""}

    r = make(
        source,
        scripts={"lead": [batch(call("execute_python", code="print(7)"))]},
        require_execution_approval=True,
        sandbox_factory=Recorder,
    )
    r.start_task("1")
    pending = r.step()["pending_request_id"]
    second = TeamRuntime.load(r.session_path, sandbox_factory=Recorder)
    r.reply(pending, approve=True)
    try:
        second.reply(pending, approve=True)
    except TeamError:
        pass
    assert len(calls) == 1


def test_08_reserve_serial_cost_before_call(source):
    r = make(source)
    r.start_task("1")

    class Interrupted:
        def respond(self, messages, tools):
            raise KeyboardInterrupt()

    r.provider_factory = lambda *args: Interrupted()
    with pytest.raises(KeyboardInterrupt):
        r.step()
    after = TeamRuntime.load(r.session_path)
    assert after.state["budget"]["requests_used"] == 1
    assert after.state["tasks"]["1"]["requests_used"] == 1


def test_09_budget_should_not_replace_delivered_task_when_stepped_again(source):
    r = make(source, max_steps=1)
    r.start_task("1")
    assert r.step()["status"] == "delivered"
    r.step()
    assert r.state["tasks"]["1"]["status"] == "delivered"


def test_10_after_failure_do_not_reset_first_start_via_start_task(source):
    r = make(source, scripts={"lead": []})
    r.start_task("1")
    initial = r.state["tasks"]["1"]["started_at"]
    assert r.step()["status"] == "failed"
    try:
        r.start_task("1")
    except TeamError:
        pass
    assert r.state["tasks"]["1"]["started_at"] == initial


def test_11_reject_out_of_order_paired_start(source):
    r = make(source)
    with pytest.raises(TeamError):
        r.start_task("2")


def test_12_online_workbench_budget_terminal_persisted(source):
    app, rec = app_for(
        source, {"lead": [batch(call("count_words", text="ping")) for _ in range(4)]}
    )
    rt = app._load_runtime(rec, with_factory=True)
    rec.job["max_steps"] = 4
    status, _error = app._run_auto_worker(rec, rt)
    assert status == "error"
    state = json.loads(rec.session_path.read_text())
    assert state["budget"]["requests_used"] == 4
    assert state["tasks"]["1"]["status"] == "budget_exhausted"
    assert state["budget"]["exhausted"]


def test_13_accepted_text_integrity_can_be_checked(source):
    r = make(
        source,
        scripts={"lead": [batch(call("write_text", path="target.txt", content="v1"), done())]},
    )
    r.start_task("1")
    r.step()
    r.accept_task("1", "I read v1.")
    r.workspaces["lead"].update_text("target.txt", "v2")
    report = evaluate(source, [r.session_path])
    row = report["scenarios"][0]["session"]["artifacts"]["lead"][0]
    assert row["hash_matches"] is False or row["hash_matches"] is None


def test_14_python_deliverable_in_report_manifest(source):
    r = make(source)
    r.workspaces["lead"].write_python("demo.py", "print(1)")
    report = evaluate(source, [r.session_path])
    assert any(
        item["path"] == "demo.py" for item in report["scenarios"][0]["session"]["artifacts"]["lead"]
    )


def test_15_validated_chinese_only_query(source):
    r = make(source)
    store = r.memory_store("lead")
    row = store.add_candidate(
        source_task_id="1", lesson="核对来源", keywords=["预约"], evidence=["前一轮"]
    )
    store.validate(row["id"], "valid")
    assert len(store.search("群组需要预约一个会议室")) == 1


def test_16_total_usage_cannot_be_inferred_from_one_complete_and_one_partial_response():
    budget = CallBudget()
    budget.start_request()
    budget.record_usage({"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3})
    budget.start_request()
    budget.record_usage({"prompt_tokens": 10})
    assert budget.usage["unknown_calls"] > 0 or budget.usage["total_tokens"] is None


def test_17_web_an_independent_unstarted_task_is_still_not_run(source):
    app, rec = app_for(source, {"lead": [batch(done())]})
    rt = app._load_runtime(rec, with_factory=True)
    assert rt.step()["status"] == "delivered"
    rt.accept_task("1", "Reviewed")
    report = evaluate(source, [rec.session_path])
    assert [t["status"] for t in report["tasks"]] == ["ACCEPTED", "NOT_RUN"]


def test_18_only_owner_and_recipient_see_handoff_filename(source):
    app, rec = app_for(
        source,
        {
            "lead": [
                batch(
                    call("write_text", path="restricted-note.txt", content="PRIVATE_BODY"),
                    call("publish_artifact", path="restricted-note.txt", recipients=["checker"]),
                )
            ]
        },
    )
    rt = app._load_runtime(rec, with_factory=True)
    rt.step()
    assert "restricted-note.txt" in json.dumps(app.snapshot(rec, "lead"))
    for channel in ["group", "editor"]:
        visible = json.dumps(app.snapshot(rec, channel))
        assert "PRIVATE_BODY" not in visible
        assert "restricted-note.txt" not in visible


def test_19_human_verdict_notes_not_in_unrelated_channels(source):
    app, rec = app_for(source, {"lead": [batch(done())]})
    rt = app._load_runtime(rec, with_factory=True)
    rt.step()
    rt.accept_task("1", "PRIVATE_REVIEW_NOTE")
    for channel in ["group", "editor"]:
        assert "PRIVATE_REVIEW_NOTE" not in json.dumps(app.snapshot(rec, channel))


def test_20_unchanged_approval_restarts_do_not_replay(source):
    r = make(source, scripts={"lead": [batch(call("ask_human", question="Which day?"), done())]})
    r.start_task("1")
    req = r.step()["pending_request_id"]
    a = TeamRuntime.load(r.session_path)
    assert a.reply(req, "Monday")["status"] == "delivered"
    b = TeamRuntime.load(r.session_path)
    with pytest.raises(TeamError):
        b.reply(req, "Tuesday")
    assert b.state["tasks"]["1"]["status"] == "delivered"


def test_21_private_conversation_content_stays_out_of_other_roles(source):
    r = make(source)
    r.start_task("1")
    r.send_human_message("PRIVATE_MARKER", "checker")
    r.send_human_message("PUBLIC_MARKER")
    for role in ROLES:
        messages = json.dumps(r._provider_messages(role))
        assert ("PRIVATE_MARKER" in messages) == (role == "checker")
        assert "PUBLIC_MARKER" in messages


def test_22_separate_root_dirs_isolate_roles_and_files(source):
    a = make(source, "a/session.json")
    b = make(source, "b/session.json")
    a.workspaces["lead"].write_text("a.md", "one")
    assert not b.workspaces["lead"].list_files()["files"]
    assert not a.workspaces["checker"].list_files()["files"]
    assert a.memory_store("lead").path != b.memory_store("lead").path


def test_23_parallel_wave_children_return_before_parent(source):
    scripts = {
        "lead": [batch(delegate("checker"), delegate("editor")), batch(done())],
        "checker": [batch(done("direct result"))],
        "editor": [batch(delegate("clerk")), batch(done("nested branch done"))],
        "clerk": [batch(done("nested result"))],
    }
    r = make(source, scripts=scripts)
    r.collaborative_mode = True
    r.start_task("1")
    for _ in range(5):
        r.step_wave(3)
        if r.state["tasks"]["1"]["delivered"]:
            break
    assert r.state["tasks"]["1"]["delivered"]
    assert len([j for j in r.list_subtasks() if j["returned_at"]]) == 3
    assert r.state["budget"]["requests_used"] == 6


def test_24_parallel_responses_to_the_same_approval(source):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    attempts = []

    class SideEffect:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            attempts.append(code)
            return {"ok": True, "exit_code": 0, "timed_out": False}

    r = make(
        source,
        scripts={"lead": [batch(call("execute_python", code="print(8)"), done())]},
        sandbox_factory=SideEffect,
        require_execution_approval=True,
    )
    r.start_task("1")
    rid = r.step()["pending_request_id"]
    gate = Barrier(2)

    def reply(_):
        a = TeamRuntime.load(r.session_path, sandbox_factory=SideEffect)
        gate.wait(timeout=4)
        try:
            return a.reply(rid, approve=True)["status"]
        except TeamError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        states = list(pool.map(reply, range(2)))
    assert attempts == ["print(8)"]
    assert states.count("delivered") == 1
    assert TeamRuntime.load(r.session_path).state["tasks"]["1"]["status"] == "delivered"


def test_25_approval_process_interrupted_after_effect(source):
    attempts = []

    class Interrupted:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            attempts.append(code)
            raise KeyboardInterrupt()

    r = make(
        source,
        scripts={"lead": [batch(call("execute_python", code="print(9)"))]},
        sandbox_factory=Interrupted,
        require_execution_approval=True,
    )
    r.start_task("1")
    rid = r.step()["pending_request_id"]
    with pytest.raises(KeyboardInterrupt):
        r.reply(rid, approve=True)
    resumed = TeamRuntime.load(r.session_path, sandbox_factory=Interrupted)
    try:
        resumed.reply(rid, approve=True)
    except (TeamError, KeyboardInterrupt):
        pass
    assert attempts == ["print(9)"]


def test_26_model_attempt_count_between_two_independent_cli_loads(source):
    calls = []

    class FakeProvider:
        def respond(self, messages, tools):
            calls.append(1)
            return batch(done())

    def fake(*args):
        return FakeProvider()

    r = make(source, max_requests=1)
    r.start_task("1")
    a, b = [TeamRuntime.load(r.session_path, provider_factory=fake) for _ in range(2)]
    assert a.step()["status"] == "delivered"
    try:
        b.step()
    except TeamError:
        pass
    assert len(calls) == 1


def test_27_force_reset_does_not_adopt_private_files_or_lessons(source):
    r = make(source)
    r.workspaces["lead"].write_text("secret.md", "private")
    r.memory_store("lead").add_candidate(
        source_task_id="1", lesson="Old lesson", keywords=["test"], evidence=["old"]
    )
    new = make(source, force=True)
    assert not new.workspaces["lead"].list_files()["files"]
    assert not new.memory_store("lead").records()


def test_28_explicit_same_parent_transfer_still_requires_a_matching_role(source):
    from nlp_agents.memory_transfer import MemoryTransferError, reuse_validated_memory

    a = make(source, "one/A.json")
    b = make(source, "one/B.json")
    store = a.memory_store("lead")
    item = store.add_candidate(
        source_task_id="1", lesson="Review hours", keywords=["hours"], evidence=["results"]
    )
    store.validate(item["id"], "evidence")
    assert not b.memory_store("lead").records()
    assert reuse_validated_memory(a, b)["lead"] == 1
    assert len(b.memory_store("lead").records()) == 1
    b.state["scenario"]["roles"][0]["prompt"] = "A different role."
    with pytest.raises(MemoryTransferError):
        reuse_validated_memory(a, b)


def test_29_english_keyword_does_not_hit_an_unrelated_substring(source):
    store = make(source).memory_store("lead")
    item = store.add_candidate(
        source_task_id="1", lesson="Check AI output", keywords=["AI"], evidence=["test"]
    )
    store.validate(item["id"], "checked")
    assert not store.search("Book a chair")
    assert store.search("Check an AI result")


def test_30_exact_prompt_web_partial_run_and_strict_source_check(source):
    from nlp_agents.evaluation import EvaluationError

    app, rec = app_for(source, {"lead": [batch(done())]})
    rt = app._load_runtime(rec, with_factory=True)
    assert "Library test 2" not in json.dumps(rt._provider_messages("lead"))
    altered = source / SID / "03_task_2.md"
    altered.write_text(altered.read_text().replace("Library test 2", "another task"))
    with pytest.raises(EvaluationError):
        evaluate(source, [rec.session_path])


def test_31_review_baseline_detects_deleted_python_and_changed_text(source):
    r = make(source)
    w = r.workspaces["lead"]
    w.write_text("file.txt", "initial")
    w.write_python("entry.py", "print(7)")
    r.start_task("1")
    assert r.step()["status"] == "delivered"
    r.accept_task("1", "Checked both files")

    def records():
        items = evaluate(source, [r.session_path])["scenarios"][0]["session"]["artifacts"]["lead"]
        return {i["path"]: i["hash_matches"] for i in items}

    assert records() == {"file.txt": True, "entry.py": True}
    (w.agent_dir / "entry.py").unlink()
    w.update_text("file.txt", "later")
    assert records() == {"file.txt": False, "entry.py": False}


def test_32_unreviewed_files_do_not_claim_verified_hashes(source):
    r = make(source)
    r.workspaces["lead"].write_text("draft.txt", "draft")
    row = evaluate(source, [r.session_path])["scenarios"][0]["session"]["artifacts"]["lead"][0]
    assert row["hash_matches"] is None


def test_33_do_not_lose_terminal_status_at_step_limit(source):
    r = make(
        source,
        max_steps=1,
        max_requests=3,
        scripts={"lead": [batch(call("count_words", text="hello"))]},
    )
    r.start_task("1")
    r.run()
    loaded = TeamRuntime.load(r.session_path)
    assert loaded.state["tasks"]["1"]["status"] == "budget_exhausted"
    assert loaded.state["budget"]["requests_used"] == 1


def test_34_finish_should_not_discard_later_calls_in_same_batch(source):
    r = make(
        source,
        scripts={
            "lead": [
                batch(done("early"), call("write_text", path="final.txt", content="done")),
                batch(done()),
            ]
        },
    )
    r.start_task("1")
    r.run()
    assert r.state["tasks"]["1"]["delivered"]
    assert (r.workspaces["lead"].agent_dir / "final.txt").is_file()


def test_35_budget_should_not_replace_approved_completed_task_after_reload(source):
    r = make(
        source,
        max_steps=1,
        max_requests=1,
        scripts={"lead": [batch(call("ask_human", question="Ready?"), done())]},
    )
    r.start_task("1")
    rid = r.step()["pending_request_id"]
    resumed = TeamRuntime.load(r.session_path)
    assert resumed.reply(rid, "Ready.")["status"] == "delivered"
    resumed.step_wave()
    assert TeamRuntime.load(r.session_path).state["tasks"]["1"]["status"] == "delivered"


def test_36_malformed_review_baseline_is_rejected_gracefully(source):
    from nlp_agents.evaluation import EvaluationError

    r = make(source)
    r.start_task("1")
    r.step()
    r.accept_task("1", "Printed")
    state = json.loads(r.session_path.read_text())
    state["tasks"]["1"]["reviewed_files"] = {"lead": [{"path": "file.txt", "sha256": 42}]}
    r.session_path.write_text(json.dumps(state))
    with pytest.raises(EvaluationError):
        evaluate(source, [r.session_path])


@pytest.mark.parametrize("reload", [False, True])
def test_multiple_unfinished_siblings_both_progress_on_each_wave(source, reload):
    scripts = {
        "lead": [batch(delegate(), delegate("editor")), batch(done())],
        "checker": [batch(call("list_files")), batch(call("list_files")), batch(done("A"))],
        "editor": [batch(call("list_files")), batch(call("list_files")), batch(done("B"))],
    }
    run = make(source, scripts=scripts, max_requests=8)
    run.start_task("1")
    assert run.step()["status"] == "continue"
    for _ in range(2):
        result = run.step_wave()
        assert [item["agent_id"] for item in result] == ["checker", "editor"]
        assert [item["status"] for item in result] == ["continue", "continue"]
        if reload:
            run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
        assert run.state["active_item"] is None
        assert [item["recipient"] for item in run.state["queue"]] == ["checker", "editor"]
    assert [item["status"] for item in run.step_wave()] == ["subtask_completed"] * 2
    assert [item["recipient"] for item in run.state["queue"]] == ["lead"]
    assert run.step()["status"] == "delivered"
    assert run.state["budget"]["requests_used"] == 8
