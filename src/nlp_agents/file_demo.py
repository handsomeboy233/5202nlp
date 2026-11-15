"""Deterministic offline demonstration of the workspace file tools."""

from __future__ import annotations

import json

from nlp_agents.tools import execute_tool
from nlp_agents.workspace import Workspace


def run_file_demo(workspace: Workspace) -> dict:
    """Exercise write -> read -> update -> read -> delete and verify results.

    This is a tool-layer demonstration only. It makes no model calls and is not
    presented as an AI-agent success.
    """
    path = "demo/iteration-2.md"
    initial = "# File demo\ninitial content\n"
    updated = "# File demo\nupdated content\n"
    steps: list[dict] = []
    checks: list[dict] = []
    next_id = 0

    def call(name: str, arguments: dict) -> dict:
        nonlocal next_id
        next_id += 1
        observation = execute_tool(
            {
                "id": f"file-demo-{next_id}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            },
            workspace,
        )
        result = json.loads(observation["content"])
        steps.append({"tool": name, "arguments": arguments, "result": result})
        return result

    written = call("write_text", {"path": path, "content": initial})
    checks.append({"name": "write_succeeded", "passed": "error" not in written})

    read_initial = call("read_text", {"path": path})
    checks.append(
        {
            "name": "initial_read_matches",
            "passed": read_initial.get("content") == initial,
        }
    )

    update = call("update_text", {"path": path, "content": updated})
    checks.append({"name": "update_succeeded", "passed": "error" not in update})

    read_updated = call("read_text", {"path": path})
    checks.append(
        {
            "name": "updated_read_matches",
            "passed": read_updated.get("content") == updated,
        }
    )

    deleted = call("delete_file", {"path": path})
    checks.append({"name": "delete_succeeded", "passed": deleted.get("deleted") is True})

    read_deleted = call("read_text", {"path": path})
    checks.append(
        {
            "name": "deleted_file_is_gone",
            "passed": read_deleted.get("code") == "not_found",
        }
    )

    listing = call("list_files", {})
    checks.append(
        {
            "name": "deleted_file_not_listed",
            "passed": all(item.get("path") != path for item in listing.get("files", [])),
        }
    )

    return {
        "verified": all(check["passed"] for check in checks),
        "checks": checks,
        "steps": steps,
        "file": path,
        "note": "Deterministic offline file-tool demo; no model calls.",
    }
