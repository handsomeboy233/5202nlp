"""Regression tests for specialist coordination, using only synthetic local files."""

from test_audit_regression import make
from test_audit_regression import source as source  # noqa: PLC0414


def test_long_collaborative_context_keeps_safety_and_delegation_guidance(source):
    run = make(source, require_execution_approval=True)
    run.collaborative_mode = True
    run.start_task("1")
    item = run.state["queue"][0]
    item["task"] = "Long original assignment " * 200
    context = run._harness_context("lead", item)
    assert "Python execution requires approval" in context
    assert "delivery, not human acceptance" in context
    assert "independent" in context and "delegate_task" in context
    assert "each standalone" in context
    assert "word_count" in context
    assert len(context) <= 3000


def test_many_returned_tasks_keep_review_ids_without_crowding_out_checks(source):
    run = make(source)
    run.collaborative_mode = True
    run.start_task("1")
    item = run.state["queue"][0]
    item["task"] = "A" * 1000
    run.list_subtasks = lambda task_id: [
        {
            "parent": "lead",
            "child": "checker",
            "result": "subtask_completed",
            "review": None,
            "delegation_id": f"event-{i:06}",
            "assignment": "example" * 100,
        }
        for i in range(5)
    ]
    context = run._harness_context("lead", item)
    assert "word_count" in context and "source-only" in context
    assert "Git pushes require approval" in context
    assert all(f"event-{i:06}" in context for i in range(5))
    assert "review_subtasks" in context
    assert len(context) <= 3000
