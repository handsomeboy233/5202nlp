# NLP Agent Platform

ARIN5202 / MAIE5221 · Go8Team · [Source and history](https://github.com/handsomeboy233/5202nlp)

[Final report](FINAL_REPORT.md) · [Architecture](ARCHITECTURE.md) · [Commit screenshots](docs/contributions.md) · [Release records](docs/results/release-index.json)

Four agents share a task queue. Each owns a separate message history, workspace and memory store. A requester can answer questions, approve sensitive actions and review the resulting files.

## Run the two-task example

From this directory with Python 3.12–3.14 and uv, run

```sh
uv sync --locked
uv run --locked python examples/team_demo.py
```

The example uses [a fictional library register](examples/desk/scenario_1_library/02_task_1.md). Scripted replies exercise the real runtime. It pauses for a question, reloads the session, delegates across two levels and reviews two files. Expect two deliveries, six subtask returns, four reviewer approvals and zero human acceptances. Once dependencies are installed, the example needs no course folder, API credentials, network or Docker.

To inspect the saved files and regenerate the report, use a fresh output directory.

```sh
uv run --locked python examples/team_demo.py --output runs/library-demo
uv run --locked nlp-evaluate --scenario-dir examples/desk --session runs/library-demo/session.json
uv run --locked pytest -q -rs
```

The [file requirements](examples/review-rules.json) apply separately to each task. The CLI can also load this suite from `examples/desk`. Real model requests require an explicit `--allow-live` and an approved DeepSeek or HKGAI configuration. Keep API keys outside the repository. See the [empty template](.env.example).

## Verify the submitted outputs

Run the first command from any checkout. The second checks all 56 output files in the extracted Canvas package. It reconstructs six Git trees and checks the final-test document counts and the separately repaired booking application. Both commands use only the standard library. Run them before creating any databases or caches in the evidence directories.

```sh
python3 -I -S experiments/verify_release.py
python3 -I -S experiments/verify_release.py --artifacts artifacts
```

The [assigned final test](https://drive.google.com/drive/folders/1KLm-Z_zqnuJiW_HnRN_EnsBa34VfHTCT) is package 4 from November 25. The [reproduction instructions](docs/verification.md#复现第-4-号终测题) verify the original downloads offline. The [independent run](docs/results/hall-hkgai-independent.json) used the corrected December 17 HKGAI deployment.

To open the local workbench and browse the built-in mid-test archive, run the following command and visit [the local archive](http://127.0.0.1:7862/midtest).

```sh
uv run --locked nlp-chat --scenario-dir examples/desk --sessions-root runs/library-web --port 7862
```

## 12 月 17 日项目复核

[同队续题的中期记录](docs/performance_report.md#中期记录复核)保留六题人工验收、预约看板的跨日缺陷和工具日志误报。[终测](docs/performance_report.md#期末评测对照)采用 11 月 25 日分发的第 4 号题。课堂运行 168.316 秒，[新版独立复测](docs/performance_report.md#新版独立复测)用时 21.190 秒，两次均已交付，均未获用户验收。两名审稿人仍漏掉了证据范围问题。[逐文件检查与返修](docs/performance_report.md#逐文件检查与返修)另列有编辑辅助的副本。

[架构和恢复机制](docs/architecture.md) · [工作台接口](docs/chat_api_contract.md) · [离线核查流程](docs/verification.md) · [从仓库重建预约修正版](docs/verification.md#从仓库重建预约修正版) · [开发分工与 Git 历史截图](docs/contributions.md)

在工作台顶部点击 **中期测试结果 · 6 项**，可以查看三组中期任务的交付物和验收证据。课堂展示流程与项目交付要求集中记录在 [课程要求汇总](docs/course_requirements.md)。

网页工作台支持新建团队、群聊与私聊、运行控制、澄清与审批、文件预览下载及预算查看。 [连接说明](docs/chat_ui.md) · [桌面预览](docs/evidence/chat-ui-desktop.png) · [手机预览](docs/evidence/chat-ui-mobile.png)

### 11 月开发记录

软件两个任务、[校园 AI 新闻](deliverables/newsroom/campus-ai/README.md)和[写作检测核查](deliverables/newsroom/ai-writing-detectors/README.md)以及[模拟投资方案](deliverables/fund/simulated-proposal/README.md)和[半导体HTML演示](deliverables/fund/semiconductor-outlook/README.md)已通过辅助技术/编辑验收（6/6），这是迭代开发后的集成验收，不是官方成绩或无人工介入成功率。已整理[系统架构说明](docs/architecture.md)、[中期性能报告](docs/performance_report.md)及[展示提纲](docs/presentation_outline.md)。[记忆对照](docs/evidence/memory_probe.md)未观察到收益，结果如实保留。

稳定性复验更新（2026-11-18）：[冻结新任务对照](docs/evidence/frozen_rehearsal.md)两组均在子Agent普通文本交接处停住，预定四个实例0/4获验收，不能用上述成果验收代替新任务成功率。已修复该调度缺陷，默认227项测试通过；工程恢复验证与原失败分开记录，新会话虽生成草稿但耗尽14次预算，仍未验收；下一步优先减少重复确认与无效工具回合。用户确认按一人项目整理真实提交历史。

已交付软件场景两个任务：[预约 CLI](deliverables/meeting-room-booking/README.md)与[交互式使用率面板](deliverables/meeting-room-booking/DASHBOARD.md)。分别通过 9 项/组 Docker 技术检查；面板直接读取预约库，支持日期筛选和实际记录刷新。

```sh
cd deliverables/meeting-room-booking
python3 meeting_room_booking.py init
python3 dashboard.py --serve
```

浏览器打开 `http://127.0.0.1:8000/`。新数据库为空，先使用预约 CLI 添加房间和预约。

ARIN5202 / MAIE5221 课程项目。2026 年 11 月 16 日的迭代记录如下。在第七阶段网页研究与受控 Git 之上，加入**任务级安全 HTML slides 导出**和**六任务 mid-test Markdown 报告**。通用文件工具仍严格只允许 `.md`/`.txt`；Python 源码另由三个仅限 `.py` 的分块源码工具管理，它们只读写当前 Agent 私有 workspace，不执行代码。只有显式启用且当前正在执行的任务才能使用 `render_html_slides`。报告只根据外部场景和已保存 session/人工 verdict 生成，不从 `finish_task` 推断成功，也不冒充官方质量基准。

现有 `nlp-agents` 命令、三个离线 demo、最小双 Agent demo、mid-test 四角色运行时和旧 v1 session 保持兼容；旧 session 的 HTML 任务列表默认为空。scripted provider 只验证调度/持久化/恢复管线，不代表模型自主能力或课程官方成绩。

## 启动

需要 Python 3.12+、uv 和（仅代码执行时需要）Docker。在仓库根目录执行：

```bash
uv sync --locked
uv run nlp-agents --provider demo --task 'hello LangGraph world'
uv run nlp-agents --provider file-demo --workspace runs --agent-id course-demo
uv run nlp-agents --provider replay \
  --replay-file tests/fixtures/replay/file_tools.json \
  --task 'Write offline note.'
uv run pytest
uv run ruff check .
```

Docker 沙箱默认镜像为 `python:3.12-slim`。首次使用前显式准备镜像（程序不会自动 pull）：

```bash
docker pull python:3.12-slim
```

之后可显式启用沙箱：

```bash
uv run nlp-agents --provider demo --sandbox docker \
  --docker-image python:3.12-slim --task 'hello sandbox'
```

运行最小双 Agent 委派 fixture：

```bash
uv run nlp-agents --provider collaboration-demo --sandbox docker \
  --docker-image python:3.12-slim --workspace runs/collab
```

`demo` 是明确标记的离线测试替身，不调用大模型。它调用真实的 `count_words` 工具，再经 LangGraph 将工具结果回传，预期 `word_count` 为 3、`model_calls` 为 2。

`file-demo` 也是确定性离线演示，不调用模型。它通过工具注册表依次执行 write -> read -> update -> read -> delete，再读取已删除文件并列出目录，以实际结果生成 `checks` 和 `verified`。这不是 AI 自主完成任务，只验证工具层与工作区边界。

`replay` 读取 JSON 测试夹具，按顺序精确匹配请求并返回固定 assistant 响应，不发起任何网络请求。仓库内的合成夹具覆盖一次 `write_text` 文件工具调用及其工具结果后的最终响应；它只是测试数据，不是真实模型运行记录。

## Mid-test 四角色团队运行时

新增 `nlp-team` 入口，从**仓库外部**的课程 mid-test 目录加载场景，不复制课程 Markdown 到 Git。加载器解析角色表、`## Role (agent_id)` 提示词代码块和两个任务文件，校验恰好四个角色、两个有序任务以及表格/章节一致；忽略 `__MACOSX`，拒绝未知/穿越场景 id 和符号链接逃逸，且不执行任何场景内容。

稳定的场景 id 和角色 id：

| 场景 id | 角色 id |
| --- | --- |
| `scenario_1_software_engineering` | `lead`, `dev`, `qa`, `release` |
| `scenario_2_newsroom` | `chief_editor`, `reporter`, `fact_checker`, `editor` |
| `scenario_3_securities_fund` | `fund_manager`, `research`, `risk`, `marketing` |

```bash
uv run nlp-team scenarios list \
  --scenario-dir /path/to/course-project-materials/mid-test
uv run nlp-team scenarios inspect \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_2_newsroom
uv run nlp-team init \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_1_software_engineering \
  --session runs/midtest/software/session.json --provider school
uv run nlp-team start-task --session runs/midtest/software/session.json --task 1
uv run nlp-team run --session runs/midtest/software/session.json --allow-live
uv run nlp-team reply --session runs/midtest/software/session.json \
  --request-id human-0001 --text 'Use a compact table.'
uv run nlp-team start-task --session runs/midtest/software/session.json --task 2
uv run nlp-team run --session runs/midtest/software/session.json --allow-live
uv run nlp-team status --session runs/midtest/software/session.json
uv run nlp-team accept-task --session runs/midtest/software/session.json \
  --task-id 1 --evidence 'Human reviewed the delivered artifact and checks.'
uv run nlp-team reject-task --session runs/midtest/software/session.json \
  --task-id 2 --reason 'Actual failure evidence: required output is missing.'
uv run nlp-team memory list --session runs/midtest/software/session.json --agent-id lead
uv run nlp-team memory validate --session runs/midtest/software/session.json \
  --agent-id lead --memory-id mem-0123456789ab --evidence 'Human checked the lesson.'
uv run nlp-team memory revoke --session runs/midtest/software/session.json \
  --agent-id lead --memory-id mem-0123456789ab --reason 'Superseded.'
uv run nlp-team export --session runs/midtest/software/session.json \
  --output runs/midtest/software/export.md
```

当前 `session.json` 与同级 `<name>-workspaces/` 均在 Git 忽略的 `runs/` 下。状态 JSON 带 `schema_version`、原子替换和加载校验；每个角色有独立 prompt、受限历史、provider state、私有 `.md`/`.txt` workspace 和独立 Docker sandbox。群聊发给全部角色，私聊只发给目标角色；事件日志记录 `task_id`、`sender`、`recipients`、`timestamp`、`status`。

活动角色通过模型返回普通 assistant 内容或工具调用。动态协作工具为 `delegate_task`、`send_message`、`ask_human`、`finish_task`，并与现有文件工具及显式 `execute_python` 一起注入。委派只接受已知非自身角色，检查深度/跳数和依赖链循环；调度队列由实际委派产生，而不是固定角色轮转。所有角色共享一个全局 request/step 预算，失败尝试也计数；耗尽后先持久化 `budget_exhausted`，不再发额外请求。

推理时只向 provider 发送的 system 消息追加不超过 3000 字符的通用 harness context：实际 role id/name 名单、当前 agent、受限的当前 work item、剩余全局 model calls 与 output cap、私有 workspace，以及“每 turn 一个小工具动作、合适时用 `delegate_task`、只对阻塞歧义用 `ask_human`、只读列目录用 `list_files`、不要输出长分析/整个计划”等指导。该 context 不含其他角色的私聊、文件或记忆，不硬编码任务内容，也不强制固定路线；state 中教师提供的 role prompt 保持 byte-for-byte 不变。`finish_task` 的上下文明确说明交付不等于人工验收，关键操作可能需要审批。

成功入队 delegation 后，调度器让出当前 agent，使排队接收者获得下一 turn；parent continuation 只在 child 结果返回后入队一次，保留原 queue、深度/跳数/循环计数和全局预算。delegated child 调用 `finish_task` 时只完成该 subtask：记录 `subtask_completed`（含 sender、recipient、root task id）、向 parent 发送有界结果摘要并唤醒 parent，不会把顶层 task 标成 delivered；顶层 `finish_task` 的交付语义保持不变。旧 session 中双重编码的 tool envelope 只在 provider 发送副本中单层解包，匹配 `tool_call_id` 且保留普通 JSON observation，不重写已保存历史。以上是通用协调机制的离线修复；未证明 HKGAI 的 512/1536 输出现象或截断来源，也未声称模型调用效率提升，需后续有界 live probe 测量。

`ask_human` 会持久化 waiting 状态、请求 id、角色、任务、问题和精确的剩余工具批次，并在同一响应后续工具调用（包括文件写入）之前返回。`reply` 只接受一次并恢复正确角色。live 团队默认要求对关键 Python 执行做人工审批：待执行调用与剩余批次持久化，批准后仅执行一次，拒绝则返回 `human_rejected` 工具错误。

### 文本交付前的独立复核

在网页新建会话时，在 **Draft reviewers** 勾选需要把关的角色。默认不勾选。新闻组可以选择事实核查员和编辑。命令行在 `nlp-team init` 使用新闻组模板时添加 `--reviewer fact_checker --reviewer editor`。设置对会话内的每道题生效，适用于以文本文件交付的任务。

负责人调用 `request_review`，将所有交付文件的相对路径放进 `paths`。最多 4 个非空 UTF-8 文本文件，扩展名为 `.md` 或 `.txt`，合计最多 16 KiB。每位审稿人单独收到选中的稿件，使用 `finish_task` 返回意见和 `review_decision`。全部选择 `approve` 且文件内容未变时才能交付。要求修改时必须再次提交整组文件。工作台和 `nlp-team status` 会显示本轮进度。人工验收另行记录。

每轮每位审稿人至少占用一次模型请求和一次委派，负责人还需请求模型完成送审和交付。默认整个会话最多委派 6 次，普通委派与复审共用额度。请根据题数、审稿人数和预计修改次数设置预算。例如，两名审稿人需要保留至少四个回合。错过送审时机后，界面显示剩余额度和所需回合数，系统保留进度，不会自动加额。负责人自行选择送审范围，首次漏选的文件无法得到复核保证。

#### 可选的逐文件检查

运行 `nlp-team init` 时可配合 `--reviewer` 传入 `--review-rules rules.json`。下面的例子要求第一题同时送审一份公告和一份短答。第二题仍保留角色审稿，文件由负责人选择。

```json
{
  "1": {
    "bulletin.md": {"min_words": 40, "max_words": 80, "required_phrase": "Training only"},
    "reply.txt": {"max_words": 30, "required_phrase": "Training only"}
  }
}
```

规则按任务编号隔离。每个列出的文件都要提交，不能另加私人笔记。字数按空白拆分，只计含英文字母或数字的项，包括标题和表格。必备短语按完整词组匹配，忽略大小写，归一化空白与全半角。Markdown 的链接地址、注释和代码不作声明证据。这是措辞和篇幅检查，事实准确性、否定语义、读者能否理解仍需审读。仅当委托人明确需要固定用语时启用。

检查失败时只给负责人返回文件名、规则与问题，尚未分发稿件或扣减委派次数。校验通过后，系统将规则摘要和文件摘要与本轮审稿绑定。若修改规则，须新建会话。检查失败仍消耗产生此次送审动作的模型请求。详见[工作台接口](docs/chat_api_contract.md)和[回归测试](tests/test_review_rules.py)。

#### 负责人错过最后一次送审机会

若任务因 `review_budget` 暂停，且恰好还够每位审稿人各处理一次并由负责人交付，操作者可以先核实当前文件，再显式运行下列命令。它只使用初始化时为该题指定的全部文件和审稿人。未配置逐文件规则时无法使用。

```bash
uv run nlp-team queue-review --session runs/example/session.json --task-id 1
```

命令本身不调用模型，不提高预算。通过相同的文件检查后，它会消耗相应的委派次数，并在事件和评测报告中标明操作者送审。再用原会话的 `run` 命令继续。任何一人要求修改或文件内容发生变化，都不能交付。人工验收仍需另行记录。

### 失败诊断与显式 `retry-task` 恢复

2026-11-16 的一个真实 HKGAI session（不是本仓库测试的成功案例）：第一次请求检查 workspace，人工批准后 `execute_python` 成功返回 exit0（workspace 为空）；第二次响应 `completion_tokens=512`（当时 per-request cap 为 512），既没有 `content` 也没有 `tool_calls`。运行时记录 `invalid_model_reply`，task 1 变为 `failed`，`active_item=None`，`queue=[]`，`requests_used=2`，全局 `max_requests=12`，usage total=3936。该 session 当时未保存 `finish_reason`，因此不能事后断言其值。**已完成的工具调用和人工审批不得重跑。**

现在 provider 会读取 `choices[0].finish_reason`；若为 `length` 或 `max_tokens`，立即抛出 `ProviderOutputLimitError`（`code=provider_output_limit`），即使响应里含部分或看似合法的 `tool_calls` 也不会执行。失败诊断只保留有界、清洗后的 `finish_reason`，不带响应正文、reasoning 或密钥；usage 仍只记一次。不会自动重试，也不会自动提高 output cap。普通 `stop` / `tool_calls` 响应的既有形状不变。

只有 `failed` 且人工 verdict 仍为 `unreviewed` 的任务可以显式重试；`delivered` / `accepted` / 已 review / active / `pending_human` / `budget_exhausted` 都会被拒绝。重试保留 requests/steps/usage、原始 `started_at`、历史消息与 tool observations、artifact、memory 和故障事件，只把失败角色/action context 重新入队，不重放先前的 tool batch 或审批。新失败会保存 `retry_item` / `failed_agent`；旧 session 缺失这两个字段时，从该任务最后一次 `agent_activated` 恢复失败角色，不会静默退回 scenario leader。若预算已耗尽则拒绝，不重置。

```bash
# 只加载 session、不构造 provider、不发网络请求
uv run nlp-team retry-task --session runs/midtest/software/session.json \
  --task-id 1 \
  --reason 'Explicit admin retry after provider_output_limit; prior tools must not rerun' \
  --max-output-tokens 2048
# 真正执行重试步骤时仍需显式 live 开关
uv run nlp-team step --session runs/midtest/software/session.json --allow-live
```

`--max-output-tokens` 可选，必须为正整数且不超过 8192；修改只针对该 session 的 per-request cap 并持久化，全局 `max_requests` 不变。`task_retry` 事件记录 old/new cap、reason 和 original error；原 `provider_error` 事件保留。重试只清除执行失败状态，不修改 scenario 任务原文。该机制尚未在该真实 session 上执行，不能据此声称任务已恢复成功。

`finish_task` 只表示**交付**，不是已验证成功，也不会自动产生 accepted 记忆。`accept-task` 仅接受已交付的顶层任务且必须提供显式 evidence；`reject-task` 必须提供 reason。人工 verdict（`accepted` / `rejected` / `unreviewed`）单独持久化，不改变任务的 `status`、`delivered` 或旧 `human_acceptance` 字段。pending/running/budget_exhausted 任务不能验收，模型没有验收或验证工具。

新增 `remember_experience(lesson, keywords, evidence)` 工具：模型只能提出**候选**记忆，候选不会因模型声称成功而被信任或检索。每个 Agent 的候选/已验证/已撤销记录存放在 session 同级 `memory/<agent-id>.json`，与其他 Agent 的历史和 workspace 分开。人工 `memory validate` 要求源任务已被 `accept-task` 接受，或已被 `reject-task` 拒绝且给出实际失败原因；不会因任务验收而批量自动提升。只有 validated 记录会按当前任务文本的确定性关键词重叠检索，最多 3 条 lesson+evidence，仅注入**所属 Agent** 的 provider system context，不永久追加到历史，也不会进入其他 Agent 上下文或群聊事件。`memory revoke` 立即停止检索。导出 Markdown 包含群聊、逐角色明确标注的私有对话、人工/管理员动作、完整事件日志、artifact manifest（size + sha256）、usage、计数、wall/active 时间，以及 accepted/rejected/unreviewed 计数和明确的顶层任务分母；这些是人工 verdict 统计，不是官方完成率。

课程 Scenario 3 Task 2 要求 HTML slides，因此新增一个**任务级例外**：`init --allow-html-task 2` 只对真实任务 id 生效，且只在该任务为 active task 时向模型暴露 `render_html_slides(source_path, output_path, title)`。通用 `read_text`/`write_text`/`list_files` 仍只接受和列出 `.md`/`.txt`，不会因为输出文件存在而变成通用 `.html` 工具。人类/管理员也可以在相同 gate 下运行 `render-slides`（不构造 provider，不调用模型）。详见下文第八阶段。

细节与限制见 `docs/midtest_requirements.md`。

## 第七阶段：WebResearch 与 GitWorkspaceService

两个服务默认关闭，必须显式启用。Web 的启用开关独立于 `--allow-live`：离线/scripted 团队也可以启用研究工具而不构造 live 模型。

```bash
uv run nlp-team init \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_2_newsroom \
  --session runs/midtest/news/session.json --provider scripted \
  --allow-web --web-max-requests 8 --web-max-results 5 \
  --web-dns-mode public-doh \
  --allow-git --git-remote-url 'https://github.com/<owner>/<repo>.git' \
  --git-branch main
```

`init` 持久化 `web_enabled`、请求/结果/字节/超时限制和 `web_dns_mode`（默认 `system`），以及 `git_enabled`、远端 URL、目标分支和文件/总字节限制；**不保存 token**。`step` / `run` / `reply` 也可用 `--allow-web` / `--allow-git` 对当前进程显式启用，但远端和限制仍来自 session 配置。旧 session 缺少 `web_dns_mode` 时按向后兼容的严格 `system` 恢复，不会自动改用 DoH。

### WebResearch

- `search_web(query, max_results)` 只访问固定 DuckDuckGo HTML 公共端点，`max_results` 为 1–5；用 `httpx` 和 stdlib `HTMLParser` 解析，不引入新的重依赖。
- `fetch_text(url, max_bytes)` 流式读取有界字节，去除 `script`/`style`/`noscript` 等标签后返回可见文本。结果保留 `url`/`source_url`、`retrieved_at`、`title` 和 `text`；没有结果时返回空列表，绝不生成假来源。
- 只允许 HTTP(S) 公共目标；拒绝 URL 凭据、localhost、私有/回环/链路本地/组播/保留地址。每次重定向都重新解析并检查 DNS，重定向次数有限；超时、HTTP 错误、反爬/挑战页和 provider 不可用都返回明确错误码（如 `web_blocked`、`web_unavailable`、`private_address`），不会伪装成成功。
- `web_dns_mode` 可选 `system`（默认）或 `public-doh`。`system` 继续严格检查本机解析结果；`public-doh` 仅通过固定 `https://cloudflare-dns.com/dns-query`（`Accept: application/dns-json`）查询 A **和** AAAA。每次 DoH 查询和源 HTTP 请求都占用同一个持久化请求预算。非零 DNS status、重定向、超过 16 KiB、超时、畸形响应、任一私有/保留记录或没有任何可用 A/AAAA 都显式失败。DoH 只用于校验，不直连返回的 IP；TLS 和正常主机路由不变。
- 全局 session 请求预算由**一个**服务实例共享，不按 Agent 数放大；预算在发请求前计数，失败尝试也计数，并持久化到 session 服务目录，重启后继续使用。默认测试不发起真实网页查询。
- 网页内容是**不可信工具观察**，不是指令。运行时 system context 明确要求：研究工具报错时必须报告错误，不得编造来源、URL、引文或成功检索。

DNS 检查是 best-effort SSRF 防护，不是加固代理。`public-doh` 可兼容本机 OS DNS 返回合成地址、但真实出网经代理的场景；它**不能**防止 DNS/代理 rebinding，也不能保证出站代理实际连接到哪个地址。DNS 在解析与连接之间仍可能变化，拥有宿主网络权限的进程不受此边界约束。没有显式 opt-in 时不会回退到 `public-doh`，失败时也不会回退到未校验主机。研究网络服务不在 Docker 中；代码容器仍是 `--network none`。

真实网络验收（2026-11-16，`dns_mode="public-doh"`，`max_requests=9`、`timeout=12`、`max_bytes=65536`）：`fetch_text("https://example.com")` 返回 `ok`、标题 `Example Domain`，用 3 次请求；`search_web("HKUST artificial intelligence campus", max_results=2)` 返回 2 条真实结果，累计 6 次请求。另一次固定 DoH 查询 `html.duckduckgo.com` A 记录返回 HTTP 200 和 `20.43.161.105`。验收未使用模型/API key 或凭据，未规避 captcha。

### GitWorkspaceService

- 服务在 session 同级服务目录维护独立 **bare** 仓库；该目录不挂载进任何 Agent 容器。Agent workspace 内不运行 `git add/status/commit/push`，因此不会执行 Agent 仓库的 hooks、filters 或 config。
- `git_snapshot_commit(paths, message)` 只接受显式选择的普通文本文件：拒绝绝对路径、`..` 穿越、隐藏路径/`.git`、符号链接、非文本后缀、超大文件和超总字节。服务用 `hash-object --no-filters`、受控临时 index、`write-tree`、`commit-tree` 创建真实 commit 和 manifest；author 是显式配置的非人类默认身份，不伪造人类作者。
- 远端只允许初始化时提供的 `https://github.com/<owner>/<repo>.git`，拒绝凭据、query/fragment 和非 GitHub 主机；目标固定为 `refs/heads/<safe-branch>`。push 只推送指定的、本服务已记录的不可变 commit，不使用 force/delete/任意 refspec。
- 每次 push 都走现有 HITL approval：pending action 冻结 commit、remote 和 target branch；approve 后才调用一次 push，reject 不调用。恢复时使用冻结的 commit，模型参数若被改成其他 commit 会被拒绝。
- token 只从宿主环境 `NLP_GITHUB_TOKEN` 读取；缺失时返回可操作错误。token 不写入 session、服务状态或日志，不出现在命令 argv 中；Git 子进程只继承受控的最小环境，不使用系统/全局 Git 配置。
- 默认测试只用 `tmp_path` 和真实本地 Git plumbing 检查 tree/commit/manifest，不访问 GitHub。真实 Docker 测试仍只覆盖既有沙箱用例。

### 本阶段限制

- 研究工具只抓取公开 HTTP(S) 文本，不做浏览器渲染、Cookie 会话、搜索 API 配额管理或加固 SSRF 代理。
- Git 服务只支持一个固定 GitHub 远端和固定分支；没有 merge、branch 管理、PR、force push、delete 或任意 refspec。
- UI 和记忆消融实验仍未实现。HTML slide 只在显式启用的任务中出现；报告是本地 harness 指标，不是官方成绩。

## 第八阶段：任务级 HTML slides 与六任务报告

### 任务级 HTML slide exporter

HTML 是单一、显式的任务例外。`slides.py` 只读取所属 Agent workspace 内的有界 `.md`/`.txt` source，按**显式 `---` 行**分页，用标准库渲染简单标题、项目符号和段落；所有 source/title 内容都经过 HTML escaping，不支持 raw HTML、外部脚本/样式/图片或远程 fetch。生成的单个 `.html` 是 standalone 文件，内含固定 CSS/JS：键盘左右键、可见 Previous/Next 按钮、slide counter，以及无 JavaScript 时顺序显示全部 slide 的 fallback。

```bash
uv run nlp-team init \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --scenario scenario_3_securities_fund \
  --session runs/midtest/fund/session.json --provider school \
  --allow-html-task 2
# 只启用 task 2；task 1 没有该工具，也不会出现 magic scenario 触发。
uv run nlp-team start-task --session runs/midtest/fund/session.json --task 1
uv run nlp-team start-task --session runs/midtest/fund/session.json --task 2
```

人类/管理员可直接渲染，使用同样的 per-task gate，且不构造 provider：

```bash
uv run nlp-team render-slides \
  --session runs/midtest/fund/session.json \
  --agent-id marketing --task-id 2 \
  --source slides.md --output task2-slides.html --title 'Semiconductor Industry'
```

输入 source、slide 数、输出字节都有上限；source/output 的绝对路径、`..`、隐藏路径、符号链接逃逸和错误后缀都会被拒绝。写完后工具会重新读取实际文件并校验大小与 SHA-256，只有文件存在且 hash 匹配才报告成功。导出 descriptor 持久化在 session 中；`export` 的 artifact manifest 会列出授权 HTML 输出并标记 `exists`/`hash_matches`，但通用 `list_files` 仍只返回 `.md`/`.txt`。没有实际非空内容时不会生成“完成”的 HTML。当前没有 PDF/PPT 导出，也没有自动化浏览器视觉 QA；测试只检查离线 HTML 结构、转义和 hash。

### 评测报告与任务清单

`nlp-evaluate` 离线读取外部场景和指定会话。默认中期清单有三个场景、六道题。其他题量可用 [evaluation_suite.json](docs/architecture.md) 明确声明。评测按完整的角色、任务标题和题面快照匹配，拒绝重复会话或来源不符的记录。请把报告保存到题库、角色工作区和私有会话数据之外。

`NOT_RUN` 表示未开始，`UNREVIEWED` 表示已交付且待验收。主完成率的分子只包含人工 `ACCEPTED`，分母包括所有声明的题目。报告另列已启动任务的完成率、拒绝、失败、超时和预算耗尽。下方示例中的路径需要指向实际的题目和运行目录。

```bash
uv run nlp-evaluate \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --session runs/midtest/software/session.json \
  --session runs/midtest/news/session.json \
  --session runs/midtest/fund/session.json \
  --output runs/midtest/report.md
```

报告将子任务的显式完成、普通文本回传、上级验收与人工验收分开统计，保留旧版显式完成比例用于复算。每题列出原始指纹和计时，可核验的交付用时另行相加。会话级请求和等待时间按会话汇总。经验命中、保留的工具回执及缺失数量均有独立说明。导出报告仍含本地路径和验收证据，分享前请逐项核对。完整的角色对话只在显式管理导出中出现。

## Docker Python 沙箱

`DockerSandbox` 绑定一个 `Workspace`，只把该 Agent 的私有目录挂载到容器 `/workspace`。Python 源码作为**字符串经 stdin** 传入，容器命令固定为 `python -`；源码不会进入 argv，也不经过宿主 shell。

执行的 Docker CLI 使用 `subprocess` 参数列表，关键约束包括：

- `--network none`；
- `--cap-drop ALL`、`--security-opt no-new-privileges`；
- `--user UID:GID` 映射当前用户；若当前用户是 root，则使用 `65534:65534`，不额外授予 root；
- `--read-only` 根文件系统，`/tmp` 使用受限 tmpfs；
- `--memory` / `--memory-swap`、`--cpus`、`--pids-limit`；
- 单次执行超时（默认 10 秒），超时后用唯一容器名显式 `docker rm --force` 清理；
- stdout/stderr 分别有界读取（默认每路 16 KiB），超出部分丢弃并标记截断；
- 只允许一个 bind mount：当前 Agent 的 `agent_dir` -> `/workspace`；不挂载 Docker socket、父目录或其他 Agent 目录；
- 不转发宿主环境变量（不注入 API key），只设置无敏感的 `HOME=/tmp`、`PYTHONUNBUFFERED=1`；
- 使用 `--pull=never`。镜像不在本地时返回结构化 `image_unavailable`，并给出 `docker pull <image>`，不会在常规执行中静默拉取。

构造容器前会重新检查 Agent 目录：拒绝目录本身是符号链接、解析后逃出 workspace root、或与创建 `Workspace` 时解析结果不一致的路径。

`run()` 返回 `exit_code`、`stdout`、`stderr`、`timed_out`、`stdout_truncated` / `stderr_truncated`、`duration_seconds`、`ok` 等字段；超时返回 `code=timeout`，本地镜像缺失返回 `code=image_unavailable`。源代码类型和大小（默认 64 KiB）、镜像引用、内存/CPU/PID/输出限制都会被校验。

**边界说明：Docker 沙箱提供进程、文件系统和网络层面的额外约束，但不是“完全保护”。** 容器共享宿主内核，Docker daemon 本身是高权限宿主服务，工作区仍可写，镜像与依赖供应链也未审计。不要在没有独立威胁模型的情况下运行真正不可信的代码。

## 代码执行工具

工具注册表默认包含六个 `.md`/`.txt` 文本工具和三个 `.py` 源码工具（源码工具不会执行代码）。只有在调用方**显式传入 `sandbox`** 时，才增加：

| 工具 | 参数 | 行为 |
| --- | --- | --- |
| `execute_python` | `code` | 在该 Agent 的 Docker 沙箱中经 stdin 执行 Python，工作目录 `/workspace` |

没有显式 sandbox 的图、`file-demo`、replay 夹具和普通进程模式都不会注册或执行代码工具。CLI 使用 `--sandbox docker` 明确启用，并可配置：

```text
--docker-image             默认 python:3.12-slim
--sandbox-timeout          默认 10 秒
--sandbox-memory           默认 128m
--sandbox-cpus             默认 0.5
--sandbox-pids-limit       默认 64
--sandbox-max-output-bytes 默认 16384（每路）
--sandbox-max-code-bytes   默认 65536
```

结构化工具错误包括非字符串代码、代码过大、镜像不可用、Docker 不可用、工作区逃逸和超时等。

### Python 源码分块工具

默认注册表新增三个仅操作当前 Agent 私有 workspace 内 `.py` 文件的源码工具；它们只写文件，不执行、不调用 shell，也不增加通用 `.html` 或其他后缀入口：

| 工具 | 参数 | 行为 |
| --- | --- | --- |
| `read_python` | `path` | 读取不超过 64 KiB 的 `.py`，返回 `content`、`sha256`、`size_bytes` |
| `write_python` | `path`, `content`, `expected_sha256`（可选） | 默认仅创建；覆盖必须提供并匹配现有文件 SHA-256 |
| `append_python` | `path`, `content`, `expected_sha256`（必填） | 仅当 SHA-256 精确匹配时追加；旧 hash 重放被拒绝且不改动字节 |

每次 `content` 最多 4096 UTF-8 bytes（约 40 行），文件总计最多 64 KiB。实现拒绝绝对路径、`..`、隐藏路径、任意符号链接（含中间目录）、非 `.py` 后缀、非法 UTF-8、超限内容和未知参数；写入先落到同目录临时文件，再 `os.replace` 原子替换。写/追加只返回 `path`、`sha256`、`size_bytes`，不回传整份文件。通用 `read_text`/`write_text`/`list_files` 仍只处理 `.md`/`.txt`。

实际输出上限失败记录：开发者曾在一次 4096 output-cap 请求中尝试生成完整程序，请求达到上限，未产生可交付文件；该 session 共 6 次请求、22476 tokens。上述分块工具只提供可增量写入的机制，**尚未测量 token 成本变化，也未证明任务已交付或成功**。

### 跨角色源码 artifact 传输

`TeamRuntime` 另有两个协作工具，仅用于显式发布/导入已有文件；它们不执行代码，也不改变通用文件工具的 `.md`/`.txt` 边界：

| 工具 | 参数 | 行为 |
| --- | --- | --- |
| `publish_artifact` | `path`, `recipients` | 从执行角色自己的 workspace 读取一个不超过 64 KiB 的 `.py`/`.md`/`.txt`，校验后把不可变快照存入 session 服务目录（不在任何 Docker mount 内），持久化 id/owner/task/hash/ACL，只返回元数据 |
| `import_artifact` | `artifact_id`, `destination` | 仅允许 ACL 内角色导入；重新校验快照 hash，复制字节到调用者 workspace 的同后缀目的路径，不覆盖不同内容；相同内容重复导入幂等 |

发布/导入事件与 manifest 只含路径、owner、task、size、hash 和 ACL，不含源码正文，也不列举私有 workspace。`.html`、隐藏路径、绝对路径、`..`、符号链接、非法 UTF-8、超 64 KiB、跨后缀目标和未授权角色都会被拒绝。导入使用整文件 64 KiB 上限，不复用 4096-byte 源码 chunk 限制。通用 QA 链路：开发角色写入 tiny `.py`，`publish_artifact` 给 QA role id 并发送返回的 artifact id；QA 用 `import_artifact` 导入自己的 workspace 后，继续用原有 Docker `execute_python` 测试。代码执行仍保留既有 HITL，文件复制不新增审批。旧 `CollaborationBus` 仍是独立的 `.md`/`.txt` 离线 fixture，不是此运行时路径。

## 最小双 Agent 委派

`collaboration.py` 实现一个隔离的、可测试的双 Agent 路径：

1. Coordinator 通过 `CollaborationBus.delegate_task` 向 Coder 分配一个具体 task；
2. Coder 使用自己的 `Workspace` 和 Docker 沙箱调用 `execute_python`，在 `/workspace/result.txt` 生成结果，同时留下一个不发布的私有文件；
3. Coder 只发布 `result.txt` 的描述符（owner、相对 path、text 类型、size、sha256、授权 importer）；
4. Coordinator 只导入 `imports/result.txt` 这一个 artifact，不复制目录；校验 size/sha256 和词数后，在自己的 workspace 写 `summary.md`。

事件是带类型的 dict，包含 `type`、`sender`、`recipient`、`task_id`、`status`。`delegate_task` 会拒绝未知 Agent、自委派、循环链、超过深度/跳数上限的任务。消息只进入 recipient 的私有 inbox；发布/导入需要显式授权，路径、后缀、大小、符号链接逃逸和 descriptor 篡改都会被拒绝。Coordinator 与 Coder 的私有 provider 历史不共享，事件 trace 只包含任务、状态和 artifact 描述符。

CLI 输出包含 `events`、`inboxes`、`artifacts`、`checks` 和 `verified`。该 demo 固定标记为：

```text
fixture=true, autonomous=false, provider=collaboration-demo
```

它**不是模型自主协作、协商或群聊**，只是验证委派、隔离、授权和 artifact 导入管线。

## 文件工具与边界

工具注册表默认包含：

| 工具 | 参数 | 行为 |
| --- | --- | --- |
| `count_words` | `text` | 统计空白分隔词数 |
| `read_text` | `path` | 读取工作区内的 `.md` / `.txt` |
| `write_text` | `path`, `content` | 创建或覆盖 `.md` / `.txt` |
| `update_text` | `path`, `content` | 仅替换已存在文件的完整内容，不会静默创建 |
| `delete_file` | `path` | 删除已存在文件 |
| `list_files` | 无 | 递归列出工作区内的 `.md` / `.txt` |
| `read_python` | `path` | 读取工作区内有界 `.py` 源码及 SHA-256 |
| `write_python` | `path`, `content`, `expected_sha256`（可选） | 创建 `.py`；覆盖需匹配现有 SHA-256 |
| `append_python` | `path`, `content`, `expected_sha256` | 追加 `.py` 源码块；必须匹配现有 SHA-256 |

每个 Agent 的根目录是 `<workspace>/<agent-id>`。实现会拒绝绝对路径、`..` 穿越、反斜杠路径、符号链接逃逸、非法 Agent ID、非文本后缀、超过 64 KiB 的文件和非法 UTF-8 文本。

普通文件工具仍是当前进程内的文件系统路径约束；只有显式 `--sandbox docker` 才提供容器代码执行。不能把进程内路径检查当作容器隔离。

## 回放夹具

夹具格式为：

```json
{
  "exchanges": [
    {
      "request": {"messages": [], "tools": []},
      "response": {"role": "assistant", "content": "..."}
    }
  ]
}
```

每次 `respond(messages, tools)` 都会用 canonical JSON 同时比较 `messages` 和 `tools`，并拒绝顺序不匹配、响应耗尽、非法顶层结构、非 assistant 响应或损坏的 tool call 结构。夹具只保存测试输入/输出，不保存密钥或个人凭据。默认无 sandbox 时工具列表保持原样；显式启用 sandbox 会改变工具列表，因此需要匹配的夹具。

## 调用预算与用量

每个网络 Provider 使用 `CallBudget`，包含三个必须为正的限制：

- `--max-model-calls`：Provider 请求尝试次数上限，失败尝试也计数，本轮不自动重试；
- `--max-output-tokens`：每次请求的输出 token 上限，DeepSeek 使用 `max_tokens`；
- `--timeout`：HTTP 超时秒数。

预算在发出网络请求前检查。图循环的默认模型调用上限会收敛到 Provider 的 `max_calls`，避免用任意递归上限代替真实预算。响应中的 `usage.prompt_tokens` / `completion_tokens` / `total_tokens` 必须是合法非负整数才会累加；缺失或无效时对应聚合值保持 `null` 并增加 `unknown_calls`，不会伪装成 0。CLI 输出 `provider_requests` 与 `usage`。

## DeepSeek 与学校适配器

真实调用必须显式加 `--allow-live`；缺少该开关时在创建工作区或发起网络请求之前失败。默认 Provider 仍是离线 `demo`。

```bash
export DEEPSEEK_API_KEY='你的密钥'
export DEEPSEEK_MODEL='账户可用的模型名称'
uv run nlp-agents --provider deepseek --allow-live \
  --max-model-calls 2 --max-output-tokens 256 --timeout 30 \
  --task 'Count the words in: hello world'
```

DeepSeek 适配器直接调用官方 HTTPS API，请求带 `max_tokens`，并显式发送 `thinking: {"type": "disabled"}`，不自动重试或回退到其他模型服务。

学校传输适配器支持两种鉴权，每次必须且只会发送一种 header：

- `SCHOOL_AUTH_MODE=api-key`（HKUST 默认）：只发送 `api-key: <key>`，兼容 HKUST GenAI 网关；
- `SCHOOL_AUTH_MODE=bearer`（课程 HKGAI 新地址的默认值）：只发送 `Authorization: Bearer <key>`。

使用 [12 月 17 日更正的 HKGAI 接口](https://canvas.ust.hk/courses/73253/discussion_topics/663770)和[新密钥](https://canvas.ust.hk/courses/73253/discussion_topics/663616)。新接口校验模型、请求路径、Bearer 鉴权和响应型号。旧会话绑定原网关，换地址时请新建会话。以下 Bash 示例在本机隐藏输入密钥。

```bash
export SCHOOL_API_BASE_URL='https://test-new-api.hkchat.app/v1'
export SCHOOL_MODEL='t2_hkgai-v3_fp8_1m_e7'
export SCHOOL_AUTH_MODE='bearer'
read -rsp 'HKGAI key: ' SCHOOL_API_KEY && echo
export SCHOOL_API_KEY
uv run nlp-agents --provider school --allow-live \
  --max-model-calls 2 --max-output-tokens 384 --task 'Reply briefly with Hello.'
unset SCHOOL_API_KEY
```

使用 HKUST GenAI 网关时，设置 `SCHOOL_API_BASE_URL='https://hkust.azure-api.net/hkust-genai/v1'` 和 `SCHOOL_AUTH_MODE='api-key'`，模型必须显式配置为课程许可的 DeepSeek 或 HKGAI 部署。共享网关必须回显所选型号。详见[本地检查与历史证据](docs/verification.md)。

适配器只接受 HTTPS base URL，拒绝 URL 中的凭据、查询串和 fragment，不跟随重定向；`SCHOOL_TOKEN_PARAMETER` 只允许 `max_tokens`（默认）或 `max_completion_tokens`，payload 不含 DeepSeek 的 `thinking` 字段。非法 `SCHOOL_AUTH_MODE` 会在发起请求前失败。

课程接入验证进度：HKGAI 已完成真实工具调用及软件/新闻两组交付；DeepSeek 官方 `deepseek-flash` 已通过模型列表查询和真实工具回传验证，已完成基金场景。当前固定六任务中 6/6 已辅助技术/编辑验收，不是官方成绩。角色分工与协调者介入如实记录；不能声称每个任务四角色均贡献或完全自主。真实密钥不入库；HKGAI 配额未知，不与独立 HKUST 网关额度混同。

程序不自动读取 `.env`；`.env.example` 仅是变量占位模板。不要提交密钥或本地凭据文件。

## 测试与验收

默认测试：

```bash
uv run ruff check src tests experiments
uv run pytest -q
```

默认 `pytest` 不运行真实 Docker 用例；Docker 集成测试是显式 opt-in，且**不会自动 pull 镜像**：

```bash
docker pull python:3.12-slim   # 仅首次需要
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
NLP_DOCKER_TESTS=1 NLP_UI_TESTS=1 uv run pytest -q -rs
```

真实 Docker 用例覆盖：执行 tiny Python、无网络、只读根文件系统、两个 Agent 工作区隔离、代码超时后容器清理。若镜像缺失，这些用例会明确 skip 并提示 `docker pull python:3.12-slim`。本轮环境已缓存 `python:3.12-slim`；第八阶段默认测试与 opt-in Docker 测试结果见进度记录。

## CLI 输出与退出码

成功时输出 JSON，包含 `status`、`provider`、`mode`（`offline` / `live`）、`offline`、`agent_id`、`elapsed_seconds`、`model_calls`、`provider_requests`、`usage` 等字段。`demo`、`file-demo`、`replay`、`collaboration-demo` 明确标记为离线；显式 sandbox 时增加 `sandbox` 元数据。

校验、工作区、图预算或沙箱失败返回 1；Provider 传输失败、回放不匹配/耗尽或 Provider 调用预算耗尽返回 2；参数用法错误由 argparse 返回 2。失败信息以 JSON 写到 stderr，错误文本不包含响应正文、密钥、请求头或 URL query。

## 实现范围与验证记录

- 已实现：真实 LangGraph 模型/工具循环；九种默认工具（六个文本 + 三个 `.py` 源码分块工具）及 schema/运行时校验；每 Agent 文件工作区边界；离线 `demo`、`file-demo` 和精确匹配 `replay`；per-provider 调用/输出/超时预算；失败尝试计数和 usage 汇总；`--allow-live` 显式开关；DeepSeek 与通用学校传输适配器；`api-key` / `bearer` 二选一鉴权；显式 Docker Python 沙箱及有界输出/超时清理；仅在显式 sandbox 下注册的 `execute_python`；离线两 Agent 委派 fixture、私有 workspace、publish/import 授权、深度/跳数限制和事件 trace；外部 mid-test 场景加载器、四角色持久化运行时、模型驱动的动态委派队列、群聊/私聊、HITL 暂停恢复、关键 Python 审批、全局 request/step 预算、原子 JSON 校验、按 Agent 私有经验记忆、人工任务验收和 Markdown 导出；有界 DuckDuckGo 网页研究与 `fetch_text`、全局持久化 web 请求预算、SSRF 目的地检查、独立 bare 仓库 Git snapshot/commit、固定 GitHub 分支 push 审批与冻结 preview、token 环境注入；显式 per-task gate 的 standalone HTML slides、hash 校验导出 descriptor、artifact manifest 中的授权 HTML；`TeamRuntime` 的显式 `.py`/`.md`/`.txt` publish/import 快照传输（含重启、ACL、hash、同后缀和幂等检查）；外部场景驱动的六任务 Markdown 报告、NOT_RUN/UNREVIEWED/ACCEPTED/REJECTED/FAILED/TIMEOUT/BUDGET_EXHAUSTED 分类、source fingerprints、session/usage/wait 去重和代码来源区分；对应离线、mocked、真实本地 Git 和 opt-in Docker 测试。
- 中期六题有项目内的验收记录。终测为本组最后一次课堂展示的宿舍保障核查题。架构、性能报告、展示提纲和 Git 历史截图已归档。[记忆实验](docs/performance_report.md#记忆对照实验)区分命中率和答题质量。[Git 服务真实推送验收](docs/evidence/git_transport_check.md)记录了独立验证仓库的操作。项目按单人贡献记录。课程成绩以教学团队的评阅为准。

## 结构

- `src/nlp_agents/graph.py`：LangGraph 状态图、模型/工具循环、预算收敛与可选 sandbox 绑定。
- `src/nlp_agents/tools.py`：默认工具注册表、schema、运行时校验和结构化观察；sandbox 存在时才加入 `execute_python`。
- `src/nlp_agents/sandbox.py`：绑定 Workspace 的 Docker 命令构造、流式有界输出、超时清理和镜像错误处理。
- `src/nlp_agents/workspace.py`：按 Agent 隔离的文本工作区、边界检查、`.py` 源码的有界读/原子写/哈希保护追加，以及 artifact 源文件校验和整文件复制。
- `src/nlp_agents/collaboration.py`：最小双 Agent 委派、私有 inbox、artifact publish/import 授权和离线 fixture 图。
- `src/nlp_agents/file_demo.py`：确定性离线文件工具演示。
- `src/nlp_agents/providers.py`：demo、replay、DeepSeek、学校传输、CallBudget 和 usage 统计。
- `src/nlp_agents/cli.py`：既有 `nlp-agents` 命令行入口、sandbox/委派开关、限制参数、JSON 输出与退出码。
- `src/nlp_agents/scenario.py`：外部 mid-test Markdown 场景发现、严格解析和路径约束。
- `src/nlp_agents/web_research.py`：有界 DuckDuckGo HTML 搜索、公开目标检查、流式文本抓取、全局持久化 web 请求预算和 WebResearch 工具定义。
- `src/nlp_agents/git_service.py`：独立 bare 仓库、安全文件快照、受控 index/plumbing commit、固定远端/分支 push 和 token 环境注入。
- `src/nlp_agents/slides.py`：任务级 standalone HTML slides、显式 `---` 分页、标准库 Markdown 渲染、HTML escaping、边界/hash 校验。
- `src/nlp_agents/evaluation.py`：外部三场景/六任务报告、session 匹配/拒绝、状态分类、fingerprints、usage/timing/artifact metrics 和 `nlp-evaluate` CLI。
- `src/nlp_agents/team.py`：四角色持久化运行时、调度队列、协作工具、HITL、审批、预算、人工验收、记忆注入、artifact 快照/导入、服务工具路由、HTML gate 与导出。
- `src/nlp_agents/experience.py`：按 Agent 隔离的 JSON 经验记忆、路径/符号链接校验、候选/验证/撤销和确定性关键词检索。
- `src/nlp_agents/team_cli.py`：新增 `nlp-team` 子命令及 web/Git 服务开关。
- `tests/fixtures/replay/file_tools.json`：覆盖文件工具调用的合成回放夹具。
- `tests/`：工作区边界、CRUD、工具校验、图工具回传、预算、回放、mocked HTTP、sandbox、委派、场景解析、团队持久化/HITL/审批、经验记忆/人工验收、web 研究、真实本地 Git、服务审批、scripted smoke 和 opt-in Docker 测试。
- `docs/midtest_requirements.md`：mid-test 三场景/六任务需求、HTML 例外、限制与命令。
- `docs/progress.md`：阶段记录、证据边界与下一步。

参考官方文档：[LangGraph Quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart)、[DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)。框架依赖版本由 uv.lock 固定。
