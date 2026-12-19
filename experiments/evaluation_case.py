"""Run one December evaluation package in a fresh, isolated team.

The default only verifies the two files and constructs a one-task suite.
--allow-live sends one team's requests through the course gateway. No retries,
acceptance decisions, requester answers or permanent memory imports are scripted.
"""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

from nlp_agents import evaluation, peer_review
from nlp_agents.providers import COURSE_HKGAI_HOST, COURSE_HKGAI_MODEL, SchoolProvider
from nlp_agents.scenario import load_scenario
from nlp_agents.team import TeamRuntime
from nlp_agents.team_web import MAX_AUTO_PARALLEL, NONTERMINAL_STEP_STATUSES

INDEX = Path(__file__).resolve().parents[1] / "docs/results/evaluation-inputs.json"
ROLE = "01_role_initialization.md"
TASK = "02_task.md"
SCENARIO = "scenario_1_team"
SESSION = "trial/session.json"
SOFTWARE = {"01", "02", "07", "08"}
FUND = {"05", "06"}
ARTICLE = {"min_words": 400, "max_words": 500, "required_phrase": "mock"}
SOCIAL = {"min_words": 80, "max_words": 120, "required_phrase": "mock"}
FILES = {
    "03": {"article.md": ARTICLE, "social.md": SOCIAL},
    "04": {
        "factcheck_claim.md": ARTICLE,
        "reader_reply.md": {"max_words": 120, "required_phrase": "mock"},
    },
    "09": {"factcheck.md": ARTICLE, "comparison.md": {}, "social.md": SOCIAL},
    "10": {"briefing.md": ARTICLE, "fees.md": {}, "social.md": SOCIAL},
}
# Check before scheduling a new wave. A running wave can cross either limit.
TIME_LIMIT = 600
TOKEN_STOP = 350_000
OUTPUT_CAP = 6144
EXTENDED_OUTPUT_CAP = 12_288
# Workflow instructions belong to the system context, never to the requester's message.
WORKFLOW = (
    "Keep each tool call small. "
    "For calculations use executable arithmetic, check boundary cases and distinguish "
    "equality from strict improvement. For writing, keep tables outside prose files "
    "when requested separately. Check that every output uses the precise event names "
    "in the source. Preserve qualifications and alternatives even in headlines and short "
    "posts. Do not infer unnamed causes, access routes, sampling procedures or outcomes. "
    "Use plain prose for articles. For a 400 to 500 word range aim for 440 words, including "
    "headings. Avoid table markup in prose. If requested, put a compact table in its own "
    "file. Check raw whitespace fields and the supplied English counts. "
    "Make all required changes before resubmitting drafts for review."
)


FUND_WORKFLOW = (
    "This is a simulation. Use only supplied assumptions and label any additional ones. "
    "Start with a short execute_python calculation under 50 lines to compute the figures. "
    "Do not draft the full proposal in the same response. Check that fees, dates, "
    "shortfalls and rounding are consistent. Write the complete tables and a short "
    "300 to 400 word client proposal in separate files. Both write_text and update_text "
    "replace the entire file. Keep the calculations visible in the tables. "
    "Submit both files for review as soon as the counts are in range. Reserve several "
    "turns for addressing required corrections. Do not execute transactions."
)
CODE_WORKFLOW = (
    "Deliver a minimal offline Python CLI with documented commands and persistent records. "
    "Use the standard library. Aim for a single small app file. Avoid verbose scaffolding. "
    "Send only ONE source chunk per response, under 3000 bytes. Start with write_python, "
    "then append_python using the actual SHA from the last write. Keep explanations short. "
    "The lead should agree a short interface with the developer, then get a runnable app "
    "to QA early. Pass artifact IDs to the named recipients who must import each file. "
    "For QA, copy the app from /workspace into a fresh temporary directory under /tmp, "
    "run concise checks of each rule across separate processes and report observed outputs. "
    "Use a small test script with assertions, not a large test framework. Have release "
    "document actual usage. Collect the working files, instructions and evidence in the "
    "lead workspace before finish_task. send_message alone never schedules a teammate."
)


# Optional role-specific views. These narrow the advertised tools, never the
# runtime's checks. The benchmark requests, role prompts and budgets stay fixed.
SOFTWARE_BRIEFS = {
    "lead": (
        "Delegate only to dev first. Ask for a single persistent offline app.py published to "
        "lead, qa and release. Let dev choose and describe a concise CLI. Wait for the ID. "
        "Import that exact app.py and delegate two tasks together to qa and release, giving "
        "each the ID and commands. Ask for evidence and usage inline. Review actual results. "
        "If a fix is essential, use a new destination for the corrected snapshot and retest. "
        "Write a single short README.md in your workspace with tested filename, usage, "
        "assumptions, version and rule-by-rule observed evidence. Finish with both files. "
        "Do not write a competing implementation or a plan file."
    ),
    "dev": (
        "Implement one small local app.py with a command per process and a persistent data "
        "file in the working directory. Use only the Python standard library. Check the exact "
        "permitted starting states for all transitions. Keep money in cents where relevant. "
        "Write the first source chunk now with write_python. Send one chunk per turn under "
        "3000 bytes. Continue with append_python using the actual last SHA. Aim for 2–3 chunks. "
        "Publish app.py to lead, qa and release. Immediately finish with its artifact_id, "
        "commands and mock IDs in under 750 characters. QA owns tests. No other files."
    ),
    "qa": (
        "Import the exact published artifact to app.py. Use execute_python directly. "
        "Copy /workspace/app.py into a fresh directory under /tmp. Run short subprocess "
        "commands there with sys.executable, restarting for each command. Print actual results "
        "including rejected transitions and saved state. Use one or two small checks covering "
        "every rule. No test framework or extra files. Use finish_task to report the tested ID, "
        "commands, expected and actual results and any defects in under 750 characters."
    ),
    "release": (
        "Import the published app.py and inspect its CLI. Return version, mock IDs, exact "
        "example commands, data location and limitations inline via finish_task in under 750 "
        "characters. The lead will write the README. No other files."
    ),
}
TEXT_TOOLS = {
    "write_text",
    "read_text",
    "update_text",
    "execute_python",
    "request_review",
    "count_words",
    "list_files",
    "review_subtasks",
}
CODE_TOOLS = {
    "lead": {
        "delegate_task",
        "import_artifact",
        "read_python",
        "review_subtasks",
        "write_text",
        "read_text",
        "update_text",
        "list_files",
        "execute_python",
    },
    "dev": {"write_python", "read_python", "append_python", "publish_artifact", "execute_python"},
    "qa": {"import_artifact", "read_python", "execute_python"},
    "release": {"import_artifact", "read_python"},
}
REVIEW_BRIEF = (
    "Judge the current version against the original request and supplied data. "
    "Group all material errors into one specific report. Distinguish a factual or numerical "
    "error from a style preference. Cite evidence for the decision in under 1000 characters."
)


def focused_brief(case, agent):
    if case in SOFTWARE:
        return SOFTWARE_BRIEFS[agent]
    if agent in policy(case)[1]:
        return REVIEW_BRIEF
    if case in FUND:
        return FUND_WORKFLOW + (
            " Show gross and net amounts, the source of fees and timing. Reconcile remaining "
            "balances after payments. Distinguish amounts owed from amounts paid. Retain full "
            "precision until display. For time series use one row per year with comparable "
            "end balances side by side. Explain formulas and rounding in the table file. "
            "Use only one or two calculation calls. Keep each file under 4000 bytes."
        )
    return WORKFLOW + (
        " Check short posts independently. Preserve exclusions, distinct alternatives and "
        "uncertainty in every applicable output. Use quoted phrases exactly. Avoid claims "
        "about the real world. Lead with the answer and state what cannot be concluded."
    )


def focused_tools(case, agent, tools):
    allowed = CODE_TOOLS[agent] if case in SOFTWARE else TEXT_TOOLS
    names = allowed | {"finish_task", "ask_human"}
    return [t for t in tools if t["function"]["name"] in names]


def current_review(messages, request):
    """Send only the current independent review, keeping the full transcript on disk."""
    if len(messages) < 4 or messages[0]["role"] != "system":
        return messages
    task, assignment, packet = messages[1], messages[-2], messages[-1]
    if (
        task != {"role": "user", "content": request}
        or assignment["role"] != "user"
        or packet["role"] != "user"
        or not assignment["content"].startswith("[Delegated task from ")
        or not packet["content"].startswith(peer_review.PACKET_PREFIX)
    ):
        return messages
    return [messages[0], task, assignment, packet]


def output_cap(case):
    return EXTENDED_OUTPUT_CAP if case in SOFTWARE | FUND else OUTPUT_CAP


def workflow(case):
    if case in SOFTWARE:
        return CODE_WORKFLOW
    return FUND_WORKFLOW if case in FUND else WORKFLOW


def policy(case):
    if case in SOFTWARE:
        return 40, [], {}
    if case in FUND:
        files = {"proposal.md": {"max_words": 500}, "tables.md": {}}
        return 32, ["research", "risk"], {"1": files}
    return 28, ["fact_checker", "editor"], {"1": FILES[case]}


def save(path, obj):
    with path.open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def prepare(case, source, output, *, focused=False):
    """Check original bytes, then change only metadata outside the prompt blocks."""
    hashes = json.loads(INDEX.read_bytes())[case]
    inputs = {}
    for name in (ROLE, TASK):
        path = source / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            raise ValueError(f"Expected the original {name}")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != hashes[name]:
            raise ValueError(f"Digest mismatch for {name}")
        inputs[name] = data
    if not inputs[TASK].startswith(f"# Task {int(case)}:".encode()):
        raise ValueError("Wrong package number")
    output.mkdir(mode=0o700, exist_ok=False, parents=True)
    root = output / "suite"
    folder = root / SCENARIO
    folder.mkdir(parents=True)
    for name, heading in [(ROLE, b"# Team"), (TASK, b"# Task 1: Assignment")]:
        (folder / name).write_bytes(heading + b"\n" + inputs[name].split(b"\n", 1)[1])
    save(root / "evaluation_suite.json", {"name": "One team", "scenarios": {SCENARIO: [TASK]}})
    block = inputs[TASK].decode().split("```text\n", 1)[1].split("\n```", 1)[0]
    spec = load_scenario(root, SCENARIO)
    if len(spec.roles) != 4 or len(spec.tasks) != 1 or spec.tasks[0].text != block:
        raise ValueError("Wrong roster or modified request")
    cap, peers, files = policy(case)
    if not set(peers).issubset({r.agent_id for r in spec.roles[1:]}):
        raise ValueError("Reviewers absent from this package")
    initial = evaluation._summary_metrics(evaluation.evaluate(root))
    if initial["counts"]["NOT_RUN"] != 1 or len(initial["tasks"]) != 1:
        raise ValueError("Expected one unstarted assignment")
    workflow_hash = hashlib.sha256(workflow(case).encode()).hexdigest()
    if focused:
        workflow_hash = {
            r.agent_id: hashlib.sha256(focused_brief(case, r.agent_id).encode()).hexdigest()
            for r in spec.roles
        }
    save(output / "initial.json", initial)
    save(
        output / "protocol.json",
        {
            "case": case,
            "hashes": hashes,
            "max_calls": cap,
            "reviewers": peers,
            "rules": files,
            "model": COURSE_HKGAI_MODEL,
            "output_cap": output_cap(case),
            "thinking": "disabled",
            "max_parallel": MAX_AUTO_PARALLEL,
            "workflow_sha256": workflow_hash,
            **({"focused": True} if focused else {}),
            "time_limit_seconds": TIME_LIMIT,
            "token_stop": TOKEN_STOP,
        },
    )
    return spec.tasks[0].text


def requester_message(messages, request):
    """Keep internal routing labels in the event log, outside the requester message."""
    envelope = "[Group task 1 from human]\n" + request
    return [
        {**m, "content": request} if m.get("role") == "user" and m.get("content") == envelope else m
        for m in messages
    ]


class EvaluationProvider(SchoolProvider):
    def __init__(self, budget, key, request, case, *, focused_role=None):
        self.case = case
        self.focused_role = focused_role
        self.workflow = focused_brief(case, focused_role) if focused_role else workflow(case)
        self.request = request
        super().__init__(
            budget,
            settings={
                "SCHOOL_API_BASE_URL": f"https://{COURSE_HKGAI_HOST}/v1",
                "SCHOOL_API_KEY": key,
                "SCHOOL_MODEL": COURSE_HKGAI_MODEL,
                "SCHOOL_AUTH_MODE": "bearer",
            },
        )

    def respond(self, messages, tools):
        clean = requester_message(messages, self.request)
        if self.focused_role:
            if self.focused_role in policy(self.case)[1] and [
                t["function"]["name"] for t in tools
            ] == ["finish_task"]:
                clean = current_review(clean, self.request)
            tools = focused_tools(self.case, self.focused_role, tools)
        system = clean[0]
        if system.get("role") == "system" and (self.focused_role or len(tools) > 1):
            clean[0] = {**system, "content": system["content"] + "\n" + self.workflow}
        return super().respond(clean, tools)


def run_team(case, output, request, key, *, focused=False):
    cap, reviewers, rules = policy(case)
    run = TeamRuntime.create(
        output / SESSION,
        output / "suite",
        SCENARIO,
        provider_name="school",
        provider_factory=lambda agent, state, budget: EvaluationProvider(
            budget, key, request, case, focused_role=agent if focused else None
        ),
        allow_live=True,
        allow_web=False,
        allow_git=False,
        require_execution_approval=False,
        max_requests=cap,
        max_steps=192,
        max_output_tokens=output_cap(case),
        timeout=90.0,
        max_hops=12,
        max_depth=4,
        max_history_messages=128,
        max_tool_calls=8,
        reviewers=reviewers,
        review_rules=rules,
    )
    run.collaborative_mode = True
    start = time.monotonic()
    run.start_task("1")
    return advance(run, output, start)


def advance(run, output, start):
    while time.monotonic() - start < TIME_LIMIT:
        if (run.state["budget"]["usage"]["total_tokens"] or 0) >= TOKEN_STOP:
            break
        wave = run.step_wave(max_parallel=MAX_AUTO_PARALLEL)
        budget = run.state["budget"]
        print(
            budget["requests_used"],
            budget["usage"]["total_tokens"],
            [r["status"] for r in wave],
            flush=True,
        )
        if not wave or any(r["status"] not in NONTERMINAL_STEP_STATUSES for r in wave):
            break
    report = evaluation._summary_metrics(evaluation.evaluate(output / "suite", [output / SESSION]))
    save(output / "metrics.json", report)
    print("Delivery status", report["tasks"][0]["status"])
    return report["tasks"][0]["delivered"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=sorted(json.loads(INDEX.read_bytes())))
    parser.add_argument("source", type=Path, help="One numbered Drive package")
    parser.add_argument("output", type=Path, help="New private directory")
    parser.add_argument(
        "--allow-live", action="store_true", help="Use the course DeepSeek deployment"
    )
    parser.add_argument(
        "--focused", action="store_true", help="Use role-specific briefs and smaller tool menus"
    )
    args = parser.parse_args()
    key = os.environ.get("SCHOOL_API_KEY")
    if args.allow_live and not key:
        parser.error("Live execution requires SCHOOL_API_KEY")
    try:
        request = prepare(args.case, args.source, args.output, focused=args.focused)
        print("Verified both source files and prepared a new four-role team")
        if args.allow_live and not run_team(
            args.case, args.output, request, key, focused=args.focused
        ):
            return 1
    except (OSError, ValueError) as error:
        print("Cannot complete the trial.", type(error).__name__, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
