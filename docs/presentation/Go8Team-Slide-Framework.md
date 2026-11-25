# Go8Team｜课堂展示 PPT 内容框架

可将本文与《Go8Team-Core-Data.md》一起交给 Gemini 排版。使用英文投影，主讲人可看中文提示。16:9，正式展示共五页，从方法直接开讲。方法占两页共两分钟，之后三页各一分钟。 [老师的最终安排](https://canvas.ust.hk/courses/73253/discussion_topics/659120)

**给 Gemini 的排版指令**　保留每页的标题、英文数据口径、页面顺序和第 4 页的现场留空区。每页只突出一个信息点。数字旁保留样本、时间或人工复核的说明。页码与段落名称主要用作讲者导航。来源放到备注。若使用现有程序截图，选下文指定的真实产物。课堂截图只在当天任务运行后插入。

## 第 1 页　Method　0:00–1:00

让评委听懂谁拆题、谁负责交付，以及角色之间怎样传证据。

**英文标题**　How four agents share one task

**可直接上屏的英文正文**

- One brief, four role-specific workspaces
- The lead delegates independent work in parallel.
- Specialists return findings or share a versioned file.
- The lead combines the evidence and publishes the result.

**版式和证据**　展示中把 newsroom 的两条工作线并列。记者从资料包摘事实，事实核查员核对两份通知，最终由主编整合。图中的角色关系是这次彩排的例子。课题给定四角色模板，各角色被调用的次数取决于运行中的委派。

## 第 2 页　Method　1:00–2:00

用开发先后顺序和一次队列错误，解释平台怎样从本地工具变成可检查的协作工作台。

**英文标题**　How I built and tested the workbench

**可直接上屏的英文正文**

| Stage | Implementation and check |
| --- | --- |
| Build | file tools and Docker sandboxes, then saved team sessions |
| Coordinate | record delegations, returns and approvals |
| Test | replay a failed handoff, then exercise the real tools |
| Review | open the output and check the task’s acceptance criteria |

**版式和证据**　按开发顺序排成四行，强调普通文本回传曾导致主编再也收不到任务。在备注保留“修复后回放旧回复，父角色只恢复一次”。这给了评委一个能回答“怎样证明修好”的例子。

## 第 3 页　Mid-test results　2:00–3:00

一分钟内交代全部六件产物，再用一次输入变化验证真实行为。

**英文标题**　All six mid-test outputs passed local review

**可直接上屏的英文正文**

**6 of 6 accepted after human review and corrections**

| Team | Outputs |
| --- | --- |
| Software | room booking CLI and room usage dashboard |
| Newsroom | campus AI story and AI detector fact-check |
| Fund | simulated investment proposal and 10-slide semiconductor outlook |

One cancellation moved the dashboard rate from 25% to 50% in the test data.

**版式和证据**　突出 6/6 与 after human review and corrections。下方用软件、新闻、基金三行各写两件交付。页底给仪表盘留一条验收证据。两次观察来自同一组合成数据，取消前是 1/4，取消后是 2/4。若贴归档截图，标作取消前的 25%。

## 第 4 页　In-class test results　3:00–4:00

让评委看见这一次课堂任务的真实输出、耗时和核验结果。

**英文标题**　What the team produced in class

**可直接上屏的英文正文**

| Field | Fill on the day |
| --- | --- |
| Task and required output | [fill from the classroom brief] |
| Status and elapsed time | [fill from today’s run] |
| Output | [insert an actual excerpt or screenshot] |
| Verification | [expected value or behavior]  /  [observed result] |

**版式和证据**　左侧预留任务、状态与耗时，右侧留当天产物的摘录或截图位置。填入一个可读细节、一条对应的题面要求和实际核验结果。若只得到草稿，展示草稿或运行状态并明确尚缺的交付。

## 第 5 页　Reflection　4:00–5:00

说明什么设计有效、哪类要求会漏，以及下一版本要验证什么。

**英文标题**　What still needs a human check

**可直接上屏的英文正文**

- Separate reporting and fact-checking resolved a conflict between two notices.
- The first bulletin gave the correct closing time but had 68 words against a 130–180-word brief.
- One revision produced 151 words. I opened and checked it at 3 min 22 s.
- Private memory carried over. Neither small comparison showed a gain in whole-task passes.

**版式和证据**　把“68 词首稿”和“151 词修订稿”并列，标注要求为 130–180 词、时间来自单人彩排。小字说明两次记忆对照均未观察到整题通过率提升。以交付前检查可测约束、用新题复验收尾。

## 讲者备查｜开发过程与测法

| 进展 | 为什么做 | 用什么证据核对 |
| --- | --- | --- |
| 11 月 15–16 日搭建命令行原型、模型接入和角色工具 | 先让单个角色在私有目录生成文件、在 Docker 中执行代码，再开放有明确接收人的文件交接。早期工程使用 LangGraph，四角色委派由项目自己的持久化队列处理。 | 用离线固定回复复核工具调用顺序和文件权限，单独验证真实学校网关。 [架构](https://github.com/handsomeboy233/5202nlp/blob/c2f59e5/docs/architecture.md) |
| 11 月 16–17 日接入课程场景 | 每个场景载入四个角色与原始题面。同场景的第二题沿用已有会话。角色可以继续委派，请求澄清，或在推送 Git 前等待许可。 | 开始计时、观察真实执行、打开最终产物、按该题标准检查，必要时驳回、修复、再验收，保留记录。 [中期评测](https://github.com/handsomeboy233/5202nlp/blob/c2f59e5/docs/evidence/midtest_report.md) |
| 11 月 18–19 日处理卡住的交接与人工逐步点击 | 固定版本和题目复现队列变空的问题，再加入父角色恢复、工作台自动执行和独立子任务并行。 | 新题冻结实验中两个首任务停住，两个后续任务未开始。修复后用旧消息回放检查父角色恢复的次数。工作台保留阻塞性澄清和关键操作审批。 [冻结实验](https://github.com/handsomeboy233/5202nlp/blob/c2f59e5/docs/evidence/frozen_rehearsal.md) |
| 11 月 25 日补修订收尾、验收与展示 | 修订文件发布后要能结束会话。为子任务加独立验收记录，为同模板新会话提供可选角色记忆复用；将中期六件产物接入只读结果页。 | 从浏览器提交新题和修订，检查实际文件、结束状态和刷新结果。独立测试 Git 隔离分支推送、记忆检索与整题通过率。 [实现与结果](https://github.com/handsomeboy233/5202nlp/blob/c2f59e5/docs/performance_report.md) |

**测试指标如何读**　根任务以全部指定任务作分母，只有带验收结论的任务进入成功数。子任务回传、根任务发布、人工验收分别记录。端到端时间要说明起点、终点及人工等待。当前官方闭合终测仍待发包运行。完整数字及证据在单独的数据文档中。
