"""Regression tests for specialist coordination, using only synthetic local files."""

import json

import pytest
from test_audit_regression import batch, call, delegate, done, make, provider
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents import peer_review
from nlp_agents.team import TeamError, TeamRuntime


def test_long_collaborative_context_keeps_safety_and_delegation_guidance(source):
    run = make(source, require_execution_approval=True)
    run.collaborative_mode = True
    run.start_task("1")
    item = run.state["queue"][0]
    item["task"] = "Long original assignment " * 200
    context = run._harness_context("lead", item)
    assert "Python execution requires approval" in context
    assert "delivery, not human acceptance" in context
    assert "independent" in context and "delegate_task" in context
    assert "each standalone" in context
    assert "word_count" in context
    assert len(context) <= 3000


def test_many_returned_tasks_keep_review_ids_without_crowding_out_checks(source):
    run = make(source)
    run.collaborative_mode = True
    run.start_task("1")
    item = run.state["queue"][0]
    item["task"] = "A" * 1000
    run.list_subtasks = lambda task_id: [
        {
            "parent": "lead",
            "child": "checker",
            "result": "subtask_completed",
            "review": None,
            "delegation_id": f"event-{i:06}",
            "assignment": "example" * 100,
        }
        for i in range(5)
    ]
    context = run._harness_context("lead", item)
    assert "word_count" in context and "source-only" in context
    assert "Git pushes require approval" in context
    assert all(f"event-{i:06}" in context for i in range(5))
    assert "review_subtasks" in context
    assert len(context) <= 3000


def request(*paths):
    return call("request_review", paths=list(paths or ("story.md",)))


def decision(value="approve"):
    return batch(call("finish_task", summary="Checked sources and scope", review_decision=value))


def reviewed_run(source, scripts, **options):
    run = make(source, scripts=scripts, reviewers=["checker", "editor"], **options)
    run.start_task("1")
    run.workspaces["lead"].write_text("story.md", "DRAFT CONTENT")
    run.workspaces["lead"].write_text("notes.txt", "PRIVATE NOTES")
    return run


@pytest.mark.parametrize("invalid", ["checker", ["lead"], ["checker", "checker"], ["other"], [{}]])
def test_only_known_distinct_peers_can_review(source, invalid):
    with pytest.raises(TeamError) as err:
        make(source, reviewers=invalid)
    assert err.value.code == "invalid_reviewers"
    assert not (source.parent / "run/session.json").exists()


def test_peer_review_rejects_direct_finish_then_shares_selected_draft_and_resumes(source):
    scripts = {
        "lead": [batch(done()), batch(request()), batch(done())],
        "checker": [decision()],
        "editor": [decision()],
    }
    run = reviewed_run(source, scripts)
    assert run.step()["status"] == "continue"
    assert "review_required" in run.state["agents"]["lead"]["messages"][-1]["content"]
    assert run.step()["status"] == "continue"
    assert len(run.state["queue"]) == 2
    for actor in ("checker", "editor", "clerk"):
        content = json.dumps(run.state["agents"][actor]["messages"])
        assert ("DRAFT CONTENT" in content) is (actor != "clerk")
        assert "PRIVATE NOTES" not in content
    assert "DRAFT CONTENT" not in json.dumps(run.state["event_log"])
    run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    wave = run.step_wave()
    assert [r["status"] for r in wave] == ["subtask_completed"] * 2
    assert run.step()["status"] == "delivered"
    assert run.state["acceptance"]["1"]["verdict"] == "unreviewed"
    assert run.state["budget"]["requests_used"] == 5


@pytest.mark.parametrize("change", ["revise", "plain", "modified", "missing", "ordinary"])
def test_old_missing_and_nonaffirmative_reviews_do_not_release_delivery(source, change):
    scripts = {
        "lead": [
            batch(delegate(), delegate("editor")) if change == "ordinary" else batch(request()),
            batch(done()),
        ],
        "checker": [batch(done()) if change == "ordinary" else decision()],
        "editor": [
            {"role": "assistant", "content": "looks fine"}
            if change == "plain"
            else batch(done())
            if change == "ordinary"
            else decision("revise" if change == "revise" else "approve")
        ],
    }
    run = reviewed_run(source, scripts)
    run.step()
    run.step_wave()
    if change == "modified":
        run.workspaces["lead"].update_text("story.md", "Changed after review")
    if change == "missing":
        run.workspaces["lead"].delete_file("story.md")
    assert run.step()["status"] == "continue"
    assert not run.state["tasks"]["1"]["delivered"]


@pytest.mark.parametrize(
    "paths",
    [["story.md", "absent.md"], ["story.md", "story.md"], ["../secret.md"], ["code.py"], []],
)
def test_request_validation_is_atomic(source, paths):
    run = reviewed_run(source, {"lead": [batch(call("request_review", paths=paths))]})
    run.workspaces["lead"].write_python("code.py", "print('private')")
    assert run.step()["status"] == "continue"
    assert run.state["queue"] == []
    assert run.state["counters"]["delegation_hops"] == 0
    assert not run.list_subtasks()
    assert "DRAFT CONTENT" not in json.dumps(run.state["agents"]["checker"]["messages"])


def test_insufficient_budget_does_not_start_partial_review(source):
    run = reviewed_run(source, {"lead": [batch(request())]}, max_requests=3)
    assert run.step()["status"] == "budget_exhausted"
    assert not run.list_subtasks()
    assert run.state["budget"]["exhausted_reason"] == "review_budget"
    assert run.state["budget"]["requests_used"] == 0
    assert run.state["budget"]["steps_used"] == 0
    # The tool independently rejects underfunded requests in a resumed batch.
    run.state["budget"]["requests_used"] = 1
    assert run._request_review("lead", "1", {"paths": ["story.md"]})["code"] == "review_budget"
    assert not run.list_subtasks()


def test_correction_requires_a_second_review_for_both_files(source):
    scripts = {
        "lead": [
            batch(request("story.md", "reply.txt")),
            batch(done()),
            batch(
                call("update_text", path="reply.txt", content="Disclosed source"),
                request("story.md", "reply.txt"),
            ),
            batch(done()),
        ],
        "checker": [decision(), decision()],
        "editor": [decision("revise"), decision()],
    }
    run = reviewed_run(source, scripts)
    run.workspaces["lead"].write_text("reply.txt", "Needs disclosure")
    for _ in range(8):
        if run.state["tasks"]["1"]["delivered"]:
            break
        run.step_wave()
    assert run.state["tasks"]["1"]["delivered"]
    assert run.state["budget"]["requests_used"] == 8
    attempts = [
        event for event in run.state["event_log"] if event["type"] == "peer_review_requested"
    ]
    assert len(attempts) == 2
    assert attempts[0]["files"]["reply.txt"] != attempts[1]["files"]["reply.txt"]
    assert attempts[0]["files"]["story.md"] == attempts[1]["files"]["story.md"]


def test_init_review_flag_and_summary(source):
    from nlp_agents.team_cli import main

    target = source.parent / "cli.json"
    assert (
        main(
            [
                "init",
                "--session",
                str(target),
                "--scenario-dir",
                str(source),
                "--scenario",
                "scenario_1_library",
                "--reviewer",
                "checker",
                "--reviewer",
                "editor",
            ]
        )
        == 0
    )
    assert TeamRuntime.load(target).summary()["peer_review"] == {
        "status": "required",
        "reviewers": ["checker", "editor"],
        "decisions": {},
        "file_count": 0,
    }
    assert make(source).summary()["peer_review"]["status"] == "off"


@pytest.mark.parametrize(
    "broken", ["role", "event", "files", "duplicate", "decision", "policy", "missing", "task"]
)
def test_inconsistent_saved_reviews_rejected_on_resume(source, broken):
    run = reviewed_run(
        source,
        {
            "lead": [batch(request()), batch(done())],
            "editor": [decision()],
            "checker": [decision()],
        },
    )
    run.step()
    assert run.summary()["peer_review"]["status"] == "pending"
    run.step_wave()
    assert run.step()["status"] == "delivered"
    assert TeamRuntime.load(run.session_path).summary()["peer_review"] == {
        "status": "approved",
        "reviewers": ["checker", "editor"],
        "decisions": {"editor": "approve", "checker": "approve"},
        "file_count": 1,
    }
    state = json.loads(run.session_path.read_text())
    events = state["event_log"]
    req = next(e for e in events if e["type"] == "peer_review_requested")
    result = next(e for e in events if "review_decision" in e)
    if broken == "role":
        result["sender"] = "clerk"
    elif broken == "event":
        req["delegations"]["editor"] = req["delegations"]["checker"]
    elif broken == "files":
        req["files"] = {"../secret.txt": "b" * 64}
    elif broken == "duplicate":
        events.append(result)
    elif broken == "decision":
        result["review_decision"] = "revise"
    elif broken == "policy":
        state["config"]["reviewers"] = []
    elif broken == "missing":
        events.remove(result)
    elif broken == "task":
        req["task_id"] = "2"
    run.session_path.write_text(json.dumps(state))
    with pytest.raises(TeamError, match="review") as exc:
        TeamRuntime.load(run.session_path)
    assert exc.value.code == "invalid_state"


def test_review_scope_cannot_silently_drop_rejected_file(source):
    run = reviewed_run(
        source,
        {
            "lead": [batch(request("story.md", "reply.txt")), batch(request())],
            "checker": [decision()],
            "editor": [decision("revise")],
        },
    )
    run.workspaces["lead"].write_text("reply.txt", "Uncorrected")
    run.step()
    run.step_wave()
    assert run.summary()["peer_review"]["status"] == "revise"
    run.step()
    assert not run.state["queue"]
    assert "review_scope_changed" in run.state["agents"]["lead"]["messages"][-1]["content"]


def test_revision_artifact_text_does_not_stop_the_review_workflow(source):
    scripts = {
        "lead": [
            batch(call("publish_artifact", path="story.md", recipients=["checker"])),
            {"role": "assistant", "content": "Finished artifact-000001"},
            batch(request()),
            batch(done()),
        ],
        "checker": [decision()],
        "editor": [decision()],
    }
    run = reviewed_run(source, scripts)
    run.collaborative_mode = True
    run._event(
        "session_revision", sender="human", recipients=["lead"], status="reopened", task_id="1"
    )
    run.step()
    scripts["lead"][1]["content"] = next(iter(run.state["artifacts"]))
    run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    run.collaborative_mode = True
    assert run.step()["status"] == "continue"
    assert run.state["active_item"]["recipient"] == "lead"
    assert "review_required" in run.state["agents"]["lead"]["messages"][-1]["content"]
    run.step()
    run.step_wave()
    assert run.step()["status"] == "delivered"


def test_short_history_retains_review_inputs_and_evaluation_counts(source):
    from nlp_agents.evaluation import _summary_metrics, evaluate, render_markdown
    from nlp_agents.team import ScriptedTeamProvider

    captured = {"checker": [], "editor": [], "lead": []}

    class Recorder(ScriptedTeamProvider):
        def respond(self, messages, tools):
            captured[self.agent_id].append(
                (messages, {t["function"]["name"]: t["function"]["parameters"] for t in tools})
            )
            return super().respond(messages, tools)

    scripts = {
        "lead": [
            batch(request("story.md", "reply.txt")),
            batch(
                call("update_text", path="reply.txt", content="Simulated example for readers"),
                request("story.md", "reply.txt"),
            ),
            batch(done()),
        ],
        "checker": [decision(), decision()],
        "editor": [
            batch(
                call(
                    "finish_task",
                    summary="Reply needs its own disclosure",
                    review_decision="revise",
                )
            ),
            decision(),
        ],
    }
    run = reviewed_run(source, scripts, max_history_messages=2, max_requests=7)
    run.workspaces["lead"].write_text("reply.txt", "Missing disclosure")
    run.provider_factory = lambda role, state, budget: Recorder(role, scripts[role], state)
    for _ in range(5):
        run.step_wave()
    assert run.state["tasks"]["1"]["status"] == "delivered"
    assert run.state["budget"]["requests_used"] == 7
    for actor in ("checker", "editor"):
        assert len(captured[actor]) == 2
        for i, (messages, tools) in enumerate(captured[actor]):
            assert set(tools) == {"finish_task"}
            assert "review_decision" in tools["finish_task"]["required"]
            content = json.dumps(messages)
            assert "Library test 1" in content and "Library test 2" not in content
            assert "DRAFT CONTENT" in content and "PRIVATE NOTES" not in content
            assert ("Simulated example for readers" if i else "Missing disclosure") in content
    for _, tools in captured["lead"]:
        assert "request_review" in tools
        if "finish_task" in tools:
            assert "review_decision" not in tools["finish_task"]["properties"]
        else:
            assert set(tools) == {"request_review", "write_text", "update_text", "ask_human"}
    report = evaluate(source, [run.session_path])
    exported = _summary_metrics(report)
    assert (
        exported["peer_review"]
        == report["peer_review"]
        == {
            "sessions": 1,
            "rounds": 2,
            "assignments": 4,
            "approvals": 3,
            "revision_requests": 1,
            "without_decision": 0,
            "approved_rounds": 1,
        }
    )
    assert report["subtask_delivery"]["matched_completions"] == 4
    assert run.state["tasks"]["1"]["human_acceptance"] == "unverified"
    assert "Draft review" in render_markdown(report)
    assert "reply.txt" not in json.dumps(exported)
    assert "Reply needs its own disclosure" not in render_markdown(report)


def test_stale_approval_visible_before_delivery(source):
    run = reviewed_run(
        source, {"lead": [batch(request())], "checker": [decision()], "editor": [decision()]}
    )
    run.step()
    run.step_wave()
    assert run.summary()["peer_review"]["status"] == "approved"
    run.workspaces["lead"].update_text("story.md", "Later changes")
    assert run.summary()["peer_review"]["status"] == "stale"


def test_empty_oversized_and_excess_files_reject_before_sending(source):
    run = reviewed_run(
        source,
        {
            "lead": [
                batch(request("empty.md")),
                batch(request("unicode.md")),
                batch(request(*[f"{i}.md" for i in range(5)])),
            ]
        },
    )
    run.workspaces["lead"].write_text("empty.md", "  ")
    run.workspaces["lead"].write_text("unicode.md", "稿" * 5462)
    for i in range(5):
        run.workspaces["lead"].write_text(f"{i}.md", "text")
    for _ in range(3):
        assert run.step()["status"] == "continue"
        assert "invalid_review_files" in run.state["agents"]["lead"]["messages"][-1]["content"]
    assert run.state["counters"]["delegation_hops"] == 0


@pytest.mark.parametrize(
    "extra",
    [
        delegate("clerk"),
        call("list_files"),
        call("write_text", path="copy.md", content="duplicate"),
        call("ask_human", question="Who checks?"),
        call("execute_python", code="print(1)"),
        call("send_message", recipient="group", content="review content"),
    ],
)
def test_draft_review_has_no_side_effect_tools_even_if_called(source, extra):
    run = reviewed_run(
        source,
        {
            "lead": [batch(request()), batch(done())],
            "checker": [batch(extra), decision()],
            "editor": [decision()],
        },
        require_execution_approval=True,
    )
    run.step()
    assert run.step()["status"] == "continue"
    assert run.state["counters"]["delegation_hops"] == 2
    assert not run.state["pending_human"]
    assert "review_only" in run.state["agents"]["checker"]["messages"][-1]["content"]
    assert len(run.state["queue"]) == 1
    assert not (run.workspaces["checker"].agent_dir / "copy.md").exists()
    for _ in range(3):
        run.step()
    assert run.state["tasks"]["1"]["delivered"]


def test_assigned_reviewer_prompt_describes_only_the_decision(source):
    run = reviewed_run(source, {"lead": [batch(request())]})
    run.collaborative_mode = True
    run.step()
    item = run.state["queue"][0]
    context = run._harness_context("checker", item)
    assert "read-only" in context and "already supplied" in context
    assert "approve" in context and "revise" in context and "standalone" in context
    assert not any(
        t in context
        for t in ("list_files", "count_words", "delegate_task", "ask_human", "write_text")
    )
    assert "simulated" in context and "unsupported" in context
    assert "denominators" in context and "unmarked rounding" in context
    assert "calculation" in context and "later outcomes" in context
    assert "required edits first" in context


def test_lead_reserves_review_budget_and_sees_actual_decisions(source):
    run = reviewed_run(
        source,
        {"lead": [batch(request())], "checker": [decision()], "editor": [decision("revise")]},
        max_requests=9,
    )
    run.collaborative_mode = True
    first = run._harness_context("lead", run.state["queue"][0])
    assert "4 calls" in first and "same batch" in first and "each standalone" in first
    assert "Issue independent delegate_task" not in first
    assert "label rounding" in first and "event actually measured" in first
    assert "groups the source omits" in first
    run.step()
    run.step_wave()
    restored = TeamRuntime.load(run.session_path)
    follow = restored._harness_context("lead", restored.state["queue"][0])
    assert "editor=revise" in follow and "checker=approve" in follow
    assert "send_message does not schedule a review" in follow
    assert "DRAFT CONTENT" not in follow and "PRIVATE NOTES" not in follow


def test_reviewers_and_lead_get_the_same_counts_without_markdown_padding(source):
    run = reviewed_run(source, {"lead": [batch(request("story.md", "reply.txt"))]})
    run.workspaces["lead"].update_text("story.md", "# Title\n\n---\n| one | **two** | 25% |")
    run.workspaces["lead"].write_text("reply.txt", "Thanks for writing.")
    run.step()
    payload = json.loads(run.state["agents"]["lead"]["messages"][-1]["content"])
    assert payload["counts"] == {
        "story.md": {"whitespace_fields": 10, "fields_with_letters_or_digits": 4},
        "reply.txt": {"whitespace_fields": 3, "fields_with_letters_or_digits": 3},
    }
    for agent in ("editor", "checker"):
        body = run.state["agents"][agent]["messages"][-1]["content"]
        packet = json.loads(body.split("\n", 1)[1])
        assert packet["counts"] == payload["counts"]
        assert packet["files"]["reply.txt"] == "Thanks for writing."


def test_reviewed_writes_report_exact_counts_before_submission(source):
    run = reviewed_run(
        source,
        {
            "lead": [
                batch(
                    call("write_text", path="reply.md", content="# Heading\n| one | 25% |"),
                    call("update_text", path="story.md", content="* Revision — two"),
                    call("read_text", path="story.md"),
                    request("reply.md", "story.md"),
                )
            ]
        },
    )
    run.step()
    a, b, c, submitted = [
        json.loads(m["content"])
        for m in run.state["agents"]["lead"]["messages"]
        if m["role"] == "tool"
    ]
    assert a["word_count"] == 7 and a["fields_with_letters_or_digits"] == 3
    assert b["fields_with_letters_or_digits"] == c["fields_with_letters_or_digits"] == 2
    for row in (a, b, c):
        counts = submitted["counts"][row["path"]]
        assert row["word_count"] == counts["whitespace_fields"]
        assert row["fields_with_letters_or_digits"] == counts["fields_with_letters_or_digits"]


@pytest.mark.parametrize("limit", ["max_requests", "max_steps"])
def test_last_viable_turn_preserves_explicit_selection_and_final_delivery(source, limit):
    scripts = {
        "lead": [batch(call("list_files")), batch(request()), batch(done())],
        "checker": [decision()],
        "editor": [decision()],
    }
    run = reviewed_run(source, scripts, **{limit: 5})
    seen = []
    real = run._provider_for("lead")
    respond = real.respond

    def observe(messages, tools):
        seen.append((messages[0]["content"], {t["function"]["name"] for t in tools}))
        return respond(messages, tools)

    real.respond = observe
    run.step()
    assert not run.state["queue"]
    run.step()
    assert "list_files" in seen[0][1] and "Last review opportunity" not in seen[0][0]
    assert "Last review opportunity" in seen[1][0]
    assert seen[1][1] == {"request_review", "write_text", "update_text", "ask_human"}
    assert all(
        "PRIVATE NOTES" not in json.dumps(run.state["agents"][role]["messages"])
        for role in ("checker", "editor")
    )
    run.step_wave()
    assert run.step()["status"] == "delivered"
    assert "finish_task" in seen[-1][1]
    assert "Last review opportunity" not in seen[-1][0]


@pytest.mark.parametrize("limit", ["max_requests", "max_steps"])
def test_missed_review_window_stops_before_further_provider_charges_and_survives_reload(
    source, limit
):
    scripts = {"lead": [batch(call("list_files")), batch(request())]}
    run = reviewed_run(source, scripts, **{limit: 4})
    assert run.step()["status"] == "continue"
    assert run.step()["status"] == "budget_exhausted"
    assert run.state["budget"]["exhausted_reason"] == "review_budget"
    assert run.state["budget"]["steps_used"] == run.state["budget"]["requests_used"] == 1
    assert not run.state["queue"] and not run.list_subtasks()
    assert run.state["active_item"]["recipient"] == "lead"
    resumed = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    assert resumed.step_wave()[0]["status"] == "budget_exhausted"
    assert resumed.state["budget"]["requests_used"] == 1


def test_rejection_needs_new_round_even_if_one_final_turn_remains(source):
    run = reviewed_run(
        source,
        {
            "lead": [batch(request()), batch(done())],
            "checker": [decision()],
            "editor": [decision("revise")],
        },
        max_requests=4,
    )
    run.step()
    run.step_wave()
    assert run.step()["status"] == "budget_exhausted"
    assert run.summary()["peer_review"]["status"] == "revise"
    assert not run.state["tasks"]["1"]["delivered"]
    assert run.state["budget"]["requests_used"] == 3


@pytest.mark.parametrize("submit_now", [True, False])
def test_ten_request_two_file_review_cutoff(source, submit_now):
    """Replay the call order only, with local text and scripted decisions."""
    reread = batch(call("read_text", path="story.md"), call("read_text", path="reply.txt"))
    scripts = {
        "lead": [
            batch(call("list_files")),
            batch(call("write_text", path="story.md", content="Already exists")),
            batch(call("update_text", path="story.md", content="Version two")),
            batch(call("write_text", path="reply.txt", content="Short reply")),
            batch(call("count_words", text="Short reply")),
            batch(call("count_words", text="Version two")),
            *([] if submit_now else [reread]),
            batch(request("story.md", "reply.txt")),
            batch(done()),
        ],
        "checker": [decision()],
        "editor": [decision()],
    }
    run = reviewed_run(source, scripts, max_requests=10)
    for _ in range(7):
        assert run.step_wave()[0]["status"] == "continue"
    run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    if submit_now:
        assert [r["status"] for r in run.step_wave()] == ["subtask_completed"] * 2
        assert run.step_wave()[0]["status"] == "delivered"
        review = run.summary()["peer_review"]
        assert review["status"] == "approved" and review["file_count"] == 2
        assert run.state["acceptance"]["1"]["verdict"] == "unreviewed"
        assert run.state["budget"]["requests_used"] == 10
    else:
        assert run.step_wave()[0]["status"] == "budget_exhausted"
        assert run.state["budget"]["requests_used"] == 7
        assert run.state["budget"]["exhausted_reason"] == "review_budget"
        assert not run.list_subtasks() and not run.state["tasks"]["1"]["delivered"]
        assert run.summary()["peer_review"]["decisions"] == {}
    for role in ("checker", "editor"):
        messages = json.dumps(run.state["agents"][role]["messages"])
        assert ("Version two" in messages) is submit_now
        assert ("Short reply" in messages) is submit_now
        assert "PRIVATE NOTES" not in messages


@pytest.mark.parametrize("length", [3250, 12000])
def test_long_private_review_keeps_last_correction_across_reload(source, length):
    note = "Start here. " + "x" * length + " Fix the last caption in story.md."
    run = reviewed_run(
        source,
        {
            "lead": [batch(request())],
            "checker": [decision()],
            "editor": [batch(call("finish_task", summary=note, review_decision="revise"))],
        },
    )
    run.step()
    run.step_wave()
    state = TeamRuntime.load(run.session_path).state
    (event,) = [e for e in state["event_log"] if e.get("review_decision") == "revise"]
    text = event["summary"]
    assert event["private"] and event["recipients"] == ["lead"]
    assert text.startswith("[Draft review: revise] Start here.")
    assert text.endswith("Fix the last caption in story.md.")
    assert len(text) <= peer_review.FEEDBACK_LIMIT
    if length < peer_review.FEEDBACK_LIMIT:
        assert text == "[Draft review: revise] " + note
    else:
        assert "omitted for length" in text
    assert any(
        m["content"].endswith(text)
        for m in state["agents"]["lead"]["messages"]
        if m["role"] == "user"
    )
    for who in ("checker", "clerk"):
        assert "last caption" not in json.dumps(state["agents"][who]["messages"])
