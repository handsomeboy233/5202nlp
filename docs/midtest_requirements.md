# Mid-test requirements analysis (2026-11-16)

Sources read from the course materials outside this repository:

- `course-project-materials/announcements/2026-10-14_Final_Project_Specification.txt`
- `course-project-materials/mid-test/README.md`
- each scenario's `01_role_initialization.md`, `02_task_1.md`, `03_task_2.md`

The course source files are **not copied into Git**. The loader takes the external
directory as a command-line argument.

## Three scenarios, six sequential tasks

| Stable scenario id | Four role ids | Task 1 title | Task 2 title |
| --- | --- | --- | --- |
| `scenario_1_software_engineering` | `lead`, `dev`, `qa`, `release` | Build a Meeting Room Booking System | Add a Room Usage Dashboard |
| `scenario_2_newsroom` | `chief_editor`, `reporter`, `fact_checker`, `editor` | Produce a News Report | Fact-Check AI-Writing Detectors |
| `scenario_3_securities_fund` | `fund_manager`, `research`, `risk`, `marketing` | Develop a Simulated Investment Proposal | The Future of the Semiconductor Industry: An HTML Slide Presentation |

The loader requires exactly four roles and exactly two ordered tasks. It parses the
Markdown role table and each `## Role (agent_id)` fenced prompt section, validates
that the table and sections agree, and preserves the fenced prompt/task text.
Actual folder names such as `scenario_2_newsroom 2` are normalized to stable ids;
`__MACOSX`, hidden folders, unknown ids, traversal ids and symlinked source paths
are rejected. Loading is read-only and never executes scenario content.

Task 2 is posted to the **same session**: same four agents, same role prompts, same
bounded histories, same private workspaces and the same session event log. Moving
to the next scenario requires a new session. There is no fixed live-mode role
cycle: after the initial group task is assigned to the first role in the scenario
table, the scheduler queue is filled by actual `delegate_task` calls.

## Four-role runtime requirements

- Persisted JSON state with `schema_version`, atomic replacement, validation and
  no provider objects, API keys, authorization headers or response bodies.
- Per-agent system role prompt, bounded private message history, provider state,
  private `.md`/`.txt` workspace and one `DockerSandbox`.
- Group messages are appended to every role; private human/agent messages are
  appended only to the selected role. The audit event log records `task_id`,
  `sender`, `recipients`, `timestamp`, `status` and event-specific details.
- Collaboration tools: `delegate_task`, `send_message`, `ask_human`,
  `finish_task`; existing file tools remain available, and `execute_python` is
  registered because every role has an explicit sandbox.
- Delegation rejects unknown roles, self-delegation, dependency cycles and
  bounded depth/hop limits. The queue, dependency chain and active turn survive a
  restart.
- One global request/step budget covers all roles and failed attempts. Exhaustion
  is persisted before any further request is made.
- `ask_human` persists the request id, agent, task, question, exact tool call and
  remaining call batch, then returns before any later tool call in that response.
  `reply` accepts the request once and continues the same agent/batch without
  replaying earlier writes.
- Critical `execute_python` calls require human approval by default for live team
  providers. Approval persists the call and remaining batch; approval executes
  once and rejection returns a structured tool error.
- `finish_task` records **delivery only**. It does not create a verified-success
  flag, completion rate or official score. A separate human verdict is
  `unreviewed` by default and becomes `accepted` or `rejected` only through the
  explicit `accept-task` / `reject-task` CLI commands with evidence/reason.
  Acceptance is limited to delivered top-level tasks; pending, running and
  budget-exhausted tasks are rejected. Execution status and `delivered` are not
  changed by a verdict.

## Private experience memory

- Each role has its own `memory/<agent_id>.json` beside the session file, separate
  from its message history and workspace. IDs, schema version, UTF-8 JSON, atomic
  replacement, path confinement and symlinks are validated.
- During normal team operation a model may call
  `remember_experience(lesson, keywords, evidence)`. The record is only a
  `candidate`; model-claimed success is not trusted and candidates are never
  retrieved.
- A human runs `memory validate --agent-id ... --memory-id ... --evidence ...`
  only after the source task has an accepted verdict, or a rejected verdict with
  an actual failure reason. Validation requires the human evidence argument and
  never auto-promotes every memory when a task is accepted.
- Only `validated` records are retrieved, using deterministic keyword overlap
  against the current task/request. At most three bounded lesson/evidence pairs
  are injected into the owning role's provider system context for that request
  only; they are not appended permanently and never enter another role's context
  or a group event.
- `memory revoke` stops future retrieval. There are no vectors, new model calls,
  benchmark answer caches or hardcoded task semantics.

## Task-scoped HTML slides and six-task report

The final-project text-only rule (`.md`/`.txt`) remains in force for all generic
file tools. Scenario 3 Task 2 explicitly asks for HTML slides, so the runtime has
one narrow task-scoped exception:

- `nlp-team init --allow-html-task <task-id>` is repeatable and defaults to an
  empty list. Unknown or duplicate task ids are rejected; old sessions load with
  an empty list.
- The model sees `render_html_slides(source_path, output_path, title)` only while
  an explicitly enabled task is the active task. There is no scenario-id trigger
  and no generic `.html` extension bypass. A tool call made while disabled is
  rejected with `html_not_allowed`.
- `nlp-team render-slides --session --agent-id --task-id --source --output
  --title` is the explicit human/admin path through the same per-task gate. It
  loads no provider and sends no model request.
- `slides.py` reads a bounded `.md`/`.txt` source from the owning agent
  workspace, splits only on explicit `---` lines, and renders simple headings,
  bullets and paragraphs with the standard library. Source and title text is
  HTML-escaped; there is no raw HTML, external asset/library, or remote fetch.
  The output is one standalone `.html` with fixed inline CSS/JS: left/right
  keyboard navigation, visible Previous/Next buttons, a slide counter, and a
  no-JavaScript fallback that shows every slide.
- Source size, slide count and output size are bounded. Source/output absolute
  paths, traversal, hidden paths, symlink escapes and wrong suffixes are
  rejected. Output must be a regular `.html` file inside that agent workspace;
  it is not added to the generic Workspace accepted suffixes, so `list_files`
  still returns only `.md`/`.txt`.
- Successful export metadata records path, SHA-256, bytes, slide count, task id
  and agent id. Success is returned only after the actual file is re-read and its
  size/hash match. Export descriptors are persisted and appear in the artifact
  manifest with `exists`/`hash_matches`; the generic file tools remain text-only.
- Empty/non-content sources do not produce a completed HTML artifact. There is
  no PDF/PPT support. Tests check generated structure, escaping and hashes
  offline; no browser automation or visual browser QA is claimed.

`evaluation.py` / `nlp-evaluate` builds a Markdown report from the external
`--scenario-dir` plus repeated `--session` paths (and optional `--output`). It
uses the scenario loader as the expected 3-scenario/6-task definition and matches
sessions by stable scenario id. Unknown or duplicate scenario sessions, and
sessions whose role prompts/task text disagree with the external source, are
rejected rather than mixed. The report never constructs a provider, reads
credentials or spends API budget.

Statuses are explicit: missing session/task = `NOT_RUN`; delivered without a
human verdict = `UNREVIEWED`; `accept-task` = `ACCEPTED`; `reject-task` =
`REJECTED`; provider/other errors = `FAILED`; timeout = `TIMEOUT`; exhausted
request/step budget = `BUDGET_EXHAUSTED`. The primary completion rate is
accepted/6. A separate accepted/evaluated rate uses an explicit denominator of
tasks with a recorded non-NOT_RUN run. Missing tasks are never removed from the
accepted/6 denominator and `finish_task` never implies success.

Metrics include scenario/task source fingerprints, session path/id, provider
offline/live, an available model label from persisted metadata (never read from
the environment by the reporter), historical code commit recorded at init and
the current report code commit as distinct values, per-task started/terminal
timestamps and wall time to the actual delivery/error event, ongoing
`waiting_human` wall time, human wait computed from actual request/reply events,
ongoing waits separately, session-level usage with unknown left unknown, event
and dialogue counts, artifact path/hash/existence for text and authorized HTML,
acceptance evidence and failures. Per-task active time is marked unavailable
rather than dividing the session total. A two-task session is counted once at
the session level. Private transcript content is not included by default; the
explicit existing `nlp-team export` remains the full-dialogue admin action.
Subtask acceptance rate is marked unavailable because only delegation events
exist and no subtask acceptance definition has been agreed. The report states
that it is not an official quality benchmark or course score.

## Still missing after this milestone

- Memory ablation/official-task evaluation; the private memory mechanism is
  tested offline, but no verified self-improvement claim is made.
- Telegram/Slack/Gradio UI; only CLI is provided.
- Validated live-model multi-agent behaviour and any official performance result.
  Offline scripted tests only prove the harness and persistence plumbing.
- PDF/PPT export and browser visual QA for slide decks.

## Exact commands

Parse/list the actual external directory without copying it into Git:

```bash
uv run nlp-team scenarios list \
  --scenario-dir /path/to/course-project-materials/mid-test
uv run nlp-team scenarios inspect \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_3_securities_fund
```

Create one session and run both tasks sequentially:

```bash
uv run nlp-team init \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_1_software_engineering \
  --session runs/midtest/software/session.json \
  --provider school

# Scenario 3 Task 2 is the explicit HTML exception. Enable only task 2.
uv run nlp-team init \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_3_securities_fund \
  --session runs/midtest/fund/session.json \
  --provider school --allow-html-task 2
uv run nlp-team start-task --session runs/midtest/software/session.json --task 1
uv run nlp-team run --session runs/midtest/software/session.json --allow-live
uv run nlp-team status --session runs/midtest/software/session.json
uv run nlp-team start-task --session runs/midtest/software/session.json --task 2
uv run nlp-team run --session runs/midtest/software/session.json --allow-live
uv run nlp-team accept-task --session runs/midtest/software/session.json \
  --task-id 1 --evidence 'Human reviewed the delivered artifact and checks.'
uv run nlp-team memory list --session runs/midtest/software/session.json --agent-id lead
uv run nlp-team memory validate --session runs/midtest/software/session.json \
  --agent-id lead --memory-id mem-0123456789ab --evidence 'Human checked the lesson.'
uv run nlp-team memory revoke --session runs/midtest/software/session.json \
  --agent-id lead --memory-id mem-0123456789ab --reason 'Superseded.'
uv run nlp-team export \
  --session runs/midtest/software/session.json \
  --output runs/midtest/software/export.md

# Human/admin slide render through the same per-task gate; no provider request.
uv run nlp-team render-slides \
  --session runs/midtest/fund/session.json \
  --agent-id marketing --task-id 2 \
  --source slides.md --output task2-slides.html --title 'Semiconductor Industry'

# Six-task report from external scenarios and saved sessions.
uv run nlp-evaluate \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --session runs/midtest/software/session.json \
  --session runs/midtest/news/session.json \
  --session runs/midtest/fund/session.json \
  --output runs/midtest/report.md
```

`--allow-live` is required on every `step`/`run` process for a live provider.
`init` performs no network request; `reply`, `message`, `status` and `export` do
not construct a provider. Do not put keys in the session file; the existing
`SchoolProvider`/`DeepSeekProvider` read explicit environment variables only.
The program never reads `.env*` or `env.student*` automatically.

Offline structural checks (no model, no network):

```bash
uv run ruff format .
uv run ruff check .
uv run pytest -q
uv run pytest -q tests/test_team_smoke.py
uv run pytest -q tests/test_slides.py tests/test_evaluation.py
uv run nlp-evaluate \
  --scenario-dir /path/to/course-project-materials/mid-test
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
```

The scripted smoke test demonstrates delegation -> `ask_human` -> process restart
-> human answer -> `finish_task` using synthetic fixture text. It does not solve
or hardcode any official task answer and is not evidence of model capability.
