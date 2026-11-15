"""Offline fixture and explicit DeepSeek HTTP adapter. No automatic fallback."""

import json
import os

import httpx


class ProviderError(RuntimeError):
    """A model provider failure with a message safe to show in CLI output."""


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


class DeepSeekProvider:
    """Call only the official DeepSeek endpoint; model name must be supplied."""

    def __init__(self):
        self.api_key = os.environ.get("DEEPSEEK_API_KEY")
        self.model = os.environ.get("DEEPSEEK_MODEL")
        if not self.api_key or not self.model:
            raise ValueError("Set DEEPSEEK_API_KEY and DEEPSEEK_MODEL first")

    def respond(self, messages: list[dict], tools: list[dict]) -> dict:
        try:
            with httpx.Client(timeout=60, follow_redirects=False) as client:
                response = client.post(
                    "https://api.deepseek.com/chat/completions",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    json={
                        "model": self.model,
                        "messages": messages,
                        "tools": tools,
                        "thinking": {"type": "disabled"},
                    },
                )
        except httpx.HTTPError as exc:
            # The exception type is useful; request headers and bodies are not.
            raise ProviderError(f"DeepSeek transport failure ({type(exc).__name__})") from exc

        if response.is_error:
            # Do not echo request headers or provider bodies into public logs.
            raise ProviderError(f"DeepSeek returned HTTP {response.status_code}")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError("DeepSeek returned invalid JSON") from exc
        try:
            reply = payload["choices"][0]["message"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("DeepSeek response did not contain a message") from exc
        if not isinstance(reply, dict):
            raise ProviderError("DeepSeek response message was not an object")
        # Keep wire messages portable; do not retain unrelated provider metadata.
        return {k: reply[k] for k in ("role", "content", "tool_calls") if k in reply}
