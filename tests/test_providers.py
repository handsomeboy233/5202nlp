import json
from pathlib import Path

import httpx
import pytest

from nlp_agents import providers
from nlp_agents.graph import build_graph
from nlp_agents.providers import (
    CallBudget,
    DeepSeekProvider,
    ProviderError,
    ProviderOutputLimitError,
    ReplayProvider,
    SchoolProvider,
)
from nlp_agents.workspace import Workspace

FIXTURE = Path(__file__).parent / "fixtures" / "replay" / "file_tools.json"


class FakeResponse:
    def __init__(self, payload=None, status_code=200, invalid_json=False):
        self.payload = payload
        self.status_code = status_code
        self.invalid_json = invalid_json

    def json(self):
        if self.invalid_json:
            raise ValueError("not json")
        return self.payload


def install_client(monkeypatch, payload=None, status_code=200, error=None):
    state = {"calls": [], "client_kwargs": None, "payload": payload, "status": status_code}

    class Client:
        def __init__(self, **kwargs):
            state["client_kwargs"] = kwargs

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def post(self, url, headers, json):
            state["calls"].append({"url": url, "headers": headers, "json": json})
            if error is not None:
                raise error
            return FakeResponse(state["payload"], state["status"])

    monkeypatch.setattr(providers.httpx, "Client", Client)
    return state


def assistant(content="ok"):
    return {"choices": [{"message": {"role": "assistant", "content": content}}]}


def set_deepseek_env(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "test-model")


def set_school_env(monkeypatch, **overrides):
    values = {
        "SCHOOL_API_BASE_URL": "https://school.example/v1/",
        "SCHOOL_API_KEY": "school-key",
        "SCHOOL_MODEL": "school-model",
        "SCHOOL_AUTH_MODE": "api-key",
        "SCHOOL_TOKEN_PARAMETER": "max_completion_tokens",
    }
    values.update(overrides)
    for name, value in values.items():
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


def test_deepseek_request_caps_tokens_disables_thinking_and_records_usage(monkeypatch):
    set_deepseek_env(monkeypatch)
    state = install_client(
        monkeypatch,
        payload={
            **assistant(),
            "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        },
    )
    budget = CallBudget(max_calls=2, max_output_tokens=77, timeout=9)
    provider = DeepSeekProvider(budget=budget)

    reply = provider.respond([{"role": "user", "content": "hello"}], [])

    assert reply == {"role": "assistant", "content": "ok"}
    assert state["calls"][0]["url"] == "https://api.deepseek.com/chat/completions"
    assert state["calls"][0]["headers"] == {"Authorization": "Bearer test-key"}
    assert state["calls"][0]["json"]["max_tokens"] == 77
    assert state["calls"][0]["json"]["thinking"] == {"type": "disabled"}
    assert state["client_kwargs"] == {"timeout": 9.0, "follow_redirects": False}
    assert budget.request_count == 1
    assert budget.prompt_tokens == 3
    assert budget.completion_tokens == 2
    assert budget.total_tokens == 5
    assert budget.usage == {
        "prompt_tokens": 3,
        "completion_tokens": 2,
        "total_tokens": 5,
        "unknown_calls": 0,
    }


def test_budget_exhaustion_makes_no_second_http_call(monkeypatch):
    set_deepseek_env(monkeypatch)
    state = install_client(monkeypatch, payload=assistant())
    budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)
    provider = DeepSeekProvider(budget=budget)

    assert provider.respond([{"role": "user", "content": "first"}], [])["content"] == "ok"
    with pytest.raises(ProviderError, match="budget exhausted"):
        provider.respond([{"role": "user", "content": "second"}], [])

    assert budget.request_count == 1
    assert len(state["calls"]) == 1


def test_failed_attempt_is_counted_and_blocks_further_calls(monkeypatch):
    set_deepseek_env(monkeypatch)
    state = install_client(monkeypatch, error=httpx.ConnectError("connection refused"))
    budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)
    provider = DeepSeekProvider(budget=budget)

    with pytest.raises(ProviderError, match="transport failure"):
        provider.respond([{"role": "user", "content": "hello"}], [])
    assert budget.request_count == 1
    assert budget.usage["prompt_tokens"] is None
    assert budget.usage["unknown_calls"] == 1

    with pytest.raises(ProviderError, match="budget exhausted"):
        provider.respond([{"role": "user", "content": "again"}], [])
    assert len(state["calls"]) == 1


def test_missing_usage_stays_unknown_instead_of_zero(monkeypatch):
    set_deepseek_env(monkeypatch)
    install_client(monkeypatch, payload=assistant())
    budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)

    DeepSeekProvider(budget=budget).respond([{"role": "user", "content": "hello"}], [])

    assert budget.usage == {
        "prompt_tokens": None,
        "completion_tokens": None,
        "total_tokens": None,
        "unknown_calls": 1,
    }


def test_invalid_usage_values_are_not_aggregated(monkeypatch):
    set_deepseek_env(monkeypatch)
    install_client(
        monkeypatch,
        payload={
            **assistant(),
            "usage": {
                "prompt_tokens": -1,
                "completion_tokens": True,
                "total_tokens": "9",
            },
        },
    )
    budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)

    DeepSeekProvider(budget=budget).respond([{"role": "user", "content": "hello"}], [])

    assert budget.prompt_tokens == 0
    assert budget.usage["prompt_tokens"] is None
    assert budget.usage["unknown_calls"] == 1


def test_replay_fixture_runs_a_file_tool_and_result_response(tmp_path):
    provider = ReplayProvider(FIXTURE)
    workspace = Workspace(tmp_path / "runs", "replay-agent")
    messages = [
        {"role": "system", "content": "Use count_words when asked to count words."},
        {"role": "user", "content": "Write offline note."},
    ]

    result = build_graph(provider, workspace=workspace).invoke(
        {"messages": messages, "model_calls": 0}
    )

    assert result["model_calls"] == 2
    assert [message["role"] for message in result["messages"]] == [
        "system",
        "user",
        "assistant",
        "tool",
        "assistant",
    ]
    assert result["messages"][-1]["content"] == "Saved offline note."
    assert json.loads(result["messages"][-2]["content"]) == {
        "path": "replay/note.md",
        "size_bytes": 15,
        "created": True,
    }
    assert workspace.read_text("replay/note.md")["content"] == "replay content\n"
    assert provider.position == 2
    with pytest.raises(ProviderError, match="exhausted"):
        provider.respond(messages, result["messages"][-1].get("tools", []))


def test_replay_mismatch_and_tool_schema_mismatch_do_not_advance():
    fixture = {
        "exchanges": [
            {
                "request": {
                    "messages": [{"role": "user", "content": "expected"}],
                    "tools": [{"type": "function", "function": {"name": "count_words"}}],
                },
                "response": {"role": "assistant", "content": "matched"},
            }
        ]
    }
    provider = ReplayProvider(fixture)

    with pytest.raises(ProviderError, match="messages mismatch"):
        provider.respond(
            [{"role": "user", "content": "different"}], fixture["exchanges"][0]["request"]["tools"]
        )
    with pytest.raises(ProviderError, match="tools mismatch"):
        provider.respond(
            [{"role": "user", "content": "expected"}],
            [{"type": "function", "function": {"name": "read_text"}}],
        )
    assert provider.position == 0
    assert provider.respond(
        [{"role": "user", "content": "expected"}],
        fixture["exchanges"][0]["request"]["tools"],
    ) == {"role": "assistant", "content": "matched"}
    with pytest.raises(ProviderError, match="exhausted"):
        provider.respond(
            [{"role": "user", "content": "expected"}],
            fixture["exchanges"][0]["request"]["tools"],
        )


@pytest.mark.parametrize(
    "fixture",
    [
        {"not_exchanges": []},
        {"exchanges": "not-a-list"},
        {"exchanges": [{"response": {"role": "assistant", "content": "x"}}]},
        {
            "exchanges": [
                {
                    "request": {"messages": [], "tools": "not-a-list"},
                    "response": {"role": "assistant", "content": "x"},
                }
            ]
        },
        {
            "exchanges": [
                {
                    "request": {"messages": [], "tools": []},
                    "response": {"role": "user", "content": "x"},
                }
            ]
        },
        {
            "exchanges": [
                {
                    "request": {"messages": [], "tools": []},
                    "response": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {"id": "call-1", "function": {"name": "count_words", "arguments": "{}"}}
                        ],
                    },
                }
            ]
        },
        {
            "exchanges": [
                {
                    "request": {"messages": [], "tools": []},
                    "response": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call-1",
                                "type": "function",
                                "function": {"name": "count_words", "arguments": "not json"},
                            }
                        ],
                    },
                }
            ]
        },
    ],
)
def test_invalid_replay_fixture_shapes_are_rejected(fixture):
    with pytest.raises(ValueError):
        ReplayProvider(fixture)


def test_replay_fixture_file_errors_are_sanitized(tmp_path):
    missing = tmp_path / "missing.json"
    with pytest.raises(ValueError, match="could not be read"):
        ReplayProvider(missing)

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{not json", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        ReplayProvider(invalid)


def test_school_requires_complete_https_configuration(monkeypatch):
    set_school_env(monkeypatch, SCHOOL_MODEL=None)
    with pytest.raises(ValueError, match="Set SCHOOL_API_BASE_URL"):
        SchoolProvider()

    set_school_env(monkeypatch, SCHOOL_API_BASE_URL="http://school.example/v1")
    with pytest.raises(ValueError, match="HTTPS"):
        SchoolProvider()

    set_school_env(monkeypatch, SCHOOL_API_BASE_URL="https://user:pass@school.example/v1")
    with pytest.raises(ValueError, match="must not contain credentials"):
        SchoolProvider()

    set_school_env(monkeypatch, SCHOOL_API_BASE_URL="https://school.example/v1?api-key=secret")
    with pytest.raises(ValueError, match="query or fragment"):
        SchoolProvider()

    set_school_env(monkeypatch, SCHOOL_TOKEN_PARAMETER="token")
    with pytest.raises(ValueError, match="max_tokens or max_completion_tokens"):
        SchoolProvider()


def test_school_defaults_to_api_key_header_custom_token_parameter_and_omits_thinking(monkeypatch):
    set_school_env(monkeypatch, SCHOOL_AUTH_MODE=None)
    state = install_client(
        monkeypatch,
        payload={
            **assistant(),
            "usage": {"prompt_tokens": 4, "completion_tokens": 1, "total_tokens": 5},
        },
    )
    budget = CallBudget(max_calls=2, max_output_tokens=33, timeout=7)
    provider = SchoolProvider(budget=budget)

    reply = provider.respond([{"role": "user", "content": "hello"}], [])

    assert reply == {"role": "assistant", "content": "ok"}
    assert state["calls"][0]["url"] == "https://school.example/v1/chat/completions"
    assert state["calls"][0]["headers"] == {"api-key": "school-key"}
    assert state["calls"][0]["json"]["model"] == "school-model"
    assert state["calls"][0]["json"]["max_completion_tokens"] == 33
    assert "max_tokens" not in state["calls"][0]["json"]
    assert "thinking" not in state["calls"][0]["json"]
    assert state["client_kwargs"] == {"timeout": 7.0, "follow_redirects": False}
    assert budget.usage["total_tokens"] == 5


def test_school_defaults_to_max_tokens(monkeypatch):
    set_school_env(monkeypatch, SCHOOL_TOKEN_PARAMETER=None)
    state = install_client(monkeypatch, payload=assistant())
    budget = CallBudget(max_calls=1, max_output_tokens=21, timeout=5)

    SchoolProvider(budget=budget).respond([{"role": "user", "content": "hello"}], [])

    assert state["calls"][0]["json"]["max_tokens"] == 21
    assert "max_completion_tokens" not in state["calls"][0]["json"]


def test_school_bearer_uses_authorization_without_api_key_header(monkeypatch):
    set_school_env(
        monkeypatch,
        SCHOOL_API_BASE_URL="https://api1.hkgai.net/v1",
        SCHOOL_MODEL="t2_hkgai-v3_fp8_1m_e7",
        SCHOOL_AUTH_MODE="bearer",
        SCHOOL_TOKEN_PARAMETER=None,
    )
    state = install_client(
        monkeypatch,
        payload={
            **assistant(),
            "usage": {"prompt_tokens": 87, "completion_tokens": 8, "total_tokens": 95},
        },
    )
    budget = CallBudget(max_calls=1, max_output_tokens=8, timeout=30)
    provider = SchoolProvider(budget=budget)

    reply = provider.respond([{"role": "user", "content": "hello"}], [])

    assert reply == {"role": "assistant", "content": "ok"}
    assert provider.auth_mode == "bearer"
    assert state["calls"][0]["url"] == "https://api1.hkgai.net/v1/chat/completions"
    assert state["calls"][0]["headers"] == {"Authorization": "Bearer school-key"}
    assert "api-key" not in state["calls"][0]["headers"]
    assert state["calls"][0]["json"]["model"] == "t2_hkgai-v3_fp8_1m_e7"
    assert state["calls"][0]["json"]["max_tokens"] == 8
    assert budget.usage == {
        "prompt_tokens": 87,
        "completion_tokens": 8,
        "total_tokens": 95,
        "unknown_calls": 0,
    }


def test_school_rejects_invalid_auth_mode(monkeypatch):
    set_school_env(monkeypatch, SCHOOL_AUTH_MODE="basic")

    with pytest.raises(ValueError, match="SCHOOL_AUTH_MODE must be api-key or bearer"):
        SchoolProvider()


@pytest.mark.parametrize("finish_reason", ["length", "max_tokens"])
@pytest.mark.parametrize(
    "message",
    [
        {"role": "assistant", "content": None},
        {
            "role": "assistant",
            "content": "partial",
            "tool_calls": [
                {
                    "id": "call-partial",
                    "type": "function",
                    "function": {"name": "write_text", "arguments": '{"path": "partial.md"'},
                }
            ],
        },
    ],
)
def test_output_limit_finish_reason_rejects_empty_and_partial_replies_once(
    monkeypatch, finish_reason, message
):
    set_school_env(monkeypatch)
    state = install_client(
        monkeypatch,
        payload={
            "choices": [{"message": message, "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 512, "total_tokens": 519},
        },
    )
    budget = CallBudget(max_calls=2, max_output_tokens=512, timeout=5)

    with pytest.raises(ProviderOutputLimitError) as raised:
        SchoolProvider(budget=budget).respond([{"role": "user", "content": "hello"}], [])

    assert raised.value.code == "provider_output_limit"
    assert raised.value.finish_reason == finish_reason
    assert budget.request_count == 1
    assert len(state["calls"]) == 1
    assert budget.usage == {
        "prompt_tokens": 7,
        "completion_tokens": 512,
        "total_tokens": 519,
        "unknown_calls": 0,
    }
    assert budget.completion_tokens == 512


def test_normal_stop_and_tool_call_finish_reasons_keep_portable_shape(monkeypatch):
    set_school_env(monkeypatch)
    install_client(
        monkeypatch,
        payload={
            "choices": [
                {
                    "message": {"role": "assistant", "content": "ok"},
                    "finish_reason": "stop",
                }
            ]
        },
    )
    budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)

    assert SchoolProvider(budget=budget).respond([{"role": "user", "content": "hello"}], []) == {
        "role": "assistant",
        "content": "ok",
    }

    tool_call = {
        "id": "call-1",
        "type": "function",
        "function": {"name": "count_words", "arguments": '{"text": "a b"}'},
    }
    install_client(
        monkeypatch,
        payload={
            "choices": [
                {
                    "message": {"role": "assistant", "content": None, "tool_calls": [tool_call]},
                    "finish_reason": "tool_calls",
                }
            ]
        },
    )
    budget = CallBudget(max_calls=1, max_output_tokens=10, timeout=5)

    assert SchoolProvider(budget=budget).respond([{"role": "user", "content": "hello"}], []) == {
        "role": "assistant",
        "content": None,
        "tool_calls": [tool_call],
    }


@pytest.mark.parametrize("answer_model", [None, "unexpected", "deepseek/deepseek-v4-flash"])
def test_course_gateway_only_accepts_the_configured_flash_identity(monkeypatch, answer_model):
    model = "deepseek/deepseek-v4-flash"
    set_school_env(
        monkeypatch,
        SCHOOL_API_BASE_URL="https://hkust.azure-api.net/hkust-genai/v1",
        SCHOOL_MODEL=model,
    )
    response = assistant()
    if answer_model:
        response["model"] = answer_model
    state = install_client(monkeypatch, payload=response)
    provider = SchoolProvider()
    if answer_model == model:
        assert provider.respond([], [])["content"] == "ok"
    else:
        with pytest.raises(ProviderError, match="confirm"):
            provider.respond([], [])
    assert provider.budget.request_count == len(state["calls"]) == 1
