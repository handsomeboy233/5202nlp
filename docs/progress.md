# 阶段记录

## 2026-11-15：第一步，框架初始化

选择 LangGraph，搭建 Python 包、CLI、provider 接口和一个真实工具循环。离线替身仅用于验证框架安装、状态传递和工具结果回传，不将固定流程作为自主协作成果。

## 2026-11-15：第二步，每 Agent 文件工作区与工具注册表

- 新增 `Workspace`，根目录为 `<workspace>/<agent-id>`，支持 `.md` / `.txt` 的 read/write/update/delete/list。`update` 只替换已有文件，不隐式创建。
- 明确拒绝绝对路径、`..` 穿越、文件及中间目录符号链接逃逸、非法 Agent ID、非文本后缀、超过 64 KiB 的文件、非法 UTF-8。缺失文件、update/delete 不存在文件返回稳定错误码。
- 新增工具注册表、JSON schema 和运行时参数校验，加入 `read_text`、`write_text`、`update_text`、`delete_file`、`list_files`，保留 `count_words`。未知工具、损坏参数和工作区错误均转为结构化工具观察。
- `build_graph` 可绑定 `Workspace`，保留模型调用预算（默认 6）和单轮工具调用预算（默认 8）。
- CLI 增加 `--workspace` / `--agent-id`，默认使用被忽略的 `runs/`；新增确定性 `--provider file-demo`，实际验证 write -> read -> update -> read -> delete 及删除后不可读。原 `--provider demo` 保持兼容。
- CLI 成功输出 JSON 与耗时；校验/工作区/预算失败返回 1，provider 传输失败返回 2。DeepSeek 适配器将传输和响应异常包装为安全错误，不泄露密钥或响应正文。
- 这是进程内文件系统路径约束，不是 Docker、容器或操作系统安全沙箱；未增加代码执行工具。

## 2026-11-15：第三步，离线回放、预算、live 开关与学校传输

- 新增 `ReplayProvider` 和 `--provider replay --replay-file`。夹具按顺序保存 `request.messages`、`request.tools` 和 assistant `response`；请求的两部分分别用 canonical JSON 精确比较。不匹配、夹具耗尽、非法顶层/请求/响应结构、非 assistant role、损坏的 tool call 都明确失败，且没有网络回退。
- 新增合成夹具 `tests/fixtures/replay/file_tools.json`，覆盖一次 `write_text` 工具调用以及带工具结果后的最终响应；测试实际写入临时工作区并校验文件内容和回放耗尽。夹具是测试数据，不包含凭据，也不是真实模型运行记录。
- 新增 `CallBudget`：必须为正的 `max_calls`、`max_output_tokens`、`timeout`。Provider 在发请求前检查并计数，失败尝试也占用次数；本轮不自动重试。DeepSeek 与学校请求始终带所选输出上限，DeepSeek 使用 `max_tokens` 并显式关闭 thinking。
- usage 只接受合法的非负整数 `prompt_tokens` / `completion_tokens` / `total_tokens` 并聚合；缺失或无效时输出 `null` 并计入 `unknown_calls`，不把未知写成 0。图循环默认模型调用上限会收敛到 Provider 预算。
- CLI 增加 `--allow-live`、`--max-model-calls`、`--max-output-tokens`、`--timeout`。`deepseek` 和 `school` 缺少显式 live 开关时，在创建工作区和发起网络请求之前失败。成功/失败 JSON 增加 `mode`、`offline`、`provider_requests`、`usage`；demo/file-demo/replay 标记为离线。
- 新增 `SchoolProvider`：使用 `SCHOOL_API_BASE_URL`、`SCHOOL_API_KEY`、`SCHOOL_MODEL`，第三步显式使用 `api-key` header；只接受无凭据、无 query/fragment 的 HTTPS base URL，不跟随重定向。可选 `SCHOOL_TOKEN_PARAMETER` 只允许 `max_tokens` / `max_completion_tokens`。payload 不含 DeepSeek thinking 字段，第三步未设置 HKGAI 端点，后续由课程 API Information 补充。该校验配置不构成任何模型已获课程批准的声明。
- `.env.example` 只保留空变量占位。第三步未读取、修改或提交本地凭据文件，未执行真实模型调用。

### 验证（第三步）

```text
uv run ruff format .     # 15 files left unchanged
uv run ruff check .      # All checks passed!
uv run pytest -q         # 75 passed in 0.30s
```

离线验收入口各执行一次：

```text
demo       status=ok mode=offline model_calls=2 provider_requests=0 word_count=3
file-demo  status=ok mode=offline model_calls=0 provider_requests=0 verified=true
replay     status=ok mode=offline model_calls=2 provider_requests=2
           last assistant content="Saved offline note."
```

测试全部使用临时目录和 mocked HTTP，没有 API key，也没有访问外部模型或学校 API。

## 2026-11-15：第四步，HKGAI 课程端点与 Bearer 鉴权

- Canvas API Information 已明确：base URL `https://api1.hkgai.net`，chat endpoint `/v1/chat/completions`，课程模型 `t2_hkgai-v3_fp8_1m_e7`。
- `SchoolProvider` 增加 `SCHOOL_AUTH_MODE=api-key|bearer`，默认 `api-key`。非法值在请求前失败；每次只发送一个鉴权 header：`api-key: <key>` 或 `Authorization: Bearer <key>`。HKGAI 示例配置使用 `bearer`，HKUST GenAI 网关继续使用 `api-key`。
- 不自动读取 `.env` 或私人凭据文件，不设置默认模型，也不使用回退模型；`SCHOOL_MODEL` 必须显式提供。
- 课程协调者已用私有 Bearer 密钥完成一次最小请求（`max_tokens=8`）：HTTP 200、响应含 `choices`，usage 为 prompt=87 / completion=8 / total=95。真实密钥未写入仓库或本文档。
- 尚未验证 HKGAI tool calling；课程未提供 HKGAI 配额。HKUST 每月 HKD 8 是独立服务的额度规则，不能推导 HKGAI 余额或配额。
- 新增 mocked 测试：bearer 只发送 `Authorization` 且不含 `api-key`；默认 `api-key` 只发送 `api-key`；非法 auth mode 被拒绝。README 与 `.env.example` 已更新为 HKGAI 课程配置并保留空密钥及 HKUST 兼容说明。

### 验证（第四步）

```text
uv run ruff format .     # 15 files left unchanged
uv run ruff check .      # All checks passed!
uv run pytest -q         # 77 passed in 0.33s
```

新增测试覆盖 bearer 只发送 `Authorization`、默认 `api-key` 只发送 `api-key`、非法 auth mode 被拒绝；全部使用 mocked HTTP，没有真实密钥或外部网络调用。本轮未读取私人凭据文件。

### 尚未完成

多 Agent 动态路由与委派、私聊/群聊、HITL 持久化恢复、独立 Docker 容器隔离、个人记忆、搜索/代码/Git 工具、批量评测及课程其余交付物仍未实现。HKGAI 已完成一次最小连通请求，但工具调用尚未测试且配额未知；DeepSeek 真实工具调用仍需单独验证。当前工作区边界不能替代课程要求的容器隔离（第五步已补充 Docker 沙箱与最小双 Agent 委派，见下）。

每名组员应持续提交自己实际负责的代码，并保存阶段验收记录。不要将资料、凭据或本地运行缓存提交到代码仓库。

## 独立验收：HKGAI 真实工具回传

2026-11-15：独立复跑 ruff 与 pytest，77 项测试通过。HKGAI 使用课程模型与 Bearer 鉴权，最多两次请求、每次 max_tokens=256，不自动重试。模型实际发出一次 count_words 调用，输入 hello world，本地真实工具返回 word_count=2，回传后收到最终 assistant 内容。服务返回两次合计 prompt_tokens=1635、completion_tokens=94、total_tokens=1729，unknown_calls=0。此前独立最小连通请求消耗 95 tokens；本次已知真实验证合计 1824 tokens。上述计量为 API 返回的 token 数，不推导价格或余额。没有执行批量评测，HKGAI 配额仍未知。

## 2026-11-15：第五步，Docker 沙箱与最小双 Agent 委派

- 新增 `DockerSandbox`：绑定单个 `Workspace`，Python 源码只经 stdin 传入，Docker CLI 以参数列表调用，不经过宿主 shell。固定使用 `--network none`、`--cap-drop ALL`、`--security-opt no-new-privileges`、当前 UID/GID（root 时降为 65534:65534）、`--read-only`、受限 tmpfs `/tmp`、memory/memory-swap、cpus、pids 限制和超时。
- 仅挂载当前 Agent 的私有目录到 `/workspace`；不挂载 Docker socket、父目录或其他 Agent 目录，不转发宿主环境变量/API key。构造挂载前重新解析 Agent 目录，拒绝被替换为符号链接、逃出 workspace root 或解析结果变化的路径。
- 输出采用流式有界读取（默认每路 16 KiB），超限标记截断；结果报告 `exit_code`、`stdout`、`stderr`、`timed_out`、截断标志、`duration_seconds`、`container_name` 和清理状态。超时后用唯一生成的容器名显式 `docker rm --force`。
- 镜像默认 `python:3.12-slim`，执行固定 `--pull=never`；本地缺失返回 `image_unavailable` 并给出 `docker pull <image>`，常规执行绝不静默拉取。提供 `docker_pull_command` / `setup_command` 作为单独显式准备路径；文档要求首次 `docker pull python:3.12-slim`。
- 新增 `execute_python` 工具，但只在调用方显式传入 sandbox 时注册；默认六工具、file-demo、replay 夹具和普通进程模式保持原行为。CLI 增加 `--sandbox docker`、`--docker-image`、超时/内存/CPU/PID/输出/代码大小参数。
- 新增 `collaboration.py`：Coordinator 通过 `delegate_task` 指派任务，Coder 在自己的 Docker 沙箱运行 Python 创建 `result.txt` 并留下不发布的私有文件；Coder 只发布单个 artifact 描述符，Coordinator 只导入 `imports/result.txt`，校验 size/sha256 和词数后在自己的 workspace 写 `summary.md`。
- 事件带 `type`、`sender`、`recipient`、`task_id`、`status`；消息只进入 recipient 的 private inbox。实现未知 Agent、自委派、循环链、深度/跳数上限、发布/导入授权、artifact path/后缀/大小/symlink/descriptor 校验。Coordinator 与 Coder 不共享完整私有历史。
- 新增 `--provider collaboration-demo`，要求显式 `--sandbox docker`；输出事件 trace、inboxes、artifact、checks 和 `verified`，并明确标记 `fixture=true`、`autonomous=false`。这是确定性 scripted fixture，不是模型自主协商、群聊或完整协作系统。
- 新增默认离线/mocked 测试：Docker 命令构造、镜像校验、挂载隔离、symlink 替换、超时清理、输出截断、缺失镜像、Docker 不可用、`execute_python` 仅显式 sandbox、委派边界/未知 Agent/循环/跳数、artifact 授权/路径逃逸/篡改/大小。新增 opt-in 真实 Docker 测试（`NLP_DOCKER_TESTS=1`，marker `docker`），不会自动 pull。

### 验证（第五步）

```text
uv run ruff format .     # 20 files left unchanged
uv run ruff check .      # All checks passed!
uv run pytest -q         # 115 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
                         # 5 passed, 115 deselected
```

真实 Docker 测试实际覆盖：tiny Python 执行；无网络；只读根文件系统与可写 `/tmp`；两个 Agent 工作区隔离；代码超时后容器清理。Docker 版本为 `28.5.2+dfsg4`。首次检查本地仅有 `pgvector` 镜像；本轮未执行 `docker pull`，后续运行真实测试前确认 `python:3.12-slim` 已缓存，因此执行了真实测试，未由测试或程序拉取镜像。

既有三个离线 demo 各执行一次：

```text
demo       status=ok mode=offline model_calls=2 provider_requests=0 word_count=3
file-demo  status=ok mode=offline model_calls=0 provider_requests=0 verified=true
replay     status=ok mode=offline model_calls=2 provider_requests=2
           last assistant content="Saved offline note."
```

真实 Docker 双 Agent demo 执行一次：

```text
provider=collaboration-demo status=ok verified=true fixture=true autonomous=false
events=task, artifact_published, message, artifact_imported, message
coordinator: imports/result.txt + summary.md
coder: result.txt + private-coder-note.txt (private file not imported)
```

未执行任何真实模型调用；未读取 `.env*`、`env.student*` 或凭据文件；未提交或推送。Docker 沙箱提高了隔离强度，但仍共享宿主内核且依赖 Docker daemon，不能声称提供完整防护。

### 本阶段边界

已实现 Docker 代码执行隔离和一条最小双 Agent 委派 fixture。未实现模型自主协商/路由、群聊、HITL 持久化、个人记忆、完整工具集或批量评测；离线 fixture 通过不代表模型能力或课程正式评测成绩。

## 2026-11-16：第五步（迭代 5），外部 mid-test 场景与四角色持久化团队运行时

- 新增 `scenario.py`：只读解析外部课程 mid-test 目录中的实际 Markdown 格式。角色来自 `Agent ID | Role` 表和 `## Role (agent_id)` 下的 `text` 代码块，校验四个角色、表格/章节一致及两个有序任务；保留提示词和任务原文。`scenario_* 2` 这种实际文件夹名规范为稳定 id（`scenario_1_software_engineering`、`scenario_2_newsroom`、`scenario_3_securities_fund`），忽略 `__MACOSX` 和隐藏目录，拒绝未知/穿越 id、缺失文件、符号链接及非 UTF-8 输入；加载过程不执行场景内容。课程源文件未复制进 Git。
- 用实际外部目录验证：3 个场景全部加载，角色 id 分别为 `lead/dev/qa/release`、`chief_editor/reporter/fact_checker/editor`、`fund_manager/research/risk/marketing`；每个场景 2 个任务按 1→2 排列。未把场景提示词或任务正文复制到仓库。
- 新增 `team.py` / `TeamRuntime`（同时导出 `TeamSession` 别名）：忽略的 `runs/` 下原子 JSON 状态带 `schema_version=1`、严格加载校验、稳定 session/agent/task id、每角色独立 role prompt、受限消息历史、provider state、私有 `.md`/`.txt` workspace 和独立 `DockerSandbox`。状态只保存 provider 名称/模式/配置，不保存 provider 对象、密钥、鉴权 header 或响应正文。
- 群聊显式投递到全部角色，私聊只投递目标角色；事件日志记录 `task_id`、`sender`、`recipients`、`timestamp`、`status` 和工具调用 id。任务 `status` 与 `human_acceptance` 分开，`finish_task` 只记 `delivered=true`，人工验收保持 `unverified`，不生成完成率。
- 动态工具 `delegate_task`、`send_message`、`ask_human`、`finish_task` 与现有文件工具、显式 `execute_python` 一起注入。活动角色由真实 assistant/tool 响应驱动；委派进入持久化调度队列，检查未知角色、自委派、依赖链循环、深度/跳数上限。没有按四个角色固定轮转。
- 全局 request/step 预算跨所有角色和失败尝试共享；失败请求也计数。预算耗尽先持久化 `budget_exhausted`，下一次 step 不再发请求。live provider 继续复用现有 `SchoolProvider`/`DeepSeekProvider`，`step`/`run` 每次进程都必须显式 `--allow-live`；`init`、`reply`、`message`、`status`、`export` 不构造 provider，也不自动读取 `.env*`。
- `ask_human` 持久化 waiting 状态、`human-0001` 形式的请求 id、角色、任务、问题和精确剩余工具批次；在同一 assistant 响应的后续工具调用之前返回。新进程 `reply` 只接受一次，恢复正确角色和剩余批次，已执行文件写入不重放。关键 Python 执行在 live 团队默认需要审批；待执行调用与剩余批次持久化，批准只执行一次，拒绝返回 `human_rejected` 工具错误。
- `export` 输出 Markdown：群聊、逐角色明确标注的私有对话、仅记录的人工/管理员动作、完整事件日志、artifact manifest（size + sha256）、usage、计数、wall/active 时间与交付/验收状态；无完成率估算。
- 新增 `nlp-team` 入口（保留 `nlp-agents` 不变）：`scenarios list/inspect`、`init`、`start-task`、`step`、`run`、`reply`、`message`、`status`、`export`。示例与限制见 `docs/midtest_requirements.md`。

### 验证（第五步）

```text
uv run ruff format .     # 29 files left unchanged
uv run ruff check .      # All checks passed!
uv run pytest -q         # 136 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
                         # 5 passed, 143 deselected
```

新增离线测试覆盖：实际 Markdown 格式的合成 fixture 解析、3 个稳定场景 id、四角色初始化、同 session task1→task2、委派目标、群聊/私聊路由、HITL 重启恢复且不重放写入、Python 审批批准/拒绝、全局 request 预算、失败尝试计数、未知角色/自委派/循环、状态文件无 provider 对象/密钥、Markdown 导出，以及 delegation → ask human → restart → answer → finish 的 scripted smoke。所有测试无网络、无真实模型调用。

用实际外部目录只读执行一次 `nlp-team scenarios list` 与 `scenario_3_securities_fund` inspect，确认 3 个场景和 6 个任务可加载；未执行官方任务、未保存场景正文、未调用模型。真实 Docker 测试使用已缓存 `python:3.12-slim`，未执行 `docker pull`。

### 本阶段边界

已实现可运行的模型驱动四角色 harness、外部场景加载、持久化 HITL/审批和全局预算。仍缺搜索/数据检索、Git、长期记忆/进化、任务级 HTML slide exporter、批量评测/官方完成率与性能报告、UI 及真实模型多 Agent 验证。Scenario 3 Task 2 的 HTML slides 是明确待实现例外；当前通用文件工具仍只允许 `.md`/`.txt`。scripted smoke 通过不代表官方任务成功、模型能力或课程正式评测成绩。

## 2026-11-16：第六步（迭代 6），私有经验记忆与人工任务验收

- 新增 `experience.py` / `ExperienceStore`：每个 Agent 独立 `memory/<agent_id>.json`（与 session 同级，和消息历史、workspace 分开），校验 Agent/memory ID、schema v1、记录字段、UTF-8 JSON、路径约束、root/file 符号链接；写入使用同目录临时文件 + fsync + 原子替换。限制 lesson 500 字符、最多 8 个关键词、5 条 evidence，每个 Agent 最多 200 条记录。
- 记录字段为 `id`、`agent_id`、`source_task_id`、`lesson`、`keywords`、`evidence`、`status=candidate|validated|revoked`、`created_at`，验证/撤销时增加人工 evidence/时间或 reason/时间。没有向量、没有新模型调用、没有基准答案缓存或任务语义硬编码。
- 动态团队工具新增 `remember_experience(lesson, keywords, evidence)`，source task 由运行时当前任务决定，模型不能自选。模型只能创建 candidate；candidate 不会因模型声称成功而可信，也不会被检索。模型没有验收或验证记忆的工具。
- 只有 validated 记录可按当前任务文本的确定性关键词重叠检索，最多 3 条有界 lesson+evidence。内容仅拼入所属 Agent 本次请求的 system context，不永久追加历史，不进其他 Agent 上下文，也不写入群聊事件或公开对话。`revoke` 后立即停止检索。
- 任务增加独立 `acceptance` 表，默认 `unreviewed`，verdict 为 `accepted|rejected|unreviewed`，不修改任务 `status`、`delivered` 或旧 `human_acceptance` 字段。旧 v1 session 缺少该表时加载自动补默认值。
- 新增 `nlp-team accept-task --task-id --evidence`、`reject-task --task-id --reason`、`memory list/validate/revoke --agent-id ...`。accept/reject 只允许已交付的顶层任务；accept 必须 evidence，reject 必须 reason。pending/running/budget_exhausted 不能验收。
- `memory validate` 必须提供人工 evidence，且源任务 verdict 为 accepted，或为 rejected 并带实际失败 reason；不会在任务验收时批量自动提升。`memory revoke` 必须提供原因。
- `summary`/Markdown 导出增加每任务 verdict 和 accepted/rejected/unreviewed 计数，明确分母是顶层任务总数，并标注这是人工 verdict 统计而非官方完成率。
- 新增离线测试：candidate 排除、人工验证/撤销、accepted+evidence 门禁、pending/running/budget_exhausted 拒绝、同一团队 task1→task2 的私有检索、失败经验必须有人工 rejection reason、旧 session 默认兼容、损坏 JSON/schema/文件及 root 符号链接拒绝、CLI 全流程和记忆提升→重启→检索 smoke。没有使用官方任务答案夹具。

### 验证（第六步）

```text
uv run ruff format .     # 31 files left unchanged
uv run ruff check .      # All checks passed!
uv run pytest -q         # 143 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
                         # 5 passed, 143 deselected
```

未调用任何真实模型；未读取 `.env*`、`env.student*` 或凭据文件；未提交或推送。Docker 仅运行既有 opt-in 用例验证回归。

### 本阶段边界

记忆机制只通过离线/重启/隔离测试，未做消融实验，未在官方任务上验证，因此不能声称模型自我改进或官方完成率提升。仍缺搜索/数据检索、Git、任务级 HTML slide exporter、批量评测/官方成绩、UI 和真实模型多 Agent 验证。人工 verdict 是本地记录，不是课程官方成绩。

## 2026-11-16：第七步（迭代 7），有界网页研究与受控 Git 快照/推送

- 新增 `web_research.py` / `WebResearch`：`search_web(query, max_results)` 只访问固定 DuckDuckGo HTML 端点，`max_results` 限制 1–5；用 `httpx` + stdlib `HTMLParser` 解析。`fetch_text(url, max_bytes)` 流式读取有界字节，去掉 `script`/`style`/`noscript` 等后返回可见文本。结果保留来源 URL/`retrieved_at`/标题/文本；无结果返回空列表，不生成假来源。
- 公开目标检查拒绝 URL 凭据、localhost、私有/回环/链路本地/组播/保留地址；每次重定向重新 DNS 解析并检查，重定向次数有限；超时、HTTP 错误、反爬/挑战页、provider 不可用返回明确错误码（`web_blocked`、`web_unavailable`、`private_address` 等），不会伪装成功。DNS 检查明确记录为 best-effort SSRF 防护，不是加固代理。
- Web 服务在 Docker 之外；代码容器继续 `--network none`。全局 session 请求预算由一个服务实例共享，发请求前计数，失败尝试也计数，并持久化到 session 服务目录；重启后继续使用，不按 Agent 数量放大。工具仅在 `--allow-web` 或持久化开关启用时注入；旧 session 默认关闭。
- 新增 `git_service.py` / `GitWorkspaceService`：独立 bare 仓库位于 session 服务目录，不在任何 Agent 工作区或 Docker mount 内。服务只接受显式选择的普通文本文件；拒绝绝对路径、`..`、隐藏/`.git`、符号链接、非文本后缀、超大文件和总字节超限。用 `hash-object --no-filters`、受控临时 index、`write-tree`、`commit-tree` 创建真实 commit 和 manifest，author 是显式非人类默认身份。
- Git 远端只接受初始化时的 `https://github.com/<owner>/<repo>.git`，固定目标 `refs/heads/<safe-branch>`；push 只推送服务已记录的不可变 commit，无 force/delete/任意 refspec，命令为参数列表且使用受控最小 Git 环境。token 只从宿主 `NLP_GITHUB_TOKEN` 读取，缺失时返回可操作错误；不写入 session/服务状态/日志，不出现在 argv。
- `nlp-team init` 增加 `--allow-web`、web 请求/结果/字节/超时限制，以及 `--allow-git`、固定远端、分支和 Git 文件限制；配置只持久化开关/限制/远端/分支，不保存凭据。`step`/`run`/`reply` 也接受 `--allow-web`/`--allow-git` 显式启用当前进程。服务工具加入四角色运行时；research 错误不会变成伪造来源。
- push 复用现有通用 HITL pending action：`kind=approval` 冻结 commit、remote、target branch preview；approve 才调用一次 push，reject 不调用，恢复后第二次 reply 被拒绝。模型若把待审批参数改成另一个 commit，会得到 `approval_mismatch`，不会推送非冻结 commit。
- `summary`/Markdown export 增加 web 已用请求数/上限和 Git snapshot/push 状态，不改变“交付不等于人工 accepted”的语义。修复 `TeamRuntime.step` 在 `respond` 成功后 `_validate_reply` 失败时 usage 可能被重复记录的问题：成功/失败两条路径各只调用一次 `_record_usage`，并加入回归测试。
- 新增离线测试覆盖：搜索 HTML 解析与来源保留、script/style 去除、公开重定向逐跳 DNS、私有重定向拒绝、挑战页/凭据/私有地址/预算/字节上限错误、失败请求计数与重启持久化；真实本地 Git tree/commit/manifest、嵌套路径、symlink/隐藏路径/大小/后缀拒绝、恶意 `.git/config`/`.gitattributes` 不执行、无 token 错误、固定 push 命令、token 不落盘、审批冻结/批准/拒绝/篡改、web 工具启用开关、CLI 配置持久化和 usage 单次计数。所有默认测试离线，未访问真实网页/GitHub。

### 验证（第七步）

```text
uv run ruff format .     # 36 files left unchanged
uv run ruff check .      # All checks passed!
uv run pytest -q         # 166 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
                         # 5 passed, 166 deselected
```

未调用任何真实模型；未执行真实网页查询、未读取或写入 GitHub 凭据、未执行真实 Git push；未读取 `.env*`、`env.student*` 或凭据文件；未提交或推送。真实 Git 测试只在 `tmp_path` 中创建本地 bare 仓库并检查对象。

### 本阶段边界

已实现有界公开网页研究、全局持久化请求预算、宿主受控 Git snapshot/commit 和固定分支 push 审批。仍缺任务级 HTML slide exporter、批量评测/官方完成率/性能报告、UI、记忆消融实验和真实模型多 Agent 验证；网页检索不提供浏览器渲染、Cookie 会话或加固 SSRF 代理；Git 不提供多远端、merge、branch 管理、PR 或 force/delete。scripted/离线测试通过不代表官方任务成功或模型能力。

## 2026-11-16：第七步补充，`system` / `public-doh` DNS 模式与真实网络验收

- Coordinator 的真实网络验收发现本机 OS DNS 返回合成地址（`example.com=198.19.2.1`、`html.duckduckgo.com=198.19.2.2`、`www.ust.hk=198.19.2.3`），因此原严格公有地址检查会阻断所有真实 `fetch`/`search`。没有放宽私有/保留地址规则。
- `WebResearch` 新增显式可选 `dns_mode=system|public-doh`，默认 `system`，保持原有严格检查。`public-doh` 只通过固定 `https://cloudflare-dns.com/dns-query`、`Accept: application/dns-json` 查询 A 和 AAAA；拒绝非零 DNS status、重定向、超过 16 KiB、超时、畸形响应、私有/保留记录，并要求至少一个可用公有 IP。DoH 只做目标主机名校验，不直连返回 IP，TLS/主机路由仍由正常 HTTP 客户端处理；每次 lookup 和源 HTTP 共用现有持久化请求预算。
- 没有 DoH 自动回退：不 opt-in 时不会使用 `public-doh`；DoH 失败也不会退回未校验主机。未实现无界缓存，当前每次请求重新查询。
- 文档明确：`public-doh` 兼容“本地 OS DNS 合成地址、真实出网经代理”的环境，但不是 DNS/代理 rebinding 加固，不能保证出站代理实际连接地址；拥有宿主网络权限的进程仍不受此边界约束。
- `nlp-team init` 增加 `--web-dns-mode` 并持久化 `web_dns_mode`；旧 session 缺少该键时向后兼容恢复为 `system`。`summary` 的 web 服务状态显示模式。
- 新增离线测试：默认 `system` 对合成地址失败、`public-doh` 公有 A/AAAA 成功、混合/私有/畸形/非零 status/重定向/超大/超时/空回答拒绝、lookup 与源 HTTP 计数及重启持久化、CLI 持久化模式、旧 session 默认兼容；既有注入 resolver 测试保持默认 `system`。
- 真实网络验收（未使用模型/API key/凭据，未规避 captcha）：`WebResearch(dns_mode="public-doh", max_requests=9, timeout=12, max_bytes=65536)` 的 `fetch_text("https://example.com")` 返回 `ok`/标题 `Example Domain`，用 3 次请求；`search_web("HKUST artificial intelligence campus", max_results=2)` 返回 2 条真实结果，累计 6 次请求。固定 DoH 查询 `html.duckduckgo.com` A 记录实测 HTTP 200、`20.43.161.105`。

### 验证（第七步补充）

```text
.venv/bin/ruff format .  # 2 files reformatted, 34 files left unchanged
.venv/bin/ruff check .   # All checks passed!
.venv/bin/pytest -q      # 176 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 .venv/bin/pytest -q -m docker
                         # 5 passed, 176 deselected
```

本轮只做上述 issue 的窄范围修改；未调用真实模型、未读取凭据、未提交或推送。真实网页验收仅使用免费 HTTP 与固定 DoH。

## 2026-11-16：第八步（迭代 8），任务级安全 HTML slides 与六任务中测报告

- 新增 `slides.py`：只读取所属 Agent workspace 内有界的 `.md`/`.txt` source，按显式 `---` 行分页，用 Python 标准库渲染简单标题、项目符号和段落。所有 source/title 文本都做 HTML escaping，不接收 raw HTML/JS，不加载外部库/资产，也不做远程 fetch。
- 生成一个 standalone `.html`：固定内联 CSS/JS 提供键盘左右键、可见 Previous/Next 按钮、slide counter；默认 CSS 在无 JS 时顺序显示全部 slide，并提供 noscript 提示。没有 PDF/PPT，也没有自动化浏览器视觉验收；测试只检查离线结构、转义和 hash。
- source 大小、slide 数、输出大小有上限；source/output 的绝对路径、`..`、隐藏路径、符号链接逃逸、错误后缀均拒绝。输出必须是 Agent workspace 内的普通 `.html` 文件，但不加入通用 Workspace 后缀白名单，`list_files` 仍只返回 `.md`/`.txt`。
- 导出返回 path/size/sha256/slides/task_id/agent_id；写完后重新读取实际文件并校验大小与 hash，只有匹配才返回成功。导出 descriptor 持久化，artifact manifest 会带 `exists`/`hash_matches` 校验；`export` 只列出授权 HTML，不读取其正文。
- `nlp-team init --allow-html-task <task-id>` 可重复、默认空列表，校验任务 id 存在并拒绝重复；旧 session 缺少该配置时按空列表恢复。模型只在**当前 active task** 被显式启用时看到 `render_html_slides(source_path, output_path, title)`；没有 scenario id magic 触发，也没有通用 `.html` 扩展绕过。禁用状态下手动调用返回 `html_not_allowed`。
- 新增人类/管理员 `nlp-team render-slides --session --agent-id --task-id --source --output --title`，走同一 per-task gate，只加载 session、不构造 provider、不发模型请求。课程 Scenario 3 Task 2 的 README 示例只启用 task 2。
- 新增 `evaluation.py` / `nlp-evaluate`：从外部 `--scenario-dir` 和重复 `--session` 生成 Markdown 报告，`--output` 可选；未提供 session 时输出全部 `NOT_RUN` 和 accepted 0/6，而不是伪造成失败或成功。报告不构造 provider、不访问网络、不读凭据、不消耗 API。
- 报告使用场景 loader 定义 3 个 stable scenario / 6 个 task，按 stable scenario id 匹配 session；未知/重复 scenario session、以及 role prompt/task 文本与外部 source 不一致的 session 会被拒绝。状态区分 `NOT_RUN`、`UNREVIEWED`、`ACCEPTED`、`REJECTED`、`FAILED`、`TIMEOUT`、`BUDGET_EXHAUSTED`；`finish_task` 永远不推断成功。
- 主完成率固定 accepted/6；另给 accepted/evaluated 及精确分母。缺失任务不会从主分母删除。subtask acceptance rate 明确标为 unavailable，因为当前只有 delegation events，尚无 subtask acceptance 定义；报告始终声明不是官方质量基准或模型能力声明。
- metrics 记录 scenario/task source fingerprint、session path/id、provider offline/live、持久化中可用的 model label（reporter 不读环境）、init 时记录的 historical code commit 与当前 report code commit 的明确区分、每任务 started/terminal 时间和到实际 delivery/error event 的 wall time、ongoing waiting_human wall、由实际 request/reply 事件归因的 human wait 及 ongoing wait、unique session 的 usage/wait（同一 session 两个 task 不重复计）、event/dialogue 数、text/HTML artifact path/hash/existence、acceptance evidence 和 failure。缺失 timestamp 标 unavailable，per-task active time 不从未知来源摊分；usage 未知保持 unknown。
- 报告默认不输出 private transcript 正文；完整对话仍由显式 `nlp-team export` 管理操作提供。原始课程 source 与密钥仍在仓库外，未复制进 Git。

### 验证（第八步）

```text
uv run ruff format .      # 40 files left unchanged
uv run ruff check .       # All checks passed!
uv run pytest -q          # 190 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
                          # 5 passed, 190 deselected
```

报告 smoke（只读外部实际 mid-test 目录，无 session）：3 个场景/6 个任务全部 `NOT_RUN`，accepted 0/6，evaluated denominator 0，未把缺失 session 误报为 failure。未调用真实模型、未执行官方任务、未访问网页/GitHub、未读取凭据。

新增离线测试覆盖：HTML 显式分页与 escaping/script injection、standalone 结构/键盘/按钮/counter/no-JS fallback、source/output traversal/隐藏/symlink/limits、默认禁用与仅 task2 gate、CLI render-slides、artifact hash missing/tampered；报告无 session 六任务 NOT_RUN 与 accepted 0/6、accepted/rejected/unreviewed/failure/missing 分类、同一 session 两任务上下文与 usage/wait 去重、duplicate/unknown/source mismatch 拒绝、source fingerprints、Markdown escaping、实际外部 mid-test 目录无 session smoke，以及报告 CLI 不构造模型。

### 本阶段边界

HTML exporter 只支持单个 standalone `.html`，没有 PDF/PPT、主题系统、图片/远程资产、浏览器自动化或视觉验收。报告是本地 harness 的六任务视图，不是官方 benchmark、自动质量评分或模型能力证明；无真实 session 时所有任务明确为 NOT_RUN。没有执行官方任务、真实模型调用、网页/GitHub 请求或凭据读取。

## 2026-11-16：真实 HKGAI 会话输出上限失败与显式 `retry-task` 恢复

- 故障证据（coordinator 观察，不是本仓库测试的成功案例）：第一次真实请求检查 workspace；人工批准后 `execute_python` 成功返回 exit0（workspace 为空）。第二次 `respond` 消耗 `completion_tokens=512`（当时 per-request cap 为 512），既没有 `content` 也没有 `tool_calls`。运行时记录 `invalid_model_reply`，task 1 变为 `failed`，`active_item=None`，`queue=[]`，`requests_used=2`，全局 `max_requests=12`，usage total=3936。该 session 当时丢弃了 `finish_reason`，因此不能事后断言实际值。**已完成的工具调用和人工审批不得重跑。**
- `_post_chat` / `_portable_reply` 现在读取 `choices[0].finish_reason`。`length` / `max_tokens` 转为 `ProviderOutputLimitError`（`code=provider_output_limit`）；即使响应带部分或看似合法的 tool call，也不会进入工具批次。失败诊断只保留有界、清洗后的 `finish_reason`，不含响应正文、reasoning、请求头或密钥。usage 在成功和失败路径各只记一次；没有自动重试或自动提高 cap。普通 `stop` / `tool_calls` 响应的可移植形状保持不变。
- 新增 `TeamRuntime.retry_task(task_id, reason, max_output_tokens=None)` 与 `nlp-team retry-task`。仅 `failed` 且 verdict 仍为 `unreviewed` 的任务可重试；`delivered`、已 accepted/rejected、active、`pending_human`、`budget_exhausted` 均拒绝。重试保留 requests/steps/usage、原始 `started_at`、历史消息/tool observations、artifact、memory 和故障事件；只重新入队失败角色/action context，不重放旧 tool batch 或审批。
- 新失败在 task 上保存 `retry_item` / `failed_agent`。旧 failed session 缺少这两个字段时，从该任务最后一条 `agent_activated` 事件恢复失败角色，不会静默回退到 scenario leader。预算耗尽时拒绝，不重置预算。`max_output_tokens` 可选，必须为正整数且不超过 8192；只持久化 per-request cap，全局 `max_requests` 不变。`task_retry` 事件记录 old/new cap、reason 和 original error；原 `provider_error` 事件保留；重试只清除执行失败状态，不修改 scenario 任务源文本。
- 修复 `_append_observation` 对 `execute_tool` 结果的双重 JSON 编码：现在直接使用结果 envelope 的 `content`，模型看到的是简单 tool result，而不是嵌套的 `{role, tool_call_id, content}`。历史 session 不会被自动重写。
- 新增离线回归：`length`/`max_tokens` 的空响应和部分 tool call 在本地执行前失败且 usage 只记一次；正常 `stop`/`tool_calls` 不变；失败跨重启重试保留历史/预算/原始开始时间且不重复执行已成功的 `execute_python`；旧 failed 状态缺 `retry_item` 时恢复最后激活角色而非 leader；invalid reason/cap、pending、budget、accepted/reviewed 重试被拒绝；显式 cap 持久化；`retry-task` CLI 不构造 provider；工具 observation 不再双重编码。

### 验证（本次修复）

```text
.venv/bin/ruff format .      # 40 files left unchanged
.venv/bin/ruff check .       # All checks passed!
.venv/bin/pytest -q          # 200 passed, 5 skipped (real Docker opt-in skipped)
NLP_DOCKER_TESTS=1 .venv/bin/pytest -q -m docker
                             # 5 passed, 200 deselected
```

本轮未读取、写入或恢复任何 live session，未调用真实模型、网页或 GitHub，未读取 `.env*`、`env.student*` 或凭据文件，未提交或推送。上述真实 HKGAI 故障只有 coordinator 提供的观测事实；本地离线/重启测试通过不代表该真实任务已恢复成功，也不代表模型能力或课程成绩。

## 2026-11-16：离线协调修复（harness context、delegate yield、subtask finish、legacy envelope）

- `_provider_messages` 现在在 provider 发送副本中追加有界（<=3000 字符）的通用 harness context：实际 role id/name roster、当前 agent 与受限 work item、剩余全局 model calls、output cap、私有 workspace、每 turn 一个小工具动作、`delegate_task`/`ask_human`/`list_files` 使用建议，以及“交付 != 人工验收”和关键操作审批说明。教师 role prompt 在 state 中保持 byte-for-byte 不变；context 不读取其他角色的私聊、文件或记忆，不含任务硬编码或固定路线。
- delegation 批次处理完成后，若确实有由当前 agent 入队的 delegation，调度器清空 `active_item` 让出 turn，使接收者先运行；parent continuation 只在 delegated child 的 `finish_task` 返回结果后入队一次。原 queue、hop/depth/cycle 计数和全局 request/step 预算不变，不做全任务固定轮转。HITL 未完成时保留当前 active context，回复并处理完剩余批次后才按需让出。
- delegated subtask 的 `finish_task` 不再把 root task 标为 delivered：记录 `subtask_completed`（sender、recipient、root task id、parent/chain/depth），向 parent 追加有界结果摘要，并仅入队一次 parent continuation。顶层 coordinator 的 `finish_task` 仍按原语义交付；root/subtask 的 `kind`、`parent`、`chain`、`depth` 和 continuation 标记随 queue/active_item 持久化，跨重启和 HITL 保留。
- 对旧 session 的双重编码 tool envelope，仅在 provider-bound 的 copied messages 中单层解包：要求 content 为 JSON dict、`role=tool`、`tool_call_id` 与消息匹配、内部 `content` 为字符串；不递归解析、不重写保存历史，普通 JSON observation 保持原样。
- 新增离线 scripted 回归：三种合成 scenario roster 的 context 与非泄漏检查；leader delegation 后 worker 实际先运行且 parent followup 不提前；两个 child 只产生一个 parent continuation，root 仅由顶层 finish 交付；child HITL + 重启保留 delegation/parent；cycle 拒绝仍有效；legacy envelope 只改 provider 副本；既有审批流程不变。没有 blanket skip 测试。
- 边界：这些改动只证明离线 harness 的协调与持久化语义。真实 HKGAI 的 512/1536 输出、cumulative 3 requests / 7260 tokens 与 workspace inspection 现象不足以证明截断原因；本 patch 不声称模型效率或任务成功率提升，也不改变 provider 参数、预算或真实调用策略。仍需要 coordinator 审查后的单次有界 live probe 来测量，不能由离线测试推断。

### 验证（本次修复）

```text
.venv/bin/ruff format .   # 40 files left unchanged
.venv/bin/ruff check .    # All checks passed!
.venv/bin/pytest -q       # 205 passed, 5 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 .venv/bin/pytest -q -m docker
                          # 5 passed, 205 deselected
```

本轮未读取、写入或恢复任何 live session，未调用真实模型、网页或 GitHub，未读取 `.env*`、`env.student*` 或凭据文件，未提交或推送。

## 2026-11-16：Python 源码分块工具与增量编码约束

- 默认工具注册表新增三个 `.py` 源码工具：`read_python(path)`、`write_python(path, content, expected_sha256?)`、`append_python(path, content, expected_sha256)`。它们只操作当前 Agent 私有 workspace，和原有六个 `.md`/`.txt` 文本工具一起进入普通注册表与 `TeamRuntime` provider 工具列表；`execute_python` 仍只在显式 Docker sandbox 下注册并保留原审批。
- 单次 `content` 上限 4096 UTF-8 bytes（约 40 行），单文件上限 64 KiB。`write_python` 默认仅创建，覆盖必须匹配现有 SHA-256；`append_python` 必须带匹配的现有 SHA-256，旧 hash 重放返回 `hash_mismatch` 且不改动字节。读取有界并返回 `content`/`sha256`/`size_bytes`；写/追加只返回 `path`/`sha256`/`size_bytes`。
- 源码路径只允许 `.py`，拒绝绝对路径、`..`、隐藏路径、任意符号链接（含中间目录）、非法 UTF-8、非法 hash、超限内容/文件和未知参数；写入使用同目录临时文件 + fsync + `os.replace` 原子替换。源码工具不执行代码、不调用 shell，也不扩大通用文档工具或 `.html` 入口。
- 通用 harness context 增加与任务无关的编码指导：先写最小可用程序；用 `write_python`/`append_python` 每次约 40 行或 4096 bytes 增量构建；每 turn 一个小工具动作；用现有 Docker 执行测试；没有工具证据不得声称测试通过。教师 role prompt 保持原样，未加入 benchmark/角色特定答案。
- 实际失败记录：开发者在一次 4096 output-cap 请求中尝试生成完整程序，请求达到上限，未产生可交付文件；该 session 共 6 次请求、22476 tokens。本 patch 只提供增量写入机制，**不声称已完成交付、降低 token 成本或通过这些工具解决课程任务**。
- 该阶段结束时 `.py` 仍是所属 Agent 私有文件，尚无 artifact transfer；此限制由下一次修改单独解决，不改写当时的测试记录。

### 验证（本次修改）

```text
.venv/bin/ruff format .   # 1 file reformatted, 39 files left unchanged
.venv/bin/ruff check .    # All checks passed!
.venv/bin/pytest -q       # 211 passed, 6 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 .venv/bin/pytest -q -m docker
                          # 6 passed, 211 deselected
```

真实 Docker 用例新增：在所属 Agent workspace 写入并追加一个 tiny `.py`，容器只读该文件、执行并断言结果；未由测试容器写宿主。旧 replay 夹具按新默认 schema 从工具定义重新生成同一 synthetic action，执行一次 `status=ok mode=offline model_calls=2 provider_requests=2`，最终内容仍为 `Saved offline note.`。默认 `demo` / `file-demo` 覆盖仍在完整 pytest 中通过。

新增离线测试覆盖：源码 create/read/append、精确 hash、覆盖保护、旧 sha 重放不改字节、非法后缀/绝对路径/穿越/隐藏路径/文件及中间目录符号链接、非法 UTF-8、chunk 与 64 KiB 文件上限、未知字段、文档工具与 `.py` 隔离、源码写入不触发宿主执行；scripted 模型分两 chunk 写入 tiny arithmetic utility 后用 fake sandbox 执行并断言结果。未执行课程任务、未生成课程答案、未调用真实模型/网页/GitHub、未读取凭据、未提交或推送。

## 2026-11-17：TeamRuntime 源码 artifact 发布/导入（解除 QA 阻塞）

- `TeamRuntime` 只新增两个协作工具：`publish_artifact(path, recipients)` 和 `import_artifact(artifact_id, destination)`。身份取自执行该工具的角色；没有新增 CLI、配置、框架、UI 或搜索/Git 变更。旧 `CollaborationBus` 保持独立 `.md`/`.txt` fixture，不混用。
- 发布只接受调用者 workspace 内已存在、不超过 64 KiB 的 `.py`/`.md`/`.txt`；拒绝 `.html`、隐藏路径、绝对路径、`..`、任意符号链接、非法 UTF-8 和超限文件。快照写入 session 同级 `*-services/artifacts`（不在 Agent workspace 或 Docker mount 内），session 仅持久化 artifact id、owner、task、path、size、hash、ACL 和时间。
- 导入只允许 ACL 中的角色；重新校验快照 hash/UTF-8/大小后，以整文件字节复制到调用者 workspace 的同后缀目标。目标必须是普通相对路径，不能覆盖不同内容；相同内容重复导入幂等。导入不使用 4096-byte 源码 chunk 限制，不硬链接，不执行代码；`execute_python` 保留原 Docker/HITL 路径。
- 事件和 `summary()["artifacts"]` 只含显式发布文件的元数据，不含源码正文或私有 workspace 列表；旧 session 缺少 `artifacts` 时默认为空。harness 增加通用提示：发布源码、发送 artifact id、由接收角色导入自己的 workspace。未硬编码角色或任务答案。
- 必要 QA 链路已覆盖：dev 写入 tiny `.py`，发布给 qa，重启后 qa 导入并让 QA Docker 读取导入文件执行；同时覆盖未授权 peer、快照篡改、符号链接、穿越、类型、大小、覆盖拒绝和重复导入幂等。开发角色原文件保持不变。

### 验证（本次修改）

```text
.venv/bin/ruff format .   # 40 files left unchanged
.venv/bin/ruff check .    # All checks passed!
.venv/bin/pytest -q       # 214 passed, 7 skipped (real Docker opt-in skipped by default)
NLP_DOCKER_TESTS=1 .venv/bin/pytest -q -m docker
                          # 7 passed, 214 deselected
```

完整 pytest 仍覆盖既有 `demo`、`file-demo`、精确 replay 和 collaboration fixture。未读取 live session/凭据，未调用真实模型、网页或 GitHub，未提交或推送，未执行课程任务或生成答案。

## 2026-11-17：课程 Task 1 交付与技术验收

**已核实**

- `deliverables/meeting-room-booking/` 已交付单一 Python CLI + SQLite；源文件 SHA-256 `c75eff0604f70505a8cf4956050cf852a6d07f193d4e1c69a41d12cb5b9d30fe`。初始 6/9 Docker checks；修复 init handler、strict date、`BEGIN IMMEDIATE` concurrent booking 后 9/9，通过后打包目录复跑仍 9/9。
- HKGAI 团队增量编写源码，coordinator 提供上述针对性修复；QA 编写测试，coordinator 驳回不正确的 CLI/schema/availability 断言。最终 QA 真实 Docker 运行 exit 0，`ALL CORE CHECKS PASSED`。Task root 先交付，coordinator 再依据技术证据接受。
- 该结论是技术验收，不是 blind benchmark 或用户评分。release 角色虽在 group 中初始化，但 Task 1 没有模型回合；不能声称四个 agent 都实际贡献，也不能声称所有测试独立。
- Task 1 累计 31 次 HKGAI 请求：prompt 202883 / completion 28284 / total 231167 tokens，包含早期诊断、截断和被驳回测试。该数字是累计调用与 token 用量，不是平均成本或金额；预算计数器保留为 12→24→32，已审计。
- 平台默认测试 214 passed, 7 skipped；显式 `NLP_DOCKER_TESTS=1` 真实 Docker 7 passed。deliverable 的 9 项检查与平台测试分开计。

**未完成 / 边界**

- Task 2 已沿用同组会话启动，其余四个任务未运行；六任务技术分母下 accepted 1/6，不是官方成绩。
- 长期记忆对比/UI、六任务报告与展示尚未完成。

**后续计划（按课程基本范围）**

1. 同组 Task 2：使用实际 SQLite 记录完成任务并验收。
2. 之后顺序完成 newsroom 两个任务、fund 两个任务，各场景保留同组上下文。
3. 最后完成记忆对照实验、按官方要求补最小交互界面，并整理报告与展示。先完成基本课程范围，不增加额外导出、部署或 dashboard 框架。

## 2026-11-17：同组 Task 2 面板交付

- 沿用 Task 1 会话、库结构和全部预算计数；标准库本地 HTTP 面板支持日期筛选、逐房间数量/时长/使用率、忙碌日期/小时、取消率和摘要。未加依赖、账户或云部署。
- 原 HKGAI 交付数值测试通过，但真实 HTML 因 CSS braces/str.format 冲突失败，协调者拒绝。dsh/DeepSeek 修复 CSS、总取消率显示和 HTTP400，保留原始版本及修复哈希。Task 1 源码未变。
- 修复后打包目录的独立 Docker 验收通过 9/9 组；实际启动 HTTP、筛日期、取消后刷新，非仅检查源码。见 deliverables/meeting-room-booking/DASHBOARD_ACCEPTANCE.md。
- Task 2 实际24次 HKGAI调用/493406 tokens，累计55次/724573；不含 dsh 开发调用，未证明成本下降。Task2为lead实现，不声称四角色都贡献。
- 六任务辅助技术验收2/6；其余四任务未运行。下一步顺序执行 newsroom 两任务与 fund 两任务，再补记忆对照和课程交互/报告展示要求。

课程原始要求 §2.5 明确接受简单 CLI；平台当前 CLI 已满足界面形式要求。后续不把 Telegram/Slack/Gradio 或额外前端列为必做，只保留 Task 2 明确要求的交互面板。优先剩余任务、记忆演化证据和提交报告。

## 2026-11-17：新闻场景 Task 1 与架构文档

- HKGAI新闻团队完成政策新闻正文及两份渠道短稿；同组连续上下文已启动Task2。首任务累计40次调用、345594tokens，含空网页重抓、交接纠错和终稿修订，没有删除失败尝试。
- 协调者直接核对三份官方页面，修正适用cohort/日期、跨学校选课、来源属性和占位链接；本轮是辅助编辑验收，fact_checker尚无模型回合，不能把三角色工作称作四角色全部贡献。原始证据和队列日志保留在忽略的session目录。
- 原稿交接出现缩写artifactID与editor未授权问题；editor仅使用自身已获授权证据包编写，未绕过ACL。课程交付目录含终稿、渠道、来源和sha256核对记录，不分发私有对话或原始网页全文。
- reporter自行提议的日期/来源经验经协调者核实后转validated；尚无效果提升结论。
- dsh补齐docs/architecture.md，覆盖路由、私有记忆、沙箱、来源/模型预算和评测/Git边界。CLI已满足课程界面形式要求，未增加前端或部署。
- 固定六任务分母下3/6获辅助技术/编辑验收；Task2进行中、基金两任务尚未运行。

## 2026-11-17：新闻研究 `fetch_text` 原始字节截断诊断

- 已核实的代码/接口层阻塞：`fetch_text.max_bytes` 限制的是原始 HTTP 响应字节，不是返回的可见文本长度。较小的 cap 可能在 HTML `<head>`/脚本中截断，得到 `status="ok"`、`text=""`、`truncated=true`；空文本不是证据或 claim 验证。模型反复用小 cap 抓取会消耗同一 web 请求预算。
- 明确工具说明：`max_bytes` 是原始响应上限；HTML 可省略该参数以使用服务配置上限。新增仅在 HTML 原始响应截断且未提取到可见文本时返回 `warning.code="raw_response_truncated_before_visible_text"`，提示在预算允许时显式增大 cap 或省略。未改状态/字段/错误语义、限额、SSRF、provider 处理，未自动增大 cap 或重抓；每次尝试仍按原逻辑计数。
- 新增 mocked 合成 HTML 回归：长隐藏 head/script 使小 cap 返回空文本+warning，较大显式 cap 返回真实正文；每次 fetch 恰一次 HTTP 调用，请求计数保留。未使用真实 URL。
- 检查：`.venv/bin/ruff check .` 通过；`.venv/bin/pytest -q` 为 215 passed, 7 skipped（默认无 Docker）。以上是接口诊断与离线回归，不声称已在真实新闻任务中验证修复效果，也不声称 Task 2 成功。

## 2026-11-17：新闻 Task 2 验收与基金场景启动

- 同组fact_checker→reporter→fact_checker→chief_editor链完成，写作检测核查稿经协调者对照原始学术abstract、2026出版商页面、2025工作论文及现行厂商指南验收。结论为需要限定，不声称所有检测器无效；包含支持检测能力的反证、误报/漏报、假设基础率算术，以及AI使用与违规的区别。
- 澄清160文档的四类构成、1163篇无groundtruth样本的flag比例并非准确率；纠正范围/统计单位/泛化。协调者提供较新研究线索和多轮审读，不能称为盲测或无人工协助。
- 新闻Task2实际27次HKGAI调用/371772tokens；新闻两任务累计67次/717366tokens。web累计90次HTTP+DoH尝试，60→90扩额保留旧计数。抓取恢复同时受人工指引和预算调整影响，不能归因于接口诊断补丁。
- reporter已验证来源日期经验在Task2的正常私有context检索结果中出现；记录该机制观察，不声称行为提升或已做消融。
- 固定六任务分母4/6辅助验收，基金Task1已启动，Task2未运行。基金场景使用已验证官方modelID deepseek-flash以减少学校API消耗，属于显式新场景配置，不是失败后自动切换；跨场景结果不作模型优劣比较。
- 模拟客户暂用事先说明的默认5年以上/中等风险/允许ETF与现金假设，等待实际用户偏好；所有资金仅为课程模拟，不下单、不对外发布。

## 2026-11-17：provider 历史严格 tool transcript 修复

**已核实**

- 真实 DeepSeek 基金会话累计12次调用；第12次调用 HTTP400、`unknown_calls=1`。`_provider_messages('research')` 头部角色为 `[system,tool,assistant,tool,tool,assistant]`：`max_history_messages=24` 直接切片后，首个 tool 的 assistant tool_call 已不在窗口内；尾部没有待处理的合法调用。该形状违反严格 chat tool 协议。此前 HKGAI 曾接受类似历史，但在 coordinator 再跑一次前不宣称已证明 API 失败原因。
- 修复仅作用于 provider 副本：丢弃无匹配 assistant 的前导孤立 tool；整批省略不完整 assistant tool batch（不补造 assistant/tool 消息）；完整批次按 tool_call 顺序紧跟其已有结果，并把 HITL 期间插入的 human/user 文本延后到该批次之后。持久化消息不改，不自动执行或重放工具；普通 assistant/user 历史与既有精确 legacy envelope 解包不变。
- 新增短历史上限（3/6）合成回归，使用真实 `execute_python`/`ask_human` 批次及 human 插入：严格 provider 校验通过，sandbox 调用不增加，human 文本不丢失，stored history 不变，私有 marker 不泄露。已有 bounded stored history 机制保留；本补丁不重建已丢失的历史 tool observation。

**检查**

```text
.venv/bin/ruff format src/nlp_agents/team.py tests/test_team.py  # 2 files reformatted
.venv/bin/ruff check src/nlp_agents/team.py tests/test_team.py    # All checks passed!
.venv/bin/pytest -q                                               # 217 passed, 7 skipped
```

未读取 session/凭据，未使用 live/Docker/网络/GitHub，未提交或推送；不声称真实会话已修复成功。

协调者后续验收：补充重复tool_call ID边界回归（拒绝批次、不复制工具观察、保留用户文本），focused team tests32passed。真实基金会话第13次DeepSeek调用在显式retry后成功；第12次HTTP400、unknownusage1及原有源码/金额核算结果均保留。证明该真实请求路径已恢复，不外推为模型能力或全部任务成功。

最终本地默认回归：218 passed, 7 skipped；新增历史边界用例纳入完整检查。真实Docker检查未重复执行，本改动不涉及容器构造/执行逻辑。

## 2026-11-17：模拟投资 Task 1 验收

- 用户确认5年以上/中等风险/分散ETF/预留现金，年龄25/100万为课程题设而非真实个人数据。risk否定原70%股票中等标签；协调者用总股票<=60%、港币现金>=20%的演示约束操作化后，最终只留50%SPTM/10%SPDW/10%BIL/30%港币现金。并不声称这是通用风险评级。
- 对照issuer原始HTML核对三只基金grossER0.03/0.03/0.1352%，按最终金额静态年费用315.20港币。假设仅股票下跌20/35/50%、BIL/现金不变时，总值880000/790000/700000（损失12/21/30%）；不是预测或损失上限。
- 拒绝过100倍金额错误、漏计本金、混用版本、FX直接相加、股票比例与风险标签矛盾等草稿；成稿剔除未核实BND及税率/门槛断言、错误70%备选，补足来源链接及数据日期口径。技术验收不冒充盲测。
- Task1累计31次DeepSeek调用（其中1次显式Pro能力检查，其余Flash），报告459520tokens、unknownusage1；保留第12次HTTP400、13次显式重试恢复。marketing本任务未激活，research/risk/manager实际工作。
- 当前六任务辅助验收5/6；Task2已在同组启动，复用任务级HTML工具，不建新前端。年底2026视角的事实截止实际2026-11-17，之后只能作为展望/情景，不虚构未来发布的财报。

## 2026-11-17：半导体HTML演示与六任务集成收尾

- 同组research/risk/marketing/manager交付10页MD+standaloneHTML。事实截止11月17日约07:38UTC，2026年末为展望视角；后续季度/年份只作条件情景。核对公司财报与指引、财年/日历期、币种/百万/十亿、月度/累计同比及未审计标签，不推造全行业总量或未来发布事实。
- 协调者修正公司到行业、毛利到价格/销量因果、客户集中度/相关性、设备供给范围及BIS新闻清单法律解释的过度推断；来源补全实际URL。原始证据包的错误保留为草稿记录，最终已校正slides为验收对象。
- 现成renderer仅支持heading/bullets/plaintext，初稿GFM表格和星号未渲染；改成朴素bullet并将密集来源页拆页，不增加前端或Markdown解析框架。真实Chromium本地文件打开、左右键/Next/边界/10页页码及无自动网络资源均通过，首末页截图已实际审阅。
- 基金Task2实际33次DeepSeek/542425tokens，含第40次输出达到3072上限的失败；显式retry提高到4096且收敛证据包长度后恢复。基金两任务累计64次/1001945tokens，unknownusage1来自Task1第12次HTTP400。保留全部失败和扩额记录。
- 六任务辅助集成验收6/6，包含协调者审读、修复、来源线索与预算/模型配置调整，不能作为盲测模型质量或正式成绩。应用报告token总计2443884（学校两会话122次/1441939，DeepSeek64次/1001945）；dsh开发调用不在此应用统计内，未知用量未补零。
- 最新Canvas公告接口实际返回MissingCanvasauth，故本轮课程要求依据用户提供的完整2026-11-16资料包与原始project文本；不将最新公告核实标记为完成。

## 2026-11-17：评测用量汇总与子任务交付代理修复

- 修复 `aggregate_usage`：按现有去重后的每 scenario session 对 `prompt_tokens`/`completion_tokens`/`total_tokens` 分别求和；三个字段全为已知数值时才输出数值，无 session 或任一 session 该字段缺失则该字段保持 `None`；`unknown_calls` 独立累加，不把未知调用补零，也不因未知调用使已知 token 字段变为未知。
- 报告新增独立 automatic subtask delivery proxy，仅读取现有 `event_log`：唯一 delegation 事件为分母，按 root task、parent/child 及事件先后匹配后续 `subtask_completed`；同一 parent-child 的合法重复委托按 FIFO 分别匹配。忽略 `parent_continuation`、root finish 及孤儿/重复 completion；session 内按 `event_id` 去重，并沿用现有 scenario session 去重。未新增运行时状态/ID/命令/模型调用；`subtask_acceptance_rate` 仍显式 unavailable，交付代理明确标注非人工验证成功，报告不复制私有事件内容。
- 新增聚焦回归：两个各含两任务的 session 已知用量只求和一次；缺失字段传播为 `None`；无 session 时用量与子任务交付均不可用；嵌套、同 parent-child 重复、部分未完成、孤儿 completion、`event_id` 重复及 root finish 案例。
- 检查：`.venv/bin/ruff format src/nlp_agents/evaluation.py tests/test_evaluation.py`、`.venv/bin/ruff check src/nlp_agents/evaluation.py tests/test_evaluation.py` 通过；最终 `.venv/bin/pytest -q` 为 222 passed, 7 skipped。首次默认回归暴露 `unknown_calls` 在 session 循环内重复求和的问题，修正后重跑通过。以上仅为离线合成/保存状态验证，未重跑实际六任务，不声称正式成绩或人工子任务验收。

## 2026-11-17：指标复核、记忆对照与课程材料归档

- 协调者发现子任务未匹配集合需每session隔离，dsh修复并补跨session同root/角色不匹配回归；focused evaluation14passed，最终默认223passed7skipped，ruff全库通过。真实Docker独立7passed/7.40s，不与默认跳过用例混算。
- dsh实现显式live、最多6次的DeepSeek合成来源日期探针；默认dryrun及评分selfcheck通过。协调者审查后实际运行6次/1810tokens/5.254秒，三道新题有/无记忆均3/3，未观察到增益；无错误/重试，session和reporter记忆前后哈希相同。探针调用不混入六任务186次/2443884已知token统计。报告不声称记忆已经改善未来任务表现。
- 归档性能报告、纯MD展示提纲、6任务自动报告（源哈希/路径归一化）、原始gitlog文本及真实浏览器截图；截图明确本地gitlog渲染，不是GitHubUI，也不证明多个人类组员贡献。原始私聊/模型响应/凭据仍在忽略目录。
- 运行时Gitpush单文件隔离分支已备好冻结57b29353预览，尚未收到写入token，不称已推送；用户已获仅授权5202nlp的fine-grained token获取步骤及本地私有空模板。最新Canvas认证和final unseen验证仍未完成。

## 2026-11-17：Git服务真实隔离分支推送验收

用户填入私有NLP_GITHUB_TOKEN后，协调者检查冻结预览并显式运行helper，通过现有GitWorkspaceService.push推送57b29353至runtime-git-check-20261117。服务实际返回pushed；独立GitHub GET核对branch、tree和唯一connection-check.md blob与预览一致，main仍85c525c。无force/delete或新模型调用，不声称新一轮Agent自主全链路运行；token未写入输出/证据/Git，本机文件权限600。归档脱敏验收及更新架构、性能报告、展示提纲。仅文档/证据变化，不重复代码测试；此前223默认与7真实Docker结果仍按原范围保留。

## 2026-11-17：delegated child natural-language return 修复

- 已核实缺陷：delegated child 无 tool_calls 的自然语言回复走 no-calls 分支，直接清除 `active_item`，未把私有结果/continuation交给 parent；queue 为空且 root 仍 running。
- 修复仅限 `src/nlp_agents/team.py`：当 `active_item.kind == "delegation"`、reply content 为非空文本且无 tool_calls 时，按现有 validated chain/parent 规则把 bounded text 私有交给 actual parent，用现有 `_queue_parent_continuation` 在清除 `active_item` 前排队一次，并发出 `subtask_returned`（`origin="assistant_text"`）。不伪造 tool_call/tool_observation，不调用 `_handle_finish`，不新增 LLM 调用/重试/提醒/虚构输出，不标记 root delivered/accepted；parent 仍自行审阅并决定。
- root 无工具普通回复、空 delegated text、unknown/invalid parent 保持旧行为。continuation 文案改为中性 “child returned the delegated work / review result, decide whether to continue”，explicit finish 也使用同样中性文案，不声称质量完成。
- 回归覆盖：natural child return 后 parent 恰好恢复一次、bounded private result 不泄露给其他 agent、root 未 delivered 且 verdict unreviewed、事件为 `subtask_returned` 非 `subtask_completed`、无合成 tool call；reload 后 parent turn 前恰好一个 continuation；nested lead→dev→qa 两级 chain/depth 正确；root natural reply 仍 idle/unverified，空 child text 不自动接受。
- 检查结果：`.venv/bin/ruff check src/nlp_agents/team.py tests/test_team.py` → All checks passed!；focused `pytest -q tests/test_team.py -k 'natural_text or two_children or delegation_recipient'` → 6 passed；最终默认 `.venv/bin/pytest -q` → 226 passed, 7 skipped。以上均为离线合成回归；未读取凭据/私有 runs，未使用 network/model/Docker/GitHub/commit，未修改 runs。冻结 failed baseline 保留为外部证据，不声称实际 newsroom live 已修复，等待协调者 fresh repair cohort 验证。

## 2026-11-18：冻结失败、工程恢复与单人贡献核实

- 用户确认一人完成，贡献材料按单一实际GitHub身份整理，不虚构组员或历史跨度。Canvas公告/作业两接口仍Missingauth；Outlook ARIN5202/MAIE5221近期关键词查询仅见11月15日中期测试发布与其他非项目通知，未核实最终deadline/发布状态。
- dsh准备独立合成场景、成对初始化与私有经验迁移工具。初始脚本lint两项由自动修正并格式化；源角色留在忽略目录，公开仅prompt/源码/输入/经验哈希。实现超时后的实际文件已审查再执行，没有把headless退出当作工作完成。
- 24a3b0d源码哈希冻结测量：无记忆3次/11702token、有记忆5次/21902token，均根任务running但子reply后队列空；Task2未运行，外部诊断STALLED，0/4。未交付任务不可accept/reject，运行态仍unreviewed；未重置预算或改写为rejected。
- 审查补回原legacy测试函数定义（此前被误并入新增root/empty用例），完整默认最终227passed7skipped，ruff通过。原三条实际assistant回复离线回放证明新增文本返回路径能恢复父级且重启只排队一次，不当成新live通过。
- 独立工程恢复新会话14次/64911token，含三次实际HITL介入：题设确认、拒绝禁止的Python执行、重复确认。草稿生成但未finish即预算耗尽，Task1BUDGET_EXHAUSTED/Task2NOT_RUN，0/2；无新增textreturn事件，不能声称该分支live验收。原冻结结果不覆盖。新live累计22次/98515token，unknown0，不含dsh开发调用；28上限未用完，不为失败追加额度。
- 展示复演：真实隔离Docker预约9/9、面板9/9组通过，原HTML10页键盘/按钮/边界及无外部资源通过。归档公开脱敏证据、源码修复与现状报告，下一步优先调用效率与新任务稳定性；记忆收益仍未获证明。

## 2026-11-18：交付网页对话工作台

- 用户明确要求可使用且完善的窗口，新增nlp-chat标准库服务、本地三栏响应式HTML/CSS/JS，dsh分文件实施、协调者审查。共享契约最初在宿主tmp不可被dsh命令沙箱读取，停止后移入项目文档再重启；没有让两端猜接口。核心运行时/旧测试组不改。
- 支持自由任务/代码围栏、群组续问与角色私聊、修订归档/预算连续、每批1–3步、并发锁、停止、精确HITL及文件查看。修正字母序误选负责人、私有工作项/完成摘要泄漏到其他频道、普通文字重复、预算字段错误和把jobdone当任务完成。中文状态/角色及待回复提示已核对。
- 最终NLP_UI_TESTS=1 uv run pytest -q为242passed7skipped，含14HTTP集成与1真实只读渲染回归；ruff、JS语法、wheel资产字节一致性通过。浏览器控制不可用，未声称每个按钮已手点；已做HTTP操作链、只读DOM回归、桌面1440x1000/手机390x844实际截图审阅。
- DeepSeek Flash真实首次/续问共2次4858tokens（prompt4848/completion10/unknown0），收到回复且私聊不串入群组。多次页面加载/服务重启后请求仍2；没有新增HKGAI调用。
- 初始任务终端进程结束会停止服务，已改为独立后台进程，重启恢复了会话/预算且未自动运行。服务仅127.0.0.1:7860，用户确认SSH连kail，提供本机转发说明；凭据600且Git忽略，未公网暴露，不并入六任务或冻结复验成功率。

## 2026-11-19 自动协作与预算

- 网页会话默认 64 次调用，上限 160 次。提高预算保留累计用量，在有待处理工作的情况下自动恢复。初次提交和消息发送均由后台自动推进，页面轮询只读状态。
- 同一父任务的独立子任务可并行获得模型回复，工具操作按次序应用。任何子任务进入人工确认时停止应用后续并行结果，已发出的请求计入预算。负责人等待所需的子任务返回后再整合。群组活动只展示协作状态。
- 新会话的常规 Python 可在无网络、只读工作区的 Docker 中自动运行。已验证容器只能使用 loopback、无法写工作区、可以写临时目录。课程要求的阻塞性澄清与关键操作许可保留。
- 两次合成任务的 DeepSeek 实测分别用 8 次和 13 次请求。第一次两个子角色并行参与并生成草稿，负责人随后发消息等待工作，未正式交付。补充任务交接规则后第二次触及 12 次人为测试上限，明确提高到 20 次后保留累计用量并在第 13 次交付，文件整合了 QA 和发布角色的结果。第二次没有人工澄清或审批。
- 含实际 Docker 和 Chromium 渲染在内的全量测试通过 253 项。

## 2026-11-19 网页任务截断恢复

工作台实际会话中多次出现 DeepSeek 回复达到原 2048 token 上限，自动运行随即停止。新会话使用 4096，自动模式只对明确的回复截断恢复原角色的保存工作项，上限逐级提高到 8192。恢复保留请求预算与错误记录，只处理完整回复。页面显示可读的具体错误。覆盖同轮自动恢复和从已保存失败恢复的 HTTP 回归。
