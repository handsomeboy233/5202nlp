# 本地团队工作台接口

服务绑定回环地址。默认端口 7860，页面与 API 同源。请求和返回值使用 JSON，错误字段为 `error.code` 和 `error.message`。配置查询只返回可用性和模型名称。密钥保留在宿主环境。请求体限 64 KiB，使用 UTF-8 编码的 JSON 对象。重复字段、非有限数、无效 Unicode 或嵌套超过 64 层返回 HTTP 400 和 `invalid_json`。审批字段只接受字符串 `approve` 或 `reject`。

## 读取

| 接口 | 用途 |
|---|---|
| `GET /api/config` | 列出模型提供方、模板、运行权限和预算范围。 |
| `GET /api/sessions` | 列出会话、运行状态和累计请求数。 |
| `GET /api/sessions/{id}?channel=group` | 获取群聊、任务状态、预算、后台批次、活动和文件概览。将 `group` 换成角色 ID 查看相应频道。 |
| `GET /api/sessions/{id}/file?agent_id=…&path=…` | 读取角色工作区中的指定文件，按文本预览。已登记的 HTML 导出还要校验其摘要。 |
| `GET /midtest` | 展示固定中期归档。缺少对应会话时，页面会标明该记录只在原机可用。下载原件保留原文。 |

快照中的 `current_task_id` 表示当前题，`can_start_next_task` 表示能否启动清单的下一项。公开频道提供活动类型、角色、时间和状态，私聊、委派内容、回传正文和待审批详情只在相关角色频道显示。浏览器操作者拥有本地管理权限，角色视图无法替代多用户身份鉴别。

## 创建与运行

`POST /api/sessions` 必填 `profile`、`provider` 和非空 `task`，可选 `title`。任务原文进入状态快照，支持 Markdown 围栏。评测要求与外部题面逐字相同。启动第一题时，后续题目正文不会加入角色消息。

| 参数 | 行为 |
|---|---|
| `max_requests` | 4 到 512 之间的整数，默认 64，同一会话内所有角色与题目共享。 |
| `reviewers` | 可选，默认空数组。仅接受当前模板中互不重复的非负责人角色 ID。启用时最少需预留人数加 2 次请求。错误码为 `invalid_reviewers` 或 `review_budget`。 |
| `review_rules` | 可选 JSON 对象。与 `reviewers` 配合，格式见[逐文件检查](../README.md#可选的逐文件检查)。支持在创建会话时通过 HTTP 或 CLI 传入，网页表单默认不指定。错误码为 `invalid_review_rules`。 |
| `require_execution_approval` | 浏览器默认勾选并发送 true。兼容旧客户端，HTTP 请求省略此项时为 false。默认 Docker 沙箱在自动执行时只读，批准后才允许 Python 写入角色目录。两种模式均断网。 |
| `enable_web` | 默认关闭。开启后由宿主检索公开网页，最多 35 次请求，每次超时 6 秒。 |
| `enable_git` | 默认关闭。需要宿主配置，推送仍需审查冻结的目标、分支和提交。 |
| `enable_html_slides` | 默认关闭，在创建时只作用于第一题。 |
| `memory_source_session_id` | 可选。同模板且角色完全匹配时复制已验证经验。来源忙碌或已变化时返回 409。 |

规则对象最多 8 KiB。每题最多 4 个工作区相对路径，路径限 120 字符，支持单词字符、点、连字符、空格和路径分隔符 `/`。不得使用隐藏目录或路径穿越。每个文件的 `min_words` 和 `max_words` 均为可选非负整数。可选的 `required_phrase` 最多 80 字符，可用空格或连字符分隔单词。送审时 `review_file_set` 表示文件集合与约定不一致，`review_requirements` 表示稿件内容尚未满足要求。两种情况均不会向审稿者分发文件。

快照中的 `summary.peer_review` 返回 `reviewers`、`file_count`、`decisions` 和 `status`。状态可能为 `off`、`required`、`pending`、`revise`、`approved` 或 `stale`。审稿人可选择 `approve` 或 `revise`，只返回普通文字会记录为 `no_decision`。摘要省略稿件路径、正文、散列值和审稿意见。当前题重新开启或启动下一题后需重新审批。

当剩余请求或步数不足以完成新一轮审稿和交付时，`job.error.code` 为 `budget_exhausted`，`job.error.reason` 与 `summary.budget.exhausted_reason` 均为 `review_budget`。这时剩余额度可以大于零。以快照中的实际用量为准，暂停不收费，系统保留当前回合，用户决定是否提高上限。

以下路径相对于 `/api/sessions/{id}`，均使用 POST。忙碌或状态已变化时刷新快照再做决定。不要自动重复审批。

| 路径 | 请求与效果 |
|---|---|
| `/message` | `recipient` 为 group 或角色 ID，`text` 为消息。向已交付任务追加修订会归档上一版、重开当前题且重置该题验收。 |
| `/next-task` | 必填 `text` 与当前题编号字符串 `expected_task_id`。当前题已交付、无待处理工作且预算充足时，按声明顺序启动下一题。可选 `enable_html_slides` 只授权新题，默认关闭。 |
| `/run` | 传 `{"auto": true}` 持续推进，或以 `steps` 请求 1 至 3 步。需要服务开启实时执行权限和可用提供方。自动模式最多并行三条符合条件的同级委派。 |
| `/stop` | 请求暂停。已经发出的调用仍可能完成并产生费用。 |
| `/reply` | 传入 `request_id` 和回复 `text`。审批还需 `decision` 为 approve 或 reject。每个请求只接受一次，执行中断后先检查结果。 |
| `/budget` | 用更大的 `max_requests` 显式调整本会话上限，累计用量保留。 |

普通发送和下一题是两个操作。网页仅在群聊有下一题时显示该题的 HTML 开关。换会话和成功启动下一题后会清除勾选。刷新页面只读状态。
