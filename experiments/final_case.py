"""Prepare Go8Team's assigned final test offline. Live course DeepSeek execution is opt-in."""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from nlp_agents import evaluation
from nlp_agents.providers import COURSE_HKGAI_HOST, COURSE_HKGAI_MODEL
from nlp_agents.team import TeamRuntime
from nlp_agents.team_cli import make_provider_factory
from nlp_agents.team_web import MAX_AUTO_PARALLEL, NONTERMINAL_STEP_STATUSES

REFERENCE = Path(__file__).resolve().parents[1] / "docs/results/hall-hkgai-rules.json"
SCENARIO = "scenario_2_newsroom"
ROLE_FILE = "01_role_initialization.md"
TASK_FILE = "02_task.md"
REQUEST_CAP = 18
STOP_AT_TOKENS = 120_000


def save(path, value):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
        stream.write("\n")


def verified_sources(source, hashes):
    """Pin the original bytes before changing the external task number in a copy."""
    files = {}
    for name in (ROLE_FILE, TASK_FILE):
        path = source / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            raise ValueError(f"Expected an original course download for {name}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[name]:
            raise ValueError(f"Source digest mismatch for {name}")
        files[name] = data
    if not files[TASK_FILE].startswith(b"# Task 4:"):
        raise ValueError("Expected task 4")
    files[TASK_FILE] = files[TASK_FILE].replace(b"# Task 4:", b"# Task 1:", 1)
    return files


def prepare(source, output):
    ref = json.loads(REFERENCE.read_bytes())
    files = verified_sources(source, ref["source_hashes"])
    # All session and course data stays under one new private directory.
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    suite = output / "suite"
    folder = suite / SCENARIO
    folder.mkdir(parents=True)
    for name, content in files.items():
        (folder / name).write_bytes(content)
    save(
        suite / "evaluation_suite.json",
        {
            "name": "Go8Team final test, November 25, package 4",
            "scenarios": {SCENARIO: [TASK_FILE]},
        },
    )
    before = evaluation._summary_metrics(evaluation.evaluate(suite))
    if (
        before["suite_fingerprint"] != ref["suite_fingerprint"]
        or before["counts"]["NOT_RUN"] != 1
        or len(before["tasks"]) != 1
        or before["tasks"][0]["source_fingerprint"] != ref["task"]["source_fingerprint"]
    ):
        raise ValueError("The prepared suite differs from the recorded test")
    save(output / "initial.json", before)
    save(output / "review-rules.json", ref["review_rules"])
    print("Verified both originals and the single-task suite", before["suite_fingerprint"])
    return ref["review_rules"]


def run_once(output, rules, key):
    """Stop at delivery, a failure, an operator decision or the declared budget."""
    settings = {
        "SCHOOL_API_BASE_URL": f"https://{COURSE_HKGAI_HOST}/v1",
        "SCHOOL_API_KEY": key,
        "SCHOOL_MODEL": COURSE_HKGAI_MODEL,
        "SCHOOL_AUTH_MODE": "bearer",
        "SCHOOL_TOKEN_PARAMETER": "max_tokens",
    }
    suite = output / "suite"
    path = output / "trial/session.json"
    run = TeamRuntime.create(
        path,
        suite,
        SCENARIO,
        provider_name="school",
        provider_factory=make_provider_factory("school", None, settings=settings),
        allow_live=True,
        allow_web=False,
        allow_git=False,
        require_execution_approval=True,
        max_requests=REQUEST_CAP,
        max_steps=192,
        max_output_tokens=4096,
        timeout=75.0,
        max_hops=6,
        max_depth=4,
        max_history_messages=128,
        max_tool_calls=8,
        reviewers=["fact_checker", "editor"],
        review_rules=rules,
    )
    run.collaborative_mode = True
    run.start_task("1")
    budget = run.state["budget"]
    while (budget["usage"]["total_tokens"] or 0) < STOP_AT_TOKENS:
        results = run.step_wave(max_parallel=MAX_AUTO_PARALLEL)
        budget = run.state["budget"]
        print(
            "Calls",
            budget["requests_used"],
            "tokens",
            budget["usage"]["total_tokens"],
            "steps",
            [r["status"] for r in results],
            flush=True,
        )
        if not results or any(r["status"] not in NONTERMINAL_STEP_STATUSES for r in results):
            break
    report = evaluation._summary_metrics(evaluation.evaluate(suite, [path]))
    save(output / "metrics.json", report)
    print("Task status", report["tasks"][0]["status"])
    return report["tasks"][0]["delivered"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Folder with the two original Markdown files")
    parser.add_argument("output", type=Path, help="New private directory for this trial")
    parser.add_argument(
        "--allow-live", action="store_true", help="Send up to 18 course DeepSeek requests"
    )
    args = parser.parse_args()
    if args.allow_live and not os.environ.get("SCHOOL_API_KEY"):
        parser.error("Live execution requires SCHOOL_API_KEY")
    try:
        rules = prepare(args.source, args.output)
        if args.allow_live and not run_once(args.output, rules, os.environ["SCHOOL_API_KEY"]):
            return 1
    except (ValueError, OSError) as error:
        print("Cannot complete the trial.", type(error).__name__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
