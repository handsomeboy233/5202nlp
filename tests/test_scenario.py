import os

import pytest

from nlp_agents.scenario import (
    ScenarioError,
    discover_scenarios,
    inspect_scenario,
    list_scenarios,
    load_scenario,
    normalize_scenario_id,
)


def test_actual_format_loads_four_exact_roles_and_two_ordered_tasks(scenario_root):
    scenario = load_scenario(scenario_root, "scenario_2_newsroom")

    assert scenario.scenario_id == "scenario_2_newsroom"
    assert scenario.title == "Scenario 2: Newsroom"
    assert [role.agent_id for role in scenario.roles] == [
        "chief_editor",
        "reporter",
        "fact_checker",
        "editor",
    ]
    assert [role.role for role in scenario.roles] == [
        "Editor-in-Chief",
        "Reporter",
        "Fact-Checker",
        "Editor",
    ]
    assert scenario.roles[0].prompt == ("Synthetic role prompt for Editor-in-Chief (chief_editor).")
    assert [task.task_id for task in scenario.tasks] == ["1", "2"]
    assert scenario.tasks[0].title == "Synthetic first task"
    assert scenario.tasks[0].text == (
        "Synthetic task 1 for scenario_2_newsroom; this is fixture text, not a benchmark task."
    )
    assert scenario.tasks[1].text.startswith("Synthetic task 2")


def test_discovery_ignores_macosx_and_uses_stable_ids(scenario_root):
    scenarios = discover_scenarios(scenario_root)
    assert [scenario.scenario_id for scenario in scenarios] == [
        "scenario_1_software_engineering",
        "scenario_2_newsroom",
        "scenario_3_securities_fund",
    ]
    assert [role.agent_id for role in scenarios[2].roles] == [
        "fund_manager",
        "research",
        "risk",
        "marketing",
    ]
    summaries = list_scenarios(scenario_root)
    assert summaries[1]["source_name"] == "scenario_2_newsroom 2"
    assert summaries[1]["tasks"] == [
        {"task_id": "1", "title": "Synthetic first task"},
        {"task_id": "2", "title": "Synthetic second task"},
    ]


def test_inspect_exposes_exact_prompts_and_rejects_unknown_ids(scenario_root):
    inspected = inspect_scenario(scenario_root, "scenario_3_securities_fund")
    assert inspected["roles"][0] == {
        "agent_id": "fund_manager",
        "role": "Fund Manager",
        "prompt": "Synthetic role prompt for Fund Manager (fund_manager).",
    }
    with pytest.raises(ScenarioError) as unknown:
        load_scenario(scenario_root, "scenario_9_missing")
    assert unknown.value.code == "unknown_scenario"
    with pytest.raises(ScenarioError) as invalid:
        normalize_scenario_id("../escape")
    assert invalid.value.code == "invalid_scenario_id"
    with pytest.raises(ScenarioError) as traversal:
        load_scenario(scenario_root, "../scenario_2_newsroom")
    assert traversal.value.code == "invalid_scenario_id"


def test_source_id_can_be_a_real_folder_name(scenario_root):
    scenario = load_scenario(scenario_root, "scenario_2_newsroom 2")
    assert scenario.scenario_id == "scenario_2_newsroom"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="symlinks unavailable")
def test_symlinked_source_file_escape_is_rejected(scenario_root, tmp_path):
    outside = tmp_path / "outside.md"
    outside.write_text("# outside\n\n```text\nsecret\n```\n", encoding="utf-8")
    target = scenario_root / "scenario_2_newsroom 2" / "03_task_2.md"
    target.unlink()
    os.symlink(outside, target)

    with pytest.raises(ScenarioError) as escape:
        load_scenario(scenario_root, "scenario_2_newsroom")
    assert escape.value.code == "symlink_escape"


def test_missing_expected_files_are_not_silently_accepted(scenario_root):
    target = scenario_root / "scenario_1_software_engineering 2" / "02_task_1.md"
    target.unlink()
    with pytest.raises(ScenarioError) as missing:
        load_scenario(scenario_root, "scenario_1_software_engineering")
    assert missing.value.code == "source_unavailable"
