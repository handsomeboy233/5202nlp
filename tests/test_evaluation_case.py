"""Exercise single-package isolation and transport without course files or live calls."""

import hashlib
import json
import runpy
import sys
from pathlib import Path

import httpx
import pytest
from test_audit_regression import batch, call, done
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents.providers import COURSE_HKGAI_MODEL
from nlp_agents.scenario import load_scenario

SCRIPT = Path(__file__).resolve().parents[1] / "experiments/evaluation_case.py"


@pytest.fixture
def sample(source, tmp_path, monkeypatch):
    script = runpy.run_path(str(SCRIPT))
    folder = source / "scenario_1_library"
    role = folder / script["ROLE"]
    role.write_text(role.read_text().replace("Scenario 1: Library", "Hidden header"))
    task = folder / script["TASK"]
    task.write_text("# Task 2: Hidden title\n\n```text\nRead Task 2: stock.\nNext line.\n```\n")
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (role, task)}
    index = tmp_path / "inputs.json"
    index.write_text(json.dumps({"02": hashes}))
    monkeypatch.setitem(script["prepare"].__globals__, "INDEX", index)
    return script, folder, tmp_path / "trial"


def test_delivery_is_offline_by_default_and_keeps_prompt_blocks(sample, monkeypatch):
    script, folder, output = sample
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "02", str(folder), str(output)])
    monkeypatch.setitem(script["main"].__globals__, "run_team", lambda *a: pytest.fail("network"))
    assert script["main"]() == 0
    spec = load_scenario(output / "suite", script["SCENARIO"])
    assert spec.tasks[0].text == "Read Task 2: stock.\nNext line."
    assert [r.prompt for r in spec.roles] == [f"Act as {r.agent_id}." for r in spec.roles]
    assert not (output / "trial").exists()
    assert "Hidden title" in (folder / script["TASK"]).read_text()
    with pytest.raises(FileExistsError):
        script["prepare"]("02", folder, output)


@pytest.mark.parametrize("name", ["ROLE", "TASK"])
def test_mutated_external_inputs_cannot_launch(sample, name):
    script, folder, output = sample
    p = folder / script[name]
    p.write_bytes(p.read_bytes() + b" ")
    with pytest.raises(ValueError, match="Digest mismatch"):
        script["prepare"]("02", folder, output)
    assert not output.exists()


@pytest.mark.parametrize("question", [False, True])
def test_transport_sees_single_request_block_and_never_auto_accepts(sample, monkeypatch, question):
    script, folder, output = sample
    request = script["prepare"]("02", folder, output)
    sent = []

    def post(client, url, **kwargs):
        body = kwargs["json"]
        sent.append(body)
        assert body["model"] == COURSE_HKGAI_MODEL
        assert body["thinking"] == {"type": "disabled"}
        assert body["max_tokens"] == script["EXTENDED_OUTPUT_CAP"]
        assert script["CODE_WORKFLOW"] in body["messages"][0]["content"]
        assert "Hidden header" not in json.dumps(body) and "Hidden title" not in json.dumps(body)
        assert [m["content"] for m in body["messages"] if m["role"] == "user"] == [request]
        assert body["messages"][0]["content"].startswith("Act as lead.")
        reply = batch(call("ask_human", question="How many?") if question else done())
        return httpx.Response(
            200,
            json={
                "model": COURSE_HKGAI_MODEL,
                "choices": [{"message": reply, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 12, "total_tokens": 22},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", post)
    assert script["run_team"]("02", output, request, "inert-key") is not question
    assert len(sent) == 1
    protocol = json.loads((output / "protocol.json").read_text())
    assert sent[0]["max_tokens"] == protocol["output_cap"]
    expected = hashlib.sha256(script["CODE_WORKFLOW"].encode()).hexdigest()
    assert protocol["workflow_sha256"] == expected
    record = json.loads((output / "metrics.json").read_text())
    assert record["rates"]["accepted"] == 0 and record["rates"]["denominator"] == 1
    assert record["tasks"][0]["status"] == ("WAITING_HUMAN" if question else "UNREVIEWED")
    state = json.loads((output / script["SESSION"]).read_text())
    assert not state["config"]["git_enabled"] and not state["config"]["web_enabled"]
    assert not state["config"]["require_execution_approval"]
    assert "inert-key" not in json.dumps(state)


def test_archived_source_digests_and_role_policies():
    script = runpy.run_path(str(SCRIPT))
    data = json.loads(script["INDEX"].read_text())
    assert sorted(data) == [f"{i:02d}" for i in range(1, 11)]
    ref = json.loads((script["INDEX"].parent / "hall-04.json").read_text())
    assert data["04"] == ref["original_sha256"]
    for case, hashes in data.items():
        assert set(hashes) == {script["ROLE"], script["TASK"]}
        assert all(len(bytes.fromhex(h)) == 32 for h in hashes.values())
        cap, peers, rules = script["policy"](case)
        assert 1 <= cap <= 40
        if case in {"01", "02", "07", "08"}:
            assert not peers and not rules
        elif case in {"05", "06"}:
            assert peers == ["research", "risk"] and rules["1"]["proposal.md"]["max_words"] == 500
        else:
            assert peers == ["fact_checker", "editor"] and 2 <= len(rules["1"]) <= 3


def test_source_chunk_advice_is_specific_to_software():
    script = runpy.run_path(str(SCRIPT))
    for case in ("01", "02", "07", "08"):
        assert "ONE source chunk" in script["workflow"](case)
        assert script["output_cap"](case) == 12_288
    for case in ("05", "06"):
        assert "simulation" in script["workflow"](case)
        assert script["output_cap"](case) == 12_288
    for case in ("03", "04", "09", "10"):
        assert "write_python" not in script["workflow"](case)
        assert script["output_cap"](case) == 6144


def test_focused_software_keeps_the_request_and_a_real_question(sample, monkeypatch):
    script, folder, output = sample
    role = folder / script["ROLE"]
    role.write_text(
        role.read_text()
        .replace("checker", "dev")
        .replace("editor", "qa")
        .replace("clerk", "release")
    )
    index = script["prepare"].__globals__["INDEX"]
    rows = json.loads(index.read_text())
    rows["02"][role.name] = hashlib.sha256(role.read_bytes()).hexdigest()
    index.write_text(json.dumps(rows))
    request = script["prepare"]("02", folder, output, focused=True)
    protocol = json.loads((output / "protocol.json").read_text())
    assert protocol["focused"] and protocol["max_calls"] == 40
    assert protocol["workflow_sha256"] == {
        k: hashlib.sha256(v.encode()).hexdigest() for k, v in script["SOFTWARE_BRIEFS"].items()
    }

    def post(client, url, **kwargs):
        body = kwargs["json"]
        system, task = body["messages"]
        assert task == {"role": "user", "content": request}
        assert system["content"].startswith("Act as lead.")
        assert system["content"].endswith(script["SOFTWARE_BRIEFS"]["lead"])
        names = {t["function"]["name"] for t in body["tools"]}
        assert {"delegate_task", "ask_human", "finish_task", "import_artifact"} <= names
        assert "write_python" not in names and "append_python" not in names
        reply = batch(call("ask_human", question="How many?"))
        return httpx.Response(
            200,
            json={
                "model": COURSE_HKGAI_MODEL,
                "choices": [{"message": reply, "finish_reason": "tool_calls"}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 12, "total_tokens": 22},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", post)
    assert not script["run_team"]("02", output, request, "inert-key", focused=True)
    assert (
        json.loads((output / "metrics.json").read_text())["tasks"][0]["status"] == "WAITING_HUMAN"
    )


@pytest.mark.parametrize("case,role", [("04", "editor"), ("06", "risk")])
def test_focused_private_review_preserves_history_but_sends_only_current_version(
    sample, monkeypatch, case, role
):
    script, _, _ = sample
    request = "Use the mock figures."
    provider = script["EvaluationProvider"](None, "inert-key", request, case, focused_role=role)
    header = script["peer_review"].PACKET_PREFIX
    system = {"role": "system", "content": "Act as " + role}
    task = {"role": "user", "content": "[Group task 1 from human]\n" + request}
    delegation = {"role": "user", "content": "[Delegated task from parent]\nPlease check."}
    old = {"role": "user", "content": header + "old"}
    current = {"role": "user", "content": header + "updated"}
    messages = [
        system,
        task,
        delegation,
        old,
        {"role": "assistant", "content": "revise"},
        delegation,
        current,
    ]
    before = json.dumps(messages)
    tools = [{"function": {"name": "finish_task"}}]

    def send(self, clean, menu):
        assert clean[0]["content"].endswith(script["REVIEW_BRIEF"])
        assert clean[1:] == [{"role": "user", "content": request}, delegation, current]
        assert menu == tools
        return {"ok": True}

    monkeypatch.setattr(script["SchoolProvider"], "respond", send)
    assert provider.respond(messages, tools) == {"ok": True}
    assert json.dumps(messages) == before
    convo = script["requester_message"](messages, request)
    convo.append({"role": "user", "content": "Keep this correction."})
    assert script["current_review"](convo, request) == convo


def test_focused_tool_views_only_narrow_the_offered_subset(sample):
    script, _, _ = sample
    names = ["import_artifact", "read_python", "execute_python", "publish_artifact", "finish_task"]
    subset = [{"function": {"name": name}} for name in names]
    for role in script["CODE_TOOLS"]:
        menu = script["focused_tools"]("01", role, subset)
        assert all(t in subset for t in menu)
        assert subset[-1] in menu
        assert (subset[3] in menu) == (role == "dev")
        assert (subset[0] in menu) == (role != "dev")
    assert script["focused_tools"]("04", "fact_checker", subset[-1:]) == subset[-1:]
    assert script["focused_tools"]("05", "fund_manager", []) == []
