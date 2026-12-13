"""Compare exact lesson retrieval before and after real local workspace errors.

No model is invoked. All records and reviews are synthetic fixtures.
"""

import json

from test_audit_regression import batch, call, make
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents.memory_transfer import reuse_validated_memory
from nlp_agents.team import TeamRuntime

# tool, arguments, expected code, target lesson (other rows are distractors)
CASES = [
    ("read_text", {"path": "absent.md"}, "not_found", "List available notes first."),
    ("read_text", {"path": "data.csv"}, "invalid_suffix", "Choose a plain text extension."),
    ("update_text", {"path": "new.md", "content": "ok"}, "not_found", "Create new notes first."),
    ("read_python", {"path": "absent.py"}, "not_found", "Locate the source file first."),
    ("write_python", {"path": "code.py", "content": "x=1"}, "already_exists", "Read the digest."),
    (
        "write_python",
        {"path": "code.py", "content": "x=1", "expected_sha256": "0" * 64},
        "hash_mismatch",
        "Review the new contents before retrying.",
    ),
]
CONTROLS = [
    ("read_text", {"path": "ready.md"}),
    ("read_python", {"path": "code.py"}),
    ("update_text", {"path": "ready.md", "content": "updated"}),
]


def test_retrieval_after_tool_error(source):
    origin = make(source, path="origin/session.json")
    store = origin.memory_store("lead")
    for tool, args, code, note in CASES:
        record = store.add_candidate(
            source_task_id="1",
            lesson=note,
            keywords=[f"{tool} {code}"],
            evidence=["Synthetic diagnostic case"],
        )
        store.validate(record["id"], "Synthetic fixture review")
    arm_counts = {"without_import": 0, "reviewed": 0, "revoked": 0}
    false_hits = 0
    for arm in arm_counts:
        trials = CASES + [(tool, args, None, None) for tool, args in CONTROLS]
        for i, (tool, args, code, expected) in enumerate(trials):
            run = make(
                source,
                path=f"{arm}/{i}/session.json",
                scripts={"lead": [batch(call(tool, **args))]},
            )
            if arm != "without_import":
                assert reuse_validated_memory(origin, run, "lead")["lead"] == len(CASES)
            if arm == "revoked":
                for item in run.memory_store("lead").records():
                    run.revoke_memory("lead", item["id"], "withdrawn fixture")
            workspace = run.workspaces["lead"]
            workspace.write_text("ready.md", "existing")
            workspace.write_python("code.py", "x=0")
            run.start_task("1")
            assert run.step()["status"] == "continue"
            run = TeamRuntime.load(run.session_path)
            receipt = json.loads(run.state["agents"]["lead"]["messages"][-1]["content"])
            assert receipt.get("code") == code
            assert ("error" in receipt) == (code is not None)
            active = run.state["active_item"]
            context = run._experience_context("lead", "1", active)
            matches = [row[3] for row in CASES if row[3] in context]
            if expected and matches == [expected]:
                arm_counts[arm] += 1
            if matches and (arm != "reviewed" or matches != [expected]):
                false_hits += 1
            assert not run._experience_context("checker", "1", active)
            assert not run._experience_context("lead", "2", active)
    print(
        json.dumps(
            {
                "target_only_hits": arm_counts,
                "errors_per_arm": len(CASES),
                "success_controls_per_arm": len(CONTROLS),
                "unexpected_hits": false_hits,
            }
        )
    )
    assert false_hits == 0
    assert arm_counts == {"without_import": 0, "reviewed": len(CASES), "revoked": 0}
