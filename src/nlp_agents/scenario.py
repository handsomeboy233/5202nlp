"""Read-only loader for external course scenario Markdown files.

The loader understands the concrete format used by the course materials:

* ``01_role_initialization.md`` contains a Markdown role table followed by one
  ``## Role name (agent_id)`` section with a fenced ``text`` prompt;
* task files contain a title and one fenced ``text`` task statement.

An optional root ``evaluation_suite.json`` declares the authoritative scenario
ids and their ordered task files. Without it, the legacy directory layout uses
``02_task_1.md`` / ``03_task_2.md``. Automatic task ids are always ordered 1..N.

It deliberately does not execute, import or evaluate any source content. The
input directory is external to the repository, and paths/symlinks are confined
to that directory before any file is read.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROLE_FILENAME = "01_role_initialization.md"
TASK_FILENAMES = ("02_task_1.md", "03_task_2.md")
EVALUATION_SUITE_FILENAME = "evaluation_suite.json"
MAX_SOURCE_BYTES = 2 * 1024 * 1024
_SUITE_KEYS = frozenset({"name", "scenarios"})
_AGENT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_SCENARIO_DIR_RE = re.compile(r"(scenario_\d+_[a-z0-9_]+?)(?:\s+\d+)?\Z", re.IGNORECASE)
_SECTION_RE = re.compile(
    r"^##\s+(.+?)\s+\(([A-Za-z0-9][A-Za-z0-9_-]{0,63})\)\s*$",
    re.MULTILINE,
)
_TASK_TITLE_RE = re.compile(
    r"^#\s*(?:Scenario\s+\d+\s*,\s*)?Task\s+(\d+)\s*:\s*(.+?)\s*$",
    re.IGNORECASE,
)


class ScenarioError(ValueError):
    """A rejected scenario source with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "scenario_error"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class RoleSpec:
    agent_id: str
    role: str
    prompt: str

    def to_dict(self) -> dict[str, str]:
        return {"agent_id": self.agent_id, "role": self.role, "prompt": self.prompt}


@dataclass(frozen=True)
class TaskSpec:
    task_id: str
    title: str
    text: str
    filename: str

    def to_dict(self) -> dict[str, str]:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "text": self.text,
            "filename": self.filename,
        }


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    title: str
    source_name: str
    roles: tuple[RoleSpec, ...]
    tasks: tuple[TaskSpec, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "source_name": self.source_name,
            "roles": [role.to_dict() for role in self.roles],
            "tasks": [task.to_dict() for task in self.tasks],
        }


@dataclass(frozen=True)
class SuiteManifest:
    """Validated contents of ``evaluation_suite.json``."""

    name: str
    scenario_ids: tuple[str, ...]
    task_files: dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class ScenarioSuite:
    """A manifest-declared suite or the legacy directory default."""

    name: str | None
    scenarios: tuple[Scenario, ...]
    from_manifest: bool


def _resolved_root(source_dir: str | Path) -> Path:
    try:
        root = Path(source_dir).expanduser().resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ScenarioError("Scenario directory could not be read", "source_unavailable") from exc
    if not root.is_dir():
        raise ScenarioError("Scenario directory is not a directory", "source_unavailable")
    return root


def normalize_scenario_id(value: str) -> str:
    """Return the stable id for a real folder or an already-normalized id."""
    if not isinstance(value, str) or not value.strip():
        raise ScenarioError("scenario id must be a non-empty string", "invalid_scenario_id")
    candidate = value.strip()
    if (
        not candidate
        or "/" in candidate
        or "\\" in candidate
        or ".." in candidate
        or "\x00" in candidate
    ):
        raise ScenarioError("scenario id is invalid", "invalid_scenario_id")
    match = _SCENARIO_DIR_RE.fullmatch(candidate)
    if match is None:
        raise ScenarioError("scenario id is invalid", "invalid_scenario_id")
    return match.group(1).lower()


def _scenario_entries(root: Path) -> list[tuple[str, Path]]:
    entries: list[tuple[str, Path]] = []
    seen: dict[str, str] = {}
    try:
        children = sorted(root.iterdir(), key=lambda item: item.name)
    except OSError as exc:
        raise ScenarioError("Scenario directory could not be listed", "source_unavailable") from exc
    for entry in children:
        if entry.name == "__MACOSX" or entry.name.startswith("."):
            continue
        if not entry.is_dir():
            continue
        try:
            scenario_id = normalize_scenario_id(entry.name)
        except ScenarioError:
            continue
        if entry.is_symlink():
            raise ScenarioError("Scenario directories must not be symbolic links", "symlink_escape")
        if scenario_id in seen:
            raise ScenarioError(
                f"Duplicate stable scenario id {scenario_id!r}", "duplicate_scenario"
            )
        seen[scenario_id] = entry.name
        entries.append((scenario_id, entry))
    entries.sort(key=lambda item: item[0])
    return entries


def _safe_source_file(root: Path, scenario_dir: Path, filename: str) -> Path:
    candidate = scenario_dir / filename
    if candidate.is_symlink():
        raise ScenarioError(f"Source file {filename!r} must not be a symlink", "symlink_escape")
    try:
        resolved = candidate.resolve(strict=True)
        resolved_scenario = scenario_dir.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise ScenarioError(f"Source file {filename!r} is missing", "source_unavailable") from exc
    if not resolved.is_file():
        raise ScenarioError(f"Source file {filename!r} is not a regular file", "source_unavailable")
    if not resolved.is_relative_to(root) or not resolved.is_relative_to(resolved_scenario):
        raise ScenarioError(f"Source file {filename!r} escapes its scenario", "path_escape")
    # Reject any intermediate symlink, even one that currently resolves inside.
    relative = candidate.relative_to(scenario_dir)
    current = scenario_dir
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise ScenarioError(f"Source path {filename!r} contains a symlink", "symlink_escape")
    return candidate


def _read_text(root: Path, scenario_dir: Path, filename: str) -> str:
    path = _safe_source_file(root, scenario_dir, filename)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ScenarioError(
            f"Source file {filename!r} could not be read", "source_unavailable"
        ) from exc
    if size > MAX_SOURCE_BYTES:
        raise ScenarioError(f"Source file {filename!r} is too large", "source_too_large")
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise ScenarioError(
            f"Source file {filename!r} is not UTF-8 Markdown", "source_invalid"
        ) from exc


def _suite_task_filenames(value: object, scenario_id: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ScenarioError(
            f"Suite scenario {scenario_id!r} task files must be a list", "invalid_suite"
        )
    if not value:
        raise ScenarioError(
            f"Suite scenario {scenario_id!r} must declare at least one task file",
            "empty_suite",
        )
    filenames: list[str] = []
    seen: set[str] = set()
    for raw_filename in value:
        if not isinstance(raw_filename, str) or not raw_filename.strip():
            raise ScenarioError("Suite task filenames must be non-empty strings", "invalid_suite")
        filename = raw_filename.strip()
        if filename != raw_filename:
            raise ScenarioError(
                "Suite task filenames must not have surrounding spaces", "invalid_suite"
            )
        if filename in {".", ".."} or "/" in filename or "\\" in filename or "\x00" in filename:
            raise ScenarioError(
                f"Suite task filename {filename!r} escapes its scenario", "path_escape"
            )
        if filename in seen:
            raise ScenarioError(
                f"Suite scenario {scenario_id!r} repeats task file {filename!r}",
                "duplicate_task",
            )
        seen.add(filename)
        filenames.append(filename)
    return tuple(filenames)


def _manifest_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            code = "duplicate_scenario" if key.startswith("scenario_") else "invalid_suite"
            raise ScenarioError(f"{EVALUATION_SUITE_FILENAME} repeats key {key!r}", code)
        result[key] = value
    return result


def _load_suite_manifest(root: Path) -> SuiteManifest | None:
    """Read the optional root manifest and validate its declared inventory."""
    manifest_path = root / EVALUATION_SUITE_FILENAME
    if not manifest_path.exists() and not manifest_path.is_symlink():
        return None
    text = _read_text(root, root, EVALUATION_SUITE_FILENAME)
    try:
        payload = json.loads(text, object_pairs_hook=_manifest_object)
    except json.JSONDecodeError as exc:
        raise ScenarioError(
            f"{EVALUATION_SUITE_FILENAME} is not valid JSON", "invalid_suite"
        ) from exc
    if not isinstance(payload, dict):
        raise ScenarioError(f"{EVALUATION_SUITE_FILENAME} must be an object", "invalid_suite")
    unknown_keys = set(payload) - _SUITE_KEYS
    if unknown_keys:
        raise ScenarioError(
            f"{EVALUATION_SUITE_FILENAME} has unknown keys: {', '.join(sorted(unknown_keys))}",
            "invalid_suite",
        )
    name = payload.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ScenarioError("Evaluation suite name must be a non-empty string", "invalid_suite")
    declared = payload.get("scenarios")
    if not isinstance(declared, dict):
        raise ScenarioError("Evaluation suite scenarios must be an object", "invalid_suite")
    if not declared:
        raise ScenarioError("Evaluation suite must declare at least one scenario", "empty_suite")

    scenario_ids: list[str] = []
    task_files: dict[str, tuple[str, ...]] = {}
    for raw_scenario_id, raw_filenames in declared.items():
        if not isinstance(raw_scenario_id, str):
            raise ScenarioError("Suite scenario ids must be strings", "invalid_suite")
        scenario_id = normalize_scenario_id(raw_scenario_id)
        if scenario_id in task_files:
            raise ScenarioError(
                f"Duplicate suite scenario id {scenario_id!r}", "duplicate_scenario"
            )
        task_files[scenario_id] = _suite_task_filenames(raw_filenames, scenario_id)
        scenario_ids.append(scenario_id)
    return SuiteManifest(
        name=name.strip(),
        scenario_ids=tuple(scenario_ids),
        task_files=task_files,
    )


def _fenced_text(text: str, *, filename: str) -> str:
    match = re.search(r"```(?:text)?[ \t]*\r?\n(.*?)\r?\n```", text, re.DOTALL)
    if match is None:
        raise ScenarioError(f"{filename} is missing a fenced text block", "source_format")
    return match.group(1)


def _table_rows(text: str) -> list[tuple[str, str]]:
    lines = text.splitlines()
    rows: list[tuple[str, str]] = []
    header_index = None
    for index, line in enumerate(lines):
        cells = _table_cells(line)
        if cells is not None and [cell.casefold() for cell in cells] == ["agent id", "role"]:
            header_index = index
            break
    if header_index is None:
        raise ScenarioError("Role table header was not found", "source_format")
    for line in lines[header_index + 2 :]:
        if not line.strip():
            break
        cells = _table_cells(line)
        if cells is None:
            break
        if len(cells) != 2:
            raise ScenarioError("Role table rows must have two cells", "source_format")
        agent_id = cells[0].strip().strip("`").strip()
        role = cells[1].strip()
        if not agent_id or not role:
            raise ScenarioError("Role table has an empty cell", "source_format")
        rows.append((agent_id, role))
    return rows


def _table_cells(line: str) -> list[str] | None:
    if not line.strip().startswith("|"):
        return None
    stripped = line.strip()
    if not stripped.endswith("|"):
        return None
    cells = [cell.strip() for cell in stripped[1:-1].split("|")]
    if cells and all(set(cell) <= set("-: ") and "-" in cell for cell in cells):
        return None
    return cells


def _parse_roles(root: Path, scenario_dir: Path, title: str) -> tuple[RoleSpec, ...]:
    text = _read_text(root, scenario_dir, ROLE_FILENAME)
    table = _table_rows(text)
    sections: dict[str, tuple[str, str]] = {}
    matches = list(_SECTION_RE.finditer(text))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        block = text[match.end() : end]
        prompt = _fenced_text(block, filename=ROLE_FILENAME)
        agent_id = match.group(2)
        if agent_id in sections:
            raise ScenarioError(f"Duplicate role section for {agent_id!r}", "source_format")
        sections[agent_id] = (match.group(1).strip(), prompt)

    if len(table) != 4:
        raise ScenarioError("Expected exactly four roles in the role table", "source_format")
    if len(sections) != 4:
        raise ScenarioError("Expected exactly four role sections", "source_format")
    table_ids = [agent_id for agent_id, _ in table]
    if len(set(table_ids)) != len(table_ids):
        raise ScenarioError("Role table contains duplicate agent ids", "source_format")
    if set(table_ids) != set(sections):
        raise ScenarioError("Role table and role sections disagree", "source_format")

    roles: list[RoleSpec] = []
    for agent_id, role in table:
        if not _AGENT_ID_RE.fullmatch(agent_id):
            raise ScenarioError(f"Invalid agent id {agent_id!r}", "invalid_agent_id")
        section_role, prompt = sections[agent_id]
        if section_role != role:
            raise ScenarioError(
                f"Role name mismatch for {agent_id!r}: {section_role!r} != {role!r}",
                "source_format",
            )
        roles.append(RoleSpec(agent_id=agent_id, role=role, prompt=prompt))
    return tuple(roles)


def _parse_task(root: Path, scenario_dir: Path, filename: str, expected_id: str) -> TaskSpec:
    text = _read_text(root, scenario_dir, filename)
    first_line = text.splitlines()[0] if text.splitlines() else ""
    match = _TASK_TITLE_RE.fullmatch(first_line)
    if match is None:
        raise ScenarioError(f"{filename} has an unsupported task title", "source_format")
    task_id = match.group(1)
    if task_id != expected_id:
        raise ScenarioError(
            f"{filename} must contain task {expected_id}, found {task_id}", "source_format"
        )
    body = _fenced_text(text, filename=filename)
    if not body.strip():
        raise ScenarioError(f"{filename} has an empty task", "source_format")
    return TaskSpec(task_id=task_id, title=match.group(2).strip(), text=body, filename=filename)


def _scenario_title(text: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip()
            if title:
                return title
    raise ScenarioError("Role file has no scenario title", "source_format")


def _load_scenario_entry(
    root: Path,
    scenario_id: str,
    scenario_dir: Path,
    task_filenames: tuple[str, ...],
) -> Scenario:
    role_text = _read_text(root, scenario_dir, ROLE_FILENAME)
    title = _scenario_title(role_text)
    roles = _parse_roles(root, scenario_dir, title)
    tasks = tuple(
        _parse_task(root, scenario_dir, filename, str(index))
        for index, filename in enumerate(task_filenames, start=1)
    )
    return Scenario(
        scenario_id=scenario_id,
        title=title,
        source_name=scenario_dir.name,
        roles=roles,
        tasks=tasks,
    )


def load_scenario(source_dir: str | Path, scenario_id: str) -> Scenario:
    """Load one declared or default scenario by stable id."""
    root = _resolved_root(source_dir)
    manifest = _load_suite_manifest(root)
    normalized = normalize_scenario_id(scenario_id)
    if manifest is not None and normalized not in manifest.task_files:
        raise ScenarioError(f"Unknown scenario: {scenario_id}", "unknown_scenario")
    match = next((entry for entry in _scenario_entries(root) if entry[0] == normalized), None)
    if match is None:
        raise ScenarioError(f"Unknown scenario: {scenario_id}", "unknown_scenario")
    _, scenario_dir = match
    task_filenames = manifest.task_files[normalized] if manifest is not None else TASK_FILENAMES
    return _load_scenario_entry(root, normalized, scenario_dir, task_filenames)


def discover_suite(source_dir: str | Path) -> ScenarioSuite:
    """Load the optional manifest suite, otherwise every stable scenario folder."""
    root = _resolved_root(source_dir)
    manifest = _load_suite_manifest(root)
    entries = _scenario_entries(root)
    if manifest is None:
        return ScenarioSuite(
            name=None,
            scenarios=tuple(
                _load_scenario_entry(root, scenario_id, scenario_dir, TASK_FILENAMES)
                for scenario_id, scenario_dir in entries
            ),
            from_manifest=False,
        )

    by_id = {scenario_id: scenario_dir for scenario_id, scenario_dir in entries}
    scenarios: list[Scenario] = []
    for scenario_id in manifest.scenario_ids:
        scenario_dir = by_id.get(scenario_id)
        if scenario_dir is None:
            raise ScenarioError(
                f"Unknown scenario in {EVALUATION_SUITE_FILENAME}: {scenario_id}",
                "unknown_scenario",
            )
        scenarios.append(
            _load_scenario_entry(
                root,
                scenario_id,
                scenario_dir,
                manifest.task_files[scenario_id],
            )
        )
    if not scenarios or not any(scenario.tasks for scenario in scenarios):
        raise ScenarioError("Evaluation suite has no tasks", "empty_suite")
    return ScenarioSuite(
        name=manifest.name,
        scenarios=tuple(scenarios),
        from_manifest=True,
    )


def discover_scenarios(source_dir: str | Path) -> tuple[Scenario, ...]:
    """Load the declared suite, or every stable folder in the legacy layout."""
    return discover_suite(source_dir).scenarios


def list_scenarios(source_dir: str | Path) -> list[dict[str, Any]]:
    """Return compact, JSON-safe descriptions for all discovered scenarios."""
    return [
        {
            "scenario_id": scenario.scenario_id,
            "title": scenario.title,
            "source_name": scenario.source_name,
            "roles": [{"agent_id": role.agent_id, "role": role.role} for role in scenario.roles],
            "tasks": [{"task_id": task.task_id, "title": task.title} for task in scenario.tasks],
        }
        for scenario in discover_scenarios(source_dir)
    ]


def inspect_scenario(source_dir: str | Path, scenario_id: str) -> dict[str, Any]:
    """Return the full parsed scenario, including exact prompts and task text."""
    return load_scenario(source_dir, scenario_id).to_dict()
