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

### 验证

```text
uv run ruff format .     # 14 files left unchanged（最终复跑）
uv run ruff check .      # All checks passed!
uv run pytest -q         # 51 passed
uv run nlp-agents --provider demo --task 'hello LangGraph world' --workspace runs/demo-check --agent-id default
uv run nlp-agents --provider file-demo --workspace runs/file-demo-check --agent-id demo
```

两个 demo 均返回 `status: ok`；`demo` 的 `word_count` 为 3、`model_calls` 为 2，`file-demo` 的 `verified` 为 true 且 `model_calls` 为 0。测试全部使用 `tmp_path`，未使用 API key，未访问外部模型 API。

### 尚未完成

多 Agent 动态路由与委派、私聊/群聊、HITL 持久化恢复、独立 Docker 容器隔离、个人记忆、搜索/代码/Git 工具、批量评测及课程其余交付物仍未实现。真实 DeepSeek 工具调用需课程凭据后单独验证；当前工作区边界不能替代课程要求的容器隔离。

每名组员应持续提交自己实际负责的代码，并保存阶段验收记录。不要将资料、凭据或本地运行缓存提交到代码仓库。
