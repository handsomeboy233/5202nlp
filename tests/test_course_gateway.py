"""All gateway checks use inert settings and local transport doubles."""

import pytest

from nlp_agents.providers import CallBudget, SchoolProvider

HKGAI = "https://test-new-api.hkchat.app/v1"
HKGAI_MODEL = "t2_deepseek-v4-1-flash-1017_fp8_1m"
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


@pytest.mark.parametrize(
    "change",
    [
        {"SCHOOL_API_BASE_URL": "https://different.invalid/v1"},
        {"SCHOOL_API_BASE_URL": GATEWAY + "/other"},
        {"SCHOOL_AUTH_MODE": "bearer"},
        {"SCHOOL_TOKEN_PARAMETER": "max_completion_tokens"},
    ],
)
def test_cli_resume_does_not_send_a_saved_model_to_a_different_gateway(
    tmp_path, scenario_root, monkeypatch, capsys, change
):
    import json

    import httpx

    from nlp_agents import team_cli
    from nlp_agents.team import TeamRuntime

    run = TeamRuntime.create(
        tmp_path / "course.json",
        scenario_root,
        "scenario_1_software_engineering",
        provider_name="school",
    )
    run.start_task("1")
    seen = []

    def respond(client, url, **kwargs):
        seen.append(json.loads(run.session_path.read_text())["provider"])
        msg = {
            "role": "assistant",
            "tool_calls": [
                {
                    "type": "function",
                    "id": "finished",
                    "function": {"name": "finish_task", "arguments": '{"summary":"synthetic"}'},
                }
            ],
        }
        return httpx.Response(200, json={"model": FLASH, "choices": [{"message": msg}]})

    monkeypatch.setattr(httpx.Client, "post", respond)
    for k, v in settings().items():
        monkeypatch.setenv(k, v)
    args = ["step", "--session", str(run.session_path), "--allow-live"]
    assert team_cli.main(args) == 0
    capsys.readouterr()
    restored = TeamRuntime.load(run.session_path)
    assert restored.state["tasks"]["1"]["delivered"]
    restored.start_task("2")
    before = run.session_path.read_bytes()
    for k, v in change.items():
        monkeypatch.setenv(k, v)
    code = team_cli.main(args)
    assert len(seen) == 1
    assert code == 1
    assert json.loads(capsys.readouterr().err)["code"] == "provider_mismatch"
    assert len(seen[0]["gateway_sha256"]) == 64
    assert run.session_path.read_bytes() == before
    assert b"dummy-local-value" not in before and GATEWAY.encode() not in before


def test_gateway_pin_permits_new_key_and_equivalent_url_without_hashing_secrets():
    first = SchoolProvider(settings=settings())
    second = SchoolProvider(
        settings=settings(
            "https://HKUST.AZURE-API.NET:443/hkust-genai/v1/chat/completions/", key="rotated"
        )
    )
    assert first.gateway_sha256 == second.gateway_sha256


@pytest.mark.parametrize("auto", [False, True])
def test_web_cannot_switch_school_gateway_while_a_created_task_is_waiting(
    tmp_path, scenario_root, monkeypatch, auto
):
    import json

    from nlp_agents.team_web import APIError, ChatApplication

    def web(config):
        return ChatApplication(
            scenario_root, tmp_path / "web", allow_live=True, private_config=config
        )

    app = web(settings())
    created = app.create_session(
        {"profile": "scenario_1_software_engineering", "provider": "school", "task": "Synthetic"}
    )
    current = app.records[created["id"]]
    before = current.session_path.read_bytes()
    seen = []
    monkeypatch.setattr(SchoolProvider, "respond", lambda *_: seen.append("attempt"))
    reopened = web(settings(base="https://other.invalid/v1"))
    record = reopened.records[created["id"]]
    try:
        with pytest.raises(APIError) as denied:
            reopened.start_run(record, {"auto": auto})
        assert denied.value.code == "provider_mismatch"
    finally:
        if record.thread is not None:
            record.thread.join(5)
    assert not seen and record.session_path.read_bytes() == before
    assert "gateway_sha256" in json.loads(before)["provider"]
    assert "gateway_sha256" not in json.dumps(created)
    assert GATEWAY.encode() not in before and b"dummy-local-value" not in before


@pytest.mark.parametrize(
    ("config", "actual"),
    [
        (settings(HKGAI, HKGAI_MODEL) | {"SCHOOL_AUTH_MODE": "bearer"}, None),
        (settings(HKGAI, HKGAI_MODEL) | {"SCHOOL_AUTH_MODE": "bearer"}, FLASH),
        (settings(HKGAI, HKGAI_MODEL) | {"SCHOOL_AUTH_MODE": "bearer"}, "t2_hkgai-v3_fp8_1m_e7"),
        (settings(model="hkgai/hkgai-v3"), FLASH),
        (settings(model="deepseek/deepseek-v4-pro"), None),
        (settings(model="deepseek/deepseek-v4-pro"), FLASH),
        (settings("https://campus.invalid/v1", "school-alias"), "openai/gpt-5-mini"),
        (settings("https://campus.invalid/v1", "school-alias"), "anthropic/claude"),
    ],
)
def test_misrouted_answers_are_not_delivered_or_retried(monkeypatch, config, actual):
    import httpx

    from nlp_agents.providers import ProviderError

    calls = []

    def fake_post(client, url, **kwargs):
        calls.append(1)
        answer = {"role": "assistant", "content": "private test output"}
        return httpx.Response(
            200,
            json={
                "model": actual,
                "choices": [{"message": answer}],
                "usage": {"prompt_tokens": 9, "completion_tokens": 3, "total_tokens": 12},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    client = SchoolProvider(settings=config)
    with pytest.raises(ProviderError) as error:
        client.respond([], [])
    assert "private" not in str(error.value)
    assert calls == [1]
    assert client.budget.request_count == 1
    assert client.budget.usage["total_tokens"] == 12


@pytest.mark.parametrize("suffix", ["", "/", "/chat/completions/"])
@pytest.mark.parametrize("tools", [[], [{"type": "function", "function": {"name": "count_words"}}]])
def test_announced_gateway_uses_bearer_and_one_version_prefix(monkeypatch, suffix, tools):
    import httpx

    def send(client, url, *, headers, json):
        assert url == HKGAI + "/chat/completions"
        assert headers == {"Authorization": "Bearer dummy-local-value"}
        assert json["model"] == HKGAI_MODEL and "max_tokens" in json
        assert json["thinking"] == {"type": "disabled"}
        if tools:
            assert json["tools"] == tools
        else:
            assert "tools" not in json
        assert not client.follow_redirects
        return httpx.Response(
            200,
            json={
                "model": HKGAI_MODEL,
                "choices": [{"message": {"role": "assistant", "content": "ok"}}],
            },
        )

    monkeypatch.setattr(httpx.Client, "post", send)
    config = settings(HKGAI + suffix, HKGAI_MODEL)
    del config["SCHOOL_AUTH_MODE"]
    provider = SchoolProvider(settings=config)
    assert provider.verify_response_model
    assert provider.respond([{"role": "user", "content": "hello"}], tools)["content"] == "ok"
    assert provider.budget.request_count == 1


@pytest.mark.parametrize(
    "override",
    [
        {"SCHOOL_AUTH_MODE": "api-key"},
        {"SCHOOL_MODEL": "school-alias"},
        {"SCHOOL_MODEL": "t2_hkgai-v3_fp8_1m_e7"},
        {"SCHOOL_API_BASE_URL": HKGAI + "/v1"},
        {"SCHOOL_API_BASE_URL": HKGAI.replace("/v1", ":8080/v1")},
    ],
)
def test_course_route_catches_misconfiguration_before_spending(override):
    config = settings(HKGAI, HKGAI_MODEL) | {"SCHOOL_AUTH_MODE": "bearer"}
    budget = CallBudget()
    with pytest.raises(ValueError, match="HKGAI"):
        SchoolProvider(budget, settings=config | override)
    assert budget.request_count == 0


def test_course_example_can_be_used_with_only_a_local_key():
    from pathlib import Path

    lines = (Path(__file__).parents[1] / ".env.example").read_text().splitlines()
    config = dict(line.split("=", 1) for line in lines if line.startswith("SCHOOL_"))
    assert config["SCHOOL_API_KEY"] == ""
    provider = SchoolProvider(settings=config | {"SCHOOL_API_KEY": "local"})
    assert provider.endpoint == HKGAI + "/chat/completions"
    assert provider.model == HKGAI_MODEL
    assert provider.auth_mode == "bearer" and provider.verify_response_model
