import json

import pytest

from nlp_agents.graph import build_graph, execute_tool
from nlp_agents.providers import DemoProvider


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
