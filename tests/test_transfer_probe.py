"""Verify the predeclared numerical diagnostic without using the live course endpoint."""

import hashlib
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "experiments/memory_transfer_probe.py"
SPEC = importlib.util.spec_from_file_location("transfer_probe", SCRIPT)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


def test_retrieval_is_balanced_and_uses_the_transcribed_candidate():
    record = json.loads((ROOT / "docs/results/hall-assisted-revision.json").read_bytes())
    assert hashlib.sha256(probe.LESSON.encode()).hexdigest() == record["candidate"]["lesson_sha256"]
    rows, stages = probe.plan()
    assert len(rows) == 8 and stages["lead_hits"] == 4 and stages["revoked_hits"] == 0
    for i in range(0, len(rows), 2):
        a, b = rows[i : i + 2]
        assert a[0] == b[0] and a[1] != b[1] and a[1] == bool((i // 2) % 2)
        assert a[2][1] == b[2][1]
        for _, enabled, messages in (a, b):
            assert (probe.LESSON in messages[0]["content"]) == enabled
            assert "hall place" not in json.dumps(messages)


def test_strict_score_distinguishes_rounding_unknown_zero_and_boolean():
    for case in probe.CASES:
        gold = json.dumps(probe.expected(case))
        assert all(probe.score(gold, case).values())
        for bad in ("[]", "{}", "wrong", gold.replace("{", '{"lottery": null,', 1)):
            assert not all(probe.score(bad, case).values())
    case = probe.CASES[-1]
    for key, bad in (
        ("invitation_pct", 29),
        ("attendance_pct", False),
        ("attendance_pct", None),
        ("lottery", False),
    ):
        wrong = json.dumps({**probe.expected(case), key: bad})
        assert not probe.score(wrong, case)[key]
    assert not probe.score('{"invitation_pct":35.625,"lottery":null}', probe.CASES[0])[
        "attendance_pct"
    ]


@pytest.mark.parametrize("wrong_model", [False, True])
def test_fixed_gateway_capped_and_no_retry_or_overwrite(tmp_path, monkeypatch, wrong_model):
    seen = []
    key = "synthetic-credential"

    def fake(client, url, headers, json):
        assert url == "https://test-new-api.hkchat.app/v1/chat/completions"
        assert headers == {"Authorization": "Bearer " + key}
        assert json["model"] == probe.COURSE_HKGAI_MODEL and json["max_tokens"] == 512
        assert "tools" not in json
        seen.append(json["model"])
        return httpx.Response(
            200,
            json={
                "model": "unexpected" if wrong_model else json["model"],
                "choices": [{"message": {"role": "assistant", "content": "{}"}}],
                "usage": {"prompt_tokens": 8, "completion_tokens": 2, "total_tokens": 10},
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake)
    monkeypatch.setenv("SCHOOL_API_KEY", key)
    target = tmp_path / "run"
    if wrong_model:
        with pytest.raises(SystemExit, match="provider error"):
            probe.run(target)
    else:
        probe.run(target)
    with pytest.raises(FileExistsError):
        probe.run(target)
    result = (target / "results.json").read_text()
    assert key not in result and len(seen) == (1 if wrong_model else 8)
    assert json.loads(result)["usage"]["total_tokens"] == len(seen) * 10


def test_published_pairs_rescore_with_the_predeclared_script():
    results = ROOT / "docs/results"
    archive = json.loads((results / "hkgai-transfer.json").read_bytes())
    failed = json.loads((results / "hkgai-transfer-stopped.json").read_bytes())
    pairs, stages = probe.plan()
    for data in (archive, failed):
        assert data["script_sha256"] == hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
        assert data["lesson_sha256"] == hashlib.sha256(probe.LESSON.encode()).hexdigest()
        # These trials predate the 18 December switch to DeepSeek.
        assert data["stages"] == stages and data["model"] == "t2_hkgai-v3_fp8_1m_e7"
    assert failed["calls"] == failed["usage"]["unknown_calls"] == 1
    assert failed["rows"][0]["error"] == "provider_error" and failed["usage"]["total_tokens"] is None
    assert archive["calls"] == len(pairs)
    for (case, enabled, _), row in zip(pairs, archive["rows"], strict=True):
        assert (case[0], enabled) == (row["case"], row["memory"])
        assert row["checks"] == probe.score(row["text"], case)
    for key, value in archive["usage"].items():
        assert sum(row["usage"][key] for row in archive["rows"]) == value
