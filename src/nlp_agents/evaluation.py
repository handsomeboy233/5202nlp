"""Reusable evaluation report over external scenarios and saved sessions.

The default remains the six-task mid-test report. An optional root
``evaluation_suite.json`` makes the declared scenario/task inventory
authoritative for a larger or smaller course evaluation. The report is
deliberately a small local evaluation view, not an official benchmark scorer.
It reads persisted session JSON and artifact metadata only; it never constructs
a provider, reads credentials or copies private transcript content into the
report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from nlp_agents.provenance import checkout_revision
from nlp_agents.scenario import Scenario, ScenarioError, discover_suite
from nlp_agents.strict_json import parse_json
from nlp_agents.subtasks import summarize_subtask_returns, summarize_subtask_reviews
from nlp_agents.team import (
    TeamError,
    _atomic_write_text,
    _observation_status,
    _protect_session_output,
    _unwrap_legacy_tool_envelope,
    _validate_state,
    resolve_session_path,
)
from nlp_agents.workspace import html_export_digest, source_manifest

REPORT_TITLE = "Mid-test Six-Task Report"
EXPECTED_SCENARIOS = 3
EXPECTED_TASKS = 6
TERMINAL_STATUSES = frozenset(
    {"ACCEPTED", "REJECTED", "UNREVIEWED", "FAILED", "TIMEOUT", "BUDGET_EXHAUSTED"}
)
WAITING_STATUSES = frozenset({"RUNNING", "WAITING_HUMAN"})
STATUSES = (
    "ACCEPTED",
    "REJECTED",
    "UNREVIEWED",
    "FAILED",
    "TIMEOUT",
    "BUDGET_EXHAUSTED",
    "WAITING_HUMAN",
    "RUNNING",
    "NOT_RUN",
)
_ISO_KEYS = ("started_at", "finished_at", "created_at")
_HASH_RE = re.compile(r"[0-9a-f]{64}\Z")


class EvaluationError(ValueError):
    """A rejected report input with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "evaluation_error"):
        super().__init__(message)
        self.code = code


def _md(value: object) -> str:
    """Escape a value for one Markdown table cell or list line."""
    text = "" if value is None else str(value)
    text = text.replace("\r", " ").replace("\n", " ")
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    for character in ("\\", "`", "|", "[", "]", "*"):
        text = text.replace(character, f"\\{character}")
    return text


def _parse_time(value: object, *, require_zone: bool = False) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return None if require_zone else parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    except (ValueError, OverflowError):
        return None


def _seconds(start: datetime | None, end: datetime | None) -> float | None:
    if start is None or end is None or end < start:
        return None
    return round((end - start).total_seconds(), 6)


def _current_commit() -> tuple[str | None, str]:
    return checkout_revision(__file__)



def _canonical_hash(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def _scenario_payload(scenario: Scenario) -> dict:
    return {
        "scenario_id": scenario.scenario_id,
        "roles": [
            {"agent_id": role.agent_id, "role": role.role, "prompt": role.prompt}
            for role in scenario.roles
        ],
        "tasks": [
            {"task_id": task.task_id, "title": task.title, "text": task.text}
            for task in scenario.tasks
        ],
    }


def _scenario_fingerprint(scenario: Scenario) -> str:
    return _canonical_hash(_scenario_payload(scenario))


def _task_fingerprint(scenario: Scenario, task_id: str) -> str:
    task = next(item for item in scenario.tasks if item.task_id == task_id)
    return _canonical_hash(
        {
            "scenario_id": scenario.scenario_id,
            "task_id": task.task_id,
            "title": task.title,
            "text": task.text,
        }
    )


def _session_payload(state: dict) -> dict:
    return {
        "scenario_id": state["scenario"].get("scenario_id"),
        "roles": [
            {
                "agent_id": role.get("agent_id"),
                "role": role.get("role"),
                "prompt": role.get("prompt"),
            }
            for role in state["scenario"].get("roles", [])
        ],
        "tasks": [
            {
                "task_id": task.get("task_id"),
                "title": task.get("title"),
                "text": task.get("text"),
            }
            for task in state["scenario"].get("tasks", [])
        ],
    }


def _load_session(path: str | Path) -> tuple[Path, dict]:
    resolved = resolve_session_path(path)
    if resolved.is_symlink():
        raise EvaluationError("Session path must not be a symlink", "symlink_escape")
    try:
        raw = resolved.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise EvaluationError(f"Session does not exist: {path}", "session_missing") from exc
    except OSError as exc:
        raise EvaluationError("Session could not be read", "session_unreadable") from exc
    try:
        state = parse_json(raw)
    except ValueError as exc:
        raise EvaluationError("Session is not valid JSON", "invalid_state") from exc
    try:
        _validate_state(state)
    except TeamError as exc:
        raise EvaluationError(str(exc), exc.code) from exc
    _check_completion_evidence(state)
    return resolved, state


def _timeout_like(error: object) -> bool:
    if not isinstance(error, dict):
        return False
    if str(error.get("code") or "").casefold() in {"timeout", "timed_out"}:
        return True
    text = f"{error.get('type', '')} {error.get('message', '')}".casefold()
    return "timeout" in text or "timed out" in text


def _event_for_task(state: dict, task_id: str, types: set[str]) -> dict | None:
    matches = [
        event
        for event in state.get("event_log", [])
        if event.get("task_id") == task_id and event.get("type") in types
    ]
    return matches[-1] if matches else None


def _check_completion_evidence(state: dict) -> None:
    """Cross-check the recorded outcome before counting a human decision."""
    for task_id, task in state["tasks"].items():
        if task["delivered"] != (task["status"] == "delivered"):
            raise EvaluationError("Inconsistent task delivery flag", "invalid_state")
        entry = state["acceptance"][task_id]
        verdict = entry["verdict"]
        if verdict == "unreviewed":
            continue
        # A revision or a new delivery invalidates all earlier review events.
        finish = last = None
        for event in state["event_log"]:
            if event.get("task_id") != task_id:
                continue
            if event["type"] in ("session_revision", "task_started"):
                finish = last = None
            elif event["type"] == "finish_task":
                finish, last = event, None
            elif event["type"] in ("task_accepted", "task_rejected"):
                last = event
        reviewed = _parse_time(entry.get("reviewed_at"), require_zone=True)
        conflict = "reason" if verdict == "accepted" else "evidence"
        if (
            not task["delivered"]
            or reviewed is None
            or entry.get(conflict)
            or not finish
            or finish["status"] != "delivered"
            or not last
            or last["sender"] != "human"
            or last["status"] != verdict
            or last["type"] != f"task_{verdict}"
        ):
            raise EvaluationError("Inconsistent human review record", "invalid_state")
        # Missing legacy timing remains unknown. Known times bound the decision.
        logged = _parse_time(last.get("timestamp"))
        ends = (_parse_time(task.get("finished_at")), _parse_time(finish.get("timestamp")))
        if (logged is not None and reviewed > logged) or any(
            end is not None and reviewed < end for end in ends
        ):
            raise EvaluationError("Review time contradicts delivery or decision", "invalid_state")


def _task_status(task: dict, verdict: str) -> str:
    if task.get("delivered"):
        if verdict == "accepted":
            return "ACCEPTED"
        if verdict == "rejected":
            return "REJECTED"
        return "UNREVIEWED"
    status = task.get("status")
    if status == "budget_exhausted":
        return "BUDGET_EXHAUSTED"
    if status == "failed":
        return "TIMEOUT" if _timeout_like(task.get("error")) else "FAILED"
    if status == "waiting_human":
        return "WAITING_HUMAN"
    if status == "running":
        return "RUNNING"
    return "NOT_RUN"


def _human_waits(state: dict, generated: datetime) -> dict:
    requests: dict[str, dict] = {}
    replies: dict[str, dict] = {}
    for event in state.get("event_log", []):
        request_id = event.get("request_id")
        if not isinstance(request_id, str):
            continue
        if event.get("type") in {"human_request", "approval_request"}:
            requests[request_id] = event
        elif event.get("type") == "human_reply":
            replies[request_id] = event
    per_task: dict[str, float] = {}
    total = 0.0
    ongoing = 0.0
    for request_id, request in requests.items():
        start = _parse_time(request.get("timestamp"))
        reply = replies.get(request_id)
        task_id = request.get("task_id")
        if reply is not None:
            duration = _seconds(start, _parse_time(reply.get("timestamp")))
            if duration is not None:
                total += duration
                if isinstance(task_id, str):
                    per_task[task_id] = per_task.get(task_id, 0.0) + duration
        elif start is not None:
            ongoing += max(0.0, (generated - start).total_seconds())
    return {
        "total_seconds": round(total, 6),
        "ongoing_seconds": round(ongoing, 6),
        "per_task": {key: round(value, 6) for key, value in per_task.items()},
    }


def _artifact_manifest(state: dict, session_path: Path) -> dict[str, list[dict]]:
    root = session_path.parent / state["workspace_root"]
    manifest: dict[str, list[dict]] = {}
    # The shared workspace can change across tasks. Compare to the most
    # recent accepted workspace snapshot, not every historical task at once.
    review_order = {
        event["task_id"]: index
        for index, event in enumerate(state["event_log"])
        if event["type"] == "task_accepted" and isinstance(event["task_id"], str)
    }
    reviews = [
        (
            _parse_time(item.get("reviewed_at")) or datetime.min.replace(tzinfo=UTC),
            review_order.get(task_id, -1),
            task_id,
            state["tasks"][task_id].get("reviewed_files"),
        )
        for task_id, item in state["acceptance"].items()
        if item["verdict"] == "accepted"
    ]
    _, _, review_id, baseline = max(reviews, default=(None, None, None, None))
    for agent_id in state["agents"]:
        agent_dir = root / agent_id
        entries = source_manifest(agent_dir)
        previous = {row["path"]: row for row in (baseline or {}).get(agent_id, [])}
        for current in entries:
            saved = previous.pop(current["path"], None)
            expected = saved["sha256"] if saved else None
            current.update(
                exists=True,
                reference_task_id=review_id if saved else None,
                reviewed_sha256=expected,
                hash_matches=current["sha256"] == expected if saved else None,
            )
        for saved in previous.values():
            entries.append(
                {
                    "path": saved["path"],
                    "format": saved["format"],
                    "exists": False,
                    "reference_task_id": review_id,
                    "reviewed_sha256": saved["sha256"],
                    "sha256": None,
                    "hash_matches": False,
                }
            )
        for descriptor in state.get("exports", []):
            if descriptor.get("agent_id") != agent_id:
                continue
            actual = html_export_digest(agent_dir, descriptor.get("path"))
            recorded = descriptor.get("sha256")
            entries.append(
                {
                    "path": descriptor.get("path"),
                    "format": "html",
                    "task_id": descriptor.get("task_id"),
                    "source_path": descriptor.get("source_path"),
                    "size_bytes": descriptor.get("size_bytes"),
                    "sha256": recorded,
                    "actual_sha256": actual,
                    "exists": actual is not None,
                    "hash_matches": isinstance(recorded, str)
                    and actual is not None
                    and actual == recorded,
                }
            )
        manifest[agent_id] = entries
    return manifest


def _artifact_checks(sessions: dict[str, dict]) -> dict:
    """Count observable workspace files and HTML export records, keeping names private."""
    fields = ("matched", "changed", "missing", "unverified")
    sources = dict.fromkeys(fields, 0)
    exports = dict.fromkeys(fields, 0)
    no_snapshot = 0
    for session in sessions.values():
        state = session["state"]
        no_snapshot += sum(
            decision["verdict"] == "accepted"
            and state["tasks"][task_id].get("reviewed_files") is None
            for task_id, decision in state["acceptance"].items()
        )
        for entries in session["artifacts"].values():
            for row in entries:
                counts = exports if row["format"] == "html" else sources
                if not row["exists"]:
                    counts["missing"] += 1
                elif row["hash_matches"] is None:
                    counts["unverified"] += 1
                elif row["hash_matches"]:
                    counts["matched"] += 1
                else:
                    counts["changed"] += 1
    return {
        "accepted_without_snapshot": no_snapshot,
        "sources": sources,
        "html_exports": exports,
    }


def _public_failure(error: object) -> dict | None:
    """Raw diagnostic text and arbitrary provider metadata stay in the session."""
    if not isinstance(error, dict) or not error:
        return None
    choices = {
        "type": {"ProviderError", "ProviderOutputLimitError", "TeamError", "TimeoutError"},
        "phase": {"provider", "tool_batch"},
        "code": {
            "invalid_model_reply",
            "provider_output_limit",
            "provider_unavailable",
            "timeout",
            "timed_out",
            "tool_limit",
            "interrupted_batch",
            "budget_exhausted",
            "model_mismatch",
            "provider_mismatch",
            "invalid_arguments",
            "invalid_state",
        },
    }
    result = {}
    for field, allowed in choices.items():
        value = error.get(field)
        result[field] = value if isinstance(value, str) and value in allowed else None
    if _timeout_like(error):
        result["code"] = "timeout"
    return result


def _public_code_metadata(code: object) -> dict:
    if not isinstance(code, dict):
        return {}
    commit = code.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{7,64}", commit):
        return {"commit": None, "source": "unavailable"}
    origin = "git_rev_parse" if code.get("source") == "git_rev_parse" else "recorded"
    return {"commit": commit, "source": origin}


def _session_record(
    path: Path,
    state: dict,
    scenario: Scenario,
    generated: datetime,
) -> dict:
    usage = state["budget"].get("usage", {})
    waits = _human_waits(state, generated)
    return {
        "path": str(path),
        "session_id": state.get("session_id"),
        "scenario_id": scenario.scenario_id,
        "provider": state["provider"].get("name"),
        "live": bool(state["provider"].get("live")),
        "mode": "live" if state["provider"].get("live") else "offline",
        "model_label": (
            state["provider"].get("model")
            if isinstance(state["provider"].get("model"), str)
            and state["provider"].get("model").strip()
            else None
        ),
        "historical_code": _public_code_metadata(state.get("code")),
        "scenario_fingerprint": _scenario_fingerprint(scenario),
        "session_scenario_fingerprint": _canonical_hash(_session_payload(state)),
        "requests_used": state["budget"].get("requests_used"),
        "max_requests": state["budget"].get("max_requests"),
        "steps_used": state["budget"].get("steps_used"),
        "max_steps": state["budget"].get("max_steps"),
        "usage": {
            key: usage.get(key) if isinstance(usage.get(key), int) else None
            for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        }
        | {"unknown_calls": usage.get("unknown_calls", 0)},
        "active_seconds": state["timing"].get("active_seconds"),
        "human_wait_seconds": waits["total_seconds"],
        "ongoing_human_wait_seconds": waits["ongoing_seconds"],
        "event_count": len(state.get("event_log", [])),
        "dialogue_messages": sum(
            len(agent.get("messages", [])) for agent in state["agents"].values()
        ),
        "agent_message_counts": {
            agent_id: len(agent.get("messages", [])) for agent_id, agent in state["agents"].items()
        },
        "artifacts": _artifact_manifest(state, path),
        "waits": waits,
        "state": state,
    }


def _task_metric(
    scenario: Scenario,
    task_id: str,
    session: dict | None,
    generated: datetime,
) -> dict:
    fingerprint = _task_fingerprint(scenario, task_id)
    base = {
        "scenario_id": scenario.scenario_id,
        "task_id": task_id,
        "source_fingerprint": fingerprint,
        "status": "NOT_RUN",
        "delivered": False,
        "verdict": "unreviewed",
        "session_id": None,
        "session_path": None,
        "started_at": None,
        "terminal_at": None,
        "wall_seconds": None,
        "ongoing": False,
        "active_seconds": None,
        "active_time": "unavailable",
        "human_wait_seconds": None,
        "human_wait_ongoing_seconds": None,
        "requests_used": None,
        "evidence": None,
        "failure": None,
    }
    if session is None:
        return base
    state = session["state"]
    task = state["tasks"].get(task_id)
    if task is None:
        return base
    base["requests_used"] = task.get("requests_used")
    acceptance = state["acceptance"].get(task_id, {})
    verdict = acceptance.get("verdict", "unreviewed")
    status = _task_status(task, verdict)
    if status == "NOT_RUN":
        return base

    started_at = task.get("started_at")
    start = _parse_time(started_at)
    if start is None:
        started_at = (_event_for_task(state, task_id, {"task_started"}) or {}).get("timestamp")
        start = _parse_time(started_at)
    finished_at = task.get("finished_at")
    terminal = _parse_time(finished_at)
    if terminal is None:
        finished_at = None
    if terminal is None and status in {
        "FAILED",
        "TIMEOUT",
        "BUDGET_EXHAUSTED",
    }:
        event_types = {"provider_error", "budget_exhausted"}
        event = _event_for_task(state, task_id, event_types)
        if event is not None:
            terminal = _parse_time(event.get("timestamp"))
        if terminal is None and isinstance(task.get("error"), dict):
            terminal = _parse_time(task["error"].get("at"))
    if terminal is None and status in {"ACCEPTED", "REJECTED", "UNREVIEWED"}:
        event = _event_for_task(state, task_id, {"finish_task"})
        if event is not None:
            terminal = _parse_time(event.get("timestamp"))

    wall = _seconds(start, terminal)
    ongoing = status in WAITING_STATUSES
    if ongoing:
        wall = _seconds(start, generated)
    metric = base | {
        "status": status,
        "delivered": bool(task.get("delivered")),
        "verdict": verdict,
        "session_id": session["session_id"],
        "session_path": session["path"],
        "started_at": started_at if start is not None else None,
        "terminal_at": (
            finished_at or terminal.isoformat()
            if terminal is not None and status in TERMINAL_STATUSES
            else None
        ),
        "wall_seconds": wall,
        "ongoing": ongoing,
        "human_wait_seconds": session["waits"]["per_task"].get(task_id),
        "human_wait_ongoing_seconds": (
            session["ongoing_human_wait_seconds"] if status == "WAITING_HUMAN" else None
        ),
        "evidence": acceptance.get("evidence") or acceptance.get("reason"),
        "failure": _public_failure(task.get("error")),
    }
    return metric


def _tool_observations(sessions: dict[str, dict]) -> dict:
    """Cross-check only unambiguous retained replies. History windows may truncate older ones."""
    totals = dict.fromkeys(
        (
            "events",
            "recorded_errors",
            "matched",
            "false_ok",
            "timeouts_as_ok",
            "nonzero_as_ok",
            "other_as_ok",
        ),
        0,
    )
    for session in sessions.values():
        state = session["state"]
        observations = [e for e in state["event_log"] if e["type"] == "tool_observation"]
        totals["events"] += len(observations)
        totals["recorded_errors"] += sum(e["status"] == "error" for e in observations)
        replies = defaultdict(list)
        for role, agent in state["agents"].items():
            for msg in agent["messages"]:
                if msg["role"] == "tool" and msg.get("tool_call_id"):
                    replies[role, msg["tool_call_id"]].append(msg)
        keyed = [
            ((e["sender"], e["tool_call_id"]), e)
            for e in observations
            if isinstance(e.get("tool_call_id"), str) and isinstance(e["sender"], str)
        ]
        frequencies = Counter(key for key, _ in keyed)
        for key, event in keyed:
            if frequencies[key] != 1 or len(replies.get(key, ())) != 1:
                continue
            message = replies[key][0]
            content = _unwrap_legacy_tool_envelope(message)
            try:
                result = json.loads(message.get("content") if content is None else content)
            except (TypeError, ValueError, RecursionError):
                continue
            if not isinstance(result, dict) or result.get("role") == "tool":
                continue
            totals["matched"] += 1
            if event["status"] == "ok" and _observation_status(result) == "error":
                totals["false_ok"] += 1
                if result.get("timed_out") is True:
                    totals["timeouts_as_ok"] += 1
                elif result.get("exit_code") not in (None, 0):
                    totals["nonzero_as_ok"] += 1
                else:
                    totals["other_as_ok"] += 1
    totals["unverified"] = totals["events"] - totals["matched"]
    return totals


def _execution_summary(metrics: list[dict], sessions: dict[str, dict]) -> dict:
    """Avoid treating unfinished work as a delivery or an approval as two answers."""
    delivered = [row for row in metrics if row["delivered"]]
    times = [row["wall_seconds"] for row in delivered if row["wall_seconds"] is not None]
    counts = dict.fromkeys(
        (
            "questions",
            "approval_requests",
            "approved",
            "rejected",
            "group_messages",
            "private_messages",
            "budget_increases",
            "revisions",
        ),
        0,
    )
    kinds = {
        "human_request": "questions",
        "approval_request": "approval_requests",
        "session_revision": "revisions",
        "budget_increased": "budget_increases",
    }
    for session in sessions.values():
        seen = set()
        for event in session["state"]["event_log"]:
            eid = event["event_id"]
            if not isinstance(eid, str) or eid in seen:
                continue
            seen.add(eid)
            kind = event["type"]
            if not isinstance(kind, str):
                continue
            if kind in kinds:
                counts[kinds[kind]] += 1
            elif event["sender"] == "human":
                if kind == "group_message":
                    counts["group_messages"] += 1
                elif kind == "human_message":
                    counts["private_messages"] += 1
                elif kind == "tool_approval" and event["status"] in ("approved", "rejected"):
                    counts[event["status"]] += 1
    return {
        "deliveries": len(delivered),
        "delivery_rate": len(delivered) / len(metrics) if metrics else None,
        "timed_deliveries": len(times),
        "all_tasks_timed": len(times) == len(metrics),
        "delivery_seconds_sum": round(sum(times), 6) if times else None,
        "human_events": counts,
    }


def _memory_usage(sessions: dict[str, dict]) -> dict:
    """Measure prepared contexts. A reservation can predate instrumentation or fail early."""
    totals = {"prepared": 0, "with_lessons": 0, "lesson_occurrences": 0}
    by_scenario = {}
    unobserved = 0
    for scenario_id, session in sessions.items():
        state = session["state"]
        roles = {}
        by_scenario[scenario_id] = roles
        observed = 0
        for event in state["event_log"]:
            if event.get("type") != "memory_context_prepared":
                continue
            count, sender = event.get("lesson_count"), event.get("sender")
            if type(count) is not int or not 0 <= count <= 3 or sender not in state["agents"]:
                continue
            row = roles.setdefault(sender, dict.fromkeys(totals, 0))
            observed += 1
            for target in (row, totals):
                target["prepared"] += 1
                target["with_lessons"] += int(count > 0)
                target["lesson_occurrences"] += count
        unobserved += max(0, session["requests_used"] - observed)
    return {**totals, "by_scenario": by_scenario, "unobserved_requests": unobserved}


def _peer_review(sessions: dict[str, dict]) -> dict:
    """Count decisions on submitted versions independently of human acceptance."""
    counts = {
        "sessions": 0,
        "rounds": 0,
        "assignments": 0,
        "approvals": 0,
        "revision_requests": 0,
        "without_decision": 0,
        "approved_rounds": 0,
    }
    for session in sessions.values():
        state = session["state"]
        if not state["config"]["reviewers"]:
            continue
        counts["sessions"] += 1
        choices = {
            e["delegation_id"]: e["review_decision"]
            for e in state["event_log"]
            if "review_decision" in e
        }
        for event in state["event_log"]:
            if event["type"] != "peer_review_requested":
                continue
            votes = [choices.get(ref) for ref in event["delegations"].values()]
            counts["rounds"] += 1
            if event.get("initiated_by") == "operator":
                counts["operator_rounds"] = counts.get("operator_rounds", 0) + 1
            counts["assignments"] += len(votes)
            counts["approvals"] += votes.count("approve")
            counts["revision_requests"] += votes.count("revise")
            counts["without_decision"] += votes.count(None)
            counts["approved_rounds"] += all(v == "approve" for v in votes)
    return counts


def _subtask_delivery(sessions: dict[str, dict]) -> dict:
    """Match completed delegated subtasks to their open delegation events.

    This is an automatic, event-log-only delivery proxy.  A completed subtask is
    matched FIFO to a prior delegation with the same root task, parent, and child;
    it is not human acceptance evidence.
    """
    delegations = 0
    matched = 0
    ignored_completions = 0
    duplicate_events = 0
    for session in sessions.values():
        open_delegations: dict[tuple[str, str, str], int] = {}
        seen_event_ids: set[str] = set()
        for event in session["state"].get("event_log", []):
            event_id = event.get("event_id")
            if not isinstance(event_id, str):
                continue
            if event_id in seen_event_ids:
                duplicate_events += 1
                continue
            seen_event_ids.add(event_id)
            event_type = event.get("type")
            if event_type == "delegation":
                root = event.get("task_id")
                sender = event.get("sender")
                recipients = event.get("recipients")
                if (
                    not isinstance(root, str)
                    or not root
                    or not isinstance(sender, str)
                    or not isinstance(recipients, list)
                    or len(recipients) != 1
                    or not isinstance(recipients[0], str)
                ):
                    continue
                key = (root, sender, recipients[0])
                open_delegations[key] = open_delegations.get(key, 0) + 1
                delegations += 1
            elif event_type == "subtask_completed":
                root = event.get("root_task_id")
                if not isinstance(root, str) or not root:
                    root = event.get("task_id")
                sender = event.get("sender")
                parent = event.get("parent")
                recipients = event.get("recipients")
                if (
                    not isinstance(root, str)
                    or not root
                    or not isinstance(sender, str)
                    or not isinstance(parent, str)
                    or recipients != [parent]
                ):
                    ignored_completions += 1
                    continue
                key = (root, parent, sender)
                if open_delegations.get(key, 0) > 0:
                    open_delegations[key] -= 1
                    matched += 1
                else:
                    ignored_completions += 1
    return {
        "metric": "automatic_subtask_delivery_proxy",
        "status": "available" if delegations else "unavailable",
        "label": "Automatic subtask delivery proxy; not human-verified success.",
        "delegations": delegations,
        "matched_completions": matched,
        "unmatched_delegations": delegations - matched,
        "ignored_completions": ignored_completions,
        "duplicate_events_ignored": duplicate_events,
        "rate": round(matched / delegations, 6) if delegations else None,
        "verification": "event_log_only",
    }


def _snapshot_matches(scenario: Scenario, state: dict) -> bool:
    return _scenario_payload(scenario) == _session_payload(state)


def _report_title(suite_name: str | None) -> str:
    if not suite_name:
        return REPORT_TITLE
    name = suite_name.strip()
    return name if name.casefold().endswith("report") else f"{name} Report"


def evaluate(
    scenario_dir: str | Path,
    session_paths: list[str | Path] | None = None,
    *,
    output_target: Path | None = None,
) -> dict:
    """Evaluate saved sessions against the external scenario definitions."""
    try:
        suite = discover_suite(scenario_dir)
    except ScenarioError as exc:
        if exc.code == "empty_suite":
            raise EvaluationError(str(exc), "empty_inventory") from exc
        raise
    if output_target is not None:
        output_target = output_target.resolve(strict=False)
        if output_target.is_relative_to(Path(scenario_dir).expanduser().resolve()):
            raise EvaluationError("Keep the input scenario directory read-only", "output_conflict")
    scenarios = suite.scenarios
    if not scenarios or not any(scenario.tasks for scenario in scenarios):
        raise EvaluationError("Evaluation suite has no scenarios or tasks", "empty_inventory")
    if not suite.from_manifest and (
        len(scenarios) != EXPECTED_SCENARIOS
        or sum(len(item.tasks) for item in scenarios) != EXPECTED_TASKS
    ):
        raise EvaluationError(
            "Expected exactly three scenarios with two tasks each", "unexpected_scenarios"
        )
    expected = {scenario.scenario_id: scenario for scenario in scenarios}
    generated = datetime.now(UTC)
    sessions: dict[str, dict] = {}
    for raw_path in session_paths or []:
        path, state = _load_session(raw_path)
        if output_target is not None:
            _protect_session_output(output_target, path, state)
        scenario_id = state["scenario"].get("scenario_id")
        if not isinstance(scenario_id, str) or scenario_id not in expected:
            raise EvaluationError(
                f"Session has an unknown scenario id: {raw_path}", "unknown_scenario"
            )
        if scenario_id in sessions:
            raise EvaluationError(
                f"Duplicate session for scenario {scenario_id}", "duplicate_scenario"
            )
        scenario = expected[scenario_id]
        if not _snapshot_matches(scenario, state):
            raise EvaluationError(
                f"Session {raw_path} does not match the external scenario source",
                "scenario_mismatch",
            )
        sessions[scenario_id] = _session_record(path, state, scenario, generated)

    metrics = [
        _task_metric(scenario, task.task_id, sessions.get(scenario.scenario_id), generated)
        for scenario in scenarios
        for task in scenario.tasks
    ]
    counts = {status: sum(item["status"] == status for item in metrics) for status in STATUSES}
    accepted = counts["ACCEPTED"]
    evaluated = sum(item["status"] != "NOT_RUN" for item in metrics)
    denominator = len(metrics)
    rates = {
        "accepted": accepted,
        "denominator": denominator,
        "completion": accepted / denominator,
        "evaluated_denominator": evaluated,
        "evaluated_only": (accepted / evaluated) if evaluated else None,
    }

    aggregate_usage: dict[str, Any] = {
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
        "unknown_calls": 0,
    }
    aggregate = {
        "sessions": len(sessions),
        "requests_used": 0,
        "max_requests": 0,
        "steps_used": 0,
        "max_steps": 0,
        "human_wait_seconds": 0.0,
        "ongoing_human_wait_seconds": 0.0,
        "usage": aggregate_usage,
    }
    for session in sessions.values():
        aggregate["requests_used"] += int(session["requests_used"] or 0)
        aggregate["max_requests"] += int(session["max_requests"] or 0)
        aggregate["steps_used"] += int(session["steps_used"] or 0)
        aggregate["max_steps"] += int(session["max_steps"] or 0)
        aggregate["human_wait_seconds"] = round(
            aggregate["human_wait_seconds"] + float(session["human_wait_seconds"]), 6
        )
        aggregate["ongoing_human_wait_seconds"] = round(
            aggregate["ongoing_human_wait_seconds"] + float(session["ongoing_human_wait_seconds"]),
            6,
        )
        aggregate_usage["unknown_calls"] += int(session["usage"].get("unknown_calls") or 0)
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        values = [session["usage"].get(key) for session in sessions.values()]
        aggregate_usage[key] = (
            sum(int(value) for value in values)
            if values and all(value is not None for value in values)
            else None
        )

    report_commit, report_commit_source = _current_commit()
    scenario_rows = []
    for scenario in scenarios:
        session = sessions.get(scenario.scenario_id)
        # The event log and private role histories are inputs to the metrics
        # only. Keep both the structured report and Markdown free of raw state.
        public_session = (
            {key: value for key, value in session.items() if key != "state"}
            if session is not None
            else None
        )
        scenario_rows.append(
            {
                "scenario_id": scenario.scenario_id,
                "title": scenario.title,
                "source_name": scenario.source_name,
                "source_fingerprint": _scenario_fingerprint(scenario),
                "session": public_session,
                "tasks": [item for item in metrics if item["scenario_id"] == scenario.scenario_id],
            }
        )
    return {
        "title": _report_title(suite.name),
        "suite_name": suite.name,
        "suite_manifest": suite.from_manifest,
        "suite_fingerprint": _canonical_hash(
            [row["source_fingerprint"] for row in scenario_rows]
        ),
        "generated_at": generated.isoformat(),
        "scenario_dir": str(Path(scenario_dir).expanduser().resolve(strict=False)),
        "report_code": {"commit": report_commit, "source": report_commit_source},
        "scenarios": scenario_rows,
        "tasks": metrics,
        "counts": counts,
        "rates": rates,
        "usage": aggregate_usage,
        "aggregate": aggregate,
        "artifact_checks": _artifact_checks(sessions),
        "memory_usage": _memory_usage(sessions),
        "tool_observations": _tool_observations(sessions),
        "execution_summary": _execution_summary(metrics, sessions),
        "subtask_delivery": _subtask_delivery(sessions),
        "peer_review": _peer_review(sessions),
        "subtask_returns": summarize_subtask_returns(
            session["state"] for session in sessions.values()
        ),
        "subtask_acceptance_rate": summarize_subtask_reviews(
            session["state"] for session in sessions.values()
        ),
        "official_quality_benchmark": False,
    }


def _artifact_lines(session: dict | None) -> list[str]:
    if session is None:
        return ["- No session supplied for this scenario."]
    lines = []
    for agent_id, entries in session["artifacts"].items():
        sources = [row for row in entries if row.get("format") in {"text", "python"}]
        text_count = sum(row["exists"] for row in sources if row["format"] == "text")
        python_count = sum(row["exists"] for row in sources if row["format"] == "python")
        changed = sum(row["hash_matches"] is False for row in sources)
        unknown = sum(row["hash_matches"] is None for row in sources)
        html_entries = [entry for entry in entries if entry.get("format") == "html"]
        lines.append(
            f"- `{_md(agent_id)}` text files={text_count}, HTML exports={len(html_entries)}, "
            f"Python files={python_count}, source hashes changed or missing={changed}, "
            f"source hashes without review baseline={unknown}"
        )
        for row in sources:
            match = row["hash_matches"]
            line = (
                f"  - {row['format']} `{_md(row['path'])}` exists={row['exists']} "
                f"hash_matches={match if match is not None else 'unknown'} "
                f"sha256 `{row['sha256'] or 'unavailable'}`"
            )
            if row["reference_task_id"] is not None:
                line += f" reviewed in task `{_md(row['reference_task_id'])}`"
            if match is False:
                line += f" reviewed_sha256 `{row['reviewed_sha256']}`"
            lines.append(line)
        for entry in html_entries:
            lines.append(
                f"  - HTML `{_md(entry.get('path'))}` task `{_md(entry.get('task_id'))}` "
                f"sha256 `{_md(entry.get('sha256'))}` exists={entry.get('exists')} "
                f"hash_matches={entry.get('hash_matches')}"
            )
    return lines


def _rate_fraction(numerator: int, denominator: int, rate: float | None) -> str:
    if rate is not None:
        return f"**{numerator} / {denominator}** ({rate * 100:.1f}%)"
    return f"**{numerator} / {denominator}** (rate unavailable)"


def _subtask_acceptance_lines(summary: dict) -> list[str]:
    if summary["status"] != "available":
        return [
            f"- Subtask acceptance rate: **unavailable** ({_md(summary['reason'])})",
            f"  Assigned={summary['delegations']}, unreviewed={summary['unreviewed']}.",
        ]
    accepted = summary["accepted"]
    rejected = summary["rejected"]
    delegated = summary["delegations"]
    reviewed_denominator = accepted + rejected
    return [
        (
            "- Subtask acceptance rate (full assigned denominator): "
            f"{_rate_fraction(accepted, delegated, summary.get('rate'))}"
        ),
        (
            "- Subtask acceptance reviewed-only rate (accepted / reviewed; excludes "
            "unreviewed): "
            f"{_rate_fraction(accepted, reviewed_denominator, summary.get('reviewed_rate'))}"
        ),
        (
            f"  Accepted={accepted}, rejected={rejected}, unreviewed={summary['unreviewed']}, "
            f"failed={summary['failed']}, delegated/assigned={delegated}, "
            f"parent_reviews={summary['parent_reviews']}, human_reviews={summary['human_reviews']}."
        ),
    ]


def render_markdown(report: dict) -> str:
    """Render the report as Markdown without private dialogue content."""
    rates = report["rates"]
    counts = report["counts"]
    aggregate = report["aggregate"]
    delivery = report["subtask_delivery"]
    delivery_text = (
        f"**{delivery['matched_completions']} / {delivery['delegations']}** "
        f"({delivery['rate'] * 100:.1f}%)"
        if delivery["rate"] is not None
        else "**n/a** (no unique delegation events)"
    )
    lines = [
        f"# {_md(report.get('title') or REPORT_TITLE)}",
        "",
        f"Generated: `{report['generated_at']}`",
        f"Ordered scenario fingerprint (SHA-256) `{report['suite_fingerprint']}`",
        f"External scenario directory: `{_md(report['scenario_dir'])}` (read-only).",
        (
            f"Report code: `{_md(report['report_code']['commit'] or 'unavailable')}` "
            f"({report['report_code']['source']}) — this is the current report checkout, "
            "not necessarily the code used for a historical session."
        ),
        "",
        (
            "**This is a local harness report, not an official quality benchmark or model "
            "capability claim.**"
        ),
        "",
        "## Rates",
        "",
        (
            "- Human acceptance across all declared tasks is "
            f"**{rates['accepted']} / {rates['denominator']}** "
            f"({rates['completion'] * 100:.1f}%)"
        ),
    ]
    if rates["evaluated_only"] is None:
        lines.append(
            "- Evaluated-only rate (accepted / evaluated tasks): "
            "**n/a** (0 evaluated; exact denominator 0)"
        )
    else:
        lines.append(
            f"- Evaluated-only rate (accepted / evaluated tasks): "
            f"**{rates['accepted']} / {rates['evaluated_denominator']}** "
            f"({rates['evaluated_only'] * 100:.1f}%)"
        )
    lines.extend(
        [
            (
                "  Evaluated tasks are tasks with a session and a recorded run status other "
                f"than NOT_RUN. Missing tasks are never removed from the accepted/"
                f"{rates['denominator']} rate."
            )
        ]
    )
    execution = report.get("execution_summary")
    if execution:
        human = execution["human_events"]
        delivery_rate = execution.get("delivery_rate", execution["deliveries"] / rates["denominator"])
        delivery_share = _rate_fraction(execution["deliveries"], rates["denominator"], delivery_rate)
        seconds = execution["delivery_seconds_sum"]
        elapsed = "unavailable" if seconds is None else f"{seconds:.6f} s"
        scope = "all tasks" if execution["all_tasks_timed"] else "partial coverage"
        lines.extend(
            [
                (
                    f"- Automatic task delivery across all declared tasks is {delivery_share}. "
                    "Delivered work can still be unreviewed or rejected."
                ),
                (
                    f"- Timed deliveries {execution['timed_deliveries']} / {rates['denominator']} "
                    f"declared tasks, {execution['deliveries']} delivered. "
                    f"Sum of individual task durations ({scope}) is {elapsed}. "
                    "Concurrent tasks may overlap."
                ),
                (
                    f"- Recorded human involvement includes {human['questions']} clarification requests, "
                    f"{human['approval_requests']} approval requests ({human['approved']} approved, "
                    f"{human['rejected']} rejected), {human['group_messages']} group follow-ups, "
                    f"{human['private_messages']} private follow-ups, {human['budget_increases']} "
                    f"budget increases and {human['revisions']} revisions. "
                    "A revision may also have a follow-up message. These categories overlap."
                ),
            ]
        )
    checks = report.get("artifact_checks")
    if checks:
        for label, key in (("Source files", "sources"), ("HTML export records", "html_exports")):
            row = checks[key]
            lines.append(
                f"- {label} — {row['matched']} matched, {row['changed']} changed, "
                f"{row['missing']} missing, {row['unverified']} unverified."
            )
        lines.append(
            f"- Accepted tasks without a source snapshot: {checks['accepted_without_snapshot']}. "
            "Source files use the last accepted workspace snapshot. HTML uses export hashes. "
            "These checks leave historical decisions unchanged."
        )
    tools = report.get("tool_observations")
    if tools:
        lines.append(
            f"- Tool observations checked against retained replies: {tools['matched']} / "
            f"{tools['events']}, unverified={tools['unverified']}, "
            f"recorded errors={tools['recorded_errors']}. "
            f"At least {tools['false_ok']} failures were recorded as OK "
            f"({tools['timeouts_as_ok']} timeouts, {tools['nonzero_as_ok']} other nonzero exits, "
            f"{tools['other_as_ok']} other errors). Missing or ambiguous replies are excluded."
        )
    memory = report.get("memory_usage")
    if memory:
        prepared = memory["prepared"]
        hits = memory["with_lessons"]
        share = _rate_fraction(hits, prepared, hits / prepared if prepared else None)
        lines.append(
            f"- Prepared contexts with validated experience: {share}, "
            f"lesson occurrences={memory['lesson_occurrences']}, "
            f"unobserved requests={memory['unobserved_requests']}. "
            "Retrieval alone cannot establish a successful response or a quality gain."
        )
    returns = report.get("subtask_returns")
    if returns:
        share = _rate_fraction(returns["returned"], returns["delegations"], returns["rate"])
        mean = returns["mean_seconds"]
        elapsed = "unavailable" if mean is None else f"{mean:.6f}s"
        lines.append(
            f"- Subtask returns: {share}, explicit={returns['explicit']}, text={returns['text']}, "
            f"failed={returns['failed']}, pending={returns['pending']}. "
            f"Mean assignment-to-return time is {elapsed} across {returns['timed']} timed returns. "
            "Review outcomes follow separately."
        )
    lines.extend(_subtask_acceptance_lines(report["subtask_acceptance_rate"]))
    review = report.get("peer_review", {})
    if review.get("sessions"):
        lines.append(
            f"- Draft review across {review['sessions']} sessions. All reviewers approved "
            f"{review['approved_rounds']} of {review['rounds']} rounds. "
            f"Of {review['assignments']} assignments, {review['approvals']} approved, "
            f"{review['revision_requests']} requested changes and "
            f"{review['without_decision']} lack a decision. Human verdicts are separate."
        )
        if review.get("operator_rounds"):
            lines.append(f"- Review rounds queued by an operator: {review['operator_rounds']}.")
    lines.extend(
        [
            (
                "- Subtask delivery proxy (automatic event-log match; not human-verified "
                f"success or acceptance quality): {delivery_text}; unmatched delegations="
                f"{delivery['unmatched_delegations']}, ignored completions="
                f"{delivery['ignored_completions']}."
            ),
            "",
            "## Status counts",
            "",
            "| Status | Count |",
            "| --- | --- |",
        ]
    )
    for status in STATUSES:
        lines.append(f"| {status} | {counts[status]} |")
    lines.extend(
        [
            "",
            "## Task results",
            "",
            (
                "| Scenario | Task | Status | Delivered | Verdict | Requests | Wall (s) | "
                "Human wait (s) | Source fingerprint |"
            ),
            "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
        ]
    )
    for task in report["tasks"]:
        wall = "unavailable" if task["wall_seconds"] is None else f"{task['wall_seconds']:.6f}"
        if task["ongoing"] and task["wall_seconds"] is not None:
            wall = f"{wall} (ongoing)"
        wait = (
            "unavailable"
            if task["human_wait_seconds"] is None
            else f"{task['human_wait_seconds']:.6f}"
        )
        if task["human_wait_ongoing_seconds"]:
            wait = f"{wait}; ongoing {task['human_wait_ongoing_seconds']:.6f}"
        lines.append(
            f"| {_md(task['scenario_id'])} | {_md(task['task_id'])} | "
            f"**{task['status']}** | {task['delivered']} | {_md(task['verdict'])} | "
            f"{_task_requests_text(task.get('requests_used'))} | {wall} | {wait} | "
            f"`{task['source_fingerprint']}` |"
        )

    lines.extend(["", "## Scenario details", ""])
    for scenario in report["scenarios"]:
        session = scenario["session"]
        lines.extend(
            [
                f"### `{_md(scenario['scenario_id'])}`",
                "",
                f"- Title: {_md(scenario['title'])}",
                f"- Source folder: `{_md(scenario['source_name'])}`",
                f"- Source fingerprint: `{scenario['source_fingerprint']}`",
            ]
        )
        if session is None:
            lines.append("- Session: not supplied (all tasks NOT_RUN).")
        else:
            historical = session.get("historical_code") or {}
            model_label = session["model_label"] or "unavailable (not recorded)"
            lines.extend(
                [
                    f"- Session path: `{_md(session['path'])}`",
                    f"- Session id: `{_md(session['session_id'])}`",
                    f"- Provider: `{_md(session['provider'])}` ({session['mode']})",
                    f"- Model label: {_md(model_label)}",
                    (
                        f"- Historical run code: "
                        f"`{_md(historical.get('commit') or 'unavailable')}` "
                        f"({_md(historical.get('source') or 'unavailable')})"
                    ),
                    (
                        f"- Requests: {session['requests_used']} / {session['max_requests']}; "
                        f"steps: {session['steps_used']} / {session['max_steps']}; "
                        f"events: {session['event_count']}; dialogue messages: "
                        f"{session['dialogue_messages']}"
                    ),
                    (
                        f"- Session active step time: "
                        f"{float(session['active_seconds'] or 0.0):.6f} s "
                        "(no per-task active time is invented from this total)"
                    ),
                    (
                        f"- Human wait: {float(session['human_wait_seconds']):.6f} s; "
                        f"ongoing: {float(session['ongoing_human_wait_seconds']):.6f} s"
                    ),
                    (
                        f"- Usage: prompt={_usage(session['usage']['prompt_tokens'])}, "
                        f"completion={_usage(session['usage']['completion_tokens'])}, "
                        f"total={_usage(session['usage']['total_tokens'])}, "
                        f"unknown_calls={session['usage']['unknown_calls']}"
                    ),
                ]
            )
        lines.extend(["", "Artifacts:", ""])
        lines.extend(_artifact_lines(session))
        lines.extend(["", "Tasks:", ""])
        for task in scenario["tasks"]:
            wall_text = (
                "unavailable" if task["wall_seconds"] is None else f"{task['wall_seconds']:.6f}"
            )
            lines.append(
                f"- Task `{_md(task['task_id'])}`: **{task['status']}**; "
                f"delivered={task['delivered']}; verdict={_md(task['verdict'])}; "
                f"started={_md(task['started_at'] or 'unavailable')}; "
                f"terminal={_md(task['terminal_at'] or 'unavailable')}; "
                f"requests={_task_requests_text(task.get('requests_used'))}; "
                f"wall={wall_text} s"
            )
            if task["ongoing"]:
                lines.append(
                    "  Ongoing wall time is measured to report generation, not a terminal event."
                )
            if task["evidence"]:
                lines.append(f"  Acceptance evidence: {_md(task['evidence'])}")
            if task["failure"]:
                failure = task["failure"]
                lines.append(
                    f"  Failure: type={_md(failure.get('type'))} "
                    f"code={_md(failure.get('code'))} phase={_md(failure.get('phase'))} "
                    "(details kept in the private session)"
                )
        lines.append("")

    lines.extend(
        [
            "## Aggregate metrics",
            "",
            (
                f"- Unique sessions: {aggregate['sessions']}; requests: "
                f"{aggregate['requests_used']} / {aggregate['max_requests']}; steps: "
                f"{aggregate['steps_used']} / {aggregate['max_steps']}"
            ),
            (
                f"- Unique-session human wait: "
                f"{float(aggregate['human_wait_seconds']):.6f} s; ongoing: "
                f"{float(aggregate['ongoing_human_wait_seconds']):.6f} s "
                "(each session is counted once even when it ran multiple tasks)"
            ),
            (
                f"- Usage across unique sessions: "
                f"prompt={_usage(report['usage']['prompt_tokens'])}, "
                f"completion={_usage(report['usage']['completion_tokens'])}, "
                f"total={_usage(report['usage']['total_tokens'])}, "
                f"unknown_calls={report['usage']['unknown_calls']} "
                "(unknown stays unknown rather than becoming zero)"
            ),
            "",
            "## Metric definitions and limitations",
            "",
            "- Accepted status comes only from an explicit human `accept-task` verdict.",
            "- Delivered but not reviewed is UNREVIEWED; `finish_task` never becomes success.",
            (
                "- Subtask acceptance uses explicit delegating-role or human verdicts. A human "
                "verdict takes precedence. The full denominator includes every assigned subtask. "
                "The reviewed-only denominator contains only accepted and rejected subtasks."
            ),
            (
                "- Subtask delivery proxy matches deduplicated delegation events to later "
                "`subtask_completed` events by root task, parent, and child; it is not "
                "human-verified success, acceptance, or a quality score."
            ),
            "- Missing sessions or never-started tasks are NOT_RUN, not failures.",
            (
                "- Per-task requests count measured model-call attempts for that root task. "
                "Unavailable means a legacy task's historical attribution is unknown; "
                "0 means no model call was measured."
            ),
            "- Per-task active time is unavailable because only a session-level timer exists.",
            "- Human wait uses actual request/reply event timestamps; ongoing waits are separate.",
            "- Artifact paths are relative workspace paths; only hashes/existence are reported.",
            "- Private dialogue content is not included by default.",
            "- These are local harness verdicts, not official course scores.",
            "",
        ]
    )
    return "\n".join(lines)


def _usage(value: object) -> str:
    if value is None:
        return "unknown"
    return str(value)


def _task_requests_text(value: object) -> str:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return str(value)
    return "unavailable"


def _summary_metrics(report: dict) -> dict:
    """Omit free text, identifiers, filenames and paths from a metrics-only export."""
    fields = (
        "generated_at",
        "suite_fingerprint",
        "report_code",
        "official_quality_benchmark",
        "rates",
        "counts",
        "aggregate",
        "artifact_checks",
        "execution_summary",
        "tool_observations",
        "subtask_delivery",
        "subtask_returns",
        "peer_review",
        "subtask_acceptance_rate",
    )
    task_fields = (
        "source_fingerprint",
        "status",
        "delivered",
        "verdict",
        "wall_seconds",
        "human_wait_seconds",
        "ongoing",
        "requests_used",
        "failure",
    )
    memory_fields = ("prepared", "with_lessons", "lesson_occurrences", "unobserved_requests")
    modes = {"offline": 0, "live": 0}
    for row in report["scenarios"]:
        if row["session"] is not None:
            modes[row["session"]["mode"]] += 1
    return {
        "schema_version": 1,
        **{key: report[key] for key in fields},
        "session_modes": modes,
        "memory_usage": {key: report["memory_usage"][key] for key in memory_fields},
        "tasks": [
            {"position": i, **{key: row[key] for key in task_fields}}
            for i, row in enumerate(report["tasks"], 1)
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="nlp-evaluate",
        description="Build an evaluation report from external scenarios",
    )
    parser.add_argument("--scenario-dir", required=True)
    parser.add_argument(
        "--session",
        action="append",
        default=[],
        help="Saved team session JSON or directory; repeat for more scenarios",
    )
    parser.add_argument(
        "--summary-json",
        action="store_true",
        help="Write metrics only, without paths, names, review notes or raw dialogue",
    )
    parser.add_argument("--output", default=None, help="Write report here; default stdout")
    args = parser.parse_args(argv)
    try:
        target = Path(args.output).expanduser() if args.output else None
        if target is not None:
            if target.is_symlink():
                raise EvaluationError("Report output must not be a symlink", "symlink_escape")
            target = target.resolve(strict=False)
        report = evaluate(args.scenario_dir, args.session, output_target=target)
        if args.summary_json:
            text = json.dumps(_summary_metrics(report), indent=2, allow_nan=False) + "\n"
        else:
            text = render_markdown(report)
        if target is not None:
            _atomic_write_text(target, text)
        else:
            print(text, end="" if text.endswith("\n") else "\n")
        return 0
    except (EvaluationError, ScenarioError, TeamError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "code": getattr(exc, "code", None),
                    "error": str(exc),
                },
                ensure_ascii=False,
            ),
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "EXPECTED_SCENARIOS",
    "EXPECTED_TASKS",
    "STATUSES",
    "EvaluationError",
    "evaluate",
    "main",
    "render_markdown",
]
