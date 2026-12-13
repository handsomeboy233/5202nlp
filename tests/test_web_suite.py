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
