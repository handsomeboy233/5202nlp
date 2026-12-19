"""Check the December evaluation index, then optionally verify the private evidence offline.

The public checkout contains digests and measurements. Only the course package
contains the mock conversations, the call logs and the generated programs.
No program in the evidence directory is imported or executed by this script.
"""

import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath

RESULTS = Path(__file__).resolve().parents[1] / "docs/results"
CASES = [f"{n:02}" for n in range(1, 11)]
MODEL = "t2_deepseek-v4-1-flash-1017_fp8_1m"
SUMS = (
    "delivered",
    "calls",
    "verified_responses",
    "tokens",
    "seconds",
    "waiting_seconds",
    "subtasks",
    "returned",
    "accepted_by_parent",
    "human_acceptances",
    "prior_lessons",
    "clarifications",
    "tool_errors",
)


def check(ok, detail):
    if not ok:
        raise ValueError(f"Evaluation mismatch in {detail}")


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def totals(rows):
    return {key: round(sum(r[key] for r in rows), 6) for key in SUMS}


def check_index(group, label):
    rows = group["runs"]
    cases = [row["case"] for row in rows]
    check(group["model"] == MODEL, f"{label} model")
    check(re.fullmatch("[a-f0-9]{40}", group["runner_commit"]), f"{label} revision")
    check(cases and sorted(set(cases)) == cases and set(cases) <= set(CASES), f"{label} cases")
    if label in {"standard", "recheck", "focused"}:
        check(cases == CASES, "ten distinct packages")
    if label == "pilot":
        check(cases == ["01", "03", "04", "09", "10"], "pilot cases")
    check(group["totals"] == totals(rows), f"{label} totals")
    for row in rows:
        case = row["case"]
        check(row["human_acceptances"] == row["prior_lessons"] == 0, f"{case} initial conditions")
        check(row["delivered"] is (row["status"] == "UNREVIEWED"), f"{case} delivery")
        check(len(row["turns"]) == 4 and row["lead"] in row["turns"], f"{case} roles")
        gap = 2 if label == "pilot" and case == "09" else 0
        errors = row.get("gateway_errors", {})
        check(not errors or row["status"] == "FAILED", f"{case} gateway failure")
        check(
            0 <= row["verified_responses"] == row["calls"] - gap - len(errors),
            f"{case} reply count",
        )
        check(
            0 <= row["accepted_by_parent"] <= row["returned"] <= row["subtasks"], f"{case} returns"
        )
        files = row["sha256"]
        needed = {"metrics.json", "calls.jsonl", "dialogue.json", "protocol.json"}
        check(needed.issubset(files), f"{case} records")
        for name, value in files.items():
            path = PurePosixPath(name)
            check(not path.is_absolute() and ".." not in path.parts and str(path) == name, name)
            check(re.fullmatch("[0-9a-f]{64}", value), f"{case} {name} hash")
    return rows


def inventory(root):
    check(root.is_dir() and not root.is_symlink(), root)
    files = {}
    for p in sorted(root.rglob("*")):
        check(not p.is_symlink() and (p.is_dir() or p.is_file()), p)
        if p.is_file():
            files[p.relative_to(root).as_posix()] = digest(p)
    return files


def check_calls(records, row, label, protocol):
    """Count by request ID because parallel completions may arrive out of order."""
    sent, received, errors = {}, {}, {}
    for event in records:
        n = event["id"]
        if event["phase"] == "request":
            check(n not in sent and event["model"] == MODEL and event["requester_exact"], "request")
            if label != "pilot":
                cap = protocol["output_cap"]
                if label == "retry" and n <= protocol["continued_after_calls"]:
                    cap = protocol["earlier_output_cap"]
                check(event["max_tokens"] == cap, "output allowance")
                check(event["thinking"] == protocol["thinking"] == "disabled", "thinking")
            sent[n] = event
        else:
            check(
                event["phase"] == "response"
                and n in sent
                and n not in received
                and str(n) not in errors,
                "response",
            )
            if 400 <= event["http"] < 600:
                check(event["match"] is False and event["total_tokens"] is None, "gateway failure")
                errors[str(n)] = event["http"]
                continue
            check(event["http"] == 200 and event["match"] is True, "gateway model")
            check(
                event["total_tokens"] == event["prompt_tokens"] + event["completion_tokens"],
                "reported token usage",
            )
            received[n] = event
    check(set(sent) == set(range(1, row["calls"] + 1)), "outbound IDs")
    gap = {17, 18} if label == "pilot" and row["case"] == "09" else set()
    check(errors == row.get("gateway_errors", {}), "gateway failures")
    check(sent.keys() - received.keys() - set(map(int, errors)) == gap, "unobserved requests")
    check(len(received) == row["verified_responses"], "verified calls")
    check(sum(e["total_tokens"] for e in received.values()) == row["tokens"], "observed usage")


def check_dialogue(data, row):
    roles, events = data["roles"], data["events"]
    (first,) = [e for e in events if e["type"] == "task_started"]
    check(len(roles) == 4 and set(roles) == set(row["turns"]), "four roles")
    for role, entry in roles.items():
        messages = entry["messages"]
        check(entry["initial_role_prompt"].strip(), f"{role} prompt")
        check(messages[0] == {"role": "user", "content": first["content"]}, f"{role} task")
        count = sum(m["role"] == "assistant" for m in messages)
        check(row["turns"][role] == count, f"{role} responses")
    skipped = sum(e["type"] in {"provider_error", "wave_discarded"} for e in events)
    observed = row["verified_responses"] + len(row.get("gateway_errors", {}))
    check(sum(row["turns"].values()) + skipped == observed, "turn coverage")
    check(sum(e["type"] == "human_reply" for e in events) == row["clarifications"], "replies")
    check(
        any(e["type"] == "finish_task" and e["status"] == "delivered" for e in events)
        == row["delivered"],
        "delivery event",
    )


def counts(path):
    fields = path.read_text(encoding="utf-8").split()
    return {
        "whitespace_fields": len(fields),
        "fields_with_letters_or_digits": sum(bool(re.search("[a-zA-Z0-9]", f)) for f in fields),
    }


def verify_run(root, row, label, revision, hashes):
    case = row["case"]
    check(inventory(root) == row["sha256"], f"{root} file list or contents")
    protocol = read(root / "protocol.json")
    check(protocol["case"] == case and protocol["hashes"] == hashes, f"{case} inputs")
    check(protocol["model"] == MODEL and row["calls"] <= protocol["max_calls"], "call cap")
    check_calls(
        [json.loads(line) for line in (root / "calls.jsonl").read_bytes().splitlines()],
        row,
        label,
        protocol,
    )
    check_dialogue(read(root / "dialogue.json"), row)
    report = read(root / "metrics.json")
    (task,) = report["tasks"]
    check(report["report_code"]["commit"] == revision, f"{case} commit")
    check(report["session_modes"] == {"live": 1, "offline": 0}, f"{case} live mode")
    check(not report["official_quality_benchmark"], f"{case} evaluation scope")
    actual = {
        "calls": task["requests_used"],
        "tokens": report["aggregate"]["usage"]["total_tokens"],
        "seconds": task["wall_seconds"],
        "waiting_seconds": task["human_wait_seconds"] or 0,
        "delivered": task["delivered"],
        "status": task["status"],
        "failure": task["failure"],
        "review": report["peer_review"],
        "prior_lessons": report["memory_usage"]["with_lessons"],
        "human_acceptances": report["rates"]["accepted"],
        "accepted_by_parent": report["subtask_acceptance_rate"]["accepted"],
        "subtasks": report["subtask_returns"]["delegations"],
        "returned": report["subtask_returns"]["returned"],
        "tool_errors": report["tool_observations"]["recorded_errors"],
    }
    for key, observed in actual.items():
        check(row[key] == observed, f"{case} {key}")
    lead = root / "files" / row["lead"]
    check(lead.parent == root / "files" and lead.name not in ("", ".", ".."), "lead folder")
    lengths = {
        p.relative_to(lead).as_posix(): counts(p)
        for p in lead.rglob("*")
        if p.is_file() and p.suffix in {".md", ".txt"}
    }
    check(lengths == row["word_counts"], f"{case} word counts")
    if row["delivered"] and protocol["reviewers"]:
        check(row["review"]["approved_rounds"] > 0, f"{case} approved round")
        for name, rule in protocol["rules"]["1"].items():
            words = lengths[name]["fields_with_letters_or_digits"]
            check(rule.get("min_words", 0) <= words <= rule.get("max_words", 16384), name)


def check_focused(root, row):
    """Check that the new team had the same task and allowance as the second batch."""
    case = row["case"]
    check(row["clarifications"] == 0, f"{case} requester intervention")
    if root is None:
        return
    here = root / "focused" / case
    then = root / "recheck" / case
    protocol, original = (read(p / "protocol.json") for p in (here, then))
    check(protocol.get("focused") is True, f"{case} protocol")
    briefs = protocol["workflow_sha256"]
    check(isinstance(briefs, dict) and set(briefs) == set(row["turns"]), f"{case} role briefs")
    for name, sha in briefs.items():
        check(re.fullmatch("[0-9a-f]{64}", sha), f"{case} brief for {name}")
    # Only the brief signatures and mode flag may differ.
    normalized = {**protocol, "workflow_sha256": original["workflow_sha256"]}
    del normalized["focused"]
    check(normalized == original, f"{case} changed evaluation conditions")
    current, prior = (read(p / "dialogue.json")["roles"] for p in (here, then))
    check(set(current) == set(prior), f"{case} roster")
    for role, entry in current.items():
        earlier = prior[role]
        check(
            entry["initial_role_prompt"] == earlier["initial_role_prompt"]
            and entry["messages"][0] == earlier["messages"][0],
            f"{case} {role} original inputs",
        )


def check_continuation(root, label, row, prior):
    """Operator branches start at the exact recorded stop. Count only the suffix as new."""
    n = row["case"]
    check(not prior["delivered"] and prior["case"] == n, f"{n} recovery source")
    check(row["calls"] > prior["calls"] and row["tokens"] >= prior["tokens"], f"{n} extension")
    if root is None:
        return
    src, dst = root / "recheck" / n, root / label / n
    protocol = read(dst / "protocol.json")
    check(protocol["continued_from"] == f"recheck/{n}", f"{n} branch")
    check(protocol["continued_after_calls"] == prior["calls"], f"{n} earlier calls")
    check(protocol["continued_after_tokens"] == prior["tokens"], f"{n} earlier usage")
    checkpoint = dst / f"at-request-{prior['calls']:02d}.json"
    check(digest(checkpoint) == prior["sha256"]["metrics.json"], f"{n} original metrics")
    if "second_stop" in protocol:
        extra = protocol["second_stop"]
        count = extra["after_calls"]
        check(prior["calls"] < count < row["calls"], f"{n} second stop")
        check(
            extra["earlier_token_stop"] <= extra["used"] < protocol["token_stop"], f"{n} threshold"
        )
        report = read(dst / f"at-request-{count:02d}.json")
        check(report["aggregate"]["requests_used"] == count, f"{n} second call count")
        check(report["aggregate"]["usage"]["total_tokens"] == extra["used"], f"{n} second usage")
        check(not report["tasks"][0]["delivered"], f"{n} already delivered at stop")
    if label == "confirm":
        policy = root / "checks/finish_rules.py"
        check(
            not policy.is_symlink() and digest(policy) == protocol["continuation_policy_sha256"],
            f"{n} handoff policy",
        )
    check(
        (dst / "calls.jsonl").read_bytes().startswith((src / "calls.jsonl").read_bytes()),
        f"{n} prior network observations",
    )
    first, second = read(src / "dialogue.json"), read(dst / "dialogue.json")
    check(first["events"] == second["events"][: len(first["events"])], f"{n} prior event order")
    for who, entry in first["roles"].items():
        later = second["roles"][who]
        check(later["initial_role_prompt"] == entry["initial_role_prompt"], f"{n} role")
        check(
            later["messages"][: len(entry["messages"])] == entry["messages"], f"{n} {who} history"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, help="The evaluation directory in the course ZIP")
    root = parser.parse_args().evidence
    if root is not None:
        check(root.is_dir() and not root.is_symlink(), root)
    data = read(RESULTS / "evaluation.json")
    inputs = read(RESULTS / "evaluation-inputs.json")
    hall = read(RESULTS / "hall-04.json")
    check(sorted(inputs) == CASES and inputs["04"] == hall["original_sha256"], "assigned task")
    check(data["classroom"]["calls"] == hall["classroom"]["requests"], "classroom calls")
    if root is not None:
        expected = {"dialogue.json": data["classroom"]["dialogue_sha256"]}
        check(inventory(root / "classroom-04") == expected, "classroom conversation")
    groups = {"standard": data, "pilot": data["pilot"], **data.get("followups", {})}
    for label, group in groups.items():
        check(
            label in {"standard", "pilot", "recheck", "confirm", "repair", "retry", "focused"},
            "batch",
        )
        rows = check_index(group, label)
        if root is not None:
            folder = root if label == "standard" else root / label
            check(not folder.is_symlink(), folder)
            for row in rows:
                case = row["case"]
                verify_run(folder / case, row, label, group["runner_commit"], inputs[case])
        if label == "focused":
            for row in rows:
                check_focused(root, row)
        total = totals(rows)
        if label in {"repair", "confirm", "retry"}:
            baseline = {r["case"]: r for r in groups["recheck"]["runs"]}
            for row in rows:
                check_continuation(root, label, row, baseline[row["case"]])
            added = sum(r["calls"] - baseline[r["case"]]["calls"] for r in rows)
            usage = sum(r["tokens"] - baseline[r["case"]]["tokens"] for r in rows)
            print(
                f"{label}  {total['delivered']}/{len(rows)} resumed tasks delivered, "
                f"{added} extra calls, {usage:,} extra known tokens"
            )
            continue
        print(
            f"{label}  {total['delivered']}/{len(rows)} delivered, "
            f"{total['verified_responses']}/{total['calls']} matched responses, "
            f"{total['tokens']:,} known tokens"
        )
    print("Metadata only" if root is None else "Evidence matched, including classroom 04")
    print("Delivery alone gives no human verdict.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, OSError, KeyError, IndexError) as error:
        raise SystemExit(str(error)) from None
