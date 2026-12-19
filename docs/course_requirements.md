# ARIN5202 / MAIE5221 项目与课堂展示要求

**12 月 20 日核对**　[Canvas 作业页](https://canvas.ust.hk/courses/73253/assignments/466125)与[延期公告](https://canvas.ust.hk/courses/73253/discussion_topics/663768)均列明香港时间 **12 月 20 日 23:59** 截止。按[分组说明](https://canvas.ust.hk/courses/73253/discussion_topics/664014)，每组由一名成员提交一个 ZIP。Go8Team 为单人组。

按[最终材料说明](https://canvas.ust.hk/courses/73253/discussion_topics/663964)，教师可直接在 ZIP 根目录打开以下文件。

| 材料 | 在提交包中查看 |
| --- | --- |
| 最终演示文稿 | `FINAL_PRESENTATION.pptx` 包含课堂第 4 号题的具体输出和后来的测试附录。 |
| 最终源代码 | [系统入口](../README.md)、[运行时](../src/nlp_agents/team.py)、[测试和复现](verification.md)及 `GIT_HISTORY.txt`。 |
| 本组指定题的结果 | `artifacts/classroom/01-classroom/` 中的原稿、回复及 `evaluation/classroom-04/dialogue.json` 中的对话。 |
| 额外评测 | [十题数据集](https://drive.google.com/drive/folders/1lvQ6wbufW-P9-nSQL7vS7VwX12oHaQSJ)中的第 4 题与课堂题逐字节一致，其余九题可选，老师可能酌情计入评分。结果、限制和复测见 `evaluation/README.md`。 |

文件名按 `GroupName-StudentName-StudentID-finalproj.zip` 排列。以分组表中的 Go8Team 和校方登记姓名填写，学号只放在交付包中。直接上传 ZIP，超出文件大小限制时才用 OneDrive 并提交一份含下载链接的文档，确保评阅人有下载权限。

本次核对了 Canvas 的公告、作业说明、课程文件、页面和模块，以及 11 月 25 日课堂展示当天的 Google Drive。中期压缩包中的 10 份有效 Markdown 与本地素材逐字节一致。Go8Team 的终测采用 [第 4 号题原件](https://drive.google.com/drive/folders/1KLm-Z_zqnuJiW_HnRN_EnsBa34VfHTCT)。角色文件与题目文件的 SHA-256 均与[课堂记录](results/hall-04.json)一致。详见[课堂实跑与同题复测](performance_report.md#期末评测对照)。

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
| 2.6 模型 | 项目与课堂测试使用 DeepSeek 或 HKGAI API。课程运行不允许 OpenAI 或 Anthropic API。HKGAI 使用 12 月 18 日的模型 ID、12 月 17 日更正的地址和 12 月 16 日更新的密钥。详见[配置示例](../.env.example)。 |

工具条款要求系统具备网页搜索与抓取能力。课堂测试题无需网页搜索。11 月 21 日的说明提到可按需使用 Serp API，属于可选方案。 [API 公告](https://canvas.ust.hk/courses/73253/discussion_topics/651390) · [Canvas API 配置页](https://canvas.ust.hk/courses/73253/pages/api-information) · [11 月 21 日说明](https://canvas.ust.hk/courses/73253/discussion_topics/658936) · [11 月 22 日更新](https://canvas.ust.hk/courses/73253/discussion_topics/659120)

## 二、评测与期末提交

- **自动统计**。报告子任务与总体目标的成功完成比例，以及从任务分配到最终产物生成的端到端耗时。保留出错、中止和未运行记录。交付状态、验收结论与人工等待分开记录，报告明确各指标的分母和来源。
- **中期测试**。官方 `Mid_Test.zip` 有三个四角色场景，每个场景两道任务。中期报告包含任务完成率、耗时、失败模式和记忆变化；现有历史结果需注明人工协助与版本。
- 本组的**期末测试**为 Student Hall Housing Fact-Check。题包包含四个角色、一项任务，要求仅凭四份模拟材料撰写 400–500 词的英文核查稿和不超过 120 词的回复。课堂首次运行和复测使用相同题目，按一次发题计算。
- **代码和提交记录**。提交 GitHub 仓库链接，在最终文档中附真实 Git 提交历史截图，证明实际成员在开发周期中的实质贡献。提交记录应反映真实开发过程。
- **架构文档**。说明 Agent 路由与任务编排、记忆与演化、隔离沙箱实现。
- **正式性能报告**。提交中期和期末测试的完成率、执行时间、失败模式和记忆如何演化的分析。课程要求第 13 周课堂展示。平台的输出格式要求与提交文稿分开，最终提交仍须附上 PPT。

[项目规格](https://canvas.ust.hk/courses/73253/discussion_topics/648693) · [中期测试公告](https://canvas.ust.hk/courses/73253/discussion_topics/657348) · [官方中期测试包](https://canvas.ust.hk/courses/73253/modules/items/1916529) · [截止日期更新](https://canvas.ust.hk/courses/73253/discussion_topics/663768) · [Canvas 上传页](https://canvas.ust.hk/courses/73253/assignments/466125)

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
| 11 月 22 日 | [Presentation Updates](https://canvas.ust.hk/courses/73253/discussion_topics/659120) | 最终 5 分钟流程、提前三个顺位给题及模型许可。截止日已由 12 月 17 日公告更新。 |
| 11 月 22 日 | [Order of Final Presentation](https://canvas.ust.hk/courses/73253/discussion_topics/659125) | 发布随机顺序和顺序表。 |
| 11 月 23 日 | [In-Person Attendance Required](https://canvas.ust.hk/courses/73253/discussion_topics/659506) | 明确全员到场，沿用其余更新后的安排。 |
| 12 月 16 日 | [New API Key for Final Project](https://canvas.ust.hk/courses/73253/discussion_topics/663616) | 更新 HKGAI 授权。密钥只在本地配置。 |
| 12 月 17 日 | [Final Project Submission Guidelines and Deadline Extension](https://canvas.ust.hk/courses/73253/discussion_topics/663768) | 延至 20 日 23:59，公布文件命名和大文件交付方法。 |
| 12 月 17 日 | [API URL Correction and Usage Example](https://canvas.ust.hk/courses/73253/discussion_topics/663770) | 更新 HKGAI 地址和调用示例。 |
| 12 月 18 日 | [API Model ID Update](https://canvas.ust.hk/courses/73253/discussion_topics/663942) | 课程网关的模型 ID 改为 `t2_deepseek-v4-1-flash-1017_fp8_1m`。 |
| 12 月 18 日 | [Final Project Evaluation Dataset](https://canvas.ust.hk/courses/73253/discussion_topics/663962) | 发布十个独立任务，每题独立组建四角色团队。 |
| 12 月 18 日 | [Submission and Optional Evaluation Questions](https://canvas.ust.hk/courses/73253/discussion_topics/663964) | 指定题结果、最终 PPT、最终源码必须提交。其他题为可选。 |
| 12 月 19 日 | [Group Submission](https://canvas.ust.hk/courses/73253/discussion_topics/664014) | 每组交一份，使用提交人的姓名和学号。 |
