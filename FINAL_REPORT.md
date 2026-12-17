# What does a completed agent task mean?

**ARIN5202 / MAIE5221 · Go8Team · Final project report · 17 December 2026**

[GitHub repository](https://github.com/handsomeboy233/5202nlp) · [System design](ARCHITECTURE.md) · [Commit history and contributions](docs/contributions.md) · [Run the offline example](README.md#run-the-two-task-example)

## Findings

The platform delivered all **six mid-test tasks** in three two-task sessions. All six have local human acceptance records. Specialist agents returned **17 of 17 assignments**, including a developer delegating to a release manager. The six task durations totalled **55 min 58.54 s**, including approval waits. Operators intervened throughout the run.

On the **one assigned classroom case**, the system delivered a fact-check and a reply in **168.32 s**. Two later attempts with mandatory peer review ran out of requests. Both December 17 HKGAI runs finished with two reviewer approvals. The first missed a disclosure. The second satisfied the file checks but overstated what the figures proved. The most useful distinction in these results is between returning a file, meeting explicit constraints and establishing that the contents are correct.

## Method and scope

The [mid-test release](https://canvas.ust.hk/courses/73253/modules/items/1916529) supplied three teams of four roles. Within a team, task 2 continued the same session as task 1. The principal results below use the November 26 paired run, with distinct task IDs and preserved release commits. Earlier development runs remain in the [experiment log](docs/performance_report.md). Their requests and scores are excluded from this table.

The final evaluation section covers **Student Hall Housing Fact-Check**, classroom package 4, assigned on November 25. A review of the [course specification](https://canvas.ust.hk/courses/73253/discussion_topics/648693), announcements, modules, files and assignment page through December 17 found no separate closed test package. This limits the scope of any claim about unseen work. Later trials reuse this one case. The role prompts match, and the body matches after normalising classroom copy artefacts. The replay suite maps task 4 to position 1. An unused second slot in the classroom interface carried no assigned task.

The [evaluator](src/nlp_agents/evaluation.py) measures four outcomes independently.

| Measure | Numerator | Denominator |
|---|---|---|
| Task delivery | Tasks that reached delivery, including later rejections | All declared tasks, including missing runs |
| Human acceptance | Tasks with an explicit recorded acceptance | All declared tasks |
| Subtask return | Assignments with a matched completion or text return | All distinct delegations |
| Subtask acceptance | Assignments accepted with evidence by the parent or a human | All delegations, with the rate left unavailable if none were reviewed |

Elapsed time starts at assignment and ends at delivery. A stopped trial reports time to the stop. Waiting stays in the total. A sum of task durations need not equal a single uninterrupted session. Reviewers judge a specific set of file hashes. Their votes count separately from human verdicts.

## Mid-test results

The recorded runtime revision was `f51d1d4`. It used the DeepSeek provider. The historical sessions did not retain the exact deployment name. Each row below has one delivery and one local acceptance. The final column identifies the task's output repository, distinct from the platform's development history.

| Task | Returned / assigned | Calls | Elapsed (s) | Approval wait (s) | Release |
|---|---:|---:|---:|---:|---|
| Software 1 · booking CLI | 3/3 | 97 | 462.555 | 60.823 | `032eff82d` |
| Software 2 · utilisation dashboard | 3/3 | 181 | 1,473.472 | 45.479 | `1818255cd` |
| Newsroom 1 · multi-channel campus story | 4/4 | 57 | 274.260 | 17.557 | `d2380de9e` |
| Newsroom 2 · detector fact-check | 2/2 | 33 | 583.696 | 46.279 | `8e402f19e` |
| Fund 1 · simulated proposal | 3/3 | 52 | 320.422 | 57.486 | `4c75bbf6a` |
| Fund 2 · semiconductor briefing | 2/2 | 40 | 244.139 | 73.292 | `2098019bd` |
| **Total from unrounded durations** | **17/17** | **460** | **3,358.545** | **300.916** | **6/6 delivered** |

The [aggregate record](docs/results/mid-paired.json) shows 15,809,214 tokens. Operators approved 6 of 14 requests, rejected 8, sent 12 group and 2 private follow-ups, and increased two budgets. Five tasks finished within 12 minutes. The dashboard alone took 43.9% of the summed time. A check based only on explicit tool completions would have counted 15/17. The [role-level trace](docs/results/mid-returns.json) recovers both text returns. The parents accepted all 17. No independent human subtask verdict was recorded.

### What the initial review missed

**Overnight reservations.** A Monday 22:00 to Tuesday 10:00 booking should contribute 120 minutes to Tuesday's 08:00–20:00 working window. The original dashboard reported zero. The [separate maintenance build](experiments/booking_regression/README.md) splits intervals at local midnight and clips each day's usage to working hours. It passed six calendar, database and HTTP checks, Chromium interactions and 41 revised contract tests. The original QA script had 12 passes, 2 failures and 27 errors, including incorrect test assumptions. The frozen release and its verdict remain unchanged.

**Incorrect tool status.** Of 483 tool events, 352 could be uniquely paired with retained replies. At least 34 errors had been marked successful, including 23 timeouts and one other nonzero exit. The other 131 events remain unverified. The current runtime checks the underlying tool payload. The evaluator reports historical discrepancies separately.

**Evidence coverage.** The original verdicts predate per-acceptance file snapshots. The evaluator therefore flags 48 unverified source entries across six tasks. The HTML export hash matches. The [release index](docs/results/release-index.json) permits an independent check of the 28 files in those six Git trees. That check establishes which files are in the released commits. It cannot reconstruct every intermediate workspace at review time.

## Final evaluation on the assigned classroom case

The task required a 400–500 word article and a standalone answer of at most 120 words, based solely on four supplied mock sources. Research and Git tools were off. The counting convention below includes headings and table content. It counts whitespace-separated fields containing an English letter or digit. The disclosure check looks for the word “mock” in each file. It is a conservative operational check for this task.

| Run and evidence | Delivered | Subtasks returned | Seconds | Calls | Tokens | Article / reply words |
|---|---:|---:|---:|---:|---:|---:|
| [Nov 25 · classroom](docs/results/hall-04.json) | 1/1 | 3/3 | 168.316 | 48 | 440,879 | 553 / 113 |
| [Dec 13 · lead alone](docs/results/hall-04.json) | 1/1 | None assigned | 28.846 | 6 | 29,741 | 426 / 89 |
| [Dec 13 · review](docs/results/hall-04-review.json) | 0/1 | 1/3 | 308.701 | 18 | 111,474 | 391 / 98 |
| [Dec 14 · capped review](docs/results/hall-04-review-retest.json) | 0/1 | 0/1 | 41.621 | 10 | 48,649 | 420 / 90 |
| [Dec 17 · HKGAI](docs/results/hall-hkgai.json) | 1/1 | 2/2 | 26.767 | 15 | 85,254 | 409 / 94 |
| [Dec 17 · HKGAI with file rules](docs/results/hall-hkgai-rules.json) | 1/1 | 2/2 | 19.313 | 12 | 59,884 | 435 / 83 |

**No classroom trial has a recorded human verdict.** For each delivered version the recorded human acceptance count is 0/1 and the verdict is pending. Both stopped rows show draft lengths. The table compares configurations on a previously seen prompt, with different budgets, models, interventions and code versions. It cannot isolate a causal speedup.

The classroom team used DeepSeek and spent 33.056 s waiting for clarification. The user left the audience and verdict scale to the newsroom. Its editor counted only the body, obtaining 405 whitespace fields. The complete document exceeded the upper bound. The first December replay took 28.846 s, used no specialists and omitted the mock disclosure in the reply. The December 13–14 replays used the HKUST deployment `deepseek/deepseek-v4-flash`. One reviewer tried to read a different role's private files and delegated the check again. Only one of two votes arrived before the 18-call limit. With ten calls, the lead requested review too late for either reviewer to start. These failures motivated the read-only review packet and a budget check before the next model call.

Both December 17 runs used the [corrected HKGAI route](https://canvas.ust.hk/courses/73253/discussion_topics/663770) and verified `t2_hkgai-v3_fp8_1m_e7` on every response. Both began with empty memory, an 18-call limit, a 4,096-token response cap and a 75 s timeout. The first replayed one original clarification and received two approvals despite the missing disclosure. In the second, the file check stopped a 371-word draft before distribution. The new article labelled the material correctly, yet described offers as accommodation and inferred a selection rule for late applicants.

### Assisted revision, excluded from the trial comparison

A development assistant provided two rounds of editorial feedback on a copy. At 18 calls, the lead had stored a candidate lesson but had not requested fresh review. The operator increased the cap to 24. After call 21, only three turns remained. The runtime paused. The operator explicitly queued the two predefined files, the reviewers each approved the new hashes, and the lead delivered. The [event accounting](docs/results/hall-assisted-revision.json) shows **12 additional calls and 125,092 additional tokens**. The 24-call total includes the first 12. Elapsed time from reopening was 623.204 s including development pauses. The three active intervals totalled 32.108 s.

The revised 452-word article and 73-word reply both disclose the simulation. The four offer rates are 2,400/2,400 = 100%, 120/300 = 40%, 3,100/5,000 = 62% and 250/400 = 62.5%. An offer gives no occupancy count. The guarantee covers the first year only for first-year undergraduates applying by 15 June. The Year 2 reader falls outside it. The sources give no selection method for late applicants. These checks explain why the edited files are more defensible even though both versions received identical peer votes.

## What changed in private memory

The paired mid-test left no stored lessons in the inspected role stores. Those 460 calls predate per-call retrieval logging. The classroom chief editor proposed one word-count lesson. The assisted revision produced a second candidate about exact rates and evidence limits in a separate store. Both remain candidates. Across the latter session's 24 logged contexts there were zero retrieved lessons.

An earlier November 17 newsroom session recorded a reporter proposing a date-attribution lesson. After the source task was accepted and the lesson validated, the same reporter retrieved it during task 2. Four small paired diagnostics examined whether retrieval changed answer quality.

| Paired check | Without memory | With memory | Observation |
|---|---:|---:|---|
| [Nov 17 · publication dates](docs/evidence/memory_probe.md) | 3/3 | 3/3 | The original instructions already defined the date fields |
| [Nov 25 · cross-session date labels](docs/performance_report.md#2026-11-25-更新) | 0/3 | 0/3 | All three memory lookups hit. Both conditions failed the strict whole-answer check |
| [Standalone disclosures](docs/results/reply-memory.json) | 2/4 | 3/4 | Two improvements, one new false disclosure |
| [Numerical transfer](docs/results/hkgai-transfer.json) | 4/4 | 4/4 | Same answers, 296 additional tokens |

The disclosure experiment used an authored lesson. The numerical experiment transcribed the agent's general lesson into a temporary team, replacing case evidence with a synthetic description. Candidate transfer copied zero records. Simulated validation enabled one same-role import. Repeating the import copied nothing. Other roles, an unrelated query and the revoked record produced no hits. [The script](experiments/memory_transfer_probe.py) fixed the cases and scoring before the paired calls. A [stopped first attempt](docs/results/hkgai-transfer-stopped.json) and a separate HTTP 400 diagnostic had unknown usage. Omitting the empty tool array fixed the text-only route. The eight scored HKGAI calls used 2,154 tokens. Each condition ran once per case. These results support selective reuse and explicit revocation. They provide limited evidence of quality gains.

## Reproduction and attribution

The [offline rehearsal](examples/team_demo.py) uses scripted decisions with real routing and storage. Run `python3 -I -S experiments/verify_release.py --artifacts artifacts` from the extracted submission before modifying the evidence directories. The [verification notes](docs/verification.md) document tests and live configuration. The submission omits API credentials, private transcripts and instructor input packs.

Go8Team has one student contributor, recorded in Git as `YuesaQie`. AI assistance was used for development, testing, editing and documentation. The project conversations and scored research runs reported here used DeepSeek or HKGAI. An earlier, separate development branch used 18 GPT calls on synthetic diagnostics. Those prompts, responses and settings were excluded from the main line and the course results. The [commit screenshots](docs/contributions.md) document the development sequence. Runtime-generated release commits carry a separate bot identity.
