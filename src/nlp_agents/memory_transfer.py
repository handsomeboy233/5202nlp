"""Copy reviewed lessons between private stores for identical scenario roles."""

from __future__ import annotations

import copy
from contextlib import ExitStack
from typing import TYPE_CHECKING

from nlp_agents.experience import MAX_RECORDS_PER_AGENT, ExperienceError, ExperienceStore

if TYPE_CHECKING:
    from nlp_agents.team import TeamRuntime

_MEMORY_FIELDS = (
    "id",
    "agent_id",
    "source_task_id",
    "lesson",
    "keywords",
    "evidence",
    "status",
    "created_at",
    "validated_at",
    "validation_evidence",
)


class MemoryTransferError(ExperienceError):
    """A rejected memory import."""


def _compatible_roles(source: TeamRuntime, target: TeamRuntime, agent_id: str | None) -> list[str]:
    source_scenario = source.state["scenario"]
    target_scenario = target.state["scenario"]
    if source_scenario["scenario_id"] != target_scenario["scenario_id"]:
        raise MemoryTransferError(
            "Memory reuse requires the same scenario", "memory_scenario_mismatch"
        )

    def roles(scenario: dict) -> dict[str, tuple[str, str]]:
        return {r["agent_id"]: (r["role"], r["prompt"]) for r in scenario["roles"]}

    source_roles, target_roles = roles(source_scenario), roles(target_scenario)
    if agent_id is None:
        if source_roles != target_roles:
            raise MemoryTransferError(
                "Memory reuse requires identical role IDs, names and prompts",
                "memory_role_mismatch",
            )
        return list(target_roles)
    if agent_id not in target_roles or target_roles[agent_id] != source_roles.get(agent_id):
        raise MemoryTransferError(
            f"Role {agent_id!r} does not match the source role", "memory_role_mismatch"
        )
    return [agent_id]


def reuse_validated_memory(
    source: TeamRuntime, target: TeamRuntime, agent_id: str | None = None
) -> dict[str, int]:
    """Copy validated records by role and retain local records on repeated imports."""
    if source.memory_root == target.memory_root:
        raise MemoryTransferError(
            "Source and target must use distinct memory directories", "memory_directory_conflict"
        )
    # Validation and reset also use these locks. Hold both until the last save.
    with ExitStack() as stack:
        for runtime in sorted((source, target), key=lambda run: str(run.session_path)):
            stack.enter_context(runtime.exclusive_operation())
        return _copy_records(source, target, _compatible_roles(source, target, agent_id))


def _copy_records(source: TeamRuntime, target: TeamRuntime, roles: list[str]) -> dict[str, int]:
    counts = dict.fromkeys(roles, 0)
    source_root = source.memory_root
    if not source_root.exists() and not source_root.is_symlink():
        return counts

    # Check all roles and quotas before saving. A new web session is only made
    # visible after this succeeds; CLI reuse writes a single role at a time.
    updates: list[tuple[ExperienceStore, dict]] = []
    for role in roles:
        records = source.memory_store(role).records(status="validated")
        if not records:
            continue
        store = target.memory_store(role)
        data = store.load()
        existing = {record["id"] for record in data["records"]}
        additions = []
        for record in records:
            if record["id"] in existing:
                continue
            imported = {key: copy.deepcopy(record[key]) for key in _MEMORY_FIELDS if key in record}
            origin = record.get("source_session_id")
            imported["source_session_id"] = (
                origin if isinstance(origin, str) and origin.strip() else source.state["session_id"]
            )
            additions.append(imported)
        if len(data["records"]) + len(additions) > MAX_RECORDS_PER_AGENT:
            raise MemoryTransferError(f"Memory store for role {role!r} is full", "memory_full")
        if additions:
            data["records"].extend(additions)
            updates.append((store, data))
            counts[role] = len(additions)
    for store, data in updates:
        store.save(data)
    return counts
