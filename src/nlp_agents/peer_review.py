"""Explicit, version-bound reviews of an opt-in team's text deliverables."""

from pathlib import PurePosixPath

from nlp_agents.workspace import Workspace, WorkspaceError

REQUEST = "request_review"
DECISIONS = ("approve", "revise")
MAX_FILES = 4
MAX_BYTES = 16384


def valid_reviewers(value: object, roster: list[str]) -> bool:
    return (
        isinstance(value, list)
        and all(isinstance(role, str) and role in roster[1:] for role in value)
        and len(value) == len(set(value))
    )


def read_packet(workspace: Workspace, paths: object) -> tuple[dict[str, str], dict[str, str]]:
    if not isinstance(paths, list) or not 1 <= len(paths) <= MAX_FILES:
        raise WorkspaceError("Select one to four text files", code="invalid_review_files")
    hashes, texts = {}, {}
    size = 0
    for path in paths:
        if not isinstance(path, str) or PurePosixPath(path).suffix.lower() not in (".md", ".txt"):
            raise WorkspaceError("Review accepts only .md or .txt", code="invalid_review_files")
        info = workspace.read_artifact_source(path)
        name = info["path"]
        size += info["size_bytes"]
        if name in hashes or size > MAX_BYTES or not info["content"].strip():
            raise WorkspaceError(
                "Use distinct nonempty files totaling at most 16384 bytes",
                code="invalid_review_files",
            )
        hashes[name] = info["sha256"]
        texts[name] = info["content"]
    return hashes, texts


def latest(state: dict, task_id: str) -> dict | None:
    for event in reversed(state["event_log"]):
        if event.get("task_id") != task_id:
            continue
        if event["type"] in ("session_revision", "task_started"):
            return None
        if event["type"] == "peer_review_requested":
            return event
    return None


def assigned(state: dict, item: dict) -> bool:
    if item.get("kind") != "delegation" or not item.get("delegation_chain"):
        return False
    request = latest(state, item["task_id"])
    return bool(
        request and request["delegations"].get(item["recipient"]) == item["delegation_chain"][-1]
    )


def decisions(state: dict, request: dict) -> dict[str, str]:
    found = {}
    for event in reversed(state["event_log"]):
        if event is request:
            break
        who = event["sender"]
        if (
            event["type"] in ("subtask_returned", "subtask_completed")
            and event["task_id"] == request["task_id"]
            and who in request["delegations"]
            and event.get("delegation_id") == request["delegations"][who]
            and event.get("parent") == request["sender"]
            and event["recipients"] == [request["sender"]]
        ):
            found[who] = event.get("review_decision", "no_decision")
    return found


def delivery_problem(state: dict, task_id: str, agent_id: str, workspace: Workspace) -> dict | None:
    peers = state["config"]["reviewers"]
    if not peers:
        return None
    request = latest(state, task_id)
    if not request or request["sender"] != agent_id:
        return {"code": "review_required", "error": "Call request_review on all final text files."}
    received = decisions(state, request)
    if any(received.get(role) != "approve" for role in peers):
        return {
            "code": "review_incomplete",
            "decisions": received,
            "error": "Address reviewer feedback, then request_review again.",
        }
    try:
        current, _ = read_packet(workspace, list(request["files"]))
    except WorkspaceError:
        current = {}
    if current != request["files"]:
        return {
            "code": "review_stale",
            "error": "Files changed or missing. Review the final files again.",
        }
    return None


def add_tools(tools: list[dict], state: dict, item: dict) -> None:
    peers = state["config"]["reviewers"]
    if not peers:
        return
    if assigned(state, item):
        finish = next(t["function"] for t in tools if t["function"]["name"] == "finish_task")
        params = finish["parameters"]
        params["properties"]["review_decision"] = {
            "type": "string",
            "enum": list(DECISIONS),
            "description": "Approve the supplied draft or request revisions. Explain in summary.",
        }
        params["required"].append("review_decision")
    elif item["recipient"] == state["scenario"]["roles"][0]["agent_id"] and not item["depth"]:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": REQUEST,
                    "description": "Privately send ONLY the listed .md/.txt files to "
                    + ", ".join(peers)
                    + " for independent review. Include all deliverables, up to 16384 bytes total.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "paths": {
                                "type": "array",
                                "minItems": 1,
                                "maxItems": MAX_FILES,
                                "items": {"type": "string"},
                            }
                        },
                        "required": ["paths"],
                        "additionalProperties": False,
                    },
                },
            }
        )
