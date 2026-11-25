import json
import re

import pytest

from nlp_agents.subtasks import collect_subtasks, summarize_subtask_reviews
from nlp_agents.team import TeamError, TeamRuntime
from nlp_agents.team_cli import main


def tool(name, **arguments):
    return {
        "id": name,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def test_nested_reviews_from_normal_runner_and_human_cli(tmp_path, scenario_root, capsys):
    def factory(agent, state, _budget):
        class Provider:
            def respond(self, messages, tools):
                step = state.get("step", 0)
                state["step"] = step + 1
                target = {"lead": "dev", "dev": "qa"}.get(agent)
                response = {"role": "assistant", "content": None}
                if target is None:
                    response["content"] = "Independent QA checked the proposed change."
                elif step == 0:
                    response["tool_calls"] = [
                        tool("delegate_task", recipient=target, task=f"Check the work as {target}.")
                    ]
                else:
                    match = re.search(r"event-\d+ \(" + target + r"\)", messages[0]["content"])
                    assert match is not None
                    delegation_id = match.group().split()[0]
                    assert any(t["function"]["name"] == "review_subtasks" for t in tools)
                    response["tool_calls"] = [
                        tool(
                            "review_subtasks",
                            reviews=[
                                {
                                    "delegation_id": delegation_id,
                                    "verdict": "accepted",
                                    "evidence": f"Reviewed the returned checks from {target}.",
                                }
                            ],
                        ),
                        tool("finish_task", summary=f"{agent} completed the assignment."),
                    ]
                return response

        return Provider()

    session = tmp_path / "review" / "session.json"
    runtime = TeamRuntime.create(
        session, scenario_root, "scenario_1_software_engineering", provider_factory=factory
    )
    runtime.start_task("1")
    assert runtime.run()["status"] == "delivered"

    loaded = TeamRuntime.load(session)
    records = loaded.list_subtasks()
    assert [(r["child"], r["parent"], r["result"]) for r in records] == [
        ("dev", "lead", "subtask_completed"),
        ("qa", "dev", "subtask_returned"),
    ]
    assert all(r["elapsed_seconds"] is not None for r in records)
    metrics = summarize_subtask_reviews([loaded.state])
    assert (metrics["accepted"], metrics["delegations"], metrics["parent_reviews"]) == (2, 2, 2)
    assert metrics["rate"] == 1
    assert loaded.state["acceptance"]["1"]["verdict"] == "unreviewed"

    first_id = records[0]["delegation_id"]
    command = [
        "subtasks",
        "review",
        "--session",
        str(session),
        "--delegation-id",
        first_id,
        "--verdict",
        "rejected",
        "--evidence",
        "The requested negative case was not checked.",
    ]
    assert main(command) == 0
    assert json.loads(capsys.readouterr().out)["reviewer"] == "human"
    final = TeamRuntime.load(session)
    metrics = summarize_subtask_reviews([final.state])
    assert (metrics["accepted"], metrics["rejected"], metrics["human_reviews"]) == (1, 1, 1)
    assert (metrics["rate"], metrics["reviewed_rate"]) == (0.5, 0.5)
    event_count = len(final.state["event_log"])
    assert main(command) == 0
    capsys.readouterr()
    assert len(TeamRuntime.load(session).state["event_log"]) == event_count

    valid_review = {
        "delegation_id": first_id,
        "verdict": "accepted",
        "evidence": "Checked independently.",
    }
    with pytest.raises(TeamError, match="Only the delegating role"):
        final._record_subtask_reviews([valid_review], reviewer="dev", task_id="1")
    with pytest.raises(TeamError, match="A human review already exists"):
        final._record_subtask_reviews([valid_review], reviewer="lead", task_id="1")
    with pytest.raises(TeamError, match="Unknown delegation"):
        final._record_subtask_reviews(
            [valid_review, valid_review | {"delegation_id": "missing"}], reviewer="human"
        )
    assert len(final.state["event_log"]) == event_count


def test_explicit_ids_assign_out_of_order_returns_and_retries():
    state = {
        "event_log": [
            {
                "event_id": "first",
                "type": "delegation",
                "task_id": "1",
                "sender": "lead",
                "recipients": ["dev"],
                "timestamp": "2026-11-25T00:00:00Z",
            },
            {
                "event_id": "second",
                "type": "delegation",
                "task_id": "1",
                "sender": "lead",
                "recipients": ["dev"],
                "timestamp": "2026-11-25T00:00:01Z",
            },
            {
                "event_id": "error",
                "type": "subtask_failed",
                "task_id": "1",
                "sender": "dev",
                "delegation_id": "first",
                "timestamp": "2026-11-25T00:00:02Z",
            },
            {
                "event_id": "resolved",
                "type": "subtask_completed",
                "task_id": "1",
                "sender": "dev",
                "parent": "lead",
                "recipients": ["lead"],
                "delegation_id": "second",
                "timestamp": "2026-11-25T00:00:04Z",
            },
        ]
    }
    tasks = collect_subtasks(state)
    assert tasks["first"]["result"] is None
    assert tasks["second"]["elapsed_seconds"] == 3
    metrics = summarize_subtask_reviews([state])
    assert (metrics["failed"], metrics["unreviewed"], metrics["accepted"]) == (1, 1, 0)
    assert metrics["reviewed_rate"] is None

    state["event_log"].append(
        state["event_log"][-1] | {"event_id": "recovered", "delegation_id": "first"}
    )
    assert collect_subtasks(state)["first"]["failed_at"] is None
    metrics = summarize_subtask_reviews([state])
    assert (metrics["status"], metrics["failed"], metrics["unreviewed"]) == ("unavailable", 0, 2)
