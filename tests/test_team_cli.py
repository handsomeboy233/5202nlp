import json

from nlp_agents import team_cli
from nlp_agents.team import TeamRuntime


def write_script(path):
    response = {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "finish-1",
                "type": "function",
                "function": {
                    "name": "finish_task",
                    "arguments": json.dumps({"summary": "Synthetic CLI delivery."}),
                },
            }
        ],
    }
    path.write_text(json.dumps({"agents": {"lead": [response]}}), encoding="utf-8")


def test_scenarios_list_and_inspect_cli(scenario_root, capsys):
    assert team_cli.main(["scenarios", "list", "--scenario-dir", str(scenario_root)]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert [item["scenario_id"] for item in listed["scenarios"]] == [
        "scenario_1_software_engineering",
        "scenario_2_newsroom",
        "scenario_3_securities_fund",
    ]
    assert listed["scenarios"][2]["roles"][0]["agent_id"] == "fund_manager"

    assert (
        team_cli.main(
            [
                "scenarios",
                "inspect",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_2_newsroom",
            ]
        )
        == 0
    )
    inspected = json.loads(capsys.readouterr().out)
    assert inspected["roles"][0]["agent_id"] == "chief_editor"
    assert inspected["tasks"][0]["task_id"] == "1"
    assert "Synthetic task 1" in inspected["tasks"][0]["text"]


def test_init_start_run_status_export_cli(tmp_path, scenario_root, capsys):
    script = tmp_path / "script.json"
    write_script(script)
    session = tmp_path / "runs" / "team.json"

    assert (
        team_cli.main(
            [
                "init",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_1_software_engineering",
                "--session",
                str(session),
                "--provider",
                "scripted",
                "--script-file",
                str(script),
            ]
        )
        == 0
    )
    created = json.loads(capsys.readouterr().out)
    assert set(created["agents"]) == {"lead", "dev", "qa", "release"}

    assert team_cli.main(["start-task", "--session", str(session), "--task", "1"]) == 0
    started = json.loads(capsys.readouterr().out)
    assert started["tasks"]["1"]["status"] == "running"

    assert team_cli.main(["run", "--session", str(session)]) == 0
    run = json.loads(capsys.readouterr().out)
    assert run["status"] == "delivered"
    assert run["summary"]["tasks"]["1"]["delivered"] is True
    assert run["summary"]["tasks"]["1"]["human_acceptance"] == "unverified"

    assert team_cli.main(["status", "--session", str(session)]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["mode"] == "offline"
    assert status["budget"]["requests_used"] == 1

    output = tmp_path / "export.md"
    assert team_cli.main(["export", "--session", str(session), "--output", str(output)]) == 0
    exported = json.loads(capsys.readouterr().out)
    assert exported["status"] == "ok"
    assert "PRIVATE" in output.read_text(encoding="utf-8")


def test_live_run_requires_allow_live_before_provider_construction(tmp_path, scenario_root, capsys):
    session = tmp_path / "runs" / "live.json"
    assert (
        team_cli.main(
            [
                "init",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_2_newsroom",
                "--session",
                str(session),
                "--provider",
                "school",
            ]
        )
        == 0
    )
    capsys.readouterr()
    team_cli.main(["start-task", "--session", str(session), "--task", "1"])
    capsys.readouterr()

    code = team_cli.main(["step", "--session", str(session)])
    captured = capsys.readouterr()
    assert code == 1
    error = json.loads(captured.err)
    assert error["code"] == "live_not_allowed"
    assert "--allow-live" in error["error"]
    runtime = TeamRuntime.load(session)
    assert runtime.state["provider"]["live"] is True
    assert runtime.state["budget"]["requests_used"] == 0


def test_retry_task_cli_persists_explicit_cap_without_provider_construction(
    tmp_path, scenario_root, capsys
):
    script = tmp_path / "retry-script.json"
    script.write_text(
        json.dumps(
            {
                "agents": {
                    "lead": [
                        {"role": "assistant", "content": None},
                        {
                            "role": "assistant",
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "finish-1",
                                    "type": "function",
                                    "function": {
                                        "name": "finish_task",
                                        "arguments": json.dumps(
                                            {"summary": "Retried CLI delivery."}
                                        ),
                                    },
                                }
                            ],
                        },
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    session = tmp_path / "runs" / "retry.json"

    assert (
        team_cli.main(
            [
                "init",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_1_software_engineering",
                "--session",
                str(session),
                "--provider",
                "scripted",
                "--script-file",
                str(script),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert team_cli.main(["start-task", "--session", str(session), "--task", "1"]) == 0
    capsys.readouterr()
    assert team_cli.main(["run", "--session", str(session)]) == 1
    failed = json.loads(capsys.readouterr().out)
    assert failed["status"] == "failed"

    assert (
        team_cli.main(
            [
                "retry-task",
                "--session",
                str(session),
                "--task-id",
                "1",
                "--reason",
                "Explicit admin retry after invalid model reply",
                "--max-output-tokens",
                "2048",
            ]
        )
        == 0
    )
    retried = json.loads(capsys.readouterr().out)
    assert retried["status"] == "retry_queued"
    assert retried["new_max_output_tokens"] == 2048
    assert TeamRuntime.load(session).state["config"]["requested_output_tokens"] == 2048
    assert retried["summary"]["budget"]["requests_used"] == 1

    assert team_cli.main(["run", "--session", str(session)]) == 0
    resumed = json.loads(capsys.readouterr().out)
    assert resumed["status"] == "delivered"
    assert resumed["summary"]["budget"]["requests_used"] == 2
