# 架构说明

本平台是课程 mid-test 的四角色持久化运行时。场景及角色/任务提示词从仓库外目录只读加载，原样进入各角色上下文；运行时只提供通用调度、隔离、预算与记录，不内建固定的团队工作流。核心实现见 [team.py](../src/nlp_agents/team.py)。

## 1. 调度、消息与人工介入

外部清单定义任务顺序和四个角色的职责。创建会话时保存完整快照供评测匹配。每次显式启动只把当前题发给四个角色，并让首个角色先行动。已完成的题目和各自的验收记录独立保留。修订会重新开启当前题并清除旧验收。

`delegate_task` 将子任务放入队列。系统拒绝自我委派、循环、未知角色和超限调用。每条委派以事件 ID 标识，同一角色收到的两条委派可分别追踪。子角色使用工具完成时记录 `subtask_completed`，用非空文字回传时记录 `subtask_returned`。结果私下送给上级，上级等到相关分支完成才继续。角色和人工均可审阅，人工结论优先。根任务交付后仍需独立人工验收。

网页自动模式可让最多三个同级、不同接收者的独立委派并行推理。主线程构造各自的消息快照和请求额度，按队列顺序串行应用回复和工具动作。调用前先保存预算预留。进程中断可能留下已预留而尚未发送的请求，核对费用应结合学校网关记录。首次可识别的模型名也在发送前落盘，续跑时拒绝切换已保存的模型。

群聊写给全组，私聊只写目标角色。提交模型前会整理被历史窗口截断的工具批次，省略缺少配对的回执。工具动作有独立检查点。遇到澄清、Python 审批或推送审批，会话保存当前调用和剩余批次。操作锁覆盖版本核验、执行和持久化，防止并发批准或旧副本覆盖新状态。审批已认领但结果未知时，先核查实际产物和外部状态，再决定是否显式重试。进程退出无法撤销已经完成的外部写入。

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

### 可选的稿件复核

[复核模块](../src/nlp_agents/peer_review.py)在会话创建时校验角色。在启用复核的会话中，只有首位角色在顶层工作时才能用 `request_review` 送审。系统先检查队列、剩余预算、路径与文件大小，再把选中的文本加入审稿人的私有历史。审稿人会收到当前题的群组原文。负责人自己的笔记和其他题的题面不会随稿件发送。

指定的稿件审查回合只提供 `finish_task`。审稿人直接检查收到的文本和两组字数统计，无法在该回合运行 Python、读取私有文件、重复委派或把稿件转发给其他角色。普通委派仍保留任务工具。英文计数按空白分隔，另列至少包含一个英文字母或数字的项数，方便看出表格、分隔线和标题标记的影响。这两种统计均包括标题文字。

开启独立复核后，读写文本的回执也提供两种计数。当队列为空且负责人仍须送审时，系统按剩余请求和步数的较小值预留送审、每人一次决定和最终交付的回合。刚好够用时，只向负责人提供写入、更新、求助和显式送审四种工具。额度不足则在模型请求前暂停并保留当前任务。若稿件已经全部获批且摘要未变，剩余一次请求也可以交付。

每轮请求把文件 SHA-256 和各角色的委派 ID 存入会话。只有匹配该任务、版本、委派和接收方的显式决定才有效。重新送审可以增加文件，必须保留本次修订已送审的路径。交付时再次读取文件核对内容，缺失或变动都会阻止交付。重新打开任务会清空当前有效的复核结果。日志校验用于发现记录不一致，无法证明评价本身正确，也不提供抵抗本机篡改的签名保证。

## 2. 私有经验记忆

每个角色有独立的 JSON 经验库，位于执行挂载之外。新建标准会话使用 `memory/`，重置及同目录的独立会话使用各自的目录。候选记录需经人工核对证据。读入已验证记录时检查审核证据、创建和审核的带时区时间戳，以及是否存在冲突的撤销记录。审核时间按实际时刻比较，不得早于创建时间。源题可以是已验收的成功案例，也可以是有实际原因的拒绝案例。撤销后立即停止本地检索。跨会话复制只接受同场景、同角色标识、同名称和同提示词的已验证记录，并在复制期间锁住两侧会话。复制后的记录独立管理。

检索范围包括当前题、委派描述和最近一条用户消息。多词短语保持相邻，标准化全角字符和空格，英文按词边界匹配，中文允许连续子串。按命中的不同短语数、最长短语和验证时间排序，最多三条。正文仅临时放入所属角色的模型上下文。私有事件只计条数，旧运行缺少事件时，报告将请求列为未观察。详见 [experience.py](../src/nlp_agents/experience.py)。

文件操作和 Python 执行失败时，调度器最多为当前分支保留一条检索提示，例如 `read_text not_found`。候选词来自固定的工具名和错误类别，不使用路径、文件正文、标准错误或人工审批回复。提示仅对同一任务的当前接收角色生效。应用下一次模型回复后清除，同一批次内同一工具随后成功时也会清除。经验正文仍须通过审核并符合该角色的权限。已撤销的经验不会被检索。跨会话导入是角色私有的独立副本，之后的撤销作用于本地副本。

## 3. 工作区、Docker 与跨角色文件

在 POSIX 系统上，新建工作区、角色目录及经验目录使用 `0700`。文本草稿、Python 源文件、会话、记忆、导出记录及 Git 和网页工具的状态文件在同一目录内以仅限本人读写的临时文件写入并原子替换，发布的工件快照设为 `0400`。既有目录和未重写的旧档案不会自动更改权限。同一宿主账户仍可查看文件，角色间的隔离由运行时和容器挂载范围提供。

团队默认 Docker 沙箱断网。网页新建会话默认勾选 Python 审批。勾选时，批准后才能运行代码并写入本角色目录。关闭后，自动执行只有只读挂载，保存文件应使用专用工具。通过 CLI 恢复同一会话时沿用保存的策略。应用外部注入的测试沙箱需单独核对。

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
