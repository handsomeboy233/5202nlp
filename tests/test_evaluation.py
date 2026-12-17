import json
import os
from pathlib import Path

import pytest

from nlp_agents import evaluation
from nlp_agents.providers import ProviderError
from nlp_agents.scenario import load_scenario
from nlp_agents.team import ScriptedTeamProvider, TeamRuntime


class FakeSandbox:
    image = "fake:latest"

    def __init__(self, workspace):
        self.workspace = workspace

    def run(self, code):
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False}


class Factory:
    def __init__(self, scripts):
        self.scripts = scripts

    def __call__(self, agent_id, state, budget):
        return ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)


class FailingProvider:
    def __init__(self, message="sanitized transport failure"):
        self.message = message

    def respond(self, messages, tools):
        raise ProviderError(self.message)


class FailingFactory:
    def __init__(self, message="sanitized transport failure"):
        self.provider = FailingProvider(message)

    def __call__(self, agent_id, state, budget):
        return self.provider


def call(call_id, name, **arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def assistant(content=None, calls=None):
    payload = {"role": "assistant", "content": content}
    if calls:
        payload["tool_calls"] = calls
    return payload


def finish(task_id):
    return assistant(calls=[call(f"finish-{task_id}", "finish_task", summary=f"Task {task_id}.")])


def make_runtime(
    tmp_path,
    scenario_root,
    scenario_id,
    *,
    name="session.json",
    scripts=None,
    failing=None,
    max_requests=12,
):
    scenario = load_scenario(scenario_root, scenario_id)
    first = scenario.roles[0].agent_id
    if failing is not None:
        factory = FailingFactory(failing)
    else:
        default = {first: [finish("1"), finish("2")]}
        factory = Factory(scripts if scripts is not None else default)
    return TeamRuntime.create(
        tmp_path / "runs" / name,
        scenario_root,
        scenario_id,
        provider_name="scripted",
        provider_factory=factory,
        sandbox_factory=FakeSandbox,
        max_requests=max_requests,
    )


def _write_usage(path, *, prompt, completion, total, unknown_calls=0):
    state = json.loads(path.read_text(encoding="utf-8"))
    state["budget"]["usage"] = {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "unknown_calls": unknown_calls,
    }
    path.write_text(json.dumps(state), encoding="utf-8")


def _event(event_id, event_type, sender, recipients, task_id="1", **extra):
    return {
        "event_id": event_id,
        "timestamp": "2026-01-01T00:00:00+00:00",
        "task_id": task_id,
        "type": event_type,
        "sender": sender,
        "recipients": recipients,
        "status": "completed",
        **extra,
    }


def test_report_without_sessions_marks_all_six_not_run(scenario_root):
    report = evaluation.evaluate(scenario_root, [])

    assert report["rates"]["accepted"] == 0
    assert report["rates"]["denominator"] == 6
    assert report["rates"]["evaluated_denominator"] == 0
    assert report["execution_summary"]["delivery_rate"] == 0
    assert report["counts"]["NOT_RUN"] == 6
    assert all(item["status"] == "NOT_RUN" for item in report["tasks"])
    text = evaluation.render_markdown(report)
    assert "0 / 6" in text
    assert text.count("| **NOT_RUN** |") == 6
    assert "not an official quality benchmark" in text
    assert "unavailable" in text


def test_report_mixed_accepted_rejected_unreviewed_failure_and_missing(tmp_path, scenario_root):
    first = make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering", name="s1.json")
    first.start_task("1")
    assert first.step()["status"] == "delivered"
    first.accept_task("1", "Human inspected the delivered task 1 artifact.")
    first.start_task("2")
    assert first.step()["status"] == "delivered"
    first.reject_task("2", "The required task 2 output was missing.")

    second = make_runtime(tmp_path, scenario_root, "scenario_2_newsroom", name="s2.json")
    second.start_task("1")
    assert second.step()["status"] == "delivered"

    third = make_runtime(
        tmp_path,
        scenario_root,
        "scenario_3_securities_fund",
        name="s3.json",
        failing="sanitized transport failure",
    )
    third.start_task("1")
    assert third.step()["status"] == "failed"

    report = evaluation.evaluate(
        scenario_root,
        [
            tmp_path / "runs" / "s1.json",
            tmp_path / "runs" / "s2.json",
            tmp_path / "runs" / "s3.json",
        ],
    )

    assert report["counts"] == {
        "ACCEPTED": 1,
        "REJECTED": 1,
        "UNREVIEWED": 1,
        "FAILED": 1,
        "TIMEOUT": 0,
        "BUDGET_EXHAUSTED": 0,
        "WAITING_HUMAN": 0,
        "RUNNING": 0,
        "NOT_RUN": 2,
    }
    assert report["rates"]["accepted"] == 1
    assert report["rates"]["denominator"] == 6
    assert report["rates"]["evaluated_denominator"] == 4
    assert report["rates"]["evaluated_only"] == 0.25
    assert evaluation._summary_metrics(report)["execution_summary"]["delivery_rate"] == 0.5
    markdown = evaluation.render_markdown(report)
    assert "Automatic task delivery across all declared tasks is **3 / 6** (50.0%)" in markdown
    assert "Human acceptance across all declared tasks is **1 / 6** (16.7%)" in markdown
    statuses = {(item["scenario_id"], item["task_id"]): item["status"] for item in report["tasks"]}
    assert statuses[("scenario_1_software_engineering", "1")] == "ACCEPTED"
    assert statuses[("scenario_1_software_engineering", "2")] == "REJECTED"
    assert statuses[("scenario_2_newsroom", "1")] == "UNREVIEWED"
    assert statuses[("scenario_2_newsroom", "2")] == "NOT_RUN"
    assert statuses[("scenario_3_securities_fund", "1")] == "FAILED"
    assert statuses[("scenario_3_securities_fund", "2")] == "NOT_RUN"
    failed = next(item for item in report["tasks"] if item["status"] == "FAILED")
    assert failed["failure"]["type"] == "ProviderError"


def test_same_session_two_tasks_preserved_and_metrics_not_double_counted(tmp_path, scenario_root):
    scenario = load_scenario(scenario_root, "scenario_1_software_engineering")
    first = scenario.roles[0].agent_id
    scripts = {
        first: [
            assistant(calls=[call("h1", "ask_human", question="Is this format acceptable?")]),
            finish("1"),
            finish("2"),
        ]
    }
    runtime = make_runtime(
        tmp_path, scenario_root, "scenario_1_software_engineering", scripts=scripts
    )
    runtime.start_task("1")
    assert runtime.step()["status"] == "waiting_human"
    runtime.reply("human-0001", "Yes, acceptable.")
    assert runtime.step()["status"] == "delivered"
    runtime.accept_task("1", "Human | evidence with <script>alert(1)</script> and `ticks`.")
    runtime.start_task("2")
    assert runtime.step()["status"] == "delivered"

    report = evaluation.evaluate(scenario_root, [tmp_path / "runs" / "session.json"])
    session = report["scenarios"][0]["session"]
    assert [
        item["task_id"] for item in report["tasks"] if item["scenario_id"] == scenario.scenario_id
    ] == [
        "1",
        "2",
    ]
    assert all(
        item["session_path"] == session["path"]
        for item in report["tasks"]
        if item["scenario_id"] == scenario.scenario_id
    )
    assert session["scenario_fingerprint"] == session["session_scenario_fingerprint"]
    assert report["aggregate"]["requests_used"] == runtime.state["budget"]["requests_used"]
    assert report["aggregate"]["human_wait_seconds"] == session["human_wait_seconds"]
    assert report["usage"]["total_tokens"] is None
    assert report["usage"]["prompt_tokens"] is None

    text = evaluation.render_markdown(report)
    assert "Human \\| evidence with &lt;script&gt;" in text
    assert "<script>alert(1)</script>" not in text
    assert "`ticks`" not in text
    assert text.count("**ACCEPTED**") >= 1
    assert "1 / 2" in text
    assert "unknown" in text


def test_usage_sums_known_fields_once_for_two_two_task_sessions(tmp_path, scenario_root):
    first = make_runtime(
        tmp_path, scenario_root, "scenario_1_software_engineering", name="usage1.json"
    )
    second = make_runtime(tmp_path, scenario_root, "scenario_2_newsroom", name="usage2.json")
    for runtime in (first, second):
        for task_id in ("1", "2"):
            runtime.start_task(task_id)
            assert runtime.step()["status"] == "delivered"
    first_path = tmp_path / "runs" / "usage1.json"
    second_path = tmp_path / "runs" / "usage2.json"
    _write_usage(first_path, prompt=10, completion=5, total=15, unknown_calls=2)
    _write_usage(second_path, prompt=7, completion=3, total=10, unknown_calls=1)

    report = evaluation.evaluate(scenario_root, [first_path, second_path])

    assert report["aggregate"]["sessions"] == 2
    assert report["usage"] == {
        "prompt_tokens": 17,
        "completion_tokens": 8,
        "total_tokens": 25,
        "unknown_calls": 3,
    }


def test_usage_missing_field_propagates_without_imputing_zero(tmp_path, scenario_root):
    first = make_runtime(
        tmp_path, scenario_root, "scenario_1_software_engineering", name="usage1.json"
    )
    second = make_runtime(tmp_path, scenario_root, "scenario_2_newsroom", name="usage2.json")
    first.start_task("1")
    assert first.step()["status"] == "delivered"
    second.start_task("1")
    assert second.step()["status"] == "delivered"
    first_path = tmp_path / "runs" / "usage1.json"
    second_path = tmp_path / "runs" / "usage2.json"
    _write_usage(first_path, prompt=11, completion=None, total=11, unknown_calls=1)
    _write_usage(second_path, prompt=4, completion=6, total=10, unknown_calls=2)

    report = evaluation.evaluate(scenario_root, [first_path, second_path])

    assert report["usage"]["prompt_tokens"] == 15
    assert report["usage"]["completion_tokens"] is None
    assert report["usage"]["total_tokens"] == 21
    assert report["usage"]["unknown_calls"] == 3
    assert "completion=unknown" in evaluation.render_markdown(report)


def test_usage_and_subtask_delivery_without_sessions_stay_unknown(scenario_root):
    report = evaluation.evaluate(scenario_root, [])

    assert report["aggregate"]["sessions"] == 0
    assert report["usage"] == {
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
        "unknown_calls": 0,
    }
    assert report["subtask_delivery"]["delegations"] == 0
    assert report["subtask_delivery"]["matched_completions"] == 0
    assert report["subtask_delivery"]["rate"] is None
    assert report["subtask_delivery"]["status"] == "unavailable"
    assert report["subtask_acceptance_rate"]["status"] == "unavailable"


def test_subtask_delivery_proxy_handles_nested_repeated_partial_orphan_and_dedup(
    tmp_path, scenario_root
):
    runtime = make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering")
    runtime.start_task("1")
    session = tmp_path / "runs" / "session.json"
    state = json.loads(session.read_text(encoding="utf-8"))
    marker = "PRIVATE_SUBTASK_MARKER"
    events = [
        _event("d1", "delegation", "lead", ["dev"], content=marker),
        _event("d2", "delegation", "dev", ["qa"], content=marker),
        _event(
            "c1", "subtask_completed", "qa", ["dev"], parent="dev", root_task_id="1", summary=marker
        ),
        _event(
            "c2",
            "subtask_completed",
            "dev",
            ["lead"],
            parent="lead",
            root_task_id="1",
            summary=marker,
        ),
        _event(
            "continue",
            "parent_continuation",
            "qa",
            ["dev"],
            parent="dev",
            root_task_id="1",
        ),
        _event("d3", "delegation", "lead", ["dev"], content=marker),
        _event(
            "c3",
            "subtask_completed",
            "dev",
            ["lead"],
            parent="lead",
            root_task_id="1",
            summary=marker,
        ),
        _event("d4", "delegation", "lead", ["qa"], content=marker),
        _event("c4", "subtask_completed", "release", ["lead"], parent="lead", root_task_id="1"),
        _event(
            "c2",
            "subtask_completed",
            "dev",
            ["lead"],
            parent="lead",
            root_task_id="1",
            summary=marker,
        ),
        _event("d3", "delegation", "lead", ["dev"], content=marker),
        _event(
            "c3-again",
            "subtask_completed",
            "dev",
            ["lead"],
            parent="lead",
            root_task_id="1",
        ),
        _event("root-finish", "finish_task", "lead", ["human"]),
    ]
    state["event_log"] = events
    state["counters"]["events"] = len(events)
    session.write_text(json.dumps(state), encoding="utf-8")

    report = evaluation.evaluate(scenario_root, [session])

    delivery = report["subtask_delivery"]
    assert delivery["metric"] == "automatic_subtask_delivery_proxy"
    assert delivery["delegations"] == 4
    assert delivery["matched_completions"] == 3
    assert delivery["unmatched_delegations"] == 1
    assert delivery["ignored_completions"] == 2
    assert delivery["duplicate_events_ignored"] == 2
    assert delivery["rate"] == 0.75
    assert delivery["verification"] == "event_log_only"
    assert report["subtask_acceptance_rate"]["status"] == "unavailable"
    text = evaluation.render_markdown(report)
    assert "3 / 4" in text
    assert "not human-verified success" in text
    assert marker not in text


def test_subtask_delivery_does_not_match_across_sessions(tmp_path, scenario_root):
    first = make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering", name="a.json")
    second = make_runtime(tmp_path, scenario_root, "scenario_2_newsroom", name="b.json")
    first.start_task("1")
    second.start_task("1")
    first_path = tmp_path / "runs" / "a.json"
    second_path = tmp_path / "runs" / "b.json"
    marker = "PRIVATE_CROSS_SESSION_MARKER"
    session_events = (
        (
            first_path,
            [_event("delegation-a", "delegation", "lead", ["dev"], content=marker)],
        ),
        (
            second_path,
            [
                _event(
                    "completion-b",
                    "subtask_completed",
                    "dev",
                    ["lead"],
                    parent="lead",
                    root_task_id="1",
                    summary=marker,
                )
            ],
        ),
    )
    for path, events in session_events:
        state = json.loads(path.read_text(encoding="utf-8"))
        state["event_log"] = events
        state["counters"]["events"] = len(events)
        path.write_text(json.dumps(state), encoding="utf-8")

    report = evaluation.evaluate(scenario_root, [first_path, second_path])

    delivery = report["subtask_delivery"]
    assert delivery["delegations"] == 1
    assert delivery["matched_completions"] == 0
    assert delivery["unmatched_delegations"] == 1
    assert delivery["ignored_completions"] == 1
    assert delivery["rate"] == 0.0
    text = evaluation.render_markdown(report)
    assert "0 / 1" in text
    assert marker not in text


def test_report_rejects_duplicate_unknown_and_source_mismatch(tmp_path, scenario_root):
    make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering")
    session = tmp_path / "runs" / "session.json"
    with pytest.raises(evaluation.EvaluationError) as duplicate:
        evaluation.evaluate(scenario_root, [session, session])
    assert duplicate.value.code == "duplicate_scenario"

    original = json.loads(session.read_text(encoding="utf-8"))
    mismatch_state = json.loads(json.dumps(original))
    mismatch_state["scenario"]["tasks"][0]["text"] = "different external task text"
    mismatch = tmp_path / "runs" / "mismatch.json"
    mismatch.write_text(json.dumps(mismatch_state), encoding="utf-8")
    with pytest.raises(evaluation.EvaluationError) as mismatch_error:
        evaluation.evaluate(scenario_root, [mismatch])
    assert mismatch_error.value.code == "scenario_mismatch"

    unknown_state = json.loads(json.dumps(original))
    unknown_state["scenario"]["scenario_id"] = "scenario_9_missing"
    unknown = tmp_path / "runs" / "unknown.json"
    unknown.write_text(json.dumps(unknown_state), encoding="utf-8")
    with pytest.raises(evaluation.EvaluationError) as unknown_error:
        evaluation.evaluate(scenario_root, [unknown])
    assert unknown_error.value.code == "unknown_scenario"


def test_source_fingerprints_are_stable_and_task_specific(scenario_root):
    first = evaluation.evaluate(scenario_root, [])
    second = evaluation.evaluate(scenario_root, [])
    fingerprints = [item["source_fingerprint"] for item in first["tasks"]]
    assert len(set(fingerprints)) == 6
    assert all(len(value) == 64 for value in fingerprints)
    assert fingerprints == [item["source_fingerprint"] for item in second["tasks"]]
    assert (
        first["scenarios"][0]["source_fingerprint"] == second["scenarios"][0]["source_fingerprint"]
    )


def test_report_cli_writes_markdown_without_any_session(tmp_path, scenario_root, capsys):
    output = tmp_path / "report.md"
    assert (
        evaluation.main(
            ["--scenario-dir", str(scenario_root), "--session", str(tmp_path / "missing.json")]
        )
        == 1
    )
    assert json.loads(capsys.readouterr().err)["code"] == "session_missing"

    assert evaluation.main(["--scenario-dir", str(scenario_root), "--output", str(output)]) == 0
    assert capsys.readouterr().out == ""
    text = output.read_text(encoding="utf-8")
    assert "Mid-test Six-Task Report" in text
    assert "0 / 6" in text
    assert text.count("| **NOT_RUN** |") == 6


def test_report_smoke_against_actual_external_midtest_without_sessions():
    configured = os.environ.get("NLP_MIDTEST_DIR")
    external = (
        Path(configured).expanduser()
        if configured
        else Path(__file__).resolve().parents[2] / "course-project-materials" / "mid-test"
    )
    if not external.is_dir():
        if configured:
            pytest.fail("NLP_MIDTEST_DIR must point to the unpacked mid-test suite")
        pytest.skip("external mid-test directory is not available")
    report = evaluation.evaluate(external, [])
    assert report["counts"]["NOT_RUN"] == 6
    assert report["rates"]["accepted"] == 0
    text = evaluation.render_markdown(report)
    assert "0 / 6" in text
    assert "**NOT_RUN**" in text


def test_report_classifies_timeout_and_budget_exhausted(tmp_path, scenario_root):
    timeout_runtime = make_runtime(
        tmp_path,
        scenario_root,
        "scenario_1_software_engineering",
        name="timeout.json",
        failing="provider timeout while waiting",
    )
    timeout_runtime.start_task("1")
    assert timeout_runtime.step()["status"] == "failed"
    timeout_report = evaluation.evaluate(scenario_root, [tmp_path / "runs" / "timeout.json"])
    timeout_task = next(
        item
        for item in timeout_report["tasks"]
        if item["scenario_id"] == "scenario_1_software_engineering"
    )
    assert timeout_task["status"] == "TIMEOUT"
    assert timeout_report["counts"]["TIMEOUT"] == 1

    budget_runtime = make_runtime(
        tmp_path,
        scenario_root,
        "scenario_1_software_engineering",
        name="budget.json",
        failing="sanitized failure",
        max_requests=1,
    )
    budget_runtime.start_task("1")
    assert budget_runtime.step()["status"] == "budget_exhausted"
    budget_report = evaluation.evaluate(scenario_root, [tmp_path / "runs" / "budget.json"])
    budget_task = next(
        item
        for item in budget_report["tasks"]
        if item["scenario_id"] == "scenario_1_software_engineering"
    )
    assert budget_task["status"] == "BUDGET_EXHAUSTED"
    assert budget_report["counts"]["BUDGET_EXHAUSTED"] == 1


def test_report_marks_waiting_human_as_ongoing_without_terminal_time(tmp_path, scenario_root):
    scenario = load_scenario(scenario_root, "scenario_1_software_engineering")
    first = scenario.roles[0].agent_id
    scripts = {first: [assistant(calls=[call("h1", "ask_human", question="Need a decision.")])]}
    runtime = make_runtime(
        tmp_path, scenario_root, "scenario_1_software_engineering", scripts=scripts
    )
    runtime.start_task("1")
    assert runtime.step()["status"] == "waiting_human"

    report = evaluation.evaluate(scenario_root, [tmp_path / "runs" / "session.json"])
    task = next(
        item for item in report["tasks"] if item["scenario_id"] == "scenario_1_software_engineering"
    )
    assert task["status"] == "WAITING_HUMAN"
    assert task["ongoing"] is True
    assert task["terminal_at"] is None
    assert task["wall_seconds"] is not None
    assert task["human_wait_ongoing_seconds"] is not None
    assert report["aggregate"]["ongoing_human_wait_seconds"] >= 0
    assert "ongoing" in evaluation.render_markdown(report)


def write_manifest(root, payload):
    (root / "evaluation_suite.json").write_text(json.dumps(payload), encoding="utf-8")


def test_manifest_variable_suite_uses_declared_denominator_and_title(tmp_path, scenario_root):
    second_dir = scenario_root / "scenario_2_newsroom 2"
    (second_dir / "04_task_3.md").write_text(
        "# Scenario 2, Task 3: Synthetic third task\n\n"
        "```text\nSynthetic task 3 for scenario_2_newsroom.\n```\n",
        encoding="utf-8",
    )
    write_manifest(
        scenario_root,
        {
            "name": "Final Evaluation",
            "scenarios": {
                "scenario_1_software_engineering": ["02_task_1.md"],
                "scenario_2_newsroom": [
                    "02_task_1.md",
                    "03_task_2.md",
                    "04_task_3.md",
                ],
            },
        },
    )

    first = make_runtime(
        tmp_path, scenario_root, "scenario_1_software_engineering", name="suite1.json"
    )
    first.start_task("1")
    assert first.step()["status"] == "delivered"
    first.accept_task("1", "Accepted the only declared task.")
    first_path = tmp_path / "runs" / "suite1.json"

    missing_report = evaluation.evaluate(scenario_root, [first_path])
    assert missing_report["title"] == "Final Evaluation Report"
    assert missing_report["suite_name"] == "Final Evaluation"
    assert missing_report["rates"]["accepted"] == 1
    assert missing_report["rates"]["denominator"] == 4
    assert missing_report["execution_summary"]["delivery_rate"] == 0.25
    assert missing_report["rates"]["evaluated_denominator"] == 1
    assert missing_report["counts"]["NOT_RUN"] == 3
    assert [task["task_id"] for task in missing_report["tasks"]] == ["1", "1", "2", "3"]
    missing_text = evaluation.render_markdown(missing_report)
    assert "# Final Evaluation Report" in missing_text
    assert "1 / 4" in missing_text
    assert missing_text.count("| **NOT_RUN** |") == 3

    second = make_runtime(tmp_path, scenario_root, "scenario_2_newsroom", name="suite2.json")
    second.start_task("1")
    assert second.step()["status"] == "delivered"
    second_path = tmp_path / "runs" / "suite2.json"

    report = evaluation.evaluate(scenario_root, [first_path, second_path])
    assert report["rates"]["denominator"] == 4
    assert report["counts"]["ACCEPTED"] == 1
    assert report["counts"]["UNREVIEWED"] == 1
    assert report["counts"]["NOT_RUN"] == 2
    statuses = {(item["scenario_id"], item["task_id"]): item["status"] for item in report["tasks"]}
    assert statuses[("scenario_2_newsroom", "1")] == "UNREVIEWED"
    assert statuses[("scenario_2_newsroom", "2")] == "NOT_RUN"
    assert statuses[("scenario_2_newsroom", "3")] == "NOT_RUN"


def test_manifest_preserves_source_fingerprint_rejection(tmp_path, scenario_root):
    runtime = make_runtime(
        tmp_path, scenario_root, "scenario_1_software_engineering", name="before.json"
    )
    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"
    session = tmp_path / "runs" / "before.json"

    write_manifest(
        scenario_root,
        {
            "name": "Final Evaluation",
            "scenarios": {"scenario_1_software_engineering": ["02_task_1.md"]},
        },
    )
    with pytest.raises(evaluation.EvaluationError) as mismatch:
        evaluation.evaluate(scenario_root, [session])
    assert mismatch.value.code == "scenario_mismatch"


def test_empty_suite_inventory_is_rejected(scenario_root):
    write_manifest(scenario_root, {"name": "Empty", "scenarios": {}})
    with pytest.raises(evaluation.EvaluationError) as empty:
        evaluation.evaluate(scenario_root, [])
    assert empty.value.code == "empty_inventory"


def test_subtask_acceptance_summary_is_surfaced_with_two_denominators(tmp_path, scenario_root):
    runtime = make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering")
    runtime.start_task("1")
    session = tmp_path / "runs" / "session.json"
    state = json.loads(session.read_text(encoding="utf-8"))
    events = [
        _event("d1", "delegation", "lead", ["dev"], content="PRIVATE_ASSIGNMENT"),
        _event("c1", "subtask_completed", "dev", ["lead"], parent="lead", root_task_id="1"),
        _event(
            "r1",
            "subtask_reviewed",
            "human",
            ["lead"],
            root_task_id="1",
            delegation_id="d1",
            status="accepted",
            evidence="PRIVATE_ACCEPTANCE",
        ),
        _event("d2", "delegation", "lead", ["qa"], content="PRIVATE_ASSIGNMENT"),
        _event("c2", "subtask_completed", "qa", ["lead"], parent="lead", root_task_id="1"),
        _event(
            "r2",
            "subtask_reviewed",
            "lead",
            ["qa"],
            root_task_id="1",
            delegation_id="d2",
            status="rejected",
            evidence="PRIVATE_REJECTION",
        ),
        _event("d3", "delegation", "lead", ["release"], content="PRIVATE_ASSIGNMENT"),
        _event(
            "c3",
            "subtask_completed",
            "release",
            ["lead"],
            parent="lead",
            root_task_id="1",
        ),
        _event("d4", "delegation", "lead", ["qa"], content="PRIVATE_ASSIGNMENT"),
        _event(
            "f4",
            "subtask_failed",
            "qa",
            ["lead"],
            root_task_id="1",
            delegation_id="d4",
        ),
    ]
    state["event_log"] = events
    state["counters"]["events"] = len(events)
    session.write_text(json.dumps(state), encoding="utf-8")

    report = evaluation.evaluate(scenario_root, [session])
    acceptance = report["subtask_acceptance_rate"]
    assert acceptance["status"] == "available"
    assert acceptance["accepted"] == 1
    assert acceptance["rejected"] == 1
    assert acceptance["unreviewed"] == 1
    assert acceptance["failed"] == 1
    assert acceptance["delegations"] == 4
    assert acceptance["rate"] == 0.25
    assert acceptance["reviewed_rate"] == 0.5
    assert acceptance["human_reviews"] == 1
    assert acceptance["parent_reviews"] == 1

    delivery = report["subtask_delivery"]
    assert delivery["delegations"] == 4
    assert delivery["matched_completions"] == 3
    assert delivery["rate"] == 0.75

    text = evaluation.render_markdown(report)
    assert "Subtask acceptance rate (full assigned denominator): **1 / 4**" in text
    assert "reviewed-only rate" in text
    assert "**1 / 2**" in text
    assert "Accepted=1, rejected=1, unreviewed=1, failed=1" in text
    assert "PRIVATE_ASSIGNMENT" not in text
    assert "PRIVATE_ACCEPTANCE" not in text
    assert "PRIVATE_REJECTION" not in text


def test_historical_verdictless_subtasks_stay_unavailable(tmp_path, scenario_root):
    runtime = make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering")
    runtime.start_task("1")
    session = tmp_path / "runs" / "session.json"
    state = json.loads(session.read_text(encoding="utf-8"))
    events = [
        _event("d1", "delegation", "lead", ["dev"], content="PRIVATE_ASSIGNMENT"),
        _event("c1", "subtask_completed", "dev", ["lead"], parent="lead", root_task_id="1"),
    ]
    state["event_log"] = events
    state["counters"]["events"] = len(events)
    session.write_text(json.dumps(state), encoding="utf-8")

    report = evaluation.evaluate(scenario_root, [session])
    acceptance = report["subtask_acceptance_rate"]
    assert acceptance["status"] == "unavailable"
    assert (
        acceptance["reason"] == "No parent or human review was recorded for the assigned subtasks."
    )
    assert acceptance["accepted"] == 0
    assert acceptance["delegations"] == 1
    assert acceptance["rate"] is None
    assert acceptance["reviewed_rate"] is None
    text = evaluation.render_markdown(report)
    assert "Subtask acceptance rate: **unavailable**" in text
    assert "PRIVATE_ASSIGNMENT" not in text


def test_task_rows_and_markdown_distinguish_measured_zero_from_unavailable(
    tmp_path, scenario_root
):
    runtime = make_runtime(tmp_path, scenario_root, "scenario_1_software_engineering")
    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"
    session = tmp_path / "runs" / "session.json"

    report = evaluation.evaluate(scenario_root, [session])
    rows = {
        item["task_id"]: item
        for item in report["tasks"]
        if item["scenario_id"] == "scenario_1_software_engineering"
    }
    assert rows["1"]["requests_used"] == 1
    assert rows["2"]["requests_used"] == 0
    text = evaluation.render_markdown(report)
    assert "| Requests |" in text
    assert "requests=1;" in text
    assert "requests=0;" in text

    state = json.loads(session.read_text(encoding="utf-8"))
    del state["tasks"]["1"]["requests_used"]
    session.write_text(json.dumps(state), encoding="utf-8")

    legacy_report = evaluation.evaluate(scenario_root, [session])
    legacy_rows = {
        item["task_id"]: item
        for item in legacy_report["tasks"]
        if item["scenario_id"] == "scenario_1_software_engineering"
    }
    assert legacy_rows["1"]["requests_used"] is None
    assert legacy_rows["2"]["requests_used"] == 0
    legacy_text = evaluation.render_markdown(legacy_report)
    assert "requests=unavailable;" in legacy_text
    assert "requests=0;" in legacy_text
