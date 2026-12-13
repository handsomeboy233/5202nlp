"""Reconstruct delegated work and independent reviews from session events."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable
from datetime import datetime

REVIEW_VERDICTS = frozenset({"accepted", "rejected"})
_RETURN_EVENTS = frozenset({"subtask_completed", "subtask_returned"})


def _elapsed(start: str, end: str) -> float | None:
    try:
        seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    except (TypeError, ValueError):
        return None
    return round(seconds, 6) if seconds >= 0 else None


def collect_subtasks(state: dict) -> dict[str, dict]:
    """Index by delegation event ID. Older returns are matched in queue order."""
    tasks: dict[str, dict] = {}
    legacy_pending: dict[tuple[str, str, str], deque[str]] = defaultdict(deque)
    seen: set[str] = set()
    for event in state.get("event_log", []):
        eid = event.get("event_id")
        if not isinstance(eid, str) or not eid or eid in seen:
            continue
        seen.add(eid)
        kind = event.get("type")
        root = event.get("root_task_id") or event.get("task_id")
        sender = event.get("sender")
        recipients = event.get("recipients")
        if not isinstance(root, str) or not root or not isinstance(sender, str):
            continue
        if not isinstance(kind, str):
            continue
        if kind == "delegation":
            if not isinstance(recipients, list) or len(recipients) != 1:
                continue
            child = recipients[0]
            if not isinstance(child, str) or not child or child == sender:
                continue
            tasks[eid] = {
                "delegation_id": eid,
                "task_id": root,
                "parent": sender,
                "child": child,
                "assignment": event.get("content"),
                "assigned_at": event.get("timestamp"),
                "result": None,
                "returned_at": None,
                "elapsed_seconds": None,
                "failed_at": None,
                "review": None,
            }
            legacy_pending[(root, sender, child)].append(eid)
            continue

        ref = event.get("delegation_id")
        task = tasks.get(ref) if isinstance(ref, str) else None
        if kind in _RETURN_EVENTS:
            parent = event.get("parent")
            if not isinstance(parent, str) or recipients != [parent]:
                continue
            if ref is None:
                pending = legacy_pending[(root, parent, sender)]
                while pending and tasks[pending[0]]["result"] is not None:
                    pending.popleft()
                task = tasks[pending.popleft()] if pending else None
            if (
                task is not None
                and (task["task_id"], task["parent"], task["child"]) == (root, parent, sender)
                and task["result"] is None
            ):
                task["result"] = kind
                task["returned_at"] = event.get("timestamp")
                task["elapsed_seconds"] = _elapsed(task["assigned_at"], task["returned_at"])
                task["failed_at"] = None
        elif kind == "subtask_failed":
            if (
                task is not None
                and task["task_id"] == root
                and task["child"] == sender
                and task["result"] is None
            ):
                task["failed_at"] = event.get("timestamp")
        elif kind == "subtask_reviewed":
            evidence = event.get("evidence")
            verdict = event.get("status")
            if (
                task is not None
                and task["task_id"] == root
                and task["result"] is not None
                and sender in {task["parent"], "human"}
                and isinstance(verdict, str)
                and verdict in REVIEW_VERDICTS
                and isinstance(evidence, str)
                and evidence.strip()
                and (sender == "human" or (task["review"] or {}).get("reviewer") != "human")
            ):
                task["review"] = {
                    "reviewer": sender,
                    "verdict": verdict,
                    "evidence": evidence,
                    "reviewed_at": event.get("timestamp"),
                }
    return tasks


def summarize_subtask_reviews(states: Iterable[dict]) -> dict:
    """Count reviewed success over all assigned work, including unresolved work."""
    counts = {name: 0 for name in ("accepted", "rejected", "unreviewed", "failed")}
    human_reviews = 0
    parent_reviews = 0
    for state in states:
        for task in collect_subtasks(state).values():
            review = task["review"]
            if review is not None:
                counts[review["verdict"]] += 1
                human_reviews += review["reviewer"] == "human"
                parent_reviews += review["reviewer"] != "human"
            elif task["failed_at"] is not None:
                counts["failed"] += 1
            else:
                counts["unreviewed"] += 1
    assigned = sum(counts.values())
    reviewed = human_reviews + parent_reviews
    available = bool(reviewed or counts["failed"])
    return counts | {
        "status": "available" if available else "unavailable",
        "reason": (
            "No parent or human review was recorded for the assigned subtasks."
            if assigned
            else "No subtasks were assigned."
        )
        if not available
        else None,
        "delegations": assigned,
        "rate": counts["accepted"] / assigned if assigned and available else None,
        "reviewed_rate": counts["accepted"] / reviewed if reviewed else None,
        "human_reviews": human_reviews,
        "parent_reviews": parent_reviews,
    }


def summarize_subtask_returns(states: Iterable[dict]) -> dict:
    """Separate return method, outstanding work and final failures from review outcomes."""
    explicit = text = failed = pending = 0
    times = []
    for state in states:
        for task in collect_subtasks(state).values():
            if task["result"] == "subtask_completed":
                explicit += 1
            elif task["result"] == "subtask_returned":
                text += 1
            elif task["failed_at"] is not None:
                failed += 1
            else:
                pending += 1
            if task["elapsed_seconds"] is not None:
                times.append(task["elapsed_seconds"])
    returned = explicit + text
    assigned = returned + failed + pending
    return {
        "delegations": assigned,
        "returned": returned,
        "explicit": explicit,
        "text": text,
        "failed": failed,
        "pending": pending,
        "rate": returned / assigned if assigned else None,
        "timed": len(times),
        "mean_seconds": round(sum(times) / len(times), 6) if times else None,
    }
