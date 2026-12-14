# ARIN5202 / MAIE5221 项目与课堂展示要求

**2026 年 12 月 14 日复核**　本文汇总 Canvas 课程 73253 的七条项目公告。11 月 22 日公告写明期末提交截止日为 **12 月 19 日**，没有写明具体时刻。Canvas 暂未见独立的项目提交入口或另发的终测包。已将课堂共享的第 4 号任务包用于[期末同题评测](performance_report.md#期末评测对照)，其是否覆盖统一终测仍待课程方确认。

[开发记录与 Git 历史截图](contributions.md) · [中期表现与模型使用记录](performance_report.md) · [复核命令](verification.md)

## 一、项目目标与约束

实现一套多 Agent 协作平台，把人的高层任务转化为可执行的工作。多个职责不同的 Agent 要能交流、分解任务、委派与整合结果、请求人工帮助、执行代码，并从过往任务中积累经验。官方倾向 2–4 人组队。Go8Team 的提交材料按实际单人贡献记录。 [原始项目规格](https://canvas.ust.hk/courses/73253/discussion_topics/648693)

| 课程条款 | 必须满足的要求 |
| --- | --- |
| 2.1 沟通 | 支持人与单个 Agent 的私聊，以及多 Agent 与人共同使用的群聊。 |
| 2.1 协作 | 从人提交的高层任务自主拆解子任务、协调分工，按职责把子任务委派给专门角色。Agent 可以继续委派。 |
| 2.1 人工介入 | 遇到阻塞性歧义时主动暂停并向人澄清，执行关键操作前暂停等待许可，收到回复后恢复。 |
| 2.2 经验演化 | 每个 Agent 拥有独立的记忆机制，能从任务的成功和失败中学习，并在后续任务使用经验来改善表现。JSON 等本地机制可以使用。 |
| 2.2 环境隔离 | 每个 Agent 有私有执行沙箱及专属文件系统，支持独立执行并防止未经授权的数据共享。 |
| 2.3 外部工具 | 支持互联网搜索和数据获取，以及文件读取、创建、修改和删除。 |
| 2.3 代码工具 | 支持编写、测试和执行代码，例如 Python 脚本。 |
| 2.3 Git 工具 | 支持将代码提交到 Git 并推送到 GitHub。 |
| 2.4 输出格式 | 通用文档交付使用 Markdown 或纯文本。项目不需要实现 PDF、Word 或 PowerPoint 解析或生成。中期基金场景第二题明确指定浏览器可播放的 HTML slides，按该题的单独要求处理。 |
| 2.5 界面 | 简洁、可操作。CLI、简单机器人或基础文本界面均可。评分侧重后端 AI 和协作编排。 |
| 2.6 模型 | 项目与课堂测试使用 DeepSeek 或 HKGAI API。课程运行不允许 OpenAI 或 Anthropic API。学校 API 的端点、模型和凭据以 Canvas 页面为准。 |

工具条款要求系统具备网页搜索与抓取能力。课堂测试题无需网页搜索。11 月 21 日的说明提到可按需使用 Serp API，属于可选方案。 [API 公告](https://canvas.ust.hk/courses/73253/discussion_topics/651390) · [Canvas API 配置页](https://canvas.ust.hk/courses/73253/pages/api-information) · [11 月 21 日说明](https://canvas.ust.hk/courses/73253/discussion_topics/658936) · [11 月 22 日更新](https://canvas.ust.hk/courses/73253/discussion_topics/659120)

## 二、评测与期末提交

- **自动统计**。报告子任务与总体目标的成功完成比例，以及从任务分配到最终产物生成的端到端耗时。保留出错、中止和未运行记录。交付状态、验收结论与人工等待分开记录，报告明确各指标的分母和来源。
- **中期测试**。官方 `Mid_Test.zip` 有三个四角色场景，每个场景两道任务。中期报告包含任务完成率、耗时、失败模式和记忆变化；现有历史结果需注明人工协助与版本。
- **官方终测**。必须在统一的闭合测试集上实际运行并报告结果。原始规格在评测段说截止前三周发布，在交付段写了中期和期末测试的 `3/1 weeks`，具体发放以后续通知为准。截至核对时，Canvas General Information 和课程文件中只看到中期测试包。
- **代码和提交记录**。提交 GitHub 仓库链接，在最终文档中附真实 Git 提交历史截图，证明实际成员在开发周期中的实质贡献。提交记录应反映真实开发过程。
- **架构文档**。说明 Agent 路由与任务编排、记忆与演化、隔离沙箱实现。
- **正式性能报告**。提交中期和期末测试的完成率、执行时间、失败模式和记忆如何演化的分析。课程要求第 13 周课堂展示，期末提交截止 **2026 年 12 月 19 日**。核对时 Canvas 尚未显示最终项目的独立提交入口。12 月 13 日截止的是 Assignment 03。

[项目规格](https://canvas.ust.hk/courses/73253/discussion_topics/648693) · [中期测试公告](https://canvas.ust.hk/courses/73253/discussion_topics/657348) · [官方中期测试包](https://canvas.ust.hk/courses/73253/modules/items/1916529) · [截止日期更新](https://canvas.ust.hk/courses/73253/discussion_topics/659120) · [Canvas 作业入口](https://canvas.ust.hk/courses/73253/assignments)

## 三、课堂展示流程

- **出席**。所有学生到教室现场参加。每队指定一人主讲，使用自己的电脑加入同一个 Zoom 会议并共享屏幕。预先打开幻灯片和演示环境。课程信息页列有平时教室和 Zoom，展示公告未单独确认最终会场或会议链接。
- **顺序**。课程随机排定顺序。Go8Team 排第 **6**，按公告应在提前三个展示顺位时收到课堂任务链接，即从第 **3** 组开始留意通知。前三组会在展示开始前收到链接。
- **现场运行**。收到任务后立即启动 Agent，到上场时展示实际输出并简述结果。输入形式类似中期测试，课堂任务不涉及网页搜索，可用 DeepSeek 或 HKGAI。5 分钟展示和 30 秒换场下，理论准备窗口约 16 分钟，按实际进度留余量。
- **时长**。每队 5 分钟，另有 30 秒换场，通常没有问答。跳过背景介绍，直接进入方法。11 月 22 日的更新取代了早先的 10 分钟安排。

| 时间 | 展示内容 |
| --- | --- |
| 0:00–2:00 | **Method**。说明方法、Agent 系统设计、分工和交付流程。 |
| 2:00–3:00 | **Mid-test results**。展示中期结果和关键观察，说明验收口径。 |
| 3:00–4:00 | **In-class test results**。展示课堂运行的实际产物和一项核验结果。 |
| 4:00–5:00 | **Reflection**。说明有效做法、失败点及经验。 |

[课程信息](https://canvas.ust.hk/courses/73253/modules/items/1874140) · [到场要求](https://canvas.ust.hk/courses/73253/discussion_topics/659506) · [展示顺序公告](https://canvas.ust.hk/courses/73253/discussion_topics/659125) · [官方顺序表](https://docs.google.com/spreadsheets/d/1kVxQQkOPHIm0YUQkU3UMf7NS-31fxADFcLawxhLhFFM/edit?gid=168053656#gid=168053656) · [最终展示流程](https://canvas.ust.hk/courses/73253/discussion_topics/659120)

## 四、公告索引

| 日期 | Canvas 公告 | 作用 |
| --- | --- | --- |
| 10 月 14 日 | [Final Project Specification](https://canvas.ust.hk/courses/73253/discussion_topics/648693) | 系统、评测、提交和展示的原始规格。 |
| 10 月 26 日 | [API Information for NLP Project](https://canvas.ust.hk/courses/73253/discussion_topics/651390) | 学校 API 配置发布到 General Information。 |
| 11 月 15 日 | [Releasing of Middle Test Cases of Final Project](https://canvas.ust.hk/courses/73253/discussion_topics/657348) | 发布官方中期测试包。 |
| 11 月 21 日 | [Presentation Clarification](https://canvas.ust.hk/courses/73253/discussion_topics/658936) | 首版 10 分钟展示安排，课堂题格式及搜索说明。时长与运行安排已由后续更新替代。 |
| 11 月 22 日 | [Presentation Updates](https://canvas.ust.hk/courses/73253/discussion_topics/659120) | 最终 5 分钟流程、提前三个顺位给题、模型许可及 12 月 19 日截止。 |
| 11 月 22 日 | [Order of Final Presentation](https://canvas.ust.hk/courses/73253/discussion_topics/659125) | 发布随机顺序和顺序表。 |
| 11 月 23 日 | [In-Person Attendance Required](https://canvas.ust.hk/courses/73253/discussion_topics/659506) | 明确全员到场，沿用其余更新后的安排。 |
