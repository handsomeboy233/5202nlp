# NLP Agent Platform

ARIN5202 / MAIE5221 · Go8Team · YAN, Hao

**[Final report](FINAL_REPORT.md)** · [Architecture](ARCHITECTURE.md) · [GitHub](https://github.com/handsomeboy233/5202nlp) · [Commit history](docs/contributions.md) · [Verify results](#verify-the-submitted-outputs) · [Run the demo](#run-the-two-task-example) · [中文手册](docs/cli_guide.md)

A lead agent and three specialists divide assignments, ask for clarification and review each other's drafts. Each agent keeps a private workspace and memory across tasks.

## Measured results

| Run | Tasks delivered | Subtasks returned | Time (s) |
|---|---:|---:|---:|
| [Mid-test](FINAL_REPORT.md#mid-test-results) | 6/6 | 17/17 | 3,358.54 |
| [Final](FINAL_REPORT.md#final-test-and-same-case-replays) | 1/1 | 3/3 | 168.32 |
| [Replay](FINAL_REPORT.md#independent-replay-after-the-review-changes) | 1/1 | 2/2 | 21.19 |

All six mid-test tasks were accepted in a human-assisted run. The in-class DeepSeek run and the HKGAI replay cover **one final task**. Both await human review. Times include waits for the requester.

In the [housing fact-check](FINAL_REPORT.md#independent-replay-after-the-review-changes), both reviewers approved a claim that 1,900 applicants had no bed. The data showed that they received **no offer** and gave no information about where they lived.

## Verify the submitted outputs

From the project root, check the six release commits, task counts and final-test records with Python alone.

```sh
python3 experiments/verify_release.py
```

**In the extracted Canvas ZIP**, open `SUBMISSION.md` for direct links to the articles, replies and mid-test files. Run this check before editing anything in `artifacts/`.

```sh
python3 experiments/verify_release.py \
  --artifacts artifacts
```

Expect **56 matching file hashes** and **six reconstructed Git trees**. The [release index](docs/results/release-index.json) maps each output to its run.

## Run the two-task example

The [library example](examples/team_demo.py) runs scripted messages through the real scheduler. It needs no API key, Docker or course files. [uv](https://docs.astral.sh/uv/) may download Python and dependencies on the first run.

```sh
uv run --locked examples/team_demo.py
```

The team pauses for a question, resumes the saved session and writes a notice and a reply. Look for these lines near the end.

```text
Delivered 2 of 2
Delegated work returned 6
Draft approvals 4
```

`Human acceptances 0` is expected. Only the requester can accept a delivery. To keep the files and `report.md`, append `--output runs/library-demo` and use a fresh directory.

## Inspect the implementation

| What to check | Implementation | Evidence |
|---|---|---|
| Delegation and human pauses | [Team scheduler](src/nlp_agents/team.py) | [Two levels of delegation](docs/results/mid-returns.json) |
| Draft approval and revision | [Peer review](src/nlp_agents/peer_review.py) | [HKGAI run](docs/results/hall-hkgai-independent.json) |
| Private memory and reuse | [Experience store](src/nlp_agents/experience.py) | [Memory experiments](FINAL_REPORT.md#what-changed-in-private-memory) |
| File and code isolation | [Workspace](src/nlp_agents/workspace.py) · [Sandbox](src/nlp_agents/sandbox.py) | [Docker tests](tests/test_docker_integration.py) |
| External tools | [Web research](src/nlp_agents/web_research.py) · [Git service](src/nlp_agents/git_service.py) | [Git push check](docs/evidence/git_transport_check.md) |
| Completion rates and timing | [Evaluator](src/nlp_agents/evaluation.py) | [Metric definitions](FINAL_REPORT.md#method-and-scope) |

On Python 3.12, `uv run --locked pytest -q -rs` passed 742 tests and skipped 15 optional checks. With [Docker, Chromium and the original mid-test files](docs/verification.md#安装与测试), all **757 tests passed**.

[Browse the mid-test archive](docs/cli_guide.md#工作台与中期归档) · [Reproduce the final case](docs/verification.md#复现第-4-号终测题) · [Review the final-test runner](experiments/final_case.py)
