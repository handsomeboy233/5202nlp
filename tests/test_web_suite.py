"""Ordered task inventories in the browser workbench."""

import json

import pytest
from test_audit_regression import SID, app_for, batch, done
from test_audit_regression import source as source  # noqa: PLC0414 - shared pytest fixture

from nlp_agents.evaluation import evaluate


def configure(source, count):
    names = []
    for num in range(1, count + 1):
        name = f"exercise-{num}.md"
        text = f"# Scenario 1, Task {num}: Exercise {num}\n\n```text\nLibrary test {num}\n```\n"
        (source / SID / name).write_text(text)
        names.append(name)
    (source / "evaluation_suite.json").write_text(
        json.dumps({"name": "Library suite", "scenarios": {SID: names}})
    )


@pytest.mark.parametrize("count", [1, 2, 3, 10])
def test_declared_slot_count_and_no_premature_prompts(source, count):
    configure(source, count)
    app, record = app_for(source, {"lead": [batch(done())]})
    runtime = app._load_runtime(record, with_factory=True)
    assert len(runtime.state["tasks"]) == count
    report = evaluate(source, [record.session_path])
    assert report["counts"]["NOT_RUN"] == count - 1
    assert report["rates"]["denominator"] == count
    for agent in runtime.state["agents"]:
        messages = json.dumps(runtime._provider_messages(agent))
        assert "Library test 1" in messages
        assert all(f"Library test {n}" not in messages for n in range(2, count + 1))
    runtime.step()
    assert app.snapshot(record, "group")["can_start_next_task"] is (count > 1)


def test_ordered_third_task_is_resumable_and_html_consent_is_local(source):
    from nlp_agents.team_web import APIError

    configure(source, 3)
    app, record = app_for(source, {"lead": [batch(done())] * 3})
    for num in (1, 2, 3):
        runtime = app._load_runtime(record, with_factory=True)
        assert runtime.step()["status"] == "delivered"
        snap = app.snapshot(record, "group")
        assert snap["current_task_id"] == str(num)
        assert snap["can_start_next_task"] is (num < 3)
        saved = record.session_path.read_bytes()
        if num > 1:
            with pytest.raises(APIError) as conflict:
                app.start_next_task(record, {"expected_task_id": str(num - 1), "text": "stale"})
            assert conflict.value.code == "stale_task"
            assert record.session_path.read_bytes() == saved
        if num < 3:
            app.start_next_task(
                record,
                {
                    "expected_task_id": str(num),
                    "text": f"Library test {num + 1}",
                    "enable_html_slides": num == 2,
                },
            )
    report = evaluate(source, [record.session_path])
    assert report["counts"]["UNREVIEWED"] == 3
    assert runtime.state["config"]["html_tasks"] == ["3"]
    with pytest.raises(APIError) as full:
        app.start_next_task(record, {"expected_task_id": "3", "text": "fourth"})
    assert full.value.code == "task_delivered"
    assert record.session_path.read_bytes() == saved
