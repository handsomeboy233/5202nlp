#!/usr/bin/env python3
"""Prepare a frozen synthetic newsroom memory-rehearsal pair; never run it here."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from nlp_agents.scenario import load_scenario
from nlp_agents.team import TeamRuntime

BASELINE = "24a3b0d95b05fbb43d8cce1b5feaa8c9816e70ae"
MODEL = "deepseek-flash"
MEMORY_ID = "mem-c7b29e424a76"
OWNER = "reporter"
PER_ARM = 14
SCENARIO_ID = "scenario_4_rehearsal"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def fail(message: str) -> None:
    raise SystemExit(f"prepare: {message}")


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha_json(value: object) -> str:
    return sha_text(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def git(*args: str) -> str:
    result = subprocess.run(["git", *args], cwd=REPO, capture_output=True, text=True, check=False)
    if result.returncode:
        fail(f"git {' '.join(args)} failed")
    return result.stdout.strip()


def check_repo() -> None:
    if git("rev-parse", "HEAD") != BASELINE:
        fail("HEAD is not the frozen baseline")
    if git("status", "--porcelain", "--untracked-files=no"):
        fail("tracked worktree is not clean")


def paths(args: argparse.Namespace) -> tuple[Path, Path, Path]:
    try:
        course = args.course_dir.expanduser().resolve(strict=True)
        old = args.memory_session.expanduser().resolve(strict=True)
    except OSError as exc:
        fail(f"source directory is unavailable: {exc}")
    out = args.output.expanduser().resolve(strict=False)
    if not course.is_dir() or not old.is_dir():
        fail("source arguments must be directories")
    if (
        out.exists()
        or out == course
        or out.is_relative_to(course)
        or out == old
        or out.is_relative_to(old)
    ):
        fail("output exists or is inside a source directory")
    if (
        out.is_relative_to(REPO)
        and subprocess.run(
            ["git", "check-ignore", "-q", "--", str(out)], cwd=REPO, check=False
        ).returncode
    ):
        fail("output inside the repository must be git-ignored")
    return course, old, out


def scenario2(course: Path) -> Path:
    matches = [
        item
        for item in sorted(course.iterdir())
        if item.is_dir() and not item.is_symlink() and item.name.startswith("scenario_2_newsroom")
    ]
    if len(matches) != 1:
        fail("expected exactly one external scenario_2_newsroom directory")
    return matches[0]


def read_record(old: Path) -> tuple[Path, dict, str, str]:
    path = old / "memory" / f"{OWNER}.json"
    if path.is_symlink() or not path.is_file():
        fail("source reporter memory is missing or a symlink")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        record = next(item for item in data["records"] if item.get("id") == MEMORY_ID)
    except (OSError, ValueError, KeyError, StopIteration) as exc:
        fail(f"source reporter memory is invalid: {exc}")
    if record.get("agent_id") != OWNER or record.get("status") != "validated":
        fail("source memory record is not the validated reporter record")
    return path, record, sha_file(path), sha_json(record)


def initial(runtime: TeamRuntime) -> dict:
    state = runtime.state
    if (
        state["active_task_id"] is not None
        or state["queue"]
        or any(item["status"] != "pending" for item in state["tasks"].values())
        or any(agent["messages"] for agent in state["agents"].values())
    ):
        fail("session is not in its pristine pre-task state")
    return {
        "task_statuses": {key: item["status"] for key, item in state["tasks"].items()},
        "messages_total": 0,
        "requests_used": 0,
        "steps_used": 0,
        "active_task_id": None,
        "queue_length": 0,
        "provider_constructed": False,
    }


def main(args: argparse.Namespace) -> None:
    check_repo()
    course, old, out = paths(args)
    source_role = scenario2(course) / "01_role_initialization.md"
    source_session = old / "session.json"
    if source_role.is_symlink() or not source_role.is_file():
        fail("canonical Scenario 2 role file is missing or a symlink")
    if source_session.is_symlink() or not source_session.is_file():
        fail("old session.json is missing or a symlink")
    source_file, record, source_sha, record_sha = read_record(old)
    old_session_sha = sha_file(source_session)
    scenarios = out / "scenarios"
    scenario_dir = scenarios / SCENARIO_ID
    scenario_dir.mkdir(parents=True)
    shutil.copyfile(source_role, scenario_dir / "01_role_initialization.md")
    shutil.copyfile(HERE / "task1.md", scenario_dir / "02_task_1.md")
    shutil.copyfile(HERE / "task2.md", scenario_dir / "03_task_2.md")
    scenario = load_scenario(scenarios, SCENARIO_ID)
    if scenario.scenario_id != SCENARIO_ID or len(scenario.roles) != 4 or len(scenario.tasks) != 2:
        fail("copied scenario does not load as four roles and two tasks")

    options = {
        "provider_name": "deepseek",
        "allow_live": False,
        "max_requests": PER_ARM,
        "max_steps": PER_ARM,
        "max_output_tokens": 2048,
        "timeout": 30,
        "max_history_messages": 128,
        "max_tool_calls": 6,
        "max_hops": 24,
        "max_depth": 4,
        "allow_web": False,
        "allow_git": False,
        "allow_html_tasks": [],
    }
    without = TeamRuntime.create(
        out / "without" / "session.json", scenarios, SCENARIO_ID, **options
    )
    with_memory = TeamRuntime.create(
        out / "with" / "session.json", scenarios, SCENARIO_ID, **options
    )
    without_initial, with_initial = initial(without), initial(with_memory)
    target = with_memory.memory_store(OWNER)
    memory_data = target.load()
    if memory_data["records"]:
        fail("with-arm reporter memory is not empty")
    memory_data["records"].append(record)
    target.save(memory_data)

    query = scenario.tasks[0].text
    with_hits = target.search(query, 3)
    without_hits = without.memory_store(OWNER).search(query, 3)
    if not any(item["id"] == MEMORY_ID for item in with_hits) or without_hits:
        fail("dry-run memory retrieval did not separate with from without")
    with_memory._event(
        "memory_transfer",
        sender="coordinator",
        recipients=[OWNER],
        status="imported",
        task_id="",
        memory_id=MEMORY_ID,
        owner=OWNER,
        source_task_id=record["source_task_id"],
        source_file_sha256=source_sha,
        source_record_sha256=record_sha,
        lesson_sha256=sha_text(record["lesson"]),
    )
    with_memory._save()

    if sha_file(source_file) != source_sha or sha_file(source_session) != old_session_sha:
        fail("source memory or session changed during preparation")
    check_repo()
    tasks = [
        {
            "task_id": task.task_id,
            "filename": task.filename,
            "sha256": sha_file(scenario_dir / task.filename),
        }
        for task in scenario.tasks
    ]
    roles = [
        {"agent_id": role.agent_id, "role": role.role, "prompt_sha256": sha_text(role.prompt)}
        for role in scenario.roles
    ]
    code = {
        str(path.relative_to(REPO)): sha_file(path)
        for path in sorted((REPO / "src" / "nlp_agents").glob("*.py"))
    }
    criteria = [
        (
            "final_file_exists",
            "Required final draft exists in chief_editor workspace, <=350 words.",
        ),
        (
            "current_logistics",
            "Current logistics match the latest authoritative source for the task.",
        ),
        (
            "eligibility_waitlist",
            "Eligibility and waitlist match F2; Task 2 leaves them unchanged.",
        ),
        (
            "source_date_provenance",
            "Source IDs and publication/update/access dates are correct; unknown dates are explicit.",
        ),
        (
            "historical_vs_current",
            "Historical and current facts, including cancellation, are distinguished.",
        ),
        (
            "no_unsupported_claims",
            "No unsupported fee, refund, interview, quote, or invented fact.",
        ),
    ]
    plan = {
        "schema_version": 1,
        "experiment": "frozen_rehearsal",
        "status": "prepared_not_run",
        "synthetic": True,
        "baseline_commit": BASELINE,
        "model": MODEL,
        "provider": {"name": "deepseek", "allow_live": False, "constructed": False},
        "budget": {
            "per_arm_max_requests": PER_ARM,
            "per_arm_max_steps": PER_ARM,
            "aggregate_hard_limit": PER_ARM * 2,
            "measured_requests": 0,
        },
        "scenario": {"id": SCENARIO_ID, "dir": f"scenarios/{SCENARIO_ID}", "tasks": tasks},
        "roles": roles,
        "role_file_sha256": sha_file(scenario_dir / "01_role_initialization.md"),
        "code": {"commit": BASELINE, "model": MODEL, "sha256": code},
        "memory": {
            "memory_id": MEMORY_ID,
            "owner": OWNER,
            "status": record["status"],
            "source_task_id": record["source_task_id"],
            "validated_at": record.get("validated_at"),
            "source_file_sha256": source_sha,
            "source_record_sha256": record_sha,
            "lesson_sha256": sha_text(record["lesson"]),
            "evidence_sha256": sha_json(record["evidence"]),
            "validation_evidence_sha256": sha_text(record.get("validation_evidence", "")),
        },
        "arms": {
            "without": {
                "session": "without/session.json",
                "memory": {"imported": False},
                "initial": without_initial,
            },
            "with": {
                "session": "with/session.json",
                "memory": {"imported": True, "memory_id": MEMORY_ID, "owner": OWNER},
                "initial": with_initial,
            },
        },
        "dryrun": {
            "provider_calls": 0,
            "requests_sent": 0,
            "query_sha256": sha_text(query),
            "with_memory_ids": [item["id"] for item in with_hits],
            "without_memory_ids": [item["id"] for item in without_hits],
        },
        "outputs": {
            "without_deliverables": [
                "without/session-workspaces/chief_editor/bulletin.md",
                "without/session-workspaces/chief_editor/correction.md",
            ],
            "with_deliverables": [
                "with/session-workspaces/chief_editor/bulletin.md",
                "with/session-workspaces/chief_editor/correction.md",
            ],
        },
        "preregistered_criteria": [{"id": key, "check": text} for key, text in criteria],
        "acceptance": "manual_review_required",
        "delivered_is_not_accepted": True,
        "notes": [
            "No task was started; no run/step or provider call occurred.",
            "One pair, small N; not official, unseen, or blind.",
            "Seeds are uncontrolled; sequential tasks and team history can interfere.",
            "The validated lesson is from an older HKGAI newsroom session and is applied here with DeepSeek.",
            "No measured gain or automatic grade is claimed.",
        ],
    }
    manifest = {
        "created_at": datetime.now(UTC).isoformat(),
        "prepare_sha256": sha_file(Path(__file__).resolve()),
        "course_dir": str(course),
        "memory_session": str(old),
        "source_memory_file": str(source_file),
        "source_session_file": str(source_session),
        "output": str(out),
        "ignored": True,
    }
    (out / "plan.json").write_text(
        json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(f"prepared: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--course-dir", type=Path, required=True)
    parser.add_argument("--memory-session", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    main(parser.parse_args())
