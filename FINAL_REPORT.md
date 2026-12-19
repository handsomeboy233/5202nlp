# Multi-agent collaboration from assignment to verified delivery

**ARIN5202 / MAIE5221 · Go8Team · Final project report · 20 December 2026**

[LaTeX source](FINAL_REPORT.tex) · [Build the PDF](#build-the-pdf) · [GitHub repository](https://github.com/handsomeboy233/5202nlp) · [System design](ARCHITECTURE.md) · [Commit history and contributions](docs/contributions.md) · [Run the offline example](README.md#run-the-two-task-example)

## Findings

The platform delivered all **six mid-test tasks** in three two-task sessions. All six have local human acceptance records. Specialist agents returned **17 of 17 assignments**, including a developer delegating to a release manager. The six task durations totalled **55 min 58.54 s**, including approval waits. Operators intervened throughout the run.

For **Go8Team’s final test**, the classroom system delivered an article and a reply in **168.32 s**. The article exceeded the requested length. The independent HKGAI replay on December 17 delivered both files in **21.19 s**, met both word limits and labelled the mock sources. Two specialist agents approved the files. Both missed an inference about occupancy that the offer figures could not support.

| Measured outcome | Mid-test | Final test in class | Dec 17 replay |
|---|---:|---:|---:|
| Overarching tasks delivered | 6/6 (100%) | 1/1 (100%) | 1/1 (100%) |
| Delegations returned | 17/17 (100%) | 3/3 (100%) | 2/2 (100%) |
| Delegations accepted by a parent | 17/17 | 3/3 | 2/2 |
| Tasks with recorded human acceptance | 6/6 | 0/1, pending | 0/1, pending |
| Assignment to delivery, including waits | 3,358.545 s total | 168.316 s | 21.190 s |
| Model requests | 460 | 48 | 11 |

The two final-test columns cover the same assignment. The classroom run is the first exposure. Subsequent runs measure behaviour on a known case. None of the acceptance figures represents a course grade.

The [December evaluation](#december-evaluation) covers ten questions, including the same classroom task. New teams delivered 2/10, 3/10 and 3/10 tasks across three batches before any operator help. **On question 04 the second batch delivered a 440-word article and a 104-word reply in 22.46 seconds.** With help, the other seven teams from the second batch later completed their tasks on saved copies.

## Method and scope

The [mid-test release](https://canvas.ust.hk/courses/73253/modules/items/1916529) supplied three teams of four roles. Within a team, task 2 continued the same session as task 1. The principal results below use the November 26 paired run, with distinct task IDs and preserved release commits. Earlier development runs remain in the [experiment log](docs/performance_report.md). Their requests and scores are excluded from this table.

The final test uses [package 4, Student Hall Housing Fact-Check](https://drive.google.com/drive/folders/1KLm-Z_zqnuJiW_HnRN_EnsBa34VfHTCT), issued to Go8Team for the [November 25 presentation](https://canvas.ust.hk/courses/73253/discussion_topics/659120). The folder contains one role file and one assignment. The [input record](docs/results/hall-04.json) gives their SHA-256 digests. All four role prompts match the classroom run. Its pasted task text matches after normalising copy artefacts. In the [replay script](experiments/final_case.py), only the Markdown title changes from task 4 to local position 1. The fenced task text is byte-identical. An unused classroom slot carried no assignment. The classroom result has one task in its denominator. We report the ten-question evaluation released in December separately.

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

## Final test and same-case replays

The task required a 400–500 word article and a standalone answer of at most 120 words, based solely on four supplied mock sources. Research and Git tools were off. The counting convention below includes headings and table content. It counts whitespace-separated fields containing an English letter or digit. The disclosure check looks for the word “mock” in each file. It is a conservative operational check for this task.

| Run and evidence | Delivered | Subtasks returned | Seconds | Calls | Tokens | Article / reply words |
|---|---:|---:|---:|---:|---:|---:|
| [Nov 25 · classroom](docs/results/hall-04.json) | 1/1 | 3/3 | 168.316 | 48 | 440,879 | 553 / 113 |
| [Dec 13 · lead alone](docs/results/hall-04.json) | 1/1 | None assigned | 28.846 | 6 | 29,741 | 426 / 89 |
| [Dec 13 · review](docs/results/hall-04-review.json) | 0/1 | 1/3 | 308.701 | 18 | 111,474 | 391 / 98 |
| [Dec 14 · capped review](docs/results/hall-04-review-retest.json) | 0/1 | 0/1 | 41.621 | 10 | 48,649 | 420 / 90 |
| [Dec 17 · HKGAI](docs/results/hall-hkgai.json) | 1/1 | 2/2 | 26.767 | 15 | 85,254 | 409 / 94 |
| [Dec 17 · HKGAI with file rules](docs/results/hall-hkgai-rules.json) | 1/1 | 2/2 | 19.313 | 12 | 59,884 | 435 / 83 |
| [Dec 17 · independent HKGAI replay](docs/results/hall-hkgai-independent.json) | 1/1 | 2/2 | 21.190 | 11 | 58,160 | 418 / 79 |

**No classroom trial has a recorded human verdict.** For each delivered version the recorded human acceptance count is 0/1 and the verdict is pending. Both stopped rows show draft lengths. The table compares configurations on a previously seen prompt, with different budgets, models, interventions and code versions. It cannot isolate a causal speedup.

The classroom team used DeepSeek and spent 33.056 s waiting for clarification. The user left the audience and verdict scale to the newsroom. Its editor counted only the body, obtaining 405 whitespace fields. The complete document exceeded the upper bound. The first December replay took 28.846 s, used no specialists and omitted the mock disclosure in the reply. The December 13–14 replays used the HKUST deployment `deepseek/deepseek-v4-flash`. One reviewer tried to read a different role's private files and delegated the check again. Only one of two votes arrived before the 18-call limit. With ten calls, the lead requested review too late for either reviewer to start. These failures motivated the read-only review packet and a budget check before the next model call.

The three December 17 trials used the [corrected HKGAI route](https://canvas.ust.hk/courses/73253/discussion_topics/663770) and verified `t2_hkgai-v3_fp8_1m_e7` on every response. All began with empty memory, an 18-call limit, a 4,096-token response cap and a 75 s timeout. The first replayed one original clarification and received two approvals despite the missing disclosure. In the second, the file check stopped a 371-word draft before distribution. The new article labelled the material correctly, yet described offers as accommodation and inferred a selection rule for late applicants.

### Independent replay after the review changes

We fixed the [protocol and runner](https://github.com/handsomeboy233/5202nlp/commit/a9b06c1aef45e4791c987d238e6eb175cb833e56) before this single trial. The lead and reviewers received general instructions to check denominators, rounding and the scope of the evidence. They had no earlier answers, imported lessons or operator replies. The lead used nine turns. The fact-checker and editor each used one. The reporter received no assignment. The runtime blocked a 396-word draft, routed the corrected files for review and recorded two parent acceptances. All eleven responses matched the requested model. Input and output usage were 53,351 and 4,809 tokens.

Compared with the classroom run, delivery took **147.126 s less** (87.41%) and used 37 fewer calls. Removing the original clarification wait leaves a difference of 114.070 s (84.33%). The new run took 1.877 s longer than the preceding HKGAI file-rule trial despite using one fewer request. A single replay with different prompts, runtime, provider and waiting time cannot establish a general speed advantage.

**Content audit.** Both files clearly mark the sources as mock. The article quotes the broad headline and the narrower promise, gives a verdict and addresses the Year 2 example. All four offer percentages are exact. Three claims still go beyond the evidence.

1. Subtracting 3,100 offers from 5,000 applications establishes 1,900 applicants without an offer. It does not establish where they lived.
2. Application counts cannot establish the share of the entire university population covered by a guarantee.
3. The proposed description extends the other groups' selection rules to late first-year applicants. The sources give this group's counts only.

Both reviewers checked the arithmetic. They approved the interpretation as well. The two approvals therefore provide evidence of a completed review process, while independent reading remains necessary for factual accuracy.

### Assisted revision, excluded from the trial comparison

A development assistant provided two rounds of editorial feedback on a copy of the **12-call file-rule trial**. At 18 calls, the lead had stored a candidate lesson but had not requested fresh review. The operator increased the cap to 24. After call 21, only three turns remained. The runtime paused. The operator explicitly queued the two predefined files, the reviewers each approved the new hashes, and the lead delivered. The [event accounting](docs/results/hall-assisted-revision.json) shows **12 additional calls and 125,092 additional tokens**. The 24-call total includes the first 12. Elapsed time from reopening was 623.204 s including development pauses. The three active intervals totalled 32.108 s.

The revised 452-word article and 73-word reply both disclose the simulation. The four offer rates are 2,400/2,400 = 100%, 120/300 = 40%, 3,100/5,000 = 62% and 250/400 = 62.5%. An offer gives no occupancy count. The guarantee covers the first year only for first-year undergraduates applying by 15 June. The Year 2 reader falls outside it. The sources give no selection method for late applicants. These checks explain why the edited files are more defensible even though both versions received identical peer votes.

## December evaluation

The [December 18 release](https://canvas.ust.hk/courses/73253/discussion_topics/663962) contains [ten standalone cases](https://drive.google.com/drive/folders/1lvQ6wbufW-P9-nSQL7vS7VwX12oHaQSJ). Both [input digests](docs/results/evaluation-inputs.json) for 04 match the original hall assignment. The [submission clarification](https://canvas.ust.hk/courses/73253/discussion_topics/663964) makes the other nine questions optional. In the ZIP, open `OPEN_FIRST.html` for the classroom example or `evaluation/README.md` to see each conversation and the resulting files.

The [runner](experiments/evaluation_case.py) opened a fresh session for every case in each batch. Each team received four individual role prompts, then only the task block from the requester. No role retrieved an earlier lesson. The teams used the [updated deployment](https://canvas.ust.hk/courses/73253/discussion_topics/663942) `t2_deepseek-v4-1-flash-1017_fp8_1m` through HKGAI, with web and Git tools disabled. No requester supplied an answer or verdict. We kept the applications offline and the two financial exercises wholly simulated.

### First and second batches

The times include every task up to delivery or its recorded stop. The last column lists separate follow-up work. A plus sign indicates extra model calls on a saved copy. The first two batches cover the same ten assignments.

| Question | First batch | Calls | Seconds | Second batch | Calls | Seconds | Follow-up |
|---|---|---:|---:|---|---:|---:|---|
| 01 · Equipment loans | Truncated | 8 | 54.36 | Token limit | 36 | 136.49 | Handoff, +19 |
| 02 · Expense claims | HTTP 500 | 6 | 27.71 | Token limit | 29 | 207.63 | Handoff, +19 |
| 03 · Campus access | Review limit | 25 | 150.70 | Truncated | 8 | 68.01 | Retry, +9 |
| 04 · Hall offers | Delivered | 14 | 64.56 | Delivered | 6 | 22.46 | Rates checked |
| 05 · Tuition | Token limit | 27 | 197.90 | Token limit | 28 | 217.44 | Review, +4 |
| 06 · Withdrawals | Truncated | 1 | 31.10 | Token limit | 17 | 250.91 | Review, +18 |
| 07 · Workshops | HTTP 500 | 20 | 102.32 | Token limit | 29 | 162.81 | Handoff, +12 |
| 08 · Lost property | Token limit | 26 | 111.05 | Token limit | 27 | 141.48 | Handoff, +9 |
| 09 · Reusable cups | Delivered | 16 | 96.75 | Delivered | 9 | 61.48 | GHG checked |
| 10 · Clinic fees | Idle | 19 | 117.55 | Delivered | 11 | 41.54 | Fees checked |
| **Total** | **2/10** | **162** | **954.02** | **3/10** | **200** | **1,310.24** | Separate |

In [the first batch](https://github.com/handsomeboy233/5202nlp/tree/8906a695d1f0ecee1e2500e7fb1bc5df74a56753), specialists returned 26 of 36 assignments and leads accepted nine. The gateway returned HTTP 500 twice. The 160 matched replies reported 1,598,030 tokens. Truncation stopped two tasks at the 6,144-token response limit. Case 03 lacked the remaining allowance needed for review. In 10, the lead paused with no queued actions because it was still waiting for edits the editor had already supplied.

In [the second batch](https://github.com/handsomeboy233/5202nlp/tree/462c9ff3f51a3addd8a5626ce83bcb3bd831f025), specialists returned 19 of 29 assignments and leads accepted eight. All 200 replies matched the model and reported 2,380,364 tokens. The scheduler kept unfinished parallel work in its queue. Leads could see longer review comments. The response limit for programming and calculations rose to 12,288 tokens and the workflow instructions changed. The comparison cannot isolate the effect of one change.

The runner checked elapsed time (600 seconds) and reported usage (350,000 tokens) before each group of calls. The last group could cross a threshold. Six second-batch teams had files in progress when the token check stopped them. In case 03 one review was truncated, so the runtime discarded the parallel result. The [index](docs/results/evaluation.json) retains these stops and a separate five-case pilot. The interrupted pilot for 09 has two outbound requests with no observed responses.

### The original question under the new deployment

The first two runs of **04** delivered complete files. The first took 14 calls and 64.564 seconds for a 492-word article and 111-word reply. The second took six calls, 27,844 tokens and 22.457 seconds for 440 and 104 words. Both second-batch reviewers approved. The complete files have 449 and 104 whitespace fields including punctuation. Each count is in range.

The second team described a first-year guarantee for applications by June 15. It treated the four rates (100%, 40%, 62% and 62.5%) as offers to applicants. Those records say nothing about who moved in. The Year 2 example is consistent with the allocation policy. The original classroom article and reply remain available for comparison.

The third team delivered a 481-word article and 105-word reply in 17.653 seconds, using 6 calls and 23,175 tokens. Both reviewers approved. Its phrase “a shortfall of 1,900 places” could suggest inadequate capacity. Subtracting 3,100 offers from 5,000 applications gives 1,900 applications without an offer. The mock source provides no occupancy count.

### Third batch with role-specific instructions

In a [third batch](https://github.com/handsomeboy233/5202nlp/tree/22ef294c3288738006133bee638c2caa3802a855), we reduced the tools offered to each role. The developer was asked to publish one application to the lead, tester and release manager. For a text review, the reviewer saw the full task, the latest delegation and the current draft. The event log still preserves earlier drafts and decisions. The two most recent batches had the same role prompts, tasks, time limits and token allowances. We reused these questions while developing the workflow. They cannot measure performance on unseen tasks.

| Third batch | Result at stop | Calls | Seconds | Tokens | Returns |
|---|---|---:|---:|---:|---:|
| 01 · Equipment loans | Token limit | 26 | 114.68 | 374,982 | 0/1 |
| 02 · Expense claims | Token limit | 22 | 107.69 | 355,717 | 0/1 |
| 03 · Campus access | Output truncated | 9 | 67.47 | 49,042 | 3/4 |
| 04 · Hall offers | Delivered | 6 | 17.65 | 23,175 | 2/2 |
| 05 · Tuition | Question pending | 1 | 3.85 | 3,366 | 0/0 |
| 06 · Withdrawals | Output truncated | 19 | 140.30 | 268,006 | 0/2 |
| 07 · Workshops | Token limit | 37 | 189.75 | 360,786 | 3/3 |
| 08 · Lost property | Token limit | 24 | 100.66 | 369,449 | 1/1 |
| 09 · Reusable cups | Delivered | 13 | 60.94 | 100,734 | 2/2 |
| 10 · Clinic fees | Delivered | 8 | 34.03 | 37,837 | 2/2 |
| **Total** | **3 of 10 delivered** | **165** | **837.01** | **1,943,094** | **13/18** |

All 165 responses matched the course model. The developer in 01 rewrote the application and stopped before restoring its command-line entry point. In 02 the developer tested a runnable claims app without handing it over. In 07 all three specialists returned their results. The lead had the program and a guide, yet crossed the token threshold before final delivery. In 03 the second editorial round hit the response limit. The ZIP retains all stops.

In 05, the manager mistook a shortened reminder for an incomplete request and asked about an unspecified phrase. The transport record confirms the full task was present. We subsequently removed the partial duplicate, retained the full request when the history window rotates and made phrase instructions conditional on the file rules. Offline checks with all ten inputs covered both modes before and after history rotation. The table records the run before this fix.

The [first-year calculation](docs/verification.md) also exposed a problem in 06. Both reviewers ran out of output space. The unfinished table applied a 20% decline and then added the usual 4% growth to that same year. The resulting factor was 0.832. Taking the exercise's first-year return as −20% gives 0.80. In that simulation an initial HKD 4,000 a month first falls short in year 20, and the new HKD 3,400 assumption falls short by HKD 44,691.43 in year 25. The second-batch continuation modelled a different amount, HKD 3,200.

We made 52 further calls to the four software drafts in isolated containers. Two calls reproduced the unfinished entry point in 01. The 15 checks on 02 and 16 on 07 covered claim limits, budget boundaries, queue order and attendance. The 19 checks on 08 included an attempted disposal during a dispute. This new version refused the action without changing the file. None of the four teams reached final delivery. In 10 the new social post preserved the insurance exception for exchange students.

The overall count stayed at 3/10, with the same three deliveries as in the second batch. The third batch used 165 calls compared with 200 and used 437,270 fewer tokens. Several failures also happened earlier, so those lower totals do not establish faster completion in general. In 09 the article kept both loss and disuse, although the table’s final note describes the scope of the second analysis too narrowly.

### What changed after the second batch stopped

- **Software.** Later handoffs for 01, 02, 07 and 08 used 59 additional calls and 1,011,906 tokens. We increased the allowance and gave each role concise instructions and a narrower set of existing tools. The submitted `evaluation/checks/finish_rules.py` records that intervention. All four lead copies match the application bytes at the earlier stop. A different copy of 01 received more budget alone. It still stopped after 16 additional calls.
- **Newsroom.** In 03, a retry on a copy raised the output limit to 8,192. The article and post reached delivery after nine additional calls. They preserved uncertainty about the lift outage and the limits of the small poll. In 09, the first two posts shorten “loss or disuse” to loss alone. In the second run of 10, the briefing and table record an exception for exchange students that the post omits.
- **Simulations.** More time for review added four calls on 05 and eighteen on 06. In 05 the table correctly allows for a fee on the forced sale. The text overstates how much of the bill that sale covers. In 06 both reviewers noticed the draft counted an unpaid amount as paid. The revision reduces cumulative payments by HKD 6,751.62 to HKD 1,159,522.13 in the supplied stress scenario.

The seven continuations that reached delivery used 90 extra calls in total. They leave the original outcomes unchanged. Their elapsed time includes idle periods between runs. We also preserved the unsuccessful 16-call branch on 01. No continuation carries a human acceptance.

### Independent checks of delivered files

The course package includes the sandbox runner, standard-library calculations, original programs, a marked patch and the detailed findings in `evaluation/CHECKS.md`. We checked 81 separate process invocations across the four software tasks, using a maintenance copy for 08. We made 27 further invocations on the original 08 program and reproduced its disposal of an item with two pending claims. The separate fix requires the organiser to resolve the claims first.

For the retirement exercise we checked 320 amounts across the first ten years of four scenarios. The displayed values differ from a full-precision calculation by at most one cent. For the cup comparison we distinguished equal emissions from the first strictly lower whole-use count. The latter is 23 uses for ceramic and 121 or 61 for steel under the two washing assumptions. None of these checks assigns a course grade.

## What changed in private memory

The paired mid-test left no stored lessons in the inspected role stores. Those 460 calls predate per-call retrieval logging. The classroom chief editor proposed one word-count lesson. The assisted revision produced a second candidate about exact rates and evidence limits in a separate store. Both remain candidates. Neither the 24 contexts in the assisted session nor the 11 in the independent replay retrieved a lesson. The new checks in the independent replay came from changes to the runtime instructions.

An earlier November 17 newsroom session recorded a reporter proposing a date-attribution lesson. After the source task was accepted and the lesson validated, the same reporter retrieved it during task 2. Four small paired diagnostics examined whether retrieval changed answer quality.

| Paired check | Without memory | With memory | Observation |
|---|---:|---:|---|
| [Nov 17 · publication dates](docs/evidence/memory_probe.md) | 3/3 | 3/3 | The original instructions already defined the date fields |
| [Nov 25 · cross-session date labels](docs/performance_report.md#2026-11-25-更新) | 0/3 | 0/3 | All three memory lookups hit. Both conditions failed the strict whole-answer check |
| [Standalone disclosures](docs/results/reply-memory.json) | 2/4 | 3/4 | Two improvements, one new false disclosure |
| [Numerical transfer](docs/results/hkgai-transfer.json) | 4/4 | 4/4 | Same answers, 296 additional tokens |

The disclosure experiment used an authored lesson. The numerical experiment transcribed the agent's general lesson into a temporary team, replacing case evidence with a synthetic description. Candidate transfer copied zero records. Simulated validation enabled one same-role import. Repeating the import copied nothing. Other roles, an unrelated query and the revoked record produced no hits. [The script](experiments/memory_transfer_probe.py) fixed the cases and scoring before the paired calls. A [stopped first attempt](docs/results/hkgai-transfer-stopped.json) and a separate HTTP 400 diagnostic had unknown usage. Omitting the empty tool array fixed the text-only route. The eight scored HKGAI calls used 2,154 tokens. Each condition ran once per case. These results support selective reuse and explicit revocation. They provide limited evidence of quality gains.

## Reproduction and attribution

The [offline rehearsal](examples/team_demo.py) uses scripted decisions with real routing and storage. Run `python3 -I -S experiments/verify_release.py --artifacts artifacts` from the extracted submission before modifying the evidence directories. With the two original downloads, run `uv run --locked python experiments/final_case.py "$SOURCE" runs/checked-input` to verify the exact test offline. The [verification notes](docs/verification.md) document tests and live configuration. Run `python3 -I -S experiments/verify_evaluation.py --evidence evaluation` to check the December batches. The Canvas archive includes course dialogues, generated files and independent checks. It omits credentials, unrelated chats and the original instructor download folders. The public repository contains input digests and the run index.

Go8Team has one student contributor, YAN, Hao, recorded in Git as `YuesaQie`. AI assistance was used for development, testing, editing and documentation. The project conversations and scored research runs reported here used DeepSeek or HKGAI. An earlier, separate development branch used 18 GPT calls on synthetic diagnostics. Those prompts, responses and settings were excluded from the main line and the course results. Runtime-generated release commits carry a separate bot identity.

### Git history

The four landscape pages in the PDF show 138 commits across ten dates from November 15 to December 17. The last of those four images shows the branch and its remote-tracking reference together. It includes the replay protocol at `a9b06c1`, the resulting record at `97b1aee` and the comparison at [df7827f](https://github.com/handsomeboy233/5202nlp/commit/df7827f6ed9372a425e4996817f3ad6bf57864af). [The contribution log](docs/contributions.md) also identifies the later interface and documentation changes. The ZIP adds `GIT_HEAD.png` and `GIT_HISTORY.txt` to show subsequent work through the submitted revision.

![Terminal showing project commits 108 through 138 with dates and author](docs/git-history/print-108-138.png)

### Build the PDF

The course ZIP includes `FINAL_REPORT.pdf`. To rebuild the [illustrated report](FINAL_REPORT.tex), run pdfLaTeX twice from the project root. The second pass resolves the reading guide and page numbers. Use a TeX Live installation with TikZ, the TeX Gyre fonts, Latin Modern and the standard LaTeX packages.

```sh
pdflatex -no-shell-escape -halt-on-error FINAL_REPORT.tex
pdflatex -no-shell-escape -halt-on-error FINAL_REPORT.tex
```

Keep the four `print-*.png` terminal captures under `docs/git-history/`. The three diagrams are drawn directly in LaTeX with TikZ. The submission includes a local `report-author.tex` for the title line. A clean Git checkout builds without it.
