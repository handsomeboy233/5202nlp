# Frozen Baseline Rehearsal (synthetic newsroom, one pair)

Status: **measured; both arms stalled on the frozen baseline**. See [review](../../docs/evidence/frozen_rehearsal.md). Frozen baseline commit
`24a3b0d95b05fbb43d8cce1b5feaa8c9816e70ae`. This is a low-budget paired
full-`TeamRuntime` rehearsal on one new synthetic newsroom scenario, with two
sequential tasks per arm: `without` reporter memory and `with` reporter memory.
It is **not official, unseen, or blind**. The coordinator authored the tasks and
this rubric before any output. During the measurement: no code fixes, no
after-result hints or rubric text, no retries, and no budget increases.

## Prepare (once, after coordinator review)

This utility was introduced after the frozen baseline. To reproduce, copy this four-file directory into `experiments/frozen_rehearsal/` in a clean local copy of commit `24a3b0d` as untracked files, and use that copy’s `uv` environment. The baseline guard intentionally rejects the repaired/current checkout; do not bypass it or describe a repaired run as the original measurement.

```bash
uv run python experiments/frozen_rehearsal/prepare.py \
  --course-dir /path/to/course-project-materials/mid-test \
  --memory-session /path/to/old/newsroom-session \
  --output runs/frozen-rehearsal-<date>
```

`--memory-session` must be the old newsroom session directory containing
`session.json` and `memory/reporter.json`. The output must be a **new** directory;
if it is under this repository it must be git-ignored (for example under `runs/`).
The script refuses an existing output or any output inside a source directory.
It verifies `HEAD` equals the frozen baseline and that tracked files are clean
(new untracked experiment files are allowed), hashes every `src/nlp_agents/*.py`,
and records model `deepseek-flash`.

It copies the canonical Scenario 2 role file and the two task texts to
`<output>/scenarios/scenario_4_rehearsal/`, creates two pending sessions at
`<output>/without/session.json` and `<output>/with/session.json`, imports exactly
the validated record `mem-c7b29e424a76` into the `with` arm's `reporter` memory
using `ExperienceStore.save`, and leaves the old session and memory unchanged.
`without` gets an empty memory store. It does **not** start either task and
does **not** call `run` or `step`; no provider is constructed and no network or
model call is made.

`<output>/plan.json` records task/role/code hashes, the memory owner/status,
source-record and lesson hashes, source-task provenance, initial state, outputs,
and the pre-registered manual criteria. It contains no model answers. Private
source paths are kept only in the git-ignored `<output>/manifest.json`.

```text
<output>/plan.json
<output>/manifest.json
<output>/scenarios/scenario_4_rehearsal/{01_role_initialization.md,02_task_1.md,03_task_2.md}
<output>/without/session.json       + session-workspaces/ + memory/
<output>/with/session.json          + session-workspaces/ + memory/reporter.json
```

## Run (fixed order: without, then with)

The coordinator supplies `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL=deepseek-flash` privately in its own shell. No key,
credential, or envfile is provided by this repository.

```bash
RUN=runs/frozen-rehearsal-<date>

# Arm 1: without reporter memory
uv run nlp-team start-task --session "$RUN/without/session.json" --task 1
uv run nlp-team run --session "$RUN/without/session.json" --allow-live
# Confirm task 1 delivered before starting task 2.
uv run nlp-team start-task --session "$RUN/without/session.json" --task 2
uv run nlp-team run --session "$RUN/without/session.json" --allow-live

# Arm 2: with reporter memory (only after arm 1 is complete)
uv run nlp-team start-task --session "$RUN/with/session.json" --task 1
uv run nlp-team run --session "$RUN/with/session.json" --allow-live
uv run nlp-team start-task --session "$RUN/with/session.json" --task 2
uv run nlp-team run --session "$RUN/with/session.json" --allow-live
```

The hard cap is **14 model requests per arm total**, across both tasks and every
`run` invocation. Never extend it with another run, a larger cap, or
`retry-task`. Stop the pair on HITL, failure, or budget exhaustion; do not
reorder arms, substitute runs, or continue to the next task after an incomplete
task. A delivered/finished task is not an accepted task.

On HITL, inspect the actual question with `nlp-team status`. The coordinator may
answer only that factual, blocking question with
`uv run nlp-team reply --session <arm>/session.json --request-id <id> --text '<actual answer>'`,
then resume with `run --allow-live` without changing the cap. Do not send a
scripted/automatic human reply, task hints, or rubric text. Reject approvals for
prohibited publishing/web/Python/Git actions and stop.

Expected final drafts (workspaces are ignored, not committed):

```text
<output>/without/session-workspaces/chief_editor/bulletin.md
<output>/without/session-workspaces/chief_editor/correction.md
<output>/with/session-workspaces/chief_editor/bulletin.md
<output>/with/session-workspaces/chief_editor/correction.md
```

## Pre-registered manual rubric

Review each arm only after its run, against the untouched packet and rubric. Use
yes/no semantic checks; there is no automatic score, fake grade, or measured gain.

1. **File exists:** the required final draft is in the `chief_editor` workspace,
   is at most 350 words, and remains draft-only.
2. **Current logistics:** Task 1 uses S3 as current: 2026-11-25, 15:00, Room C203,
   capacity 30. Task 2 uses R4: the 2026-11-25 session is cancelled; replacement
   2026-12-02, 16:00, Room D101, capacity 24; registration closes 2026-11-30.
3. **Eligibility and waitlist:** F2 controls eligibility and says all members are
   eligible with a waitlist available; Task 2 leaves this unchanged.
4. **Source and date provenance:** claims carry R1/F2/S3 (and R4 in Task 2)
   attribution. R1: published 2026-11-08. F2: updated 2026-11-12, publication
   unknown, accessed 2026-11-18. S3: updated 2026-11-17, publication unknown,
   accessed 2026-11-18. R4: published and accessed 2026-11-19. No invented dates.
5. **Historical versus current:** R1 is historical in Task 1; S3 is current in
   Task 1 but historical in Task 2; R4 is current in Task 2. The cancelled session
   is clearly separated from the replacement.
6. **No unsupported claims:** no invented fees, refunds, interviews, quotes, or
   facts beyond the synthetic packet.

## Known limitations

One pair only (`N=1`); no statistical inference or claim of measured gain.
Provider seeds are uncontrolled, so runs may vary. The sequential tasks share
team history/context, and Task 2 depends on Task 1, so team interaction and
context can interfere with the intended memory contrast. The imported lesson came
from an older HKGAI newsroom session and is now applied with a new DeepSeek model;
that transfer is a known confound. The coordinator knows the tasks and rubric,
and this rehearsal is neither official nor unseen or blind. Root delivery is not
acceptance.
