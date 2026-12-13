"""The paired diagnostic must never contact a real provider during tests."""

import importlib.util
import json
from pathlib import Path

import httpx
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "experiments" / "memory_date_probe.py"
SPEC = importlib.util.spec_from_file_location("date_probe", SCRIPT)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)
GATEWAY = "https://hkust.azure-api.net/hkust-genai/v1"
MODEL = "deepseek/deepseek-v4-flash"


@pytest.fixture
def calls(monkeypatch):
    sent = []
    monkeypatch.setenv("DEEPSEEK_API_KEY", "unused-commercial-placeholder")
    monkeypatch.setenv("SCHOOL_API_KEY", "fake-key")
    monkeypatch.setenv("SCHOOL_API_BASE_URL", GATEWAY)
    monkeypatch.setenv("SCHOOL_MODEL", MODEL)

    def fake_post(client, url, headers, json):
        sent.append((url, headers, json))
        return httpx.Response(
            200,
            json={
                "model": MODEL,
                "choices": [{"message": {"role": "assistant", "content": "PRIVATE_OUTPUT"}}],
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    return sent


def invoke(tmp_path):
    probe._live("synthetic role", "private lesson", "digest", tmp_path / "run")


def test_all_six_attempts_use_explicit_school_settings_and_no_raw_output(tmp_path, calls):
    invoke(tmp_path)
    assert len(calls) == 6
    for url, headers, body in calls:
        assert url == GATEWAY + "/chat/completions"
        assert headers == {"api-key": "fake-key"}
        assert body["model"] == MODEL and body["max_tokens"] == 512
    assert [(c[2]["messages"][0]["content"] != "synthetic role") for c in calls] == [
        False,
        True,
        True,
        False,
        False,
        True,
    ]
    result = (tmp_path / "run" / "summary.json").read_text()
    assert "PRIVATE_OUTPUT" not in result and "private lesson" not in result
    assert not (tmp_path / "run" / "raw.json").exists()
    assert json.loads(result)["calls"] == 6
    with pytest.raises(probe.ProbeError):
        invoke(tmp_path)
    assert len(calls) == 6


@pytest.mark.parametrize(
    "key,invalid",
    [
        ("SCHOOL_API_KEY", ""),
        ("SCHOOL_API_BASE_URL", "https://unrelated.invalid/v1"),
        ("SCHOOL_MODEL", "unapproved"),
    ],
)
def test_unsafe_or_missing_settings_do_not_dispatch(tmp_path, calls, monkeypatch, key, invalid):
    monkeypatch.setenv(key, invalid)
    with pytest.raises(probe.ProbeError):
        invoke(tmp_path)
    assert not calls


@pytest.mark.parametrize(
    "status,model", [(401, MODEL), (429, MODEL), (200, "wrong-model"), (200, None)]
)
def test_gateway_error_stops_pairing_and_reports_incomplete(
    tmp_path, calls, monkeypatch, status, model
):
    def failed(*args, **kwargs):
        calls.append(True)
        return httpx.Response(
            status,
            json={"model": model, "choices": [{"message": {"role": "assistant", "content": "a"}}]},
        )

    monkeypatch.setattr(httpx.Client, "post", failed)
    with pytest.raises(probe.ProbeError):
        invoke(tmp_path)
    assert len(calls) == 1
    outcome = json.loads((tmp_path / "run" / "summary.json").read_text())
    assert not outcome["complete"] and outcome["calls"] == 1
    assert outcome["cases"][0]["conditions"][0]["score"] is None


def test_repeated_publication_date_must_not_receive_credit():
    ambiguous = '{"publication_date":"1999-01-01","publication_date":null,"access_date":"2031-03-18"}'
    assert probe._score(ambiguous, probe.CASES[0]["expected"]) == (0, "invalid_json")
