"""Offline checks for the short editorial memory experiment and its published scores."""

import hashlib
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "experiments/memory_reply_probe.py"
SPEC = importlib.util.spec_from_file_location("reply_probe", SCRIPT)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_archived_reply_experiment_can_be_scored_without_a_key():
    result = json.loads((ROOT / "docs/results/reply-memory.json").read_text())
    assert hashlib.sha256(SCRIPT.read_bytes()).hexdigest() == result["script_sha256"]
    pairs, stages = probe.plan()
    assert result["stages"] == stages
    assert result["calls"] == len(result["rows"]) == 8
    assert result["model"] == probe.MODEL
    for (case, enabled, _), row in zip(pairs, result["rows"], strict=True):
        assert (case[0], enabled) == (row["case"], row["memory"])
        assert probe.score(row["text"], case) == row["checks"]
    for field, total in result["usage"].items():
        assert total == sum(row["usage"][field] for row in result["rows"])
    assert all(not any(stages[k]) for k in ("candidate", "other_role", "revoked"))
    assert stages["validated"] == [1, 1, 1, 1]


def test_paired_plan_only_changes_system_memory_and_balances_order():
    pairs, _ = probe.plan()
    for i in range(0, 8, 2):
        first, second = pairs[i : i + 2]
        assert first[0] == second[0] and first[1] != second[1]
        assert first[1] == bool((i // 2) % 2)
        assert first[2][1] == second[2][1]
        for _, on, messages in (first, second):
            assert (probe.LESSON in messages[0]["content"]) == on


@pytest.mark.parametrize("mismatch", [False, True])
def test_explicit_gateway_hard_cap_no_fallback_and_no_overwrite(tmp_path, monkeypatch, mismatch):
    sent = []

    def mock_post(client, url, headers, json):
        sent.append(json["model"])
        assert url == probe.GATEWAY + "/chat/completions"
        assert headers["api-key"] == "offline-fixture"
        assert json["max_tokens"] == 640
        assert not json["tools"]
        return httpx.Response(
            200,
            json={
                "model": "wrong" if mismatch else probe.MODEL,
                "choices": [{"message": {"role": "assistant", "content": "Test"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )

    monkeypatch.setenv("SCHOOL_API_KEY", "offline-fixture")
    monkeypatch.setattr(httpx.Client, "post", mock_post)
    dest = tmp_path / "run"
    if mismatch:
        with pytest.raises(SystemExit):
            probe.run(dest)
    else:
        probe.run(dest)
    with pytest.raises(FileExistsError):
        probe.run(dest)
    assert sent == [probe.MODEL] * (1 if mismatch else 8)
