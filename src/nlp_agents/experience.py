"""Private, file-based experience memory owned by one team agent.

JSON records, deterministic keyword retrieval, no embeddings and no model calls.
A model may propose a candidate in the team loop, but only a human/admin CLI
action can validate it.
"""

from __future__ import annotations

import copy
import json
import re
import unicodedata
import uuid
from datetime import UTC, datetime
from pathlib import Path

from nlp_agents.private_io import replace_private
from nlp_agents.strict_json import parse_json

EXPERIENCE_SCHEMA_VERSION = 1
MEMORY_STATUSES = frozenset({"candidate", "validated", "revoked"})
MAX_LESSON_CHARS = 500
MAX_KEYWORDS = 8
MAX_KEYWORD_CHARS = 48
MAX_EVIDENCE_ITEMS = 5
MAX_EVIDENCE_CHARS = 400
MAX_RECORDS_PER_AGENT = 200
_AGENT_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
_MEMORY_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")


def _normalized(value: str) -> str:
    # Preserve line breaks between the root task, assignment and latest message.
    return re.sub(r"[ \t_-]+", " ", unicodedata.normalize("NFKC", value).casefold()).strip()


def _matches(keyword: str, query: str) -> bool:
    if not keyword or keyword not in query:
        return False
    # Require intact Latin words while allowing Chinese terms without spaces.
    prefix = r"(?<![a-z0-9])" if keyword[0].isascii() and keyword[0].isalnum() else ""
    suffix = r"(?![a-z0-9])" if keyword[-1].isascii() and keyword[-1].isalnum() else ""
    return re.search(prefix + re.escape(keyword) + suffix, query) is not None


class ExperienceError(ValueError):
    """A rejected memory operation with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "experience_error"):
        super().__init__(message)
        self.code = code


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _text(value: object, name: str, max_chars: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ExperienceError(f"{name} must be non-empty text", "invalid_memory")
    cleaned = value.strip()
    if len(cleaned) > max_chars:
        raise ExperienceError(f"{name} exceeds {max_chars} characters", "invalid_memory")
    return cleaned


def _keywords(value: object) -> list[str]:
    if not isinstance(value, list) or not value or len(value) > MAX_KEYWORDS:
        raise ExperienceError("keywords must be a bounded non-empty list", "invalid_memory")
    keys = [_text(item, "keyword", MAX_KEYWORD_CHARS) for item in value]
    return list(dict.fromkeys(keys))


def _evidence(value: object) -> list[str]:
    items = [value] if isinstance(value, str) else value
    if not isinstance(items, list) or not items or len(items) > MAX_EVIDENCE_ITEMS:
        raise ExperienceError("evidence must be a bounded non-empty list", "invalid_memory")
    return [_text(item, "evidence", MAX_EVIDENCE_CHARS) for item in items]


def _atomic_write(path: Path, text: str) -> None:
    replace_private(path, text.encode("utf-8"))


class ExperienceStore:
    """One agent's ``memory/<agent_id>.json``, confined and symlink-checked."""

    def __init__(self, root: str | Path, agent_id: str):
        if not isinstance(agent_id, str) or not _AGENT_ID_RE.fullmatch(agent_id):
            raise ExperienceError("Invalid agent id", "invalid_agent_id")
        path = Path(root).expanduser()
        if path.is_symlink():
            raise ExperienceError("Memory root must not be a symlink", "symlink_escape")
        try:
            path.mkdir(mode=0o700, parents=True, exist_ok=True)
        except OSError as exc:
            raise ExperienceError("Cannot create memory root", "memory_io_error") from exc
        if not path.is_dir():
            raise ExperienceError("Memory root must be a directory", "memory_io_error")
        self.agent_id = agent_id
        self.root = path.resolve()
        self.path = self.root / f"{agent_id}.json"
        self._check_path()

    def _check_path(self) -> None:
        if self.root.is_symlink() or self.path.is_symlink():
            raise ExperienceError("Memory path must not be a symlink", "symlink_escape")
        try:
            resolved = self.path.resolve(strict=False)
        except (OSError, RuntimeError) as exc:
            raise ExperienceError("Memory path cannot be resolved", "symlink_escape") from exc
        if not resolved.is_relative_to(self.root):
            raise ExperienceError("Memory path escapes the agent store", "symlink_escape")

    def _empty(self) -> dict:
        return {
            "schema_version": EXPERIENCE_SCHEMA_VERSION,
            "agent_id": self.agent_id,
            "records": [],
        }

    def _validate_record(self, record: object) -> None:
        if not isinstance(record, dict):
            raise ExperienceError("Memory record must be an object", "invalid_experience")
        required = ("id", "agent_id", "source_task_id", "lesson", "keywords", "evidence")
        if any(key not in record for key in required):
            raise ExperienceError("Memory record is incomplete", "invalid_experience")
        if not isinstance(record["id"], str) or not _MEMORY_ID_RE.fullmatch(record["id"]):
            raise ExperienceError("Invalid memory id", "invalid_experience")
        if record["agent_id"] != self.agent_id:
            raise ExperienceError("Memory record belongs to another agent", "agent_mismatch")
        _text(record["source_task_id"], "source_task_id", 128)
        _text(record["lesson"], "lesson", MAX_LESSON_CHARS)
        _keywords(record["keywords"])
        _evidence(record["evidence"])
        if not isinstance(record.get("status"), str) or record["status"] not in MEMORY_STATUSES:
            raise ExperienceError("Invalid memory status", "invalid_experience")
        _text(record.get("created_at"), "created_at", 64)
        optional = ("validated_at", "revoked_at", "validation_evidence", "revocation_reason")
        if any(not isinstance(record[k], (str, type(None))) for k in optional if k in record):
            raise ExperienceError("Invalid optional memory field", "invalid_experience")
        if record["status"] == "validated":
            try:
                _text(record.get("validation_evidence"), "evidence", MAX_EVIDENCE_CHARS)
                created = datetime.fromisoformat(record["created_at"])
                reviewed = datetime.fromisoformat(record.get("validated_at") or "")
                if created.tzinfo is None or reviewed.tzinfo is None or reviewed < created:
                    raise ValueError("Review must follow creation in absolute time")
            except ValueError as exc:
                raise ExperienceError(
                    "Validated memory needs dated review evidence", "invalid_experience"
                ) from exc
            if record.get("revoked_at") or record.get("revocation_reason"):
                raise ExperienceError(
                    "Validated memory has a conflicting revocation", "invalid_experience"
                )

    def _validate(self, data: object) -> dict:
        if not isinstance(data, dict) or data.get("schema_version") != EXPERIENCE_SCHEMA_VERSION:
            raise ExperienceError("Unsupported memory schema", "unsupported_schema")
        if data.get("agent_id") != self.agent_id:
            raise ExperienceError("Memory file agent id mismatch", "agent_mismatch")
        records = data.get("records")
        if not isinstance(records, list) or len(records) > MAX_RECORDS_PER_AGENT:
            raise ExperienceError("Memory records are invalid", "invalid_experience")
        for record in records:
            self._validate_record(record)
        if len({record["id"] for record in records}) != len(records):
            raise ExperienceError("Duplicate memory id", "invalid_experience")
        return data

    def load(self) -> dict:
        self._check_path()
        if not self.path.exists():
            return self._empty()
        try:
            data = parse_json(self.path.read_text(encoding="utf-8"))
        except OSError as exc:
            raise ExperienceError("Memory file could not be read", "memory_io_error") from exc
        except ValueError as exc:
            raise ExperienceError("Memory file is not valid JSON", "invalid_experience") from exc
        return self._validate(data)

    def save(self, data: dict) -> None:
        self._check_path()
        text = json.dumps(self._validate(data), ensure_ascii=False, indent=2, sort_keys=True)
        try:
            _atomic_write(self.path, f"{text}\n")
        except OSError as exc:
            raise ExperienceError("Memory file could not be written", "memory_io_error") from exc

    def records(self, status: str | None = None) -> list[dict]:
        if status is not None and status not in MEMORY_STATUSES:
            raise ExperienceError("Invalid memory status filter", "invalid_status")
        items = self.load()["records"]
        return copy.deepcopy([r for r in items if status is None or r["status"] == status])

    def get(self, memory_id: str) -> dict:
        if not isinstance(memory_id, str) or not _MEMORY_ID_RE.fullmatch(memory_id):
            raise ExperienceError("Invalid memory id", "invalid_memory_id")
        for record in self.load()["records"]:
            if record["id"] == memory_id:
                return copy.deepcopy(record)
        raise ExperienceError(f"Unknown memory: {memory_id}", "unknown_memory")

    def add_candidate(
        self, *, source_task_id: str, lesson: object, keywords: object, evidence: object
    ) -> dict:
        data = self.load()
        if len(data["records"]) >= MAX_RECORDS_PER_AGENT:
            raise ExperienceError("Memory store is full", "memory_full")
        record = {
            "id": f"mem-{uuid.uuid4().hex[:12]}",
            "agent_id": self.agent_id,
            "source_task_id": _text(source_task_id, "source_task_id", 128),
            "lesson": _text(lesson, "lesson", MAX_LESSON_CHARS),
            "keywords": _keywords(keywords),
            "evidence": _evidence(evidence),
            "status": "candidate",
            "created_at": _now(),
        }
        data["records"].append(record)
        self.save(data)
        return copy.deepcopy(record)

    def _find(self, data: dict, memory_id: str) -> dict:
        record = next((item for item in data["records"] if item["id"] == memory_id), None)
        if record is None:
            raise ExperienceError(f"Unknown memory: {memory_id}", "unknown_memory")
        return record

    def validate(self, memory_id: str, evidence: object) -> dict:
        data = self.load()
        record = self._find(data, memory_id)
        if record["status"] != "candidate":
            raise ExperienceError("Only candidate memory can be validated", "invalid_status")
        record |= {
            "status": "validated",
            "validation_evidence": _text(evidence, "evidence", MAX_EVIDENCE_CHARS),
            "validated_at": _now(),
        }
        self.save(data)
        return copy.deepcopy(record)

    def revoke(self, memory_id: str, reason: object) -> dict:
        data = self.load()
        record = self._find(data, memory_id)
        if record["status"] == "revoked":
            raise ExperienceError("Memory is already revoked", "already_revoked")
        record |= {
            "status": "revoked",
            "revocation_reason": _text(reason, "reason", MAX_EVIDENCE_CHARS),
            "revoked_at": _now(),
        }
        self.save(data)
        return copy.deepcopy(record)

    def search(self, query: str, limit: int = 3) -> list[dict]:
        if not isinstance(query, str) or not isinstance(limit, int) or limit < 1:
            return []
        text = _normalized(query)
        if not text:
            return []
        scored = []
        for record in self.load()["records"]:
            if record["status"] != "validated":
                continue
            phrases = {_normalized(keyword) for keyword in record["keywords"]}
            hits = [kw for kw in phrases if _matches(kw, text)]
            if hits:
                score = (len(hits), max(map(len, hits)))
                scored.append((score, record))
        # Stable tie-break on id when validation timestamps happen to coincide.
        scored.sort(key=lambda item: item[1]["id"])
        scored.sort(
            key=lambda item: (item[0], item[1].get("validated_at") or item[1]["created_at"]),
            reverse=True,
        )
        return [copy.deepcopy(record) for _, record in scored[:limit]]
