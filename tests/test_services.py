import json

import httpx

from nlp_agents.git_service import GitServiceError
from nlp_agents.team import (
    ScriptedTeamProvider,
    TeamRuntime,
    team_tool_definitions,
)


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


def create(tmp_path, scenario_root, scripts, **kwargs):
    return TeamRuntime.create(
        tmp_path / "runs" / "session.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="scripted",
        provider_factory=Factory(scripts),
        sandbox_factory=FakeSandbox,
        **kwargs,
    )


def observations(runtime, agent_id="lead"):
    return [
        json.loads(message["content"])
        for message in runtime.state["agents"][agent_id]["messages"]
        if message.get("role") == "tool"
    ]


def tools_for(runtime, agent_id="lead"):
    return {
        item["function"]["name"]
        for item in team_tool_definitions(
            runtime.sandboxes[agent_id],
            web_enabled=runtime.web_research is not None,
            git_enabled=runtime.git_service is not None,
        )
    }


def test_service_tools_default_off_and_old_config_gets_defaults(tmp_path, scenario_root):
    runtime = create(tmp_path, scenario_root, {})
    assert runtime.state["config"]["web_enabled"] is False
    assert runtime.state["config"]["git_enabled"] is False
    assert "search_web" not in tools_for(runtime)
    assert "git_snapshot_commit" not in tools_for(runtime)
    assert runtime.summary()["services"]["web"]["enabled"] is False
    assert runtime.summary()["services"]["git"]["enabled"] is False

    state = json.loads(runtime.session_path.read_text(encoding="utf-8"))
    for key in list(state["config"]):
        if key.startswith(("web_", "git_")):
            del state["config"][key]
    runtime.session_path.write_text(json.dumps(state), encoding="utf-8")
    resumed = TeamRuntime.load(runtime.session_path)
    assert resumed.state["config"]["web_enabled"] is False
    assert resumed.state["config"]["web_dns_mode"] == "system"
    assert resumed.state["config"]["git_enabled"] is False


def test_web_tools_are_enabled_explicitly_and_errors_are_observations(tmp_path, scenario_root):
    disabled_scripts = {
        "lead": [
            assistant(
                calls=[
                    call("w", "search_web", query="offline"),
                    call("f", "finish_task", summary="Disabled web delivery."),
                ]
            )
        ]
    }
    disabled = create(tmp_path / "a", scenario_root, disabled_scripts)
    disabled.start_task("1")
    disabled.step()
    payloads = observations(disabled)
    assert any(item.get("code") == "web_disabled" for item in payloads)
    assert disabled.summary()["services"]["web"]["requests_used"] == 0


def test_web_search_tool_updates_status_and_persists_budget(tmp_path, scenario_root):
    page = (
        '<html><body><div class="result"><a class="result__a" '
        'href="https://example.com/source">Synthetic source</a>'
        '<a class="result__snippet">Synthetic snippet.</a></div></body></html>'
    )

    def handler(request):
        return httpx.Response(200, headers={"content-type": "text/html"}, content=page.encode())

    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("s", "search_web", query="synthetic", max_results=2),
                    call("f", "finish_task", summary="Web observation delivery."),
                ]
            )
        ]
    }
    runtime = create(tmp_path, scenario_root, scripts, allow_web=True)
    assert runtime.web_research is not None
    runtime.web_research._client = httpx.Client(transport=httpx.MockTransport(handler))
    runtime.web_research._resolver = lambda host, port: ["93.184.216.34"]
    runtime.start_task("1")
    runtime.step()

    search = next(
        item for item in observations(runtime) if item.get("provider") == "duckduckgo_html"
    )
    assert search["results"][0]["url"] == "https://example.com/source"
    assert search["untrusted"] is True
    assert runtime.summary()["services"]["web"]["requests_used"] == 1

    resumed = TeamRuntime.load(runtime.session_path, allow_web=True)
    assert resumed.summary()["services"]["web"]["requests_used"] == 1
    exported = resumed.export_markdown(tmp_path / "export.md")
    assert "Web research: enabled=True; requests=1 /" in exported
    assert "Git service: enabled=False" in exported


def test_git_snapshot_tool_commits_real_text_tree(tmp_path, scenario_root):
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("w", "write_text", path="note.md", content="synthetic commit\n"),
                    call(
                        "g",
                        "git_snapshot_commit",
                        paths=["note.md"],
                        message="Synthetic service commit",
                    ),
                    call("f", "finish_task", summary="Git snapshot delivery."),
                ]
            )
        ]
    }
    runtime = create(
        tmp_path,
        scenario_root,
        scripts,
        allow_git=True,
        git_remote_url="https://github.com/acme/example.git",
        git_branch="main",
    )
    runtime.start_task("1")
    result = runtime.step()

    assert result["status"] == "delivered"
    snapshot = next(item for item in observations(runtime) if item.get("status") == "committed")
    assert len(snapshot["commit"]) == 40
    assert snapshot["manifest"][0]["path"] == "note.md"
    assert runtime.summary()["services"]["git"]["snapshot_count"] == 1
    assert runtime.summary()["services"]["git"]["target_branch"] == "refs/heads/main"
    assert not (runtime.workspaces["lead"].agent_dir / ".git").exists()


class FakeGitService:
    remote_url = "https://github.com/acme/example.git"
    target_branch = "refs/heads/main"

    def __init__(self):
        self.pushes = []
        self.previews = []

    def push_preview(self, commit_sha):
        if not isinstance(commit_sha, str) or len(commit_sha) != 40:
            raise GitServiceError("bad commit", "invalid_commit")
        preview = {
            "tool": "git_push",
            "commit": commit_sha,
            "remote_url": self.remote_url,
            "target_branch": self.target_branch,
        }
        self.previews.append(preview)
        return preview

    def push(self, commit_sha, *, expected_branch=None, expected_remote_url=None):
        assert expected_branch == self.target_branch
        assert expected_remote_url == self.remote_url
        self.pushes.append(commit_sha)
        return {"status": "pushed", "commit": commit_sha, "target_branch": self.target_branch}

    def status(self):
        return {
            "enabled": True,
            "remote_url": self.remote_url,
            "target_branch": self.target_branch,
            "snapshot_count": 1,
            "push_count": len(self.pushes),
        }


def push_runtime(tmp_path, scenario_root):
    commit = "a" * 40
    scripts = {
        "lead": [
            assistant(
                calls=[
                    call("p", "git_push", commit_sha=commit),
                    call("f", "finish_task", summary="Push approval flow."),
                ]
            )
        ]
    }
    runtime = create(
        tmp_path,
        scenario_root,
        scripts,
        allow_git=True,
        git_remote_url="https://github.com/acme/example.git",
    )
    fake = FakeGitService()
    runtime.git_service = fake
    runtime.start_task("1")
    waiting = runtime.step()
    assert waiting["status"] == "waiting_human"
    return runtime, fake, commit


def test_push_is_always_approved_and_freezes_commit_preview(tmp_path, scenario_root):
    runtime, fake, commit = push_runtime(tmp_path, scenario_root)
    assert fake.pushes == []
    pending = runtime.state["pending_human"]
    assert pending["kind"] == "approval"
    assert pending["approval_preview"]["commit"] == commit
    assert pending["approval_preview"]["target_branch"] == "refs/heads/main"
    assert "no force" in pending["question"]

    resumed = TeamRuntime.load(
        runtime.session_path,
        provider_factory=Factory(
            {
                "lead": [
                    assistant(
                        calls=[
                            call("p", "git_push", commit_sha=commit),
                            call("f", "finish_task", summary="Push approval flow."),
                        ]
                    )
                ]
            }
        ),
        sandbox_factory=FakeSandbox,
        allow_git=True,
    )
    fake2 = FakeGitService()
    resumed.git_service = fake2
    reply = resumed.reply("human-0001", "approved", approve=True)
    assert reply["status"] == "delivered"
    assert fake2.pushes == [commit]
    assert resumed.state["pending_human"] is None
    with_error = observations(resumed)
    assert not any(item.get("code") == "approval_mismatch" for item in with_error)


def test_push_rejection_and_tampered_preview_never_call_push(tmp_path, scenario_root):
    runtime, _fake, commit = push_runtime(tmp_path / "reject", scenario_root)
    resumed = TeamRuntime.load(
        runtime.session_path,
        provider_factory=Factory(
            {
                "lead": [
                    assistant(
                        calls=[
                            call("p", "git_push", commit_sha=commit),
                            call("f", "finish_task", summary="Push rejection flow."),
                        ]
                    )
                ]
            }
        ),
        sandbox_factory=FakeSandbox,
        allow_git=True,
    )
    fake2 = FakeGitService()
    resumed.git_service = fake2
    resumed.reply("human-0001", "do not push", reject=True)
    assert fake2.pushes == []
    assert any(item.get("code") == "human_rejected" for item in observations(resumed))

    frozen, _frozen_fake, frozen_commit = push_runtime(tmp_path / "frozen", scenario_root)
    tampered = TeamRuntime.load(
        frozen.session_path,
        provider_factory=Factory({"lead": [assistant("No further work.")]}),
        sandbox_factory=FakeSandbox,
        allow_git=True,
    )
    tampered_fake = FakeGitService()
    tampered.git_service = tampered_fake
    candidate = dict(tampered.state["pending_human"])
    resume = json.loads(json.dumps(candidate["resume_action"]))
    resume["tool_call"]["function"]["arguments"] = json.dumps({"commit_sha": "b" * 40})
    candidate["resume_action"] = resume
    tampered.state["pending_human"] = candidate
    tampered._save()
    tampered.reply("human-0001", "approved", approve=True)
    assert tampered_fake.pushes == []
    assert any(item.get("code") == "approval_mismatch" for item in observations(tampered))
    assert frozen_commit == frozen.state["pending_human"]["approval_preview"]["commit"]


def test_usage_is_recorded_once_when_validation_fails(tmp_path, scenario_root):
    scripts = {"lead": [{"role": "user", "content": "not an assistant reply"}]}
    runtime = create(tmp_path, scenario_root, scripts)
    calls = []
    original = runtime._record_usage

    def counted(provider):
        calls.append(provider)
        return original(provider)

    runtime._record_usage = counted
    runtime.start_task("1")
    result = runtime.step()

    assert result["status"] == "failed"
    assert len(calls) == 1
    assert runtime.state["budget"]["requests_used"] == 1
    assert runtime.state["last_error"]["code"] == "invalid_model_reply"


def test_cli_init_persists_service_flags_without_credentials(tmp_path, scenario_root, capsys):
    from nlp_agents import team_cli

    session = tmp_path / "runs" / "cli-services.json"
    code = team_cli.main(
        [
            "init",
            "--scenario-dir",
            str(scenario_root),
            "--scenario",
            "scenario_1_software_engineering",
            "--session",
            str(session),
            "--provider",
            "scripted",
            "--allow-web",
            "--web-max-requests",
            "3",
            "--web-max-results",
            "2",
            "--web-dns-mode",
            "public-doh",
            "--allow-git",
            "--git-remote-url",
            "https://github.com/acme/example.git",
            "--git-branch",
            "main",
        ]
    )
    assert code == 0
    created = json.loads(capsys.readouterr().out)
    assert created["services"]["web"]["enabled"] is True
    assert created["services"]["web"]["max_requests"] == 3
    assert created["services"]["web"]["max_results"] == 2
    assert created["services"]["web"]["dns_mode"] == "public-doh"
    assert created["services"]["git"]["enabled"] is True
    assert created["services"]["git"]["remote_url"] == "https://github.com/acme/example.git"
    assert created["services"]["git"]["target_branch"] == "refs/heads/main"
    raw = session.read_text(encoding="utf-8")
    assert '"web_dns_mode": "public-doh"' in raw
    assert "NLP_GITHUB_TOKEN" not in raw
    assert "Authorization" not in raw

    assert team_cli.main(["status", "--session", str(session)]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["services"]["web"]["enabled"] is True
    assert status["services"]["web"]["dns_mode"] == "public-doh"
    assert status["services"]["git"]["enabled"] is True
