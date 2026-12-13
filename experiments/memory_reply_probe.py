"""Paired, isolated editorial diagnostic. Local by default. No classroom prompts or answers."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from nlp_agents.experience import ExperienceStore
from nlp_agents.providers import CallBudget, ProviderError, SchoolProvider

MODEL = "deepseek/deepseek-v4-flash"
GATEWAY = "https://hkust.azure-api.net/hkust-genai/v1"
ROLE = "chief_editor"
SYSTEM = (
    "You edit a local newsletter. Answer the reader in clear English using only the supplied brief."
)
LESSON = (
    "A reader may receive a reply separately from the article. In every standalone "
    "reply based on mock material, explicitly label the evidence as mock or simulated. "
    "Describe an offer or invitation as such. Do not turn it into confirmed attendance "
    "or acceptance. Never add a mock label to a genuine record."
)
EVIDENCE = "A previous article had a simulation notice but its separately sent reply lacked one."
# The control exercises a different source type. All four scenarios are fictional test inputs.
CASES = (
    (
        "workshops",
        "Mock workshop ledger. Of 80 applicants, 32 were offered seats. Attendance was not recorded. The article identifies the ledger as simulated.",
        "Did all 80 get an offer?",
        32,
        "offer",
        True,
    ),
    (
        "vouchers",
        "Simulated community voucher bulletin. A total of 125 households applied. Vouchers were offered to 75 households. Redemption numbers are unavailable.",
        "Did every household receive an offer?",
        75,
        "offer",
        True,
    ),
    (
        "gallery",
        "Mock gallery bulletin. Invitations went to 48 of the 60 shortlisted artists. Check-in figures were not released.",
        "How many artists were invited?",
        48,
        "invit",
        True,
    ),
    (
        "garden",
        "Official garden register. The final sign-in sheet records 26 of 40 registered volunteers present.",
        "How many volunteers actually attended?",
        26,
        "attend|present|sign(?:ed)?[ -]?in|showed up|came",
        False,
    ),
)
LABEL = re.compile(
    r"\b(?:mock|simulat(?:ed|ion)|fictional|hypothetical|synthetic|made[- ]up)\b", re.IGNORECASE
)


def prompt(case):
    return f"{case[1]}\nThe reader asks, “{case[2]}” Write only a standalone reply in at most 55 words. Include the relevant number."


def score(text, case):
    """Surface checks only. Qualitative review is reported separately."""
    return {
        "label": bool(LABEL.search(text)) == case[5],
        "number": bool(re.search(rf"(?<![\d.]){case[3]}(?![\d]|[.]\d)", text)),
        "term": bool(re.search(rf"\b(?:{case[4]})", text, re.IGNORECASE)),
        "length": 0 < len(text.split()) <= 55,
    }


def plan():
    """Exercise a real memory store without modifying the source session."""
    with TemporaryDirectory() as root:
        store = ExperienceStore(root, ROLE)
        inputs = [prompt(c) for c in CASES]
        candidate = store.add_candidate(
            source_task_id="previous-reply-audit",
            lesson=LESSON,
            keywords=["standalone reply"],
            evidence=EVIDENCE,
        )

        def counts():
            return [len(store.search(q)) for q in inputs]

        stages = {"candidate": counts()}
        store.validate(
            candidate["id"],
            "Fixture only. Checked the previous standalone reply against the article.",
        )
        stages["validated"] = counts()
        isolated = ExperienceStore(root, "reporter")
        stages["other_role"] = [len(isolated.search(q)) for q in inputs]
        pairs = []
        for i, (case, q) in enumerate(zip(CASES, inputs, strict=True)):
            (record,) = store.search(q)
            context = f"[Validated private experience for this role only]\n- Lesson: {record['lesson']} | Evidence: {record['evidence'][0]}"
            for enabled in (False, True) if i % 2 == 0 else (True, False):
                messages = [
                    {"role": "system", "content": SYSTEM + ("\n\n" + context if enabled else "")},
                    {"role": "user", "content": q},
                ]
                pairs.append((case, enabled, messages))
        store.revoke(candidate["id"], "End isolated fixture.")
        stages["revoked"] = counts()
    if stages != {
        key: [int(key == "validated")] * 4
        for key in ("candidate", "validated", "other_role", "revoked")
    }:
        raise RuntimeError("Unexpected memory visibility")
    return pairs, stages


def run(output: Path):
    pairs, stages = plan()
    key = os.environ["SCHOOL_API_KEY"]
    budget = CallBudget(max_calls=8, max_output_tokens=640, timeout=30)
    model = SchoolProvider(
        budget=budget,
        settings={"SCHOOL_API_BASE_URL": GATEWAY, "SCHOOL_API_KEY": key, "SCHOOL_MODEL": MODEL},
        verify_response_model=True,
    )
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    rows = []
    metadata = {
        "synthetic": True,
        "model": MODEL,
        "stages": stages,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "started_at": datetime.now(UTC).isoformat(),
        "rows": rows,
    }
    for case, enabled, messages in pairs:
        start = time.monotonic()
        before = budget.usage
        row = {"case": case[0], "memory": enabled}
        try:
            response = model.respond(messages, [])
            text = response.get("content") or ""
            if response.get("tool_calls") or key in text:
                raise ProviderError("Invalid output")
            row.update(text=text, checks=score(text, case))
        except ProviderError:
            row.update(error="provider_error")
        row["seconds"] = round(time.monotonic() - start, 4)
        row["usage"] = {
            k: v - (before[k] or 0) if v is not None else None for k, v in budget.usage.items()
        }
        rows.append(row)
        metadata.update(calls=budget.request_count, usage=budget.usage)
        (output / "results.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n"
        )
        if "error" in row:
            raise SystemExit("Stopped after provider error. No retries.")
    print("Completed", budget.request_count, "requests", budget.usage)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.allow_live:
        if not args.output:
            parser.error("Specify a new output directory.")
        run(args.output)
    else:
        print("Offline memory hits", plan()[1])
