"""Keep course reports traceable to the right checkout, review and files."""

import json
import subprocess
from pathlib import Path

import pytest
from test_rolling_metrics import delivered as delivered  # noqa: PLC0414

from nlp_agents import evaluation, team


@pytest.mark.parametrize("layout", ["source", "wheel", "nested", "untracked"])
def test_code_identity_requires_own_versioned_source_tree(tmp_path, monkeypatch, layout):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=tmp_path, text=True).strip()

    git("init", "-q")
    folder = {
        "source": "src",
        "wheel": ".venv/lib/python3.12/site-packages",
        "nested": "vendor/other/src",
        "untracked": "src",
    }[layout]
    path = tmp_path / folder / "nlp_agents"
    path.mkdir(parents=True)
    for module in (team, evaluation):
        target = path / Path(module.__file__).name
        target.write_text("# fixture")
        monkeypatch.setattr(module, "__file__", str(target))
    if layout != "untracked":
        git("add", "-f", folder)
    git(
        "-c",
        "user.name=fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "Local test fixture",
    )
    expected = git("rev-parse", "HEAD") if layout == "source" else None
    assert evaluation._current_commit()[0] == expected
    assert team._recorded_code_metadata()["commit"] == expected


def rejected_session(runtime, root, state):
    runtime.session_path.write_text(json.dumps(state))
    before = runtime.session_path.read_bytes()
    with pytest.raises(evaluation.EvaluationError) as exc:
        evaluation.evaluate(root, [runtime.session_path])
    assert exc.value.code == "invalid_state"
    assert runtime.session_path.read_bytes() == before


@pytest.mark.parametrize("damage", ["revision", "redelivery", "no_finish", "wrong_status"])
def test_review_must_belong_to_latest_delivery(delivered, scenario_root, damage):
    delivered.accept_task("1", "verified original")
    state = json.loads(delivered.session_path.read_text())
    events = state["event_log"]
    finish = next(e for e in events if e["type"] == "finish_task")
    if damage == "revision":
        events.append(
            dict(
                finish,
                event_id="new-revision",
                type="session_revision",
                status="reopened",
                sender="human",
            )
        )
    elif damage == "redelivery":
        events.append(dict(finish, event_id="new-delivery"))
    elif damage == "no_finish":
        events.remove(finish)
    else:
        finish["status"] = "failed"
    rejected_session(delivered, scenario_root, state)


def test_redelivery_can_receive_new_review(delivered, scenario_root):
    delivered.reject_task("1", "revise")
    events = delivered.state["event_log"]
    finish = next(e for e in events if e["type"] == "finish_task")
    events.append(
        dict(
            finish, event_id="revision", type="session_revision", status="reopened", sender="human"
        )
    )
    events.append(dict(finish, event_id="new-delivery"))
    delivered.accept_task("1", "reviewed new version")
    report = evaluation.evaluate(scenario_root, [delivered.session_path])
    assert report["rates"]["accepted"] == 1
