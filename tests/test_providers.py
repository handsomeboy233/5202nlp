import httpx
import pytest

from nlp_agents import providers
from nlp_agents.providers import DeepSeekProvider, ProviderError


def test_deepseek_transport_error_is_wrapped(monkeypatch):
    class BrokenClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def post(self, *args, **kwargs):
            raise httpx.ConnectError("connection refused")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")
    monkeypatch.setenv("DEEPSEEK_MODEL", "test-model")
    monkeypatch.setattr(providers.httpx, "Client", BrokenClient)

    with pytest.raises(ProviderError, match="transport failure"):
        DeepSeekProvider().respond([{"role": "user", "content": "hello"}], [])
