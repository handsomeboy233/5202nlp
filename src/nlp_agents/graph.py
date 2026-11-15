"""A bounded LangGraph model/tool loop, independent of a specific model SDK."""

import json
from typing import Protocol, TypedDict

from langgraph.graph import END, START, StateGraph


class Provider(Protocol):
    def respond(self, messages: list[dict], tools: list[dict]) -> dict: ...


class State(TypedDict):
    messages: list[dict]
    model_calls: int


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "count_words",
            "description": "Count whitespace-separated words in a text.",
            "parameters": {
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
                "additionalProperties": False,
            },
        },
    }
]


def execute_tool(call: dict) -> dict:
    """Return structured errors as observations, rather than crashing the loop."""
    try:
        args = json.loads(call["function"]["arguments"])
        if call["function"]["name"] != "count_words":
            raise ValueError("Unknown tool")
        if not isinstance(args, dict) or set(args) != {"text"}:
            raise ValueError("Expected only the text argument")
        if not isinstance(args["text"], str):
            raise TypeError("text must be a string")
        result = {"word_count": len(args["text"].split())}
    except (ValueError, KeyError, TypeError) as exc:
        result = {"error": str(exc)}
    return {"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)}


def build_graph(provider: Provider, max_model_calls: int = 6):
    if max_model_calls < 1:
        raise ValueError("max_model_calls must be positive")

    def model(state: State):
        if state["model_calls"] >= max_model_calls:
            raise RuntimeError("Model-call budget exhausted")
        reply = provider.respond(state["messages"], TOOLS)
        return {"messages": [*state["messages"], reply], "model_calls": state["model_calls"] + 1}

    def tool(state: State):
        calls = state["messages"][-1]["tool_calls"]
        if len(calls) > 8:
            raise ValueError("Too many tool calls in one turn")
        return {"messages": [*state["messages"], *(execute_tool(c) for c in calls)]}

    builder = StateGraph(State)
    builder.add_node("model", model)
    builder.add_node("tools", tool)
    builder.add_edge(START, "model")
    builder.add_conditional_edges(
        "model", lambda s: "tools" if s["messages"][-1].get("tool_calls") else END
    )
    builder.add_edge("tools", "model")
    return builder.compile()
