"""Check independent evidence verification with small synthetic records."""

import runpy
from pathlib import Path

import pytest

CHECK = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "experiments/verify_evaluation.py")
)


def request(n):
    return {
        "id": n,
        "phase": "request",
        "requester_exact": True,
        "model": CHECK["MODEL"],
        "max_tokens": 512,
        "thinking": "disabled",
    }


def response(n):
    return {
        "id": n,
        "phase": "response",
        "http": 200,
        "match": True,
        "prompt_tokens": 2,
        "completion_tokens": 5,
        "total_tokens": 7,
    }


@pytest.mark.parametrize("change", ["none", "model", "usage", "duplicate", "missing", "prompt"])
def test_concurrent_replies_are_paired_by_id(change):
    row = {"case": "01", "calls": 2, "verified_responses": 2, "tokens": 14}
    protocol = {"output_cap": 512, "thinking": "disabled"}
    records = [request(1), request(2), response(2), response(1)]
    if change == "none":
        CHECK["check_calls"](records, row, "standard", protocol)
        return
    if change == "model":
        records[2]["match"] = False
    if change == "usage":
        records[2]["total_tokens"] += 1
    if change == "duplicate":
        records.append(response(2))
    if change == "missing":
        records.pop()
    if change == "prompt":
        records[0]["requester_exact"] = False
    with pytest.raises(ValueError):
        CHECK["check_calls"](records, row, "standard", protocol)


def test_unobserved_requests_are_specific_to_one_interrupted_pilot():
    row = {"case": "09", "calls": 18, "verified_responses": 16, "tokens": 112}
    protocol = {"output_cap": 512, "thinking": "disabled"}
    records = [request(i) for i in range(1, 19)] + [response(i) for i in range(1, 17)]
    CHECK["check_calls"](records, row, "pilot", protocol)
    with pytest.raises(ValueError, match="unobserved"):
        CHECK["check_calls"](records, row, "standard", protocol)
    records[-1] = response(18)
    with pytest.raises(ValueError, match="unobserved"):
        CHECK["check_calls"](records, row, "pilot", protocol)


def test_english_counts_include_numbers_and_exclude_table_dividers(tmp_path):
    file = tmp_path / "piece.md"
    file.write_text("# Title\n| 25% | 7 | 📎\n", encoding="utf-8")
    assert CHECK["counts"](file) == {"whitespace_fields": 8, "fields_with_letters_or_digits": 3}


def test_archive_rejects_link_and_detects_modified_file(tmp_path):
    folder = tmp_path / "evidence"
    folder.mkdir()
    p = folder / "a.txt"
    p.write_bytes(b"initial")
    files = CHECK["inventory"](folder)
    p.write_bytes(b"replaced")
    assert CHECK["inventory"](folder) != files
    (folder / "alias.txt").symlink_to(p)
    with pytest.raises(ValueError, match="alias.txt"):
        CHECK["inventory"](folder)


def test_http_error_is_logged_with_no_completion_or_assumed_token_usage():
    protocol = {"output_cap": 512, "thinking": "disabled"}
    row = {"case": "02", "calls": 2, "verified_responses": 1, "tokens": 7}
    error = {"id": 1, "phase": "response", "http": 500, "match": False, "total_tokens": None}
    records = [request(1), request(2), error, response(2)]
    with pytest.raises(ValueError, match="gateway failures"):
        CHECK["check_calls"](records, row, "standard", protocol)
    row["gateway_errors"] = {"1": 500}
    CHECK["check_calls"](records, row, "standard", protocol)
    error["total_tokens"] = 0
    with pytest.raises(ValueError, match="gateway failure"):
        CHECK["check_calls"](records, row, "standard", protocol)


def test_retry_only_increases_output_space_after_failure():
    row = {"case": "03", "calls": 2, "verified_responses": 2, "tokens": 14}
    protocol = {
        "output_cap": 8192,
        "earlier_output_cap": 6144,
        "continued_after_calls": 1,
        "thinking": "disabled",
    }
    records = [
        {**request(1), "max_tokens": 6144},
        response(1),
        {**request(2), "max_tokens": 8192},
        response(2),
    ]
    CHECK["check_calls"](records, row, "retry", protocol)
    records[0]["max_tokens"] = 8192
    with pytest.raises(ValueError, match="output allowance"):
        CHECK["check_calls"](records, row, "retry", protocol)


@pytest.mark.parametrize("change", ["none", "metrics", "calls", "event", "role", "message"])
def test_continuation_keeps_the_original_stop_intact(tmp_path, change):
    import json

    src = tmp_path / "recheck/01"
    dst = tmp_path / "repair/01"
    src.mkdir(parents=True)
    dst.mkdir(parents=True)
    baseline = b'{"status":"RUNNING"}'
    (src / "metrics.json").write_bytes(baseline)
    (dst / "at-request-01.json").write_bytes(b"{}" if change == "metrics" else baseline)
    (src / "calls.jsonl").write_bytes(b'{"id":1}\n')
    (dst / "calls.jsonl").write_bytes((b"" if change == "calls" else b'{"id":1}\n') + b'{"id":2}\n')
    protocol = {
        "continued_from": "recheck/01",
        "continued_after_calls": 1,
        "continued_after_tokens": 7,
    }
    (dst / "protocol.json").write_text(json.dumps(protocol), encoding="utf-8")
    lead = {"initial_role_prompt": "Lead", "messages": ["Task"]}
    history = {"events": ["queued"], "roles": {"lead": lead}}
    (src / "dialogue.json").write_text(json.dumps(history), encoding="utf-8")
    history["events"].append("resume")
    lead["messages"].append("reply")
    if change == "event":
        history["events"][0] = "dropped"
    if change == "role":
        lead["initial_role_prompt"] = "Reviewer"
    if change == "message":
        lead["messages"][0] = "New task"
    (dst / "dialogue.json").write_text(json.dumps(history), encoding="utf-8")
    prior = {
        "case": "01",
        "calls": 1,
        "tokens": 7,
        "delivered": False,
        "sha256": CHECK["inventory"](src),
    }
    later = {"case": "01", "calls": 2, "tokens": 14}
    if change == "none":
        CHECK["check_continuation"](tmp_path, "repair", later, prior)
        return
    with pytest.raises(ValueError):
        CHECK["check_continuation"](tmp_path, "repair", later, prior)


@pytest.mark.parametrize("change", ["none", "prompt", "question", "limit", "brief", "operator"])
def test_focused_comparison_requires_matching_requests_and_allowances(change, tmp_path):
    import json

    row = {"case": "04", "clarifications": int(change == "operator"), "turns": {"lead": 1}}
    for label in ("focused", "recheck"):
        folder = tmp_path / label / "04"
        folder.mkdir(parents=True)
        newer = label == "focused"
        protocol = {
            "max_calls": 40 if newer and change == "limit" else 28,
            "workflow_sha256": "9" * 64,
        }
        if newer:
            protocol.update(
                focused=True, workflow_sha256={"lead": "bad" if change == "brief" else "8" * 64}
            )
        entry = {
            "initial_role_prompt": "changed" if newer and change == "prompt" else "Role",
            "messages": ["changed" if newer and change == "question" else "Task", label],
        }
        (folder / "protocol.json").write_text(json.dumps(protocol))
        (folder / "dialogue.json").write_text(json.dumps({"roles": {"lead": entry}}))
    if change == "none":
        CHECK["check_focused"](tmp_path, row)
        return
    with pytest.raises(ValueError):
        CHECK["check_focused"](tmp_path, row)
