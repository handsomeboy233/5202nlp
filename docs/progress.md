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

多 Agent 动态路由与委派、私聊/群聊、HITL 持久化恢复、独立 Docker 容器隔离、个人记忆、搜索/代码/Git 工具、批量评测及课程其余交付物仍未实现。HKGAI 已完成一次最小连通请求，但工具调用尚未测试且配额未知；DeepSeek 真实工具调用仍需单独验证。当前工作区边界不能替代课程要求的容器隔离。

每名组员应持续提交自己实际负责的代码，并保存阶段验收记录。不要将资料、凭据或本地运行缓存提交到代码仓库。

## 独立验收：HKGAI 真实工具回传

2026-11-15：独立复跑 ruff 与 pytest，77 项测试通过。HKGAI 使用课程模型与 Bearer 鉴权，最多两次请求、每次 max_tokens=256，不自动重试。模型实际发出一次 count_words 调用，输入 hello world，本地真实工具返回 word_count=2，回传后收到最终 assistant 内容。服务返回两次合计 prompt_tokens=1635、completion_tokens=94、total_tokens=1729，unknown_calls=0。此前独立最小连通请求消耗 95 tokens；本次已知真实验证合计 1824 tokens。上述计量为 API 返回的 token 数，不推导价格或余额。没有执行批量评测，HKGAI 配额仍未知。
