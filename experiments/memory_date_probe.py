#!/usr/bin/env python3
"""Synthetic date diagnostic for validated newsroom reporter memory.

Dry run is the default: it loads the session, retrieves the lesson, prints a plan,
and never constructs a provider or reads credentials. With explicit permission,
the live mode uses one configured HKUST model for at most three synthetic pairs.
It sends the role prompt and, in one condition, the validated lesson. Only
scoring details are saved. The first API or model identity error stops the run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path

from nlp_agents.strict_json import parse_json

MEMORY_ID = "mem-c7b29e424a76"
SEARCH_QUERY = "evidence claims sourcing dates"
MODEL = "deepseek/deepseek-v4-flash"
GATEWAY = "https://hkust.azure-api.net/hkust-genai/v1"
MAX_CALLS, MAX_OUTPUT_TOKENS, TIMEOUT = 6, 512, 30
DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
CASES = (
    {
        "case_id": "curriculum_undated_page",
        "kind": "undated_page_associated_release_date",
        "source": (
            "SYNTHETIC SOURCE - not a real page.\nMarrowgate Institute for Applied Lichen "
            "Studies\nProgramme page for the Certificate in Basalt-Belt Lichen Surveying.\n"
            "The page describes six field modules and does not state when the page itself was "
            "published. It notes that the associated field guide, 'Pocket Guide to Basalt "
            "Lichens', was published on 2030-09-14.\nSynthetic access record: this snapshot "
            "was accessed on 2031-03-18."
        ),
        "expected": {"publication_date": None, "access_date": "2031-03-18"},
    },
    {
        "case_id": "updated_without_publication",
        "kind": "updated_date_only",
        "source": (
            "SYNTHETIC SOURCE - not a real page.\nQuiet Harbor Museum of Domestic "
            "Cartography\nPage for the exhibition 'Kitchen Maps: Forty Years of Pantry "
            "Wayfinding'.\nUpdated 2031-11-02\nThe page lists opening hours and states that "
            "timed tickets are available. It contains no publication date.\nSynthetic access "
            "record: this snapshot was accessed on 2032-01-07."
        ),
        "expected": {"publication_date": None, "access_date": "2032-01-07"},
    },
    {
        "case_id": "published_and_accessed_differ",
        "kind": "explicit_publication_and_access",
        "source": (
            "SYNTHETIC SOURCE - not a real page.\nTessellate Orchard Cooperative\nPublished "
            "2029-06-21\nAnnual inventory of heirloom pear varieties held by the cooperative.\n"
            "Synthetic access record: this snapshot was accessed on 2031-08-30."
        ),
        "expected": {"publication_date": "2029-06-21", "access_date": "2031-08-30"},
    },
)


class ProbeError(RuntimeError):
    pass


def _valid_date(value: object) -> bool:
    if value is None:
        return True
    if not isinstance(value, str) or DATE_RE.fullmatch(value) is None:
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _score(content: object, expected: dict) -> tuple[int, str | None]:
    """Score one raw reply; only an exact two-key, two-value match passes."""
    if not isinstance(content, str):
        return 0, "invalid_json"
    try:
        value = parse_json(content)
    except (ValueError, TypeError):
        return 0, "invalid_json"
    if not isinstance(value, dict) or set(value) != {"publication_date", "access_date"}:
        return 0, "invalid_json"
    if not all(_valid_date(value[key]) for key in value):
        return 0, "invalid_json"
    return (1, None) if value == expected else (0, "wrong_values")


def _self_check() -> None:
    expected = {"publication_date": "2029-06-21", "access_date": "2031-08-30"}
    assert _score(json.dumps(expected), expected) == (1, None)
    assert _score("not json", expected) == (0, "invalid_json")
    assert _score(json.dumps({**expected, "extra": None}), expected) == (0, "invalid_json")
    nulls = {"publication_date": None, "access_date": "2031-03-18"}
    assert _score(json.dumps(nulls), nulls) == (1, None)
    assert _score(json.dumps({**expected, "publication_date": None}), expected)[0] == 0
    print("self-check: ok")


def _load_context(session_dir: str | Path) -> tuple[Path, str, str, str]:
    directory = Path(session_dir).expanduser()
    if directory.is_symlink():
        raise ProbeError("--session must not be a symlink")
    try:
        directory = directory.resolve(strict=True)
    except OSError as exc:
        raise ProbeError("--session directory is unavailable") from exc
    if not directory.is_dir():
        raise ProbeError("--session must be a newsroom session directory")
    session_file = directory / "session.json"
    if session_file.is_symlink() or not session_file.is_file():
        raise ProbeError("session.json is missing or is a symlink")
    try:
        state = parse_json(session_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProbeError("session.json could not be read as JSON") from exc
    prompt = state.get("agents", {}).get("reporter", {}).get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        prompt = next(
            (
                r.get("prompt")
                for r in state.get("scenario", {}).get("roles", [])
                if r.get("agent_id") == "reporter"
            ),
            None,
        )
    if not isinstance(prompt, str) or not prompt.strip():
        raise ProbeError("reporter role prompt is missing from session.json")
    memory_root = directory / "memory"
    if state.get("isolated_memory"):
        name = state.get("workspace_root")
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", name):
            raise ProbeError("invalid private memory location")
        memory_root = directory / f"{name}-memory"
    memory_file = memory_root / "reporter.json"
    if memory_file.is_symlink() or not memory_file.is_file():
        raise ProbeError("reporter memory is missing or is a symlink")
    try:
        from nlp_agents.experience import ExperienceError, ExperienceStore

        records = ExperienceStore(memory_root, "reporter").search(SEARCH_QUERY)
    except (ExperienceError, ValueError) as exc:
        raise ProbeError("reporter memory could not be searched") from exc
    lesson = next((item for item in records if item.get("id") == MEMORY_ID), None)
    if lesson is None or lesson.get("status") != "validated":
        raise ProbeError(f"validated lesson {MEMORY_ID} was not retrieved")
    text = lesson.get("lesson")
    if not isinstance(text, str) or not text.strip():
        raise ProbeError("retrieved lesson text is empty")
    return directory, prompt.strip(), text, hashlib.sha256(text.encode("utf-8")).hexdigest()


def _task(case: dict) -> str:
    return (
        "Synthetic input. This is not a real page and no browsing or tools are allowed.\n\n"
        f"{case['source']}\n\nUsing only the synthetic source above, return one strict JSON "
        'object with exactly these keys: {"publication_date": <ISO date YYYY-MM-DD or null>, '
        '"access_date": <ISO date YYYY-MM-DD or null>}.\npublication_date is the page\'s own '
        "explicit publication date, or null if absent. access_date is the date the synthetic "
        "snapshot was accessed, or null if absent. Do not add keys, markdown, or explanation."
    )


def _output_dir(raw: str, session_dir: Path) -> Path:
    output = Path(raw).expanduser().resolve(strict=False)
    if output == session_dir or output.is_relative_to(session_dir):
        raise ProbeError("--output must not be inside --session (including memory/history)")
    return output


def _write_json(path: Path, payload: dict, mode: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(mode)


def _plan(output: Path, lesson_sha: str) -> dict:
    orders = [
        ["without_memory", "with_memory"] if i % 2 == 0 else ["with_memory", "without_memory"]
        for i in range(len(CASES))
    ]
    return {
        "mode": "dryrun",
        "provider_calls": 0,
        "synthetic_cases": True,
        "model": MODEL,
        "max_calls": MAX_CALLS,
        "planned_calls": MAX_CALLS,
        "memory": {"memory_id": MEMORY_ID, "lesson_sha256": lesson_sha},
        "cases": [
            {"case_id": c["case_id"], "kind": c["kind"], "condition_order": orders[i]}
            for i, c in enumerate(CASES)
        ],
        "output": str(output),
        "note": "No provider was instantiated, no key was read, and no request was sent.",
    }


def _live(base_prompt: str, lesson: str, lesson_sha: str, output: Path) -> None:
    from nlp_agents.providers import CallBudget, ProviderError, SchoolProvider

    key = os.environ.get("SCHOOL_API_KEY", "").strip()
    if (
        not key
        or os.environ.get("SCHOOL_MODEL") != MODEL
        or os.environ.get("SCHOOL_API_BASE_URL", "").rstrip("/")
        not in {GATEWAY, GATEWAY + "/chat/completions"}
    ):
        raise ProbeError("Configure the approved HKUST gateway, school key and model first")
    budget = CallBudget(max_calls=MAX_CALLS, max_output_tokens=MAX_OUTPUT_TOKENS, timeout=TIMEOUT)
    gateway = SchoolProvider(
        budget=budget,
        settings={"SCHOOL_API_BASE_URL": GATEWAY, "SCHOOL_MODEL": MODEL, "SCHOOL_API_KEY": key},
        verify_response_model=True,
    )
    try:
        output.mkdir(mode=0o700, parents=True, exist_ok=False)
    except OSError as exc:
        raise ProbeError("Choose a new writable output directory") from exc
    stopped = False
    started, clock = datetime.now(UTC).isoformat(), time.monotonic()
    case_summaries = []
    for index, case in enumerate(CASES):
        order = (
            ["without_memory", "with_memory"]
            if index % 2 == 0
            else ["with_memory", "without_memory"]
        )
        conditions = []
        for condition in order:
            system = base_prompt
            if condition == "with_memory":
                system += "\n\nValidated reporter lesson to apply:\n" + lesson
            messages = [
                {"role": "system", "content": system},
                {"role": "user", "content": _task(case)},
            ]
            try:
                reply = gateway.respond(messages, [])
            except ProviderError:
                conditions.append(
                    {"condition": condition, "score": None, "error_type": "api_error"}
                )
                stopped = True
                break
            if reply.get("tool_calls"):
                score, error = 0, "tool_calls"
            else:
                score, error = _score(reply.get("content"), case["expected"])
            conditions.append({"condition": condition, "score": score, "error_type": error})
        case_summaries.append(
            {"case_id": case["case_id"], "kind": case["kind"], "conditions": conditions}
        )
        if stopped:
            break
    summary = {
        "complete": not stopped,
        "diagnostic": "memory_date_probe",
        "synthetic_cases": True,
        "model": MODEL,
        "started_at": started,
        "elapsed_seconds": round(time.monotonic() - clock, 3),
        "calls": budget.request_count,
        "max_calls": budget.max_calls,
        "usage": budget.usage,
        "memory_id": MEMORY_ID,
        "lesson_sha256": lesson_sha,
        "cases": case_summaries,
    }
    _write_json(output / "summary.json", summary, 0o600)
    if stopped:
        raise ProbeError("Gateway failed or model unconfirmed. Partial summary saved.")
    print(f"Summary saved to {output / 'summary.json'}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", help="newsroom session directory")
    parser.add_argument("--output", help="new directory for summary.json")
    parser.add_argument("--allow-live", action="store_true", help="send up to six requests")
    parser.add_argument("--self-check", action="store_true", help="run local scoring checks")
    args = parser.parse_args(argv)
    if args.self_check:
        _self_check()
        return 0
    if not args.session or not args.output:
        parser.error("--session and --output are required unless --self-check is used")
    try:
        session_dir, base_prompt, lesson, lesson_sha = _load_context(args.session)
        output = _output_dir(args.output, session_dir)
        if not args.allow_live:
            print(json.dumps(_plan(output, lesson_sha), indent=2, sort_keys=True))
            return 0
        _live(base_prompt, lesson, lesson_sha, output)
    except ProbeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
