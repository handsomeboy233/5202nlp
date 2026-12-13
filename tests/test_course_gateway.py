"""All gateway checks use inert settings and local transport doubles."""

import pytest

from nlp_agents.providers import CallBudget, SchoolProvider

GATEWAY = "https://hkust.azure-api.net/hkust-genai/v1"
FLASH = "deepseek/deepseek-v4-flash"


def settings(base=GATEWAY, model=FLASH, key="dummy-local-value"):
    return {
        "SCHOOL_API_BASE_URL": base,
        "SCHOOL_MODEL": model,
        "SCHOOL_API_KEY": key,
        "SCHOOL_AUTH_MODE": "api-key",
        "SCHOOL_TOKEN_PARAMETER": "max_tokens",
    }


@pytest.mark.parametrize(
    "config",
    [
        settings(model="openai/gpt-5-mini"),
        settings(model="anthropic/claude"),
        settings(model="other"),
        settings(model="deepseek/other"),
        settings(model="sk-test-secret"),
        settings(model="dummy-local-value"),
        settings(model="  "),
        settings(key="   "),
        settings(key="dummy\nvalue"),
        settings(base="https://campus.invalid/v1", model="gpt-5-mini"),
        settings(base="https://campus.invalid/v1", model="CLAUDE-3"),
        settings(base="https://api.openai.com/v1"),
        settings(base="https://api.anthropic.com/v1"),
    ],
)
def test_reject_bad_course_gateway_configuration_before_requests(config):
    budget = CallBudget()
    with pytest.raises(ValueError) as caught:
        SchoolProvider(budget, settings=config)
    assert budget.request_count == 0
    assert "dummy" not in str(caught.value) and "secret" not in str(caught.value)


@pytest.mark.parametrize(
    "config",
    [
        settings(),
        settings(model="hkgai/hkgai-v3"),
        settings("https://api1.hkgai.net/v1", "t2_hkgai-v3_fp8_1m_e7"),
        settings("https://campus.invalid/v1", "school-alias"),
    ],
)
def test_known_model_families_and_custom_deployment_names_remain_usable(config):
    assert SchoolProvider(settings=config).model == config["SCHOOL_MODEL"]


@pytest.mark.parametrize(
    "override",
    [
        {"SCHOOL_MODEL": "unapproved"},
        {"SCHOOL_API_BASE_URL": "https://campus.invalid:bad-port/v1"},
        {"SCHOOL_AUTH_MODE": "bad-mode"},
        {"SCHOOL_TOKEN_PARAMETER": "bad-limit"},
    ],
)
def test_web_does_not_offer_a_broken_gateway(scenario_root, override):
    from nlp_agents.team_web import APIError, ChatApplication

    app = ChatApplication(
        scenario_root,
        scenario_root.parent / "web",
        allow_live=True,
        private_config=settings() | override,
    )
    entry = next(p for p in app.config_payload()["providers"] if p["id"] == "school")
    assert not entry["configured"]
    assert entry["model"] == ""
    with pytest.raises(APIError) as denied:
        app.create_session(
            {
                "profile": "scenario_1_software_engineering",
                "task": "Synthetic",
                "provider": "school",
            }
        )
    assert denied.value.code == "provider_not_configured"
    assert not list(app.sessions_root.iterdir())


@pytest.mark.parametrize("action", ["step", "run"])
def test_cli_invalid_local_settings_do_not_pop_a_turn(
    tmp_path, scenario_root, monkeypatch, capsys, action
):
    import json

    import httpx

    from nlp_agents import team_cli
    from nlp_agents.team import TeamRuntime

    for k, v in settings(model="unapproved").items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(httpx.Client, "post", lambda *_a, **_k: pytest.fail("network"))
    run = TeamRuntime.create(
        tmp_path / "fresh.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="school",
    )
    run.start_task("1")
    before = run.session_path.read_bytes()
    assert team_cli.main([action, "--session", str(run.session_path), "--allow-live"]) == 1
    assert before == run.session_path.read_bytes()
    err = capsys.readouterr().err
    assert "dummy" not in err
    assert json.loads(err)["code"] == "provider_not_configured"
