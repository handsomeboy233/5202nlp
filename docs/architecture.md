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

中期评测默认 3 个场景、每场景 2 道任务。新测试包可以用 `evaluation_suite.json` 声明各场景的必测任务，主完成率按清单的总任务数计算。缺失的运行记为 `NOT_RUN` 并保留在分母。报告区分已交付、已验收及失败等状态，并记录来源指纹、运行及评测版本、端到端耗时、人工等待、按会话去重的用量与产物校验。有效人工 verdict 形成根任务的验收结论。 [评测实现](../src/nlp_agents/evaluation.py)

每个子任务持有委派事件 ID。该 ID 跟随队列、嵌套返回和失败重试，使验收可定位到一次具体委派。父 Agent 使用 `review_subtasks` 附证据批量验收自己的直接子任务。评测人员可以在 CLI 查看记录并附证据复核。子任务成功率的分母为全部委派，未复核的已交付项记为 `UNREVIEWED`。历史报告保留事件匹配交付率，旧会话的验收率取决于实际保存的 verdict。 [子任务统计](../src/nlp_agents/subtasks.py)

Git 服务在 session 服务目录维护独立 bare 仓库，位置在所有 Docker 挂载目录之外。服务构建受控 commit，审批时冻结 commit、remote 和分支，批准后推送该 commit。11 月 25 日，DeepSeek 实际调用工作区写入、Git 快照提交和推送工具。审批后核对了隔离分支的远端 commit、tree 和 blob。 [Git 服务](../src/nlp_agents/git_service.py) · [首轮传输验收](evidence/git_transport_check.md) · [模型调用推送提交](https://github.com/handsomeboy233/5202nlp/commit/d9e011cefb991d43faa366678c57b11656158534)

实验范围和结果见 [性能报告](performance_report.md)。课程提交与展示要求见 [课程要求汇总](course_requirements.md)。

## 6. 工作台和评测入口

`nlp-chat` 将同一个 `TeamRuntime` 封装为 HTTP 服务和后台执行线程。网页提交后自动推进，遇到真正的澄清、关键操作审批、交付或预算耗尽时暂停或结束。工作台管理 `runs/web-chat` 内独立会话，按频道显示群组事件与对应角色的私聊，修订前归档上一版输出。监听 loopback，可经 SSH 转发。 [使用说明](chat_ui.md)

新建会话时可选同一团队模板的旧会话。角色 ID、名称和提示词必须匹配，仅复制人工验证的记录并保留来源。候选和已撤销记录留在原会话。工作台的「中期测试结果 · 6 项」入口在 `/midtest` 展示已验收的交付物快照，无需运行模型。 [记忆复用实现](../src/nlp_agents/memory_transfer.py)

`evaluation_suite.json` 放在测试包根目录，使用 `scenarios` 映射列出场景目录和按顺序编号的任务文件。下例声明一个有三道任务的场景。

```json
{
  "name": "Final Evaluation",
  "scenarios": {
    "scenario_1_example": ["02_task_1.md", "03_task_2.md", "04_task_3.md"]
  }
}
```

```bash
uv run nlp-team subtasks list --session <session.json> --task-id 1
uv run nlp-team subtasks review --session <session.json> --delegation-id <event-id> \
  --verdict accepted --evidence "<observed evidence>"
uv run nlp-team memory reuse --session <new-session.json> \
  --source-session <old-session.json> --agent-id reporter
uv run nlp-evaluate --scenario-dir <test-bundle> --session <session.json> --output <report.md>
```
