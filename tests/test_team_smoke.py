"""Offline smoke: delegation -> human clarification -> restart -> answer -> finish."""

import json

from nlp_agents.team import ScriptedTeamProvider, TeamRuntime


class FakeSandbox:
    image = "fake:latest"

    def __init__(self, workspace):
        self.workspace = workspace

    def run(self, code):
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False}


def call(call_id, name, **arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def assistant(content=None, calls=None):
    payload = {"role": "assistant", "content": content}
    if calls:
        payload["tool_calls"] = calls
    return payload


class Factory:
    def __init__(self, scripts):
        self.scripts = scripts

    def __call__(self, agent_id, state, budget):
        return ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)


def test_scripted_team_smoke_delegates_asks_human_restarts_and_finishes(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call(
                        "delegate-1",
                        "delegate_task",
                        recipient="dev",
                        task="Draft a neutral internal planning note; do not use official answers.",
                    ),
                    call(
                        "group-1",
                        "send_message",
                        recipient="group",
                        content="Developer is drafting a neutral fixture note.",
                    ),
                ]
            ),
            assistant(
                calls=[
                    call(
                        "finish-lead",
                        "finish_task",
                        summary="Lead integrated the developer's synthetic note.",
                    )
                ]
            ),
        ],
        "dev": [
            assistant(
                calls=[
                    call(
                        "write-1",
                        "write_text",
                        path="plan.md",
                        content="Synthetic planning note for harness smoke testing.\n",
                    ),
                    call(
                        "human-1",
                        "ask_human",
                        question="Is the synthetic note format acceptable?",
                    ),
                ]
            ),
            assistant(
                calls=[
                    call(
                        "finish-1",
                        "finish_task",
                        summary="Synthetic note delivered; human acceptance remains unverified.",
                    )
                ]
            ),
        ],
    }
    session = tmp_path / "runs" / "smoke.json"
    runtime = TeamRuntime.create(
        session,
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=Factory(scripts),
        sandbox_factory=FakeSandbox,
    )
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert runtime.state["queue"][0]["recipient"] == "dev"
    waiting = runtime.step()
    assert waiting["status"] == "waiting_human"
    assert waiting["pending_request_id"] == "human-0001"
    assert runtime.state["active_item"]["kind"] == "delegation"
    assert runtime.state["active_item"]["parent"] == "lead"
    assert runtime.workspaces["dev"].read_text("plan.md")["content"].startswith("Synthetic")

    # Simulate a fresh process: load only the persisted JSON and provider script.
    resumed = TeamRuntime.load(
        session,
        provider_factory=Factory(scripts),
        sandbox_factory=FakeSandbox,
    )
    assert resumed.state["pending_human"]["agent_id"] == "dev"
    assert resumed.state["active_item"]["kind"] == "delegation"
    assert resumed.state["active_item"]["parent"] == "lead"
    resumed.reply("human-0001", "Acceptable for this harness smoke test.")
    subtask = resumed.step()

    assert subtask["status"] == "subtask_completed"
    assert subtask["agent_id"] == "dev"
    task = resumed.state["tasks"]["1"]
    assert task["delivered"] is False
    continuation = resumed.state["queue"][0]
    assert continuation["recipient"] == "lead"
    assert continuation["continuation"] is True

    result = resumed.step()
    assert result["status"] == "delivered"
    assert result["agent_id"] == "lead"
    assert task["delivered"] is True
    assert task["human_acceptance"] == "unverified"
    assert resumed.workspaces["dev"].read_text("plan.md")["content"].startswith("Synthetic")
    assert any(event["type"] == "delegation" for event in resumed.state["event_log"])
    assert any(event["type"] == "human_reply" for event in resumed.state["event_log"])
    assert any(event["type"] == "subtask_completed" for event in resumed.state["event_log"])
    assert any(event["type"] == "finish_task" for event in resumed.state["event_log"])
