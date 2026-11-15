import json
from pathlib import Path

import pytest

from nlp_agents import cli
from nlp_agents.providers import ProviderError

FIXTURE = Path(__file__).parent / "fixtures" / "replay" / "file_tools.json"


def test_normal_demo_cli_still_works(tmp_path, capsys):
    code = cli.main(
        [
            "--provider",
            "demo",
            "--task",
            "hello LangGraph world",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "demo-agent",
        ]
    )

    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ok"
    assert result["provider"] == "demo"
    assert result["mode"] == "offline"
    assert result["offline"] is True
    assert result["agent_id"] == "demo-agent"
    assert result["model_calls"] == 2
    assert result["provider_requests"] == 0
    assert result["usage"] is None
    assert json.loads(result["messages"][-1]["content"]) == {"word_count": 3}
    assert result["elapsed_seconds"] >= 0


def test_file_demo_cli_verifies_crud_sequence(tmp_path, capsys):
    code = cli.main(
        [
            "--provider",
            "file-demo",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "file-agent",
        ]
    )

    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["provider"] == "file-demo"
    assert result["mode"] == "offline"
    assert result["agent_id"] == "file-agent"
    assert result["status"] == "ok"
    assert result["verified"] is True
    assert result["model_calls"] == 0
    assert result["provider_requests"] == 0
    assert result["usage"] is None
    assert [step["tool"] for step in result["steps"]] == [
        "write_text",
        "read_text",
        "update_text",
        "read_text",
        "delete_file",
        "read_text",
        "list_files",
    ]
    assert not (tmp_path / "runs" / "file-agent" / "demo" / "iteration-2.md").exists()


def test_replay_cli_runs_offline_fixture_with_file_tool(tmp_path, capsys):
    code = cli.main(
        [
            "--provider",
            "replay",
            "--replay-file",
            str(FIXTURE),
            "--task",
            "Write offline note.",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "replay-agent",
        ]
    )

    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["provider"] == "replay"
    assert result["mode"] == "offline"
    assert result["offline"] is True
    assert result["status"] == "ok"
    assert result["model_calls"] == 2
    assert result["provider_requests"] == 2
    assert result["usage"] == {
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
        "unknown_calls": 0,
    }
    assert result["messages"][-1]["content"] == "Saved offline note."
    assert (tmp_path / "runs" / "replay-agent" / "replay" / "note.md").read_text(
        encoding="utf-8"
    ) == "replay content\n"


@pytest.mark.parametrize("provider", ["deepseek", "school"])
def test_live_opt_in_is_required_before_workspace_creation(tmp_path, monkeypatch, capsys, provider):
    def fail_workspace(*args, **kwargs):
        pytest.fail("workspace must not be created before live opt-in")

    monkeypatch.setattr(cli, "Workspace", fail_workspace)

    code = cli.main(
        [
            "--provider",
            provider,
            "--task",
            "hello",
            "--workspace",
            str(tmp_path / "runs"),
        ]
    )

    assert code == 1
    result = json.loads(capsys.readouterr().err)
    assert result["status"] == "error"
    assert result["error_type"] == "ValueError"
    assert "--allow-live" in result["error"]
    assert not (tmp_path / "runs").exists()


def test_invalid_budget_fails_before_workspace_creation(tmp_path, monkeypatch, capsys):
    def fail_workspace(*args, **kwargs):
        pytest.fail("workspace must not be created before budget validation")

    monkeypatch.setattr(cli, "Workspace", fail_workspace)

    code = cli.main(
        [
            "--provider",
            "demo",
            "--task",
            "hello",
            "--workspace",
            str(tmp_path / "runs"),
            "--max-model-calls",
            "0",
        ]
    )

    assert code == 1
    result = json.loads(capsys.readouterr().err)
    assert result["error_type"] == "ValueError"
    assert not (tmp_path / "runs").exists()


def test_cli_passes_limits_and_reports_live_usage(tmp_path, monkeypatch, capsys):
    class LiveProvider:
        def __init__(self):
            self.budget = None

        def respond(self, messages, tools):
            self.budget.start_request()
            self.budget.record_usage(
                {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}
            )
            return {"role": "assistant", "content": "live reply"}

    monkeypatch.setattr(cli, "DeepSeekProvider", LiveProvider)

    code = cli.main(
        [
            "--provider",
            "deepseek",
            "--allow-live",
            "--task",
            "hello",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "live-agent",
            "--max-model-calls",
            "1",
            "--max-output-tokens",
            "17",
            "--timeout",
            "4",
        ]
    )

    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["mode"] == "live"
    assert result["offline"] is False
    assert result["model_calls"] == 1
    assert result["provider_requests"] == 1
    assert result["usage"] == {
        "prompt_tokens": 2,
        "completion_tokens": 1,
        "total_tokens": 3,
        "unknown_calls": 0,
    }
    assert result["messages"][-1]["content"] == "live reply"


def test_provider_transport_failure_has_exit_status_and_json(tmp_path, monkeypatch, capsys):
    class BrokenProvider:
        def __init__(self):
            pass

        def respond(self, messages, tools):
            raise ProviderError("DeepSeek transport failure (ConnectError)")

    monkeypatch.setattr(cli, "DeepSeekProvider", BrokenProvider)
    code = cli.main(
        [
            "--provider",
            "deepseek",
            "--allow-live",
            "--task",
            "hello",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "deepseek-agent",
        ]
    )

    assert code == 2
    result = json.loads(capsys.readouterr().err)
    assert result["status"] == "error"
    assert result["error_type"] == "ProviderError"
    assert "transport failure" in result["error"]
    assert result["elapsed_seconds"] >= 0
    assert result["mode"] == "live"
    assert result["provider_requests"] == 0


def test_replay_mismatch_is_a_sanitized_provider_failure(tmp_path, capsys):
    fixture = tmp_path / "fixture.json"
    fixture.write_text(
        json.dumps(
            {
                "exchanges": [
                    {
                        "request": {
                            "messages": [{"role": "user", "content": "expected"}],
                            "tools": [],
                        },
                        "response": {"role": "assistant", "content": "ok"},
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    code = cli.main(
        [
            "--provider",
            "replay",
            "--replay-file",
            str(fixture),
            "--task",
            "different task",
            "--workspace",
            str(tmp_path / "runs"),
        ]
    )

    assert code == 2
    result = json.loads(capsys.readouterr().err)
    assert result["error_type"] == "ProviderError"
    assert result["mode"] == "offline"
    assert "mismatch" in result["error"]
    assert "expected" not in result["error"]


def test_invalid_agent_id_has_failure_exit_status(tmp_path, capsys):
    code = cli.main(
        [
            "--provider",
            "file-demo",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "../escape",
        ]
    )

    assert code == 1
    result = json.loads(capsys.readouterr().err)
    assert result["status"] == "error"
    assert result["error_type"] == "WorkspaceError"


def test_collaboration_demo_requires_explicit_docker_sandbox(tmp_path, capsys):
    code = cli.main(
        [
            "--provider",
            "collaboration-demo",
            "--workspace",
            str(tmp_path / "runs"),
        ]
    )

    assert code == 1
    result = json.loads(capsys.readouterr().err)
    assert result["status"] == "error"
    assert result["error_type"] == "ValueError"
    assert "--sandbox docker" in result["error"]
    assert not (tmp_path / "runs").exists()


def test_collaboration_demo_cli_uses_two_private_workspaces(tmp_path, monkeypatch, capsys):
    captured = {}

    def fake_demo(coordinator, coder, sandbox, task):
        captured["coordinator"] = coordinator
        captured["coder"] = coder
        captured["sandbox"] = sandbox
        captured["task"] = task
        return {
            "demo": "two-agent-fixture",
            "fixture": True,
            "autonomous": False,
            "provider": "collaboration-demo",
            "mode": "offline",
            "offline": True,
            "verified": True,
            "status": "ok",
            "events": [],
            "artifacts": {},
            "task": task,
            "task_id": "task-1",
            "model_calls": 2,
        }

    monkeypatch.setattr(cli, "run_two_agent_demo", fake_demo)

    code = cli.main(
        [
            "--provider",
            "collaboration-demo",
            "--sandbox",
            "docker",
            "--docker-image",
            "python:3.12-slim",
            "--workspace",
            str(tmp_path / "runs"),
            "--task",
            "make a result",
        ]
    )

    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "ok"
    assert payload["fixture"] is True
    assert payload["autonomous"] is False
    assert payload["coordinator_agent_id"] == "coordinator"
    assert payload["coder_agent_id"] == "coder"
    assert captured["coordinator"].agent_id == "coordinator"
    assert captured["coder"].agent_id == "coder"
    assert captured["sandbox"].image == "python:3.12-slim"
    assert captured["task"] == "make a result"
    assert not (tmp_path / "runs" / "coordinator" / "result.txt").exists()
    assert not (tmp_path / "runs" / "coder" / "summary.md").exists()


def test_demo_cli_accepts_explicit_docker_sandbox_without_executing_code(tmp_path, capsys):
    code = cli.main(
        [
            "--provider",
            "demo",
            "--sandbox",
            "docker",
            "--docker-image",
            "python:3.12-slim",
            "--task",
            "hello LangGraph world",
            "--workspace",
            str(tmp_path / "runs"),
            "--agent-id",
            "sandbox-demo",
        ]
    )

    assert code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "ok"
    assert result["sandbox"] == {
        "backend": "docker",
        "image": "python:3.12-slim",
        "timeout_seconds": 10.0,
        "max_output_bytes": 16384,
    }
    assert json.loads(result["messages"][-1]["content"]) == {"word_count": 3}
