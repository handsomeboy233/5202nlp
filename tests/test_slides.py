import json
import os

import pytest

from nlp_agents import team_cli
from nlp_agents.slides import (
    HTML_SLIDES_TOOL,
    SlidesError,
    build_slides_html,
    render_slides,
    slides_tool_definition,
)
from nlp_agents.team import ScriptedTeamProvider, TeamError, TeamRuntime, team_tool_definitions
from nlp_agents.workspace import Workspace


class FakeSandbox:
    image = "fake:latest"

    def __init__(self, workspace):
        self.workspace = workspace

    def run(self, code):
        return {"exit_code": 0, "stdout": "", "stderr": "", "timed_out": False}


class Factory:
    def __init__(self, scripts):
        self.scripts = scripts

    def __call__(self, agent_id, state, budget):
        return ScriptedTeamProvider(agent_id, self.scripts.get(agent_id, []), state)


def call(call_id, name, **arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(arguments)},
    }


def assistant(content=None, calls=None):
    payload = {"role": "assistant", "content": content}
    if calls:
        payload["tool_calls"] = calls
    return payload


def test_render_slides_splits_explicit_break_and_escapes_content(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text(
        "deck.md",
        "# First\n\nA paragraph with <script>alert(1)</script> & text.\n\n"
        "---\n\n## Second\n\n- one\n- two\n",
    )

    result = render_slides(
        workspace, "deck.md", "deck.html", "Deck <title>", task_id="2", agent_id="lead"
    )

    assert result["status"] == "ok"
    assert result["path"] == "deck.html"
    assert result["slides"] == 2
    assert result["task_id"] == "2"
    assert result["agent_id"] == "lead"
    data = (workspace.agent_dir / "deck.html").read_bytes()
    assert result["size_bytes"] == len(data)
    assert result["sha256"] == __import__("hashlib").sha256(data).hexdigest()
    text = data.decode("utf-8")
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in text
    assert "<script>alert(1)</script>" not in text
    assert "&amp; text" in text
    assert "&lt;title&gt;" in text
    assert 'id="prev"' in text and 'id="next"' in text and 'id="slide-count"' in text
    assert "ArrowLeft" in text and "ArrowRight" in text
    assert "http://" not in text and "https://" not in text
    assert '<section class="slide"' in text
    assert [item["path"] for item in workspace.list_files()["files"]] == ["deck.md"]


def test_slides_tool_is_disabled_by_default_and_task_scoped():
    names = {
        definition["function"]["name"]
        for definition in team_tool_definitions(None, html_enabled=False)
    }
    assert HTML_SLIDES_TOOL not in names
    enabled = {
        definition["function"]["name"]
        for definition in team_tool_definitions(None, html_enabled=True)
    }
    assert HTML_SLIDES_TOOL in enabled
    definition = slides_tool_definition()
    assert definition["function"]["parameters"]["additionalProperties"] is False


def test_render_slides_rejects_traversal_hidden_symlink_and_limits(tmp_path):
    workspace = Workspace(tmp_path / "runs", "lead")
    workspace.write_text("deck.md", "one\n---\ntwo\n")

    with pytest.raises(SlidesError) as source_escape:
        render_slides(workspace, "../deck.md", "out.html", "T", task_id="2", agent_id="lead")
    assert source_escape.value.code == "path_escape"
    with pytest.raises(SlidesError) as output_escape:
        render_slides(workspace, "deck.md", "../out.html", "T", task_id="2", agent_id="lead")
    assert output_escape.value.code == "path_escape"
    with pytest.raises(SlidesError) as hidden:
        render_slides(workspace, "deck.md", ".out.html", "T", task_id="2", agent_id="lead")
    assert hidden.value.code == "hidden_path"
    with pytest.raises(SlidesError) as absolute:
        render_slides(workspace, "deck.md", "/tmp/out.html", "T", task_id="2", agent_id="lead")
    assert absolute.value.code == "absolute_path"
    with pytest.raises(SlidesError) as suffix:
        render_slides(workspace, "deck.md", "out.md", "T", task_id="2", agent_id="lead")
    assert suffix.value.code == "invalid_suffix"
    with pytest.raises(SlidesError) as empty:
        build_slides_html("  \n---\n", "T")
    assert empty.value.code == "empty_source"
    with pytest.raises(SlidesError) as too_many:
        build_slides_html("one\n---\ntwo\n", "T", max_slides=1)
    assert too_many.value.code == "too_many_slides"
    with pytest.raises(SlidesError) as output_large:
        build_slides_html("one", "T", max_output_bytes=10)
    assert output_large.value.code == "output_too_large"
    with pytest.raises(SlidesError) as source_large:
        render_slides(
            workspace,
            "deck.md",
            "out.html",
            "T",
            task_id="2",
            agent_id="lead",
            max_source_bytes=2,
        )
    assert source_large.value.code == "source_too_large"

    if hasattr(os, "symlink"):
        outside = tmp_path / "outside.html"
        outside.write_text("<html>outside</html>", encoding="utf-8")
        os.symlink(outside, workspace.agent_dir / "linked.html")
        with pytest.raises(SlidesError) as linked:
            render_slides(workspace, "deck.md", "linked.html", "T", task_id="2", agent_id="lead")
        assert linked.value.code == "symlink_escape"
        os.symlink(workspace.agent_dir / "deck.md", workspace.agent_dir / "linked.md")
        with pytest.raises(SlidesError) as linked_source:
            render_slides(workspace, "linked.md", "out.html", "T", task_id="2", agent_id="lead")
        assert linked_source.value.code == "symlink_escape"


def test_init_html_gate_and_cli_render_slides(tmp_path, scenario_root, capsys):
    session = tmp_path / "runs" / "slides.json"
    assert (
        team_cli.main(
            [
                "init",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_3_securities_fund",
                "--session",
                str(session),
                "--provider",
                "scripted",
                "--allow-html-task",
                "2",
            ]
        )
        == 0
    )
    created = json.loads(capsys.readouterr().out)
    assert created["html_tasks"] == ["2"]

    runtime = TeamRuntime.load(session)
    assert runtime.state["config"]["html_tasks"] == ["2"]
    runtime.workspaces["fund_manager"].write_text("deck.md", "# Deck\n\nSynthetic content only.\n")
    with pytest.raises(TeamError) as blocked:
        runtime.export_slides("fund_manager", "1", "deck.md", "task1.html", "Task 1")
    assert blocked.value.code == "html_not_allowed"

    assert (
        team_cli.main(
            [
                "render-slides",
                "--session",
                str(session),
                "--agent-id",
                "fund_manager",
                "--task-id",
                "2",
                "--source",
                "deck.md",
                "--output",
                "slides/task2.html",
                "--title",
                "Synthetic deck",
            ]
        )
        == 0
    )
    rendered = json.loads(capsys.readouterr().out)
    assert rendered["status"] == "ok"
    assert rendered["slides"] == 1
    assert (runtime.workspaces["fund_manager"].agent_dir / "slides" / "task2.html").is_file()
    assert runtime.workspaces["fund_manager"].list_files()["files"][0]["path"] == "deck.md"

    assert (
        team_cli.main(
            [
                "init",
                "--scenario-dir",
                str(scenario_root),
                "--scenario",
                "scenario_3_securities_fund",
                "--session",
                str(tmp_path / "runs" / "bad.json"),
                "--provider",
                "scripted",
                "--allow-html-task",
                "9",
            ]
        )
        == 1
    )
    error = json.loads(capsys.readouterr().err)
    assert error["code"] == "unknown_task"


def test_artifact_manifest_detects_missing_and_tampered_html(tmp_path, scenario_root):
    scenario = __import__("nlp_agents.scenario", fromlist=["load_scenario"]).load_scenario(
        scenario_root, "scenario_3_securities_fund"
    )
    first = scenario.roles[0].agent_id
    scripts = {first: [assistant(calls=[call("f2", "finish_task", summary="Task 2 done.")])]}
    runtime = TeamRuntime.create(
        tmp_path / "runs" / "artifacts.json",
        scenario_root,
        "scenario_3_securities_fund",
        provider_name="scripted",
        provider_factory=Factory(scripts),
        sandbox_factory=FakeSandbox,
        allow_html_tasks=["2"],
    )
    workspace = runtime.workspaces[first]
    workspace.write_text("deck.md", "# Deck\n\nSynthetic.\n")
    result = runtime.export_slides(first, "2", "deck.md", "deck.html", "Deck")

    manifest = runtime._artifact_manifest()[first]
    html_entry = next(item for item in manifest if item["format"] == "html")
    assert html_entry["path"] == "deck.html"
    assert html_entry["sha256"] == result["sha256"]
    assert html_entry["exists"] is True
    assert html_entry["hash_matches"] is True

    (workspace.agent_dir / "deck.html").write_bytes(b"tampered")
    manifest = runtime._artifact_manifest()[first]
    html_entry = next(item for item in manifest if item["format"] == "html")
    assert html_entry["exists"] is True
    assert html_entry["hash_matches"] is False
    assert "hash_matches=False" in runtime.export_markdown()

    (workspace.agent_dir / "deck.html").unlink()
    manifest = runtime._artifact_manifest()[first]
    html_entry = next(item for item in manifest if item["format"] == "html")
    assert html_entry["exists"] is False
    assert html_entry["hash_matches"] is False
