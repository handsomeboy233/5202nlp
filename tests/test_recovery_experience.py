"""Private retrieval after a tool failure, using synthetic roles and offline responses."""

import json

import pytest
from test_audit_regression import batch, call, done, make, provider
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents.team import TeamRuntime


def lesson(run, tag, text, *, role="lead", validate=True):
    store = run.memory_store(role)
    record = store.add_candidate(
        source_task_id="1", lesson=text, keywords=[tag], evidence=["reviewed fixture"]
    )
    if validate:
        store.validate(record["id"], "checked failure")
    return record["id"]


def test_missing_file_retrieves_only_reviewed_advice_for_one_turn_after_reload(source):
    scripts = {
        "lead": [
            batch(call("read_text", path="secret-path.md")),
            batch(call("write_text", path="draft.md", content="ok")),
            batch(done()),
        ]
    }
    run = make(source, scripts=scripts)
    lesson(run, "read_text not_found", "REVIEWED_HINT")
    lesson(run, "read_text not_found", "UNREVIEWED_HINT", validate=False)
    lesson(run, "read_text not_found", "OTHER_HINT", role="checker")
    lesson(run, "secret-path", "CONTENT_HINT")
    run.start_task("1")
    assert run.step()["status"] == "continue"
    run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    item = run.state["active_item"]
    text = run._experience_context("lead", "1", item)
    assert "REVIEWED_HINT" in text
    assert all(m not in text for m in ("UNREVIEWED_HINT", "OTHER_HINT", "CONTENT_HINT"))
    assert not run._experience_context("checker", "1", item)
    assert not run._experience_context("lead", "2", item)
    assert "secret-path" not in json.dumps(item)
    assert run.step()["status"] == "continue"
    assert not run._experience_context("lead", "1", run.state["active_item"])
    assert run.step()["status"] == "delivered"
    counts = [
        e["lesson_count"] for e in run.state["event_log"] if e["type"] == "memory_context_prepared"
    ]
    assert counts == [0, 1, 0]


@pytest.mark.parametrize("approved", [True, False])
def test_only_a_real_execution_failure_supplies_a_timeout_hint(source, approved):
    class Sandbox:
        image = "fake"

        def __init__(self, workspace):
            pass

        def run(self, code):
            return {"timed_out": True, "exit_code": 1, "stderr": "secret-marker"}

    scripts = {"lead": [batch(call("execute_python", code="pass")), batch(done())]}
    run = make(source, scripts=scripts, sandbox_factory=Sandbox, require_execution_approval=True)
    mid = lesson(run, "execute_python timed_out", "CHECK_TIMEOUT")
    lesson(run, "secret-marker", "DO_NOT_INCLUDE")
    run.start_task("1")
    request = run.step()["pending_request_id"]
    run.reply(request, "secret-marker", approve=approved, reject=not approved)
    item = run.state["active_item"]
    context = run._experience_context("lead", "1", item)
    assert ("CHECK_TIMEOUT" in context) is approved
    assert "DO_NOT_INCLUDE" not in context
    run.revoke_memory("lead", mid, "superseded")
    assert "CHECK_TIMEOUT" not in run._experience_context("lead", "1", item)


def test_success_in_same_batch_clears_obsolete_failure_hint(source):
    scripts = {
        "lead": [
            batch(
                call("read_text", path="missing.txt"),
                call("write_text", path="ready.txt", content="ok"),
                call("read_text", path="ready.txt"),
            )
        ]
    }
    run = make(source, scripts=scripts)
    lesson(run, "read_text not_found", "STALE_ADVICE")
    run.start_task("1")
    assert run.step()["status"] == "continue"
    assert not run._experience_context("lead", "1", run.state["active_item"])
