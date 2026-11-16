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
