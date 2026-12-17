"""Exercise two synthetic tasks with scripted decisions and the real scheduler, tools and report."""

import argparse
import json
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory

from nlp_agents import evaluation
from nlp_agents.team import ScriptedTeamProvider, TeamRuntime

HERE = Path(__file__).resolve().parent
SUITE = HERE / "desk"
CALL_IDS = count(1)
NOTICE = (
    "# Library workshop for students\n\nThe fictional register lists 80 applicants. "
    "We invited 30 of them (37.5%). Attendance was not recorded."
)
REPLY = (
    "The fictional register shows 30 invitations among 80 applicants. "
    "We have no attendance record, so we cannot tell how many came."
)


def turn(*actions):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": f"demo-{next(CALL_IDS)}-{name}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for name, args in actions
        ],
    }


def finish(summary, **options):
    return turn(("finish_task", {"summary": summary, **options}))


def draft(name, text):
    return turn(
        ("write_text", {"path": name, "content": text}),
        ("request_review", {"paths": [name]}),
    )


SCRIPTS = {
    "lead": [
        turn(("ask_human", {"question": "Who will read the notice?"})),
        turn(("delegate_task", {"recipient": "clerk", "task": "Check the register and rate."})),
        draft("notice.md", NOTICE),
        finish("The notice is ready for students."),
        draft("reply.txt", REPLY),
        finish("The reply explains why attendance remains unknown."),
    ],
    "clerk": [
        turn(("delegate_task", {"recipient": "checker", "task": "Compute 30 out of 80."})),
        turn(
            (
                "remember_experience",
                {
                    "lesson": "Check the recorded event before calculating a rate.",
                    "keywords": ["register"],
                    "evidence": ["The register recorded invitations only."],
                },
            ),
            ("finish_task", {"summary": "30 of 80 were invited (37.5%). Attendance is unknown."}),
        ),
    ],
    "checker": [
        finish("30 divided by 80 is 37.5%."),
        finish("The notice uses all 80 applicants as the denominator.", review_decision="approve"),
        finish("The reply avoids inferring attendance.", review_decision="approve"),
    ],
    "editor": [
        finish("The student notice labels the register fictional.", review_decision="approve"),
        finish("The standalone reply identifies the fictional source.", review_decision="approve"),
    ],
}


def factory(agent_id, state, budget):
    return ScriptedTeamProvider(agent_id, SCRIPTS[agent_id], state)


def expect(result, target):
    if result["status"] != target:
        raise RuntimeError(f"Expected {target}, got {result['status']}")


def rehearse(directory: Path):
    session = directory / "session.json"
    team = TeamRuntime.create(
        session,
        SUITE,
        "scenario_1_library",
        provider_name="scripted",
        provider_factory=factory,
        reviewers=["checker", "editor"],
        max_requests=16,
        max_hops=8,
        max_depth=3,
        review_rules=json.loads((HERE / "review-rules.json").read_bytes()),
    )
    team.start_task("1")
    expect(team.run(), "waiting_human")
    team = TeamRuntime.load(session, provider_factory=factory)
    pending = team.state["pending_human"]
    print(f"Resumed question — {pending['question']}")
    team.reply(pending["request_id"], "Students at the library.")
    expect(team.run(), "delivered")
    team.start_task("2")
    expect(team.run(), "delivered")
    report = evaluation.evaluate(SUITE, [session])
    (directory / "report.md").write_text(evaluation.render_markdown(report), encoding="utf-8")
    print((directory / "session-workspaces/lead/notice.md").read_text(encoding="utf-8"))
    print((directory / "session-workspaces/lead/reply.txt").read_text(encoding="utf-8"))
    print(
        "Delivered", report["execution_summary"]["deliveries"], "of", report["rates"]["denominator"]
    )
    print("Delegated work returned", report["subtask_returns"]["returned"])
    print("Draft approvals", report["peer_review"]["approvals"])
    print("Clerk's private memory", team.list_memories("clerk")["counts"])
    print("Human acceptances", report["rates"]["accepted"])
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, help="Keep the session and report in a new directory"
    )
    args = parser.parse_args()
    print("Offline rehearsal with scripted agents, requester and votes. No network or model calls.")
    if args.output:
        if args.output.exists():
            parser.error("Choose a new directory to preserve previous runs")
        args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
        rehearse(args.output)
        print("Saved", args.output / "report.md")
    else:
        with TemporaryDirectory() as temp:
            rehearse(Path(temp))
