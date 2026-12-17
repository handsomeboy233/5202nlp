# NLP Agent Platform

ARIN5202 / MAIE5221 · Go8Team · YAN, Hao · [GitHub](https://github.com/handsomeboy233/5202nlp)

**[Final report](FINAL_REPORT.md)** · [Architecture](ARCHITECTURE.md) · [Code and tests](#inspect-the-implementation) · [Commit history](docs/contributions.md) · [Verify results](#verify-the-submitted-outputs) · [Run the demo](#run-the-two-task-example) · [中文手册](docs/cli_guide.md)

A lead agent and three specialists divide assignments, ask for clarification and review each other's drafts. Each agent keeps a private workspace and memory across tasks.

## Measured results

We count tasks delivered by the lead and subtasks returned by specialists. Times include waits for the requester.

| Run | Tasks | Subtasks | Time (s) |
|---|---:|---:|---:|
| [Mid-test](FINAL_REPORT.md#mid-test-results) | 6/6 | 17/17 | 3,358.54 |
| [Final](FINAL_REPORT.md#final-test-and-same-case-replays) | 1/1 | 3/3 | 168.32 |
| [Replay](FINAL_REPORT.md#independent-replay-after-the-review-changes) | 1/1 | 2/2 | 21.19 |

The requester accepted all six mid-test deliveries in a human-assisted run. The in-class DeepSeek run and the independent HKGAI replay used **the same final task**. Neither has a human verdict.

The [classroom article](FINAL_REPORT.md#final-test-and-same-case-replays) exceeded the 500-word limit by 53 words. Both reviewers approved the [418-word replay](FINAL_REPORT.md#independent-replay-after-the-review-changes), which said 1,900 applicants lacked a bed. The data only show that they received **no offer**.

The course ZIP includes `FINAL_REPORT.pdf`. To rebuild the illustrated report, see the [LaTeX source and instructions](FINAL_REPORT.md#build-the-pdf).

## Verify the submitted outputs

From the project root, check the six release commits, task counts and final-test records with Python alone. Expect `Metadata only` for this check.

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

The [library example](examples/team_demo.py) runs scripted messages through the real scheduler on Python 3.12–3.14. It needs no API key, Docker or course files. [uv](https://docs.astral.sh/uv/) may download Python and dependencies on the first run.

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

To inspect the six mid-test deliveries in a browser, [start NLP Studio offline](docs/cli_guide.md#工作台与中期归档) and open **Mid-test results**. Preview the workspace on [desktop](docs/evidence/studio-desktop.png) or [mobile](docs/evidence/studio-mobile.png).

## Inspect the implementation

| What to check | Code | Evidence |
|---|---|---|
| Private and group chat | [Human](src/nlp_agents/team.py#L2706) · [Agent](src/nlp_agents/team.py#L3004) | [Privacy test](tests/test_team.py#L558) |
| Delegation and pauses | [Assign](src/nlp_agents/team.py#L2940) · [Resume](src/nlp_agents/team.py#L4648) | [Two levels](docs/results/mid-returns.json) · [Restart test](tests/test_team_smoke.py#L41) |
| Draft approval | [Review rules](src/nlp_agents/peer_review.py#L87) | [HKGAI run](docs/results/hall-hkgai-independent.json) |
| Memory reuse | [Private store](src/nlp_agents/experience.py#L86) | [Memory trials](FINAL_REPORT.md#what-changed-in-private-memory) |
| File and code isolation | [Files](src/nlp_agents/workspace.py#L101) · [Sandbox](src/nlp_agents/sandbox.py#L136) | [Docker tests](tests/test_docker_integration.py#L221) |
| External tools | [Web search](src/nlp_agents/web_research.py#L582) · [Git push](src/nlp_agents/git_service.py#L668) | [Push check](docs/evidence/git_transport_check.md) |
| Rates and timing | [Evaluator](src/nlp_agents/evaluation.py#L835) | [Definitions](FINAL_REPORT.md#method-and-scope) |

On Python 3.12, `uv run --locked pytest -q -rs` passed 742 tests and skipped 16 optional checks. With [Docker, Chromium and the original mid-test files](docs/verification.md#安装与测试), all **758 tests passed**.

[Reproduce the final case](docs/verification.md#复现第-4-号终测题) · [Review the final-test runner](experiments/final_case.py)
