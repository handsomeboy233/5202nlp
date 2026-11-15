import json

from nlp_agents import cli
from nlp_agents.providers import ProviderError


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
    assert result["agent_id"] == "demo-agent"
    assert result["model_calls"] == 2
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
    assert result["agent_id"] == "file-agent"
    assert result["status"] == "ok"
    assert result["verified"] is True
    assert result["model_calls"] == 0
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
