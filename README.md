# NLP Agent Platform

ARIN5202 / MAIE5221 课程项目，第一阶段：搭建可复现的 LangGraph 基础框架。

## 启动

需要 Python 3.12+ 和 uv。在仓库根目录执行：

```bash
uv sync --locked
uv run nlp-agents --provider demo --task 'hello LangGraph world'
uv run pytest
uv run ruff check .
```

`demo` 是明确标记的离线测试替身，不调用大模型。它调用真实的 count_words 工具，再经 LangGraph 将工具结果回传，预期 word_count 为 3、model_calls 为 2。输出包含完整消息流和执行耗时。

## DeepSeek

依据课程账户可用的模型设置环境变量，不要提交密钥：

```bash
export DEEPSEEK_API_KEY='你的密钥'
export DEEPSEEK_MODEL='账户可用的模型名称'
uv run nlp-agents --provider deepseek --task 'Count the words in: hello world'
```

程序不自动读取 .env；.env.example 仅是变量模板。DeepSeek 适配器直接调用官方 HTTPS API，无其他模型服务回退。真实 API 调用尚待有课程凭据后验证。HKGAI 适配需要先核实课程 API Information 页面，不能假定其接口完全兼容。

## 当前范围

- 已实现：真实 LangGraph 状态图、模型/工具循环、工具参数检查、调用预算、CLI、离线演示及基础测试。
- 待实现：多 Agent 路由与委派、私聊/群聊、HITL 持久化恢复、独立 Docker 沙箱、个人经验、搜索/文件/代码/Git 工具及批量评测。

当前输出耗时是框架运行时间，不是最终课程评测结果；demo 通过也不代表多智能体项目已完成。

## 结构

- src/nlp_agents/graph.py：状态图与工具执行。
- src/nlp_agents/providers.py：离线替身、DeepSeek HTTP 适配。
- src/nlp_agents/cli.py：命令行入口。
- tests/：工具回传、预算限制及非法参数检查。
- docs/progress.md：阶段记录与下一步。

参考官方文档：[LangGraph Quickstart](https://docs.langchain.com/oss/python/langgraph/quickstart)、[DeepSeek Tool Calls](https://api-docs.deepseek.com/guides/tool_calls/)。框架依赖版本由 uv.lock 固定。
