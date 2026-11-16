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

## HTML slide exception and remaining policy

The final-project text-only rule (`.md`/`.txt`) remains in force for all current
generic file tools. Scenario 3 Task 2 explicitly asks for HTML slides. That is a
single pending exception for a future **task-scoped HTML exporter**: only that
exporter may produce a self-contained `.html` artifact when a future task
requests HTML slides. This milestone does not implement it, and the generic
`read_text`/`write_text` tools must not silently accept `.html`.

## Still missing after this milestone

- Internet search/data-retrieval tools and any Git version-control tool.
- Memory ablation/official-task evaluation; the private memory mechanism is
  tested offline, but no verified self-improvement claim is made.
- Task-scoped HTML slide exporter for the one explicit HTML exception.
- Batch evaluation, official scoring/completion-rate reporting and final report.
- Telegram/Slack/Gradio UI; only CLI is provided.
- Validated live-model multi-agent behaviour and any official performance result.
  Offline scripted tests only prove the harness and persistence plumbing.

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
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
```

The scripted smoke test demonstrates delegation -> `ask_human` -> process restart
-> human answer -> `finish_task` using synthetic fixture text. It does not solve
or hardcode any official task answer and is not evidence of model capability.
