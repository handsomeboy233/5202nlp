"""Focused HTTP-level tests for the local chat wrapper (no network providers)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pytest

from nlp_agents import team_web
from nlp_agents.experience import ExperienceStore
from nlp_agents.providers import ProviderError, ProviderOutputLimitError
from nlp_agents.team import ScriptedTeamProvider

GIT_REMOTE = "https://github.com/acme/workbench.git"
GIT_TOKEN = "ghp_web_workbench_synthetic_token"


def call(call_id: str, name: str, **arguments):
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
            "stdout": "fake execution\n",
            "stderr": "",
            "timed_out": False,
            "truncated": False,
            "ok": True,
        }


class SandboxBook:
    def __init__(self):
        self.calls: list[str] = []

    def factory(self, workspace):
        return FakeSandbox(workspace, self.calls)


class Factory:
    def __init__(self, scripts=None):
        self.scripts = scripts or {}
        self.calls: list[str] = []
        self.lock = threading.Lock()

    def __call__(self, agent_id, state, budget):
        with self.lock:
            self.calls.append(agent_id)
        return ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)


class OutputLimitThenFinishProvider:
    def __init__(self, agent_id, state, attempts):
        self.agent_id = agent_id
        self.state = state
        self.attempts = attempts

    def respond(self, messages, tools):
        position = self.state.get("position", 0)
        self.state["position"] = position + 1
        self.attempts.append(position)
        if position == 0:
            raise ProviderOutputLimitError("Fake", "length")
        return assistant(calls=[call("f-retry", "finish_task", summary="Recovered.")])


class OutputLimitThenFinishFactory:
    def __init__(self):
        self.attempts = []
        self.lock = threading.Lock()

    def __call__(self, agent_id, state, budget):
        with self.lock:
            return OutputLimitThenFinishProvider(agent_id, state, self.attempts)


class ArtifactReplyProvider(ScriptedTeamProvider):
    """Scripted root that can quote an artifact id observed in tool results."""

    def respond(self, messages, tools):
        reply = super().respond(messages, tools)
        marker = reply.get("content")
        if marker not in {"@LATEST_ARTIFACT@", "@FIRST_ARTIFACT@"}:
            return reply
        artifact_id = self.state.get("first_artifact") if marker == "@FIRST_ARTIFACT@" else None
        if not isinstance(artifact_id, str):
            for message in reversed(messages):
                if not isinstance(message, dict) or message.get("role") != "tool":
                    continue
                try:
                    payload = json.loads(message.get("content"))
                except (TypeError, json.JSONDecodeError):
                    continue
                candidate = payload.get("artifact_id") if isinstance(payload, dict) else None
                if isinstance(candidate, str):
                    artifact_id = candidate
                    break
        assert isinstance(artifact_id, str)
        self.state.setdefault("first_artifact", artifact_id)
        reply["content"] = f"Revision artifact: {artifact_id}"
        return reply


class ArtifactReplyFactory(Factory):
    def __call__(self, agent_id, state, budget):
        with self.lock:
            self.calls.append(agent_id)
        return ArtifactReplyProvider(agent_id, self.scripts.get(agent_id, []), state)


class BlockingFactory(Factory):
    def __init__(self, scripts, block_agent="lead"):
        super().__init__(scripts)
        self.block_agent = block_agent
        self.entered = threading.Event()
        self.release = threading.Event()

    def __call__(self, agent_id, state, budget):
        with self.lock:
            self.calls.append(agent_id)
        return BlockingProvider(
            agent_id,
            self.scripts.get(agent_id, []),
            state,
            self,
            block=agent_id == self.block_agent,
        )


class BlockingProvider:
    def __init__(self, agent_id, responses, state, factory, *, block):
        self.agent_id = agent_id
        self.responses = responses
        self.state = state
        self.factory = factory
        self.block = block
        self.state.setdefault("position", 0)

    def respond(self, messages, tools):
        position = self.state["position"]
        if self.block and position == 0:
            self.factory.entered.set()
            assert self.factory.release.wait(5)
        self.state["position"] = position + 1
        return self.responses[position]


class FailingFactory:
    def __init__(self, secret):
        self.secret = secret
        self.calls = 0

    def __call__(self, agent_id, state, budget):
        self.calls += 1
        return FailingProvider(self.secret)


class FailingProvider:
    def __init__(self, secret):
        self.secret = secret

    def respond(self, messages, tools):
        raise ProviderError(f"provider failed with {self.secret} and Bearer abcdefghij")


class GitFlowProvider:
    """Two offline turns: snapshot a file, then request an approved push."""

    def __init__(self, agent_id, state):
        self.agent_id = agent_id
        self.state = state

    @staticmethod
    def _latest_commit(messages):
        for message in reversed(messages):
            if not isinstance(message, dict) or message.get("role") != "tool":
                continue
            try:
                payload = json.loads(message.get("content"))
            except (TypeError, json.JSONDecodeError):
                continue
            commit = payload.get("commit") if isinstance(payload, dict) else None
            if isinstance(commit, str) and len(commit) in {40, 64}:
                return commit
        raise AssertionError("snapshot commit was not observed")

    def respond(self, messages, tools):
        position = self.state.get("position", 0)
        self.state["position"] = position + 1
        if position == 0:
            return assistant(
                calls=[
                    call("w", "write_text", path="note.md", content="SYNTHETIC-GIT-BODY\n"),
                    call(
                        "g",
                        "git_snapshot_commit",
                        paths=["note.md"],
                        message="Synthetic web snapshot",
                    ),
                ]
            )
        if position == 1:
            return assistant(
                calls=[
                    call("p", "git_push", commit_sha=self._latest_commit(messages)),
                    call("f", "finish_task", summary="Git flow delivered."),
                ]
            )
        return assistant(calls=[call("f2", "finish_task", summary="Git flow complete.")])


class GitFlowFactory:
    def __init__(self):
        self.calls = []

    def __call__(self, agent_id, state, budget):
        self.calls.append(agent_id)
        return GitFlowProvider(agent_id, state)


class Client:
    def __init__(self, server, sessions_root: Path):
        self.server = server
        self.sessions_root = sessions_root
        self.base = f"http://127.0.0.1:{server.server_port}"

    def raw(self, method, path, body: bytes | None = None, headers=None):
        request_headers = dict(headers or {})
        request = Request(
            self.base + path,
            data=body,
            headers=request_headers,
            method=method,
        )
        try:
            with urlopen(request, timeout=8) as response:
                return response.status, dict(response.headers), response.read()
        except HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read()

    def request(self, method, path, body=None, headers=None):
        raw_body = None
        request_headers = dict(headers or {})
        if body is not None:
            raw_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            request_headers.setdefault("Content-Type", "application/json")
        status, response_headers, raw = self.raw(method, path, raw_body, request_headers)
        payload = json.loads(raw.decode("utf-8")) if raw else None
        return status, response_headers, payload

    def wait_job(self, session_id: str, timeout: float = 8.0):
        deadline = time.monotonic() + timeout
        last = None
        while time.monotonic() < deadline:
            status, _, last = self.request("GET", f"/api/sessions/{session_id}?channel=group")
            assert status == 200
            if last["job"]["status"] != "running":
                return last
            time.sleep(0.02)
        raise AssertionError(f"job did not finish: {last}")


@pytest.fixture
def server_factory(tmp_path, scenario_root):
    started = []

    def make(
        *,
        scripts=None,
        factory=None,
        allow_live=True,
        sessions_root=None,
        sandbox_factory=None,
        web_ui_dir=None,
        private_config=None,
        git_remote_url=None,
        git_token_file=None,
    ):
        root = Path(sessions_root) if sessions_root is not None else tmp_path / "web-chat"
        provider_factory = factory if factory is not None else Factory(scripts)
        server = team_web.make_server(
            scenario_root,
            root,
            host="127.0.0.1",
            port=0,
            allow_live=allow_live,
            private_config=private_config,
            provider_factory=provider_factory,
            sandbox_factory=sandbox_factory,
            web_ui_dir=web_ui_dir,
            git_remote_url=git_remote_url,
            git_token_file=git_token_file,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        client = Client(server, root)
        started.append((server, thread))
        return client, provider_factory

    yield make
    for server, thread in started:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def create_session(client, **overrides):
    body = {
        "profile": "scenario_1_software_engineering",
        "provider": "deepseek",
        "title": "Freeform test",
        "task": "Build a small local planning note.",
        "max_requests": 16,
    }
    body.update(overrides)
    status, _, payload = client.request("POST", "/api/sessions", body)
    assert status == 200, payload
    return payload


def write_git_token(tmp_path, token=GIT_TOKEN):
    path = tmp_path / "git-token.json"
    path.write_text(json.dumps({"NLP_GITHUB_TOKEN": token}), encoding="utf-8")
    return path


def prepare_web_git_push(client):
    session_id = create_session(client, title="Git session", enable_git=True)["id"]
    route = f"/api/sessions/{session_id}"
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    first = client.wait_job(session_id)
    assert first["job"]["status"] == "done"
    commit = first["summary"]["services"]["git"]["last_commit"]
    assert isinstance(commit, str) and len(commit) in {40, 64}

    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    paused = client.wait_job(session_id)
    assert paused["job"]["status"] == "paused"
    lead = client.request("GET", route + "?channel=lead")[2]
    pending = lead["pending"]
    assert pending["kind"] == "approval"
    assert pending["preview"]["tool"] == "git_push"
    assert pending["preview"]["commit"] == commit
    assert pending["preview"]["remote_url"] == GIT_REMOTE
    assert pending["preview"]["target_branch"] == f"refs/heads/workbench/{session_id}"
    assert pending["preview"]["files"] == ["note.md"]
    return session_id, pending


def test_web_git_opt_in_target_is_host_owned_and_immutable(server_factory, tmp_path):
    token_file = write_git_token(tmp_path)
    client, _ = server_factory(
        allow_live=True,
        git_remote_url=GIT_REMOTE,
        git_token_file=token_file,
    )

    status, _, config = client.request("GET", "/api/config")
    assert status == 200
    assert config["git_available"] is True
    assert config["git_remote_url"] == GIT_REMOTE
    assert GIT_TOKEN not in json.dumps(config)

    legacy = create_session(client, title="Legacy session")
    assert legacy["git_target"] is None
    legacy_state = _state(client, legacy["id"])
    assert legacy_state["config"]["git_enabled"] is False

    enabled = create_session(
        client,
        title="Git session",
        enable_git=True,
        git_remote_url="https://github.com/evil/override.git",
        git_branch="main",
    )
    session_id = enabled["id"]
    expected = {
        "remote_url": GIT_REMOTE,
        "branch": f"refs/heads/workbench/{session_id}",
    }
    assert enabled["git_target"] == expected
    state = _state(client, session_id)
    assert state["config"]["git_enabled"] is True
    assert state["config"]["git_remote_url"] == GIT_REMOTE
    assert state["config"]["git_branch"] == expected["branch"]
    assert GIT_TOKEN not in (client.sessions_root / session_id / "session.json").read_text(
        encoding="utf-8"
    )

    reloaded, _ = server_factory(
        allow_live=True,
        sessions_root=client.sessions_root,
        git_remote_url=GIT_REMOTE,
        git_token_file=token_file,
    )
    route = f"/api/sessions/{session_id}"
    assert reloaded.request("GET", route)[2]["git_target"] == expected
    legacy_route = f"/api/sessions/{legacy['id']}"
    assert reloaded.request("GET", legacy_route)[2]["git_target"] is None

    mismatched, _ = server_factory(
        allow_live=True,
        sessions_root=client.sessions_root,
        git_remote_url="https://github.com/acme/other.git",
        git_token_file=token_file,
    )
    assert mismatched.request("GET", route)[2]["git_target"] is None

    offline, _ = server_factory(
        allow_live=False,
        sessions_root=client.sessions_root,
        git_remote_url=GIT_REMOTE,
        git_token_file=token_file,
    )
    assert offline.request("GET", "/api/config")[2]["git_available"] is False
    assert offline.request("GET", route)[2]["git_target"] is None

    config_path = client.sessions_root / session_id / "session.json"
    state["config"]["git_branch"] = "refs/heads/workbench/" + legacy["id"]
    config_path.write_text(json.dumps(state))
    assert reloaded.request("GET", route)[2]["git_target"] is None


def test_web_git_enable_requires_host_remote_credential_and_bool(server_factory, tmp_path):
    bare, _ = server_factory(allow_live=False)
    status, _, payload = bare.request(
        "POST",
        "/api/sessions",
        {
            "profile": "scenario_1_software_engineering",
            "provider": "deepseek",
            "task": "Git must stay unavailable.",
            "enable_git": True,
        },
    )
    assert status == 400
    assert payload["error"]["code"] == "git_unavailable"
    assert bare.request("GET", "/api/config")[2]["git_available"] is False

    status, _, payload = bare.request(
        "POST",
        "/api/sessions",
        {
            "profile": "scenario_1_software_engineering",
            "provider": "deepseek",
            "task": "Invalid flag.",
            "enable_git": 1,
        },
    )
    assert status == 400
    assert payload["error"]["code"] == "invalid_enable_git"

    token_file = write_git_token(tmp_path)
    remote_only, _ = server_factory(allow_live=True, git_remote_url=GIT_REMOTE)
    assert remote_only.request("GET", "/api/config")[2]["git_available"] is False
    status, _, payload = remote_only.request(
        "POST",
        "/api/sessions",
        {
            "profile": "scenario_1_software_engineering",
            "provider": "deepseek",
            "task": "No credential.",
            "enable_git": True,
        },
    )
    assert status == 400
    assert payload["error"]["code"] == "git_unavailable"

    token_only, _ = server_factory(
        allow_live=False,
        git_token_file=token_file,
    )
    config = token_only.request("GET", "/api/config")[2]
    assert config["git_available"] is False
    assert config["git_remote_url"] is None


def test_web_git_push_preview_and_approval_are_scoped(server_factory, tmp_path, monkeypatch):
    remote = tmp_path / "acceptance.git"
    subprocess.run(["git", "init", "--bare", "-q", str(remote)], check=True)
    original_service = team_web.GitWorkspaceService

    def local_transport(command, env, timeout):
        assert command[-2] == "origin"
        return subprocess.run(
            [*command[:-2], str(remote), command[-1]],
            check=False,
            capture_output=True,
            timeout=timeout,
        )

    def local_service(*args, **kwargs):
        return original_service(*args, push_transport=local_transport, **kwargs)

    monkeypatch.setattr(team_web, "GitWorkspaceService", local_service)
    token_file = write_git_token(tmp_path)
    client, _ = server_factory(
        factory=GitFlowFactory(),
        allow_live=True,
        git_remote_url=GIT_REMOTE,
        git_token_file=token_file,
    )
    session_id, pending = prepare_web_git_push(client)
    route = f"/api/sessions/{session_id}"

    group = client.request("GET", route + "?channel=group")[2]
    assert group["pending"] is None
    assert group["files"] == []
    assert group["git_target"] == {
        "remote_url": GIT_REMOTE,
        "branch": f"refs/heads/workbench/{session_id}",
    }
    group_text = json.dumps(group, ensure_ascii=False)
    assert "SYNTHETIC-GIT-BODY" not in group_text
    assert "note.md" not in group_text

    assert not subprocess.check_output(["git", "--git-dir", str(remote), "for-each-ref"])
    status, _, approved = client.request(
        "POST",
        route + "/reply",
        {"request_id": pending["request_id"], "text": "", "decision": "approve"},
    )
    assert status == 200, approved
    assert approved["pending"] is None
    ref = pending["preview"]["target_branch"]
    git = ["git", "--git-dir", str(remote)]
    assert (
        subprocess.check_output([*git, "rev-parse", ref], text=True).strip()
        == pending["preview"]["commit"]
    )
    assert (
        subprocess.check_output([*git, "show", f"{ref}:note.md"], text=True)
        == "SYNTHETIC-GIT-BODY\n"
    )
    assert GIT_TOKEN not in (client.sessions_root / session_id / "session.json").read_text(
        encoding="utf-8"
    )


def test_web_git_rejection_and_failed_push_never_leak_token(server_factory, tmp_path, monkeypatch):
    pushes = []

    original_service = team_web.GitWorkspaceService

    def failing_transport(command, env, timeout):
        pushes.append(command[-1].split(":")[0])
        return {"returncode": 1, "stderr": f"remote rejected token {GIT_TOKEN}"}

    def local_service(*args, **kwargs):
        return original_service(*args, push_transport=failing_transport, **kwargs)

    monkeypatch.setattr(team_web, "GitWorkspaceService", local_service)
    token_file = write_git_token(tmp_path)
    client, _ = server_factory(
        factory=GitFlowFactory(),
        allow_live=True,
        git_remote_url=GIT_REMOTE,
        git_token_file=token_file,
    )
    session_id, pending = prepare_web_git_push(client)
    route = f"/api/sessions/{session_id}"

    status, _, rejected = client.request(
        "POST",
        route + "/reply",
        {"request_id": pending["request_id"], "text": "", "decision": "reject"},
    )
    assert status == 200, rejected
    assert pushes == []
    state = _state(client, session_id)
    assert any(event["type"] == "tool_approval" for event in state["event_log"])
    assert GIT_TOKEN not in json.dumps(rejected, ensure_ascii=False)

    second_id, second_pending = prepare_web_git_push(client)
    status, _, failed = client.request(
        "POST",
        f"/api/sessions/{second_id}/reply",
        {"request_id": second_pending["request_id"], "text": "", "decision": "approve"},
    )
    assert status == 200, failed
    assert pushes == [second_pending["preview"]["commit"]]
    lead = client.request("GET", f"/api/sessions/{second_id}?channel=lead")[2]
    assert GIT_TOKEN not in json.dumps(lead, ensure_ascii=False)
    assert GIT_TOKEN not in json.dumps(failed, ensure_ascii=False)
    assert GIT_TOKEN not in (client.sessions_root / second_id / "session.json").read_text(
        encoding="utf-8"
    )


def test_config_create_freeform_and_zero_provider_calls(server_factory):
    client, factory = server_factory(allow_live=False)

    status, _, config = client.request("GET", "/api/config")
    assert status == 200
    assert config["allow_live"] is False
    assert config["max_batch_steps"] == 3
    assert [item["id"] for item in config["providers"]] == ["deepseek", "school"]
    assert config["profiles"][0]["roles"][0]["agent_id"] == "lead"

    task = (
        "Invent a freeform fixture task with no course answer.\n"
        "Include this tiny example:\n```python\nprint('fixture')\n```"
    )
    snapshot = create_session(client, task=task, max_requests=7)
    assert snapshot["id"] and len(snapshot["id"]) == 32
    assert snapshot["channel"] == "group"
    assert snapshot["job"]["status"] == "idle"
    assert snapshot["summary"]["tasks"]["1"]["status"] == "running"
    assert snapshot["summary"]["budget"]["max_requests"] == 7
    assert snapshot["summary"]["budget"]["requests_used"] == 0
    assert [role["agent_id"] for role in snapshot["roles"]] == ["lead", "dev", "qa", "release"]
    assert factory.calls == []

    state = json.loads((client.sessions_root / snapshot["id"] / "session.json").read_text())
    assert state["scenario"]["tasks"][0]["text"] == task
    assert state["scenario"]["tasks"][1]["text"]
    assert state["scenario"]["roles"][0]["prompt"].startswith("Synthetic role prompt")
    assert state["tasks"]["1"]["delivered"] is False
    assert state["event_log"][0]["type"] == "task_started"


def test_create_session_reuses_only_validated_same_role_memory(server_factory):
    client, _ = server_factory(allow_live=False)
    source = create_session(client, title="Memory source")
    source_id = source["id"]
    memory_root = client.sessions_root / source_id / "memory"
    lead = ExperienceStore(memory_root, "lead")
    accepted = lead.add_candidate(
        source_task_id="1",
        lesson="Reusable lead lesson.",
        keywords=["checklist"],
        evidence=["human observed the lead artifact"],
    )
    lead.validate(accepted["id"], "Human accepted the lead artifact.")
    lead.add_candidate(
        source_task_id="1",
        lesson="Unapproved candidate must not move.",
        keywords=["candidate"],
        evidence=["model proposal"],
    )
    dev = ExperienceStore(memory_root, "dev")
    developer = dev.add_candidate(
        source_task_id="1",
        lesson="Developer lesson stays with the developer.",
        keywords=["implementation"],
        evidence=["human observed the developer artifact"],
    )
    dev.validate(developer["id"], "Human accepted the developer artifact.")
    source_before = json.loads(json.dumps(lead.records()))

    target = create_session(
        client,
        title="Memory target",
        memory_source_session_id=source_id,
    )
    target_id = target["id"]
    target_root = client.sessions_root / target_id / "memory"
    copied = ExperienceStore(target_root, "lead").records()
    assert [record["id"] for record in copied] == [accepted["id"]]
    assert copied[0]["lesson"] == "Reusable lead lesson."
    assert copied[0]["source_session_id"] == _state(client, source_id)["session_id"]
    assert copied[0]["status"] == "validated"
    target_dev = ExperienceStore(target_root, "dev").records()
    assert [record["id"] for record in target_dev] == [developer["id"]]
    assert ExperienceStore(target_root, "qa").records() == []
    assert lead.records() == source_before

    before = {child.name for child in client.sessions_root.iterdir() if child.is_dir()}
    status, _, payload = client.request(
        "POST",
        "/api/sessions",
        {
            "profile": "scenario_2_newsroom",
            "provider": "deepseek",
            "task": "Different profile.",
            "memory_source_session_id": source_id,
        },
    )
    assert status == 400
    assert payload["error"]["code"] == "memory_source_profile_mismatch"
    assert before == {child.name for child in client.sessions_root.iterdir() if child.is_dir()}


def test_create_session_rejects_busy_or_incompatible_memory_source_without_mutation(
    server_factory,
):
    client, _ = server_factory(allow_live=False)
    source = create_session(client, title="Memory source")
    source_id = source["id"]
    before = {child.name for child in client.sessions_root.iterdir() if child.is_dir()}
    record = client.server.app.records[source_id]

    assert record.lock.acquire(blocking=False)
    try:
        status, _, payload = client.request(
            "POST",
            "/api/sessions",
            {
                "profile": "scenario_1_software_engineering",
                "provider": "deepseek",
                "task": "Wait for the source lock.",
                "memory_source_session_id": source_id,
            },
        )
    finally:
        record.lock.release()
    assert status == 409
    assert payload["error"]["code"] == "job_busy"
    assert before == {child.name for child in client.sessions_root.iterdir() if child.is_dir()}

    state_path = client.sessions_root / source_id / "session.json"
    from nlp_agents.team import TeamRuntime

    with TeamRuntime.load(state_path).exclusive_operation():
        status, _, payload = client.request(
            "POST",
            "/api/sessions",
            {
                "profile": "scenario_1_software_engineering",
                "provider": "deepseek",
                "task": "Wait for an external CLI writer.",
                "memory_source_session_id": source_id,
            },
        )
    assert status == 409
    assert payload["error"]["code"] == "session_busy"
    assert before == {child.name for child in client.sessions_root.iterdir() if child.is_dir()}

    state = json.loads(state_path.read_text(encoding="utf-8"))
    state["scenario"]["roles"][0]["prompt"] = "An incompatible source prompt."
    state["agents"]["lead"]["prompt"] = "An incompatible source prompt."
    state_path.write_text(json.dumps(state), encoding="utf-8")
    status, _, payload = client.request(
        "POST",
        "/api/sessions",
        {
            "profile": "scenario_1_software_engineering",
            "provider": "deepseek",
            "task": "Reject the incompatible role.",
            "memory_source_session_id": source_id,
        },
    )
    assert status == 400
    assert payload["error"]["code"] == "memory_role_mismatch"
    assert before == {child.name for child in client.sessions_root.iterdir() if child.is_dir()}

    status, _, payload = client.request(
        "POST",
        "/api/sessions",
        {
            "profile": "scenario_1_software_engineering",
            "provider": "deepseek",
            "task": "Missing source.",
            "memory_source_session_id": "0" * 32,
        },
    )
    assert status == 404
    assert payload["error"]["code"] == "memory_source_missing"
    assert before == {child.name for child in client.sessions_root.iterdir() if child.is_dir()}


def test_delivered_followup_reopens_root1_archives_and_keeps_budget(server_factory):
    scripts = {
        "lead": [
            assistant(calls=[call("f1", "finish_task", summary="First delivery.")]),
            assistant(calls=[call("f2", "finish_task", summary="Revised delivery.")]),
        ]
    }
    client, factory = server_factory(scripts=scripts)
    snapshot = create_session(client)
    session_id = snapshot["id"]

    status, _, _ = client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})
    assert status == 200
    done = client.wait_job(session_id)
    assert done["summary"]["tasks"]["1"]["delivered"] is True
    assert done["summary"]["budget"]["requests_used"] == 1

    status, _, reopened = client.request(
        "POST",
        f"/api/sessions/{session_id}/message",
        {"recipient": "group", "text": "Please revise the delivered note."},
    )
    assert status == 200, reopened
    assert reopened["summary"]["tasks"]["1"]["delivered"] is False
    assert reopened["summary"]["tasks"]["1"]["verdict"] == "unreviewed"
    assert reopened["summary"]["queue_length"] == 1
    assert reopened["summary"]["budget"]["requests_used"] == 1
    assert any(
        event["type"] == "session_revision" for event in _state(client, session_id)["event_log"]
    )

    archives = sorted((client.sessions_root / session_id / "archive").iterdir())
    assert len(archives) == 1
    archived = json.loads(archives[0].read_text())
    assert archived["tasks"]["1"]["delivered"] is True
    assert archived["budget"]["requests_used"] == 1

    status, _, _ = client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})
    assert status == 200
    revised = client.wait_job(session_id)
    assert revised["summary"]["tasks"]["1"]["delivered"] is True
    assert revised["summary"]["tasks"]["1"]["human_acceptance"] == "unverified"
    assert revised["summary"]["tasks"]["1"]["verdict"] == "unreviewed"
    assert revised["summary"]["budget"]["requests_used"] == 2
    assert len(factory.calls) == 2


def _state(client, session_id):
    return json.loads((client.sessions_root / session_id / "session.json").read_text())


def test_auto_revision_artifact_reply_finishes_only_for_fresh_root_publication(server_factory):
    scripts = {
        "lead": [
            assistant(calls=[call("f0", "finish_task", summary="Initial delivery.")]),
            assistant(
                calls=[
                    call("w1", "write_text", path="revision-one.md", content="revision one"),
                    call("p1", "publish_artifact", path="revision-one.md", recipients=["qa"]),
                ]
            ),
            assistant(content="@LATEST_ARTIFACT@"),
            assistant(
                calls=[
                    call("w2", "write_text", path="revision-two.md", content="revision two"),
                    call("p2", "publish_artifact", path="revision-two.md", recipients=["qa"]),
                ]
            ),
            assistant(content="Finished without naming the artifact."),
            assistant(content="@FIRST_ARTIFACT@"),
        ]
    }
    client, _ = server_factory(factory=ArtifactReplyFactory(scripts))
    session_id = create_session(client)["id"]
    route = f"/api/sessions/{session_id}"

    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    first = client.wait_job(session_id)
    assert first["job"]["status"] == "done"
    assert first["summary"]["tasks"]["1"]["delivered"] is True

    assert (
        client.request(
            "POST",
            route + "/message",
            {"recipient": "group", "text": "Revise with a new artifact."},
        )[0]
        == 200
    )
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    delivered = client.wait_job(session_id)
    state = _state(client, session_id)
    artifacts = state["artifacts"]
    assert len(artifacts) == 1
    artifact_id = next(iter(artifacts))
    assert delivered["job"]["status"] == "done"
    assert delivered["job"]["mode"] == "auto"
    assert delivered["summary"]["tasks"]["1"]["delivered"] is True
    assert delivered["summary"]["tasks"]["1"]["human_acceptance"] == "unverified"
    assert delivered["summary"]["tasks"]["1"]["verdict"] == "unreviewed"
    assert delivered["summary"]["tasks"]["1"]["summary"] == f"Revision artifact: {artifact_id}"
    finish_events = [event for event in state["event_log"] if event["type"] == "finish_task"]
    assert len(finish_events) == 2
    assert finish_events[-1]["sender"] == "lead"
    assert finish_events[-1]["content"] == f"Revision artifact: {artifact_id}"
    assert artifact_id in json.dumps(
        client.request("GET", f"{route}?channel=group")[2], ensure_ascii=False
    )

    assert (
        client.request(
            "POST",
            route + "/message",
            {"recipient": "group", "text": "Revise again, but reply plainly."},
        )[0]
        == 200
    )
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    plain = client.wait_job(session_id)
    state = _state(client, session_id)
    assert len(state["artifacts"]) == 2
    assert plain["job"]["status"] == "done"
    assert plain["summary"]["tasks"]["1"]["delivered"] is False
    assert plain["summary"]["tasks"]["1"]["status"] == "running"
    assert state["active_item"] is None
    assert state["queue"] == []

    assert (
        client.request(
            "POST",
            route + "/message",
            {"recipient": "group", "text": "Please resend the old artifact id."},
        )[0]
        == 200
    )
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    aged = client.wait_job(session_id)
    state = _state(client, session_id)
    revisions = [event for event in state["event_log"] if event["type"] == "session_revision"]
    finish_events = [event for event in state["event_log"] if event["type"] == "finish_task"]
    assert len(revisions) == 2
    assert len(finish_events) == 2
    assert aged["job"]["status"] == "done"
    assert aged["summary"]["tasks"]["1"]["delivered"] is False
    assert aged["summary"]["tasks"]["1"]["status"] == "running"
    assert aged["summary"]["tasks"]["1"]["summary"] is None
    assert state["active_item"] is None
    assert state["queue"] == []


def test_async_job_reentry_polling_and_step_limit(server_factory):
    scripts = {
        "lead": [
            assistant(calls=[call("d1", "delegate_task", recipient="dev", task="small task")])
        ],
        "dev": [assistant(content="finished")],
    }
    factory = BlockingFactory(scripts)
    client, _ = server_factory(factory=factory)
    snapshot = create_session(client)
    session_id = snapshot["id"]

    status, _, started = client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 2})
    assert status == 200
    assert started["job"]["status"] == "running"
    assert factory.entered.wait(5)

    polled = client.request("GET", f"/api/sessions/{session_id}?channel=group")[2]
    assert polled["busy"] is True
    assert len(factory.calls) == 1

    status, _, busy = client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})
    assert status == 409
    assert busy["error"]["code"] == "job_busy"

    status, _, busy = client.request(
        "POST",
        f"/api/sessions/{session_id}/message",
        {"recipient": "group", "text": "should wait"},
    )
    assert status == 409
    assert busy["error"]["code"] == "job_busy"

    factory.release.set()
    finished = client.wait_job(session_id)
    assert finished["job"]["status"] == "done"
    assert finished["job"]["steps_completed"] == 2
    assert len(factory.calls) == 2


def test_channel_privacy_and_pending_only_on_matching_role(server_factory):
    scripts = {
        "lead": [
            assistant(
                content="SECRET-LEAD-ANALYSIS",
                calls=[
                    call("g1", "send_message", recipient="group", content="PUBLIC-NOTE"),
                    call("p1", "send_message", recipient="dev", content="DEV-PRIVATE-NOTE"),
                    call("h1", "ask_human", question="SECRET-QUESTION"),
                ],
            )
        ]
    }
    client, _ = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    paused = client.wait_job(session_id)
    assert paused["job"]["status"] == "paused"

    group = client.request("GET", f"/api/sessions/{session_id}?channel=group")[2]
    group_text = json.dumps(group, ensure_ascii=False)
    assert "PUBLIC-NOTE" in group_text
    assert "SECRET-LEAD-ANALYSIS" not in group_text
    assert "DEV-PRIVATE-NOTE" not in group_text
    assert "SECRET-QUESTION" not in group_text
    assert group["pending"] is None
    assert group["summary"]["pending_human"] is None
    assert group["files"] == []
    assert all(
        set(item) == {"id", "agent_id", "type", "status", "timestamp"} for item in group["activity"]
    )

    lead = client.request("GET", f"/api/sessions/{session_id}?channel=lead")[2]
    assert "SECRET-LEAD-ANALYSIS" in json.dumps(lead, ensure_ascii=False)
    assert lead["pending"]["kind"] == "question"
    assert lead["pending"]["question"] == "SECRET-QUESTION"

    dev = client.request("GET", f"/api/sessions/{session_id}?channel=dev")[2]
    dev_text = json.dumps(dev, ensure_ascii=False)
    assert "DEV-PRIVATE-NOTE" in dev_text
    assert "SECRET-LEAD-ANALYSIS" not in dev_text
    assert dev["pending"] is None

    qa = client.request("GET", f"/api/sessions/{session_id}?channel=qa")[2]
    qa_text = json.dumps(qa, ensure_ascii=False)
    assert "PUBLIC-NOTE" in qa_text
    assert "SECRET-LEAD-ANALYSIS" not in qa_text
    assert "DEV-PRIVATE-NOTE" not in qa_text


def test_question_reply_is_exactly_once(server_factory):
    scripts = {"lead": [assistant(calls=[call("h1", "ask_human", question="Clarify please?")])]}
    client, _ = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)
    pending = client.request("GET", f"/api/sessions/{session_id}?channel=lead")[2]["pending"]
    assert pending["kind"] == "question"

    status, _, answered = client.request(
        "POST",
        f"/api/sessions/{session_id}/reply",
        {"request_id": pending["request_id"], "text": "Use the smaller scope."},
    )
    assert status == 200
    assert answered["pending"] is None
    state = _state(client, session_id)
    assert state["answered_request_ids"] == [pending["request_id"]]
    assert sum(event["type"] == "human_reply" for event in state["event_log"]) == 1

    status, _, duplicate = client.request(
        "POST",
        f"/api/sessions/{session_id}/reply",
        {"request_id": pending["request_id"], "text": "again"},
    )
    assert status == 409
    assert duplicate["error"]["code"] == "already_answered"


def test_auto_run_stops_at_budget_then_resumes_saved_work(server_factory):
    book = SandboxBook()
    scripts = {
        "lead": [
            assistant(calls=[call("x1", "execute_python", code="print(1)")]),
            assistant(calls=[call("w1", "write_text", path="draft.md", content="draft")]),
            assistant(calls=[call("c1", "count_words", text="draft")]),
            assistant(calls=[call("c2", "count_words", text="draft")]),
            assistant(calls=[call("f1", "finish_task", summary="Draft ready.")]),
        ]
    }
    client, _ = server_factory(scripts=scripts, sandbox_factory=book.factory)
    session_id = create_session(client, max_requests=4)["id"]
    route = f"/api/sessions/{session_id}"
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    stopped = client.wait_job(session_id)
    assert stopped["summary"]["budget"]["requests_used"] == 4
    assert stopped["job"]["error"]["code"] == "budget_exhausted"
    assert book.calls == ["print(1)"]
    assert client.request("POST", route + "/budget", {"max_requests": 4})[0] == 409
    status, _, raised = client.request("POST", route + "/budget", {"max_requests": 224})
    assert status == 200
    assert raised["summary"]["budget"]["max_requests"] == 224
    assert raised["summary"]["budget"]["requests_used"] == 4
    status, _, too_high = client.request("POST", route + "/budget", {"max_requests": 513})
    assert status == 400
    assert too_high["error"]["code"] == "invalid_max_requests"
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    delivered = client.wait_job(session_id)["summary"]
    assert delivered["tasks"]["1"]["delivered"] is True
    assert delivered["budget"]["requests_used"] == 5


@pytest.mark.parametrize("fail_before_auto_run", [False, True])
def test_auto_run_recovers_saved_output_limit_and_preserves_counters(
    server_factory, fail_before_auto_run
):
    factory = OutputLimitThenFinishFactory()
    client, _ = server_factory(factory=factory)
    session_id = create_session(client, max_requests=16)["id"]
    route = f"/api/sessions/{session_id}"
    assert _state(client, session_id)["config"]["requested_output_tokens"] == 4096

    if fail_before_auto_run:
        assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
        failed = client.wait_job(session_id)
        assert failed["job"]["error"]["code"] == "provider_output_limit"
        assert failed["summary"]["budget"]["requests_used"] == 1

    status, _, started = client.request("POST", route + "/run", {"auto": True})
    assert status == 200, started
    done = client.wait_job(session_id)
    assert done["job"]["status"] == "done"
    assert done["summary"]["tasks"]["1"]["delivered"] is True
    assert done["summary"]["budget"]["requests_used"] == 2
    assert done["summary"]["budget"]["steps_used"] == 2

    state = _state(client, session_id)
    assert state["config"]["requested_output_tokens"] == 8192
    retries = [event for event in state["event_log"] if event["type"] == "task_retry"]
    assert len(retries) == 1
    assert retries[0]["old_max_output_tokens"] == 4096
    assert retries[0]["new_max_output_tokens"] == 8192
    assert retries[0]["sender"] == "runtime"
    assert retries[0]["original_error"]["code"] == "provider_output_limit"
    assert retries[0]["original_error"]["finish_reason"] == "length"
    assert len([event for event in state["event_log"] if event["type"] == "provider_error"]) == 1
    assert state["queue"] == []
    assert state["active_item"] is None
    assert factory.attempts == [0, 1]


def test_approval_preview_gate_exactly_once_and_sandbox_execution(server_factory, tmp_path):
    scripts = {
        "lead": [assistant(calls=[call("x1", "execute_python", code="print('APPROVED-CODE')")])]
    }
    book = SandboxBook()
    root = tmp_path / "shared-web-chat"
    live, _ = server_factory(
        scripts=scripts, allow_live=True, sessions_root=root, sandbox_factory=book.factory
    )
    session_id = create_session(live, require_execution_approval=True)["id"]
    assert live.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    paused = live.wait_job(session_id)
    assert paused["job"]["status"] == "paused"

    lead = live.request("GET", f"/api/sessions/{session_id}?channel=lead")[2]
    pending = lead["pending"]
    assert pending["kind"] == "approval"
    assert pending["preview"]["tool"] == "execute_python"
    assert "APPROVED-CODE" in pending["preview"]["code"]

    offline, _ = server_factory(
        scripts=scripts, allow_live=False, sessions_root=root, sandbox_factory=book.factory
    )
    status, _, denied = offline.request(
        "POST",
        f"/api/sessions/{session_id}/reply",
        {"request_id": pending["request_id"], "text": "", "decision": "approve"},
    )
    assert status == 409
    assert denied["error"]["code"] == "live_not_allowed"
    assert book.calls == []

    status, _, approved = live.request(
        "POST",
        f"/api/sessions/{session_id}/reply",
        {"request_id": pending["request_id"], "text": "", "decision": "approve"},
    )
    assert status == 200
    assert approved["pending"] is None
    assert book.calls == ["print('APPROVED-CODE')"]
    state = _state(live, session_id)
    assert sum(event["type"] == "tool_approval" for event in state["event_log"]) == 1

    status, _, duplicate = live.request(
        "POST",
        f"/api/sessions/{session_id}/reply",
        {"request_id": pending["request_id"], "text": "", "decision": "approve"},
    )
    assert status == 409
    assert duplicate["error"]["code"] == "already_answered"
    assert book.calls == ["print('APPROVED-CODE')"]


def test_file_bounds_symlinks_origin_host_and_private_config(server_factory):
    secret = "sk-VERYSECRET123456"
    client, _ = server_factory(allow_live=False, private_config={"DEEPSEEK_API_KEY": secret})
    session_id = create_session(client)["id"]
    state = _state(client, session_id)
    lead_dir = client.sessions_root / session_id / state["workspace_root"] / "lead"
    lead_dir.mkdir(parents=True, exist_ok=True)
    (lead_dir / "note.md").write_text("SAFE-FILE-CONTENT", encoding="utf-8")
    (lead_dir / "secret.md").write_text("PRIVATE-CONTENT", encoding="utf-8")
    (lead_dir / "big.py").write_text("x" * (64 * 1024 + 10), encoding="utf-8")
    (lead_dir / "hidden.md").write_text("hidden", encoding="utf-8")
    (lead_dir / "link.md").symlink_to(lead_dir / "secret.md")

    query = urlencode({"agent_id": "lead", "path": "note.md"})
    status, _, file_payload = client.request("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert file_payload["content"] == "SAFE-FILE-CONTENT"
    assert file_payload["truncated"] is False

    query = urlencode({"agent_id": "lead", "path": "big.py"})
    status, _, big = client.request("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert big["truncated"] is True
    assert len(big["content"].encode("utf-8")) <= 64 * 1024

    query = urlencode({"agent_id": "lead", "path": "note.md", "download": "1"})
    status, headers, raw = client.raw("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert raw == b"SAFE-FILE-CONTENT"
    lowered = {key.lower(): value for key, value in headers.items()}
    assert lowered["content-type"].startswith("text/plain")
    assert lowered["content-disposition"].startswith("attachment;")

    traversal = urlencode({"agent_id": "lead", "path": "../secret.md"})
    assert client.request("GET", f"/api/sessions/{session_id}/file?{traversal}")[0] == 400
    hidden = urlencode({"agent_id": "lead", "path": ".hidden.md"})
    assert client.request("GET", f"/api/sessions/{session_id}/file?{hidden}")[0] == 400
    symlink = urlencode({"agent_id": "lead", "path": "link.md"})
    assert client.request("GET", f"/api/sessions/{session_id}/file?{symlink}")[0] == 400
    wrong_agent = urlencode({"agent_id": "qa", "path": "note.md"})
    assert client.request("GET", f"/api/sessions/{session_id}/file?{wrong_agent}")[0] == 404

    status, _, payload = client.request("GET", "/api/config")
    assert status == 200
    assert secret not in json.dumps(payload)

    status, _, rejected = client.request(
        "POST",
        "/api/sessions",
        {"profile": "scenario_1_software_engineering", "provider": "deepseek", "task": "x"},
        headers={"Origin": "https://evil.example"},
    )
    assert status == 403
    assert rejected["error"]["code"] == "invalid_origin"

    status, _, rejected = client.request("GET", "/api/config", headers={"Host": "evil.example"})
    assert status == 403
    assert rejected["error"]["code"] == "invalid_host"

    status = client.raw(
        "POST",
        "/api/sessions",
        b"{not-json",
        {"Content-Type": "application/json"},
    )[0]
    assert status == 400


def test_file_preview_keeps_risk_words_and_masks_short_and_long_tokens(server_factory):
    short_token = "sk-SHORTTOKEN123456"
    known_token = "sk-KNOWNEMBEDDED123456"
    long_token = "sk-UNKNOWNPAYLOAD0123456789ABCDEF"
    bearer_payload = "MiXeDBearerToken123456"
    content = (
        f"{short_token} risk-buffer risk-buffer risk-adjusted\n"
        f"known: known-prefix{known_token}known-suffix\n"
        f"long: long-prefix{long_token} long-suffix\n"
        f"bearer: bEaReR {bearer_payload}\n"
    )
    client, _ = server_factory(
        allow_live=False, private_config={"DEEPSEEK_API_KEY": known_token}
    )
    session_id = create_session(client)["id"]
    runtime = team_web.TeamRuntime.load(
        client.sessions_root / session_id / "session.json"
    )
    runtime.workspaces["lead"].write_text("redaction.md", content)
    query = urlencode({"agent_id": "lead", "path": "redaction.md"})
    status, _, preview = client.request(
        "GET", f"/api/sessions/{session_id}/file?{query}"
    )
    assert status == 200
    text = preview["content"]
    assert text.count("risk-buffer") == 2
    assert "risk-adjusted" in text
    assert short_token not in text
    assert known_token not in text
    assert long_token not in text
    assert bearer_payload not in text
    assert "known-prefix[redacted]known-suffix" in text
    assert "long-prefix[redacted] long-suffix" in text


def test_registered_html_download_is_complete_but_preview_stays_bounded(server_factory):
    client, _ = server_factory(allow_live=False)
    session_id = create_session(client, enable_html_slides=True)["id"]
    runtime = team_web.TeamRuntime.load(
        client.sessions_root / session_id / "session.json"
    )
    source = "# Large renderer export\n\n" + "Body.\n\n" * 7000
    runtime.workspaces["lead"].write_text("large-deck.md", source)
    export = runtime.export_slides(
        "lead", "1", "large-deck.md", "large-deck.html", "Large deck"
    )
    expected = (
        runtime.workspaces["lead"].agent_dir / "large-deck.html"
    ).read_bytes()
    assert len(expected) == export["size_bytes"]
    assert len(expected) > team_web.MAX_FILE_BYTES
    assert expected.rstrip().endswith(b"</script>\n</body>\n</html>")

    query = urlencode({"agent_id": "lead", "path": "large-deck.html"})
    status, _, preview = client.request("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert preview["truncated"] is True
    preview_bytes = preview["content"].encode("utf-8")
    assert len(preview_bytes) == team_web.MAX_FILE_BYTES
    assert not preview_bytes.rstrip().endswith(b"</html>")

    query = urlencode(
        {"agent_id": "lead", "path": "large-deck.html", "download": "1"}
    )
    status, headers, raw = client.raw("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert raw == expected
    lowered = {key.lower(): value for key, value in headers.items()}
    assert lowered["content-type"].startswith("text/plain")
    assert lowered["content-disposition"].startswith("attachment;")
    assert lowered["content-length"] == str(len(expected))

    unregistered = (
        b"<html><body>"
        + b"u" * (team_web.MAX_FILE_BYTES + 1024)
        + b"</body></html>"
    )
    (runtime.workspaces["lead"].agent_dir / "unregistered.html").write_bytes(
        unregistered
    )
    query = urlencode({"agent_id": "lead", "path": "unregistered.html"})
    status, _, preview = client.request("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert preview["truncated"] is True
    query = urlencode(
        {"agent_id": "lead", "path": "unregistered.html", "download": "1"}
    )
    status, _, raw = client.raw("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert raw == unregistered[: team_web.MAX_FILE_BYTES]


def test_registered_html_download_rejects_redacted_export_and_clean_hash_matches(
    server_factory,
):
    sentinel = "sk-SENTINEL-DOWNLOAD-123456"
    client, _ = server_factory(
        allow_live=False, private_config={"DEEPSEEK_API_KEY": sentinel}
    )
    session_id = create_session(client, enable_html_slides=True)["id"]
    runtime = team_web.TeamRuntime.load(
        client.sessions_root / session_id / "session.json"
    )
    source = "# Synthetic sentinel deck\n\nCredential: " + sentinel + "\n"
    runtime.workspaces["lead"].write_text("sentinel-deck.md", source)
    sentinel_export = runtime.export_slides(
        "lead", "1", "sentinel-deck.md", "sentinel-deck.html", "Sentinel deck"
    )
    sentinel_file = runtime.workspaces["lead"].agent_dir / "sentinel-deck.html"
    sentinel_bytes = sentinel_file.read_bytes()
    assert sentinel.encode() in sentinel_bytes
    assert hashlib.sha256(sentinel_bytes).hexdigest() == sentinel_export["sha256"]

    query = urlencode(
        {"agent_id": "lead", "path": "sentinel-deck.html", "download": "1"}
    )
    status, _, raw = client.raw("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 409
    assert sentinel.encode() not in raw
    assert b"export_redacted" in raw

    ordinary = runtime.workspaces["lead"].agent_dir / "ordinary.md"
    ordinary.write_text(f"Credential: {sentinel}", encoding="utf-8")
    query = urlencode({"agent_id": "lead", "path": "ordinary.md"})
    status, _, preview = client.request(
        "GET", f"/api/sessions/{session_id}/file?{query}"
    )
    assert status == 200
    assert sentinel not in preview["content"]
    query = urlencode({"agent_id": "lead", "path": "ordinary.md", "download": "1"})
    status, _, raw = client.raw("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert sentinel.encode() not in raw

    runtime.workspaces["lead"].write_text("clean-deck.md", "# Clean deck\n\nAll clear.\n")
    clean_export = runtime.export_slides(
        "lead", "1", "clean-deck.md", "clean-deck.html", "Clean deck"
    )
    clean_file = runtime.workspaces["lead"].agent_dir / "clean-deck.html"
    clean_bytes = clean_file.read_bytes()
    assert hashlib.sha256(clean_bytes).hexdigest() == clean_export["sha256"]
    query = urlencode(
        {"agent_id": "lead", "path": "clean-deck.html", "download": "1"}
    )
    status, _, raw = client.raw("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200
    assert raw == clean_bytes


def test_truncated_utf8_preview_ends_at_a_character_boundary(server_factory):
    client, _ = server_factory()
    session_id = create_session(client)["id"]
    runtime = client.server.app._load_runtime(client.server.app.records[session_id], with_factory=False)
    path = runtime.workspaces["lead"].agent_dir / "notice.md"
    prefix = b"a" * (team_web.MAX_FILE_BYTES - 1)
    path.write_bytes(prefix + "班次".encode())
    query = urlencode({"agent_id": "lead", "path": "notice.md"})
    status, _, body = client.request("GET", f"/api/sessions/{session_id}/file?{query}")
    assert status == 200 and body["truncated"] and body["content"].encode() == prefix


def test_provider_failure_does_not_echo_secret(server_factory):
    secret = "sk-VERYSECRET123456"
    failing = FailingFactory(secret)
    client, _ = server_factory(
        factory=failing,
        allow_live=True,
        private_config={"DEEPSEEK_API_KEY": secret},
    )
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    failed = client.wait_job(session_id)
    assert failed["job"]["status"] == "error"
    assert failed["job"]["error"]["message"]
    status, _, raw = client.raw("GET", f"/api/sessions/{session_id}")
    assert status == 200
    text = raw.decode("utf-8")
    assert secret not in text
    assert "Bearer abcdefghij" not in text


def test_static_routes_only_known_files(server_factory, tmp_path):
    web_ui = tmp_path / "web_ui"
    web_ui.mkdir()
    (web_ui / "index.html").write_text("<h1>团队工作台</h1>", encoding="utf-8")
    (web_ui / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (web_ui / "styles.css").write_text("body{color:#222}", encoding="utf-8")
    (web_ui / "private.txt").write_text("must not serve", encoding="utf-8")
    client, _ = server_factory(web_ui_dir=web_ui)

    status, headers, raw = client.raw("GET", "/")
    assert status == 200
    assert "团队工作台".encode() in raw
    assert headers["Content-Type"].startswith("text/html")

    status, headers, raw = client.raw("GET", "/app.js")
    assert status == 200
    assert raw == b"console.log('ok')"
    assert headers["Content-Type"].startswith("text/javascript")

    status, headers, raw = client.raw("GET", "/styles.css")
    assert status == 200
    assert headers["Content-Type"].startswith("text/css")

    assert client.raw("GET", "/private.txt")[0] == 404
    assert client.raw("GET", "/../session.json")[0] == 404


def test_midtest_gallery_links_and_archived_deliverables(server_factory):
    client, factory = server_factory()
    status, _, home = client.raw("GET", "/")
    assert status == 200
    assert b'<html lang="en">' in home
    assert b'href="/midtest"' in home
    status, _, gallery = client.raw("GET", "/midtest")
    assert status == 200
    assert b'<html lang="en">' in gallery
    assert gallery.count(b'class="task-card"') == 6
    for name in team_web.MIDTEST_ARCHIVE_FILES:
        path = f"/midtest/artifacts/{name}"
        assert path.encode() in gallery
        status, headers, body = client.raw("GET", path)
        assert status == 200
        if name.endswith(".md"):
            assert headers["Content-Type"].startswith("text/html")
            assert b'<html lang="en">' in body
            assert b"Download Markdown" in body
            assert b"<article>" in body
        elif name.endswith(".png"):
            assert headers["Content-Type"] == "image/png"
            assert body.startswith(b"\x89PNG")
        elif name.endswith(".json"):
            assert headers["Content-Type"].startswith("application/json")
            assert json.loads(body)["ok"] and json.loads(body)["count"] == 9
        else:
            assert "sha256-" in headers["Content-Security-Policy"]
            slides = body.count(b'class="slide"')
            if name == "semiconductor-slides.html":
                assert slides == 10
            else:
                assert slides >= 2
                assert b'id="prev"' in body and b'id="next"' in body

    status, headers, raw = client.raw("GET", "/midtest/artifacts/campus-ai.md?raw=1")
    assert status == 200
    assert headers["Content-Type"].startswith("text/plain")
    assert 'filename="campus-ai.md"' in headers["Content-Disposition"]
    assert raw.startswith(b"# HKUST")
    assert client.raw("GET", "/midtest/artifacts/%2e%2e/session.json")[0] == 404
    assert client.raw("GET", "/midtest/artifacts/session.json")[0] == 404
    assert not factory.calls


def test_fenced_multiline_task_survives_create_and_reload_exactly(server_factory, tmp_path):
    task = (
        "\n  Keep these exact bytes:\n"
        "```python\nprint('fenced task')\n```\n"
        "  trailing whitespace  \n"
    )
    root = tmp_path / "reload-web-chat"
    client, _ = server_factory(allow_live=False, sessions_root=root)
    snapshot = create_session(client, task=task)
    session_id = snapshot["id"]

    state = _state(client, session_id)
    assert state["scenario"]["tasks"][0]["text"] == task
    assert state["config"]["requested_output_tokens"] == 4096
    assert state["config"]["timeout"] == 30
    assert state["config"]["max_history_messages"] == 128

    reloaded, _ = server_factory(allow_live=False, sessions_root=root)
    status, _, again = reloaded.request("GET", f"/api/sessions/{session_id}?channel=group")
    assert status == 200
    assert _state(reloaded, session_id)["scenario"]["tasks"][0]["text"] == task
    assert again["id"] == session_id


def test_group_idle_followup_targets_canonical_leader_not_dev(server_factory):
    scripts = {
        "lead": [
            assistant(calls=[call("f1", "finish_task", summary="First group delivery.")]),
            assistant(calls=[call("f2", "finish_task", summary="Second group delivery.")]),
        ]
    }
    client, factory = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)

    status, _, _ = client.request(
        "POST",
        f"/api/sessions/{session_id}/message",
        {"recipient": "group", "text": "Please revise for the group."},
    )
    assert status == 200
    state = _state(client, session_id)
    assert state["queue"][0]["recipient"] == "lead"
    assert state["event_log"][-1]["type"] == "ui_chat_turn"
    assert state["event_log"][-1]["channel"] == "group"

    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)
    assert factory.calls == ["lead", "lead"]
    assert "dev" not in factory.calls


def test_active_item_projection_never_exposes_private_work_text(server_factory):
    marker = "PRIVATE-DELEGATION-MARKER"
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call(
                        "d1",
                        "delegate_task",
                        recipient="dev",
                        task=f"{marker} inspect this private item",
                    )
                ]
            )
        ],
        "dev": [assistant(calls=[call("h1", "ask_human", question="Clarify?")])],
    }
    client, _ = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 2})[0] == 200
    client.wait_job(session_id)

    group = client.request("GET", f"/api/sessions/{session_id}?channel=group")[2]
    assert marker not in json.dumps(group, ensure_ascii=False)
    active = group["summary"]["active_item"]
    assert set(active) == {"recipient", "sender", "kind", "depth", "chain", "task_id"}
    assert "continuation_summary" not in active

    qa = client.request("GET", f"/api/sessions/{session_id}?channel=qa")[2]
    assert marker not in json.dumps(qa, ensure_ascii=False)
    dev = client.request("GET", f"/api/sessions/{session_id}?channel=dev")[2]
    assert marker in json.dumps(dev, ensure_ascii=False)


def test_private_root_finish_is_scoped_to_private_role_and_preserves_public_history(
    server_factory,
):
    public_marker = "FIRST-GROUP-COMPLETION"
    private_marker = "PRIVATE-DEV-COMPLETION"
    scripts = {
        "lead": [assistant(calls=[call("f1", "finish_task", summary=public_marker)])],
        "dev": [assistant(calls=[call("f2", "finish_task", summary=private_marker)])],
    }
    client, _ = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)

    status, _, _ = client.request(
        "POST",
        f"/api/sessions/{session_id}/message",
        {"recipient": "dev", "text": "Private revision request."},
    )
    assert status == 200
    state = _state(client, session_id)
    turn_events = [event for event in state["event_log"] if event["type"] == "ui_chat_turn"]
    assert len(turn_events) == 1
    assert turn_events[0]["channel"] == "dev"
    assert turn_events[0]["private"] is True
    assert not ({"content", "task", "question", "summary"} & set(turn_events[0]))

    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)

    group = client.request("GET", f"/api/sessions/{session_id}?channel=group")[2]
    group_text = json.dumps(group, ensure_ascii=False)
    assert public_marker in group_text
    assert private_marker not in group_text
    assert group["summary"]["tasks"]["1"]["summary"] is None

    for channel in ("lead", "qa"):
        wrong = client.request("GET", f"/api/sessions/{session_id}?channel={channel}")[2]
        wrong_text = json.dumps(wrong, ensure_ascii=False)
        assert private_marker not in wrong_text
        assert wrong["summary"]["tasks"]["1"]["summary"] is None

    dev = client.request("GET", f"/api/sessions/{session_id}?channel=dev")[2]
    assert private_marker in json.dumps(dev, ensure_ascii=False)
    assert dev["summary"]["tasks"]["1"]["summary"] == private_marker
    assert dev["summary"]["budget"]["requests_used"] == 2

    archives = sorted((client.sessions_root / session_id / "archive").iterdir())
    assert len(archives) == 1
    archived = json.loads(archives[0].read_text())
    assert archived["tasks"]["1"]["delivered"] is True
    assert archived["tasks"]["1"]["summary"] == public_marker
    assert archived["acceptance"]["1"]["verdict"] == "unreviewed"


def test_private_followup_while_active_does_not_record_a_new_root_turn(server_factory):
    scripts = {
        "lead": [
            assistant(calls=[call("m1", "send_message", recipient="group", content="working")])
        ]
    }
    client, _ = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)
    state = _state(client, session_id)
    assert state["active_item"] is not None

    status, _, _ = client.request(
        "POST",
        f"/api/sessions/{session_id}/message",
        {"recipient": "dev", "text": "Instruction while work is active."},
    )
    assert status == 200
    state = _state(client, session_id)
    assert [event for event in state["event_log"] if event["type"] == "ui_chat_turn"] == []
    assert state["queue"] == []


class _RenderedText(HTMLParser):
    """Collect visible message text and two header values from a DOM dump."""

    _VOID = frozenset(
        {
            "area",
            "base",
            "br",
            "col",
            "embed",
            "hr",
            "img",
            "input",
            "link",
            "meta",
            "param",
            "source",
            "track",
            "wbr",
        }
    )
    _TARGET_IDS = frozenset({"budgetUsed", "topbarStatus"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._stack: list[tuple[str, str | None, bool]] = []
        self.rich_plain: list[str] = []
        self.by_id: dict[str, list[str]] = {key: [] for key in self._TARGET_IDS}

    def handle_starttag(self, tag, attrs):
        if tag in self._VOID:
            return
        values = dict(attrs)
        self._stack.append(
            (
                tag,
                values.get("id"),
                "rich-plain" in (values.get("class") or "").split(),
            )
        )

    def handle_startendtag(self, tag, attrs):
        # Self-closing elements cannot carry rendered message text.
        return

    def handle_endtag(self, tag):
        for index in range(len(self._stack) - 1, -1, -1):
            if self._stack[index][0] == tag:
                del self._stack[index:]
                return

    def handle_data(self, data):
        if any(frame[2] for frame in self._stack):
            self.rich_plain.append(data)
        for element_id in self._TARGET_IDS:
            if any(frame[1] == element_id for frame in self._stack):
                self.by_id[element_id].append(data)


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in headless Chromium render; set NLP_UI_TESTS=1 with chromium installed",
)
def test_headless_lead_render_shows_each_reply_once_without_billing(server_factory, tmp_path):
    scripts = {
        "lead": [
            assistant(content="UNIQUE-UI-REPLY-ONE"),
            assistant(content="UNIQUE-UI-REPLY-TWO"),
        ]
    }
    client, factory = server_factory(scripts=scripts, allow_live=True)
    session_id = create_session(client, max_requests=4)["id"]

    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)

    status, _, sent = client.request(
        "POST",
        f"/api/sessions/{session_id}/message",
        {"recipient": "lead", "text": "Please add one more private note."},
    )
    assert status == 200, sent

    assert client.request("POST", f"/api/sessions/{session_id}/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)
    assert factory.calls == ["lead", "lead"]

    chromium = shutil.which("chromium")
    assert chromium is not None
    profile = tmp_path / "chromium-profile"
    profile.mkdir()
    command = [
        chromium,
        "--headless=new",
        "--no-sandbox",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--disable-background-networking",
        "--no-proxy-server",
        "--no-first-run",
        "--host-resolver-rules=MAP * 0.0.0.0",
        f"--user-data-dir={profile}",
        "--virtual-time-budget=2500",
        "--dump-dom",
        f"{client.base}/?session={session_id}&channel=lead",
    ]
    try:
        rendered = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        pytest.fail(f"headless Chromium timed out after {exc.timeout}s")
    assert rendered.returncode == 0, (
        f"headless Chromium failed with exit code {rendered.returncode}: {rendered.stderr[-800:]}"
    )

    dom = rendered.stdout
    assert dom.strip(), "headless Chromium returned an empty DOM"
    probe = _RenderedText()
    probe.feed(dom)
    probe.close()

    rich_text = "".join(probe.rich_plain)
    for marker in ("UNIQUE-UI-REPLY-ONE", "UNIQUE-UI-REPLY-TWO"):
        count = rich_text.count(marker)
        assert count == 1, (
            f"{marker} appeared {count} times in rendered message text; DOM excerpt: {dom[:600]}"
        )

    budget = "".join(probe.by_id["budgetUsed"]).strip()
    header = "".join(probe.by_id["topbarStatus"]).strip()
    assert budget == "2/4", f"budget chip rendered {budget!r}; DOM excerpt: {dom[:600]}"
    assert header.startswith("Waiting for a new message") and "等待新消息" in header, (
        f"header did not show the bilingual idle state: {header!r}; DOM excerpt: {dom[:600]}"
    )

    after = client.request("GET", f"/api/sessions/{session_id}?channel=lead")[2]
    assert after["summary"]["budget"]["requests_used"] == 2
    assert len(factory.calls) == 2


def _write_state(client, session_id, state):
    path = client.sessions_root / session_id / "session.json"
    path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _delivery_calls(name, summary):
    return assistant(
        calls=[
            call(f"write-{name}", "write_text", path=f"{name}.md", content=f"{name} artifact\n"),
            call(
                f"publish-{name}",
                "publish_artifact",
                path=f"{name}.md",
                recipients=["qa"],
            ),
            call(f"finish-{name}", "finish_task", summary=summary),
        ]
    )


def test_create_session_web_and_html_flags_are_strict_and_independent(server_factory):
    client, _ = server_factory(allow_live=False)

    omitted = create_session(client)
    omitted_state = _state(client, omitted["id"])
    assert omitted_state["config"]["web_enabled"] is False
    assert omitted_state["config"]["web_max_requests"] == 35
    assert omitted_state["config"]["web_timeout"] == 6
    assert omitted_state["config"]["web_dns_mode"] == "public-doh"
    assert omitted_state["config"]["html_tasks"] == []
    assert omitted["summary"]["services"]["web"]["enabled"] is False
    assert omitted["summary"]["services"]["web"]["max_requests"] == 35
    assert omitted["summary"]["html_tasks"] == []

    disabled = create_session(client, enable_web=False, enable_html_slides=False)
    disabled_state = _state(client, disabled["id"])
    assert disabled_state["config"]["web_enabled"] is False
    assert disabled_state["config"]["html_tasks"] == []
    assert disabled["summary"]["services"]["web"]["enabled"] is False
    assert disabled["summary"]["html_tasks"] == []

    enabled = create_session(client, enable_web=True, enable_html_slides=True)
    enabled_state = _state(client, enabled["id"])
    assert enabled_state["config"]["web_enabled"] is True
    assert enabled_state["config"]["web_max_requests"] == 35
    assert enabled_state["config"]["web_timeout"] == 6
    assert enabled_state["config"]["web_dns_mode"] == "public-doh"
    assert enabled_state["config"]["html_tasks"] == ["1"]
    web_status = enabled["summary"]["services"]["web"]
    assert web_status["enabled"] is True
    assert web_status["max_requests"] == 35
    assert web_status["timeout"] == 6
    assert web_status["dns_mode"] == "public-doh"
    assert enabled["summary"]["html_tasks"] == ["1"]

    session_paths = [
        client.sessions_root / session["id"] / "session.json"
        for session in (omitted, enabled)
    ]
    before_reload = [path.read_bytes() for path in session_paths]
    reloaded, _ = server_factory(allow_live=False, sessions_root=client.sessions_root)
    omitted_reloaded = reloaded.request(
        "GET", f"/api/sessions/{omitted['id']}?channel=group"
    )[2]
    assert omitted_reloaded["summary"]["services"]["web"]["enabled"] is False
    assert omitted_reloaded["summary"]["html_tasks"] == []
    enabled_reloaded = reloaded.request(
        "GET", f"/api/sessions/{enabled['id']}?channel=group"
    )[2]
    assert enabled_reloaded["summary"]["services"]["web"]["enabled"] is True
    assert enabled_reloaded["summary"]["services"]["web"]["max_requests"] == 35
    assert enabled_reloaded["summary"]["services"]["web"]["timeout"] == 6
    assert enabled_reloaded["summary"]["services"]["web"]["dns_mode"] == "public-doh"
    assert enabled_reloaded["summary"]["html_tasks"] == ["1"]
    assert [path.read_bytes() for path in session_paths] == before_reload

    before_invalid = {
        child.name for child in client.sessions_root.iterdir() if child.is_dir()
    }
    base = {
        "profile": "scenario_1_software_engineering",
        "provider": "deepseek",
        "task": "Invalid grant value.",
    }
    for field in ("enable_web", "enable_html_slides"):
        for invalid in (1, "true", None, [], {}):
            status, _, payload = client.request(
                "POST", "/api/sessions", {**base, field: invalid}
            )
            assert status == 400
            assert payload["error"]["code"] == f"invalid_{field}"
    assert before_invalid == {
        child.name for child in client.sessions_root.iterdir() if child.is_dir()
    }


def test_next_task_html_grant_is_strict_independent_and_atomic(server_factory):
    client, _ = server_factory(
        scripts={
            "lead": [
                _delivery_calls("first", "FIRST-DELIVERY"),
                _delivery_calls("second", "SECOND-DELIVERY"),
            ]
        }
    )
    created = create_session(client, enable_html_slides=True)
    session_id = created["id"]
    route = f"/api/sessions/{session_id}"
    session_path = client.sessions_root / session_id / "session.json"
    meta_path = client.sessions_root / session_id / "meta.json"
    assert created["summary"]["html_tasks"] == ["1"]
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["1"]["delivered"] is True
    assert _state(client, session_id)["config"]["html_tasks"] == ["1"]
    before_session = session_path.read_bytes()
    before_meta = meta_path.read_bytes()

    for invalid in (1, "true", None, [], {}):
        status, _, payload = client.request(
            "POST",
            route + "/next-task",
            {
                "text": "Must not start.",
                "expected_task_id": "1",
                "enable_html_slides": invalid,
            },
        )
        assert status == 400
        assert payload["error"]["code"] == "invalid_enable_html_slides"
        assert session_path.read_bytes() == before_session
        assert meta_path.read_bytes() == before_meta

    status, _, stale = client.request(
        "POST",
        route + "/next-task",
        {
            "text": "Stale grant must not persist.",
            "expected_task_id": "2",
            "enable_html_slides": True,
        },
    )
    assert status == 409
    assert stale["error"]["code"] == "stale_task"
    assert session_path.read_bytes() == before_session
    assert meta_path.read_bytes() == before_meta
    assert _state(client, session_id)["config"]["html_tasks"] == ["1"]

    status, _, started = client.request(
        "POST",
        route + "/next-task",
        {"text": "Start task two without an HTML grant.", "expected_task_id": "1"},
    )
    assert status == 200, started
    state = _state(client, session_id)
    assert state["config"]["html_tasks"] == ["1"]
    assert started["summary"]["html_tasks"] == ["1"]
    assert started["summary"]["tasks"]["2"]["status"] == "running"

    second_client, _ = server_factory(
        scripts={"lead": [_delivery_calls("third", "THIRD-DELIVERY")]}
    )
    second_created = create_session(second_client)
    second_id = second_created["id"]
    second_route = f"/api/sessions/{second_id}"
    second_path = second_client.sessions_root / second_id / "session.json"
    assert second_created["summary"]["html_tasks"] == []
    assert second_client.request("POST", second_route + "/run", {"steps": 1})[0] == 200
    assert second_client.wait_job(second_id)["summary"]["tasks"]["1"]["delivered"] is True
    assert _state(second_client, second_id)["config"]["html_tasks"] == []

    status, _, granted = second_client.request(
        "POST",
        second_route + "/next-task",
        {
            "text": "Start task two with only its own HTML grant.",
            "expected_task_id": "1",
            "enable_html_slides": True,
        },
    )
    assert status == 200, granted
    granted_state = _state(second_client, second_id)
    assert granted_state["config"]["html_tasks"] == ["2"]
    assert granted["summary"]["html_tasks"] == ["2"]
    assert granted["summary"]["tasks"]["2"]["status"] == "running"

    granted_before = second_path.read_bytes()
    status, _, rejected = second_client.request(
        "POST",
        second_route + "/next-task",
        {
            "text": "Repeated grant must not persist.",
            "expected_task_id": "1",
            "enable_html_slides": True,
        },
    )
    assert status == 409
    assert rejected["error"]["code"] == "stale_task"
    assert second_path.read_bytes() == granted_before
    assert _state(second_client, second_id)["config"]["html_tasks"] == ["2"]


def test_next_task_replaces_pregranted_placeholder_grant_with_explicit_flag(server_factory):
    client, _ = server_factory(
        scripts={"lead": [_delivery_calls("first", "FIRST-DELIVERY")]}
    )
    for enable_html_slides in (None, False):
        created = create_session(client, enable_html_slides=True)
        session_id = created["id"]
        route = f"/api/sessions/{session_id}"
        session_path = client.sessions_root / session_id / "session.json"
        state = _state(client, session_id)
        assert state["config"]["html_tasks"] == ["1"]
        state["config"]["html_tasks"] = ["1", "2"]
        _write_state(client, session_id, state)
        assert _state(client, session_id)["config"]["html_tasks"] == ["1", "2"]

        before_rejected = session_path.read_bytes()
        for body, error_code in (
            (
                {
                    "text": "Stale opt-out must not remove the old placeholder grant.",
                    "expected_task_id": "2",
                    "enable_html_slides": False,
                },
                "stale_task",
            ),
            (
                {
                    "text": "Invalid flag must not change the old grants.",
                    "expected_task_id": "1",
                    "enable_html_slides": "false",
                },
                "invalid_enable_html_slides",
            ),
        ):
            status, _, rejected = client.request("POST", route + "/next-task", body)
            assert status in {400, 409}
            assert rejected["error"]["code"] == error_code
            assert session_path.read_bytes() == before_rejected
            assert _state(client, session_id)["config"]["html_tasks"] == ["1", "2"]

        assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
        assert client.wait_job(session_id)["summary"]["tasks"]["1"]["delivered"] is True

        body = {
            "text": f"Replace the placeholder grant with explicit {enable_html_slides!r}.",
            "expected_task_id": "1",
        }
        if enable_html_slides is not None:
            body["enable_html_slides"] = enable_html_slides
        status, _, started = client.request("POST", route + "/next-task", body)
        assert status == 200, started
        assert _state(client, session_id)["config"]["html_tasks"] == ["1"]
        assert started["summary"]["html_tasks"] == ["1"]
        assert started["summary"]["tasks"]["2"]["status"] == "running"


def test_grants_survive_messages_revisions_and_reload(server_factory):
    client, _ = server_factory(
        scripts={
            "lead": [
                _delivery_calls("first", "FIRST-DELIVERY"),
                _delivery_calls("first-revised", "FIRST-REVISED"),
                _delivery_calls("second", "SECOND-DELIVERY"),
                _delivery_calls("second-revised", "SECOND-REVISED"),
            ]
        }
    )
    created = create_session(client, enable_web=True, enable_html_slides=True)
    session_id = created["id"]
    route = f"/api/sessions/{session_id}"
    session_path = client.sessions_root / session_id / "session.json"
    meta_path = client.sessions_root / session_id / "meta.json"
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["1"]["delivered"] is True

    status, _, revised = client.request(
        "POST",
        route + "/message",
        {
            "recipient": "group",
            "text": "Revise task one.",
            "enable_web": False,
            "enable_html_slides": False,
        },
    )
    assert status == 200, revised
    assert revised["summary"]["services"]["web"]["enabled"] is True
    assert revised["summary"]["html_tasks"] == ["1"]
    state = _state(client, session_id)
    assert state["config"]["web_enabled"] is True
    assert state["config"]["html_tasks"] == ["1"]
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["1"]["delivered"] is True

    status, _, started = client.request(
        "POST",
        route + "/next-task",
        {"text": "Start a second task without the flag.", "expected_task_id": "1"},
    )
    assert status == 200, started
    assert started["summary"]["html_tasks"] == ["1"]
    assert started["summary"]["services"]["web"]["enabled"] is True
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["2"]["delivered"] is True

    status, _, messaged = client.request(
        "POST",
        route + "/message",
        {
            "recipient": "group",
            "text": "Revise task two.",
            "enable_web": False,
            "enable_html_slides": True,
        },
    )
    assert status == 200, messaged
    assert messaged["summary"]["services"]["web"]["enabled"] is True
    assert messaged["summary"]["html_tasks"] == ["1"]
    state = _state(client, session_id)
    assert state["config"]["web_enabled"] is True
    assert state["config"]["html_tasks"] == ["1"]
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["2"]["delivered"] is True

    state_before = session_path.read_bytes()
    meta_before = meta_path.read_bytes()
    reloaded, _ = server_factory(allow_live=False, sessions_root=client.sessions_root)
    restored = reloaded.request("GET", route + "?channel=group")[2]
    assert restored["summary"]["services"]["web"]["enabled"] is True
    assert restored["summary"]["services"]["web"]["max_requests"] == 35
    assert restored["summary"]["services"]["web"]["timeout"] == 6
    assert restored["summary"]["services"]["web"]["dns_mode"] == "public-doh"
    assert restored["summary"]["html_tasks"] == ["1"]
    restored_state = _state(client, session_id)
    assert restored_state["config"]["web_enabled"] is True
    assert restored_state["config"]["html_tasks"] == ["1"]
    assert session_path.read_bytes() == state_before
    assert meta_path.read_bytes() == meta_before


def test_next_task_pairs_tasks_preserves_history_and_private_boundaries(server_factory):
    scripts = {
        "lead": [
            _delivery_calls("first", "PUBLIC-FIRST-DELIVERY"),
            _delivery_calls("second", "PUBLIC-SECOND-DELIVERY"),
            _delivery_calls("second-revised", "PUBLIC-SECOND-REVISION"),
        ],
        "dev": [_delivery_calls("private-first-revision", "PRIVATE-FIRST-DELIVERY")],
    }
    client, factory = server_factory(scripts=scripts)
    created = create_session(client)
    session_id = created["id"]
    route = f"/api/sessions/{session_id}"
    assert created["current_task_id"] == "1"
    assert created["can_start_next_task"] is False

    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    first = client.wait_job(session_id)
    assert first["job"]["status"] == "done"
    assert first["current_task_id"] == "1"
    assert first["can_start_next_task"] is True
    assert first["summary"]["tasks"]["1"]["delivered"] is True
    assert first["summary"]["tasks"]["2"]["status"] == "pending"
    assert client.request("GET", "/api/sessions")[2]["sessions"][0]["status"] == "delivered"

    status, _, private = client.request(
        "POST",
        route + "/message",
        {"recipient": "dev", "text": "PRIVATE-FIRST-INSTRUCTION revise the note."},
    )
    assert status == 200
    assert private["current_task_id"] == "1"
    assert private["summary"]["tasks"]["1"]["delivered"] is False
    revision_events = [
        event for event in _state(client, session_id)["event_log"] if event["type"] == "session_revision"
    ]
    assert [(event["task_id"], event["private"]) for event in revision_events] == [("1", True)]

    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["1"]["delivered"] is True
    prior = client.request("GET", route + "?channel=group")[2]
    assert prior["current_task_id"] == "1"
    assert prior["can_start_next_task"] is True
    assert prior["summary"]["tasks"]["1"]["summary"] is None
    assert "PRIVATE-FIRST" not in json.dumps(prior, ensure_ascii=False)

    before_t2 = _state(client, session_id)
    before_t2_artifacts = {key: value for key, value in before_t2["artifacts"].items()}
    legacy_state = _state(client, session_id)
    legacy_state["active_task_id"] = None
    _write_state(client, session_id, legacy_state)
    read_before = (client.sessions_root / session_id / "session.json").read_bytes()
    read_snapshot = client.request("GET", route + "?channel=group")[2]
    assert read_snapshot["current_task_id"] == "1"
    assert read_snapshot["can_start_next_task"] is True
    assert (client.sessions_root / session_id / "session.json").read_bytes() == read_before

    second_task = (
        "\nWrite a separate synthetic second note.\n\n"
        "```text\nliteral fenced line\n```\n"
        "Final line.  \n"
    )
    status, _, queued = client.request(
        "POST",
        route + "/next-task",
        {"text": second_task, "expected_task_id": "1"},
    )
    assert status == 200, queued
    assert queued["channel"] == "group"
    assert queued["current_task_id"] == "2"
    assert queued["can_start_next_task"] is False
    assert queued["summary"]["tasks"]["1"]["delivered"] is True
    assert queued["summary"]["tasks"]["2"]["status"] == "running"
    assert queued["summary"]["queue_length"] == 1
    started = _state(client, session_id)
    assert started["scenario"]["tasks"][1]["text"] == second_task
    assert "占位任务" not in started["scenario"]["tasks"][1]["title"]
    assert started["tasks"]["1"] == before_t2["tasks"]["1"]
    assert started["acceptance"]["1"] == before_t2["acceptance"]["1"]
    assert started["event_log"][: len(before_t2["event_log"])] == before_t2["event_log"]
    for artifact_id, entry in before_t2_artifacts.items():
        assert started["artifacts"][artifact_id] == entry
    task_starts = [event for event in started["event_log"] if event["type"] == "task_started"]
    assert [(event["task_id"], event["content"]) for event in task_starts] == [
        ("1", "Build a small local planning note."),
        ("2", second_task),
    ]

    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    delivered = client.wait_job(session_id)
    assert delivered["summary"]["tasks"]["2"]["delivered"] is True
    assert delivered["current_task_id"] == "2"
    assert delivered["can_start_next_task"] is False

    baseline = _state(client, session_id)
    session_before = (client.sessions_root / session_id / "session.json").read_bytes()
    meta_before = (client.sessions_root / session_id / "meta.json").read_bytes()
    for stale in ("1", "2"):
        status, _, rejected = client.request(
            "POST",
            route + "/next-task",
            {"text": "Duplicate/stale submission.", "expected_task_id": stale},
        )
        assert status == 409, rejected
        assert (client.sessions_root / session_id / "session.json").read_bytes() == session_before
        assert (client.sessions_root / session_id / "meta.json").read_bytes() == meta_before
    assert _state(client, session_id) == baseline

    cleared = _state(client, session_id)
    cleared["active_task_id"] = None
    _write_state(client, session_id, cleared)
    read_before = (client.sessions_root / session_id / "session.json").read_bytes()
    read_snapshot = client.request("GET", route + "?channel=group")[2]
    assert read_snapshot["current_task_id"] == "2"
    assert read_snapshot["can_start_next_task"] is False
    assert (client.sessions_root / session_id / "session.json").read_bytes() == read_before

    status, _, reopened = client.request(
        "POST",
        route + "/message",
        {"recipient": "group", "text": "Revise only the second note."},
    )
    assert status == 200, reopened
    assert reopened["current_task_id"] == "2"
    assert reopened["summary"]["tasks"]["1"]["delivered"] is True
    assert reopened["summary"]["tasks"]["2"]["delivered"] is False
    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    revised = client.wait_job(session_id)
    assert revised["summary"]["tasks"]["2"]["summary"] == "PUBLIC-SECOND-REVISION"
    assert revised["summary"]["tasks"]["2"]["verdict"] == "unreviewed"
    assert revised["current_task_id"] == "2"
    assert revised["can_start_next_task"] is False

    final = _state(client, session_id)
    assert final["tasks"]["1"] == before_t2["tasks"]["1"]
    assert final["acceptance"]["1"] == before_t2["acceptance"]["1"]
    assert final["event_log"][: len(before_t2["event_log"])] == before_t2["event_log"]
    for artifact_id, entry in before_t2_artifacts.items():
        assert final["artifacts"][artifact_id] == entry
    revisions = [
        (event["task_id"], event["private"])
        for event in final["event_log"]
        if event["type"] == "session_revision"
    ]
    assert revisions == [("1", True), ("2", False)]
    finishes = [
        (event["task_id"], event["content"])
        for event in final["event_log"]
        if event["type"] == "finish_task"
    ]
    assert finishes == [
        ("1", "PUBLIC-FIRST-DELIVERY"),
        ("1", "PRIVATE-FIRST-DELIVERY"),
        ("2", "PUBLIC-SECOND-DELIVERY"),
        ("2", "PUBLIC-SECOND-REVISION"),
    ]
    archives = sorted((client.sessions_root / session_id / "archive").iterdir())
    assert len(archives) == 2
    archived = [json.loads(path.read_text()) for path in archives]
    assert archived[0]["tasks"]["1"]["summary"] == "PUBLIC-FIRST-DELIVERY"
    assert archived[1]["tasks"]["2"]["summary"] == "PUBLIC-SECOND-DELIVERY"
    assert factory.calls == ["lead", "dev", "lead", "lead"]
    assert client.request("GET", "/api/sessions")[2]["sessions"][0]["status"] == "delivered"

    session_before_reload = (client.sessions_root / session_id / "session.json").read_bytes()
    meta_before_reload = (client.sessions_root / session_id / "meta.json").read_bytes()
    reloaded, _ = server_factory(allow_live=False, sessions_root=client.sessions_root)
    restored = reloaded.request("GET", f"/api/sessions/{session_id}?channel=group")[2]
    assert restored["current_task_id"] == "2"
    assert restored["can_start_next_task"] is False
    assert restored["summary"]["tasks"]["1"]["delivered"] is True
    assert restored["summary"]["tasks"]["2"]["delivered"] is True
    listing = reloaded.request("GET", "/api/sessions")[2]
    assert listing["sessions"][0]["status"] == "delivered"
    assert (client.sessions_root / session_id / "session.json").read_bytes() == session_before_reload
    assert (client.sessions_root / session_id / "meta.json").read_bytes() == meta_before_reload


def test_next_task_rejects_stale_pending_queue_active_busy_and_budget_without_writes(
    server_factory,
):
    scripts = {"lead": [_delivery_calls("first", "PUBLIC-FIRST-DELIVERY")]}
    client, _ = server_factory(scripts=scripts)
    session_id = create_session(client)["id"]
    route = f"/api/sessions/{session_id}"
    session_path = client.sessions_root / session_id / "session.json"
    meta_path = client.sessions_root / session_id / "meta.json"

    before = session_path.read_bytes()
    status, _, rejected = client.request(
        "POST", route + "/next-task", {"text": "Too early.", "expected_task_id": "1"}
    )
    assert status == 409
    assert rejected["error"]["code"] == "task_not_delivered"
    assert session_path.read_bytes() == before

    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    client.wait_job(session_id)
    baseline = _state(client, session_id)

    def expect_rejected(state, expected="1", status_code=409):
        _write_state(client, session_id, state)
        session_before = session_path.read_bytes()
        meta_before = meta_path.read_bytes()
        response_status, _, payload = client.request(
            "POST",
            route + "/next-task",
            {"text": "Must not start.", "expected_task_id": expected},
        )
        assert response_status == status_code, payload
        assert session_path.read_bytes() == session_before
        assert meta_path.read_bytes() == meta_before
        return payload

    stale = expect_rejected(baseline, expected="2")
    assert stale["error"]["code"] == "stale_task"

    missing = expect_rejected(baseline, expected="", status_code=400)
    assert missing["error"]["code"] == "invalid_expected_task_id"

    queued = json.loads(json.dumps(baseline))
    queued["queue"].append(
        {
            "recipient": "lead",
            "sender": "human",
            "task": "Pending work.",
            "task_id": "1",
            "kind": "task",
            "depth": 0,
            "chain": ["lead"],
            "parent": "human",
            "created_at": "2026-01-01T00:00:00+00:00",
            "source_event": "event-pending",
        }
    )
    assert expect_rejected(queued)["error"]["code"] == "task_busy"

    active = json.loads(json.dumps(baseline))
    active["active_item"] = json.loads(json.dumps(queued["queue"][0]))
    assert expect_rejected(active)["error"]["code"] == "task_busy"

    pending = json.loads(json.dumps(baseline))
    pending["pending_human"] = {
        "request_id": "human-9999",
        "agent_id": "lead",
        "task_id": "1",
        "kind": "question",
        "question": "Clarify?",
        "created_at": "2026-01-01T00:00:00+00:00",
        "resume_action": {
            "agent_id": "lead",
            "task_id": "1",
            "tool_call": {
                "id": "ask-1",
                "type": "function",
                "function": {"name": "ask_human", "arguments": "{}"},
            },
            "remaining_calls": [],
        },
    }
    assert expect_rejected(pending)["error"]["code"] == "waiting_human"

    exhausted = json.loads(json.dumps(baseline))
    exhausted["budget"]["exhausted"] = True
    assert expect_rejected(exhausted)["error"]["code"] == "budget_exhausted"

    used_up = json.loads(json.dumps(baseline))
    used_up["budget"]["requests_used"] = used_up["budget"]["max_requests"]
    assert expect_rejected(used_up)["error"]["code"] == "budget_exhausted"


def test_next_task_busy_and_http_guards(server_factory):
    factory = BlockingFactory(
        {"lead": [assistant(calls=[call("f1", "finish_task", summary="Delivered.")])]}
    )
    client, _ = server_factory(factory=factory)
    session_id = create_session(client)["id"]
    route = f"/api/sessions/{session_id}"
    session_path = client.sessions_root / session_id / "session.json"

    assert client.request("POST", route + "/run", {"steps": 1})[0] == 200
    assert factory.entered.wait(5)
    before = session_path.read_bytes()
    status, _, rejected = client.request(
        "POST", route + "/next-task", {"text": "While busy.", "expected_task_id": "1"}
    )
    assert status == 409
    assert rejected["error"]["code"] == "job_busy"
    assert session_path.read_bytes() == before
    factory.release.set()
    client.wait_job(session_id)

    status, _, rejected = client.raw(
        "POST",
        route + "/next-task",
        b"{}",
        {"Content-Type": "application/json", "Origin": "http://evil.example"},
    )
    assert status == 403
    assert json.loads(rejected)["error"]["code"] == "invalid_origin"

    status, _, rejected = client.raw(
        "POST",
        route + "/next-task",
        b"{" + b'"text":"' + b"x" * (64 * 1024) + b'"}',
        {"Content-Type": "application/json"},
    )
    assert status == 413
    assert json.loads(rejected)["error"]["code"] == "payload_too_large"

    status, _, rejected = client.raw(
        "POST",
        route + "/next-task",
        b"not json",
        {"Content-Type": "application/json"},
    )
    assert status == 400
    assert json.loads(rejected)["error"]["code"] == "invalid_json"

    status, _, invalid = client.request(
        "POST", route + "/next-task", {"text": "   ", "expected_task_id": "1"}
    )
    assert status == 400
    assert invalid["error"]["code"] == "invalid_task"


def test_paired_course_prompts_match_evaluator_with_custom_session_title(server_factory, scenario_root):
    from nlp_agents.evaluation import evaluate
    from nlp_agents.scenario import load_scenario

    profile = "scenario_1_software_engineering"
    first, second = load_scenario(scenario_root, profile).tasks
    scripts = {"lead": [assistant(calls=[call("one", "finish_task", summary="Done")]),
                        assistant(calls=[call("two", "finish_task", summary="Done")])]}
    client, _ = server_factory(scripts=scripts)
    session = create_session(client, task=first.text, title="My display title")
    session_id = session["id"]
    route = f"/api/sessions/{session_id}"
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["1"]["delivered"]
    status, _, snapshot = client.request("POST", route + "/next-task", {
        "expected_task_id": "1", "text": second.text,
    })
    assert status == 200 and snapshot["title"] == "My display title"
    assert client.request("POST", route + "/run", {"auto": True})[0] == 200
    assert client.wait_job(session_id)["summary"]["tasks"]["2"]["delivered"]
    report = evaluate(scenario_root, [client.sessions_root / session_id / "session.json"])
    assert [(row["task_id"], row["status"]) for row in report["tasks"]
            if row["scenario_id"] == profile] == [("1", "UNREVIEWED"), ("2", "UNREVIEWED")]


@pytest.mark.parametrize(
    ("source", "original", "alias"),
    [
        ("booking-readme.md", "DASHBOARD.md", "dashboard-guide.md"),
        ("booking-readme.md", "DASHBOARD_ACCEPTANCE.md", "dashboard-acceptance.md"),
        ("dashboard-acceptance.md", "dashboard_acceptance_result.json", "dashboard-check.json"),
        ("channel-drafts.md", "final_article.md", "campus-ai.md"),
    ],
)
def test_archive_resolves_repo_links_without_rewriting_downloads(
    server_factory, source, original, alias
):
    client, _ = server_factory()
    url = f"/midtest/artifacts/{source}"
    _, _, rendered = client.raw("GET", url)
    _, _, raw = client.raw("GET", url + "?raw=1")
    target = f"/midtest/artifacts/{alias}"
    assert f'href="{target}"'.encode() in rendered
    assert client.raw("GET", target)[0] == 200
    assert f"]({original})".encode() in raw and target.encode() not in raw


def test_archive_has_no_dangling_local_links_and_preserves_downloads(server_factory):
    client, _ = server_factory()
    _, _, gallery = client.raw("GET", "/midtest")
    marker = b'class="archive-session-unavailable"'
    assert b'href="/?session=' not in gallery
    assert gallery.count(marker) == 6
    missing = 0
    for name in team_web.MIDTEST_ARCHIVE_FILES:
        if name.endswith(".md"):
            url = f"/midtest/artifacts/{name}"
            _, _, rendered = client.raw("GET", url)
            _, _, raw = client.raw("GET", url + "?raw=1")
            assert b'href="/?session=' not in rendered
            assert rendered.count(marker) == raw.count(b"](/?session=")
            missing += raw.count(b"](/?session=")
    assert missing == 18

    local = create_session(client)
    record = client.server.app.records[local["id"]]
    link = f'<a href="/?session={record.id}&amp;channel=lead">local</a>'.encode()
    assert team_web._archive_session_links(link, client.server.app.records) == link
    record.session_path.unlink()
    assert marker in team_web._archive_session_links(link, client.server.app.records)


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in offline headless browser",
)
def test_decks_fit_narrow_viewports_and_keep_navigation_and_original_bytes(
    server_factory, tmp_path
):
    from html import escape

    from nlp_agents.slides import build_slides_html

    client, _ = server_factory()
    route = "/midtest/artifacts/paired-semiconductor.html"
    _, headers, served = client.raw("GET", route)
    _, _, raw = client.raw("GET", route + "?raw=1")
    expected = client.server.app.web_ui_dir / "midtest_artifacts" / "paired-semiconductor.html"
    assert expected.read_bytes() == raw
    policy = headers["Content-Security-Policy"]
    assert "unsafe-inline" not in policy
    meta = f'<meta http-equiv="Content-Security-Policy" content="{escape(policy)}">'
    archived = served.decode().replace("<head>", "<head>" + meta)
    example, _ = build_slides_html("A" * 180 + "\n---\n- " + "B" * 220, "Title" * 14)
    frames = [
        f'<iframe width="{width}" height="844" srcdoc="{escape(deck)}"></iframe>'
        for width in (390, 320, 1280)
        for deck in (archived, example)
    ]
    harness = """
    <script>
    window.addEventListener('load', () => {
      const errors = [];
      for (const frame of document.querySelectorAll('iframe')) {
        const d = frame.contentDocument;
        const n = d.querySelectorAll('section.slide').length;
        if (![16, 2].includes(n)) errors.push('count');
        for (let i = 1; i <= n; ++i) {
          if (d.documentElement.scrollWidth > d.documentElement.clientWidth)
            errors.push(frame.width + '/' + n + '/' + i);
          const slide = d.querySelector('.slide.active');
          if (Number(slide?.dataset.slide) !== i) errors.push('navigation');
          d.querySelector('#next').click();
        }
        if (!d.querySelector('#next').disabled) errors.push('end');
        for (let i = n; i > 1; --i) d.querySelector('#prev').click();
        if (!d.querySelector('#prev').disabled) errors.push('start');
      }
      document.body.dataset.test = errors.join(',') || 'passed';
    });
    </script>
    """
    target = tmp_path / "viewport.html"
    target.write_text("<!doctype html><body>" + "".join(frames) + harness + "</body>")
    html = subprocess.run(
        [
            "chromium",
            "--headless=new",
            "--no-sandbox",
            "--disable-background-networking",
            "--no-first-run",
            "--host-resolver-rules=MAP * 0.0.0.0",
            f"--user-data-dir={tmp_path / 'profile'}",
            "--virtual-time-budget=1500",
            "--dump-dom",
            target.as_uri(),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout
    marker = html.partition("<body")[2].split(">")[0]
    assert 'data-test="passed"' in marker, marker[:250]


@pytest.mark.parametrize(
    "fragment",
    [
        b'"task":"First","task":"Second"',
        b'"task":"Draft","enable_web":false,"enable_web":true',
        b'"task":"Draft","extra":{"nested":"One","nested":"Two"}',
        b'"task":"Draft","extra":NaN',
        b'"task":"Draft","extra":1e500',
        br'"task":"\ud800"',
        b'"task":"Draft","extra":' + b"[" * 1400 + b"]" * 1400,
    ],
    ids=["repeat", "grant", "nested", "nan", "overflow", "unicode", "depth"],
)
def test_invalid_json_cannot_start_a_web_session(server_factory, fragment):
    client, factory = server_factory()
    body = b'{"profile":"scenario_1_software_engineering","provider":"school",' + fragment + b"}"
    status, _, raw = client.raw("POST", "/api/sessions", body, {"Content-Type": "application/json"})
    assert status == 400
    assert json.loads(raw)["error"]["code"] == "invalid_json"
    assert not list(client.sessions_root.iterdir())
    assert not factory.calls


@pytest.mark.parametrize("decision", [[], {}])
def test_nontext_approval_is_a_client_error_with_no_state_change(server_factory, decision):
    client, _ = server_factory()
    sid = create_session(client, provider="school")["id"]
    session = client.sessions_root / sid / "session.json"
    before = session.read_bytes()
    status, _, payload = client.request(
        "POST", f"/api/sessions/{sid}/reply", {"request_id": "human-0001", "decision": decision}
    )
    assert status == 400
    assert payload["error"]["code"] == "invalid_decision"
    assert session.read_bytes() == before


def test_private_file_with_ambiguous_school_config_fails_without_echoing_values(tmp_path):
    path = tmp_path / "private.json"
    path.write_text('{"SCHOOL_MODEL":"correct","SCHOOL_MODEL":"unexpected"}')
    with pytest.raises(ValueError) as caught:
        team_web._load_private_config(path)
    assert "unexpected" not in str(caught.value)
