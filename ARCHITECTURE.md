# System architecture

**ARIN5202 / MAIE5221 · Go8Team**

[Performance report](FINAL_REPORT.md) · [Implementation notes in Chinese](docs/architecture.md) · [Run locally](README.md#run-the-two-task-example)

## Execution model

A scenario defines four roles, their prompts and an ordered task list. The same four roles can work on successive tasks. They share an assignment and a queue while keeping separate conversation histories, memory records and working directories. The platform uses [LangGraph](src/nlp_agents/graph.py) for the small single-agent loop. The evaluated teams run through a persistent [Python scheduler](src/nlp_agents/team.py) shared by the CLI and local web application.

```text
Requester ──group task──► all four roles ──first turn──► lead
          └─private note──► chosen role only

Lead ──assignment A──► specialist ──assignment B──► another specialist
     ◄──result A─────            ◄──result B─────

Active role ──blocking question──► saved pause ──reply by ID──► same role
Lead ──selected files──► independent reviewers ──votes──► lead
Lead ──finish_task──► delivery ──human review──► acceptance or rejection
```

### Routing a task

1. [Scenario loading](src/nlp_agents/scenario.py) reads a role table and fenced prompts. A manifest can set a different task inventory from the default six-task mid-test. The session saves the snapshot. An ordered fingerprint ties the eventual metrics to the role and task text.
2. The requester posts a task to the group. All four roles receive it and the first role acts first. A direct message enters only the recipient's history. A message alone does not schedule a subtask. Each role chooses whether to send information or delegate work.
3. A delegation creates a new event ID, parent, recipient and ancestry chain. Checks reject cycles, self-delegation, unknown roles and excess depth or hops. The parent yields to its children. The scheduler uses event IDs to distinguish two assignments sent to the same specialist.
4. A child can delegate again. A tool completion or non-empty textual result returns privately to its parent. The scheduler releases the parent after the outstanding descendants return. A parent can accept or reject its direct children's work with evidence. The root's delivery and the user's verdict remain separate.
5. The next declared task starts explicitly. Opening a revision archives the earlier delivery and invalidates its votes and acceptance for the new version. Task-level counters distinguish a new assignment from editing the previous one.

During the paired dashboard task the lead delegated to the developer, who in turn delegated to the release role. The [recorded returns](docs/results/mid-returns.json) show both levels. The [offline rehearsal](examples/team_demo.py) exercises the same routing with a clerk and figures reviewer.

## Parallelism, pauses and recovery

The [workbench](src/nlp_agents/team_web.py) can issue up to three independent sibling calls concurrently. Each gets a snapshot and a private one-call budget. A single writer reserves calls before inference, then applies tool effects and messages in queue order. If two siblings both need another tool turn, the scheduler puts both back in the queue in their original order. They can proceed together again after a save and reload. A crash after reservation can leave a counted attempt without a gateway receipt. Reported token usage stays unknown when the gateway provides no record.

The scheduler checkpoints the current item, pending question or action, request ID and remaining tool calls. A reply must match the outstanding ID. Repeated replies and writes from stale copies are rejected. Before applying an approval, the runtime claims the action. If interrupted after a side effect, it requires inspection before retry. A local file checkpoint cannot roll back a remote push.

A blocked agent can use `ask_human`. Live teams default to approval for Python. Every remote Git push needs explicit approval. Budget stops preserve resumable work. Raising a limit leaves the usage counters intact. An explicit retry of a failed branch preserves earlier work and cumulative elapsed time.

## File checks and independent review

The requester may nominate reviewers and provide [per-task file rules](examples/review-rules.json). The lead selects one to four Markdown or plain-text drafts totalling up to 16 KiB. The runtime checks paths, content size, file set, word ranges and required phrases before sharing anything. Markdown destinations, code and comments do not count as prose disclosures. A phrase match cannot establish the truth of a sentence.

Each designated reviewer receives the task and a private copy of the selected text. The only available action on that turn is to return a reasoned `approve` or `revise` decision. The [review log](src/nlp_agents/peer_review.py) binds each decision to a delegation ID, a digest of the rules and hashes of the submitted bytes. An edit or missing file blocks delivery until a fresh review succeeds. A peer can send up to 8,192 characters of feedback to the lead. For longer reviews the runtime retains both ends and marks the omitted middle. Ordinary subtask summaries keep their 800-character cap.

For two reviewers the normal path needs four remaining requests, covering submission, two decisions and delivery. If the lead misses that window and exactly three turns remain, the operator can explicitly queue the full predefined set. The same checks apply. This path neither raises the limit nor supplies a vote. The evaluator counts operator-initiated rounds.

## Memory and evolution

Each role can propose a short lesson with supporting evidence and keywords. The [private JSON store](src/nlp_agents/experience.py) keeps candidates outside the sandbox mount. A human first reviews the source task and then validates a lesson. A rejected source task can support a lesson when the recorded rejection identifies the failure. A revoked record is excluded from subsequent local lookups.

Before each call the runtime searches the current task, assignment and most recent relevant user message. A failed operation can supply a one-turn hint consisting of an allowed tool name and error category. Matching normalises Unicode and whitespace and respects Latin word boundaries. Ranking favours more matching phrases, longer terms and recent validation. The role receives at most three validated lessons. The log records the count so a later audit can distinguish a miss from absent instrumentation.

[Cross-session reuse](src/nlp_agents/memory_transfer.py) locks both sessions, checks scenario and role identity including prompt text, and copies only validated records. Importing the same record again creates no duplicate. A copied record has its own lifecycle. Revocation in one store does not propagate to earlier copies.

## Isolation and external tools

| Boundary | Enforced behaviour | Evidence |
|---|---|---|
| Files | Relative paths stay inside one role's directory. Text tools read, write, update and delete Markdown or plain text. Python has separate bounded source tools. | [Workspace](src/nlp_agents/workspace.py) |
| Explicit hand-off | An owner publishes a snapshot with permitted recipients. Import checks the digest, suffix and destination. A transfer never runs the file. | [Runtime](src/nlp_agents/team.py) |
| Python | A disposable non-root Docker container mounts only the caller's workspace. The root filesystem is read-only. Network and extra capabilities are disabled. Unattended execution also mounts the workspace read-only. | [Sandbox](src/nlp_agents/sandbox.py) |
| Research | A host service performs bounded searches and page retrieval. It checks addresses and redirects and charges a persistent request budget. Source-only trials disable it. | [Research tests](tests/test_web_research.py) |
| Git | A separate bare repository holds selected files. A push preview fixes the commit, branch and remote. Credentials remain on the host. | [Recorded GitHub transfer](docs/evidence/git_transport_check.md) |
| Model | Live calls require explicit permission. A saved model and route must match on resume when recorded. Both verified school deployments check the returned model. | [Provider tests](tests/test_course_gateway.py) |

The default Docker limits are 128 MiB of memory, half a CPU, 64 processes, a 16 MiB temporary filesystem and a ten-second execution timeout. The image must exist locally. The host account can inspect local data. The workbench is intended for a trusted operator on loopback. These controls do not make it a public multi-user service.

The fund team's second task explicitly requested browser slides. Its [renderer](src/nlp_agents/slides.py) is enabled per task and consumes plain text. No general Office or PDF workflow is needed.

## Evidence and verification

The [evaluator](src/nlp_agents/evaluation.py) checks the saved scenario, status transitions, human evidence and event times. It reports delivery, acceptance, subtask returns, review outcomes, time coverage, intervention, memory lookups, tool discrepancies and usage. Missing tasks stay in the denominator. The compact JSON export omits dialogue and private file paths. The [release verifier](experiments/verify_release.py) checks the independent file records without executing submitted programs.
