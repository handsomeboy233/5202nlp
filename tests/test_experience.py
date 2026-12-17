import copy
import json

import pytest

from nlp_agents import experience, team_cli
from nlp_agents.experience import ExperienceError, ExperienceStore
from nlp_agents.memory_transfer import MemoryTransferError, reuse_validated_memory
from nlp_agents.providers import ProviderError
from nlp_agents.team import ScriptedTeamProvider, TeamError, TeamRuntime, team_tool_definitions


def test_candidate_tool_advertises_the_same_limits_as_storage():
    definitions = {tool["function"]["name"]: tool["function"] for tool in team_tool_definitions(None)}
    fields = definitions["remember_experience"]["parameters"]["properties"]
    assert fields["lesson"]["maxLength"] == experience.MAX_LESSON_CHARS
    for name, length, count in (
        ("keywords", experience.MAX_KEYWORD_CHARS, experience.MAX_KEYWORDS),
        ("evidence", experience.MAX_EVIDENCE_CHARS, experience.MAX_EVIDENCE_ITEMS),
    ):
        assert fields[name]["items"]["maxLength"] == length
        assert fields[name]["minItems"] == 1 and fields[name]["maxItems"] == count


class FakeSandbox:
    image = "fake:latest"

    def __init__(self, workspace):
        self.workspace = workspace

    def run(self, code):
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False}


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


def remember(call_id="m1", lesson="Use a compact checklist.", keywords=None):
    return call(
        call_id,
        "remember_experience",
        lesson=lesson,
        keywords=keywords or ["synthetic"],
        evidence=["synthetic task observation"],
    )


class Factory:
    def __init__(self, scripts):
        self.scripts = scripts
        self.seen = []

    def __call__(self, agent_id, state, budget):
        inner = ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)
        seen = self.seen

        class RecordingProvider:
            def respond(self, messages, tools):
                seen.append(copy.deepcopy(messages))
                return inner.respond(messages, tools)

        return RecordingProvider()


def new_runtime(tmp_path, scenario_root, scripts, **kwargs):
    factory = Factory(scripts)
    runtime = TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=factory,
        sandbox_factory=FakeSandbox,
        **kwargs,
    )
    return runtime, factory


def load_runtime(tmp_path, scenario_root, scripts):
    factory = Factory(scripts)
    runtime = TeamRuntime.load(
        tmp_path / "runs" / "session.json",
        provider_factory=factory,
        sandbox_factory=FakeSandbox,
    )
    return runtime, factory


SCRIPTS = {
    "lead": [
        assistant(calls=[remember(), call("f1", "finish_task", summary="Synthetic task 1.")]),
        assistant(calls=[call("f2", "finish_task", summary="Synthetic task 2.")]),
    ]
}


def test_memory_promotion_reload_retrieval_and_revocation(tmp_path, scenario_root):
    runtime, _ = new_runtime(tmp_path, scenario_root, SCRIPTS)
    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"

    listed = runtime.list_memories("lead")
    assert listed["counts"] == {"candidate": 1, "validated": 0, "revoked": 0}
    memory_id = listed["records"][0]["id"]
    assert runtime.memory_store("lead").search("synthetic task") == []

    with pytest.raises(TeamError) as unreviewed:
        runtime.validate_memory("lead", memory_id, "human checked the artifact")
    assert unreviewed.value.code == "memory_source_unreviewed"

    accepted = runtime.accept_task("1", "Human inspected the delivered artifact.")
    assert accepted["verdict"] == "accepted"
    assert accepted["execution_status"] == "delivered"
    assert runtime.state["tasks"]["1"]["status"] == "delivered"
    assert runtime.state["tasks"]["1"]["human_acceptance"] == "unverified"

    validated = runtime.validate_memory("lead", memory_id, "Human checked task 1 evidence.")
    assert validated["status"] == "validated"
    assert validated["validation_evidence"] == "Human checked task 1 evidence."

    resumed, factory = load_runtime(tmp_path, scenario_root, SCRIPTS)
    assert resumed.memory_store("lead").search("synthetic task")[0]["id"] == memory_id
    resumed.start_task("2")
    assert resumed.step()["status"] == "delivered"
    first_prompt = factory.seen[-1][0]["content"]
    assert "Validated private experience for this role only" in first_prompt
    assert "Use a compact checklist." in first_prompt
    for agent_id, agent in resumed.state["agents"].items():
        if agent_id != "lead":
            assert all(
                "Use a compact checklist." not in str(message.get("content"))
                for message in agent["messages"]
            )
    assert all(
        "Use a compact checklist." not in str(message.get("content"))
        for message in resumed.state["agents"]["lead"]["messages"]
    )
    assert "Use a compact checklist." not in json.dumps(resumed.state["event_log"])

    revoked = resumed.revoke_memory("lead", memory_id, "Superseded by a later lesson.")
    assert revoked["status"] == "revoked"
    assert resumed.memory_store("lead").search("synthetic task") == []
    reloaded, _ = load_runtime(tmp_path, scenario_root, SCRIPTS)
    assert reloaded.list_memories("lead")["counts"]["revoked"] == 1


def test_reuse_validated_memory_is_role_scoped_idempotent_and_private(tmp_path, scenario_root):
    def create(path):
        return TeamRuntime.create(
            path / "session.json",
            scenario_root,
            "scenario_1_software_engineering",
            provider_name="scripted",
            sandbox_factory=FakeSandbox,
        )

    source = create(tmp_path / "source")
    target = create(tmp_path / "target")
    lead = source.memory_store("lead")
    first = lead.add_candidate(
        source_task_id="1",
        lesson="Lead-only validated lesson.",
        keywords=["checklist"],
        evidence=["human observed the artifact"],
    )
    lead.validate(first["id"], "Human accepted task 1.")
    second = lead.add_candidate(
        source_task_id="1",
        lesson="Another lead lesson without explicit origin.",
        keywords=["review"],
        evidence=["human observed the review"],
    )
    lead.validate(second["id"], "Human accepted task 1 again.")
    lead.add_candidate(
        source_task_id="1",
        lesson="Unapproved candidate must not move.",
        keywords=["candidate"],
        evidence=["model proposal"],
    )
    dev = source.memory_store("dev")
    dev_record = dev.add_candidate(
        source_task_id="1",
        lesson="Developer lesson stays with the developer.",
        keywords=["implementation"],
        evidence=["human observed the code"],
    )
    dev.validate(dev_record["id"], "Human accepted the developer artifact.")

    data = lead.load()
    stored = next(record for record in data["records"] if record["id"] == first["id"])
    stored["source_session_id"] = "ultimate-origin"
    stored["dialogue"] = [{"role": "user", "content": "private dialogue"}]
    stored["files"] = [{"path": "private.txt"}]
    lead.save(data)
    source_records = copy.deepcopy(lead.records())
    target_state = copy.deepcopy(target.state)

    counts = reuse_validated_memory(source, target, agent_id="lead")
    assert counts == {"lead": 2}
    copied = target.memory_store("lead").records()
    assert len(copied) == 2
    assert {record["id"] for record in copied} == {first["id"], second["id"]}
    assert (
        next(record for record in copied if record["id"] == first["id"])["source_session_id"]
        == "ultimate-origin"
    )
    assert (
        next(record for record in copied if record["id"] == second["id"])["source_session_id"]
        == source.state["session_id"]
    )
    assert all(record["status"] == "validated" for record in copied)
    assert all("dialogue" not in record and "files" not in record for record in copied)
    assert target.memory_store("dev").records() == []
    assert target.state == target_state
    assert lead.records() == source_records

    assert reuse_validated_memory(source, target, agent_id="lead") == {"lead": 0}
    assert len(target.memory_store("lead").records()) == 2


def test_reuse_validated_memory_requires_exact_scenario_role_and_prompt(tmp_path, scenario_root):
    def create(path, scenario_id):
        return TeamRuntime.create(
            path / "session.json",
            scenario_root,
            scenario_id,
            provider_name="scripted",
            sandbox_factory=FakeSandbox,
        )

    source = create(tmp_path / "source", "scenario_1_software_engineering")
    other_scenario = create(tmp_path / "other", "scenario_2_newsroom")
    with pytest.raises(MemoryTransferError) as wrong_scenario:
        reuse_validated_memory(source, other_scenario)
    assert wrong_scenario.value.code == "memory_scenario_mismatch"

    target = create(tmp_path / "target", "scenario_1_software_engineering")
    target.state["scenario"]["roles"][0]["prompt"] = "A different role prompt."
    with pytest.raises(MemoryTransferError) as wrong_role:
        reuse_validated_memory(source, target, agent_id="lead")
    assert wrong_role.value.code == "memory_role_mismatch"
    assert target.memory_store("lead").records() == []

    with pytest.raises(MemoryTransferError) as same_directory:
        reuse_validated_memory(source, source)
    assert same_directory.value.code == "memory_directory_conflict"


def test_acceptance_requires_delivery_and_evidence_without_rewriting_status(
    tmp_path, scenario_root
):
    runtime, _ = new_runtime(tmp_path, scenario_root, SCRIPTS)
    with pytest.raises(TeamError) as pending:
        runtime.accept_task("1", "evidence")
    assert pending.value.code == "task_not_delivered"

    runtime.start_task("1")
    with pytest.raises(TeamError) as running:
        runtime.accept_task("1", "evidence")
    assert running.value.code == "task_not_delivered"

    runtime.step()
    with pytest.raises(TeamError) as missing:
        runtime.accept_task("1", "   ")
    assert missing.value.code == "invalid_evidence"

    runtime.accept_task("1", "Human evidence for task 1.")
    summary = runtime.summary()
    assert summary["tasks"]["1"]["status"] == "delivered"
    assert summary["tasks"]["1"]["delivered"] is True
    assert summary["tasks"]["1"]["verdict"] == "accepted"
    assert summary["acceptance_counts"] == {
        "accepted": 1,
        "rejected": 0,
        "unreviewed": 1,
        "denominator": 2,
    }
    runtime.start_task("2")
    runtime.step()
    with pytest.raises(TeamError) as rejected_missing:
        runtime.reject_task("2", "")
    assert rejected_missing.value.code == "invalid_reason"


def test_rejected_source_allows_failure_learning_only_after_human_evidence(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    remember(lesson="Avoid claiming success without a checked artifact."),
                    call("f1", "finish_task", summary="Synthetic task 1."),
                ]
            )
        ]
    }
    runtime, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    runtime.step()
    memory_id = runtime.list_memories("lead")["records"][0]["id"]

    with pytest.raises(TeamError) as unreviewed:
        runtime.validate_memory("lead", memory_id, "human checked the failure")
    assert unreviewed.value.code == "memory_source_unreviewed"

    runtime.reject_task("1", "Actual failure: the artifact omitted the required check.")
    validated = runtime.validate_memory("lead", memory_id, "Human confirmed the failure.")
    assert validated["status"] == "validated"
    assert runtime.state["acceptance"]["1"]["verdict"] == "rejected"
    assert runtime.state["tasks"]["1"]["status"] == "delivered"


def test_budget_exhausted_task_cannot_be_accepted(tmp_path, scenario_root):
    class FailingProvider:
        def respond(self, messages, tools):
            raise ProviderError("synthetic transport failure")

    runtime = TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=lambda agent_id, state, budget: FailingProvider(),
        sandbox_factory=FakeSandbox,
        max_requests=1,
        max_steps=2,
    )
    runtime.start_task("1")
    assert runtime.step()["status"] == "budget_exhausted"
    with pytest.raises(TeamError) as blocked:
        runtime.accept_task("1", "evidence")
    assert blocked.value.code == "task_not_delivered"


def test_corrupt_schema_and_symlink_memory_paths_are_rejected(tmp_path):
    store = ExperienceStore(tmp_path / "memory", "lead")
    store.add_candidate(
        source_task_id="1", lesson="A lesson.", keywords=["alpha"], evidence=["note"]
    )
    store.path.write_text("{not json", encoding="utf-8")
    with pytest.raises(ExperienceError) as corrupt:
        store.load()
    assert corrupt.value.code == "invalid_experience"

    data = {
        "schema_version": 99,
        "agent_id": "lead",
        "records": [],
    }
    store.path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ExperienceError) as schema:
        store.load()
    assert schema.value.code == "unsupported_schema"

    outside = tmp_path / "outside.json"
    outside.write_text("{}", encoding="utf-8")
    root = tmp_path / "linked"
    root.mkdir()
    (root / "lead.json").symlink_to(outside)
    with pytest.raises(ExperienceError) as file_link:
        ExperienceStore(root, "lead")
    assert file_link.value.code == "symlink_escape"

    target = tmp_path / "target"
    target.mkdir()
    root_link = tmp_path / "root-link"
    root_link.symlink_to(target, target_is_directory=True)
    with pytest.raises(ExperienceError) as root_link_error:
        ExperienceStore(root_link, "lead")
    assert root_link_error.value.code == "symlink_escape"


def test_old_v1_session_without_acceptance_defaults_to_unreviewed(tmp_path, scenario_root):
    new_runtime(tmp_path, scenario_root, SCRIPTS)
    path = tmp_path / "runs" / "session.json"
    state = json.loads(path.read_text(encoding="utf-8"))
    del state["acceptance"]
    path.write_text(json.dumps(state), encoding="utf-8")
    resumed = TeamRuntime.load(path)
    assert resumed.state["acceptance"]["1"]["verdict"] == "unreviewed"
    assert resumed.state["acceptance"]["2"]["verdict"] == "unreviewed"
    assert resumed.state["tasks"]["1"]["status"] == "pending"


def test_store_is_private_and_cli_accept_validate_revoke(tmp_path, scenario_root, capsys):
    store = ExperienceStore(tmp_path / "memory", "lead")
    record = store.add_candidate(
        source_task_id="1", lesson="Lead-only lesson.", keywords=["alpha"], evidence=["note"]
    )
    dev_store = ExperienceStore(tmp_path / "memory", "dev")
    assert dev_store.records() == []
    with pytest.raises(ExperienceError) as wrong_agent:
        dev_store.get(record["id"])
    assert wrong_agent.value.code == "unknown_memory"

    script = tmp_path / "script.json"
    script.write_text(
        json.dumps(
            {
                "agents": {
                    "lead": [
                        assistant(
                            calls=[
                                remember(lesson="CLI promoted lesson.", keywords=["synthetic"]),
                                call("f1", "finish_task", summary="Synthetic CLI task."),
                            ]
                        )
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    session = tmp_path / "runs" / "cli.json"
    assert (
        team_cli.main(
            [
                "init",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_1_software_engineering",
                "--session",
                str(session),
                "--script-file",
                str(script),
            ]
        )
        == 0
    )
    capsys.readouterr()
    assert team_cli.main(["start-task", "--session", str(session), "--task", "1"]) == 0
    capsys.readouterr()
    assert team_cli.main(["run", "--session", str(session)]) == 0
    capsys.readouterr()

    assert team_cli.main(["memory", "list", "--session", str(session), "--agent-id", "lead"]) == 0
    listed = json.loads(capsys.readouterr().out)
    memory_id = listed["records"][0]["id"]
    assert (
        team_cli.main(
            [
                "accept-task",
                "--session",
                str(session),
                "--task-id",
                "1",
                "--evidence",
                "Human checked the CLI artifact.",
            ]
        )
        == 0
    )
    accepted = json.loads(capsys.readouterr().out)
    assert accepted["verdict"] == "accepted"
    assert (
        team_cli.main(
            [
                "memory",
                "validate",
                "--session",
                str(session),
                "--agent-id",
                "lead",
                "--memory-id",
                memory_id,
                "--evidence",
                "Human read the CLI output.",
            ]
        )
        == 0
    )
    validated = json.loads(capsys.readouterr().out)
    assert validated["status"] == "validated"
    assert (
        team_cli.main(
            [
                "memory",
                "revoke",
                "--session",
                str(session),
                "--agent-id",
                "lead",
                "--memory-id",
                memory_id,
                "--reason",
                "Superseded.",
            ]
        )
        == 0
    )
    revoked = json.loads(capsys.readouterr().out)
    assert revoked["status"] == "revoked"
    reloaded = TeamRuntime.load(session)
    assert reloaded.state["acceptance"]["1"]["verdict"] == "accepted"
    assert reloaded.state["tasks"]["1"]["status"] == "delivered"
    exported = tmp_path / "export.md"
    text = reloaded.export_markdown(exported)
    assert "Accepted: 1 / 2" in text
    assert "Rejected: 0 / 2" in text
    assert "Unreviewed: 1 / 2" in text
    assert "not an official completion rate" in text


@pytest.mark.parametrize(
    "keyword,query,match",
    [
        ("room booking", "Book a hotel room", False),
        ("room booking", "room\nbooking", False),
        ("room booking", "ROOM-BOOKING", True),
        ("AI safety", "General safety guidance", False),
        ("AI safety", "AI safety checklist", True),
        ("AI safety", "AI safetybelt", False),
        ("C++", "Write a C module", False),
        ("C++", "Check the C++ module", True),
        ("AI", "Repair a chair", False),
        ("会议室", "预订会议室后再检查时间", True),
        ("ＡＩ检查", "用AI检查文稿", True),
        ("ＡＩ检查", "用AI做无关的事", False),
    ],
)
def test_experience_phrase_matches(tmp_path, keyword, query, match):
    store = ExperienceStore(tmp_path, "reviewer")
    entry = store.add_candidate(
        source_task_id="1", lesson="Guidance", keywords=[keyword], evidence=["fixture"]
    )
    store.validate(entry["id"], "reviewed")
    assert bool(store.search(query)) is match


def test_specific_then_recent_validated_lesson_wins_a_tie(tmp_path):
    store = ExperienceStore(tmp_path, "reviewer")
    for label, keyword in [("old", "room booking"), ("new", "room booking"), ("broad", "booking")]:
        item = store.add_candidate(
            source_task_id="1", lesson=label, keywords=[keyword], evidence=["fixture"]
        )
        store.validate(item["id"], "reviewed")
    lessons = store.search("review room booking")
    assert [r["lesson"] for r in lessons] == ["new", "old", "broad"]
    store.revoke(lessons[0]["id"], "outdated")
    assert store.search("room booking", 1)[0]["lesson"] == "old"


@pytest.mark.parametrize(
    "damage",
    [
        {"status": []},
        {"validation_evidence": " \t "},
        {"validation_evidence": "x" * 401},
        {"validated_at": "not a timestamp"},
        {"created_at": "unknown"},
        {"validated_at": "2026-12-13"},
        {"validated_at": "2026-12-13T10:00:00"},
        {"created_at": "2026-12-13T09:00:00+08:00", "validated_at": "2026-12-13T00:59:59Z"},
        {"validated_at": None},
        {"revoked_at": "2026-12-01T00:00:00+08:00"},
        {"revocation_reason": "manually withdrawn"},
    ],
)
def test_damaged_validation_does_not_enter_prompts_or_other_sessions(
    tmp_path, scenario_root, damage
):
    source, _ = new_runtime(tmp_path / "source", scenario_root, SCRIPTS)
    target, _ = new_runtime(tmp_path / "target", scenario_root, SCRIPTS)
    store = source.memory_store("lead")
    item = store.add_candidate(
        source_task_id="1", lesson="private guidance", keywords=["trigger"], evidence=["error"]
    )
    store.validate(item["id"], "reviewer confirmed")
    data = store.load()
    data["records"][0].update(damage)
    store.path.write_text(json.dumps(data))
    with pytest.raises(ExperienceError) as rejected:
        store.search("trigger")
    assert rejected.value.code == "invalid_experience"
    with pytest.raises(ExperienceError):
        reuse_validated_memory(source, target, "lead")
    assert target.memory_store("lead").records() == []


def test_review_time_order_respects_offsets_and_allows_equal_instants(tmp_path):
    store = ExperienceStore(tmp_path, "lead")
    item = store.add_candidate(
        source_task_id="1", lesson="checked", keywords=["trigger"], evidence="observation"
    )
    store.validate(item["id"], "checked")
    data = store.load()
    data["records"][0].update(
        created_at="2026-12-13T09:00:00+08:00", validated_at="2026-12-13T01:00:00Z"
    )
    store.save(data)
    assert [r["id"] for r in store.search("trigger")] == [item["id"]]
