"""Minimal, isolated two-agent delegation over private workspaces.

This module is deliberately small: one Coordinator can delegate one concrete
task to one Coder, receive a single published artifact descriptor, import only
that artifact, verify it, and write its own summary. It is not a negotiation,
group-chat, memory, or autonomous-model implementation. The offline demo uses a
deterministic scripted provider and is clearly marked as a fixture.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from nlp_agents.graph import build_graph
from nlp_agents.sandbox import DockerSandbox, SandboxError
from nlp_agents.workspace import Workspace, WorkspaceError

DEFAULT_MAX_DEPTH = 2
DEFAULT_MAX_HOPS = 4
DEFAULT_MAX_TASK_BYTES = 8 * 1024
DEFAULT_MAX_ARTIFACT_BYTES = 64 * 1024
DEFAULT_TASK = "Create result.txt containing 'Docker sandbox delegation works.'"
DEFAULT_TASK_ID = "task-1"
DEFAULT_EXPECTED_WORDS = 4
ARTIFACT_SUFFIXES = frozenset({".md", ".txt"})
FIXTURE_NOTE = (
    "Deterministic scripted fixture for delegation plumbing; NOT autonomous model "
    "collaboration, negotiation, or a shared chat history."
)
DEFAULT_CODER_CODE = (
    "from pathlib import Path\n"
    'Path("result.txt").write_text("Docker sandbox delegation works.\\n", encoding="utf-8")\n'
    'Path("private-coder-note.txt").write_text("This file stays private.\\n", '
    'encoding="utf-8")\n'
    'print("result.txt written")\n'
)


class CollaborationError(ValueError):
    """A rejected or failed collaboration operation with a stable code."""

    def __init__(self, message: str, code: str = "collaboration_error"):
        super().__init__(message)
        self.code = code


class TaskEvent(TypedDict, total=False):
    type: str
    sender: str
    recipient: str
    task_id: str
    status: str
    task: str
    depth: int
    hop: int


class MessageEvent(TypedDict, total=False):
    type: str
    sender: str
    recipient: str
    task_id: str
    status: str
    content: str


@dataclass(frozen=True)
class AgentContext:
    agent_id: str
    workspace: Workspace


class CollaborationBus:
    """Route typed events between registered agents without sharing histories."""

    def __init__(
        self,
        *,
        max_depth: int = DEFAULT_MAX_DEPTH,
        max_hops: int = DEFAULT_MAX_HOPS,
        max_task_bytes: int = DEFAULT_MAX_TASK_BYTES,
        max_artifact_bytes: int = DEFAULT_MAX_ARTIFACT_BYTES,
    ):
        self.max_depth = self._positive_int("max_depth", max_depth)
        self.max_hops = self._positive_int("max_hops", max_hops)
        self.max_task_bytes = self._positive_int("max_task_bytes", max_task_bytes)
        self.max_artifact_bytes = self._positive_int("max_artifact_bytes", max_artifact_bytes)
        self._agents: dict[str, AgentContext] = {}
        self._inboxes: dict[str, list[dict]] = {}
        self._events: list[dict] = []
        self._artifacts: dict[str, dict] = {}
        self._hop_count = 0
        self._active_chain: list[str] = []

    @staticmethod
    def _positive_int(name: str, value: object) -> int:
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            raise CollaborationError(f"{name} must be a positive integer", "invalid_config")
        return value

    @staticmethod
    def _task_id(value: object) -> str:
        if not isinstance(value, str) or not value or len(value) > 128:
            raise CollaborationError("task_id must be a non-empty string", "invalid_task_id")
        if any(character.isspace() for character in value):
            raise CollaborationError("task_id must not contain whitespace", "invalid_task_id")
        return value

    def register(self, agent_id: str, workspace: Workspace) -> AgentContext:
        if not isinstance(workspace, Workspace):
            raise CollaborationError("A Workspace is required", "invalid_workspace")
        if agent_id != workspace.agent_id:
            raise CollaborationError("agent_id must match the workspace agent_id", "agent_mismatch")
        if agent_id in self._agents:
            raise CollaborationError(f"Agent already registered: {agent_id}", "duplicate_agent")
        context = AgentContext(agent_id, workspace)
        self._agents[agent_id] = context
        self._inboxes[agent_id] = []
        return context

    def _require_agent(self, agent_id: object) -> AgentContext:
        if not isinstance(agent_id, str) or agent_id not in self._agents:
            raise CollaborationError(f"Unknown agent: {agent_id}", "unknown_agent")
        return self._agents[agent_id]

    def _event(
        self,
        event_type: str,
        sender: str,
        recipient: str,
        task_id: str,
        status: str,
        **extra: object,
    ) -> dict:
        event = {
            "type": event_type,
            "sender": sender,
            "recipient": recipient,
            "task_id": task_id,
            "status": status,
            **extra,
        }
        self._events.append(event)
        self._inboxes[recipient].append(copy.deepcopy(event))
        return event

    @property
    def events(self) -> list[dict]:
        return copy.deepcopy(self._events)

    @property
    def artifact_descriptors(self) -> list[dict]:
        return [copy.deepcopy(entry["descriptor"]) for entry in self._artifacts.values()]

    def inbox(self, agent_id: str) -> list[dict]:
        self._require_agent(agent_id)
        return copy.deepcopy(self._inboxes[agent_id])

    def delegate_task(
        self,
        sender: str,
        recipient: str,
        task: str,
        task_id: str = DEFAULT_TASK_ID,
        *,
        depth: int = 0,
        chain: tuple[str, ...] | list[str] | None = None,
    ) -> dict:
        """Assign one concrete task, rejecting self, cyclic, and unbounded delegation."""
        self._require_agent(sender)
        self._require_agent(recipient)
        task_id = self._task_id(task_id)
        if sender == recipient:
            raise CollaborationError("An agent cannot delegate to itself", "self_delegation")
        if not isinstance(depth, int) or isinstance(depth, bool) or depth < 0:
            raise CollaborationError("depth must be a non-negative integer", "invalid_depth")

        if chain is None:
            chain_tuple = tuple(self._active_chain) or (sender,)
        elif isinstance(chain, (tuple, list)) and all(isinstance(item, str) for item in chain):
            chain_tuple = tuple(chain)
        else:
            raise CollaborationError("chain must be a sequence of agent ids", "invalid_chain")
        if recipient in chain_tuple:
            raise CollaborationError(
                f"Cyclic delegation rejected: {' -> '.join((*chain_tuple, recipient))}",
                "cyclic_delegation",
            )
        if depth >= self.max_depth:
            raise CollaborationError(
                f"Delegation depth {depth} exceeds limit {self.max_depth}",
                "delegation_depth",
            )
        if self._hop_count >= self.max_hops:
            raise CollaborationError(
                f"Delegation hop limit {self.max_hops} reached", "delegation_hops"
            )
        if not isinstance(task, str) or not task.strip():
            raise CollaborationError("task must be a non-empty string", "invalid_task")
        if len(task.encode("utf-8")) > self.max_task_bytes:
            raise CollaborationError("task is too large", "task_too_large")

        self._hop_count += 1
        event = self._event(
            "task",
            sender,
            recipient,
            task_id,
            "assigned",
            task=task,
            depth=depth,
            hop=self._hop_count,
        )
        return copy.deepcopy(event)

    @contextmanager
    def delegation(
        self,
        sender: str,
        recipient: str,
        task: str,
        task_id: str = DEFAULT_TASK_ID,
        *,
        depth: int = 0,
    ) -> Iterator[dict]:
        """Keep the active sender/recipient chain while nested agents delegate."""
        before = tuple(self._active_chain)
        chain = before or (sender,)
        event = self.delegate_task(
            sender,
            recipient,
            task,
            task_id,
            depth=depth,
            chain=chain,
        )
        self._active_chain = [*chain, recipient]
        try:
            yield event
        finally:
            self._active_chain = list(before)

    def send_message(
        self,
        sender: str,
        recipient: str,
        task_id: str,
        status: str,
        content: str = "",
    ) -> dict:
        """Route a typed message only to the recipient's private inbox."""
        self._require_agent(sender)
        self._require_agent(recipient)
        task_id = self._task_id(task_id)
        if not isinstance(status, str) or not status or len(status) > 64:
            raise CollaborationError("status must be a short non-empty string", "invalid_status")
        if not isinstance(content, str):
            raise CollaborationError("content must be a string", "invalid_message")
        if len(content.encode("utf-8")) > self.max_task_bytes:
            raise CollaborationError("content is too large", "message_too_large")
        event = self._event("message", sender, recipient, task_id, status, content=content)
        return copy.deepcopy(event)

    @staticmethod
    def _artifact_path(path: object) -> PurePosixPath:
        if not isinstance(path, str) or not path or "\x00" in path or "\\" in path:
            raise CollaborationError("artifact path is invalid", "invalid_artifact_path")
        pure = PurePosixPath(path)
        parts = path.split("/")
        if (
            pure.is_absolute()
            or path.startswith("/")
            or any(part in {"", ".", ".."} for part in parts)
        ):
            raise CollaborationError("artifact path escapes the workspace", "artifact_path_escape")
        if pure.parts != tuple(parts) or pure.suffix.lower() not in ARTIFACT_SUFFIXES:
            raise CollaborationError(
                "only .md and .txt artifacts are allowed", "invalid_artifact_type"
            )
        return pure

    def publish_artifact(
        self,
        sender: str,
        path: str,
        authorized_importers: list[str] | tuple[str, ...] | set[str],
        task_id: str = DEFAULT_TASK_ID,
        *,
        media_type: str | None = None,
    ) -> dict:
        """Publish one text artifact and authorize named importers only."""
        context = self._require_agent(sender)
        task_id = self._task_id(task_id)
        if isinstance(authorized_importers, str) or not isinstance(
            authorized_importers, (list, tuple, set)
        ):
            raise CollaborationError(
                "authorized_importers must be a collection of agent ids",
                "invalid_importers",
            )
        importers = sorted(set(authorized_importers))
        if not importers:
            raise CollaborationError("At least one importer is required", "invalid_importers")
        for importer in importers:
            self._require_agent(importer)
            if importer == sender:
                raise CollaborationError(
                    "An artifact owner cannot be its own importer", "artifact_self_import"
                )

        relative = self._artifact_path(path)
        read = context.workspace.read_text(relative.as_posix())
        content = read["content"]
        encoded = content.encode("utf-8")
        if len(encoded) > self.max_artifact_bytes:
            raise CollaborationError("artifact is too large", "artifact_too_large")
        inferred_type = "text/markdown" if relative.suffix.lower() == ".md" else "text/plain"
        if media_type is not None and media_type != inferred_type:
            raise CollaborationError(
                "media_type does not match the artifact suffix", "invalid_media_type"
            )

        artifact_id = f"artifact-{len(self._artifacts) + 1}"
        descriptor = {
            "artifact_id": artifact_id,
            "owner": sender,
            "path": relative.as_posix(),
            "type": inferred_type,
            "size_bytes": len(encoded),
            "sha256": hashlib.sha256(encoded).hexdigest(),
            "task_id": task_id,
            "authorized_importers": importers,
        }
        self._artifacts[artifact_id] = {
            "descriptor": copy.deepcopy(descriptor),
            "content": content,
        }
        for importer in importers:
            self._event(
                "artifact_published",
                sender,
                importer,
                task_id,
                "published",
                artifact=copy.deepcopy(descriptor),
            )
        return copy.deepcopy(descriptor)

    def _artifact_entry(self, artifact: object) -> dict:
        if isinstance(artifact, str):
            artifact_id = artifact
        elif isinstance(artifact, dict):
            artifact_id = artifact.get("artifact_id")
        else:
            raise CollaborationError("artifact must be an id or descriptor", "invalid_artifact")
        if not isinstance(artifact_id, str) or artifact_id not in self._artifacts:
            raise CollaborationError("Unknown artifact", "unknown_artifact")
        entry = self._artifacts[artifact_id]
        if isinstance(artifact, dict):
            for field in ("owner", "path", "type", "size_bytes", "sha256", "task_id"):
                if field in artifact and artifact[field] != entry["descriptor"][field]:
                    raise CollaborationError(
                        f"Artifact descriptor field {field!r} was tampered with",
                        "artifact_integrity",
                    )
        return entry

    def import_artifact(
        self,
        importer: str,
        artifact: str | dict,
        *,
        target_path: str | None = None,
    ) -> dict:
        """Import exactly one authorized artifact, never a directory tree."""
        importer_context = self._require_agent(importer)
        entry = self._artifact_entry(artifact)
        descriptor = entry["descriptor"]
        if importer not in descriptor["authorized_importers"]:
            raise CollaborationError(
                f"Agent {importer} is not authorized to import {descriptor['artifact_id']}",
                "unauthorized_artifact",
            )
        content = entry["content"]
        encoded = content.encode("utf-8")
        if len(encoded) != descriptor["size_bytes"]:
            raise CollaborationError("Artifact size changed", "artifact_integrity")
        if hashlib.sha256(encoded).hexdigest() != descriptor["sha256"]:
            raise CollaborationError("Artifact digest changed", "artifact_integrity")

        source_relative = self._artifact_path(descriptor["path"])
        if target_path is None:
            target_path = source_relative.name
        if not isinstance(target_path, str) or not target_path:
            raise CollaborationError(
                "target_path must be a non-empty string", "invalid_target_path"
            )
        self._artifact_path(target_path)
        written = importer_context.workspace.write_text(target_path, content)
        event = self._event(
            "artifact_imported",
            descriptor["owner"],
            importer,
            descriptor["task_id"],
            "imported",
            artifact=copy.deepcopy(descriptor),
            target_path=written["path"],
        )
        return {
            "artifact": copy.deepcopy(descriptor),
            "target_path": written["path"],
            "size_bytes": written["size_bytes"],
            "event": copy.deepcopy(event),
        }


class CollaborationState(TypedDict):
    task: str
    task_id: str
    artifact: dict | None
    summary: dict | None
    model_calls: int
    word_count: int
    verified: bool


class ScriptedCoderProvider:
    """Deterministic fixture provider; it is not a language model."""

    def __init__(self, code: str = DEFAULT_CODER_CODE):
        if not isinstance(code, str) or not code:
            raise CollaborationError("coder code must be a non-empty string", "invalid_code")
        self.code = code
        self.calls = 0

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        self.calls += 1
        if messages and messages[-1].get("role") == "tool":
            return {"role": "assistant", "content": "Coder fixture finished."}
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "collab-python-1",
                    "type": "function",
                    "function": {
                        "name": "execute_python",
                        "arguments": json.dumps({"code": self.code}),
                    },
                }
            ],
        }


def _coder_tool_result(result: dict) -> dict:
    observations = [
        json.loads(message["content"])
        for message in result["messages"]
        if message.get("role") == "tool" and isinstance(message.get("content"), str)
    ]
    if not observations:
        raise CollaborationError("Coder did not call execute_python", "coder_tool_missing")
    observation = observations[-1]
    if "error" in observation:
        raise CollaborationError(
            str(observation["error"]),
            str(observation.get("code") or "sandbox_failed"),
        )
    if observation.get("timed_out") or observation.get("exit_code") != 0:
        raise CollaborationError(
            "Coder sandbox execution failed",
            "sandbox_failed",
        )
    return observation


def build_collaboration_graph(
    bus: CollaborationBus,
    coordinator: Workspace,
    coder: Workspace,
    sandbox: DockerSandbox,
    *,
    task_id: str = DEFAULT_TASK_ID,
    expected_word_count: int = DEFAULT_EXPECTED_WORDS,
    coder_code: str = DEFAULT_CODER_CODE,
):
    """Build a small LangGraph: assign -> coder execution -> import/verify/summary."""
    if coordinator.agent_id == coder.agent_id:
        raise CollaborationError("Coordinator and Coder must be distinct", "agent_collision")
    if (
        not isinstance(expected_word_count, int)
        or isinstance(expected_word_count, bool)
        or expected_word_count < 1
    ):
        raise CollaborationError(
            "expected_word_count must be a positive integer", "invalid_expected_words"
        )
    coordinator_id = coordinator.agent_id
    coder_id = coder.agent_id

    def assign(state: CollaborationState) -> dict:
        event = bus.delegate_task(
            coordinator_id,
            coder_id,
            state["task"],
            state["task_id"],
            depth=0,
        )
        return {"task_id": event["task_id"]}

    def run_coder(state: CollaborationState) -> dict:
        provider = ScriptedCoderProvider(coder_code)
        coder_result = build_graph(
            provider,
            workspace=coder,
            sandbox=sandbox,
            max_model_calls=4,
        ).invoke(
            {
                "messages": [
                    {"role": "system", "content": "Fixture coder: use execute_python once."},
                    {"role": "user", "content": state["task"]},
                ],
                "model_calls": 0,
            }
        )
        _coder_tool_result(coder_result)
        try:
            coder.read_text("result.txt")
        except WorkspaceError as exc:
            raise CollaborationError(
                "Coder did not produce result.txt", "artifact_missing"
            ) from exc
        artifact = bus.publish_artifact(
            coder_id,
            "result.txt",
            [coordinator_id],
            state["task_id"],
        )
        bus.send_message(
            coder_id,
            coordinator_id,
            state["task_id"],
            "completed",
            f"Published {artifact['artifact_id']} ({artifact['size_bytes']} bytes).",
        )
        return {
            "artifact": artifact,
            "model_calls": coder_result["model_calls"],
        }

    def import_and_summarize(state: CollaborationState) -> dict:
        artifact = state.get("artifact")
        if not isinstance(artifact, dict):
            raise CollaborationError("No artifact descriptor to import", "artifact_missing")
        imported = bus.import_artifact(
            coordinator_id,
            artifact,
            target_path="imports/result.txt",
        )
        read = coordinator.read_text(imported["target_path"])
        content = read["content"]
        word_count = len(content.split())
        if word_count != expected_word_count:
            raise CollaborationError(
                f"Word count {word_count} did not match expected {expected_word_count}",
                "verification_failed",
            )
        if hashlib.sha256(content.encode("utf-8")).hexdigest() != artifact["sha256"]:
            raise CollaborationError("Imported content digest mismatch", "verification_failed")

        summary_text = (
            "# Two-agent delegation summary\n\n"
            f"- Task: {state['task']}\n"
            f"- Task ID: {state['task_id']}\n"
            f"- Coder artifact: {artifact['path']} "
            f"({artifact['size_bytes']} bytes, sha256 {artifact['sha256']})\n"
            f"- Imported only as: {imported['target_path']}\n"
            f"- Verified word count: {word_count}\n"
            "- Status: verified\n"
        )
        written = coordinator.write_text("summary.md", summary_text)
        summary = {
            "path": written["path"],
            "size_bytes": written["size_bytes"],
            "sha256": hashlib.sha256(summary_text.encode("utf-8")).hexdigest(),
            "word_count": word_count,
        }
        bus.send_message(
            coordinator_id,
            coder_id,
            state["task_id"],
            "verified",
            "Coordinator imported and verified result.txt; summary.md written.",
        )
        return {"summary": summary, "word_count": word_count, "verified": True}

    builder = StateGraph(CollaborationState)
    builder.add_node("assign", assign)
    builder.add_node("coder", run_coder)
    builder.add_node("import", import_and_summarize)
    builder.add_edge(START, "assign")
    builder.add_edge("assign", "coder")
    builder.add_edge("coder", "import")
    builder.add_edge("import", END)
    return builder.compile()


def run_two_agent_demo(
    coordinator_workspace: Workspace,
    coder_workspace: Workspace,
    sandbox: DockerSandbox,
    *,
    task: str = DEFAULT_TASK,
    task_id: str = DEFAULT_TASK_ID,
    expected_word_count: int = DEFAULT_EXPECTED_WORDS,
    max_depth: int = DEFAULT_MAX_DEPTH,
    max_hops: int = DEFAULT_MAX_HOPS,
) -> dict:
    """Run the deterministic two-agent fixture and return events plus artifacts."""
    if not isinstance(task, str) or not task.strip():
        raise CollaborationError("task must be a non-empty string", "invalid_task")
    bus = CollaborationBus(max_depth=max_depth, max_hops=max_hops)
    bus.register(coordinator_workspace.agent_id, coordinator_workspace)
    bus.register(coder_workspace.agent_id, coder_workspace)
    graph = build_collaboration_graph(
        bus,
        coordinator_workspace,
        coder_workspace,
        sandbox,
        task_id=task_id,
        expected_word_count=expected_word_count,
    )

    error: str | None = None
    error_code: str | None = None
    result: dict = {}
    checks: list[dict] = []
    try:
        result = graph.invoke(
            {
                "task": task,
                "task_id": task_id,
                "artifact": None,
                "summary": None,
                "model_calls": 0,
                "word_count": 0,
                "verified": False,
            }
        )
        checks.append({"name": "delegation_completed", "passed": True})
    except (CollaborationError, SandboxError, WorkspaceError, RuntimeError) as exc:
        error = str(exc)
        error_code = getattr(exc, "code", "collaboration_error")
        checks.append({"name": "delegation_completed", "passed": False})

    artifact = result.get("artifact") if isinstance(result, dict) else None
    summary = result.get("summary") if isinstance(result, dict) else None
    imported_target = "imports/result.txt"
    imported_event = next(
        (
            event
            for event in reversed(bus.events)
            if event.get("type") == "artifact_imported"
            and event.get("recipient") == coordinator_workspace.agent_id
        ),
        None,
    )
    if imported_event:
        imported_target = str(imported_event.get("target_path", imported_target))

    coder_content = None
    try:
        coder_content = coder_workspace.read_text("result.txt")["content"]
        checks.append({"name": "coder_result_exists", "passed": bool(coder_content)})
    except WorkspaceError:
        checks.append({"name": "coder_result_exists", "passed": False})

    import_content = None
    try:
        import_content = coordinator_workspace.read_text(imported_target)["content"]
        checks.append({"name": "artifact_imported", "passed": True})
    except WorkspaceError:
        checks.append({"name": "artifact_imported", "passed": False})

    checks.append(
        {
            "name": "imported_matches_coder",
            "passed": coder_content is not None and import_content == coder_content,
        }
    )
    checks.append(
        {
            "name": "word_count_verified",
            "passed": import_content is not None
            and len(import_content.split()) == expected_word_count,
        }
    )
    checks.append(
        {
            "name": "only_result_artifact_imported",
            "passed": not (coordinator_workspace.agent_dir / "private-coder-note.txt").exists(),
        }
    )
    summary_text = ""
    try:
        summary_text = coordinator_workspace.read_text("summary.md")["content"]
    except WorkspaceError:
        pass
    checks.append(
        {
            "name": "summary_written",
            "passed": "Status: verified" in summary_text and "word count" in summary_text,
        }
    )
    checks.append(
        {
            "name": "coder_private_workspace_not_shared",
            "passed": not (coder_workspace.agent_dir / "summary.md").exists(),
        }
    )

    verified = bool(result.get("verified")) and all(check["passed"] for check in checks)
    artifacts = {
        "published": copy.deepcopy(artifact),
        "import": {
            "path": imported_target,
            "present": import_content is not None,
        },
        "summary": {
            "path": "summary.md",
            "present": bool(summary_text),
            "descriptor": copy.deepcopy(summary),
        },
    }
    payload = {
        "demo": "two-agent-fixture",
        "fixture": True,
        "autonomous": False,
        "provider": "collaboration-demo",
        "mode": "offline",
        "offline": True,
        "note": FIXTURE_NOTE,
        "task": task,
        "task_id": task_id,
        "verified": verified,
        "status": "ok" if verified else "failed",
        "checks": checks,
        "events": bus.events,
        "inboxes": {
            coordinator_workspace.agent_id: bus.inbox(coordinator_workspace.agent_id),
            coder_workspace.agent_id: bus.inbox(coder_workspace.agent_id),
        },
        "artifacts": artifacts,
        "model_calls": result.get("model_calls", 0) if isinstance(result, dict) else 0,
        "expected_word_count": expected_word_count,
        "sandbox": {
            "backend": "docker",
            "explicit": True,
            "image": getattr(sandbox, "image", "unknown"),
        },
    }
    if error is not None:
        payload["error"] = error
        payload["code"] = error_code
    return payload
