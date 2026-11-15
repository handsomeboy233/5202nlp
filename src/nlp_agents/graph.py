"""A bounded LangGraph model/tool loop, independent of a specific model SDK."""

from typing import Protocol, TypedDict

from langgraph.graph import END, START, StateGraph

from nlp_agents.sandbox import DockerSandbox
from nlp_agents.tools import execute_tool, tool_definitions
from nlp_agents.workspace import Workspace


class Provider(Protocol):
    def respond(self, messages: list[dict], tools: list[dict]) -> dict: ...


class State(TypedDict):
    messages: list[dict]
    model_calls: int


# Kept as a module-level alias for earlier callers; the registry is the source.
TOOLS = tool_definitions()

__all__ = ["TOOLS", "Provider", "State", "build_graph", "execute_tool"]


def build_graph(
    provider: Provider,
    max_model_calls: int = 6,
    workspace: Workspace | None = None,
    max_tool_calls: int = 8,
    sandbox: DockerSandbox | None = None,
):
    """Build the model/tool loop.

    File tools are bound to ``workspace``. Without one they still exist in the
    registry and return a structured ``workspace_unavailable`` observation.
    ``execute_python`` is exposed only when an explicit ``sandbox`` is supplied.
    """
    if max_model_calls < 1:
        raise ValueError("max_model_calls must be positive")
    if max_tool_calls < 1:
        raise ValueError("max_tool_calls must be positive")
    definitions = tool_definitions(sandbox)
    provider_budget = getattr(provider, "budget", None)
    provider_max_calls = getattr(provider_budget, "max_calls", None)
    if isinstance(provider_max_calls, int) and provider_max_calls > 0:
        # A graph default must not exceed the provider's own call budget.
        max_model_calls = min(max_model_calls, provider_max_calls)

    def model(state: State):
        if state["model_calls"] >= max_model_calls:
            raise RuntimeError("Model-call budget exhausted")
        reply = provider.respond(state["messages"], definitions)
        return {"messages": [*state["messages"], reply], "model_calls": state["model_calls"] + 1}

    def tool(state: State):
        calls = state["messages"][-1].get("tool_calls") or []
        if not isinstance(calls, list):
            raise TypeError("tool_calls must be a list")
        if len(calls) > max_tool_calls:
            raise ValueError("Too many tool calls in one turn")
        return {
            "messages": [
                *state["messages"],
                *(execute_tool(call, workspace, sandbox) for call in calls),
            ]
        }

    builder = StateGraph(State)
    builder.add_node("model", model)
    builder.add_node("tools", tool)
    builder.add_edge(START, "model")
    builder.add_conditional_edges(
        "model", lambda s: "tools" if s["messages"][-1].get("tool_calls") else END
    )
    builder.add_edge("tools", "model")
    return builder.compile()
