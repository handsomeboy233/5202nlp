# 私有经验记忆的小型对照

2026-11-17，DeepSeek `deepseek-flash`，6次请求、1810已报告token（prompt1684/completion126）、unknown0，耗时5.254秒。此探针不属于六任务应用统计，合计不得重复计数。

| 合成新题 | 无记忆 | 有记忆 |
| --- | ---: | ---: |
| 无日期页面关联另一份材料的发布日期 | 1/1 | 1/1 |
| 只有Updated，无Published | 1/1 | 1/1 |
| Published与Accessed不同 | 1/1 | 1/1 |
| 总计 | 3/3 | 3/3 |

**观察增量0/3；没有观察到记忆收益。** 任务提示本身清楚定义了日期口径，存在天花板效应；样本仅3题、单次采样、未控制随机种子，不作显著性或整体能力推断，不据此新增调用。

真实演化链为新闻Task1 reporter提议日期来源经验，经协调者核对已验收任务后validated，随后在真实Task2正常私有context中检索出现。探针只读取该reporter的原始角色prompt和其私有已验证lesson，使用全新虚构来源及不同日期；不导入历史对话、另一角色记忆或测试答案。每题两次独立请求，条件次序交替；同一模型、同一基础prompt和题目，有记忆条件仅追加检索到的lesson。lesson包含旧任务的事实示例，不是这三题答案。

评分要求严格JSON的两个键及值精确匹配；非法JSON、工具调用或API失败均计0，不丢弃、不自动重试。6次均返回合法正确JSON；原始响应留在忽略的runs目录，公开记录仅含[结果与用量](memory_probe_summary.json)、lessonID/哈希和[探针源码](../../experiments/memory_date_probe.py)。协调者在运行前后比较真实session及reporter记忆文件SHA256，二者均未改变。

复现需要本地原会话、已验证reporter记忆和私有环境DEEPSEEK_API_KEY；默认dryrun不读key、不建provider或联网：

```bash
uv run python experiments/memory_date_probe.py --self-check
uv run python experiments/memory_date_probe.py --session runs/midtest-live/newsroom-session --output runs/memory-date-probe-new
# 明确同意最多6次live请求时，在上一行追加 --allow-live
```

这项诊断验证了受控比较可执行，并得到了未观察到收益的结果；它不能替代冻结版本上的课程final unseen测试，也不能证明系统已经满足“提升未来任务表现”的效果目标。
