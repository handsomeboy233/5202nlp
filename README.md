# NLP Agent Platform

ARIN5202 / MAIE5221 课程项目。当前为第三阶段：在 LangGraph 模型/工具循环、按 Agent 隔离的文本工作区之上，加入**脱敏回放 Provider、per-provider 调用预算、显式 live 开关、可配置的学校 API 传输适配器及 HKGAI bearer 鉴权**。默认仍是完全离线。

## 启动

需要 Python 3.12+ 和 uv。在仓库根目录执行：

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

`demo` 是明确标记的离线测试替身，不调用大模型。它调用真实的 `count_words` 工具，再经 LangGraph 将工具结果回传，预期 `word_count` 为 3、`model_calls` 为 2。

`file-demo` 也是确定性离线演示，不调用模型。它通过工具注册表依次执行 write -> read -> update -> read -> delete，再读取已删除文件并列出目录，以实际结果生成 `checks` 和 `verified`。这不是 AI 自主完成任务，只验证工具层与工作区边界。

`replay` 读取 JSON 测试夹具，按顺序精确匹配请求并返回固定 assistant 响应，不发起任何网络请求。仓库内的合成夹具覆盖一次 `write_text` 文件工具调用及其工具结果后的最终响应；它只是测试数据，不是真实模型运行记录。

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

每次 `respond(messages, tools)` 都会用 canonical JSON 同时比较 `messages` 和 `tools`，并拒绝顺序不匹配、响应耗尽、非法顶层结构、非 assistant 响应或损坏的 tool call 结构。夹具只保存测试输入/输出，不保存密钥或个人凭据。

## 文件工具与边界

工具注册表包含：

| 工具 | 参数 | 行为 |
| --- | --- | --- |
| `count_words` | `text` | 统计空白分隔词数 |
| `read_text` | `path` | 读取工作区内的 `.md` / `.txt` |
| `write_text` | `path`, `content` | 创建或覆盖 `.md` / `.txt` |
| `update_text` | `path`, `content` | 仅替换已存在文件的完整内容，不会静默创建 |
| `delete_file` | `path` | 删除已存在文件 |
| `list_files` | 无 | 递归列出工作区内的 `.md` / `.txt` |

每个 Agent 的根目录是 `<workspace>/<agent-id>`。实现会拒绝绝对路径、`..` 穿越、反斜杠路径、符号链接逃逸、非法 Agent ID、非文本后缀、超过 64 KiB 的文件和非法 UTF-8 文本。

文件工具不能读取任意宿主文件，也不提供 shell、Python 或代码执行。**边界说明：这是当前进程内的文件系统路径约束，不是 Docker、容器或操作系统级安全沙箱。** 它不隔离进程、网络、系统权限或恶意代码。课程要求的独立 Docker 沙箱仍未实现。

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

- `SCHOOL_AUTH_MODE=api-key`（默认）：只发送 `api-key: <key>`，兼容 HKUST GenAI 网关；
- `SCHOOL_AUTH_MODE=bearer`：只发送 `Authorization: Bearer <key>`，用于 HKGAI。

Canvas API Information 已给出 HKGAI base URL `https://api1.hkgai.net`、chat endpoint `/v1/chat/completions` 和模型 `t2_hkgai-v3_fp8_1m_e7`。以下示例把密钥留空，运行时从本地环境提供；程序不自动读取 `.env` 或私人凭据文件，也没有默认或回退模型：

```bash
export SCHOOL_API_BASE_URL='https://api1.hkgai.net/v1'
export SCHOOL_MODEL='t2_hkgai-v3_fp8_1m_e7'
export SCHOOL_AUTH_MODE='bearer'
export SCHOOL_API_KEY=''
uv run nlp-agents --provider school --allow-live \
  --max-model-calls 1 --max-output-tokens 8 --task 'hello'
```

HKUST GenAI 网关仍兼容：设置 `SCHOOL_API_BASE_URL='https://hkust.azure-api.net/hkust-genai/v1'` 和 `SCHOOL_AUTH_MODE='api-key'`，模型必须显式配置。

适配器只接受 HTTPS base URL，拒绝 URL 中的凭据、查询串和 fragment，不跟随重定向；`SCHOOL_TOKEN_PARAMETER` 只允许 `max_tokens`（默认）或 `max_completion_tokens`，payload 不含 DeepSeek 的 `thinking` 字段。非法 `SCHOOL_AUTH_MODE` 会在发起请求前失败。

课程接入验证进度：课程协调者已用 Bearer 和 `max_tokens=8` 对 `/v1/chat/completions` 完成一次最小请求，HTTP 200、返回 `choices`，usage 为 prompt=87 / completion=8 / total=95；真实密钥未写入仓库或本文档。工具调用（tool calling）尚未验证，HKGAI 配额未知。HKUST 每月 HKD 8 的规则属于独立服务，不能当作 HKGAI 配额。

程序不自动读取 `.env`；`.env.example` 仅是变量占位模板。不要提交密钥或本地凭据文件。

## CLI 输出与退出码

成功时输出 JSON，包含 `status`、`provider`、`mode`（`offline` / `live`）、`offline`、`agent_id`、`elapsed_seconds`、`model_calls`、`provider_requests`、`usage` 等字段。`demo`、`file-demo`、`replay` 明确标记为离线。

校验、工作区或图预算失败返回 1；Provider 传输失败、回放不匹配/耗尽或 Provider 调用预算耗尽返回 2；参数用法错误由 argparse 返回 2。失败信息以 JSON 写到 stderr，错误文本不包含响应正文、密钥、请求头或 URL query。

## 已实现与待完成

- 已实现：真实 LangGraph 模型/工具循环；六种工具及 schema/运行时校验；每 Agent 文件工作区边界；离线 `demo`、`file-demo` 和精确匹配 `replay`；per-provider 调用/输出/超时预算；失败尝试计数和 usage 汇总；`--allow-live` 显式开关；DeepSeek 与通用学校传输适配器；`api-key` / `bearer` 二选一鉴权；CLI JSON 输出和失败退出码；对应离线及 mocked HTTP 测试。
- 待实现：多 Agent 动态路由与委派、私聊/群聊、HITL 持久化恢复、独立 Docker 容器隔离、个人记忆、搜索/代码/Git 工具、批量评测及课程其余交付物。
- HKGAI 已完成一次最小连通请求，但工具调用尚未测试且配额未知；DeepSeek 真实工具调用仍需单独验证。离线 fixture 通过不代表模型能力或课程正式评测成绩。

## 结构

- `src/nlp_agents/graph.py`：LangGraph 状态图、模型/工具循环与预算收敛。
- `src/nlp_agents/tools.py`：工具注册表、schema、运行时校验和结构化观察。
- `src/nlp_agents/workspace.py`：按 Agent 隔离的文本工作区及边界检查。
- `src/nlp_agents/file_demo.py`：确定性离线文件工具演示。
- `src/nlp_agents/providers.py`：demo、replay、DeepSeek、学校传输、CallBudget 和 usage 统计。
- `src/nlp_agents/cli.py`：命令行入口、live 开关、限制参数、JSON 输出与退出码。
- `tests/fixtures/replay/file_tools.json`：覆盖文件工具调用的合成回放夹具。
- `tests/`：工作区边界、CRUD、工具校验、图工具回传、预算、回放、mocked HTTP 和 CLI 测试。
- `docs/progress.md`：阶段记录、证据边界与下一步。

参考官方文档：[LangGraph Quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart)、[DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)。框架依赖版本由 uv.lock 固定。
