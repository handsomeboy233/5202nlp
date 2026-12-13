"""No credentials or live model access. Exercise the production provider factory."""

import json
import os

import pytest

from nlp_agents.providers import CallBudget, SchoolProvider
from nlp_agents.team_web import APIError, ChatApplication


def web(root, **settings):
    return ChatApplication(
        root,
        root.parent / "web",
        allow_live=True,
        private_config={
            "SCHOOL_API_KEY": "test-only-school-key",
            "SCHOOL_API_BASE_URL": "https://campus.invalid/v1",
            "SCHOOL_MODEL": "test-a",
            **settings,
        },
    )


def test_private_provider_never_changes_process_environment(scenario_root, monkeypatch):
    monkeypatch.setenv("SCHOOL_API_KEY", "unrelated-key")
    during = []
    init = SchoolProvider.__init__

    def observe(self, *args, **kwargs):
        during.append(os.environ["SCHOOL_API_KEY"])
        init(self, *args, **kwargs)

    monkeypatch.setattr(SchoolProvider, "__init__", observe)
    app = web(scenario_root)
    client = app._factory_for("school")("lead", {}, CallBudget())
    assert client.api_key == "test-only-school-key"
    assert during == ["unrelated-key"]


def test_empty_override_disables_ambient_key(scenario_root, monkeypatch):
    monkeypatch.setenv("SCHOOL_API_KEY", "unrelated-key")
    app = web(scenario_root, SCHOOL_API_KEY="")
    assert not app._provider_configured("school")


def test_explicit_parameter_reaches_web_provider(scenario_root):
    app = web(scenario_root, SCHOOL_TOKEN_PARAMETER="max_completion_tokens")
    client = app._factory_for("school")("lead", {}, CallBudget())
    assert client.token_parameter == "max_completion_tokens"


def test_resumed_job_does_not_switch_models(scenario_root, monkeypatch):
    app = web(scenario_root)
    session = app.create_session(
        {
            "profile": "scenario_1_software_engineering",
            "task": "Test",
            "provider": "school",
            "max_requests": 4,
        }
    )
    new = web(scenario_root, SCHOOL_MODEL="test-b")
    rec = new.records[session["id"]]
    assert new.snapshot(rec)["model"] == "test-a"
    monkeypatch.setattr(SchoolProvider, "respond", lambda *_: pytest.fail("unwanted inference"))
    before = rec.session_path.read_bytes()
    with pytest.raises(APIError) as denied:
        new.start_run(rec, {"auto": True})
    assert denied.value.code == "provider_mismatch"
    assert rec.session_path.read_bytes() == before
    assert json.loads(before)["budget"]["requests_used"] == 0
