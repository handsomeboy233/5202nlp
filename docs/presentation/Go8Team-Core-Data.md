# Go8Team｜ARIN5202 展示核心数据

核对至 2026 年 11 月 25 日。Go8Team 是单人项目。软件、新闻和基金各有四个 Agent 角色。下列英文句子可直接上屏。课堂实测在收到当天题目后填写。截至核对日，官方期末统一测试集仍待发放。[课程要求与展示安排][course]

## 五分钟展示可用的英文表述

| 展示时段 | 可直接上屏的文字 |
| --- | --- |
| 0:00–2:00 · Method | **One task brief, four agent roles.** The lead delegates work, specialists return findings or files, and I check the final output. |
| 2:00–3:00 · Mid-test | **6 of 6 course mid-test outputs passed internal review after human feedback and repairs.** |
| 3:00–4:00 · In-class test | **[Actual output] in [elapsed time].** I checked [requirement] by [test] and observed [result]. |
| 4:00–5:00 · Reflection | **One revision brought the bulletin body from 68 to 151 words.** The small memory comparisons showed no gain in whole-task passes. |

软件场景的两项交付共用同一会话，新闻和基金也各自如此。工作台保存角色私有历史、工作区、委派队列、人工回复和共享请求预算。负责人按任务委派，独立子任务可并行执行。每个角色实际参与了哪些步骤，以日志为准。顶层文件交付后，仍需人工明确验收。[架构][arch] · [工作台开发记录][progress] · [中期性能报告][perf]

开发从 11 月 15 日的 LangGraph 单角色工具循环开始，16 日加入持久化四角色会话和人工暂停恢复，17 日加入授权源码交接，让 QA 可以检查开发角色的文件。18 日完成本地网页工作台，19 日加入自动推进与独立子任务并行。25 日把六项交付放入成果页，并加入逐项记录子任务复核结论的功能。[阶段记录][progress] · [11 月 25 日成果与评测更新][perf]

## 六项中期交付与可核查证据

计分单位是课程中期包的 **3 个场景 × 2 个任务**。六个根任务经过技术或编辑复核、反馈与必要修复后，各有一份本地接受记录。开发过程中版本与部分配置发生过变化。历史日志匹配到 **12/12 次委派有回传**，但缺少这 12 项的子任务验收结论，因此子任务成功率未知。[原始评测记录][mid] · [11 月 25 日复核][perf]

| 任务 | 可展示的产物 | 验收时实际看到了什么 |
| --- | --- | --- |
| 软件 1 · 会议室预约 | 可运行的预约命令行程序 | 首版有初始化、日期和重叠预约缺陷。修复后隔离 Docker 实测 9/9 项通过，包括两个并发重叠请求只确认一个。Release 角色未获模型回合。[程序][booking] · [技术验收][bookingcheck] |
| 软件 2 · 使用面板 | 根据日期和真实预约记录更新的网页 | 数值断言通过时，实际打开网页触发模板错误。修复后隔离 Docker 实测 9/9 个检查组通过。合成数据中再次取消一条预约并刷新，取消率从 25% 变为 50%。[面板代码][dashboard] · [技术验收][dashboardcheck] |
| 新闻 1 · 校园 AI 报道 | 港科大 AI 核心课程报道及两个渠道改写稿 | 依据三份校方材料复核入学届别、六学分构成和渠道链接。人工纠正适用范围。主编、记者和编辑获得回合，交付报道定稿及两份待发布渠道稿。[报道][article] · [渠道稿][channels] · [编辑验收][articlecheck] |
| 新闻 2 · AI 写作检测 | 含来源表的事实核查文章 | 经人工审稿后区分 160 篇标注研究文档和 1,163 篇缺乏真实标签的论文。后者只能报告标记比例。结论限定了检测器能支持的判断。协调者提供过两条研究线索。[核查文章][fact] · [编辑验收][factcheck] |
| 基金 1 · 模拟配置 | 本金 HKD 1,000,000 的课程模拟方案 | 人工审读曾驳回百倍金额错误。最终权重为 SPTM 50%、SPDW 10%、BIL 10%、港币现金 30%，合计 100%。复核按各持仓金额重算静态基金费用 HKD 315.20，并核对三个假设压力情景。该数字仅指模拟组合的基金费用。[方案][portfolio] · [验收及假设][portcheck] |
| 基金 2 · 半导体展望 | 10 页可离线播放的 HTML 幻灯片 | 在 Chromium 中从本地文件打开，检查按钮、左右键、首末页和末页边界。人工复核财报时期、来源和展望措辞。事实资料截至 11 月 17 日约 07:38 UTC。[HTML 文件][deck] · [内容与浏览器验收][deckcheck] |

**反思页可指向的故障。** HKGAI 生成的面板把静态 CSS 花括号交给 Python 的 `str.format` 解析，打开页面时渲染失败。协调者驳回该版，开发辅助工具 dsh 使用 DeepSeek 修复。核验时通过实际预约程序创建测试记录，启动 HTTP 服务、取消预约，再刷新界面确认数据变化。这组动作可用来解释为什么生成文件之后仍要打开验收。[面板验收记录][dashboardcheck]

## 模型、用量与时间

| 场景会话 | 应用运行所用模型 | 请求数 | API 已报告 token |
| --- | --- | ---: | ---: |
| 软件，两题 | 学校 HKGAI | 55 | 724,573 |
| 新闻，两题 | 学校 HKGAI | 67 | 717,366 |
| 基金，两题 | DeepSeek Flash 为主，第 25 次请求显式试用 DeepSeek V4 Pro | 64 | 1,001,945 |
| **合计** | **3 个会话** | **186** | **2,443,884** |

课程应用请求按会话去重，含失败尝试。基金组有 1 次用量未知，token 合计仅覆盖其余 185 次。HKGAI 的配置名为 `t2_hkgai-v3_fp8_1m_e7`，DeepSeek 的配置名为 `deepseek-flash` / `deepseek-v4-pro`。面板的 dsh 开发修复调用单列，其用量未记录。没有可核对的 API 账单金额，任务与模型也没有组成同题受控对比。[用量与模型说明][perf] · [面板开发用量说明][dashboardcheck]

下表是从任务开始到终态的墙钟时间，按秒四舍五入。同一会话中的两题分别计时。人工等待按请求与答复的时间戳单列，缺少记录的项保留为未知。部分墙钟包含隔夜停顿、集成和人工协助，不能由此计算单题纯模型推理耗时。[原始时间表][mid]

| 场景 | 任务 1 墙钟／可识别人工等待 | 任务 2 墙钟／可识别人工等待 |
| --- | --- | --- |
| 软件 | 18 小时 43 分 15 秒／53 分 31 秒 | 8 分 36 秒／2 分 05 秒 |
| 新闻 | 12 分 17 秒／未知 | 18 分 29 秒／1 分 02 秒 |
| 基金 | 3 小时 34 分 48 秒／31 分 01 秒 | 45 分 09 秒／未知 |

## 冻结版本与修复复验 · 11 月 18 日

预先固定代码、角色提示词、同一合成新闻题与验收条件。DeepSeek Flash 分别运行有、无记者私有记忆两组，每组计划两题。两组第一题都留下记者的文本草稿，随后队列清空，负责人未获通知。第二题均未启动。按预定分母 **0/4 项获验收**。无记忆组 3 次请求，有记忆组 5 次，共 8 次、33,604 个已报告 token。[冻结方案与结果][frozen]

修复后离线回放原失败会话的三条真实模型回复，子角色的普通文本成功送回父级，重启后只恢复一个待执行的父任务。另开同题无记忆现场会话时，操作员回答两次澄清，拒绝一次题设禁止的 Python 执行。主编写出草稿后用尽 14 次请求，第一题未正式交付，第二题未启动，**0/2 项获验收**。这次实际走显式子任务完成路径。新增文本回传分支的验证来自离线回放。[离线回放][replay] · [独立恢复结果][repair]

## 私有经验记忆 · 两次独立对照

新闻中期第 1 题后，记者提议记录一条区分来源日期的经验，协调者根据已验收的报道验证。第 2 题记者在自己的正常上下文中检索到了这条经验。已有数据支持经验的保存和检索。衡量经验对后续任务质量的影响还需要更多数据。[新闻事实核查验收][factcheck] · [经验机制][arch]

| 对照 | 无记忆 | 有记忆 | 可以报告的观察 |
| --- | ---: | ---: | --- |
| 11 月 17 日 · 三道日期辨析题，DeepSeek Flash，6 次请求 | 3/3 | 3/3 | 两组均全对，差值 0。小样本存在天花板效应。[探针报告][probe] |
| 11 月 25 日 · 三道新的跨会话日期标签题，同模型，6 次请求 | 0/3 | 0/3 | 按严格整题标准两组均未通过。有记忆组的三道题都检索到了导入的记者经验。[跨会话对照记录][perf] |

**可上屏英文**　*The reporter retrieved its validated lesson. Both groups had the same whole-task pass rate in each small comparison.*

## 单人浏览器彩排 · 11 月 25 日

使用工作台版本 `828df75`、新闻团队和 DeepSeek Flash。在 48 次请求上限内完成自备资料包，题目指定记者搜集事实、事实核查员核对时段、编辑审稿、主编发布。实际观察到记者与事实核查员并行回传。整个彩排没有审批或网页搜索，操作员提交过一次字数修订。[同目录彩排记录](Rehearsal-Report.md)

| 从打开模拟题链接起 | 可核查事件 |
| --- | --- |
| 1:05.4 | 首稿交付，已用 26 次请求。采用正式闭馆时段 14:00–17:00，但正文按独立计数仅 68 词。 |
| 2:32.9 → 2:46.8 | 操作员提交一次修订，要求正文单独满足 130–180 词。主编发布修订文件。 |
| **3:21.9** | 从工作台打开修订稿，独立核对正文 **151 词**，另附四条事实核查说明。累计 **31 次请求**。 |

成稿区分正式时段、已被取代的 13:00–16:00 暂定时段、未获确认的周末传言。计时包含人工复核等待，止于打开可用修订稿。修订后的会话主状态当时仍显示运行中，但批次已结束、队列为空、文件可预览。随后另行修复了修订交付状态。3 分 22 秒对应这一次小型模拟，计时范围未覆盖 Zoom、现场网络或修改幻灯片。[同目录彩排公告](Rehearsal-Bulletin.md) · [同目录计时报告](Rehearsal-Report.md) · [后续代码修复][revisionfix]

**彩排配图英文**　*Practice run with DeepSeek Flash. Verified bulletin in 3 min 22 s, after one human revision request.*

## 当前可以确认的进展与待验证的问题

| 可报告的事实 | 还需要验证什么 |
| --- | --- |
| 11 月 25 日版本通过 280 项平台回归测试，包含启用的 Docker 和浏览器测试。 | 这些检查针对代码行为。正式闭合测试集的任务成功率与耗时仍待实测。[当时版本][version] |
| 中期六项都有人工最终验收记录，后来的运行已能按委派 ID 和证据记录接受或驳回。 | 历史 12 次回传缺少逐项质量裁定，新机制要随新任务继续积累可比数据。[评测方法][perf] |
| 一次模拟公告的首稿时段正确，正文长度未达到操作员按正文单独计数的要求。 | 可先为字数、文件名等可测要求增加交付前自动检查，再用未见材料复验。[彩排记录](Rehearsal-Report.md) |
| 同一角色可以跨会话复用已验证经验。 | 两次小样本对照均未观察到整题通过率提高。下一次可预先固定评价标准、模型和预算，用更多新题测量。[评测结果][perf] |

## 当日课堂实测 · 第 4 页空白模板

上场时填写当天任务、实际经过时间、产物及一项可现场展示的核验。耗时同时写明开始和结束事件。若尚在执行，按上场截止时刻记录当前阶段。[课堂流程][course]

| 现场记录 | 当天填写 |
| --- | --- |
| Task brief / required deliverable | [任务要求与验收条件] |
| Model / requests / human help | [实际模型] · [已用／上限] · [人工澄清、修订或审批次数] |
| Elapsed time | [开始事件] → [可打开产物或演示截止事件] · [mm:ss] |
| Output / observed status | [文件名及可展示位置] · [界面或日志实际状态] |
| Evidence check | [如何核对] · [实际结果] · [如有，尚缺什么] |

已交付可读 *“The task asked for [deliverable]. I opened [file] after [time]. I checked [requirement] against [evidence] and found [observed result].”*

截止时仍未完成可读 *“At the cutoff, the run had reached [stage]. I could verify [evidence]. [Requirement] was still pending.”*

[course]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/course_requirements.md
[arch]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/architecture.md
[progress]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/progress.md
[perf]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/performance_report.md
[mid]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/evidence/midtest_report.md
[booking]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/meeting-room-booking/meeting_room_booking.py
[bookingcheck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/meeting-room-booking/ACCEPTANCE.md
[dashboard]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/meeting-room-booking/dashboard.py
[dashboardcheck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/meeting-room-booking/DASHBOARD_ACCEPTANCE.md
[article]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/newsroom/campus-ai/final_article.md
[channels]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/newsroom/campus-ai/channel_drafts.md
[articlecheck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/newsroom/campus-ai/acceptance.json
[fact]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/newsroom/ai-writing-detectors/fact_check.md
[factcheck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/newsroom/ai-writing-detectors/acceptance.json
[portfolio]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/fund/simulated-proposal/proposal.md
[portcheck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/fund/simulated-proposal/acceptance.json
[deck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/fund/semiconductor-outlook/slides.html
[deckcheck]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/deliverables/fund/semiconductor-outlook/acceptance.json
[frozen]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/evidence/frozen_rehearsal.md
[replay]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/evidence/text_return_replay.json
[repair]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/evidence/repair_rehearsal_results.json
[probe]: https://github.com/handsomeboy233/5202nlp/blob/c2f59e59652a8042ecee65bd6f8f823535f8cb55/docs/evidence/memory_probe.md
[revisionfix]: https://github.com/handsomeboy233/5202nlp/commit/cf8b83e67709ff993896ed8f71547b019efb1c27

[version]: https://github.com/handsomeboy233/5202nlp/commit/c2f59e59652a8042ecee65bd6f8f823535f8cb55
