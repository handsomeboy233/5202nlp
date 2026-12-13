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
