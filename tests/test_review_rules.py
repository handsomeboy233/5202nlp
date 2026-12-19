"""Offline checks for requester-defined file requirements and reviewer isolation."""

import json

import pytest
from test_audit_regression import SID, batch, call, done, make, provider
from test_audit_regression import source as source  # noqa: PLC0414
from test_peer_review import decision, request

from nlp_agents import evaluation, peer_review, review_rules, team_cli
from nlp_agents.team import TeamError, TeamRuntime
from nlp_agents.team_web import APIError, ChatApplication

FILES = {
    "bulletin.md": {"min_words": 4, "max_words": 5, "required_phrase": "training only"},
    "reply.txt": {"max_words": 3, "required_phrase": "training"},
}


@pytest.mark.parametrize(
    "bad",
    [
        [],
        {"3": FILES},
        {"1": {}},
        {"1": {"../draft.md": {}}},
        {"1": {".hidden.txt": {}}},
        {"1": {"draft.py": {}}},
        {"1": {"x\n.txt": {}}},
        {"1": {f"file{i}.md": {} for i in range(5)}},
        {"1": {"draft.md": {"min_words": True}}},
        {"1": {"draft.md": {"max_words": -1}}},
        {"1": {"draft.md": {"max_words": 2, "min_words": 3}}},
        {"1": {"draft.md": {"min_words": 9000}}},
        {"1": {"draft.md": {"min_words": 3.5}}},
        {"1": {"draft.md": {"required_phrase": ""}}},
        {"1": {"draft.md": {"required_phrase": "x\ny"}}},
        {"1": {"draft.md": {"required_phrase": "a.*z"}}},
        {"1": {"draft.md": {"typo": True}}},
    ],
)
def test_invalid_rules_rejected_before_session_creation(source, bad):
    with pytest.raises(TeamError, match="task IDs"):
        make(source, reviewers=["editor"], review_rules=bad)
    assert not (source.parent / "run/session.json").exists()


@pytest.mark.parametrize(
    ("text", "accepted"),
    [
        ("## FOR **Training** Only", True),
        ("Examples for TRAINING\nonly.", True),
        ("Examples for retraining only.", False),
        ("No label. <!-- training only -->", False),
        ("No label. [test](https://a.invalid/ 'training only')", False),
        ("No label. ![training only](image.png)", False),
        ("No label. `training only`", False),
        ("~~~\ntraining only\n~~~", False),
        ("training\n\nonly", False),
    ],
)
def test_phrase_needs_its_own_words_in_prose(text, accepted):
    files = {"x.md": {"required_phrase": "training only"}}
    texts = {"x.md": text}
    assert bool(review_rules.problems(files, texts, peer_review.file_counts(texts))) != accepted


def test_actionable_misses_do_not_distribute_drafts_or_consume_hops(source):
    scripts = {
        "lead": [
            batch(request("bulletin.md")),
            batch(request(*FILES)),
            batch(
                call("update_text", path="reply.txt", content="For TRAINING."),
                call("update_text", path="bulletin.md", content="# Example for **training only**"),
                request(*FILES),
            ),
            batch(done()),
        ],
        "editor": [decision()],
        "checker": [decision()],
    }
    rules = {"1": FILES, "2": {"later.md": {"required_phrase": "restricted"}}}
    run = make(source, scripts=scripts, reviewers=["editor", "checker"], review_rules=rules)
    run.start_task("1")
    lead = run.workspaces["lead"]
    lead.write_text("bulletin.md", "# Training only")
    lead.write_text("reply.txt", "Private text goes here")
    lead.write_text("notes.txt", "Extra confidential data")
    context = run._provider_messages("lead", item=run.state["queue"][0])[0]["content"]
    assert "training only" in context and "restricted" not in context
    assert run.step()["status"] == "continue"
    last = run.state["agents"]["lead"]["messages"][-1]
    assert json.loads(last["content"])["code"] == "review_file_set"
    assert run.step()["status"] == "continue"
    last = run.state["agents"]["lead"]["messages"][-1]
    report = json.loads(last["content"])
    assert report["code"] == "review_requirements"
    assert report["problems"]["bulletin.md"]["words_found"] == 2
    assert report["problems"]["reply.txt"]["words_found"] == 4
    assert report["problems"]["reply.txt"]["missing_phrase"] == "training"
    assert "Private text" not in last["content"]
    assert run.state["counters"]["delegation_hops"] == 0
    assert not any(e["type"] == "peer_review_requested" for e in run.state["event_log"])
    assert run.step()["status"] == "continue"
    run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    for item in run.state["queue"]:
        messages = str(run._provider_messages(item["recipient"], item=item))
        assert "training only" in messages and "restricted" not in messages
        assert "Extra confidential" not in messages and "Private text" not in messages
    assert "training only" not in str(run.state["agents"]["clerk"])
    assert [s["status"] for s in run.step_wave()] == ["subtask_completed"] * 2
    assert run.step()["status"] == "delivered"
    assert run.state["acceptance"]["1"]["verdict"] == "unreviewed"
    assert run.state["budget"]["requests_used"] == 6
    assert run.state["counters"]["delegation_hops"] == 2
    run.start_task("2")
    prompt = run._provider_messages("lead", item=run.state["queue"][0])[0]["content"]
    assert "restricted" in prompt and "training only" not in prompt


def test_changed_rules_invalidate_approval_and_reloaded_event_log(source):
    run = make(
        source,
        scripts={"lead": [batch(request("note.md"))], "checker": [decision()]},
        reviewers=["checker"],
        review_rules={"1": {"note.md": {"max_words": 5}}},
    )
    run.start_task("1")
    run.workspaces["lead"].write_text("note.md", "Example sentence.")
    run.step()
    run.step()
    assert run.summary()["peer_review"]["status"] == "approved"
    run.state["config"]["review_rules"]["1"]["note.md"]["max_words"] = 1
    assert run.summary()["peer_review"]["status"] == "stale"
    run.session_path.write_text(json.dumps(run.state))
    with pytest.raises(TeamError, match="review history"):
        TeamRuntime.load(run.session_path)


def test_legacy_review_without_rules_or_digest_resumes(source):
    run = make(
        source,
        scripts={"lead": [batch(request())], "checker": [decision()]},
        reviewers=["checker"],
    )
    run.start_task("1")
    run.workspaces["lead"].write_text("story.md", "Example.")
    run.step()
    run.step()
    del run.state["config"]["review_rules"]
    for event in run.state["event_log"]:
        event.pop("rules_sha256", None)
    run.session_path.write_text(json.dumps(run.state))
    assert TeamRuntime.load(run.session_path).summary()["peer_review"]["status"] == "approved"


def test_cli_loads_once_rejects_ambiguous_or_unreviewed_input(source, capsys):
    dest = source.parent / "cli.json"
    rules = source.parent / "rules.json"
    argv = [
        "init",
        "--session",
        str(dest),
        "--scenario-dir",
        str(source),
        "--scenario",
        SID,
        "--review-rules",
        str(rules),
    ]
    for data in ['{"1": {}, "1": {}}', "null", "{}", "a" * 8193, json.dumps({"1": FILES})]:
        rules.write_text(data)
        assert team_cli.main(argv) == 1 and not dest.exists()
        assert json.loads(capsys.readouterr().err)["code"] == "invalid_review_rules"
    assert team_cli.main(argv + ["--reviewer", "editor"]) == 0
    rules.unlink()
    assert TeamRuntime.load(dest).state["config"]["review_rules"] == {"1": FILES}


def test_web_rejects_invalid_rules_then_persists_only_the_review_configuration(source):
    app = ChatApplication(source, source.parent / "app", provider_factory=provider({}))
    body = {
        "profile": SID,
        "provider": "school",
        "task": "Write two drafts.",
        "review_rules": {"1": FILES},
    }
    with pytest.raises(APIError) as error:
        app.create_session(body)
    assert error.value.code == "invalid_review_rules" and not app.records
    snap = app.create_session(body | {"reviewers": ["editor"]})
    record = app.records[snap["id"]]
    assert TeamRuntime.load(record.session_path).state["config"]["review_rules"] == {"1": FILES}
    assert "training only" not in json.dumps(snap)


def _pause(source, *, rules=None, vote="approve", **limits):
    scripts = {
        "lead": [batch(call("write_text", path="reply.txt", content="For training.")), batch(done())],
        "editor": [decision(vote)],
        "checker": [decision()],
    }
    run = make(
        source, scripts=scripts, reviewers=["checker", "editor"], review_rules=rules, **limits
    )
    run.start_task("1")
    run.workspaces["lead"].write_text("bulletin.md", "Save this for training only")
    run.workspaces["lead"].write_text("notes.txt", "DO NOT SHARE")
    with pytest.raises(TeamError, match="paused lead"):
        run.queue_review("1")
    assert run.step()["status"] == "continue"
    assert run.step()["status"] == "budget_exhausted"
    return run, scripts


@pytest.mark.parametrize("limit", ["max_requests", "max_steps"])
def test_operator_can_queue_only_preset_files_once_after_missed_window(source, capsys, limit):
    run, scripts = _pause(source, rules={"1": FILES}, **{limit: 4})
    argv = ["queue-review", "--session", str(run.session_path), "--task-id", "1"]
    assert team_cli.main(argv) == 0
    assert sorted(json.loads(capsys.readouterr().out)["files"]) == sorted(FILES)
    assert team_cli.main(argv) == 1
    assert json.loads(capsys.readouterr().err)["code"] == "review_unavailable"
    run = TeamRuntime.load(run.session_path, provider_factory=provider(scripts))
    assert run.state["budget"]["requests_used"] == run.state["budget"]["steps_used"] == 1
    assert run.state["budget"][limit] == 4
    assert run.state["counters"]["delegation_hops"] == 2
    for role in ("checker", "editor", "clerk"):
        messages = json.dumps(run.state["agents"][role]["messages"])
        assert "DO NOT SHARE" not in messages
        assert ("For training." in messages) == (role != "clerk")
    assert run.summary()["peer_review"]["decisions"] == {}
    assert len(run.step_wave()) == 2
    assert run.step()["status"] == "delivered"
    assert run.state["budget"]["requests_used"] == 4
    assert run.state["acceptance"]["1"]["verdict"] == "unreviewed"
    report = evaluation.evaluate(source, [run.session_path])
    assert report["peer_review"]["operator_rounds"] == 1
    assert "queued by an operator: 1" in evaluation.render_markdown(report)


@pytest.mark.parametrize("case", ["no_rules", "missing_disclosure", "wrong_task"])
def test_operator_cannot_expand_review_scope_or_bypass_checks(source, case):
    run, _ = _pause(
        source,
        rules={} if case == "no_rules" else {"1": FILES},
        max_requests=4,
    )
    if case == "missing_disclosure":
        run.workspaces["lead"].update_text("reply.txt", "Private")
    before = run.session_path.read_bytes()
    with pytest.raises(TeamError):
        run.queue_review("2" if case == "wrong_task" else "1")
    assert run.session_path.read_bytes() == before
    assert not run.state["queue"] and not run.state["counters"]["delegation_hops"]


def test_operator_cannot_reuse_exhausted_delegations(source):
    scripts = {
        "lead": [
            batch(call("write_text", path="reply.txt", content="Training"), request("reply.txt")),
            batch(call("update_text", path="reply.txt", content="For training.")),
        ],
        "editor": [decision("revise")],
        "checker": [decision()],
    }
    run = make(
        source,
        scripts=scripts,
        reviewers=["checker", "editor"],
        review_rules={"1": {"reply.txt": FILES["reply.txt"]}},
        max_requests=7,
        max_hops=2,
    )
    run.start_task("1")
    assert run.step()["status"] == "continue"
    assert len(run.step_wave()) == 2
    assert run.step()["status"] == "continue"
    assert run.step()["status"] == "budget_exhausted"
    before = run.session_path.read_bytes()
    with pytest.raises(TeamError) as problem:
        run.queue_review("1")
    assert problem.value.code == "delegation_hops"
    assert run.state["counters"]["delegation_hops"] == 2
    assert run.session_path.read_bytes() == before


def test_operator_queued_review_cannot_override_reviewer_objection(source):
    run, _ = _pause(source, rules={"1": FILES}, vote="revise", max_requests=4)
    run.queue_review("1")
    assert len(run.step_wave()) == 2
    assert run.step()["status"] == "budget_exhausted"
    assert run.state["budget"]["requests_used"] == 3
    assert run.summary()["peer_review"]["status"] == "revise"
    assert not run.state["tasks"]["1"]["delivered"]
    with pytest.raises(TeamError, match="paused lead"):
        run.queue_review("1")


def test_operator_cannot_resubmit_unedited_files_after_a_revise_vote(source):
    scripts = {
        "lead": [batch(request("reply.txt"))],
        "editor": [decision("revise")],
        "checker": [decision()],
    }
    run = make(
        source,
        scripts=scripts,
        reviewers=["checker", "editor"],
        review_rules={"1": {"reply.txt": FILES["reply.txt"]}},
        max_requests=6,
    )
    run.start_task("1")
    run.workspaces["lead"].write_text("reply.txt", "Training.")
    run.step()
    run.step_wave()
    assert run.step()["status"] == "budget_exhausted"
    with pytest.raises(TeamError) as problem:
        run.queue_review("1")
    assert problem.value.code == "review_unchanged"
    assert run.state["counters"]["delegation_hops"] == 2


def test_guidance_only_mentions_a_phrase_when_a_file_requires_one():
    assert "required_phrase" not in review_rules.guidance(
        {"proposal.md": {"max_words": 500}, "table.md": {}}
    )
    mixed = {"post.md": {"required_phrase": "mock"}, "fees.md": {}}
    guidance = review_rules.guidance(mixed)
    assert "Where a file lists required_phrase" in guidance
    assert json.loads(guidance.splitlines()[-1]) == mixed
    assert review_rules.guidance({}) == ""


@pytest.mark.parametrize("rotate", [False, True])
def test_long_request_is_the_only_copy_and_survives_history_rotation(source, rotate):
    task_file = source / SID / "02_task_1.md"
    text = "Full prompt. " + ("mock portfolio. " * 70) + "Use the final assumption."
    task_file.write_text(task_file.read_text().replace("Library test 1", text))
    run = make(source, max_history_messages=4)
    run.start_task("1")
    item = run.state["queue"][0]
    run.send_human_message("Private instruction for checker", recipient="checker")
    if rotate:
        for i in range(6):
            run.send_human_message(f"Follow up {i}", recipient="lead")
    agent = run.state["agents"]["lead"]
    before = json.dumps(agent["messages"])
    messages = run._provider_messages("lead", item=item)
    assert "Full prompt." not in messages[0]["content"]
    assert messages[1] == {"role": "user", "content": "[Group task 1 from human]\n" + text}
    assert sum(text in (m["content"] or "") for m in messages) == 1
    assert "Private instruction for checker" not in json.dumps(messages)
    assert json.dumps(agent["messages"]) == before
