"""Exercise the final-test entry point with synthetic data and no network."""

import hashlib
import json
import runpy
import sys
from pathlib import Path

import pytest
from test_audit_regression import batch, call, done, provider
from test_audit_regression import source as source  # noqa: PLC0414

from nlp_agents import evaluation

SCRIPT = Path(__file__).resolve().parents[1] / "experiments/final_case.py"


@pytest.fixture
def trial(tmp_path, source, monkeypatch):
    script = runpy.run_path(str(SCRIPT))
    folder = source / "scenario_1_library"
    roles = (folder / script["ROLE_FILE"]).read_bytes().replace(b"checker", b"fact_checker")
    inputs = {
        script["ROLE_FILE"]: roles,
        script["TASK_FILE"]: b"# Task 4: Stock\n\n```text\nCheck # Task 4: stock.\n```\n",
    }
    for name, content in inputs.items():
        (folder / name).write_bytes(content)
    expected = tmp_path / "expected"
    location = expected / script["SCENARIO"]
    location.mkdir(parents=True)
    (location / script["ROLE_FILE"]).write_bytes(roles)
    (location / script["TASK_FILE"]).write_bytes(
        b"# Task 1: Stock\n\n```text\nCheck # Task 4: stock.\n```\n"
    )
    (expected / "evaluation_suite.json").write_text(
        json.dumps({"name": "Synthetic", "scenarios": {script["SCENARIO"]: [script["TASK_FILE"]]}})
    )
    initial = evaluation._summary_metrics(evaluation.evaluate(expected))
    ref = tmp_path / "ref.json"
    ref.write_text(
        json.dumps(
            {
                "source_hashes": {n: hashlib.sha256(b).hexdigest() for n, b in inputs.items()},
                "suite_fingerprint": initial["suite_fingerprint"],
                "task": initial["tasks"][0],
                "review_rules": {"1": {"count.md": {"min_words": 1}}},
            }
        )
    )
    monkeypatch.setitem(script["main"].__globals__, "REFERENCE", ref)
    return script, folder, tmp_path / "test-run"


def test_default_preparation_is_offline_and_never_overwrites(trial, monkeypatch):
    script, folder, output = trial
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(folder), str(output)])
    monkeypatch.setitem(script["main"].__globals__, "run_once", lambda *_: pytest.fail("live"))
    assert script["main"]() == 0
    assert not (output / "trial").exists()
    assert json.loads((output / "initial.json").read_bytes())["counts"]["NOT_RUN"] == 1
    assert (folder / script["TASK_FILE"]).read_bytes().count(b"# Task 4:") == 2
    with pytest.raises(FileExistsError):
        script["prepare"](folder, output)


@pytest.mark.parametrize("name", ["01_role_initialization.md", "02_task.md"])
def test_changed_original_refused_before_any_copy(trial, name):
    script, folder, output = trial
    path = folder / name
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(ValueError, match="digest mismatch"):
        script["prepare"](folder, output)
    assert not output.exists()


@pytest.mark.parametrize("question", [True, False])
def test_isolated_run_stops_for_clarification_or_delivers_after_reviews(
    trial, question, monkeypatch
):
    script, folder, output = trial
    rules = script["prepare"](folder, output)
    decision = batch(call("finish_task", summary="Count matches.", review_decision="approve"))
    lead = (
        [batch(call("ask_human", question="Which count?"))]
        if question
        else [
            batch(
                call("write_text", path="count.md", content="Three copies."),
                call("request_review", paths=["count.md"]),
            ),
            batch(done()),
        ]
    )
    fake = provider({"lead": lead, "fact_checker": [decision], "editor": [decision]})
    run = script["run_once"]
    monkeypatch.setitem(run.__globals__, "make_provider_factory", lambda *a, **kw: fake)
    assert run(output, rules, "unused-fixture") is not question
    summary = json.loads((output / "metrics.json").read_bytes())
    assert summary["rates"]["denominator"] == 1 and summary["rates"]["accepted"] == 0
    assert summary["aggregate"]["requests_used"] == (1 if question else 4)
    assert summary["tasks"][0]["status"] == ("WAITING_HUMAN" if question else "UNREVIEWED")
    state = json.loads((output / "trial/session.json").read_bytes())
    assert state["budget"]["max_requests"] == 18
    assert state["config"]["require_execution_approval"]
    assert not state["config"]["web_enabled"] and not state["config"]["git_enabled"]
