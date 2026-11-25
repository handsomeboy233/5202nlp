# 团队工作台：使用与启动

`nlp-chat` 使用 Python 的 `ThreadingHTTPServer` 和后台线程封装 `TeamRuntime`。网页使用同一运行时的自动协作调度，课程评测会话仍在独立目录中。所有本应用创建的会话都位于 `--sessions-root` 下（默认 `runs/web-chat`），
每个会话包含自己的私有场景快照、状态 JSON、工作区与修订归档。

## 启动

```bash
uv run nlp-chat \
  --scenario-dir /path/to/external/scenario-dir \
  --sessions-root runs/web-chat \
  --host 127.0.0.1 \
  --port 7860
```

浏览器打开 `http://127.0.0.1:7860`。前端静态文件从包内的
`nlp_agents/web_ui/` 读取（`/`、`/app.js`、`/styles.css`），无 CDN、无外部依赖。
页面随服务一起打包，提供新建团队、群组/角色私聊、运行控制、澄清/审批、成果预览下载。

顶部的「中期测试结果 · 6 项」打开 `/midtest`，展示六项已验收的交付物和证据。页面直接读取归档，查看时无需调用模型。新建团队可从同一模板的旧会话复用已验证的私有记忆。

离线启动只需要场景目录。若要显式允许模型执行：

```bash
uv run nlp-chat \
  --scenario-dir /path/to/external/scenario-dir \
  --sessions-root runs/web-chat \
  --host 127.0.0.1 \
  --port 7860 \
  --allow-live \
  --private-config .env.chat.local.json
```

`.env.chat.local.json` 是私有 JSON 对象，仅允许以下键：
`DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`SCHOOL_API_KEY`、
`SCHOOL_API_BASE_URL`、`SCHOOL_MODEL`、`SCHOOL_AUTH_MODE`。
请把它加入本地忽略规则，不要提交；服务不会在 HTTP 响应、启动日志或命令行参数中
回显这些值。`--allow-live` 关闭时，会话仍可创建，但运行按钮对应的 API 会返回
`live_not_allowed`，`/api/config` 中提供方的 `configured` 字段表示凭据是否就绪。

## 预算与执行范围

- 每个会话的 `max_requests` 为 4–512，创建时默认 64；请求预算在会话内累计，
  不会因为一次修订或重新加载而重置。
- UI 创建会话时显式使用 `max_output_tokens=4096`、`timeout=30` 秒和
  `max_history_messages=128`，不依赖核心运行时的较小默认值。
- 用户任务原文（包括 Markdown 代码围栏和首尾空白）会完整保存在会话状态的
  任务 1 中；写入磁盘的场景文件只使用安全的初始占位文本，供现有加载器解析。
- 群组后续消息以场景快照中的第一个角色（负责人）为实际接收者；角色展示也保持
  该场景顺序，不受状态 JSON 排序影响。
- 提交任务或发送消息后，服务器持续运行，直到交付、等待回复、暂停、错误或预算用尽。
  独立的同级子任务最多三个并行调用模型。工具操作按队列应用，负责人等待子任务返回后整合。
  `POST /api/sessions/:id/run` 接受 `{"auto": true}`，原有 1–3 步模式仍可用于调试。
  页面刷新只读取状态。
- 同一会话同时只有一个后台批次；运行、消息、回复等写操作在忙时返回 409。
  停止请求在当前一轮执行结束后生效。
- 自动模式遇到模型回复截断时，从保存的工作位置重试，单次输出上限逐级提高到最多 8192 token。失败请求计入原预算，已执行的工具不会重跑。其他失败会显示原因，重启服务后可从页面手动启动。
- 任务 1 完成后可继续对话：旧状态会先归档到该会话目录内的 `archive/`，随后在任务 1
  上重新打开修订；预算、计数器、角色历史、工作区、记忆和事件都保留。验收结论保持
  `unreviewed`，交付不等于人工验收，也不会自动生成课程评测结论。

## 隐私范围

- 群组频道只显示公开消息和中性协作活动元数据（角色 / 类型 / 状态 / 时间），
  不包含私密模型文本、私密人机消息、委派内容或结果摘要。
- 角色频道只显示该角色作为发送者或接收者的事件；待处理问题 / 审批也只在该角色
  频道出现。
- UI 发起的私密后续修订会记录不含用户内容的私有轮次元数据。该轮产生的根任务完成
  事件、任务摘要和活动项文本只对同一私密角色可见，不会出现在群组或其他角色频道；
  更早的公开完成历史仍然保留。
- `summary.active_item` 只投影 `recipient`、`sender`、`kind`、`depth`、`chain`、
  `task_id`，不包含委派任务正文或 `continuation_summary`。
- 文件接口只能读取指定角色自己工作区内的 `.md`、`.txt`、`.py`、`.html`，
  限制 64 KiB；绝对路径、`..`、隐藏文件、符号链接及其父级链接都会被拒绝。
  `download=1` 强制以附件、`text/plain` 下载，不会在 UI 源下执行 HTML。
- 服务仅监听回环地址，并检查 `Host`、`Origin` / `Sec-Fetch-Site`；不发送 CORS
  头。错误响应不包含堆栈、环境变量、配置值或原始提供方错误。

## 通过 SSH 安全转发

在运行服务的机器上保持服务只绑定 `127.0.0.1`。从自己的本地电脑建立通用 SSH
本地端口转发即可（把 `user@server` 换成你自己的 SSH 目标，不需要把任何密钥或
登录信息写进项目文件）：

```bash
ssh -N -L 7860:127.0.0.1:7860 user@server
```

然后在本地浏览器打开 `http://127.0.0.1:7860`。不要把服务改为绑定 `0.0.0.0`，
也不要在公网直接暴露端口。SSH 的认证方式、跳板机和账号由你的本机 SSH 配置决定；
本项目不提供、也不记录任何真实主机、账号或口令。

## 当前 kail 的使用方式

工作台由用户级 `nlp-workbench.service` 运行，监听 kail 上的 `127.0.0.1:7861`。在本机终端建立端口转发并保持连接。将 `kail` 替换为本机常用的 SSH 目标，并沿用该目标的端口设置。

```bash
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:17860:127.0.0.1:7861 kail
```

随后打开 [工作台](http://127.0.0.1:17860/) 或 [中期测试结果](http://127.0.0.1:17860/midtest)。

服务停止后，在 kail 运行以下命令恢复。

```bash
systemctl --user start nlp-workbench.service
```

私有配置已准备，权限600且Git忽略。默认进入负责人的对话频道；Enter发送、Shift+Enter换行；提交后团队自动推进。新会话默认在无网络、工作区只读的 Docker 中执行常规 Python 测试，临时文件可写入 /tmp。课程要求保留阻塞性澄清和关键操作许可，处理后页面自动继续。已有会话的审批设置保留。默认预算为全团队 64 次，可在团队详情提高到最多 512 次。提高后仍从累计用量继续，有保留的待处理工作时页面会自动恢复。网页使用独立会话目录，不自动载入原中期测试组；“本批结束”“已交付”和人工验收分开。

[验收和截图](evidence/chat_ui_acceptance.md)。

## 在工作台推送团队产物

在新建团队窗口勾选 **Enable runtime Git for this team**。在 kail，目标是 [handsomeboy233/5202nlp](https://github.com/handsomeboy233/5202nlp)。每个启用 Git 的新会话使用自己的 `workbench/<会话 ID>` 分支。可以在团队详情查看完整分支名。

在任务中说明需要提交哪些文件。持有文件的角色创建本地快照后会申请推送。在该角色私聊核对目标仓库、分支、完整提交号、文件，以及本次会从分支移除的路径，再选择批准或拒绝。每次发布的文件列表构成该分支的新版本。只有成功发布的提交进入下一次发布的历史。项目代码的开发主线是 `main`。

部署时，`nlp-chat --allow-live` 使用 `--git-remote-url` 指定仓库，使用 `--git-token-file` 读取宿主私有 JSON 文件中的 `NLP_GITHUB_TOKEN`。初始设置默认关闭 Git，历史团队继续使用创建时的设置。
