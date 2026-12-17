"""Cross-check published metrics offline without requesting any private session."""

import json
from datetime import datetime
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[1] / "docs"


def result(stem):
    return json.loads((DOCS / "results" / f"{stem}.json").read_bytes())


def test_paired_results_match_individual_verdicts_and_clocks():
    run = result("mid-paired")
    ledger = json.loads((DOCS / "evidence/paired-midtest-human-verdicts.json").read_bytes())
    pairs = list(zip(run["tasks"], ledger["tasks"], strict=True))
    assert len(pairs) == run["rates"]["denominator"] == 6
    for row, saved in pairs:
        assert row["verdict"] == saved["acceptance"]["verdict"]
        assert row["requests_used"] == saved["requests_used"]
        interval = datetime.fromisoformat(saved["finished_at"]) - datetime.fromisoformat(
            saved["started_at"]
        )
        assert row["wall_seconds"] == pytest.approx(interval.total_seconds(), abs=0.001)
    execution = run["execution_summary"]
    assert sum(t["delivered"] for t in run["tasks"]) == execution["deliveries"]
    assert sum(t["requests_used"] for t in run["tasks"]) == run["aggregate"]["requests_used"]
    assert sum(t["wall_seconds"] for t in run["tasks"]) == pytest.approx(
        execution["delivery_seconds_sum"], abs=1e-5
    )
    returns = run["subtask_returns"]
    assert returns["explicit"] + returns["text"] == returns["returned"]
    assert returns["explicit"] == run["subtask_delivery"]["matched_completions"]
    tools = run["tool_observations"]
    assert tools["unverified"] + tools["matched"] == tools["events"]
    assert tools["false_ok"] == sum(
        tools[k] for k in ("timeouts_as_ok", "nonzero_as_ok", "other_as_ok")
    )


def test_assisted_copy_retains_the_original_denominator_and_deltas():
    original = result("hall-04")
    first, rules, fork = (
        result(k) for k in ("hall-hkgai", "hall-hkgai-rules", "hall-assisted-revision")
    )
    assert first["suite_fingerprint"] == rules["suite_fingerprint"]
    for run in first, rules, fork:
        assert run["source_hashes"] == original["original_sha256"]
        assert run["task"]["source_fingerprint"] == first["task"]["source_fingerprint"]
        assert run["task"]["delivered"] and run["task"]["verdict"] == "unreviewed"
        assert run["http_200_matching_model"] == run["aggregate"]["requests_used"]
        assert all(f["in_latest_review"] for f in run["artifacts"])
        assert run["aggregate"]["usage"]["unknown_calls"] == 0
    assert fork["source_run"] == "hall-hkgai-rules.json"
    root, *rest = fork["stages"]
    assert root["executing_commit"] == rules["tested_commit"]
    assert root["calls_used"] == rules["aggregate"]["requests_used"]
    assert fork["additional_requests"] == sum(t["calls_added"] for t in rest)
    assert fork["additional_tokens"] == sum(t["usage_added"]["total_tokens"] for t in rest)
    assert fork["revision_active_stage_seconds"] == pytest.approx(
        sum(t["seconds_between_events"] for t in rest), abs=1e-6
    )
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        assert root["usage_added"][key] == rules["aggregate"]["usage"][key]
        assert fork["aggregate"]["usage"][key] == sum(t["usage_added"][key] for t in fork["stages"])
    assert [t["pause_reason"] for t in rest] == ["request_budget", "review_budget", None]
    assert (
        rest[-1]["review_initiator"] == "operator" and fork["peer_review"]["operator_rounds"] == 1
    )
    assert rest[-1]["decisions"] == fork["review"]["decisions"]
    assert fork["candidate"]["status"] == "candidate" and not fork["memory_usage"]["with_lessons"]
