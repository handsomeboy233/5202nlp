"""The rehearsal must work in an extracted checkout, independent of API configuration."""

import json
import runpy
import sys
from pathlib import Path

import httpx
import pytest

from nlp_agents import evaluation
from nlp_agents.team import TeamRuntime

DEMO = Path(__file__).resolve().parents[1] / "examples" / "team_demo.py"


def test_two_tasks_run_offline_without_teacher_files(tmp_path, monkeypatch):
    def unexpected_call(*args, **kwargs):
        pytest.fail("Offline rehearsal attempted a network call")

    monkeypatch.setattr(httpx.Client, "send", unexpected_call)
    monkeypatch.chdir(tmp_path)
    demo = runpy.run_path(str(DEMO))
    report = demo["rehearse"](tmp_path)
    runtime = TeamRuntime.load(tmp_path / "session.json")
    assert runtime.state["provider"]["name"] == "scripted"
    assert not runtime.state["provider"]["live"]
    assert report["execution_summary"]["human_events"]["questions"] == 1
    assert report["execution_summary"]["deliveries"] == 2
    assert report["execution_summary"]["delivery_rate"] == 1
    assert report["counts"]["UNREVIEWED"] == 2
    assert report["rates"]["accepted"] == 0
    assert report["peer_review"]["approved_rounds"] == 2
    assert report["subtask_returns"]["returned"] == 6
    assert report["tool_observations"]["unverified"] == 0
    assert report["tool_observations"]["recorded_errors"] == 0
    events = runtime.state["event_log"]
    assert any(e["type"] == "delegation" and e["depth"] == 2 for e in events)
    assert runtime.list_memories("clerk")["counts"]["candidate"] == 1
    assert not runtime.memory_store("clerk").search("register")
    assert not runtime.memory_store("lead").records()
    assert "Check the recorded event" not in json.dumps(runtime.state["agents"]["lead"])
    assert (tmp_path / "report.md").read_text() == evaluation.render_markdown(report)
    for name, key in (("notice.md", "NOTICE"), ("reply.txt", "REPLY")):
        assert (tmp_path / "session-workspaces/lead" / name).read_text() == demo[key]
        assert not (tmp_path / "session-workspaces/clerk" / name).exists()


def test_example_refuses_overwriting_a_prior_run(tmp_path, monkeypatch):
    existing = tmp_path / "session.json"
    existing.write_text("already present")
    monkeypatch.setattr(sys, "argv", [str(DEMO), "--output", str(tmp_path)])
    with pytest.raises(SystemExit) as exit_status:
        runpy.run_path(str(DEMO), run_name="__main__")
    assert exit_status.value.code == 2 and existing.read_text() == "already present"
