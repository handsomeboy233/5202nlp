# 架构说明

本平台是课程 mid-test 的四角色持久化运行时。场景及角色/任务提示词从仓库外目录只读加载，原样进入各角色上下文；运行时只提供通用调度、隔离、预算与记录，不内建固定的团队工作流。核心实现见 [team.py](../src/nlp_agents/team.py)。

## 1. 调度、消息与人工介入

session JSON 持久化 `active_task_id`、`active_item`、`queue`、`pending_human` 和任务/验收状态。人工 `start-task` 只把第一个角色入队；之后由模型依据角色提示词调用 `delegate_task` 动态形成任务链。委派拒绝未知角色、自委派、循环链及深度/跳数超限；成功入队后当前角色让出，子角色获得下一 turn。子角色显式 `finish_task` 记为 `subtask_completed`；若仅返回非空普通文本，则记为 `subtask_returned`（不是显式完成）。两条路径均把有界结果私下返回实际父角色，并只排队一次父级continuation；父角色决定如何继续。普通文本不伪造工具调用、不自动标记根任务delivered/accepted，空回复保持旧行为。顶层 `finish_task` 只写 `delivered=true`、`human_acceptance=unverified`，不等于协调者/人工验收；只有显式 `accept-task`/`reject-task` 才形成独立 verdict，且不改变交付状态。

群聊写入全部角色历史，私聊只写目标角色。`ask_human` 或关键 Python/推送审批会把请求 id、原工具调用和剩余批次冻结到 `pending_human`；进程重启后 `reply` 只接受一次并恢复同一角色/批次，已执行写入不重放。每次状态转换都先校验再原子替换保存，避免半写。Provider 副本按完整工具批次整理：省略窗口截断留下的孤立/不完整 tool 对话，已有结果紧跟其调用，期间的人类文本保留到批次之后；不重写持久化历史或重放工具。历史仍有界，不能据此声称重建了已丢失的旧工具响应全文。概览：

```mermaid
flowchart LR
  H[人工任务] --> Q[queue]
  Q --> A[角色 turn]
  A -->|delegate| Q
  A -->|ask_human / approval| P[pending_human]
  P -->|reply once| A
  A -->|finish 顶层| D[delivered]
  D --> V[人工 verdict]
```

## 2. 私有经验记忆

每个角色有独立的 `memory/<agent_id>.json`，位于 session 同级而非 workspace。记录只能由模型提议为 `candidate`，候选不参与检索；人工 `memory validate` 需要显式证据，且源任务必须已 `accepted`，或已 `rejected` 并给出实际失败原因。合法后才转 `validated`，`revoke` 后停止检索。检索只用当前任务文本做确定性关键词重叠，最多取 3 条，仅注入所属角色的单次 system context，不写入永久历史、不跨角色、不进入群聊事件。见 [experience.py](../src/nlp_agents/experience.py)。没有向量、嵌入、自动训练或基准答案缓存；离线测试只证明状态机和隔离，记忆带来的实际提升尚未得到测量证明。

## 3. 工作区、Docker 与跨角色文件

每个角色有独立 workspace；通用文档工具只接受 `.md`/`.txt`，Python 工具按有界 chunk 读写，覆盖/追加要求 SHA-256 匹配。Docker 沙箱只绑定该角色目录到 `/workspace`，以非 root 运行（宿主为 root 时用 65534:65534），`--network none`、只读 root、受限 tmpfs `/tmp`、cap drop、no-new-privileges、内存/CPU/PID 限制和超时；超时会强制清理容器。它是执行隔离层，不是完整主机安全边界，见 [sandbox.py](../src/nlp_agents/sandbox.py) 与 [workspace.py](../src/nlp_agents/workspace.py)。

跨角色不直接共享目录或执行对方文件。`publish_artifact` 从所有者 workspace 读取 `.py`/`.md`/`.txt` 快照，记录 SHA-256、大小和显式接收者 ACL；`import_artifact` 只允许授权角色把相同后缀的副本写入自己的 workspace，校验哈希且不覆盖不同内容，传输本身不执行代码。HTML slides 不是通用后缀开放：只有初始化时按 task id 显式启用的任务才注册该工具，由 [slides.py](../src/nlp_agents/slides.py) 生成受限的 standalone 文件。网页研究服务运行在 Docker 外，使用固定搜索端点和有界抓取，逐跳检查公有 DNS/地址并共享持久化请求预算；这是 best-effort SSRF 防护，不是加固代理，代码容器始终无网络。见 [web_research.py](../src/nlp_agents/web_research.py)。

## 4. 模型提供者与角色

CLI 提供离线 demo/replay 以及允许的 live 适配器 DeepSeek、HKGAI（学校网关）。live 调用每次 `step`/`run` 都必须显式 `--allow-live`，密钥只从宿主环境读取，不写入 session。每次请求受调用数、输出 token 和超时上限约束；usage 按调用累计，缺失字段保持未知而不伪造 0。失败不会自动重试，也不会切换到另一提供者；只有人工对 `failed` 且未评审任务执行 `retry-task` 才会重新入队。见 [providers.py](../src/nlp_agents/providers.py)。四个角色的职责、提示词、历史和 workspace 相互独立，可由同一模型承担；系统不要求也不声称每个角色必须使用不同模型，角色异构性来自任务分工而非模型差异。

## 5. 评测、Git 与边界

评测固定外部 3 场景 × 2 任务 = 6 个任务。没有 session/任务为 `NOT_RUN`，并区分 `UNREVIEWED`、`ACCEPTED`、`REJECTED`、`FAILED`、`TIMEOUT`、`BUDGET_EXHAUSTED`；主完成率始终是 accepted/6，缺失任务不从分母移除，另有 accepted/已运行任务作为显式分母的辅助率。报告记录场景/任务源指纹、历史运行 commit 与当前报告代码 commit、每任务时间和实际人工等待、去重后的 session 级 usage、artifact 路径/哈希/存在性；没有可靠来源的 per-task active time 与 subtask acceptance rate 标为 unavailable（后者因尚无子任务验收定义）。`finish_task` 从不产生 accepted。见 [evaluation.py](../src/nlp_agents/evaluation.py)。

Git 服务在 session 服务目录维护独立 bare 仓库，位于所有 Docker mount 之外；用 plumbing 生成受控 commit，不执行 agent 内容中的 hooks/配置。push 固定一个已配置 GitHub remote 和分支，审批冻结 commit/remote/branch，只允许推送已记录的不可变 commit，不支持 force/delete/任意 refspec。Git服务已在隔离分支完成真实单文件推送，远端commit/tree/blob与冻结预览一致（见[传输验收](evidence/git_transport_check.md)）；此次是协调者批准helper调用同一服务，并非新一轮模型驱动全链路演示。主仓库同步是单独步骤。见 [git_service.py](../src/nlp_agents/git_service.py)。

课程明确接受简单 CLI，因此无需额外 UI。整体限制是：离线/scripted/mock 测试证明的是 harness、隔离与持久化管线，不证明通用模型质量、安全性、自主协作效果或官方成绩；六任务真实多角色行为已有辅助集成记录；小型记忆对照两条件均3/3，尚未证明收益（见performance_report.md）。需求与命令见 [midtest_requirements.md](midtest_requirements.md)。

## 本地网页入口（2026-11-18）

按用户要求新增nlp-chat，team_web.py以标准库HTTP/后台线程包装同一TeamRuntime，见[使用说明](chat_ui.md)。网页仅管理独立runs/web-chat会话；每次显式运行最多3步、同会话互斥、轮询与刷新不调用模型。原文任务包括代码围栏写入自有快照，教师角色prompt不改。群组/私聊按事件与UI轮次投影；工作项只公开元数据，私聊完成摘要不串入其他频道。修订先归档，累计预算保留。凭据只由宿主私有配置读取，监听loopback、经SSH转发。HTML/CSS/JS随包提供，无新增依赖/CDN；文件按文本预览、HTML作附件下载。此入口不改变课程验收口径或此前稳定性/记忆收益结论。
