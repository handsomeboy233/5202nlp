"""Offline regressions for web jobs, role privacy and provider selection."""

import json
import os
import shutil
import subprocess

import pytest

from nlp_agents.providers import ProviderError
from nlp_agents.team import ScriptedTeamProvider
from nlp_agents.team_web import APIError, ChatApplication


def _call(tool, **kwargs):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "fake-" + tool,
                "type": "function",
                "function": {"name": tool, "arguments": json.dumps(kwargs)},
            }
        ],
    }


def _session(scenario_root, replies, **options):
    def factory(agent, state, budget):
        script = replies[agent] if isinstance(replies, dict) else replies
        return ScriptedTeamProvider(agent, script, state)

    app = ChatApplication(
        scenario_root, scenario_root.parent / "web", allow_live=True, provider_factory=factory
    )
    snap = app.create_session(
        {
            "profile": "scenario_1_software_engineering",
            "provider": "school",
            "task": "Check a draft",
            "max_requests": 4,
            **options,
        }
    )
    return app, app.records[snap["id"]]


def _run(app, record, **body):
    app.start_run(record, body)
    record.thread.join(5)
    assert not record.thread.is_alive()
    return app.snapshot(record, "lead")


@pytest.mark.parametrize("last_batch", [1, 3])
def test_manual_limit_preserves_exact_turn_and_resumes_once(scenario_root, last_batch):
    script = [_call("count_words", text="test")] * 4 + [_call("finish_task", summary="Done")]
    app, rec = _session(scenario_root, script)
    _run(app, rec, steps=3)
    snap = _run(app, rec, steps=last_batch)
    assert snap["job"]["status"] == "error"
    assert snap["job"]["error"]["code"] == "budget_exhausted"
    assert snap["job"]["steps_completed"] == 1
    assert snap["summary"]["tasks"]["1"]["status"] == "budget_exhausted"
    assert snap["summary"]["active_item"]["recipient"] == "lead"
    with pytest.raises(APIError, match="预算"):
        app.start_run(rec, {"steps": 1})
    change = app.raise_budget(rec, {"max_requests": 5})
    assert "未找到" not in change["message"]
    assert change["summary"]["budget"]["requests_used"] == 4
    result = _run(app, rec, auto=True)
    assert result["summary"]["tasks"]["1"]["delivered"] is True
    assert result["summary"]["budget"]["requests_used"] == 5
    assert result["job"]["status"] == "done"


def test_last_request_preserves_human_reply_before_budget_stop(scenario_root):
    script = [_call("count_words", text="abc")] * 3 + [_call("ask_human", question="Scope?")]
    app, rec = _session(scenario_root, script + [_call("finish_task", summary="Done")])
    snap = _run(app, rec, auto=True)
    assert snap["job"]["status"] == "paused"
    assert not snap["summary"]["budget"]["exhausted"]
    reply = app.reply(rec, {"request_id": snap["pending"]["request_id"], "text": "Small"})
    assert reply["summary"]["budget"]["exhausted"]
    assert reply["summary"]["tasks"]["1"]["status"] == "budget_exhausted"
    app.raise_budget(rec, {"max_requests": 5})
    assert _run(app, rec, auto=True)["summary"]["tasks"]["1"]["delivered"]


@pytest.mark.parametrize("auto", [False, True])
def test_mismatched_provider_cannot_start_job(scenario_root, auto):
    app, rec = _session(scenario_root, [_call("finish_task", summary="Done")])
    rec.meta["provider"] = "deepseek"
    before = rec.session_path.read_bytes()
    with pytest.raises(APIError) as exc:
        app.start_run(rec, {"auto": auto})
    assert exc.value.status == 409
    assert exc.value.code == "provider_mismatch"
    assert rec.session_path.read_bytes() == before


def test_provider_diagnostic_is_not_a_channel_message(scenario_root, monkeypatch):
    app, rec = _session(scenario_root, [])

    def fail(self, messages, tools):
        raise ProviderError("Private draft text in provider diagnostic")

    monkeypatch.setattr(ScriptedTeamProvider, "respond", fail)
    snap = _run(app, rec, steps=1)
    assert snap["job"]["status"] == "error"
    assert "Private draft" in rec.session_path.read_text()
    for channel in ["group", "dev"]:
        assert "Private draft" not in json.dumps(app.snapshot(rec, channel))


def test_interrupted_approval_is_flagged_only_to_its_role(scenario_root):
    app, rec = _session(
        scenario_root, [_call("execute_python", code="print(1)")], require_execution_approval=True
    )
    snapshot = _run(app, rec, steps=1)
    pending = snapshot["pending"]
    runtime = app._load_runtime(rec, with_factory=False)
    runtime.state["pending_human"]["execution_claimed_at"] = pending_time = "2026-01-01T00:00:00Z"
    runtime._save()
    assert app.snapshot(rec, "lead")["pending"]["execution_claimed"] is True
    assert app.snapshot(rec, "group")["pending"] is None
    assert pending_time not in json.dumps(app.snapshot(rec, "dev"))
    with pytest.raises(APIError) as exc:
        app.reply(rec, {"request_id": pending["request_id"], "decision": "approve"})
    assert exc.value.status == 409
    assert exc.value.code == "approval_in_progress"


def test_stop_before_output_recovery_waits_for_explicit_resume(scenario_root, monkeypatch):
    script = [{"finish_reason": "length"}, _call("finish_task", summary="Recovered")]
    app, rec = _session(scenario_root, script)
    respond = ScriptedTeamProvider.respond

    def stop_then_return(self, messages, tools):
        app.stop_run(rec)
        return respond(self, messages, tools)

    with monkeypatch.context() as patch:
        patch.setattr(ScriptedTeamProvider, "respond", stop_then_return)
        snap = _run(app, rec, auto=True)
    assert snap["job"]["status"] == "paused"
    assert snap["summary"]["budget"]["requests_used"] == 1
    assert snap["can_retry_output_limit"] is True
    assert not snap["summary"]["queue_length"]
    assert json.loads(rec.session_path.read_text())["config"]["requested_output_tokens"] == 4096
    resumed = _run(app, rec, auto=True)
    assert resumed["summary"]["tasks"]["1"]["delivered"]
    assert resumed["summary"]["budget"]["requests_used"] == 2
    assert resumed["can_retry_output_limit"] is False


@pytest.mark.parametrize("quota", [4, 5])
def test_budget_raise_retries_failed_sibling_once_before_remaining_queue(scenario_root, quota):
    batch = _call("delegate_task", recipient="dev", task="Read draft")
    second = _call("delegate_task", recipient="qa", task="Review test")["tool_calls"][0]
    batch["tool_calls"].append({**second, "id": "second-delegation"})
    done = _call("finish_task", summary="Reviewed")
    scripts = {
        "lead": [_call("count_words", text="abc")] * 2 + [batch, done],
        "dev": [],  # raises an offline ProviderError during the first wave
        "qa": [done],
    }
    app, rec = _session(scenario_root, scripts, max_requests=quota)
    stopped = _run(app, rec, auto=True)
    assert stopped["summary"]["budget"]["exhausted"]
    assert stopped["job"]["steps_completed"] == quota
    assert stopped["summary"]["queue"][0]["recipient"] == "qa"
    scripts["dev"] = [done]
    raised = app.raise_budget(rec, {"max_requests": quota + 1})
    assert raised["budget_change"]["requeued"]
    assert [row["recipient"] for row in raised["summary"]["queue"]][:2] == ["dev", "qa"]
    retried = _run(app, rec, auto=True)
    assert retried["summary"]["budget"]["requests_used"] == quota + 1
    assert retried["summary"]["queue"][0]["recipient"] == "qa"
    # A normal limit stop now must not reactivate the already completed dev.
    raised = app.raise_budget(rec, {"max_requests": 8})
    assert not raised["budget_change"]["requeued"]
    assert raised["summary"]["queue"][0]["recipient"] == "qa"
    result = _run(app, rec, auto=True)
    assert result["summary"]["tasks"]["1"]["delivered"]
    assert result["summary"]["budget"]["requests_used"] == quota + 3


def test_step_cap_retains_active_turn_without_replaying_a_failed_request(scenario_root):
    app, rec = _session(
        scenario_root,
        [
            _call("count_words", text="simple"),
            _call("finish_task", summary="Ready"),
        ],
    )
    runtime = app._load_runtime(rec, with_factory=False)
    runtime.state["budget"]["max_steps"] = 1
    runtime._save()
    stopped = _run(app, rec, steps=3)
    assert stopped["summary"]["budget"]["exhausted_reason"] == "step_budget"
    assert stopped["job"]["steps_completed"] == 1
    assert stopped["job"]["max_steps"] == 1
    raised = app.raise_budget(rec, {"max_requests": 5})
    assert not raised["budget_change"]["requeued"]
    assert _run(app, rec, auto=True)["summary"]["tasks"]["1"]["delivered"]


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in offline headless browser",
)
def test_browser_resume_provider_opt_in_and_invalid_budget(scenario_root, tmp_path):
    app, rec = _session(scenario_root, [{"finish_reason": "length"}])
    snap = _run(app, rec, steps=1)
    config = app.config_payload()
    for provider in config["providers"]:
        provider["model"] = "synthetic"
    # The browser only receives synthetic data. Every write is intercepted.
    fixture = json.dumps({"config": config, "snapshot": snap}).replace("<", "\\u003c")
    harness = """
    const {config, snapshot} = FIXTURE;
    let writes = 0;
    const policies = [];
    let loads = 0;
    window.fetch = async (url, options) => {
      if (options.method !== 'GET') {
        writes++;
        if (url === '/api/sessions') policies.push(JSON.parse(options.body).require_execution_approval);
        throw new Error('mock request intercepted');
      }
      if (url === '/api/config') {
        if (++loads > 1) config.providers.find(p => p.id === 'school').configured = false;
        return Response.json(config);
      }
      if (url === '/api/sessions') return Response.json({sessions: [snapshot]});
      return Response.json(snapshot);
    };
    window.addEventListener('load', async () => {
      const get = id => document.getElementById(id);
      // Response.json() resolves asynchronously. Wait for the condition under
      // test, not a fixed delay on Chromium's independent virtual clock.
      const until = async (name, ready) => {
        document.body.dataset.stage = name;
        for (let i = 0; i < 80; i++) {
          if (ready()) return;
          await new Promise(resolve => setTimeout(resolve, 20));
        }
        throw new Error(name);
      };
      await until('resume', () => !get('continueBar').hidden && !get('continueBtn').disabled);
      get('newSessionBtn').click();
      await until('provider list', () => !get('newSessionFields').hidden &&
        loads >= 2 && document.querySelector('input[value=deepseek]'));
      if (!get('createSessionBtn').disabled || document.querySelector('[name=model-provider]:checked')) return;
      document.querySelector('input[value=deepseek]').click();
      if (get('createSessionBtn').disabled) return;
      get('taskInput').value = 'Offline only';
      for (const value of ['', '4.9', '1e2', '3', '513']) {
        document.body.dataset.stage = 'invalid budget ' + value;
        get('budgetInput').value = value;
        get('createSessionBtn').click();
        if (get('newSessionError').hidden || writes) return;
      }
      const approval = get('requireApprovalInput');
      if (!approval || !approval.checked) return;
      get('budgetInput').value = '4';
      get('createSessionBtn').click();
      await until('approval on', () => writes === 1 && !get('createSessionBtn').disabled);
      approval.click();
      get('createSessionBtn').click();
      await until('approval off', () => writes === 2 && !get('createSessionBtn').disabled);
      if (policies[0] !== true || policies[1] !== false) return;
      document.body.dataset.passed = 'yes';
    });
    """.replace("FIXTURE", fixture)
    _exercise_web_page(app, rec, tmp_path, harness, "lead")


def _exercise_web_page(app, rec, tmp_path, harness, channel, *, mobile=False):
    html = (app.web_ui_dir / "index.html").read_text()
    html = html.replace(
        '<script src="/app.js" defer></script>',
        f'<script>{harness}</script><script src="app.js"></script>',
    )
    if mobile:
        html = html.replace('href="/styles.css"', 'href="styles.css"')
        shutil.copy(app.web_ui_dir / "styles.css", tmp_path / "styles.css")
    (tmp_path / "index.html").write_text(html)
    shutil.copy(app.web_ui_dir / "app.js", tmp_path / "app.js")
    page = (tmp_path / "index.html").as_uri() + f"?session={rec.id}&channel={channel}"
    rendered = subprocess.run(
        [
            "chromium",
            "--headless=new",
            "--no-sandbox",
            "--disable-background-networking",
            "--no-first-run",
            "--no-proxy-server",
            "--host-resolver-rules=MAP * 0.0.0.0",
            f"--user-data-dir={tmp_path / 'browser'}",
            *(["--window-size=390,844"] if mobile else []),
            "--virtual-time-budget=7000",
            "--dump-dom",
            page,
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    assert 'data-passed="yes"' in rendered.stdout, rendered.stdout.partition("<body")[2].split(">")[
        0
    ][:220]


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in offline headless browser",
)
def test_browser_studio_navigation_keeps_private_files_and_drafts_scoped(scenario_root, tmp_path):
    app, rec = _session(scenario_root, [], title="Meeting draft")
    config = app.config_payload()
    for provider in config["providers"]:
        provider["model"] = "synthetic"
    group = app.snapshot(rec, "group")
    lead = app.snapshot(rec, "lead")
    lead["files"] = [{"path": "draft.md", "agent_id": "lead", "size_bytes": 24}]
    data = {"config": config, "group": group, "lead": lead}
    fixture = json.dumps(data).replace("<", "\\u003c")
    harness = """
    const {config, group, lead} = FIXTURE;
    let writes = 0;
    window.fetch = async (url, options) => {
      if (options.method !== 'GET') {
        writes++;
        throw new Error('Unexpected write');
      }
      if (url === '/api/config') return Response.json(config);
      if (url === '/api/sessions') return Response.json({sessions: [group]});
      if (url.includes('/file?')) return Response.json({content: 'Private preview'});
      return Response.json(url.endsWith('?channel=lead') ? lead : group);
    };
    window.addEventListener('load', async () => {
      const get = selector => document.querySelector(selector);
      const until = async (stage, ready) => {
        document.body.dataset.stage = stage;
        for (let i = 0; i < 80; i++) {
          if (ready()) return;
          await new Promise(resolve => setTimeout(resolve, 20));
        }
        throw new Error(stage);
      };
      await until('lead', () => get('#fileCount').textContent === '1');
      get('#inspectorToggle').click();
      get('[data-view="files"]').click();
      get('[data-file-path="draft.md"]').click();
      await until('preview', () => get('#fileContent').textContent === 'Private preview');
      get('#fileDialog').dispatchEvent(new Event('cancel', {cancelable: true}));
      if (get('#fileDialog').open || get('#fileContent').textContent) return;
      get('#inspectorClose').click();
      get('#messageInput').value = 'Private note';
      get('[data-channel="group"]').click();
      await until('group files', () => get('.files-empty'));
      if (get('[data-file-path]') || get('#messageInput').value || !get('#fileCount').hidden) return;
      get('#inspectorToggle').click();
      get('[data-view="roles"]').click();
      get('[data-open-channel="lead"]').click();
      await until('restore draft', () => get('#fileCount').textContent === '1' &&
        get('#messageInput').value === 'Private note');
      get('#railToggle').click();
      get('.brand-link').click();
      await until('home', () => !get('#homeView').hidden && get('.recent-item'));
      if (get('#inspectorBody').children.length || get('#messageInput').value) return;
      if (innerWidth > 780 || document.documentElement.scrollWidth > innerWidth) return;
      get('#railToggle').click();
      const search = get('#sessionSearch');
      for (const [term, count] of [['missing', '0'], ['MEETING', '1'], ['软件工程', '1']]) {
        document.body.dataset.stage = 'search ' + term;
        search.value = term;
        search.dispatchEvent(new Event('input'));
        if (get('#sessionCount').textContent !== count) return;
      }
      get('#railCloseBtn').click();
      get('[data-template="scenario_2_newsroom"]').click();
      await until('template', () => get('input[name="team-profile"]:checked'));
      if (get('input[name="team-profile"]:checked').value !== 'scenario_2_newsroom') return;
      get('#newSessionCancel').click();
      get('.recent-item').click();
      await until('reopen', () => get('#fileCount').textContent === '1' &&
        get('#messageInput').value === 'Private note');
      if (writes === 0 && get('[data-view="overview"][aria-pressed="true"]')) {
        document.body.dataset.passed = 'yes';
      }
    });
    """.replace("FIXTURE", fixture)
    _exercise_web_page(app, rec, tmp_path, harness, "lead", mobile=True)


def test_last_truncated_request_uses_larger_cap_once_then_stops(scenario_root):
    script = [_call("count_words", text="abc")] * 3 + [{"finish_reason": "length"}] * 2
    app, rec = _session(scenario_root, script)
    _run(app, rec, auto=True)
    raised = app.raise_budget(rec, {"max_requests": 5})
    assert raised["budget_change"]["requeued"]
    runtime = app._load_runtime(rec, with_factory=False)
    assert runtime.state["config"]["requested_output_tokens"] == 8192
    stopped = _run(app, rec, auto=True)
    assert stopped["summary"]["budget"]["requests_used"] == 5
    raised = app.raise_budget(rec, {"max_requests": 6})
    assert not raised["budget_change"]["requeued"]
    assert raised["summary"]["tasks"]["1"]["error"]["code"] == "provider_output_limit"
    assert _run(app, rec, auto=True)["summary"]["budget"]["requests_used"] == 5


@pytest.mark.parametrize("limit", [4, 8])
def test_interruption_never_replays_on_raise_or_followup(scenario_root, monkeypatch, limit):
    from nlp_agents.team import TeamError

    def interrupted(self, messages, tools):
        raise TeamError("Interrupted action", "interrupted_batch")

    app, rec = _session(scenario_root, [_call("count_words", text="abc")] * 3, max_requests=limit)
    _run(app, rec, steps=3)
    monkeypatch.setattr(ScriptedTeamProvider, "respond", interrupted)
    failed = _run(app, rec, auto=True)
    assert failed["job"]["error"]["code"] == "interrupted_batch"
    raised = app.raise_budget(rec, {"max_requests": limit + 1})
    assert not raised["budget_change"]["requeued"]
    assert raised["summary"]["tasks"]["1"]["error"]["code"] == "interrupted_batch"
    for method, body in [
        (app.start_run, {"auto": True}),
        (app.send_message, {"recipient": "lead", "text": "Check status"}),
    ]:
        with pytest.raises(APIError) as exc:
            method(rec, body)
        assert exc.value.code == "interrupted_batch"
    assert app.snapshot(rec)["summary"]["budget"]["requests_used"] == 4


@pytest.mark.parametrize("with_sibling", [False, True])
def test_clarification_retries_delegation_without_promoting_it_to_root(scenario_root, with_sibling):
    batch = _call("delegate_task", recipient="dev", task="Read draft")
    if with_sibling:
        second = _call("delegate_task", recipient="qa", task="Review test")["tool_calls"][0]
        batch["tool_calls"].append({**second, "id": "second-delegation"})
    app, rec = _session(
        scenario_root,
        {
            "lead": [batch, _call("finish_task", summary="Consolidated")],
            "dev": [{}, _call("finish_task", summary="Repaired")],
            "qa": [_call("finish_task", summary="Checked")],
        },
        max_requests=8,
    )
    assert _run(app, rec, steps=2)["summary"]["tasks"]["1"]["status"] == "failed"
    sent = app.send_message(rec, {"recipient": "dev", "text": "Clarify the original draft."})
    assert sent["summary"]["queue"][0]["recipient"] == "dev"
    assert _run(app, rec, auto=True)["summary"]["tasks"]["1"]["summary"] == "Consolidated"
    runtime = app._load_runtime(rec, with_factory=False)
    assert [e["sender"] for e in runtime.state["event_log"] if e["type"] == "finish_task"] == [
        "lead"
    ]
    assert all(row["returned_at"] for row in runtime.list_subtasks())


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in offline headless browser",
)
def test_browser_scopes_next_html_grant_after_task_two(scenario_root, tmp_path):
    app, rec = _session(scenario_root, [_call("finish_task", summary="done")])
    _run(app, rec, steps=1)
    snap = app.snapshot(rec, "group")
    snap.update(current_task_id="2", can_start_next_task=True)
    snap["summary"]["tasks"]["2"] = dict(snap["summary"]["tasks"]["1"], task_id="2")
    snap["summary"]["tasks"]["3"] = {"title": "Next", "status": "pending"}
    config = app.config_payload()
    for provider in config["providers"]:
        provider["model"] = "synthetic"
    fixture = json.dumps({"config": config, "snapshot": snap}).replace("<", "\\u003c")
    harness = """
    const {config, snapshot} = FIXTURE;
    window.fetch = async (url, options) => {
      if (options.method !== 'GET') {
        const body = JSON.parse(options.body);
        if (url.endsWith('/next-task') && body.expected_task_id === '2' &&
            body.enable_html_slides === true && body.text === 'third') {
          document.body.dataset.passed = 'yes';
        }
        throw new Error('mock request intercepted');
      }
      if (url === '/api/config') return Response.json(config);
      if (url === '/api/sessions') return Response.json({sessions: [snapshot]});
      return Response.json(snapshot);
    };
    window.addEventListener('load', async () => {
      await new Promise(resolve => setTimeout(resolve, 150));
      const get = id => document.getElementById(id);
      if (get('nextTaskSlidesOption').hidden || get('nextTaskSlidesInput').checked) return;
      get('messageInput').value = 'third';
      get('messageInput').dispatchEvent(new Event('input', {bubbles: true}));
      get('nextTaskSlidesInput').click();
      get('nextTaskBtn').click();
    });
    """.replace("FIXTURE", fixture)
    _exercise_web_page(app, rec, tmp_path, harness, "group")


@pytest.mark.parametrize(
    "peers", [None, "qa", ["lead"], ["qa", "qa"], ["checker"], ["dev", "qa", "release"]]
)
def test_reject_invalid_reviewers_before_creating_storage(scenario_root, peers):
    with pytest.raises(APIError) as problem:
        _session(scenario_root, [], reviewers=peers)
    assert problem.value.code in {"invalid_reviewers", "review_budget"}
    assert not list((scenario_root.parent / "web").rglob("session.json"))


def test_workbench_reviews_survive_reload_and_reset_on_revision(scenario_root):
    scripts = {
        "lead": [
            _call("write_text", path="story.md", content="DRAFT BODY"),
            _call("request_review", paths=["story.md"]),
            _call("finish_task", summary="Delivered"),
        ],
        "qa": [_call("finish_task", summary="PRIVATE FEEDBACK", review_decision="approve")],
    }
    app, rec = _session(scenario_root, scripts, reviewers=["qa"], max_requests=8)
    _run(app, rec, steps=3)
    _run(app, rec, steps=1)
    snap = app.snapshot(rec, "group")
    assert snap["summary"]["peer_review"] == {
        "status": "approved",
        "reviewers": ["qa"],
        "decisions": {"qa": "approve"},
        "file_count": 1,
    }
    for channel in ("group", "dev"):
        public = json.dumps(app.snapshot(rec, channel))
        assert "DRAFT BODY" not in public
        assert "PRIVATE FEEDBACK" not in public
    assert snap["summary"]["tasks"]["1"]["delivered"]
    changed = app.send_message(rec, {"recipient": "group", "text": "Please update the draft."})
    assert changed["summary"]["peer_review"]["status"] == "required"
    assert changed["summary"]["peer_review"]["decisions"] == {}


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in offline headless browser",
)
def test_browser_switching_profiles_resets_reviewers(scenario_root, tmp_path):
    app, rec = _session(scenario_root, [], reviewers=["qa"])
    snap = app.snapshot(rec, "group")
    config = app.config_payload()
    for p in config["providers"]:
        p["model"] = "synthetic"
    fixture = json.dumps({"config": config, "snapshot": snap}).replace("<", "\\u003c")
    harness = """
    const {config, snapshot}=FIXTURE;
    window.fetch=async (url, options) => {
      if(options.method!=='GET'){
        const body=JSON.parse(options.body);
        if(url==='/api/sessions' && body.profile==='scenario_2_newsroom' &&
            body.reviewers.join(',')==='fact_checker,editor' && body.max_requests===64) {
          document.body.dataset.passed='yes';
        }
        throw new Error('mock request intercepted');
      }
      if(url==='/api/config') return Response.json(config);
      if(url==='/api/sessions') return Response.json({sessions:[snapshot]});
      return Response.json(snapshot);
    };
    window.addEventListener('load',async()=>{
      const wait=()=>new Promise(resolve=>setTimeout(resolve,150));
      const get=id=>document.getElementById(id);
      await wait();
      if(!document.querySelector('.review-status')?.textContent.includes('qa')) return;
      get('newSessionBtn').click();
      await wait();
      const choices=()=>Array.from(document.querySelectorAll('input[name=reviewers]'));
      if(choices().length!==3 || choices().some(c=>c.checked || c.value==='lead')) return;
      choices()[0].click();
      document.querySelector('input[value=scenario_2_newsroom]').click();
      if(choices().some(c=>c.checked || c.value==='chief_editor')) return;
      for(const c of choices()) if(c.value!=='reporter') c.click();
      get('taskInput').value='Offline review';
      get('createSessionBtn').click();
    });
    """.replace("FIXTURE", fixture)
    _exercise_web_page(app, rec, tmp_path, harness, "group")


def _missed_window(scenario_root):
    vote = _call("finish_task", summary="Independently checked", review_decision="approve")
    scripts = {
        "lead": [
            _call("write_text", path="reply.md", content="For review"),
            _call("request_review", paths=["reply.md"]),
            _call("finish_task", summary="Delivered"),
        ],
        "qa": [vote],
        "release": [vote],
    }
    app, rec = _session(scenario_root, scripts, reviewers=["qa", "release"], max_requests=4)
    return app, rec, _run(app, rec, auto=True)


def test_review_shortfall_preserves_actual_counts_until_explicit_raise(scenario_root):
    app, rec, snap = _missed_window(scenario_root)
    assert snap["job"]["error"]["reason"] == "review_budget"
    assert "4" in snap["job"]["error"]["message"]
    assert snap["job"]["steps_completed"] == 1
    assert snap["summary"]["budget"]["requests_used"] == 1
    assert snap["summary"]["budget"]["max_requests"] == 4
    assert snap["summary"]["budget"]["exhausted_reason"] == "review_budget"
    change = app.raise_budget(rec, {"max_requests": 5})
    assert change["summary"]["budget"]["requests_used"] == 1
    final = _run(app, rec, auto=True)["summary"]
    assert final["tasks"]["1"]["delivered"] and final["peer_review"]["status"] == "approved"
    assert final["budget"]["requests_used"] == 5


def test_revision_reserves_new_reviews_and_keeps_file_rules(scenario_root, monkeypatch):
    seen = []
    respond = ScriptedTeamProvider.respond

    def observe(self, messages, tools):
        seen.append((self.agent_id, messages[0]["content"], [t["function"]["name"] for t in tools]))
        return respond(self, messages, tools)

    monkeypatch.setattr(ScriptedTeamProvider, "respond", observe)
    vote = _call("finish_task", summary="Checked disclosure", review_decision="approve")
    resubmit = _call("update_text", path="story.md", content="Updated practice note")
    request = _call("request_review", paths=["story.md"])
    resubmit["tool_calls"] += request["tool_calls"]
    scripts = {
        "lead": [
            _call("write_text", path="story.md", content="A practice note"),
            request,
            _call("finish_task", summary="First version"),
            resubmit,
            _call("finish_task", summary="Revised version"),
        ],
        "qa": [vote, vote],
        "release": [vote, vote],
    }
    app, rec = _session(
        scenario_root,
        scripts,
        reviewers=["qa", "release"],
        review_rules={"1": {"story.md": {"required_phrase": "practice note"}}},
        max_requests=8,
    )
    assert _run(app, rec, auto=True)["summary"]["tasks"]["1"]["delivered"]
    app.send_message(rec, {"recipient": "group", "text": "Update the opening."})
    pause = _run(app, rec, auto=True)
    assert pause["job"]["error"]["reason"] == "review_budget"
    assert pause["summary"]["active_item"]["kind"] == "revision"
    assert pause["summary"]["peer_review"]["decisions"] == {}
    assert len(seen) == pause["summary"]["budget"]["requests_used"] == 5

    app.raise_budget(rec, {"max_requests": 9})
    final = _run(app, rec, auto=True)["summary"]
    lead, prompt, tools = seen[5]
    assert lead == "lead" and "practice note" in prompt and "Last review opportunity" in prompt
    assert "request_review" in tools and "list_files" not in tools
    assert {row[0] for row in seen[6:8]} == {"qa", "release"}
    assert len(seen) == final["budget"]["requests_used"] == 9
    assert final["tasks"]["1"]["delivered"] and final["peer_review"]["status"] == "approved"


@pytest.mark.ui
@pytest.mark.skipif(
    os.environ.get("NLP_UI_TESTS") != "1" or not shutil.which("chromium"),
    reason="opt-in offline headless browser",
)
def test_browser_explains_remaining_quota_with_too_few_turns(scenario_root, tmp_path):
    app, rec, _ = _missed_window(scenario_root)
    snap = app.snapshot(rec, "group")
    config = app.config_payload()
    for p in config["providers"]:
        p["model"] = "synthetic"
    fixture = json.dumps({"config": config, "snapshot": snap}).replace("<", "\\u003c")
    harness = """
    const {config,snapshot}=FIXTURE;
    window.fetch=async(url,options)=>{
      if(options.method!=='GET') throw new Error('no writes expected');
      if(url==='/api/config') return Response.json(config);
      if(url==='/api/sessions') return Response.json({sessions:[snapshot]});
      return Response.json(snapshot);
    };
    window.addEventListener('load',async()=>{
      await new Promise(resolve=>setTimeout(resolve,150));
      const help=document.querySelector('.budget-help')?.textContent || '';
      if(help.includes('3 requests remaining') && help.includes('4 turns') &&
          document.getElementById('budgetIncreaseInput').value==='4'){
        document.body.dataset.passed='yes';
      }
    });
    """.replace("FIXTURE", fixture)
    _exercise_web_page(app, rec, tmp_path, harness, "group")
