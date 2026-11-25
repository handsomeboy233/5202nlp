import copy
import hashlib
import json
import threading

import pytest

from nlp_agents.providers import ProviderError
from nlp_agents.scenario import load_scenario
from nlp_agents.team import (
    ScriptedTeamProvider,
    TeamError,
    TeamRuntime,
    _valid_tool_history,
    team_tool_definitions,
)


class FakeSandbox:
    image = "fake:latest"

    def __init__(self, workspace, calls):
        self.workspace = workspace
        self.calls = calls

    def run(self, code):
        self.calls.append(code)
        return {
            "image": self.image,
            "exit_code": 0,
            "stdout": "fake sandbox executed\n",
            "stderr": "",
            "timed_out": False,
            "truncated": False,
            "ok": True,
        }


class ArithmeticSandbox(FakeSandbox):
    def run(self, code):
        self.calls.append(code)
        return {
            "image": self.image,
            "exit_code": 0,
            "stdout": "7\n",
            "stderr": "",
            "timed_out": False,
            "truncated": False,
            "ok": True,
        }


class SandboxBook:
    def __init__(self):
        self.calls = []

    def factory(self, workspace):
        return FakeSandbox(workspace, self.calls)


class ArithmeticBook(SandboxBook):
    def factory(self, workspace):
        return ArithmeticSandbox(workspace, self.calls)


class ProviderFactory:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = []

    def __call__(self, agent_id, state, budget):
        self.calls.append(agent_id)
        return ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)


class BarrierProvider(ScriptedTeamProvider):
    def __init__(self, agent_id, responses, state, barrier):
        super().__init__(agent_id, responses, state)
        self.barrier = barrier

    def respond(self, messages, tools):
        self.barrier.wait(timeout=5)
        return super().respond(messages, tools)


class WaveProviderFactory(ProviderFactory):
    def __init__(self, scripts, wave_agents=("dev", "qa")):
        super().__init__(scripts)
        self.wave_agents = frozenset(wave_agents)
        self.barrier = threading.Barrier(len(self.wave_agents))
        self.wave_budgets = []
        self.wave_providers = []

    def __call__(self, agent_id, state, budget):
        self.calls.append(agent_id)
        if agent_id in self.wave_agents and budget.max_calls == 1:
            provider = BarrierProvider(
                agent_id, self.scripts.get(agent_id, []), state, self.barrier
            )
            self.wave_budgets.append(budget)
            self.wave_providers.append(provider)
            return provider
        return ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)


def assert_strict_provider_messages(messages):
    """Assert an assistant tool batch is immediately followed by its results."""
    pending = set()
    for message in messages:
        role = message.get("role")
        if pending:
            assert role == "tool", f"expected tool results for {sorted(pending)}, got {role}"
            call_id = message.get("tool_call_id")
            assert call_id in pending, f"unexpected or duplicate tool result {call_id}"
            pending.remove(call_id)
            continue
        assert role != "tool", "provider history began with an orphan tool message"
        if role == "assistant":
            calls = message.get("tool_calls") or []
            call_ids = [item.get("id") for item in calls]
            assert all(isinstance(call_id, str) and call_id for call_id in call_ids)
            assert len(call_ids) == len(set(call_ids))
            pending = set(call_ids)
    assert not pending


class ValidatingProvider(ScriptedTeamProvider):
    def respond(self, messages, tools):
        assert_strict_provider_messages(messages)
        self.bound_messages = copy.deepcopy(messages)
        return super().respond(messages, tools)


class ValidatingProviderFactory(ProviderFactory):
    def __call__(self, agent_id, state, budget):
        self.calls.append(agent_id)
        return ValidatingProvider(agent_id, self.scripts.get(agent_id, []), state)


class FailingProvider:
    def respond(self, messages, tools):
        raise ProviderError("sanitized transport failure")


def call(call_id, name, **arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def assistant(content=None, calls=None, **extra):
    payload = {"role": "assistant", "content": content}
    if calls:
        payload["tool_calls"] = calls
    payload.update(extra)
    return payload


def new_runtime(
    tmp_path,
    scenario_root,
    scripts,
    *,
    approval=False,
    max_requests=12,
    max_steps=24,
    max_history_messages=40,
    book=None,
    provider_factory=None,
):
    book = book or SandboxBook()
    factory = provider_factory or ProviderFactory(scripts)
    runtime = TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=factory,
        sandbox_factory=book.factory,
        require_execution_approval=approval,
        max_requests=max_requests,
        max_steps=max_steps,
        max_history_messages=max_history_messages,
    )
    return runtime, factory, book


def load_runtime(tmp_path, scenario_root, scripts, *, approval=False):
    book = SandboxBook()
    factory = ProviderFactory(scripts)
    runtime = TeamRuntime.load(
        tmp_path / "runs" / "session.json",
        provider_factory=factory,
        sandbox_factory=book.factory,
    )
    if runtime.state["config"]["require_execution_approval"] != approval:
        raise AssertionError("approval configuration did not persist")
    return runtime, factory, book


def test_init_persists_four_roles_schema_and_no_provider_objects(tmp_path, scenario_root):
    scripts = {"lead": [assistant("Hello")]}
    runtime, factory, book = new_runtime(tmp_path, scenario_root, scripts)

    assert runtime.state["schema_version"] == 1
    assert set(runtime.state["agents"]) == {"lead", "dev", "qa", "release"}
    assert set(runtime.workspaces) == {"lead", "dev", "qa", "release"}
    assert set(runtime.sandboxes) == {"lead", "dev", "qa", "release"}
    assert runtime.state["scenario"]["scenario_id"] == "scenario_1_software_engineering"
    assert runtime.state["tasks"]["1"]["status"] == "pending"
    assert runtime.state["tasks"]["1"]["delivered"] is False
    assert runtime.state["tasks"]["1"]["human_acceptance"] == "unverified"

    raw = (tmp_path / "runs" / "session.json").read_text(encoding="utf-8")
    assert "ScriptedTeamProvider" not in raw
    assert "FakeSandbox" not in raw
    assert "api_key" not in raw
    assert "Authorization" not in raw
    persisted = json.loads(raw)
    assert persisted["agents"]["lead"]["role"] == "Technical Lead"
    assert persisted["agents"]["lead"]["prompt"].startswith("Synthetic role prompt")
    assert factory.calls == []
    assert book.calls == []


def test_task1_and_task2_share_session_roles_history_and_workspaces(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("w1", "write_text", path="artifact.md", content="task one"),
                    call("f1", "finish_task", summary="Synthetic task 1 delivered."),
                ]
            ),
            assistant(calls=[call("f2", "finish_task", summary="Synthetic task 2 delivered.")]),
        ]
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    session_id = runtime.state["session_id"]
    scenario = load_scenario(scenario_root, "scenario_1_software_engineering")

    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"
    assert runtime.state["tasks"]["1"]["delivered"] is True
    assert runtime.state["tasks"]["1"]["human_acceptance"] == "unverified"
    first_history = len(runtime.state["agents"]["lead"]["messages"])
    workspace_path = runtime.workspaces["lead"].agent_dir
    assert runtime.workspaces["lead"].read_text("artifact.md")["content"] == "task one"

    runtime.start_task("2")
    assert runtime.state["session_id"] == session_id
    assert runtime.workspaces["lead"].agent_dir == workspace_path
    history = runtime.state["agents"]["lead"]["messages"]
    assert len(history) > first_history
    assert any(scenario.tasks[0].text in str(message.get("content")) for message in history)
    assert any(scenario.tasks[1].text in str(message.get("content")) for message in history)
    assert runtime.workspaces["lead"].read_text("artifact.md")["content"] == "task one"

    assert runtime.step()["status"] == "delivered"
    assert runtime.state["tasks"]["2"]["delivered"] is True
    assert runtime.state["tasks"]["2"]["summary"] == "Synthetic task 2 delivered."


def test_scripted_model_builds_python_in_two_chunks_then_sandbox_runs_it(tmp_path, scenario_root):
    first = "def add(a, b):\n    return a + b\n\n"
    second = "if __name__ == '__main__':\n    print(add(2, 5))\n"
    first_hash = hashlib.sha256(first.encode("utf-8")).hexdigest()
    scripts = {
        "lead": [
            assistant(calls=[call("w1", "write_python", path="arithmetic.py", content=first)]),
            assistant(
                calls=[
                    call(
                        "a1",
                        "append_python",
                        path="arithmetic.py",
                        content=second,
                        expected_sha256=first_hash,
                    )
                ]
            ),
            assistant(
                calls=[
                    call(
                        "e1",
                        "execute_python",
                        code="import arithmetic\nprint(arithmetic.add(3, 4))",
                    ),
                    call("f1", "finish_task", summary="Tiny arithmetic utility delivered."),
                ]
            ),
        ]
    }
    runtime, factory, book = new_runtime(tmp_path, scenario_root, scripts, book=ArithmeticBook())
    names = {
        definition["function"]["name"]
        for definition in team_tool_definitions(runtime.sandboxes["lead"])
    }
    assert {"read_python", "write_python", "append_python", "execute_python"} <= names
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "delivered"
    assert runtime.workspaces["lead"].read_python("arithmetic.py")["content"] == first + second
    assert book.calls == ["import arithmetic\nprint(arithmetic.add(3, 4))"]
    assert factory.calls == ["lead"]
    observations = [
        json.loads(message["content"])
        for message in runtime.state["agents"]["lead"]["messages"]
        if message.get("role") == "tool"
    ]
    assert any(item.get("sha256") == first_hash for item in observations)
    assert any(item.get("stdout") == "7\n" for item in observations)
    assert runtime.state["tasks"]["1"]["summary"] == "Tiny arithmetic utility delivered."


def tool_observations(runtime, agent_id):
    return [
        json.loads(message["content"])
        for message in runtime.state["agents"][agent_id]["messages"]
        if message.get("role") == "tool"
    ]


def test_artifact_publish_import_python_across_roles_and_restart(tmp_path, scenario_root):
    runtime, _, _ = new_runtime(tmp_path, scenario_root, {})
    runtime.start_task("1")
    first = "def add(a, b):\n    return a + b\n# ARTIFACT-SOURCE-MARKER\n"
    padding = ["# padding line for a whole-file transfer\n"] * 100
    created = runtime.workspaces["dev"].write_python("tiny_math.py", first)
    for start in range(0, len(padding), 60):
        created = runtime.workspaces["dev"].append_python(
            "tiny_math.py",
            "".join(padding[start : start + 60]),
            expected_sha256=created["sha256"],
        )
    source = first + "".join(padding)
    assert created["size_bytes"] > 4096

    runtime._process_batch(
        "dev",
        "1",
        [
            call(
                "p1",
                "publish_artifact",
                path="tiny_math.py",
                recipients=["qa", "qa"],
            )
        ],
    )
    runtime._save()
    published = tool_observations(runtime, "dev")[-1]
    artifact_id = published["artifact_id"]
    assert published["owner"] == "dev"
    assert published["task_id"] == "1"
    assert published["path"] == "tiny_math.py"
    assert published["recipients"] == ["qa"]
    assert published["sha256"] == created["sha256"]
    assert "content" not in published
    assert "ARTIFACT-SOURCE-MARKER" not in json.dumps(runtime.state["event_log"])
    assert "ARTIFACT-SOURCE-MARKER" not in json.dumps(runtime.summary()["artifacts"])

    snapshot = runtime.service_root / "artifacts" / f"{artifact_id}.py"
    assert snapshot.read_bytes() == source.encode("utf-8")
    assert not snapshot.is_relative_to(runtime.workspaces["dev"].agent_dir)
    assert runtime.state["artifacts"][artifact_id]["recipients"] == ["qa"]

    loaded, _, _ = load_runtime(tmp_path, scenario_root, {})
    assert loaded.state["artifacts"] == runtime.state["artifacts"]
    before_files = loaded.workspaces["qa"].list_files()["files"]
    for unauthorized in ("release", "dev"):
        loaded._process_batch(
            unauthorized,
            "1",
            [
                call(
                    "u1",
                    "import_artifact",
                    artifact_id=artifact_id,
                    destination="stolen.py",
                )
            ],
        )
        assert tool_observations(loaded, unauthorized)[-1]["code"] == ("unauthorized_artifact")
    assert loaded.workspaces["qa"].list_files()["files"] == before_files

    loaded._process_batch(
        "qa",
        "1",
        [
            call(
                "i1",
                "import_artifact",
                artifact_id=artifact_id,
                destination="imports/tiny_math.py",
            )
        ],
    )
    imported = tool_observations(loaded, "qa")[-1]
    assert imported["destination"] == "imports/tiny_math.py"
    assert imported["sha256"] == created["sha256"]
    assert imported["created"] is True
    assert imported["idempotent"] is False
    assert loaded.workspaces["qa"].read_python("imports/tiny_math.py")["content"] == source
    assert loaded.workspaces["dev"].read_python("tiny_math.py")["content"] == source

    loaded._process_batch(
        "qa",
        "1",
        [
            call(
                "i2",
                "import_artifact",
                artifact_id=artifact_id,
                destination="imports/tiny_math.py",
            )
        ],
    )
    repeated = tool_observations(loaded, "qa")[-1]
    assert repeated["idempotent"] is True
    assert repeated["created"] is False
    assert loaded.workspaces["qa"].read_python("imports/tiny_math.py")["content"] == source
    assert loaded.workspaces["dev"].read_python("tiny_math.py")["content"] == source


def test_artifact_transfer_rejects_tamper_symlink_traversal_type_size_and_overwrite(
    tmp_path, scenario_root
):
    runtime, _, _ = new_runtime(tmp_path, scenario_root, {})
    runtime.start_task("1")
    runtime.workspaces["dev"].write_python("tiny.py", "value = 7\n")

    runtime._process_batch(
        "dev",
        "1",
        [call("p1", "publish_artifact", path="tiny.py", recipients=["qa"])],
    )
    runtime._save()
    published = tool_observations(runtime, "dev")[-1]
    artifact_id = published["artifact_id"]
    snapshot = runtime.service_root / "artifacts" / f"{artifact_id}.py"

    snapshot.chmod(0o600)
    snapshot.write_bytes(b"value = 999\n")
    runtime._process_batch(
        "qa",
        "1",
        [call("i1", "import_artifact", artifact_id=artifact_id, destination="copy.py")],
    )
    assert tool_observations(runtime, "qa")[-1]["code"] == "artifact_integrity"
    assert runtime.workspaces["qa"].list_files()["files"] == []

    snapshot.write_bytes(b"value = 7\n")
    snapshot.chmod(0o444)
    outside = tmp_path / "outside.py"
    outside.write_text("outside = True\n", encoding="utf-8")
    (runtime.workspaces["qa"].agent_dir / "linked").symlink_to(tmp_path, target_is_directory=True)
    (runtime.workspaces["qa"].agent_dir / "file-link.py").symlink_to(outside)
    cases = [
        ({"destination": "../escape.py"}, "path_escape"),
        ({"destination": "imports/.hidden.py"}, "hidden_path"),
        ({"destination": "copy.txt"}, "artifact_type_mismatch"),
        ({"destination": "linked/copy.py"}, "symlink_escape"),
        ({"destination": "file-link.py"}, "symlink_escape"),
    ]
    for index, (arguments, code) in enumerate(cases):
        runtime._process_batch(
            "qa",
            "1",
            [
                call(
                    f"bad-{index}",
                    "import_artifact",
                    artifact_id=artifact_id,
                    **arguments,
                )
            ],
        )
        assert tool_observations(runtime, "qa")[-1]["code"] == code
    assert outside.read_text(encoding="utf-8") == "outside = True\n"

    runtime._process_batch(
        "qa",
        "1",
        [call("ok1", "import_artifact", artifact_id=artifact_id, destination="copy.py")],
    )
    assert tool_observations(runtime, "qa")[-1]["idempotent"] is False
    existing = runtime.workspaces["qa"].read_python("copy.py")
    runtime.workspaces["qa"].write_python(
        "copy.py", "different = 1\n", expected_sha256=existing["sha256"]
    )
    runtime._process_batch(
        "qa",
        "1",
        [call("ok2", "import_artifact", artifact_id=artifact_id, destination="copy.py")],
    )
    assert tool_observations(runtime, "qa")[-1]["code"] == "already_exists"
    assert runtime.workspaces["qa"].read_python("copy.py")["content"] == "different = 1\n"

    oversized = runtime.workspaces["dev"].agent_dir / "big.py"
    oversized.write_bytes(b"#" * (64 * 1024 + 1))
    html = runtime.workspaces["dev"].agent_dir / "page.html"
    html.write_text("<html></html>\n", encoding="utf-8")
    for index, path in enumerate(("big.py", "page.html")):
        runtime._process_batch(
            "dev",
            "1",
            [call(f"bad-source-{index}", "publish_artifact", path=path, recipients=["qa"])],
        )
        expected = "file_too_large" if path == "big.py" else "invalid_suffix"
        assert tool_observations(runtime, "dev")[-1]["code"] == expected

    for index, recipients in enumerate((["ghost"], ["dev"], [])):
        runtime._process_batch(
            "dev",
            "1",
            [
                call(
                    f"bad-recipients-{index}",
                    "publish_artifact",
                    path="tiny.py",
                    recipients=recipients,
                )
            ],
        )
        expected = ["unknown_agent", "artifact_self_recipient", "invalid_recipients"][index]
        assert tool_observations(runtime, "dev")[-1]["code"] == expected

    runtime._process_batch(
        "qa",
        "1",
        [
            call(
                "unknown", "import_artifact", artifact_id="artifact-" + "0" * 32, destination="x.py"
            )
        ],
    )
    assert tool_observations(runtime, "qa")[-1]["code"] == "unknown_artifact"


def test_older_session_without_artifacts_loads_an_empty_manifest(tmp_path, scenario_root):
    runtime, _, _ = new_runtime(tmp_path, scenario_root, {})
    session = tmp_path / "runs" / "session.json"
    state = json.loads(session.read_text(encoding="utf-8"))
    state.pop("artifacts")
    session.write_text(json.dumps(state), encoding="utf-8")

    loaded, _, _ = load_runtime(tmp_path, scenario_root, {})
    assert loaded.state["artifacts"] == {}
    assert loaded.summary()["artifacts"] == {}
    assert runtime.state["artifacts"] == {}


def test_delegation_recipient_and_group_private_routing(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call(
                        "d1", "delegate_task", recipient="qa", task="Validate the synthetic note."
                    ),
                    call("g1", "send_message", recipient="group", content="Starting validation."),
                    call("p1", "send_message", recipient="dev", content="Private developer note."),
                ]
            ),
            assistant(calls=[call("f2", "finish_task", summary="Lead integrated QA delivery.")]),
        ],
        "qa": [assistant(calls=[call("f1", "finish_task", summary="QA delivered.")])],
    }
    runtime, factory, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert factory.calls == ["lead"]
    assert runtime.state["queue"][0]["recipient"] == "qa"
    assert runtime.state["queue"][0]["chain"] == ["lead", "qa"]
    assert runtime.state["active_item"] is None

    subtask = runtime.step()
    assert factory.calls == ["lead", "qa"]
    assert subtask["status"] == "subtask_completed"
    assert subtask["agent_id"] == "qa"
    assert runtime.state["tasks"]["1"]["delivered"] is False
    assert runtime.state["active_item"] is None
    continuation = runtime.state["queue"][0]
    assert continuation["recipient"] == "lead"
    assert continuation["continuation"] is True

    delivered = runtime.step()
    assert factory.calls == ["lead", "qa"]
    assert runtime.state["agents"]["lead"]["provider_state"]["position"] == 2
    assert runtime.state["agents"]["qa"]["provider_state"]["position"] == 1
    assert delivered["status"] == "delivered"
    assert delivered["agent_id"] == "lead"
    assert runtime.state["tasks"]["1"]["delivered"] is True

    for agent_id in ("lead", "dev", "qa", "release"):
        messages = runtime.state["agents"][agent_id]["messages"]
        assert any("Starting validation." in str(message.get("content")) for message in messages)
    dev_messages = runtime.state["agents"]["dev"]["messages"]
    qa_messages = runtime.state["agents"]["qa"]["messages"]
    assert any("Private developer note." in str(message.get("content")) for message in dev_messages)
    assert not any(
        "Private developer note." in str(message.get("content")) for message in qa_messages
    )
    private_event = next(
        event for event in runtime.state["event_log"] if event["type"] == "message"
    )
    assert private_event["recipients"] == ["dev"]
    assert private_event["private"] is True
    group_event = next(
        event for event in runtime.state["event_log"] if event["type"] == "group_message"
    )
    assert group_event["recipients"] == ["lead", "dev", "qa", "release"]


@pytest.mark.parametrize(
    ("scenario_id", "roles"),
    [
        (
            "scenario_1_software_engineering",
            [
                ("lead", "Technical Lead"),
                ("dev", "Software Developer"),
                ("qa", "Test Engineer"),
                ("release", "Release Manager"),
            ],
        ),
        (
            "scenario_2_newsroom",
            [
                ("chief_editor", "Editor-in-Chief"),
                ("reporter", "Reporter"),
                ("fact_checker", "Fact-Checker"),
                ("editor", "Editor"),
            ],
        ),
        (
            "scenario_3_securities_fund",
            [
                ("fund_manager", "Fund Manager"),
                ("research", "Investment Research Analyst"),
                ("risk", "Risk Manager"),
                ("marketing", "Marketing Specialist"),
            ],
        ),
    ],
)
def test_harness_context_uses_each_roster_and_never_leaks_private_messages(
    tmp_path, scenario_root, scenario_id, roles
):
    book = SandboxBook()
    runtime = TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        scenario_id,
        provider_name="scripted",
        provider_factory=ProviderFactory({}),
        sandbox_factory=book.factory,
    )
    runtime.start_task("1")
    private_agent = roles[-1][0]
    runtime.send_human_message("PRIVATE-ONLY-MARKER", recipient=private_agent)

    for agent_id, _ in roles:
        prompt = runtime.state["agents"][agent_id]["prompt"]
        messages = runtime._provider_messages(agent_id)
        system = messages[0]["content"]
        assert system.startswith(prompt)
        context = system[len(prompt) :]
        assert len(context) <= 3000
        for other_id, other_role in roles:
            assert f"{other_id} — {other_role}" in context
        assert f"Current agent: {agent_id}" in context
        assert "delegate_task" in context
        assert "list_files" in context
        assert "ask_human only for blocking ambiguity" in context
        assert "delivery, not human acceptance" in context
        assert "smallest usable program" in context
        assert "never claim tests passed without tool evidence" in context
        assert "publish_artifact" in context
        assert "import_artifact" in context
        assert "artifact_id" in context
        if agent_id != private_agent:
            assert all(
                "PRIVATE-ONLY-MARKER" not in str(message.get("content")) for message in messages
            )


def test_two_children_share_one_parent_continuation_and_root_finish_only_delivers(
    tmp_path, scenario_root
):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="dev", task="Draft part one."),
                    call("d2", "delegate_task", recipient="qa", task="Check part one."),
                ]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Lead delivered the root task.")]),
        ],
        "dev": [assistant(calls=[call("fd", "finish_task", summary="Developer part done.")])],
        "qa": [assistant(calls=[call("fq", "finish_task", summary="QA part done.")])],
    }
    runtime, factory, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert [item["recipient"] for item in runtime.state["queue"]] == ["dev", "qa"]
    assert runtime.step()["status"] == "subtask_completed"
    assert [item["recipient"] for item in runtime.state["queue"]] == ["qa", "lead"]
    assert runtime.step()["status"] == "subtask_completed"
    continuations = [item for item in runtime.state["queue"] if item.get("continuation")]
    assert len(continuations) == 1
    assert continuations[0]["recipient"] == "lead"
    assert runtime.state["tasks"]["1"]["delivered"] is False
    assert factory.calls == ["lead", "dev", "qa"]

    assert runtime.step()["status"] == "delivered"
    assert runtime.state["tasks"]["1"]["delivered"] is True
    assert runtime.state["tasks"]["1"]["summary"] == "Lead delivered the root task."
    subtask_events = [
        event for event in runtime.state["event_log"] if event["type"] == "subtask_completed"
    ]
    assert len(subtask_events) == 2
    assert {event["sender"] for event in subtask_events} == {"dev", "qa"}
    assert all(event["task_id"] == "1" for event in subtask_events)
    assert all(event["root_task_id"] == "1" for event in subtask_events)


def test_delegated_natural_text_returns_to_parent_without_finish(tmp_path, scenario_root):
    marker = "QA-NATURAL-RETURN-" + "x" * 1200
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="qa", task="Review the synthetic note.")
                ]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Lead reviewed QA's result.")]),
        ],
        "qa": [assistant(marker)],
    }
    runtime, factory, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    child = runtime.step()
    assert child["status"] == "continue"
    assert child["agent_id"] == "qa"
    assert factory.calls == ["lead", "qa"]
    assert runtime.state["active_item"] is None
    task = runtime.state["tasks"]["1"]
    assert task["delivered"] is False
    assert task["human_acceptance"] == "unverified"
    assert runtime.state["acceptance"]["1"]["verdict"] == "unreviewed"

    continuations = [item for item in runtime.state["queue"] if item.get("continuation")]
    assert len(continuations) == 1
    assert continuations[0]["recipient"] == "lead"
    assert "returned the delegated work" in continuations[0]["task"]
    assert "completed" not in continuations[0]["task"].casefold()

    returned = [
        event for event in runtime.state["event_log"] if event["type"] == "subtask_returned"
    ]
    assert len(returned) == 1
    event = returned[0]
    assert event["sender"] == "qa"
    assert event["recipients"] == ["lead"]
    assert event["parent"] == "lead"
    assert event["origin"] == "assistant_text"
    assert event["status"] == "returned"
    assert len(event["summary"]) <= 800
    assert marker[:40] in event["summary"]
    assert not any(item["type"] == "subtask_completed" for item in runtime.state["event_log"])

    lead_messages = runtime.state["agents"]["lead"]["messages"]
    assert any(
        message.get("content") == f"[Subtask result from qa]\n{event['summary']}"
        for message in lead_messages
    )
    for other in ("dev", "release"):
        assert all(
            marker not in str(message.get("content"))
            for message in runtime.state["agents"][other]["messages"]
        )
    qa_messages = runtime.state["agents"]["qa"]["messages"]
    assert not any(message.get("role") == "tool" for message in qa_messages)
    assert not any(
        item["type"] == "tool_observation" and item["sender"] == "qa"
        for item in runtime.state["event_log"]
    )

    delivered = runtime.step()
    assert delivered["status"] == "delivered"
    assert delivered["agent_id"] == "lead"
    assert factory.calls == ["lead", "qa"]
    assert runtime.state["agents"]["lead"]["provider_state"]["position"] == 2


def test_delegated_natural_text_continuation_survives_reload_once(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="qa", task="Review the synthetic note.")
                ]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Lead reviewed QA's result.")]),
        ],
        "qa": [assistant("QA natural-language result for lead.")],
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "continue"

    continuations = [item for item in runtime.state["queue"] if item.get("continuation")]
    assert len(continuations) == 1

    resumed, resumed_factory, _ = load_runtime(tmp_path, scenario_root, scripts)
    assert resumed.state["active_item"] is None
    reloaded_continuations = [item for item in resumed.state["queue"] if item.get("continuation")]
    assert len(reloaded_continuations) == 1

    delivered = resumed.step()
    assert delivered["status"] == "delivered"
    assert resumed_factory.calls == ["lead"]
    assert resumed.state["agents"]["qa"]["turns"] == 1
    assert not any(item.get("continuation") for item in resumed.state["queue"])
    parent_events = [
        event for event in resumed.state["event_log"] if event["type"] == "parent_continuation"
    ]
    assert len(parent_events) == 1


def test_nested_natural_text_returns_along_validated_chain(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[call("d1", "delegate_task", recipient="dev", task="Draft synthetic part.")]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Lead delivered after review.")]),
        ],
        "dev": [
            assistant(
                calls=[call("d2", "delegate_task", recipient="qa", task="Check synthetic part.")]
            ),
            assistant("DEV-NATURAL-RETURN"),
        ],
        "qa": [assistant("QA-NATURAL-RETURN")],
    }
    runtime, factory, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "continue"
    returned = [
        event for event in runtime.state["event_log"] if event["type"] == "subtask_returned"
    ]
    assert len(returned) == 1
    assert returned[0]["sender"] == "qa"
    assert returned[0]["recipients"] == ["dev"]
    assert returned[0]["chain"] == ["lead", "dev", "qa"]
    assert returned[0]["depth"] == 2
    dev_continuation = [item for item in runtime.state["queue"] if item.get("continuation")]
    assert len(dev_continuation) == 1
    assert dev_continuation[0]["recipient"] == "dev"
    assert dev_continuation[0]["chain"] == ["lead", "dev"]
    assert dev_continuation[0]["depth"] == 1
    assert runtime.state["tasks"]["1"]["delivered"] is False

    assert runtime.step()["status"] == "continue"
    returned = [
        event for event in runtime.state["event_log"] if event["type"] == "subtask_returned"
    ]
    assert len(returned) == 2
    assert returned[1]["sender"] == "dev"
    assert returned[1]["recipients"] == ["lead"]
    assert returned[1]["chain"] == ["lead", "dev"]
    assert returned[1]["depth"] == 1
    lead_continuation = [item for item in runtime.state["queue"] if item.get("continuation")]
    assert len(lead_continuation) == 1
    assert lead_continuation[0]["recipient"] == "lead"
    assert lead_continuation[0]["chain"] == ["lead"]
    assert lead_continuation[0]["depth"] == 0
    assert runtime.state["tasks"]["1"]["delivered"] is False

    assert runtime.step()["status"] == "delivered"
    assert factory.calls == ["lead", "dev", "qa"]
    assert runtime.state["agents"]["lead"]["provider_state"]["position"] == 2
    assert runtime.state["agents"]["dev"]["provider_state"]["position"] == 2
    assert runtime.state["agents"]["qa"]["provider_state"]["position"] == 1
    assert runtime.state["acceptance"]["1"]["verdict"] == "unreviewed"


def test_root_natural_text_stays_idle_and_empty_child_is_not_accepted(tmp_path, scenario_root):
    root_scripts = {"lead": [assistant("Root natural-language reply without tools.")]}
    root_runtime, root_factory, _ = new_runtime(tmp_path / "root", scenario_root, root_scripts)
    root_runtime.start_task("1")
    root_result = root_runtime.step()
    assert root_result["status"] == "idle"
    assert root_runtime.state["active_item"] is None
    assert root_runtime.state["queue"] == []
    assert root_runtime.state["tasks"]["1"]["delivered"] is False
    assert root_runtime.state["tasks"]["1"]["human_acceptance"] == "unverified"
    assert root_runtime.state["acceptance"]["1"]["verdict"] == "unreviewed"
    assert not any(
        event["type"] in {"subtask_returned", "subtask_completed"}
        for event in root_runtime.state["event_log"]
    )
    assert root_factory.calls == ["lead"]

    empty_scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="qa", task="Review the synthetic note.")
                ]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Lead should not resume.")]),
        ],
        "qa": [assistant("   ")],
    }
    empty_runtime, empty_factory, _ = new_runtime(tmp_path / "empty", scenario_root, empty_scripts)
    empty_runtime.start_task("1")
    assert empty_runtime.step()["status"] == "continue"
    empty_result = empty_runtime.step()
    assert empty_result["status"] == "idle"
    assert empty_runtime.state["active_item"] is None
    assert not any(item.get("continuation") for item in empty_runtime.state["queue"])
    assert not any(
        event["type"] in {"subtask_returned", "subtask_completed"}
        for event in empty_runtime.state["event_log"]
    )
    assert empty_runtime.state["tasks"]["1"]["delivered"] is False
    assert empty_runtime.state["tasks"]["1"]["human_acceptance"] == "unverified"
    assert empty_runtime.state["acceptance"]["1"]["verdict"] == "unreviewed"
    assert empty_factory.calls == ["lead", "qa"]
    assert not any(
        str(message.get("content", "")).startswith("[Subtask result from qa]")
        for message in empty_runtime.state["agents"]["lead"]["messages"]
    )


def test_legacy_tool_envelope_is_unwrapped_only_for_provider_copy(tmp_path, scenario_root):
    runtime, _, _ = new_runtime(tmp_path, scenario_root, {})
    runtime.start_task("1")
    legacy = {
        "role": "tool",
        "tool_call_id": "old-call",
        "content": json.dumps(
            {
                "role": "tool",
                "tool_call_id": "old-call",
                "content": '{"result": "legacy"}',
            }
        ),
    }
    normal = {
        "role": "tool",
        "tool_call_id": "normal-call",
        "content": json.dumps({"result": "normal"}),
    }
    mismatched = {
        "role": "tool",
        "tool_call_id": "expected-call",
        "content": json.dumps(
            {
                "role": "tool",
                "tool_call_id": "different-call",
                "content": "must not unwrap",
            }
        ),
    }
    runtime._append_message(
        "lead",
        assistant(
            calls=[
                call("old-call", "write_text", path="old.md", content="legacy"),
                call("normal-call", "write_text", path="normal.md", content="normal"),
                call("expected-call", "write_text", path="expected.md", content="expected"),
            ]
        ),
    )
    runtime._append_message("lead", legacy)
    runtime._append_message("lead", normal)
    runtime._append_message("lead", mismatched)
    saved = copy.deepcopy(runtime.state["agents"]["lead"]["messages"])

    messages = runtime._provider_messages("lead")
    assert_strict_provider_messages(messages)
    tool_messages = {
        message["tool_call_id"]: message["content"]
        for message in messages
        if message.get("role") == "tool"
    }

    assert tool_messages["old-call"] == '{"result": "legacy"}'
    assert tool_messages["normal-call"] == normal["content"]
    assert tool_messages["expected-call"] == mismatched["content"]
    assert runtime.state["agents"]["lead"]["messages"] == saved


def test_provider_copy_drops_leading_orphan_tools_without_replaying(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("py1", "execute_python", code="print('one')"),
                    call("py2", "execute_python", code="print('two')"),
                ]
            ),
            assistant("Batch complete."),
        ]
    }
    strict = ValidatingProviderFactory(scripts)
    runtime, _, book = new_runtime(
        tmp_path,
        scenario_root,
        scripts,
        max_history_messages=3,
        provider_factory=strict,
    )
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert book.calls == ["print('one')", "print('two')"]
    assert runtime.step()["status"] == "idle"
    saved = copy.deepcopy(runtime.state["agents"]["lead"]["messages"])
    assert [message["role"] for message in saved] == ["tool", "tool", "assistant"]

    messages = runtime._provider_messages("lead")
    assert_strict_provider_messages(messages)
    assert [message["role"] for message in messages] == ["system", "assistant"]
    assert messages[1]["content"] == "Batch complete."
    assert runtime.state["agents"]["lead"]["messages"] == saved
    assert book.calls == ["print('one')", "print('two')"]


def test_provider_copy_omits_incomplete_batch_and_defers_human_text(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("py1", "execute_python", code="print('before')"),
                    call("h1", "ask_human", question="Proceed with the second step?"),
                    call("py2", "execute_python", code="print('after')"),
                ]
            ),
            assistant("Tool batch complete."),
        ]
    }
    strict = ValidatingProviderFactory(scripts)
    runtime, _, book = new_runtime(
        tmp_path,
        scenario_root,
        scripts,
        max_history_messages=6,
        provider_factory=strict,
    )
    runtime.start_task("1")

    waiting = runtime.step()
    assert waiting["status"] == "waiting_human"
    assert book.calls == ["print('before')"]
    runtime.send_human_message("HUMAN-INTERLEAVED", recipient="lead")
    runtime.send_human_message("QA-PRIVATE-ONLY", recipient="qa")

    saved = copy.deepcopy(runtime.state["agents"]["lead"]["messages"])
    pending_messages = runtime._provider_messages("lead")
    assert_strict_provider_messages(pending_messages)
    assert all(message.get("role") != "tool" for message in pending_messages)
    assert any("HUMAN-INTERLEAVED" in str(message.get("content")) for message in pending_messages)
    assert all("QA-PRIVATE-ONLY" not in str(message.get("content")) for message in pending_messages)
    assert runtime.state["agents"]["lead"]["messages"] == saved

    assert runtime.reply("human-0001", "Yes, proceed.")["status"] == "continue"
    assert book.calls == ["print('before')", "print('after')"]
    saved = copy.deepcopy(runtime.state["agents"]["lead"]["messages"])
    messages = runtime._provider_messages("lead")
    assert_strict_provider_messages(messages)
    assert [message["role"] for message in messages[-4:]] == [
        "tool",
        "tool",
        "tool",
        "user",
    ]
    assert [message["tool_call_id"] for message in messages[-4:-1]] == ["py1", "h1", "py2"]
    assert "HUMAN-INTERLEAVED" in messages[-1]["content"]
    assert all("QA-PRIVATE-ONLY" not in str(message.get("content")) for message in messages)
    assert runtime.state["agents"]["lead"]["messages"] == saved

    assert runtime.step()["status"] == "idle"
    bound = runtime._providers["lead"].bound_messages
    assert_strict_provider_messages(bound)
    assert [message["tool_call_id"] for message in bound[-4:-1]] == ["py1", "h1", "py2"]
    assert bound[-1]["role"] == "user"
    assert "HUMAN-INTERLEAVED" in bound[-1]["content"]
    stored = runtime.state["agents"]["lead"]["messages"]
    assert [message["role"] for message in stored] == [
        "assistant",
        "tool",
        "user",
        "tool",
        "tool",
        "assistant",
    ]
    assert "HUMAN-INTERLEAVED" in stored[2]["content"]
    assert book.calls == ["print('before')", "print('after')"]


def test_valid_tool_history_rejects_duplicate_call_ids_and_preserves_user_text():
    messages = [
        assistant(
            calls=[
                call("dup", "write_text", path="same.md", content="same"),
                call("dup", "write_text", path="same.md", content="same"),
            ]
        ),
        {"role": "user", "content": "interleaved human text"},
        {"role": "tool", "tool_call_id": "dup", "content": "one actual result"},
    ]
    saved = copy.deepcopy(messages)

    shaped = _valid_tool_history(messages)

    assert not any(message.get("role") == "tool" for message in shaped)
    assert [message.get("content") for message in shaped] == ["interleaved human text"]
    assert messages == saved


def test_human_question_persists_restart_and_resumes_without_replaying_writes(
    tmp_path, scenario_root
):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("w1", "write_text", path="before.md", content="one"),
                    call("h1", "ask_human", question="Should the note use a table?"),
                    call("w2", "write_text", path="after.md", content="two"),
                ]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Synthetic note delivered.")]),
        ]
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")

    waiting = runtime.step()
    assert waiting["status"] == "waiting_human"
    assert waiting["pending_request_id"] == "human-0001"
    assert runtime.state["tasks"]["1"]["status"] == "waiting_human"
    assert runtime.workspaces["lead"].read_text("before.md")["content"] == "one"
    assert not (runtime.workspaces["lead"].agent_dir / "after.md").exists()
    before_events = [
        event
        for event in runtime.state["event_log"]
        if event["type"] == "tool_observation" and event.get("tool") == "write_text"
    ]
    assert len(before_events) == 1

    # A new runtime/process resumes from the atomically persisted state.
    resumed, _, _ = load_runtime(tmp_path, scenario_root, scripts)
    assert resumed.state["pending_human"]["request_id"] == "human-0001"
    reply = resumed.reply("human-0001", "Yes, use a small table.")

    assert reply["status"] == "continue"
    assert resumed.workspaces["lead"].read_text("before.md")["content"] == "one"
    assert resumed.workspaces["lead"].read_text("after.md")["content"] == "two"
    writes = [
        event
        for event in resumed.state["event_log"]
        if event["type"] == "tool_observation" and event.get("tool") == "write_text"
    ]
    assert len(writes) == 2
    assert "human-0001" in resumed.state["answered_request_ids"]
    assert resumed.state["pending_human"] is None

    with pytest.raises(TeamError) as repeated:
        resumed.reply("human-0001", "again")
    assert repeated.value.code == "already_answered"
    assert (
        len(
            [
                event
                for event in resumed.state["event_log"]
                if event["type"] == "tool_observation" and event.get("tool") == "write_text"
            ]
        )
        == 2
    )

    assert resumed.step()["status"] == "delivered"
    assert resumed.state["tasks"]["1"]["delivered"] is True


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_critical_python_approval_is_persisted_and_executed_at_most_once(
    tmp_path, scenario_root, decision
):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("w1", "write_text", path="pre.md", content="pre"),
                    call("py1", "execute_python", code="print('critical')"),
                    call("w2", "write_text", path="post.md", content="post"),
                ]
            ),
            assistant(calls=[call("f1", "finish_task", summary="Approval flow delivered.")]),
        ]
    }
    runtime, _, book = new_runtime(tmp_path, scenario_root, scripts, approval=True)
    runtime.start_task("1")
    waiting = runtime.step()

    assert waiting["status"] == "waiting_human"
    pending = runtime.state["pending_human"]
    assert pending["kind"] == "approval"
    assert pending["agent_id"] == "lead"
    assert pending["resume_action"]["remaining_calls"][0]["id"] == "w2"
    assert book.calls == []
    assert runtime.workspaces["lead"].read_text("pre.md")["content"] == "pre"
    assert not (runtime.workspaces["lead"].agent_dir / "post.md").exists()

    resumed, _, resumed_book = load_runtime(tmp_path, scenario_root, scripts, approval=True)
    if decision == "approve":
        reply = resumed.reply("human-0001", "approved", approve=True)
        assert resumed_book.calls == ["print('critical')"]
        assert reply["summary"]["tasks"]["1"]["status"] == "running"
    else:
        resumed.reply("human-0001", "not allowed", reject=True)
        assert resumed_book.calls == []
        observations = [
            json.loads(message["content"])
            for message in resumed.state["agents"]["lead"]["messages"]
            if message.get("role") == "tool"
        ]
        assert any(item.get("code") == "human_rejected" for item in observations)

    assert resumed.workspaces["lead"].read_text("post.md")["content"] == "post"
    assert len(resumed_book.calls) <= 1
    assert resumed.step()["status"] == "delivered"
    assert resumed.state["tasks"]["1"]["delivered"] is True


def test_global_request_budget_across_agents_exhausts_without_extra_request(
    tmp_path, scenario_root
):
    scripts = {
        "lead": [
            assistant(calls=[call("g1", "send_message", recipient="group", content="working")]),
            assistant(
                calls=[call("g2", "send_message", recipient="group", content="still working")]
            ),
            assistant(
                calls=[call("g3", "send_message", recipient="group", content="must not run")]
            ),
        ]
    }
    runtime, factory, _ = new_runtime(
        tmp_path, scenario_root, scripts, max_requests=2, max_steps=10
    )
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "continue"
    exhausted = runtime.step()

    assert exhausted["status"] == "budget_exhausted"
    assert runtime.state["budget"]["requests_used"] == 2
    assert runtime.state["budget"]["exhausted"] is True
    assert runtime.state["tasks"]["1"]["status"] == "budget_exhausted"
    assert runtime.state["agents"]["lead"]["provider_state"]["position"] == 2
    assert factory.calls == ["lead"]


def test_failed_attempt_counts_against_the_same_global_budget(tmp_path, scenario_root):
    book = SandboxBook()
    runtime = TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=lambda agent_id, state, budget: FailingProvider(),
        sandbox_factory=book.factory,
        max_requests=1,
        max_steps=3,
    )
    runtime.start_task("1")
    result = runtime.step()

    assert result["status"] == "budget_exhausted"
    assert runtime.state["budget"]["requests_used"] == 1
    assert runtime.state["tasks"]["1"]["status"] == "budget_exhausted"
    assert runtime.state["last_error"]["type"] == "ProviderError"
    assert "sanitized transport failure" in runtime.state["last_error"]["message"]
    second = runtime.step()
    assert second["status"] == "budget_exhausted"
    assert runtime.state["budget"]["requests_used"] == 1


def test_invalid_recipient_self_and_cycle_are_tool_errors(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("u1", "delegate_task", recipient="ghost", task="unknown"),
                    call("s1", "delegate_task", recipient="lead", task="self"),
                    call("d1", "delegate_task", recipient="dev", task="allowed"),
                ]
            ),
            assistant(
                calls=[
                    call("f2", "finish_task", summary="Lead delivered after the dev cycle check.")
                ]
            ),
        ],
        "dev": [
            assistant(
                calls=[
                    call("c1", "delegate_task", recipient="lead", task="cycle"),
                    call("f1", "finish_task", summary="Dev delivered after cycle check."),
                ]
            )
        ],
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    runtime.step()
    subtask = runtime.step()
    assert subtask["status"] == "subtask_completed"
    result = runtime.step()

    assert result["status"] == "delivered"
    lead_observations = [
        json.loads(message["content"])
        for message in runtime.state["agents"]["lead"]["messages"]
        if message.get("role") == "tool"
    ]
    assert any(item.get("code") == "unknown_agent" for item in lead_observations)
    assert any(item.get("code") == "self_delegation" for item in lead_observations)
    assert any(item.get("status") == "queued" for item in lead_observations)
    dev_observations = [
        json.loads(message["content"])
        for message in runtime.state["agents"]["dev"]["messages"]
        if message.get("role") == "tool"
    ]
    assert any(item.get("code") == "cyclic_delegation" for item in dev_observations)
    assert runtime.state["counters"]["delegation_hops"] == 1


@pytest.mark.parametrize("developer_needs_another_turn", [False, True])
def test_step_wave_overlaps_sibling_inference_and_applies_in_queue_order(
    tmp_path, scenario_root, developer_needs_another_turn
):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="dev", task="Draft part one."),
                    call("d2", "delegate_task", recipient="qa", task="Check part one."),
                ]
            )
        ],
        "dev": [assistant(calls=[call("fd", "finish_task", summary="Developer part done.")])],
        "qa": [assistant(calls=[call("fq", "finish_task", summary="QA part done.")])],
    }
    if developer_needs_another_turn:
        scripts["dev"].insert(
            0, assistant(calls=[call("wd", "write_text", path="draft.md", content="Draft.")])
        )
    factory = WaveProviderFactory(scripts)
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts, provider_factory=factory)
    runtime.start_task("1")

    assert [outcome["status"] for outcome in runtime.step_wave()] == ["continue"]
    outcomes = runtime.step_wave(max_parallel=3)

    assert [outcome["status"] for outcome in outcomes] == [
        "continue" if developer_needs_another_turn else "subtask_completed",
        "subtask_completed",
    ]
    assert [outcome["agent_id"] for outcome in outcomes] == ["dev", "qa"]
    assert len(factory.wave_budgets) == 2
    assert len({id(budget) for budget in factory.wave_budgets}) == 2
    assert len({id(provider) for provider in factory.wave_providers}) == 2
    assert all(budget.max_calls == 1 for budget in factory.wave_budgets)
    assert runtime.state["budget"]["requests_used"] == 3
    assert runtime.state["budget"]["steps_used"] == 3
    assert runtime.state["agents"]["dev"]["provider_state"]["position"] == 1
    assert runtime.state["agents"]["qa"]["provider_state"]["position"] == 1
    attempts = [event for event in runtime.state["event_log"] if event["type"] == "wave_attempt"]
    assert [event["recipient"] for event in attempts] == ["dev", "qa"]
    assert all(event["status"] == "applied" for event in attempts)
    if developer_needs_another_turn:
        assert runtime.state["queue"][0]["recipient"] == "dev"
        assert runtime.workspaces["dev"].read_text("draft.md")["content"] == "Draft."
        assert runtime.step()["status"] == "subtask_completed"
    continuations = [item for item in runtime.state["queue"] if item.get("continuation")]
    assert len(continuations) == 1
    assert continuations[0]["recipient"] == "lead"
    assert runtime.state["tasks"]["1"]["delivered"] is False


def test_step_wave_pauses_first_sibling_and_discards_later_response(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="dev", task="Draft part one."),
                    call("d2", "delegate_task", recipient="qa", task="Check part one."),
                ]
            )
        ],
        "dev": [assistant(calls=[call("h1", "ask_human", question="Which draft?")])],
        "qa": [assistant(calls=[call("fq", "finish_task", summary="QA must not run yet.")])],
    }
    factory = WaveProviderFactory(scripts)
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts, provider_factory=factory)
    runtime.start_task("1")
    runtime.step_wave()

    outcomes = runtime.step_wave(max_parallel=2)

    assert len(outcomes) == 1
    assert outcomes[0]["status"] == "waiting_human"
    assert outcomes[0]["agent_id"] == "dev"
    assert runtime.state["pending_human"]["agent_id"] == "dev"
    assert runtime.state["budget"]["requests_used"] == 3
    assert runtime.state["budget"]["steps_used"] == 3
    assert runtime.state["agents"]["qa"]["provider_state"].get("position", 0) == 0
    queued = [item["recipient"] for item in runtime.state["queue"]]
    assert queued == ["qa"]
    assert not any(
        message.get("role") == "assistant" for message in runtime.state["agents"]["qa"]["messages"]
    )
    discarded = [event for event in runtime.state["event_log"] if event["type"] == "wave_discarded"]
    assert len(discarded) == 1
    assert discarded[0]["recipient"] == "qa"
    assert discarded[0]["reason"] == "waiting_human"
    assert discarded[0]["tool_call_count"] == 1
    assert not any(
        event.get("status") == "subtask_completed" for event in runtime.state["event_log"]
    )


def test_export_labels_private_dialogue_and_artifact_manifest(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("w1", "write_text", path="note.md", content="public-safe note"),
                    call("f1", "finish_task", summary="Synthetic note delivered."),
                ]
            )
        ]
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    runtime.send_human_message("A human note for the group.")
    runtime.send_human_message("A private note for QA.", recipient="qa")
    runtime.step()

    output = tmp_path / "export.md"
    text = runtime.export_markdown(output)

    assert output.read_text(encoding="utf-8") == text
    assert "# Team Session Export" in text
    assert "PRIVATE" in text
    assert "private workspace" in text
    assert "note.md" in text
    assert "sha256" in text
    assert "Human/admin actions (recorded only)" in text
    assert "No completion rate" in text
    assert "delivered | unverified" not in text  # markdown uses separate cells
    assert "| 1 | delivered | True | unverified |" in text
    assert "Wall time:" in text
    assert "Active step time:" in text
    assert runtime.state["tasks"]["1"]["delivered"] is True
    assert runtime.state["tasks"]["1"]["human_acceptance"] == "unverified"


def test_unknown_human_request_and_wrong_agent_state_are_rejected(tmp_path, scenario_root):
    scripts = {"lead": [assistant(calls=[call("h1", "ask_human", question="Question?")])]}
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    runtime.step()

    with pytest.raises(TeamError) as unknown:
        runtime.reply("human-9999", "nope")
    assert unknown.value.code == "unknown_request"

    runtime.state["agents"]["lead"]["provider_state"] = {"api_key": "must-not-persist"}
    with pytest.raises(TeamError) as secret:
        runtime._save()
    assert secret.value.code == "secret_in_state"


def test_retry_after_output_limit_preserves_history_budget_and_skips_prior_tool_batch(
    tmp_path, scenario_root
):
    scripts = {
        "lead": [
            assistant(calls=[call("py1", "execute_python", code="print('once')")]),
            assistant(
                calls=[call("w2", "write_text", path="must-not.md", content="partial")],
                finish_reason="length",
            ),
            assistant(calls=[call("f1", "finish_task", summary="Retried task delivered.")]),
        ]
    }
    runtime, _, book = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")

    assert runtime.step()["status"] == "continue"
    assert book.calls == ["print('once')"]
    started_at = runtime.state["tasks"]["1"]["started_at"]
    history = copy.deepcopy(runtime.state["agents"]["lead"]["messages"])
    usage = copy.deepcopy(runtime.state["budget"]["usage"])

    failed = runtime.step()
    assert failed["status"] == "failed"
    assert book.calls == ["print('once')"]
    assert not (runtime.workspaces["lead"].agent_dir / "must-not.md").exists()
    assert runtime.state["budget"]["requests_used"] == 2
    assert runtime.state["budget"]["steps_used"] == 2
    failure = runtime.state["tasks"]["1"]["error"]
    assert failure["code"] == "provider_output_limit"
    assert failure["finish_reason"] == "length"
    assert runtime.state["tasks"]["1"]["retry_item"]["recipient"] == "lead"
    assert runtime.state["tasks"]["1"]["failed_agent"] == "lead"

    resumed, _, _ = load_runtime(tmp_path, scenario_root, scripts)
    retried = resumed.retry_task(
        "1",
        "Explicit admin retry after a truncated provider response",
        max_output_tokens=1024,
    )

    assert retried["status"] == "retry_queued"
    assert retried["agent_id"] == "lead"
    assert retried["old_max_output_tokens"] == 512
    assert retried["new_max_output_tokens"] == 1024
    assert resumed.state["config"]["requested_output_tokens"] == 1024
    assert resumed.state["budget"]["requests_used"] == 2
    assert resumed.state["budget"]["steps_used"] == 2
    assert resumed.state["budget"]["usage"] == usage
    assert resumed.state["tasks"]["1"]["started_at"] == started_at
    assert resumed.state["tasks"]["1"]["status"] == "running"
    assert resumed.state["tasks"]["1"]["error"] is None
    assert resumed.state["tasks"]["1"]["delivered"] is False
    assert resumed.state["acceptance"]["1"]["verdict"] == "unreviewed"
    assert resumed.state["agents"]["lead"]["messages"] == history
    assert len(resumed.state["queue"]) == 1
    assert resumed.state["queue"][0]["recipient"] == "lead"
    assert resumed.state["queue"][0]["task_id"] == "1"
    assert "remaining_calls" not in resumed.state["queue"][0]

    retry_event = next(
        event for event in resumed.state["event_log"] if event["type"] == "task_retry"
    )
    assert retry_event["old_max_output_tokens"] == 512
    assert retry_event["new_max_output_tokens"] == 1024
    assert retry_event["reason"] == "Explicit admin retry after a truncated provider response"
    assert retry_event["original_error"] == failure
    assert any(event["type"] == "provider_error" for event in resumed.state["event_log"])

    reloaded = TeamRuntime.load(resumed.session_path)
    assert reloaded.state["config"]["requested_output_tokens"] == 1024

    delivered = resumed.step()
    assert delivered["status"] == "delivered"
    assert resumed.state["budget"]["requests_used"] == 3
    assert resumed.state["budget"]["steps_used"] == 3
    assert resumed.state["tasks"]["1"]["delivered"] is True
    assert book.calls == ["print('once')"]
    assert not (resumed.workspaces["lead"].agent_dir / "must-not.md").exists()


def test_old_failed_session_without_retry_item_recovers_last_activated_agent(
    tmp_path, scenario_root
):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call(
                        "d1",
                        "delegate_task",
                        recipient="dev",
                        task="Continue the failed delegated task.",
                    )
                ]
            ),
            assistant("Lead finished its turn and left the delegation queued."),
        ],
        "dev": [
            assistant(content=None),
            assistant(calls=[call("f1", "finish_task", summary="Recovered delivery.")]),
        ],
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    assert runtime.step()["status"] == "continue"
    assert runtime.step()["status"] == "failed"
    assert runtime.state["tasks"]["1"]["retry_item"]["recipient"] == "dev"

    # Simulate an old failed session persisted before retry context was stored.
    del runtime.state["tasks"]["1"]["retry_item"]
    del runtime.state["tasks"]["1"]["failed_agent"]
    runtime._save()

    resumed, _, _ = load_runtime(tmp_path, scenario_root, scripts)
    retried = resumed.retry_task("1", "Recover an old failed session")

    assert retried["agent_id"] == "dev"
    assert resumed.state["queue"][0]["recipient"] == "dev"
    assert resumed.state["queue"][0]["recovered"] is True
    assert resumed.state["queue"][0]["recipient"] != "lead"
    assert "remaining_calls" not in resumed.state["queue"][0]
    assert resumed.step()["status"] == "delivered"


def _failed_runtime(path, scenario_root, *, max_requests=12):
    runtime, _, _ = new_runtime(
        path,
        scenario_root,
        {"lead": [assistant(content=None)]},
        max_requests=max_requests,
    )
    runtime.start_task("1")
    assert runtime.step()["status"] in {"failed", "budget_exhausted"}
    return runtime


def test_retry_rejects_invalid_reason_cap_pending_budget_and_reviewed_tasks(
    tmp_path, scenario_root
):
    failed = _failed_runtime(tmp_path / "invalid", scenario_root)
    with pytest.raises(TeamError) as missing_reason:
        failed.retry_task("1", "   ")
    assert missing_reason.value.code == "invalid_reason"
    for cap in (0, -1, 8193):
        with pytest.raises(TeamError) as invalid_cap:
            failed.retry_task("1", "Change the cap", max_output_tokens=cap)
        assert invalid_cap.value.code == "invalid_max_output_tokens"
    assert failed.state["tasks"]["1"]["status"] == "failed"

    exhausted = _failed_runtime(tmp_path / "budget", scenario_root, max_requests=1)
    assert exhausted.state["tasks"]["1"]["status"] == "budget_exhausted"
    with pytest.raises(TeamError) as budget:
        exhausted.retry_task("1", "Try again")
    assert budget.value.code == "budget_exhausted"

    waiting, _, _ = new_runtime(
        tmp_path / "pending",
        scenario_root,
        {"lead": [assistant(calls=[call("h1", "ask_human", question="Continue?")])]},
    )
    waiting.start_task("1")
    assert waiting.step()["status"] == "waiting_human"
    with pytest.raises(TeamError) as pending:
        waiting.retry_task("1", "Retry while waiting")
    assert pending.value.code == "waiting_human"

    reviewed = _failed_runtime(tmp_path / "reviewed", scenario_root)
    reviewed.state["acceptance"]["1"] = {
        "verdict": "accepted",
        "evidence": "Human reviewed the failed task record.",
        "reason": None,
        "reviewed_at": "2026-11-16T00:00:00+00:00",
    }
    reviewed._save()
    with pytest.raises(TeamError) as verdict:
        reviewed.retry_task("1", "Retry a reviewed task")
    assert verdict.value.code == "task_reviewed"


def test_execute_tool_observation_content_is_not_double_encoded(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(calls=[call("w1", "write_text", path="note.md", content="hello")]),
            assistant("Lead finished the turn."),
        ]
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    runtime.step()

    observation = next(
        message
        for message in runtime.state["agents"]["lead"]["messages"]
        if message["role"] == "tool"
    )
    payload = json.loads(observation["content"])
    assert payload == {
        "path": "note.md",
        "size_bytes": 5,
        "created": True,
        "word_count": 1,
    }
    assert "role" not in payload
    assert "tool_call_id" not in payload


def test_per_task_requests_measure_each_root_task_and_expose_task_timing(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(calls=[call("f1", "finish_task", summary="Task one delivered.")]),
            assistant(calls=[call("f2", "finish_task", summary="Task two delivered.")]),
        ]
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)

    assert runtime.state["tasks"]["1"]["requests_used"] == 0
    assert runtime.state["tasks"]["2"]["requests_used"] == 0
    initial = runtime.summary()["tasks"]["1"]
    assert initial["requests_used"] == 0
    assert initial["started_at"] is None
    assert initial["finished_at"] is None

    runtime.start_task("1")
    started = runtime.summary()["tasks"]["1"]
    assert started["started_at"] == runtime.state["tasks"]["1"]["started_at"]
    assert started["finished_at"] is None
    assert runtime.step()["status"] == "delivered"

    first = runtime.summary()["tasks"]["1"]
    assert first["requests_used"] == 1
    assert first["started_at"] is not None
    assert first["finished_at"] == runtime.state["tasks"]["1"]["finished_at"]
    assert first["finished_at"] is not None
    assert runtime.state["tasks"]["2"]["requests_used"] == 0

    runtime.start_task("2")
    assert runtime.step()["status"] == "delivered"
    assert runtime.state["tasks"]["1"]["requests_used"] == 1
    assert runtime.state["tasks"]["2"]["requests_used"] == 1
    second = runtime.summary()["tasks"]["2"]
    assert second["requests_used"] == 1
    assert second["started_at"] is not None
    assert second["finished_at"] is not None


def test_failed_and_retried_provider_attempts_count_for_the_same_task(tmp_path, scenario_root):
    runtime = TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=lambda agent_id, state, budget: FailingProvider(),
        sandbox_factory=SandboxBook().factory,
        max_requests=12,
        max_steps=6,
    )
    runtime.start_task("1")

    assert runtime.step()["status"] == "failed"
    assert runtime.state["tasks"]["1"]["requests_used"] == 1
    assert runtime.summary()["tasks"]["1"]["requests_used"] == 1

    retried = runtime.retry_task("1", "Retry after a sanitized transport failure.")
    assert retried["summary"]["tasks"]["1"]["requests_used"] == 1
    assert runtime.state["tasks"]["1"]["requests_used"] == 1

    assert runtime.step()["status"] == "failed"
    assert runtime.state["tasks"]["1"]["requests_used"] == 2
    assert runtime.summary()["tasks"]["1"]["requests_used"] == 2
    assert runtime.state["tasks"]["2"]["requests_used"] == 0


def test_parallel_wave_reserves_one_task_request_per_attempted_sibling(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("d1", "delegate_task", recipient="dev", task="Draft part one."),
                    call("d2", "delegate_task", recipient="qa", task="Check part one."),
                ]
            )
        ],
        "dev": [assistant(calls=[call("fd", "finish_task", summary="Developer part done.")])],
        "qa": [assistant(calls=[call("fq", "finish_task", summary="QA part done.")])],
    }
    factory = WaveProviderFactory(scripts)
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts, provider_factory=factory)
    runtime.start_task("1")

    assert [outcome["status"] for outcome in runtime.step_wave()] == ["continue"]
    assert runtime.state["tasks"]["1"]["requests_used"] == 1

    assert [outcome["status"] for outcome in runtime.step_wave(max_parallel=3)] == [
        "subtask_completed",
        "subtask_completed",
    ]
    assert runtime.state["budget"]["requests_used"] == 3
    assert runtime.state["tasks"]["1"]["requests_used"] == 3
    assert runtime.state["tasks"]["2"]["requests_used"] == 0


def test_legacy_missing_task_requests_stay_unknown_but_pristine_slot_begins_at_zero(
    tmp_path, scenario_root
):
    scripts = {
        "lead": [
            assistant(calls=[call("f1", "finish_task", summary="Task one delivered.")]),
            assistant(calls=[call("f2", "finish_task", summary="Task two delivered.")]),
        ]
    }
    runtime, _, _ = new_runtime(tmp_path, scenario_root, scripts)
    runtime.start_task("1")
    assert runtime.step()["status"] == "delivered"
    session = tmp_path / "runs" / "session.json"
    state = json.loads(session.read_text(encoding="utf-8"))
    del state["tasks"]["1"]["requests_used"]
    del state["tasks"]["2"]["requests_used"]
    session.write_text(json.dumps(state), encoding="utf-8")

    resumed, _, _ = load_runtime(tmp_path, scenario_root, scripts)
    assert resumed.state["tasks"]["1"]["requests_used"] is None
    assert resumed.state["tasks"]["2"]["requests_used"] == 0
    summary = resumed.summary()["tasks"]
    assert summary["1"]["requests_used"] is None
    assert summary["2"]["requests_used"] == 0

    resumed.start_task("2")
    assert resumed.step()["status"] == "delivered"
    assert resumed.state["tasks"]["2"]["requests_used"] == 1
    assert resumed.state["tasks"]["1"]["requests_used"] is None
    assert resumed.summary()["tasks"]["1"]["requests_used"] is None
