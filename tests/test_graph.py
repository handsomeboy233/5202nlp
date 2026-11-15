import json

import pytest

from nlp_agents.graph import TOOLS, build_graph, execute_tool
from nlp_agents.providers import CallBudget, DemoProvider
from nlp_agents.workspace import Workspace


def test_tool_round_trip():
    result = build_graph(DemoProvider()).invoke(
        {
            "messages": [{"role": "user", "content": "hello LangGraph world"}],
            "model_calls": 0,
        }
    )
    assert result["model_calls"] == 2
    assert [m["role"] for m in result["messages"]] == ["user", "assistant", "tool", "assistant"]
    assert json.loads(result["messages"][-1]["content"]) == {"word_count": 3}


def test_budget_stops_loop():
    with pytest.raises(RuntimeError, match="budget exhausted"):
        build_graph(DemoProvider(), max_model_calls=1).invoke(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "model_calls": 0,
            }
        )


def test_graph_default_is_clamped_to_provider_budget():
    class BudgetProvider:
        def __init__(self):
            self.budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)
            self.calls = 0

        def respond(self, messages: list[dict], tools: list[dict]) -> dict:
            self.calls += 1
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "count-1",
                        "type": "function",
                        "function": {
                            "name": "count_words",
                            "arguments": json.dumps({"text": "one two"}),
                        },
                    }
                ],
            }

    provider = BudgetProvider()
    with pytest.raises(RuntimeError, match="budget exhausted"):
        build_graph(provider).invoke(
            {
                "messages": [{"role": "user", "content": "hello"}],
                "model_calls": 0,
            }
        )
    assert provider.calls == 1


def test_invalid_tool_input_is_observation():
    reply = execute_tool(
        {
            "id": "test",
            "function": {
                "name": "count_words",
                "arguments": '{"text": 42}',
            },
        }
    )
    assert "error" in json.loads(reply["content"])


class FileToolProvider:
    """Deterministic provider that writes then reads one workspace file."""

    def __init__(self):
        self.calls = 0

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        self.calls += 1
        if self.calls == 1:
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "write-1",
                        "type": "function",
                        "function": {
                            "name": "write_text",
                            "arguments": json.dumps(
                                {"path": "graph/roundtrip.txt", "content": "graph content"}
                            ),
                        },
                    }
                ],
            }
        if self.calls == 2:
            return {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "read-1",
                        "type": "function",
                        "function": {
                            "name": "read_text",
                            "arguments": json.dumps({"path": "graph/roundtrip.txt"}),
                        },
                    }
                ],
            }
        return {"role": "assistant", "content": messages[-1]["content"]}


class TooManyToolsProvider:
    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": f"count-{index}",
                    "type": "function",
                    "function": {
                        "name": "count_words",
                        "arguments": json.dumps({"text": "one two"}),
                    },
                }
                for index in range(3)
            ],
        }


def test_tool_registry_is_exposed_to_the_graph():
    names = {tool["function"]["name"] for tool in TOOLS}
    assert names == {
        "count_words",
        "read_text",
        "write_text",
        "update_text",
        "delete_file",
        "list_files",
    }


def test_graph_file_tool_round_trip(tmp_path):
    workspace = Workspace(tmp_path / "runs", "graph-agent")
    result = build_graph(FileToolProvider(), workspace=workspace).invoke(
        {
            "messages": [{"role": "user", "content": "write then read"}],
            "model_calls": 0,
        }
    )

    assert result["model_calls"] == 3
    tool_messages = [message for message in result["messages"] if message["role"] == "tool"]
    assert len(tool_messages) == 2
    first_observation = json.loads(tool_messages[0]["content"])
    second_observation = json.loads(tool_messages[1]["content"])
    assert "error" not in first_observation
    assert second_observation["content"] == "graph content"
    assert workspace.read_text("graph/roundtrip.txt")["content"] == "graph content"


def test_tool_call_budget_stops_loop():
    with pytest.raises(ValueError, match="Too many tool calls"):
        build_graph(TooManyToolsProvider(), max_tool_calls=2).invoke(
            {
                "messages": [{"role": "user", "content": "too many"}],
                "model_calls": 0,
            }
        )
