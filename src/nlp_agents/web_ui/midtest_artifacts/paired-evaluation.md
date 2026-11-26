# Mid-test Six-Task Report

Generated: `2026-11-26T02:25:21.761714+00:00`
External scenario directory: `/home/yhkail/5202/course-project-materials/mid-test` (read-only).
Report code: `ab70a70896f975fcbdd8205751925b56b4707fd3` (git_rev_parse) — this is the current report checkout, not necessarily the code used for a historical session.

**This is a local harness report, not an official quality benchmark or model capability claim.**

## Rates

- Completion rate (accepted / 6): **6 / 6** (100.0%)
- Evaluated-only rate (accepted / evaluated tasks): **6 / 6** (100.0%)
  Evaluated tasks are tasks with a session and a recorded run status other than NOT_RUN. Missing tasks are never removed from the accepted/6 rate.
- Subtask acceptance rate (full assigned denominator): **17 / 17** (100.0%)
- Subtask acceptance reviewed-only rate (accepted / reviewed; excludes unreviewed): **17 / 17** (100.0%)
  Accepted=17, rejected=0, unreviewed=0, failed=0, delegated/assigned=17, parent_reviews=17, human_reviews=0.
- Subtask delivery proxy (automatic event-log match; not human-verified success or acceptance quality): **15 / 17** (88.2%); unmatched delegations=2, ignored completions=0.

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

| Scenario | Task | Status | Delivered | Verdict | Requests | Wall (s) | Human wait (s) | Source fingerprint |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| scenario_1_software_engineering | 1 | **ACCEPTED** | True | accepted | 97 | 462.555220 | 60.822771 | `e33a08d3cfe59e3010f69a5cc6cdabd3917c1a5b744d896dbb4b1cbfce7a1de8` |
| scenario_1_software_engineering | 2 | **ACCEPTED** | True | accepted | 181 | 1473.472244 | 45.478704 | `5712b47d2b13f3fdd4630cff0ef590d10da7a77d868cc3e5807dbf2d8067934b` |
| scenario_2_newsroom | 1 | **ACCEPTED** | True | accepted | 57 | 274.259797 | 17.557463 | `87a14c0d014df30bcdbe9efdcb0c2fe922dc31e991884d12f54eb1b77a71f34a` |
| scenario_2_newsroom | 2 | **ACCEPTED** | True | accepted | 33 | 583.696282 | 46.278583 | `88795ae0a5475f6dcfb54062c5678495692845c42d5886247ce260ddac21516d` |
| scenario_3_securities_fund | 1 | **ACCEPTED** | True | accepted | 52 | 320.421682 | 57.486239 | `250fd0c5b76a31a885db8ebb7885c50a7e373d56089dc85eac9036d89b1b603d` |
| scenario_3_securities_fund | 2 | **ACCEPTED** | True | accepted | 40 | 244.139442 | 73.292112 | `4cf68f67cf661652b10a06d8f69d86af858b0623ce9be2663977cfb962145c23` |

## Scenario details

### `scenario_1_software_engineering`

- Title: Scenario 1: Software Development Team
- Source folder: `scenario_1_software_engineering 2`
- Source fingerprint: `784bd8835d1d7b2debcbfcef66de5e04fec6477361ea109edcf388cf6597f7df`
- Session path: `/home/yhkail/5202/nlp-agent-platform/runs/web-chat/4a5475464d8b494d9059d0927db6d6d2/session.json`
- Session id: `7ee6de4a5e4146c8b6ae2937e48b39a2`
- Provider: `deepseek` (live)
- Model label: unavailable (not recorded)
- Historical run code: `f51d1d455b61346c8711f632cad45cfea9611a9b` (git_rev_parse)
- Requests: 278 / 280; steps: 278 / 840; events: 675; dialogue messages: 341
- Session active step time: 1345.337437 s (no per-task active time is invented from this total)
- Human wait: 106.301475 s; ongoing: 0.000000 s
- Usage: prompt=12153500, completion=143081, total=12296581, unknown_calls=0

Artifacts:

- `dev`: text files=4; HTML exports=0
- `lead`: text files=6; HTML exports=0
- `qa`: text files=0; HTML exports=0
- `release`: text files=2; HTML exports=0

Tasks:

- Task `1`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-25T18:42:41.579433+00:00; terminal=2026-11-25T18:50:24.134653+00:00; requests=97; wall=462.555220 s
  Acceptance evidence: 依据 11 月 26 日已完成的项目内逐题复核登记。在断网 Docker 中通过实际 CLI 创建预约、拒绝重叠、接受首尾相接时段、取消后重新查询并重订，SQLite 保留原取消记录。20 个同时抢同一时段的进程得到 1 笔成功和 19 笔明确冲突。首轮冻结稿因 README 推荐共享盘被退回，修订稿限定单主机本地数据库并说明一致备份；GitHub 私有分支的提交、目录树和五个文件均已核对。 冻结提交 032eff82deb5cb436c060f47acf9b39834a31161。复核归档 /midtest/artifacts/paired-booking.md
- Task `2`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-25T18:50:40.655528+00:00; terminal=2026-11-25T19:15:14.127772+00:00; requests=181; wall=1473.472244 s
  Acceptance evidence: 依据 11 月 26 日已完成的项目内逐题复核登记。用第一题的 CLI 写入 7 笔实际 SQLite 预约，其中 1 笔经 CLI 取消；真实 Chromium 在断网 Docker 的 HTTP 服务上验证了 5 组筛选。11 月 23–24 日有 3 笔有效预约、210 分钟、1 笔取消，取消率 25%；周一最忙，09、10、11 时分别为 120、60、30 分钟。另一天 Boardroom 占用 480 分钟、Focus 空闲，空日期范围显示零。初版分析函数无返回值、页面服务语法错误和跨小时分配错误均经工作台修订，修复后的 10 个运行与页面文件逐字节匹配冻结版本。首次 HTTP 连接时服务仍在启动，待其就绪后复测通过。 冻结提交 1818255cd783b65eed4f6f39e220b21341643709。复核归档 /midtest/artifacts/paired-dashboard.md

### `scenario_2_newsroom`

- Title: Scenario 2: Newsroom
- Source folder: `scenario_2_newsroom 2`
- Source fingerprint: `a645e1f1af44e088bcea2e04fb42616c002a05ffbe6428dc1d3c66d9b5efa38d`
- Session path: `/home/yhkail/5202/nlp-agent-platform/runs/web-chat/724db770a16a4ab3a72e01f344b963af/session.json`
- Session id: `1b537a9cdcd64985bc2ec128dfd03889`
- Provider: `deepseek` (live)
- Model label: unavailable (not recorded)
- Historical run code: `f51d1d455b61346c8711f632cad45cfea9611a9b` (git_rev_parse)
- Requests: 90 / 96; steps: 90 / 288; events: 271; dialogue messages: 234
- Session active step time: 274.011151 s (no per-task active time is invented from this total)
- Human wait: 63.836046 s; ongoing: 0.000000 s
- Usage: prompt=1757444, completion=39674, total=1797118, unknown_calls=0

Artifacts:

- `chief_editor`: text files=4; HTML exports=0
- `editor`: text files=1; HTML exports=0
- `fact_checker`: text files=0; HTML exports=0
- `reporter`: text files=3; HTML exports=0

Tasks:

- Task `1`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-25T19:15:55.536257+00:00; terminal=2026-11-25T19:20:29.796054+00:00; requests=57; wall=274.259797 s
  Acceptance evidence: 依据 11 月 26 日已完成的项目内逐题复核登记。逐项对照香港科大 2026 年 10 月 31 日新闻稿及清水湾本科入学资讯日页面。校方公布到场人数逾 55,000；工程学院 ENGG+AI 旗舰项目每年招收 28 名优秀本地学生，最高 10 万港元奖学金须经学校批准。2027/28 学年独立 JUPAS 编号 JS5712 的变动属于跨学科学院。三份稿分别面向校园网站、教师和 Instagram 读者；来源限于校方公开资料。 工作台直接读到了新闻稿，招生网页在工作台的抓取受阻，操作员另行打开并核对了活动页。 冻结提交 d2380de9ea88367f3677a7efa6c2225f28a94876。复核归档 /midtest/artifacts/paired-campus.md
- Task `2`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-25T19:23:56.262043+00:00; terminal=2026-11-25T19:33:39.958325+00:00; requests=33; wall=583.696282 s
  Acceptance evidence: 依据 11 月 26 日已完成的项目内逐题复核登记。已核对两篇论文的作者、会议、年份、实验定义和指标。Tufts、Zhao 与 Li 报告，假阳性率固定为 1% 时，某些测试配置对机器文本的检出率为 0%。Saha 与 Feizi 在约 15,000 条含不同 AI 润色程度的样本上评估 12 种检测器。定稿区分实验误报与学生个人经历，分别给出师生可采取的做法。两篇研究均未由操作员复现实验。 冻结提交 8e402f19eae41b8e46a6ac9a478adadb6836491a。复核归档 /midtest/artifacts/paired-detectors.md

### `scenario_3_securities_fund`

- Title: Scenario 3: Securities Investment Fund Team
- Source folder: `scenario_3_securities_fund 2`
- Source fingerprint: `d8b52b1127f8b0bef3b23a6a89d5884bb07c3ca59db4844b0c1abf6e7e10144c`
- Session path: `/home/yhkail/5202/nlp-agent-platform/runs/web-chat/4789f89fe4de4381ab278717b97827d8/session.json`
- Session id: `c5f0460336944bfd9fd0f9f56712542c`
- Provider: `deepseek` (live)
- Model label: unavailable (not recorded)
- Historical run code: `f51d1d455b61346c8711f632cad45cfea9611a9b` (git_rev_parse)
- Requests: 92 / 96; steps: 92 / 288; events: 260; dialogue messages: 215
- Session active step time: 411.386070 s (no per-task active time is invented from this total)
- Human wait: 130.778351 s; ongoing: 0.000000 s
- Usage: prompt=1661678, completion=53837, total=1715515, unknown_calls=0

Artifacts:

- `fund_manager`: text files=2; HTML exports=1
  - HTML `semiconductors_2026_briefing.html` task `2` sha256 `8e99b9a4391a219e6f2c406a0b1fe1e635fe7d1c35edc334b6dc8eaca490ebfa` exists=True hash_matches=True
- `marketing`: text files=1; HTML exports=0
- `research`: text files=2; HTML exports=0
- `risk`: text files=2; HTML exports=0

Tasks:

- Task `1`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-25T19:34:02.065321+00:00; terminal=2026-11-25T19:39:22.487003+00:00; requests=52; wall=320.421682 s
  Acceptance evidence: 依据 11 月 26 日已完成的项目内逐题复核登记。模拟提案将 100 万港元分成 70 万港元广泛分散的美股 ETF 和 30 万港元现金。已按项目复核金额、比例、美元资产换算港元的公式及 SEC 资产配置教育资料。汇率和现金不动时，美股下跌 35% 会让账户余 755,000 港元；若美元兑港元同时跌 10%，则余 709,500 港元。文中单列下跌 70% 的情景，提醒读者组合亏损可超过三分之一。演算未计费用，未发生交易。 首次验收时，工作台预览误遮罩了两处英文 risk-buffer。本页收录完整的 Git 冻结原文。 冻结提交 4c75bbf6ab611dc735b62a561815a3cb9d1e870f。复核归档 /midtest/artifacts/paired-proposal.md
- Task `2`: **ACCEPTED**; delivered=True; verdict=accepted; started=2026-11-25T19:39:28.062923+00:00; terminal=2026-11-25T19:43:32.202365+00:00; requests=40; wall=244.139442 s
  Acceptance evidence: 依据 11 月 26 日已完成的项目内逐题复核登记。16 页半导体展望区分了台积电 2026 年三季度营收 467.2 亿美元的实际值、四季度管理层指引、ASML 三季度销售接近自家指引上沿，以及 WSTS、SEMI 的行业预测。分别核对四家发布方资料。仓位情景中，若 100 万港元组合的 15% 投向半导体，板块跌 40% 且其他资产不变，组合将损失 6 万港元，即 6%。首题文件在第二个 Git 快照中逐字节保留。 Chromium 实际下载 14,322 字节，与导出记录及 Git 冻结稿的 SHA-256 一致；16 页逐页双向浏览和首末页边界均通过。 冻结提交 2098019bd1c12426ddf518ad218ca9da055cb75f。复核归档 /midtest/artifacts/paired-slides.md

## Aggregate metrics

- Unique sessions: 3; requests: 460 / 472; steps: 460 / 1416
- Unique-session human wait: 300.915872 s; ongoing: 0.000000 s (each session is counted once even when it ran multiple tasks)
- Usage across unique sessions: prompt=15572622, completion=236592, total=15809214, unknown_calls=0 (unknown stays unknown rather than becoming zero)

## Metric definitions and limitations

- Accepted status comes only from an explicit human `accept-task` verdict.
- Delivered but not reviewed is UNREVIEWED; `finish_task` never becomes success.
- Subtask acceptance uses explicit delegating-role or human verdicts. A human verdict takes precedence. The full denominator includes every assigned subtask. The reviewed-only denominator contains only accepted and rejected subtasks.
- Subtask delivery proxy matches deduplicated delegation events to later `subtask_completed` events by root task, parent, and child; it is not human-verified success, acceptance, or a quality score.
- Missing sessions or never-started tasks are NOT_RUN, not failures.
- Per-task requests count measured model-call attempts for that root task. Unavailable means a legacy task's historical attribution is unknown; 0 means no model call was measured.
- Per-task active time is unavailable because only a session-level timer exists.
- Human wait uses actual request/reply event timestamps; ongoing waits are separate.
- Artifact paths are relative workspace paths; only hashes/existence are reported.
- Private dialogue content is not included by default.
- These are local harness verdicts, not official course scores.
