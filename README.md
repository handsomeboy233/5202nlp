# NLP Agent Platform

ARIN5202 / MAIE5221 · Go8Team · YAN, Hao · [GitHub](https://github.com/handsomeboy233/5202nlp)

**[Final report](FINAL_REPORT.md)** · [Architecture](ARCHITECTURE.md) · [Code and tests](#inspect-the-implementation) · [Commit history](docs/contributions.md) · [Verify results](#verify-the-submitted-outputs) · [Run the demo](#run-the-two-task-example) · [中文手册](docs/cli_guide.md)

A lead agent and three specialists divide assignments, ask for clarification and review each other's drafts. Each agent keeps a private workspace and memory across tasks.

## Where to start

After extracting the Canvas ZIP, open **`OPEN_FIRST.html`** in a browser to read the classroom answer, expand each agent’s messages and compare reruns. The [report](FINAL_REPORT.md) and `SUBMISSION.md` map the evidence to the assignment. The student number and the evaluation dialogues are confined to the course submission.

| To check | In the extracted ZIP | Here on GitHub |
|---|---|---|
| Assigned question 04 | `artifacts/classroom/01-classroom/` and `evaluation/classroom-04/dialogue.json` | [Original results and limitations](FINAL_REPORT.md#final-test-and-same-case-replays) |
| Ten questions released on December 18 | `evaluation/README.md` links to outputs, dialogues and checks | [Per-question comparison](FINAL_REPORT.md#december-evaluation) · [Run data](docs/results/evaluation.json) |
| How the team works | `FINAL_PRESENTATION.pptx` and `FINAL_REPORT.pdf` | [Design](ARCHITECTURE.md) · [Live runner](experiments/evaluation_case.py) · [Offline example](#run-the-two-task-example) |

## Measured results

| Run | Tasks delivered | Subtasks returned | Seconds |
|---|---:|---:|---:|
| [Mid-test, with requester feedback](FINAL_REPORT.md#mid-test-results) | 6/6 | 17/17 | 3,358.54 |
| [Question 04 in class](FINAL_REPORT.md#final-test-and-same-case-replays) | 1/1 | 3/3 | 168.32 |
| [Question 04 on December 17](FINAL_REPORT.md#independent-replay-after-the-review-changes) | 1/1 | 2/2 | 21.19 |
| [Ten questions, first batch](FINAL_REPORT.md#december-evaluation) | 2/10 | 26/36 | 954.02 |
| [Ten questions, second batch](FINAL_REPORT.md#december-evaluation) | 3/10 | 19/29 | 1,310.24 |
| [Ten questions, third batch](FINAL_REPORT.md#third-batch-with-role-specific-instructions) | 3/10 | 13/18 | 837.01 |

**Question 04** asks whether every undergraduate has a guaranteed hall place. The classroom article exceeded the 500-word limit by 53 words. In the second December batch the team delivered a 440-word article and a 104-word reply in 22.46 seconds. It distinguished offers from occupancy and identified the first-year deadline. A third team finished in 17.65 seconds. Its wording about a shortage goes beyond the offer counts.

All three batches use the same ten questions. Each includes question 04. Times sum the task durations, including waits and time spent before a stop. Only the six mid-test tasks have recorded human acceptances. The [report](FINAL_REPORT.md#december-evaluation) separates later retries and operator assistance.

## Verify the submitted outputs

Run these offline checks from the project root with Python 3.12. In a Git checkout they verify the published records.

```sh
python3 -I -S experiments/verify_release.py
python3 -I -S experiments/verify_evaluation.py
```

In the extracted Canvas ZIP, check the actual files before editing them. The scripts use only the standard library and read generated programs as data.

```sh
python3 -I -S experiments/verify_release.py --artifacts artifacts
python3 -I -S experiments/verify_evaluation.py --evidence evaluation
```

Expect **56 matching file hashes** and **six reconstructed Git trees** for the earlier releases. The second check compares the model records, role conversations, outputs and saved continuations with the [December index](docs/results/evaluation.json). See [verification](docs/verification.md) for the live configuration and [the report source](FINAL_REPORT.md#build-the-pdf) to rebuild the PDF.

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
| Private and group chat | [Human](src/nlp_agents/team.py#L2718) · [Agent](src/nlp_agents/team.py#L3016) | [Privacy test](tests/test_team.py#L558) |
| Delegation and pauses | [Assign](src/nlp_agents/team.py#L2952) · [Resume](src/nlp_agents/team.py#L4662) | [Two levels](docs/results/mid-returns.json) · [Restart test](tests/test_team_smoke.py#L41) |
| Draft approval | [Review rules](src/nlp_agents/peer_review.py#L98) | [HKGAI run](docs/results/hall-hkgai-independent.json) |
| Memory reuse | [Private store](src/nlp_agents/experience.py#L86) | [Memory trials](FINAL_REPORT.md#what-changed-in-private-memory) |
| File and code isolation | [Files](src/nlp_agents/workspace.py#L101) · [Sandbox](src/nlp_agents/sandbox.py#L136) | [Docker tests](tests/test_docker_integration.py#L221) |
| External tools | [Web search](src/nlp_agents/web_research.py#L582) · [Git push](src/nlp_agents/git_service.py#L668) | [Push check](docs/evidence/git_transport_check.md) |
| Rates and timing | [Evaluator](src/nlp_agents/evaluation.py#L835) | [Definitions](FINAL_REPORT.md#method-and-scope) |

On Python 3.12, `uv run --locked pytest -q -rs` passed 785 tests and skipped 16 optional checks. With [Docker, Chromium and the original mid-test files](docs/verification.md#安装与测试), all **801 tests passed**.

[Reproduce the final case](docs/verification.md#复现第-4-号终测题) · [Review the final-test runner](experiments/final_case.py)
