> 归档说明：本报告读取已有会话生成，不是重新运行六任务。生成时 HEAD 为 261e78c，包含随后提交的工作树指标修复；对应 evaluation.py SHA-256 为 `b7c7e32b03ee55e8a7ba2e3d4f002f227b0d4588b3bbe104be07ea06d0dbb13e`。本机绝对路径已替换为变量；原始 session/私聊保留在忽略目录，不上传。

# Mid-test Six-Task Report

Generated: `2026-11-17T09:02:01.766769+00:00`
External scenario directory: `$COURSE_MATERIALS/mid-test` (read-only).
Report code: `261e78c1b897952b5b54a8ca9b9e898ff936dd77` (git_rev_parse) — this is the current report checkout, not necessarily the code used for a historical session.

**This is a local harness report, not an official quality benchmark or model capability claim.**

## Rates

- Completion rate (accepted / 6): **6 / 6** (100.0%)
- Evaluated-only rate (accepted / evaluated tasks): **6 / 6** (100.0%)
  Evaluated tasks are tasks with a session and a recorded run status other than NOT_RUN. Missing tasks are never removed from the accepted/6 rate.
- Subtask acceptance rate: **unavailable** — Only delegation events exist; no subtask acceptance definition.
- Subtask delivery proxy (automatic event-log match; not human-verified success): **12 / 12** (100.0%); unmatched delegations=0, ignored completions=0.

## Status counts

| Status | Count |
| --- | --- |
| ACCEPTED | 6 |
| REJECTED | 0 |
| UNREVIEWED | 0 |
| FAILED | 0 |
| TIMEOUT | 0 |
| BUDGET_EXHAUSTED | 0 |
| WAITING_HUMAN | 0 |
| RUNNING | 0 |
| NOT_RUN | 0 |

## Task results

| Scenario | Task | Status | Delivered | Verdict | Wall (s) | Human wait (s) | Source fingerprint |
| --- | --- | --- | --- | --- | --- | --- | --- |
| scenario_1_software_engineering | 1 | **ACCEPTED** | True | accepted | 67395.417186 | 3211.325948 | `e33a08d3cfe59e3010f69a5cc6cdabd3917c1a5b744d896dbb4b1cbfce7a1de8` |
| scenario_1_software_engineering | 2 | **ACCEPTED** | True | accepted | 516.211243 | 124.851916 | `5712b47d2b13f3fdd4630cff0ef590d10da7a77d868cc3e5807dbf2d8067934b` |
| scenario_2_newsroom | 1 | **ACCEPTED** | True | accepted | 737.296410 | unavailable | `87a14c0d014df30bcdbe9efdcb0c2fe922dc31e991884d12f54eb1b77a71f34a` |
| scenario_2_newsroom | 2 | **ACCEPTED** | True | accepted | 1109.267227 | 61.570339 | `88795ae0a5475f6dcfb54062c5678495692845c42d5886247ce260ddac21516d` |
| scenario_3_securities_fund | 1 | **ACCEPTED** | True | accepted | 12888.295468 | 1861.259538 | `250fd0c5b76a31a885db8ebb7885c50a7e373d56089dc85eac9036d89b1b603d` |
| scenario_3_securities_fund | 2 | **ACCEPTED** | True | accepted | 2709.112231 | unavailable | `4cf68f67cf661652b10a06d8f69d86af858b0623ce9be2663977cfb962145c23` |

## Scenario details

### `scenario_1_software_engineering`

- Title: Scenario 1: Software Development Team
- Source folder: `scenario_1_software_engineering 2`
- Source fingerprint: `784bd8835d1d7b2debcbfcef66de5e04fec6477361ea109edcf388cf6597f7df`
- Session path: `$REPO_ROOT/runs/midtest-live/software-session/session.json`
- Session id: `95c13a0f6232459d84d56af671fd9ff2`
- Provider: `school` (live)
- Model label: unavailable (not recorded)
- Historical run code: `95a73e0f840dc84fa0a46712209e847f3566cf5e` (git_rev_parse)
- Requests: 55 / 55; steps: 55 / 80; events: 200; dialogue messages: 110
- Session active step time: 286.124268 s (no per-task active time is invented from this total)
- Human wait: 3336.177864 s; ongoing: 0.000000 s
- Usage: prompt=673828, completion=50745, total=724573, unknown_calls=0

Artifacts:

- `dev`: text files=1; HTML exports=0
- `lead`: text files=2; HTML exports=0
- `qa`: text files=1; HTML exports=0
- `release`: text files=0; HTML exports=0

Tasks:

- Task `1`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-16T07:53:42.197810+00:00; terminal=2026-11-17T02:36:57.614996+00:00; wall=67395.417186 s
  Acceptance evidence: Coordinator technical acceptance under user-delegated review: packaged source SHA256 c75eff0604f70505a8cf4956050cf852a6d07f193d4e1c69a41d12cb5b9d30fe passed 9/9 real isolated Docker checks, including overlap, adjacent booking, cancellation/history and concurrent race prevention. QA executed corrected tests after coordinator feedback; actual tool output ALL CORE CHECKS PASSED. README and reproducible acceptance script included. Local CLI MVP; no shared web UI/auth. Assisted development, not blind quality score.
- Task `2`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-17T02:38:19.144448+00:00; terminal=2026-11-17T02:46:55.355691+00:00; wall=516.211243 s
  Acceptance evidence: Coordinator assisted technical acceptance: original HKGAI delivery rejected for KeyError font-family in real HTML rendering; dsh/DeepSeek repaired CSS interpolation, visible cancellation rate and HTTP400. Original source preserved; explicit repair event and updated workspace hashes. Repaired dashboard SHA256 78391b676ddfb641233806817d1e84328b0c297fc99cece875c978071b781478 passed9 real Docker check groups: actual records, utilisation, hourly occupancy, date filters, empty data, HTTP charts, invalid400 and actual cancellation refresh. Task1 source unchanged. Not autonomous/blind benchmark or official grade.

### `scenario_2_newsroom`

- Title: Scenario 2: Newsroom
- Source folder: `scenario_2_newsroom 2`
- Source fingerprint: `a645e1f1af44e088bcea2e04fb42616c002a05ffbe6428dc1d3c66d9b5efa38d`
- Session path: `$REPO_ROOT/runs/midtest-live/newsroom-session/session.json`
- Session id: `b6352d8b9d024fa6b402699cd69cd011`
- Provider: `school` (live)
- Model label: unavailable (not recorded)
- Historical run code: `d869172511ad6a846f096f10bfab9403998ba0ec` (git_rev_parse)
- Requests: 67 / 68; steps: 67 / 96; events: 235; dialogue messages: 96
- Session active step time: 283.623715 s (no per-task active time is invented from this total)
- Human wait: 61.570339 s; ongoing: 0.000000 s
- Usage: prompt=673486, completion=43880, total=717366, unknown_calls=0

Artifacts:

- `chief_editor`: text files=1; HTML exports=0
- `editor`: text files=3; HTML exports=0
- `fact_checker`: text files=2; HTML exports=0
- `reporter`: text files=4; HTML exports=0

Tasks:

- Task `1`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-17T03:20:57.857374+00:00; terminal=2026-11-17T03:33:15.153784+00:00; wall=737.296410 s
  Acceptance evidence: Coordinator editorial acceptance, not official/blind score: official HKUST news release dated2026-07-14, Provost HAIC and 2026-27 curriculum independently read and matched against final editor article. Confirmed cohort2026/27 onward including current freshmen, 6=3+3 structure, dates/limitations, attributed short quote, cross-school choices; channels link to actual article. One news story with two adapted drafts, no sending/publication. Task is desk reporting, not interviews. Coordinator corrected cohort, channel and attribution issues; chief/reporter/editor acted, fact_checker had no model turn. Article artifact and original dialogue retained.
- Task `2`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-17T03:34:24.047047+00:00; terminal=2026-11-17T03:52:53.314274+00:00; wall=1109.267227 s
  Acceptance evidence: Coordinator evidence-based editorial acceptance after substantive corrections, not official/blind benchmark: final reporter article SHA256789389beafb477693ec12d3eb81b7c14afe6bc449a44d7927723bc5b7746793f matched primary 2023/2026 research abstracts,2025BFI working-paper page and currentTurnitin guide. Balanced conditional detection capability vs general standalone claim; reliability not certainty; AI use not automatically misconduct.160-document classes/1163 no-ground-truth flagging units correct; hypothetical1000-paper base-rate math verified45trueAI+95humanflags. Source dates/read depth and absence of new experiments explicit. Coordinator supplied research leads, budget/cap guidance and verdict corrections; fact_checker/reporter/chief actually contributed. Validated private sourcing lesson retrieved in normal reporter Task2 context, no gain claim.

### `scenario_3_securities_fund`

- Title: Scenario 3: Securities Investment Fund Team
- Source folder: `scenario_3_securities_fund 2`
- Source fingerprint: `d8b52b1127f8b0bef3b23a6a89d5884bb07c3ca59db4844b0c1abf6e7e10144c`
- Session path: `$REPO_ROOT/runs/midtest-live/fund-session/session.json`
- Session id: `22a5ed29a0d246e9a2aedff4932e5d7a`
- Provider: `deepseek` (live)
- Model label: unavailable (not recorded)
- Historical run code: `6aa7873a77085fe794fd9fdabb477149d9b13d93` (git_rev_parse)
- Requests: 64 / 64; steps: 64 / 96; events: 240; dialogue messages: 96
- Session active step time: 276.045984 s (no per-task active time is invented from this total)
- Human wait: 1861.259538 s; ongoing: 0.000000 s
- Usage: prompt=966254, completion=35691, total=1001945, unknown_calls=1

Artifacts:

- `fund_manager`: text files=3; HTML exports=0
- `marketing`: text files=2; HTML exports=1
  - HTML `semi_deck_2026-11-17.html` task `2` sha256 `c216cc3b84d7de7aeb6f009b2ede3bf6ab6ee99734e73f3a0626e5c87dd1866c` exists=True hash_matches=True
- `research`: text files=2; HTML exports=0
- `risk`: text files=2; HTML exports=0

Tasks:

- Task `1`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-17T03:50:09.266593+00:00; terminal=2026-11-17T07:24:57.562061+00:00; wall=12888.295468 s
  Acceptance evidence: Coordinator assisted course-simulation acceptance, not personal advice or blind benchmark. User confirmed5+y/medium risk/diversified ETFs/cash. Finalsingle version50%SPTM/10%SPDW/10%BIL/30%HKDcash; nominalHKD1m, equities60%; demonstration equitycap60/cashfloor20 explicitlynotuniversal risk standard. Independently verified issuer grossER0.03/0.03/0.1352%; static feesHKD315.20 and totals/stress880000,790000,700000 correct. Links, USD/HKD7.80 assumption, currencies, taxesunassessed and limitations stated; unsupportedBND/alternative removed. Coordinator corrected100x amounts, missing principal, FX addition, classification and sourceclaims; research/risk/manager acted, marketingnotyet. Flash plus1explicitProprobe; HTTP400 and12-&gt;13protocolretry retained, unknownusage1. No trades/publication.
- Task `2`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-17T07:29:47.733912+00:00; terminal=2026-11-17T08:14:56.846143+00:00; wall=2709.112231 s
  Acceptance evidence: Coordinator assisted analytical/browser acceptance, not official benchmark or validated forecast. Latest10slide HTML SHA256c216cc3b84d7de7aeb6f009b2ede3bf6ab6ee99734e73f3a0626e5c87dd1866c rendered from MD by task-scoped tool. Chromium file:// verified initial/arrowright/arrowleft/Next/end-disabled/pagecount10, no automatic external resources; actual first/last screenshots inspected readable. TSMC monthly/cumulative values, NVIDIA fiscalQ2FY27, Micron reported/guidance and ASML reported/management guidance matched primary evidence. Timecutoff2026-11-17~07:38UTC; later statements conditional, not fictional Decemberfacts. Company-vs-industry, margin causality, customer concentration and BISannouncement-only limits clarified; full source URLs and scope gaps visible. Research/risk/marketing/manager contributed, extensive coordinator correction disclosed. Outputlimit call40 retained and explicitly retried; no newfrontend or trades.

## Aggregate metrics

- Unique sessions: 3; requests: 186 / 187; steps: 186 / 272
- Unique-session human wait: 5259.007741 s; ongoing: 0.000000 s (each session is counted once even when it ran two tasks)
- Usage across unique sessions: prompt=2313568, completion=130316, total=2443884, unknown_calls=1 (unknown stays unknown rather than becoming zero)

## Metric definitions and limitations

- Accepted status comes only from an explicit human `accept-task` verdict.
- Delivered but not reviewed is UNREVIEWED; `finish_task` never becomes success.
- Subtask delivery proxy matches deduplicated delegation events to later `subtask_completed` events by root task, parent, and child; it is not human-verified subtask success.
- Missing sessions or never-started tasks are NOT_RUN, not failures.
- Per-task active time is unavailable because only a session-level timer exists.
- Human wait uses actual request/reply event timestamps; ongoing waits are separate.
- Artifact paths are relative workspace paths; only hashes/existence are reported.
- Private dialogue content is not included by default.
- These are local harness verdicts, not official course scores.
