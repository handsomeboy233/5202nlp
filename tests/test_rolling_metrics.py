"""Offline checks for audit evidence collected from synthetic sessions."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents import evaluation
from nlp_agents.slides import render_slides
from nlp_agents.team import ScriptedTeamProvider, TeamRuntime


@pytest.fixture
def delivered(tmp_path, scenario_root):
    def factory(role, state, budget):
        replies = [
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": f"finish-{i}",
                        "type": "function",
                        "function": {
                            "name": "finish_task",
                            "arguments": '{"summary":"Delivered."}',
                        },
                    }
                ],
            }
            for i in (1, 2)
        ]
        return ScriptedTeamProvider(role, replies, state)

    runtime = TeamRuntime.create(
        tmp_path / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_factory=factory,
    )
    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"
    return runtime


def _report(scenario_root, runtime):
    return evaluation.evaluate(scenario_root, [runtime.session_path])


def _rows(report):
    entries = report["scenarios"][0]["session"]["artifacts"]["lead"]
    return {entry["path"]: entry for entry in entries}


def test_reviewed_deletions_are_retained_but_not_counted_as_present(scenario_root, delivered):
    workspace = delivered.workspaces["lead"]
    workspace.write_text("a.md", "Original")
    workspace.write_text("b.txt", "Old")
    script = workspace.agent_dir / "removed.py"
    workspace.write_python("removed.py", "print(1)")
    delivered.accept_task("1", "Both files and Python reviewed")
    workspace.update_text("a.md", "PRIVATE_SOURCE_MARKER")
    workspace.delete_file("b.txt")
    script.unlink()
    workspace.write_text("new.txt", "Added")

    report = _report(scenario_root, delivered)
    rows = _rows(report)
    assert rows["a.md"]["exists"] and rows["a.md"]["hash_matches"] is False
    for path in ("b.txt", "removed.py"):
        assert rows[path]["exists"] is False
        assert rows[path]["hash_matches"] is False
        assert rows[path]["reviewed_sha256"] and rows[path]["sha256"] is None
    assert rows["new.txt"]["hash_matches"] is None
    assert report["counts"]["ACCEPTED"] == 1
    assert report["counts"]["NOT_RUN"] == 5
    markdown = evaluation.render_markdown(report)
    assert "PRIVATE_SOURCE_MARKER" not in markdown
    assert rows["a.md"]["sha256"] in markdown
    assert rows["removed.py"]["reviewed_sha256"] in markdown
    assert "`removed.py` exists=False" in markdown
    assert "`new.txt` exists=True hash_matches=unknown" in markdown
    assert (
        "`lead` text files=2, HTML exports=0, Python files=0, "
        "source hashes changed or missing=3, source hashes without review baseline=1" in markdown
    )


@pytest.mark.parametrize("reapproved", [False, True])
def test_shared_workspace_uses_latest_review(scenario_root, delivered, reapproved):
    workspace = delivered.workspaces["lead"]
    workspace.write_text("shared.md", "First")
    delivered.accept_task("1", "First version reviewed")
    delivered.start_task("2")
    assert delivered.step()["status"] == "delivered"
    workspace.update_text("shared.md", "Second")
    delivered.accept_task("2", "Second version reviewed")
    if reapproved:
        workspace.update_text("shared.md", "Shared corrected copy")
        delivered.accept_task("1", "Reviewed again after corrections")

    path = delivered.session_path
    state = json.loads(path.read_text())
    # Keep decisions within the actual fixture timeline. Express the first
    # one in UTC+8. Ties must still use the order of the review events.
    reviews = state["acceptance"]
    instant = reviews["2" if reapproved else "1"]["reviewed_at"]
    reviews["1"]["reviewed_at"] = (
        datetime.fromisoformat(instant).astimezone(timezone(timedelta(hours=8))).isoformat()
    )
    path.write_text(json.dumps(state))
    report = _report(scenario_root, delivered)
    row = _rows(report)["shared.md"]
    assert row["reference_task_id"] == ("1" if reapproved else "2")
    assert row["hash_matches"] is True
    assert report["rates"]["accepted"] == 2
    assert report["aggregate"]["requests_used"] == 2
    assert [task["requests_used"] for task in report["tasks"][:2]] == [1, 1]


@pytest.mark.parametrize("verdict", ["ACCEPTED", "REJECTED", "UNREVIEWED"])
def test_legacy_delivery_time_uses_finish_event_for_all_verdicts(scenario_root, delivered, verdict):
    if verdict == "ACCEPTED":
        delivered.accept_task("1", "Reviewed")
    elif verdict == "REJECTED":
        delivered.reject_task("1", "Incomplete")
    path = delivered.session_path
    state = json.loads(path.read_text())
    state["tasks"]["1"].pop("finished_at")
    state["tasks"]["1"].pop("requests_used")
    state["tasks"]["1"]["started_at"] = "2026-11-01T02:45:00+00:00"
    finish = next(event for event in state["event_log"] if event["type"] == "finish_task")
    finish["timestamp"] = "2026-11-01T02:45:17+00:00"
    path.write_text(json.dumps(state))

    task = _report(scenario_root, delivered)["tasks"][0]
    assert task["status"] == verdict
    assert task["requests_used"] is None
    assert task["terminal_at"] == finish["timestamp"]
    assert task["wall_seconds"] == 17


@pytest.mark.parametrize("link", ["workspace", "role", "export"])
def test_export_requires_regular_workspace_and_artifact(scenario_root, delivered, link):
    workspace = delivered.workspaces["lead"]
    export = workspace.agent_dir / "deck.html"
    workspace.write_text("deck.md", "One")
    descriptor = render_slides(
        workspace, "deck.md", "deck.html", "One", task_id="1", agent_id="lead"
    )
    delivered.state["exports"].append(descriptor)
    delivered._save()
    assert _rows(_report(scenario_root, delivered))["deck.html"]["hash_matches"] is True
    target = {"workspace": export.parent.parent, "role": export.parent, "export": export}[link]
    target.rename(target.with_name("moved.html"))
    target.symlink_to(target.with_name("moved.html"))
    row = _rows(_report(scenario_root, delivered))["deck.html"]
    assert row["exists"] is False and row["hash_matches"] is False
    assert row["actual_sha256"] is None


def test_evaluation_keeps_counts_without_sharing_raw_dialogue(scenario_root, delivered):
    path = delivered.session_path
    state = json.loads(path.read_text())
    messages = state["agents"]["lead"]["messages"]
    messages.append({"role": "user", "content": "PRIVATE_MESSAGE_MARKER"})
    state["event_log"][0]["content"] = "PRIVATE_EVENT_MARKER"
    path.write_text(json.dumps(state))

    report = _report(scenario_root, delivered)
    session = report["scenarios"][0]["session"]
    assert session["agent_message_counts"]["lead"] == len(messages)
    assert session["event_count"] == len(state["event_log"])
    target = path.parent / "report.md"
    args = ["--scenario-dir", str(scenario_root), "--session", str(path), "--output", str(target)]
    assert evaluation.main(args) == 0
    assert "**UNREVIEWED**" in target.read_text()
    for output in (json.dumps(report), evaluation.render_markdown(report), target.read_text()):
        assert "PRIVATE_MESSAGE_MARKER" not in output
        assert "PRIVATE_EVENT_MARKER" not in output


def test_legacy_approval_without_snapshot_retains_unknown_hash(scenario_root, delivered):
    delivered.workspaces["lead"].write_text("legacy.txt", "Content")
    delivered.accept_task("1", "Legacy review")
    path = delivered.session_path
    state = json.loads(path.read_text())
    state["tasks"]["1"].pop("reviewed_files")
    path.write_text(json.dumps(state))

    report = _report(scenario_root, delivered)
    assert report["counts"]["ACCEPTED"] == 1
    row = _rows(report)["legacy.txt"]
    assert row["exists"] and row["hash_matches"] is None
    assert row["reviewed_sha256"] is None and row["reference_task_id"] is None


def test_memory_coverage_includes_misses_and_private_parallel_hits(source):
    from test_audit_regression import batch, delegate, done, make

    from nlp_agents.memory_transfer import reuse_validated_memory

    root = source
    old = make(root, "source-run/session.json")
    old.start_task("1")
    old.step()
    old.accept_task("1", "review")
    store = old.memory_store("checker")
    entry = store.add_candidate(
        source_task_id="1", lesson="PRIVATE_CHECK", evidence=["PRIVATE_REF"], keywords=["library"]
    )
    old.validate_memory("checker", entry["id"], "checked")
    run = make(
        root,
        scripts={
            "lead": [batch(delegate(), delegate("editor")), batch(done())],
            "checker": [batch(done())],
            "editor": [batch(done())],
        },
    )
    assert reuse_validated_memory(old, run)["checker"] == 1
    run.start_task("1")
    run.step()
    run.step_wave()
    run.step()
    report = _report(root, run)
    stats = report["memory_usage"]
    assert stats["prepared"] == 4
    assert stats["with_lessons"] == stats["lesson_occurrences"] == 1
    assert stats["unobserved_requests"] == 0
    assert (
        stats["by_scenario"][run.state["scenario"]["scenario_id"]]["checker"]["with_lessons"] == 1
    )
    events = [e for e in run.state["event_log"] if e["type"] == "memory_context_prepared"]
    assert len(events) == 4 and all(e["private"] for e in events)
    public = json.dumps(report) + evaluation.render_markdown(report) + json.dumps(events)
    assert "PRIVATE_CHECK" not in public and "PRIVATE_REF" not in public
    assert "1 / 4" in evaluation.render_markdown(report)


def test_missing_or_partial_memory_evidence_is_not_counted_as_a_miss(scenario_root, delivered):
    report = _report(scenario_root, delivered)
    assert report["memory_usage"]["prepared"] == 1
    assert report["memory_usage"]["with_lessons"] == 0
    state = delivered.state
    state["event_log"] = [e for e in state["event_log"] if e["type"] != "memory_context_prepared"]
    delivered._save()
    report = _report(scenario_root, delivered)
    assert report["memory_usage"]["prepared"] == 0
    assert report["memory_usage"]["unobserved_requests"] == 1
    assert "unobserved requests=1" in evaluation.render_markdown(report)


def test_subtask_return_counts_include_text_without_inventing_acceptance(source):
    from test_audit_regression import batch, delegate, done, make

    run = make(
        source,
        scripts={
            "lead": [batch(delegate(), delegate("editor")), batch(done())],
            "checker": [{"role": "assistant", "content": "PRIVATE_REPLY"}],
            "editor": [batch(done())],
        },
    )
    run.start_task("1")
    run.step()
    pending = _report(source, run)["subtask_returns"]
    assert pending["pending"] == 2 and pending["rate"] == 0
    run.run()
    report = _report(source, run)
    totals = report["subtask_returns"]
    assert totals["delegations"] == totals["returned"] == totals["timed"] == 2
    assert totals["explicit"] == totals["text"] == totals["rate"] == 1
    assert totals["failed"] == totals["pending"] == 0
    assert report["subtask_delivery"]["matched_completions"] == 1
    assert report["subtask_acceptance_rate"]["accepted"] == 0
    assert "PRIVATE_REPLY" not in json.dumps(report)
    assert "explicit=1, text=1" in evaluation.render_markdown(report)


def test_subtask_return_counts_exclude_failures_and_unknown_times(source):
    from test_audit_regression import batch, delegate, make

    run = make(source, scripts={"lead": [batch(delegate())]})
    run.start_task("1")
    assert _report(source, run)["subtask_returns"]["rate"] is None
    run.run()
    totals = _report(source, run)["subtask_returns"]
    assert totals["failed"] == 1 and totals["pending"] == totals["returned"] == 0
    assert totals["mean_seconds"] is None


def test_evaluation_omits_raw_failure_diagnostics_and_extra_metadata(source):
    from test_audit_regression import make

    from nlp_agents.providers import ProviderError

    class Failing:
        def respond(self, messages, tools):
            raise ProviderError("timed out with PRIVATE_RESPONSE")

    run = make(source)
    run.start_task("1")
    run.provider_factory = lambda *_: Failing()
    run.step()
    run.state["tasks"]["1"]["error"].update(
        debug="PRIVATE_DEBUG", code="PRIVATE_CUSTOM_CODE", finish_reason="PRIVATE_FINISH"
    )
    run.state["code"]["extra"] = "PRIVATE_CHECKOUT"
    run._save()
    report = _report(source, run)
    first = report["tasks"][0]
    assert first["status"] == "TIMEOUT"
    assert first["failure"]["type"] == "ProviderError"
    assert first["failure"]["phase"] == "provider"
    assert "PRIVATE_" not in json.dumps(report) + evaluation.render_markdown(report)
    assert "PRIVATE_RESPONSE" in run.session_path.read_text()


def test_legacy_tool_audit_matches_once_without_exporting_results(source):
    from test_audit_regression import batch, call, make

    run = make(source, scripts={"lead": [batch(call("read_text", path="missing.txt"))]})
    run.start_task("1")
    run.step()
    summary = _report(source, run)["tool_observations"]
    assert summary["matched"] == summary["recorded_errors"] == 1
    assert summary["false_ok"] == 0

    # Simulate an older run, including a double-wrapped tool result.
    event = next(e for e in run.state["event_log"] if e["type"] == "tool_observation")
    event["status"] = "ok"
    messages = run.state["agents"]["lead"]["messages"]
    original = messages[-1]
    for index, result in enumerate(
        (
            {"exit_code": 2, "stderr": "PRIVATE_TOOL"},
            {"timed_out": True, "exit_code": 137},
            {"ok": True},
            None,
            "bad json",
        )
    ):
        key = f"fixture-{index}"
        run._event(
            "tool_observation",
            sender="lead",
            recipients=["lead"],
            status="ok",
            private=True,
            tool_call_id=key,
        )
        if result is not None:
            value = result if isinstance(result, str) else json.dumps(result)
            if index == 1:
                value = json.dumps({"role": "tool", "tool_call_id": key, "content": value})
            messages.append(dict(original, tool_call_id=key, content=value))
    run._save()
    report = _report(source, run)
    totals = report["tool_observations"]
    assert totals["events"] == 6
    assert totals["matched"] == 4 and totals["unverified"] == 2
    assert totals["false_ok"] == 3
    assert totals["timeouts_as_ok"] == totals["nonzero_as_ok"] == totals["other_as_ok"] == 1
    assert "PRIVATE_TOOL" not in json.dumps(report) + evaluation.render_markdown(report)
    assert "unverified=2" in evaluation.render_markdown(report)
    messages.append(original.copy())
    run._save()
    later = _report(source, run)["tool_observations"]
    assert later["matched"] == 3 and later["false_ok"] == 2


@pytest.mark.parametrize("kind", ["session", "lock", "private", "memory", "service"])
@pytest.mark.parametrize("report", [True, False])
def test_export_never_replaces_inputs_or_writes_private_material_into_roles(
    scenario_root, delivered, kind, report
):
    from nlp_agents.team import TeamError

    session = delivered.session_path
    target = {
        "session": session,
        "lock": session.with_name(f".{session.name}.lock"),
        "private": delivered.workspaces["lead"].agent_dir / "leak.md",
        "memory": delivered.memory_root / "lead.json",
        "service": delivered.service_root / "audit.json",
    }[kind]
    before = target.read_bytes() if target.exists() else None
    if report:
        result = evaluation.main(
            [
                "--scenario-dir",
                str(scenario_root),
                "--session",
                str(session),
                "--output",
                str(target),
            ]
        )
        assert result == 1
    else:
        with pytest.raises(TeamError) as failure:
            delivered.export_markdown(target)
        assert failure.value.code == "output_conflict"
    assert (target.read_bytes() if target.exists() else None) == before


def test_evaluation_does_not_replace_input_task(source):
    from test_audit_regression import SID

    prompt = source / SID / "02_task_1.md"
    before = prompt.read_bytes()
    assert evaluation.main(["--scenario-dir", str(source), "--output", str(prompt)]) == 1
    assert prompt.read_bytes() == before


def test_session_directory_does_not_follow_symlinked_default_file(tmp_path, delivered):
    from nlp_agents.team import TeamError

    directory = tmp_path / "indirect"
    directory.mkdir()
    (directory / "session.json").symlink_to(delivered.session_path)
    with pytest.raises(TeamError) as failure:
        TeamRuntime.load(directory)
    assert failure.value.code == "symlink_escape"


def test_execution_summary_documents_assistance_without_counting_replies_twice(source):
    from test_audit_regression import batch, call, done, make

    run = make(
        source,
        scripts={"lead": [batch(call("execute_python", code="print(1)")), batch(done())]},
        require_execution_approval=True,
    )
    run.start_task("1")
    run.send_human_message("PRIVATE_HELP", "checker")
    run.send_human_message("PRIVATE_GROUP_HELP")
    pending = run.step()
    run.reply(pending["pending_request_id"], reject=True)
    run.step()
    report = _report(source, run)
    summary = report["execution_summary"]
    assert summary["deliveries"] == summary["timed_deliveries"] == 1
    assert summary["delivery_seconds_sum"] == report["tasks"][0]["wall_seconds"]
    assert summary["all_tasks_timed"] is False
    human = summary["human_events"]
    assert human["approved"] == human["questions"] == 0
    assert human["rejected"] == human["approval_requests"] == 1
    assert human["private_messages"] == human["group_messages"] == 1
    assert "PRIVATE_" not in json.dumps(report) + evaluation.render_markdown(report)
    assert "Timed deliveries" in evaluation.render_markdown(report)


def test_complete_time_sum_requires_all_declared_deliveries_with_timestamps(source):
    from test_audit_regression import batch, done, make

    run = make(source, scripts={"lead": [batch(done()), batch(done())]})
    no_run = _report(source, run)["execution_summary"]
    assert no_run["delivery_seconds_sum"] is None
    for num in ("1", "2"):
        run.start_task(num)
        run.step()
    report = _report(source, run)
    summary = report["execution_summary"]
    assert summary["all_tasks_timed"] is True
    assert summary["delivery_seconds_sum"] == round(
        sum(t["wall_seconds"] for t in report["tasks"]), 6
    )
    run.state["tasks"]["1"]["finished_at"] = None
    for event in run.state["event_log"]:
        if event["task_id"] == "1" and event["type"] == "finish_task":
            event["timestamp"] = "missing"
    run._save()
    summary = _report(source, run)["execution_summary"]
    assert summary["all_tasks_timed"] is False
    assert summary["deliveries"] == 2 and summary["timed_deliveries"] == 1


@pytest.mark.parametrize(
    "damage",
    [
        "still_running",
        "flag_cleared",
        "pending_review",
        "blank_acceptance",
        "blank_rejection",
        "missing_review",
        "wrong_reviewer",
        "conflicting_review",
        "invalid_date",
        "object_verdict",
    ],
)
def test_evaluator_refuses_inconsistent_completion_evidence(scenario_root, delivered, damage):
    delivered.reject_task("1", "Needs revision")
    if damage != "blank_rejection":
        delivered.accept_task("1", "Rechecked by operator")
    path = delivered.session_path
    state = json.loads(path.read_text())
    task = state["tasks"]["1"]
    entry = state["acceptance"]["1"]
    last = state["event_log"][-1]
    if damage == "still_running":
        task["status"] = "running"
    elif damage == "flag_cleared":
        task["delivered"] = False
    elif damage == "pending_review":
        state["acceptance"]["2"] = entry
    elif damage == "blank_acceptance":
        entry["evidence"] = " \n "
    elif damage == "blank_rejection":
        entry["reason"] = " \t "
    elif damage == "missing_review":
        state["event_log"] = [
            e for e in state["event_log"] if not e["type"].endswith(("accepted", "rejected"))
        ]
    elif damage == "wrong_reviewer":
        last["sender"] = "lead"
    elif damage == "conflicting_review":
        last["type"] = "task_rejected"
    elif damage == "invalid_date":
        entry["reviewed_at"] = "bad timestamp"
    elif damage == "object_verdict":
        entry["verdict"] = {}
    path.write_text(json.dumps(state))
    before = path.read_bytes()
    with pytest.raises(evaluation.EvaluationError) as caught:
        _report(scenario_root, delivered)
    assert caught.value.code == "invalid_state"
    assert path.read_bytes() == before


@pytest.mark.parametrize(
    ("start", "end", "seconds"),
    [
        ("2026-12-12T10:00:00+08:00", "2026-12-12T01:59:59Z", None),
        ("2026-12-12T10:00:00+08:00", "2026-12-12T02:00:00Z", 0.0),
        ("0001-01-01T00:00:00+08:00", "2026-12-12T02:00:00Z", None),
        ("2026-12-12T02:00:00Z", "9999-12-31T23:59:59-08:00", None),
    ],
)
def test_delivery_times_require_ordered_representable_timestamps(
    scenario_root, delivered, start, end, seconds
):
    task = delivered.state["tasks"]["1"]
    task.update(started_at=start, finished_at=end)
    for event in delivered.state["event_log"]:
        if event["type"] in ("task_started", "finish_task"):
            event["timestamp"] = start if event["type"] == "task_started" else end
    delivered._save()
    report = _report(scenario_root, delivered)
    assert report["tasks"][0]["wall_seconds"] == seconds
    assert report["execution_summary"]["timed_deliveries"] == int(seconds is not None)
    assert report["execution_summary"]["delivery_seconds_sum"] == seconds


def test_report_displays_the_event_times_actually_used_for_fallback(scenario_root, delivered):
    delivered.state["tasks"]["1"].update(started_at="bad time", finished_at="invalid")
    for event in delivered.state["event_log"]:
        if event["type"] == "task_started":
            event["timestamp"] = "2026-12-12T10:00:00+08:00"
        if event["type"] == "finish_task":
            event["timestamp"] = "2026-12-12T02:00:01+00:00"
    delivered._save()
    report = _report(scenario_root, delivered)
    task = report["tasks"][0]
    assert task["wall_seconds"] == 1
    assert task["started_at"] == "2026-12-12T10:00:00+08:00"
    assert task["terminal_at"] == "2026-12-12T02:00:01+00:00"


@pytest.mark.parametrize("to_file", [False, True])
def test_summary_json_is_shareable_and_matches_full_metrics(
    scenario_root, delivered, capsys, tmp_path, to_file
):
    delivered.accept_task("1", "PRIVATE_REVIEW")
    delivered.state["provider"]["model"] = "PRIVATE_MODEL"
    delivered.state["agents"]["lead"]["messages"].append(
        {"role": "user", "content": "PRIVATE_MESSAGE"}
    )
    delivered._save()
    delivered.workspaces["lead"].write_text("PRIVATE_FILE.md", "PRIVATE_NOTE")
    report = _report(scenario_root, delivered)
    output = tmp_path / "stats.json"
    args = [
        "--scenario-dir",
        str(scenario_root),
        "--session",
        str(delivered.session_path),
        "--summary-json",
    ]
    if to_file:
        args.extend(["--output", str(output)])
    assert evaluation.main(args) == 0
    captured = capsys.readouterr()
    if to_file:
        assert captured.out == ""
    text = output.read_text() if to_file else captured.out
    assert "PRIVATE_" not in text and str(tmp_path) not in text
    assert delivered.state["session_id"] not in text
    assert "scenario_1_software_engineering" not in text
    data = json.loads(text)
    assert data["schema_version"] == 1 and not data["official_quality_benchmark"]
    assert data["session_modes"] == {"live": 0, "offline": 1}
    for field in (
        "rates",
        "execution_summary",
        "subtask_returns",
        "subtask_acceptance_rate",
        "tool_observations",
        "counts",
        "aggregate",
    ):
        assert data[field] == report[field]
    assert "by_scenario" not in data["memory_usage"]
    assert len(data["tasks"]) == 6
    assert data["tasks"][0]["wall_seconds"] == report["tasks"][0]["wall_seconds"]
    assert data["tasks"][0]["status"] == "ACCEPTED"
    assert data["tasks"][-1]["status"] == "NOT_RUN"
    assert all("evidence" not in row and "session_path" not in row for row in data["tasks"])


def test_summary_json_protects_inputs_and_preserves_empty_denominators(
    scenario_root, delivered, capsys
):
    session = delivered.session_path
    before = session.read_bytes()
    args = ["--scenario-dir", str(scenario_root), "--summary-json"]
    assert evaluation.main(args + ["--session", str(session), "--output", str(session)]) == 1
    assert json.loads(capsys.readouterr().err)["code"] == "output_conflict"
    assert session.read_bytes() == before
    assert evaluation.main(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["rates"]["denominator"] == data["counts"]["NOT_RUN"] == 6
    assert data["rates"]["evaluated_only"] is None
    assert data["execution_summary"]["delivery_seconds_sum"] is None
    assert data["session_modes"] == {"live": 0, "offline": 0}
