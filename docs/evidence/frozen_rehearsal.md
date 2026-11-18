# 冻结版本的新任务复验

2026-11-18，冻结代码24a3b0d95b05fbb43d8cce1b5feaa8c9816e70ae。协调者先编写一个虚构社团新闻场景及6项验收条件，再运行两组同题、同角色prompt、同模型DeepSeek Flash、同预算的TeamRuntime；只有with组reporter导入原新闻任务中经验证的私有来源日期经验。输入、代码、角色prompt、经验均已记哈希；没有修改课程原始任务。不是官方测试集、盲测或统计实验。

| 条件 | Task1 | Task2 | 调用 | 已报告token |
| --- | --- | --- | ---: | ---: |
| 无记忆 | STALLED，未交付 | NOT_RUN | 3 | 11702 |
| 有reporter记忆 | STALLED，未交付 | NOT_RUN | 5 | 21902 |

两组Task1均无指定chief_editor/bulletin.md；子reporter提供了普通文本草稿，但未调用finish_task，运行时清空active_item后没有恢复父Agent，队列空、无HITL，根任务仍running。后续任务因此未启动，没有纠错提示、重试或加预算。共8次调用/33604已报告token、unknown0；未用完28次的上限。

按预定四个任务实例分母，accepted为0/4；这不等于四个独立题目都已运行。源文本质量没有最终文件可验，不能用草稿存在替代交付。运行时正确拒绝对未交付任务写accept/reject，故保留原运行态及unreviewed，STALLED是外部复验诊断，并未伪造平台verdict。

记忆检索配置确实区分两组，且两组reporter均实际获得回合；但同一调度缺陷阻断结果，无法据此评估记忆质量收益。此前三道日期探针有/无均3/3的结果仍单独保留，不能宣称提升已获证明。

[准备计划与源码哈希](frozen_rehearsal_plan.json)、[预先固定的验收条件](frozen_rehearsal_rubric.json)、[失败结果](frozen_rehearsal_results.json)、[合成任务与准备工具](../../experiments/frozen_rehearsal/README.md)。原始私聊/模型回复和完整私有导出留在忽略目录，公开记录不含密钥/经验正文。原中期六任务6/6仍是人工协助后的成果验收，不能由此推导新任务稳定性。

## 调度修复与独立恢复检查

新增子任务普通文本私下返回父级的路径，事件为subtask_returned，不伪造finish_task、不标根任务交付/验收；父级只排队一次。原失败组三条实际模型回复经修复版离线响应回放，父级恢复排队，重启仍只有一个continuation；这不是请求精确匹配回放或新live成功。见[回放记录](text_return_replay.json)。审查中恢复了被误并入新测试的旧legacy独立用例，最终默认227passed/7skipped，未删原用例以换通过数。

另开全新无记忆工程恢复会话，同题、14次硬上限。协调者回答两次重复的题设确认，拒绝了一次题设禁止的Python执行审批（未执行），继续在上限内跑；这些介入明确披露，不属于原无提示成对测量。最终chief_editor写出草稿，但尚未finish_task即达到14次，Task1 BUDGET_EXHAUSTED、Task2 NOT_RUN，0/2验收。草稿还添加了F2未明确说明的“If the room fills”条件，未补写或替模型修稿。

此新live会话使用显式子任务finish路径，没有触发新增subtask_returned分支；不能把它说成修复分支的live成功。[恢复结果](repair_rehearsal_results.json)保留调用/用量、源哈希、草稿哈希、角色回合及实际人工介入。

本轮live共22次/98515已报告token（冻结8次/33604；恢复14次/64911），unknown0。未用完28次总上限，不追加预算重跑。dsh开发调用不含在此应用统计。结果表明调用效率和新任务稳定性仍是缺口，记忆收益仍未获证明；原六任务的辅助成果验收不改写。
