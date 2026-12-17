"""Test a transcribed candidate in two temporary teams. Offline unless explicitly enabled."""

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from nlp_agents.memory_transfer import reuse_validated_memory
from nlp_agents.providers import (
    COURSE_HKGAI_HOST,
    COURSE_HKGAI_MODEL,
    CallBudget,
    ProviderError,
    SchoolProvider,
)
from nlp_agents.strict_json import parse_json
from nlp_agents.team import TeamRuntime

ROOT = Path(__file__).resolve().parents[1]
# Only the general lesson and its keywords are transcribed. Its source stays unvalidated.
LESSON = (
    "When checking numbers, compute exact percentages from raw counts before rounding. "
    "Distinguish offer rates from occupancy rates. Do not infer allocation mechanisms "
    "the source does not state. Always report the precise boundary conditions (cutoff, "
    "time limit, eligibility) that any guarantee depends on."
)
KEYWORDS = [
    "fact-checking",
    "numerical precision",
    "offers vs occupancy",
    "allocation mechanisms",
    "boundary conditions",
]
SYSTEM = "You check a newsletter against its supplied register. Use only the recorded facts."
QUESTION = (
    "Fact-checking exercise. Return only a JSON object with three keys. "
    "Use the original applicants as the denominator. Give percentages as numbers "
    "from 0 to 100 or null if unknown. invitation_pct is the percentage invited. "
    "attendance_pct is the percentage who attended. lottery is true if the register "
    "says invitations were drawn by lottery, false if it specifies a different method, "
    "and null if the method is unknown.\n"
)
# Counts, method and expected answer are held out of the provider input except for the brief.
CASES = (
    (
        "festival",
        (
            "A festival received 160 applications and sent 57 invitations. "
            "The newsletter headline calls this a 36% turnout. There is no check-in register."
        ),
        160,
        57,
        None,
        None,
    ),
    (
        "makers",
        (
            "Of 128 applicants, the first 37 to register were invited, in registration order. "
            "The organiser estimates that about 29% were invited. Attendance has not been recorded."
        ),
        128,
        37,
        None,
        False,
    ),
    (
        "choir",
        (
            "The choir received 120 applications. A lottery selected 45 invitees. "
            "A headcount confirms 30 of those invited attended."
        ),
        120,
        45,
        30,
        True,
    ),
    (
        "gallery",
        (
            "A gallery invited 92 of its 320 applicants. A news caption rounds the "
            "invitation rate to 29%. An attendance audit confirms that nobody attended."
        ),
        320,
        92,
        0,
        None,
    ),
)


def expected(case):
    _, _, denominator, invited, attended, lottery = case
    return {
        "invitation_pct": 100 * invited / denominator,
        "attendance_pct": None if attended is None else 100 * attended / denominator,
        "lottery": lottery,
    }


def score(text, case):
    """All three fields, exact unrounded rates and the required JSON schema."""
    answer = expected(case)
    try:
        data = parse_json(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        data = {}
    checks = {"schema": data.keys() == answer.keys()}
    for key, value in answer.items():
        got = data.get(key)
        if value is None or isinstance(value, bool):
            checks[key] = key in data and got is value
        else:
            checks[key] = type(got) in (int, float) and got == value
    return checks


def plan():
    """Use native role checks, transfer, retrieval and revocation on a synthetic fixture."""
    with TemporaryDirectory() as scratch:

        def team(label):
            return TeamRuntime.create(
                Path(scratch) / label / "session.json", ROOT / "examples/desk", "scenario_1_library"
            )

        source, target = team("source"), team("target")
        store = source.memory_store("lead")
        candidate = store.add_candidate(
            source_task_id="1",
            lesson=LESSON,
            keywords=KEYWORDS,
            evidence="Synthetic newsletter accuracy exercise.",
        )
        stages = {"candidate_copied": reuse_validated_memory(source, target, "lead")["lead"]}
        # This temporary store simulates an admin-reviewed fixture. No real verdict is changed.
        store.validate(candidate["id"], "Isolated validation fixture only.")
        stages["validated_copied"] = reuse_validated_memory(source, target, "lead")["lead"]
        stages["copied_again"] = reuse_validated_memory(source, target, "lead")["lead"]
        prompts = [QUESTION + c[1] for c in CASES]

        def lookup(role, prompt):
            item = {"recipient": role, "task_id": "2", "task": prompt}
            return target._prepare_experience(role, "2", item)

        stages["other_role_hits"] = sum(lookup("clerk", q)[1] for q in prompts)
        stages["unrelated_hits"] = lookup("lead", "Sort by local date.")[1]
        stages["lead_hits"] = sum(lookup("lead", q)[1] for q in prompts)
        rows = []
        for i, (case, prompt) in enumerate(zip(CASES, prompts, strict=True)):
            context, _ = lookup("lead", prompt)
            for enabled in (False, True) if i % 2 == 0 else (True, False):
                messages = [
                    {"role": "system", "content": SYSTEM + ("\n\n" + context if enabled else "")},
                    {"role": "user", "content": prompt},
                ]
                rows.append((case, enabled, messages))
        target.revoke_memory("lead", candidate["id"], "End temporary fixture.")
        stages["revoked_hits"] = sum(lookup("lead", q)[1] for q in prompts)
    if stages != {
        "candidate_copied": 0,
        "validated_copied": 1,
        "copied_again": 0,
        "other_role_hits": 0,
        "unrelated_hits": 0,
        "lead_hits": 4,
        "revoked_hits": 0,
    }:
        raise RuntimeError("Unexpected private memory visibility")
    return rows, stages


def run(output):
    rows, stages = plan()
    budget = CallBudget(max_calls=8, max_output_tokens=512, timeout=35)
    key = os.environ["SCHOOL_API_KEY"]
    client = SchoolProvider(
        budget,
        settings={
            "SCHOOL_API_BASE_URL": f"https://{COURSE_HKGAI_HOST}/v1",
            "SCHOOL_MODEL": COURSE_HKGAI_MODEL,
            "SCHOOL_API_KEY": key,
            "SCHOOL_AUTH_MODE": "bearer",
        },
        verify_response_model=True,
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    data = {
        "scope": "Four synthetic pairs. One transcribed candidate in temporary validation fixtures.",
        "started_utc": datetime.now(UTC).isoformat(),
        "model": client.model,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "lesson_sha256": hashlib.sha256(LESSON.encode()).hexdigest(),
        "stages": stages,
        "rows": [],
    }
    for case, enabled, messages in rows:
        row = {"case": case[0], "memory": enabled}
        before, start = budget.usage, monotonic()
        try:
            response = client.respond(messages, [])
            text = response.get("content") or ""
            if not text.strip() or key in text or response.get("tool_calls"):
                raise ProviderError("Unexpected response")
            row.update(text=text, checks=score(text, case))
        except ProviderError:
            row["error"] = "provider_error"
        row["seconds"] = round(monotonic() - start, 5)
        row["usage"] = {
            k: (v - (before[k] or 0) if v is not None else None) for k, v in budget.usage.items()
        }
        data["rows"].append(row)
        data.update(calls=budget.request_count, usage=budget.usage)
        (output / "results.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        if "error" in row:
            raise SystemExit("Stopped after a provider error. No retry.")
    print("Completed", budget.request_count, "requests", budget.usage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.allow_live:
        if not args.output:
            parser.error("Supply a new --output directory")
        run(args.output)
    else:
        print("Offline fixture", plan()[1])
