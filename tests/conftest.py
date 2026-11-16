"""Synthetic mid-test-format fixtures (not copies of course benchmark content)."""

from __future__ import annotations

from pathlib import Path

import pytest

ROLE_SETS = {
    "scenario_1_software_engineering": [
        ("lead", "Technical Lead"),
        ("dev", "Software Developer"),
        ("qa", "Test Engineer"),
        ("release", "Release Manager"),
    ],
    "scenario_2_newsroom": [
        ("chief_editor", "Editor-in-Chief"),
        ("reporter", "Reporter"),
        ("fact_checker", "Fact-Checker"),
        ("editor", "Editor"),
    ],
    "scenario_3_securities_fund": [
        ("fund_manager", "Fund Manager"),
        ("research", "Investment Research Analyst"),
        ("risk", "Risk Manager"),
        ("marketing", "Marketing Specialist"),
    ],
}
TITLES = {
    "scenario_1_software_engineering": "Scenario 1: Software Development Team",
    "scenario_2_newsroom": "Scenario 2: Newsroom",
    "scenario_3_securities_fund": "Scenario 3: Securities Investment Fund Team",
}


def write_scenario(
    root: Path,
    folder_name: str,
    scenario_id: str,
    roles: list[tuple[str, str]],
) -> None:
    directory = root / folder_name
    directory.mkdir(parents=True)
    table = "\n".join(f"| `{agent_id}` | {role} |" for agent_id, role in roles)
    sections = "\n\n".join(
        f"## {role} ({agent_id})\n\n```text\nSynthetic role prompt for {role} ({agent_id}).\n```"
        for agent_id, role in roles
    )
    title = TITLES.get(scenario_id, f"Scenario: {scenario_id}")
    number = scenario_id.split("_")[1]
    (directory / "01_role_initialization.md").write_text(
        f"# {title}\n\n"
        "The group consists of **4 agents**, with the instructor participating as the "
        "human requester.\n\n"
        "| Agent ID | Role |\n|---|---|\n"
        f"{table}\n\n{sections}\n",
        encoding="utf-8",
    )
    (directory / "02_task_1.md").write_text(
        f"# Scenario {number}, Task 1: Synthetic first task\n\n"
        "```text\n"
        f"Synthetic task 1 for {scenario_id}; this is fixture text, not a benchmark task.\n"
        "```\n",
        encoding="utf-8",
    )
    (directory / "03_task_2.md").write_text(
        f"# Scenario {number}, Task 2: Synthetic second task\n\n"
        "```text\n"
        f"Synthetic task 2 for {scenario_id}; same session fixture, not official content.\n"
        "```\n",
        encoding="utf-8",
    )


@pytest.fixture
def scenario_root(tmp_path: Path) -> Path:
    root = tmp_path / "mid-test"
    root.mkdir()
    for scenario_id, roles in ROLE_SETS.items():
        write_scenario(root, f"{scenario_id} 2", scenario_id, roles)
    macos = root / "__MACOSX"
    macos.mkdir()
    (macos / "junk.md").write_text("must be ignored", encoding="utf-8")
    return root
