# NLP Agent Platform

ARIN5202 / MAIE5221 课程项目。当前为第二阶段：在已有 LangGraph 模型/工具循环上，加入**按 Agent 隔离的文本工作区文件工具**。仍保留第一阶段的离线 `demo`。

## 启动

需要 Python 3.12+ 和 uv。在仓库根目录执行：

```bash
uv sync --locked
uv run nlp-agents --provider demo --task 'hello LangGraph world'
uv run nlp-agents --provider file-demo --workspace runs --agent-id course-demo
uv run pytest
uv run ruff check .
```

`demo` 是明确标记的离线测试替身，不调用大模型。它调用真实的 `count_words` 工具，再经 LangGraph 将工具结果回传，预期 `word_count` 为 3、`model_calls` 为 2。

`file-demo` 也是确定性离线演示，不调用模型。它通过工具注册表依次执行 write -> read -> update -> read -> delete，再读取已删除文件并列出目录，以实际结果生成 `checks` 和 `verified`。这不是 AI 自主完成任务，只验证工具层与工作区边界。

默认工作区根目录为被 `.gitignore` 忽略的 `runs/`，默认 Agent ID 为 `default`。可用 `--workspace` 和 `--agent-id` 指定实际目录。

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

每个 Agent 的根目录是 `<workspace>/<agent-id>`。实现会拒绝：

- 绝对路径、`..` 穿越、反斜杠路径及空路径段；
- 通过文件或中间目录符号链接逃逸出该 Agent 根目录；
- 非法 Agent ID；
- `.md` / `.txt` 之外的后缀；
- 超过 64 KiB（UTF-8 字节）的文件或写入内容；
- 非法 UTF-8 文本。

文件工具不能读取任意宿主文件，也不提供 shell、Python 或代码执行。模型调用预算默认 6 次，单轮工具调用预算默认 8 次，均可通过 `build_graph(..., max_model_calls=..., max_tool_calls=...)` 配置。未知工具、损坏的 JSON、参数 schema 错误、缺失文件和工作区拒绝都会作为结构化工具观察返回，而不是让图崩溃。

**边界说明：这是当前进程内的文件系统路径约束，不是 Docker、容器或操作系统级安全沙箱。** 它不隔离进程、网络、系统权限或恶意代码；能修改本仓库文件的同权限进程不受此边界限制。课程要求的独立 Docker 沙箱仍未实现，不能把这里的工作区称为安全沙箱。

## DeepSeek

依据课程账户可用的模型设置环境变量，不要提交密钥：

```bash
export DEEPSEEK_API_KEY='你的密钥'
export DEEPSEEK_MODEL='账户可用的模型名称'
uv run nlp-agents --provider deepseek --task 'Count the words in: hello world'
```

程序不自动读取 `.env`；`.env.example` 仅是变量模板。DeepSeek 适配器直接调用官方 HTTPS API，无其他模型服务回退。当前只保留 DeepSeek 适配器；未实现 HKGAI、OpenAI 或 Anthropic 接口。真实 API 调用尚待有课程凭据后验证。传输失败、HTTP 错误或响应结构异常会转换为 `ProviderError`，CLI 返回退出码 2，不输出密钥或响应正文。

## CLI 输出与退出码

成功时输出 JSON（含 `status`、`provider`、`agent_id`、`elapsed_seconds` 等）。校验、工作区或预算失败返回 1；模型 provider 传输失败返回 2；参数用法错误由 argparse 返回 2。失败信息以 JSON 写到 stderr，包含 `error`、`error_type` 和耗时。

## 已实现与待完成

- 已实现：真实 LangGraph 模型/工具循环；六种工具及 JSON schema/运行时校验；每 Agent 文件工作区与路径/符号链接边界检查；离线 `demo` 与 `file-demo`；结构化工具错误；模型与工具调用预算；CLI JSON 输出和失败退出码；pytest 边界与回归测试。
- 待实现：多 Agent 动态路由与委派、私聊/群聊、HITL 持久化恢复、独立 Docker 容器隔离、个人记忆、搜索/代码/Git 工具、批量评测，以及课程要求中的其他交付物。
- 真实 DeepSeek 工具调用仍需课程凭据后单独验证；离线 demo 通过不代表多智能体项目完成。

当前输出耗时是框架运行时间，不是最终课程评测结果。

## 结构

- `src/nlp_agents/graph.py`：LangGraph 状态图、模型/工具循环与预算。
- `src/nlp_agents/tools.py`：工具注册表、schema、运行时校验和结构化观察。
- `src/nlp_agents/workspace.py`：按 Agent 隔离的文本工作区及边界检查。
- `src/nlp_agents/file_demo.py`：确定性离线文件工具演示。
- `src/nlp_agents/providers.py`：离线替身、DeepSeek HTTP 适配及 provider 错误。
- `src/nlp_agents/cli.py`：命令行入口、JSON 输出与退出码。
- `tests/`：工作区边界、CRUD、工具校验、图工具回传、预算、CLI 与 provider 错误测试。
- `docs/progress.md`：阶段记录与下一步。

参考官方文档：[LangGraph Quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart)、[DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)。框架依赖版本由 uv.lock 固定。
