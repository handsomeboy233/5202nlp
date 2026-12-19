"""Offline replay/demo providers and explicit live HTTP transports.

No provider retries or falls back to another provider. Live transports are only
selected by the CLI when ``--allow-live`` is present.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from nlp_agents.limits import valid_positive_float
from nlp_agents.strict_json import parse_json

DEFAULT_MAX_CALLS = 6
DEFAULT_MAX_OUTPUT_TOKENS = 512
DEFAULT_TIMEOUT_SECONDS = 60.0
COURSE_HKGAI_HOST = "test-new-api.hkchat.app"
# The HKGAI course gateway switched to DeepSeek on 18 December 2026.
COURSE_HKGAI_MODEL = "t2_deepseek-v4-1-flash-1017_fp8_1m"
SCHOOL_AUTH_MODES = ("api-key", "bearer")
SCHOOL_TOKEN_PARAMETERS = ("max_tokens", "max_completion_tokens")
OUTPUT_LIMIT_FINISH_REASONS = frozenset({"length", "max_tokens"})


class ProviderError(RuntimeError):
    """A model provider failure with a message safe to show in CLI output."""


class ProviderOutputLimitError(ProviderError):
    """The provider stopped because the per-request output cap was reached."""

    def __init__(self, provider_name: str, finish_reason: str | None):
        self.code = "provider_output_limit"
        self.finish_reason = finish_reason
        super().__init__(
            f"{provider_name} output limit reached (finish_reason={finish_reason or 'unavailable'})"
        )


class ReplayFixtureError(ValueError):
    """An invalid replay fixture with a message that never echoes its contents."""


def _positive_int(name: str, value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _positive_timeout(value: object) -> float:
    if not valid_positive_float(value):
        raise ValueError("timeout must be a positive number")
    return float(value)


class CallBudget:
    """Per-provider limits plus attempt and token-usage accounting."""

    def __init__(
        self,
        max_calls: int = DEFAULT_MAX_CALLS,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ):
        self.max_calls = _positive_int("max_calls", max_calls)
        self.max_output_tokens = _positive_int("max_output_tokens", max_output_tokens)
        self.timeout = _positive_timeout(timeout)
        self.request_count = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0
        self.usage_unknown_calls = 0
        self._prompt_known = 0
        self._completion_known = 0
        self._total_known = 0

    def start_request(self) -> None:
        """Count an attempt, or fail before any network request is made."""
        if self.request_count >= self.max_calls:
            raise ProviderError("Model-call budget exhausted")
        self.request_count += 1

    def record_usage(self, usage: object) -> None:
        """Add valid nonnegative integer counters; mark absent/invalid usage unknown."""
        if not isinstance(usage, dict):
            self.usage_unknown_calls += 1
            return
        found = 0
        for key, attribute, known_attribute in (
            ("prompt_tokens", "prompt_tokens", "_prompt_known"),
            ("completion_tokens", "completion_tokens", "_completion_known"),
            ("total_tokens", "total_tokens", "_total_known"),
        ):
            value = usage.get(key)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
                setattr(self, attribute, getattr(self, attribute) + value)
                setattr(self, known_attribute, getattr(self, known_attribute) + 1)
                found += 1
        if found < 3:
            self.usage_unknown_calls += 1

    @property
    def usage(self) -> dict:
        """Aggregate usage; unknown metrics stay ``None`` instead of a fake zero."""
        return {
            "prompt_tokens": self.prompt_tokens if self._prompt_known else None,
            "completion_tokens": self.completion_tokens if self._completion_known else None,
            "total_tokens": self.total_tokens if self._total_known else None,
            "unknown_calls": self.usage_unknown_calls,
        }

    def snapshot(self) -> dict:
        return {
            "max_calls": self.max_calls,
            "max_output_tokens": self.max_output_tokens,
            "timeout": self.timeout,
            "request_count": self.request_count,
            "usage": self.usage,
        }


class DemoProvider:
    """Deterministic fixture for infrastructure verification, not an AI model."""

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        if messages[-1]["role"] == "tool":
            return {"role": "assistant", "content": messages[-1]["content"]}
        return {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "demo-count",
                    "type": "function",
                    "function": {
                        "name": "count_words",
                        "arguments": json.dumps({"text": messages[-1]["content"]}),
                    },
                }
            ],
        }


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _validate_tool_calls(value: object) -> list[dict]:
    if not isinstance(value, list):
        raise ReplayFixtureError("Replay response tool_calls must be a list")
    for call in value:
        if not isinstance(call, dict):
            raise ReplayFixtureError("Replay response tool call must be an object")
        call_id = call.get("id")
        if not isinstance(call_id, str) or not call_id:
            raise ReplayFixtureError("Replay response tool call needs a non-empty id")
        if call.get("type") != "function":
            raise ReplayFixtureError("Replay response tool call type must be 'function'")
        function = call.get("function")
        if not isinstance(function, dict):
            raise ReplayFixtureError("Replay response tool call needs a function object")
        name = function.get("name")
        if not isinstance(name, str) or not name:
            raise ReplayFixtureError("Replay response tool call needs a function name")
        arguments = function.get("arguments")
        if not isinstance(arguments, str):
            raise ReplayFixtureError("Replay response tool arguments must be a JSON string")
        try:
            parsed = parse_json(arguments)
        except ValueError as exc:
            raise ReplayFixtureError("Replay response tool arguments are not valid JSON") from exc
        if not isinstance(parsed, dict):
            raise ReplayFixtureError("Replay response tool arguments must be a JSON object")
    return deepcopy(value)


def _validate_response(value: object) -> dict:
    if not isinstance(value, dict):
        raise ReplayFixtureError("Replay response must be an object")
    if value.get("role") != "assistant":
        raise ReplayFixtureError("Replay response role must be 'assistant'")
    tool_calls = value.get("tool_calls")
    if tool_calls is not None and not isinstance(tool_calls, list):
        raise ReplayFixtureError("Replay response tool_calls must be a list")
    content = value.get("content")
    if content is not None and not isinstance(content, str):
        raise ReplayFixtureError("Replay response content must be a string or null")
    if content is None and not tool_calls:
        raise ReplayFixtureError("Replay response needs content or tool_calls")
    response = {"role": "assistant", "content": content}
    if tool_calls:
        response["tool_calls"] = _validate_tool_calls(tool_calls)
    return response


def _validate_request(value: object) -> dict:
    if not isinstance(value, dict):
        raise ReplayFixtureError("Replay request must be an object")
    messages = value.get("messages")
    tools = value.get("tools")
    if not isinstance(messages, list) or not all(
        isinstance(message, dict) and isinstance(message.get("role"), str) for message in messages
    ):
        raise ReplayFixtureError("Replay request messages must be a list of role objects")
    if not isinstance(tools, list) or not all(isinstance(tool, dict) for tool in tools):
        raise ReplayFixtureError("Replay request tools must be a list of objects")
    try:
        _canonical(messages)
        _canonical(tools)
    except (TypeError, ValueError) as exc:
        raise ReplayFixtureError("Replay request must contain JSON values") from exc
    return {"messages": deepcopy(messages), "tools": deepcopy(tools)}


def _load_exchanges(source: str | Path | dict | list) -> list[dict]:
    if isinstance(source, (str, Path)):
        try:
            raw = Path(source).read_text(encoding="utf-8")
        except OSError as exc:
            raise ReplayFixtureError("Replay fixture could not be read") from exc
        try:
            data = parse_json(raw)
        except ValueError as exc:
            raise ReplayFixtureError("Replay fixture is not valid JSON") from exc
    else:
        data = source

    if isinstance(data, dict):
        if "exchanges" not in data:
            raise ReplayFixtureError("Replay fixture object must contain 'exchanges'")
        data = data["exchanges"]
    if not isinstance(data, list):
        raise ReplayFixtureError("Replay fixture exchanges must be a list")

    exchanges: list[dict] = []
    for index, item in enumerate(data, start=1):
        if not isinstance(item, dict):
            raise ReplayFixtureError(f"Replay exchange {index} must be an object")
        request = item.get("request")
        if request is None and "messages" in item and "tools" in item:
            request = item
        if request is None:
            raise ReplayFixtureError(f"Replay exchange {index} needs a request")
        if "response" not in item:
            raise ReplayFixtureError(f"Replay exchange {index} needs a response")
        exchanges.append(
            {
                "request": _validate_request(request),
                "response": _validate_response(item["response"]),
            }
        )
    return exchanges


class ReplayProvider:
    """Ordered, exact-match fixture provider. It never performs network I/O."""

    def __init__(
        self,
        fixture: str | Path | dict | list,
        budget: CallBudget | None = None,
    ):
        self.exchanges = _load_exchanges(fixture)
        self.budget = budget
        self.position = 0

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        if self.budget is not None:
            self.budget.start_request()
        if self.position >= len(self.exchanges):
            raise ProviderError("Replay fixture exhausted")
        exchange = self.exchanges[self.position]
        if _canonical(messages) != _canonical(exchange["request"]["messages"]):
            raise ProviderError(f"Replay request messages mismatch at exchange {self.position + 1}")
        if _canonical(tools) != _canonical(exchange["request"]["tools"]):
            raise ProviderError(f"Replay request tools mismatch at exchange {self.position + 1}")
        self.position += 1
        return deepcopy(exchange["response"])


def _sanitize_finish_reason(value: object) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    # Keep the diagnostic compact and free of arbitrary provider text.
    return re.sub(r"[^A-Za-z0-9_.:-]", "_", value.strip())[:64]


def _portable_reply(payload: object, provider_name: str) -> dict:
    try:
        choice = payload["choices"][0]  # type: ignore[index]
    except (KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"{provider_name} response did not contain a message") from exc
    if not isinstance(choice, dict):
        raise ProviderError(f"{provider_name} response did not contain a message")
    finish_reason = _sanitize_finish_reason(choice.get("finish_reason"))
    if finish_reason is not None and finish_reason.casefold() in OUTPUT_LIMIT_FINISH_REASONS:
        # The output was cut off. Never hand partial content or partial tool calls
        # to the runtime, and never retry or raise the cap implicitly.
        raise ProviderOutputLimitError(provider_name, finish_reason)
    reply = choice.get("message")
    if not isinstance(reply, dict):
        raise ProviderError(f"{provider_name} response message was not an object")
    if reply.get("role", "assistant") != "assistant":
        raise ProviderError(f"{provider_name} response role was not assistant")
    if "tool_calls" in reply and not isinstance(reply["tool_calls"], list):
        raise ProviderError(f"{provider_name} response tool_calls was not a list")
    # Keep wire messages portable; do not retain unrelated provider metadata.
    portable = {k: reply[k] for k in ("role", "content", "tool_calls") if k in reply}
    if finish_reason is not None and finish_reason not in {"stop", "tool_calls"}:
        # Preserve only a sanitized finish reason for failure diagnostics. Normal
        # stop/tool-call replies keep their existing portable shape.
        portable["finish_reason"] = finish_reason
    return portable


def _post_chat(
    provider_name: str,
    url: str,
    headers: dict,
    body: dict,
    budget: CallBudget,
    *,
    expected_model: str | None = None,
) -> dict:
    budget.start_request()
    try:
        with httpx.Client(timeout=budget.timeout, follow_redirects=False) as client:
            response = client.post(url, headers=headers, json=body)
    except httpx.HTTPError as exc:
        budget.record_usage(None)
        # The exception type is useful; request headers and bodies are not.
        raise ProviderError(f"{provider_name} transport failure ({type(exc).__name__})") from exc

    status_code = getattr(response, "status_code", None)
    is_error = getattr(response, "is_error", None)
    if is_error is True or not isinstance(status_code, int) or not 200 <= status_code < 300:
        # Do not echo request headers, URLs or provider bodies into public logs.
        budget.record_usage(None)
        label = status_code if status_code is not None else "error"
        raise ProviderError(f"{provider_name} returned HTTP {label}")
    try:
        payload = parse_json(response.content.decode("utf-8"))
    except ValueError as exc:
        budget.record_usage(None)
        raise ProviderError(f"{provider_name} returned invalid JSON") from exc
    if not isinstance(payload, dict):
        budget.record_usage(None)
        raise ProviderError(f"{provider_name} returned a non-object JSON response")
    budget.record_usage(payload.get("usage"))
    actual_model = payload.get("model")
    if isinstance(actual_model, str) and _excluded_course_model(actual_model):
        raise ProviderError("The gateway reported a model outside the course selection")
    if expected_model is not None and actual_model != expected_model:
        raise ProviderError("The gateway did not confirm the requested model")
    return _portable_reply(payload, provider_name)


class DeepSeekProvider:
    """Call only the official DeepSeek endpoint; model name must be supplied."""

    ENDPOINT = "https://api.deepseek.com/chat/completions"

    def __init__(
        self, budget: CallBudget | None = None, *, settings: Mapping[str, str] | None = None
    ):
        env = os.environ if settings is None else settings
        self.api_key = env.get("DEEPSEEK_API_KEY")
        self.model = env.get("DEEPSEEK_MODEL")
        if not self.api_key or not self.model:
            raise ValueError("Set DEEPSEEK_API_KEY and DEEPSEEK_MODEL first")
        self.budget = budget or CallBudget()

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        return _post_chat(
            "DeepSeek",
            self.ENDPOINT,
            {"Authorization": f"Bearer {self.api_key}"},
            {
                "model": self.model,
                "messages": messages,
                "tools": tools,
                "max_tokens": self.budget.max_output_tokens,
                "thinking": {"type": "disabled"},
            },
            self.budget,
        )


def _validate_school_base_url(value: str) -> str:
    parsed = urlsplit(value)
    if parsed.scheme != "https":
        raise ValueError("SCHOOL_API_BASE_URL must use HTTPS")
    if not parsed.hostname:
        raise ValueError("SCHOOL_API_BASE_URL must include a host")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid school gateway port") from exc
    if port == 0 or any(c.isspace() for c in value) or "\\" in value:
        raise ValueError("Invalid school gateway URL")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("SCHOOL_API_BASE_URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise ValueError("SCHOOL_API_BASE_URL must not contain a query or fragment")
    base = value.rstrip("/")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _excluded_course_model(label: str) -> bool:
    return bool(
        re.search(r"(?:^|/)(?:openai|anthropic|gpt|claude)(?:$|[./_-])", label.strip().casefold())
    )


def _validate_school_selection(endpoint: str, model: str, key: str) -> None:
    """Check the course selection locally without printing credentials or spending a call."""
    if not key.isascii() or any(not 33 <= ord(c) <= 126 for c in key):
        raise ValueError("Invalid school credential format")
    if (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._/-]{0,95}", model)
        or key == model
        or model.lower().startswith(("sk-", "ghp_", "github_pat_"))
    ):
        raise ValueError("Invalid school model identifier")
    host = (urlsplit(endpoint).hostname or "").rstrip(".")
    label = model.casefold()
    if host in {"api.openai.com", "api.anthropic.com"} or _excluded_course_model(label):
        raise ValueError("Select a course model from DeepSeek or HKGAI")
    if host == COURSE_HKGAI_HOST:
        address = urlsplit(endpoint)
        if (
            model != COURSE_HKGAI_MODEL
            or address.path != "/v1/chat/completions"
            or address.port not in {None, 443}
        ):
            raise ValueError("Use the announced DeepSeek model on the HKGAI /v1 course endpoint")
    # The shared campus gateway also serves unrelated model families. Leave
    # other institutions' private deployment aliases to their own configuration.
    if host == "hkust.azure-api.net" and not re.fullmatch(
        r"(?:deepseek/)?deepseek(?:[._-][a-z0-9]+)*"
        r"|(?:hkgai/)?(?:t2_)?hkgai(?:[._-][a-z0-9]+)*",
        label,
    ):
        raise ValueError("Select a DeepSeek or HKGAI deployment on the HKUST gateway")


class SchoolProvider:
    """Generic school-gateway transport for HKUST ``api-key`` or HKGAI bearer auth.

    The model must be supplied explicitly; this adapter has no fallback model.
    """

    def __init__(
        self,
        budget: CallBudget | None = None,
        *,
        settings: Mapping[str, str] | None = None,
        verify_response_model: bool = False,
    ):
        env = os.environ if settings is None else settings
        base_url = env.get("SCHOOL_API_BASE_URL")
        self.api_key = env.get("SCHOOL_API_KEY")
        self.model = env.get("SCHOOL_MODEL")
        if not base_url or not self.api_key or not self.model:
            raise ValueError("Set SCHOOL_API_BASE_URL, SCHOOL_API_KEY and SCHOOL_MODEL first")
        self.endpoint = _validate_school_base_url(base_url)
        _validate_school_selection(self.endpoint, self.model, self.api_key)
        host = (urlsplit(self.endpoint).hostname or "").rstrip(".")
        # This deployment returns HTTP 400 for an empty array. Retain each
        # other gateway's existing wire format, including replayed diagnostics.
        self._course_gateway = host == COURSE_HKGAI_HOST
        # Both verified course routes echo the selected deployment. Keep
        # custom aliases usable on other, independently configured gateways.
        self.verify_response_model = verify_response_model or host in {
            "hkust.azure-api.net",
            COURSE_HKGAI_HOST,
        }
        default_auth = "bearer" if host == COURSE_HKGAI_HOST else "api-key"
        auth_mode = env.get("SCHOOL_AUTH_MODE") or default_auth
        if host == COURSE_HKGAI_HOST and auth_mode != "bearer":
            raise ValueError("The course HKGAI gateway requires bearer authentication")
        if auth_mode not in SCHOOL_AUTH_MODES:
            raise ValueError("SCHOOL_AUTH_MODE must be api-key or bearer")
        self.auth_mode = auth_mode
        token_parameter = env.get("SCHOOL_TOKEN_PARAMETER") or "max_tokens"
        if token_parameter not in SCHOOL_TOKEN_PARAMETERS:
            raise ValueError("SCHOOL_TOKEN_PARAMETER must be max_tokens or max_completion_tokens")
        self.token_parameter = token_parameter
        # Bind the selected route and wire format across restarts. Do not
        # include the credential, so normal key rotation preserves the binding.
        address = urlsplit(self.endpoint)
        route = [
            address.scheme,
            (address.hostname or "").rstrip("."),
            address.port or 443,
            address.path,
            self.auth_mode,
            self.token_parameter,
        ]
        self.gateway_sha256 = hashlib.sha256(_canonical(route).encode()).hexdigest()
        self.budget = budget or CallBudget()

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        if self.auth_mode == "bearer":
            headers = {"Authorization": f"Bearer {self.api_key}"}
        else:
            headers = {"api-key": self.api_key}
        body = {
            "model": self.model,
            "messages": messages,
            self.token_parameter: self.budget.max_output_tokens,
        }
        if self._course_gateway:
            # Match the direct DeepSeek tool route. Reserve the completion
            # allowance for complete function arguments on this deployment.
            body["thinking"] = {"type": "disabled"}
        if tools or not self._course_gateway:
            body["tools"] = tools
        return _post_chat(
            "School",
            self.endpoint,
            headers,
            body,
            self.budget,
            expected_model=self.model if self.verify_response_model else None,
        )
