# Go8Team 的开发记录

[项目仓库](https://github.com/handsomeboy233/5202nlp) · [截图对应的提交](https://github.com/handsomeboy233/5202nlp/commit/c191f2f72a6b8a5d93c12db6ca5e6b05544ad79a) · [此后合入 main 的改动](https://github.com/handsomeboy233/5202nlp/compare/c191f2f72a6b8a5d93c12db6ca5e6b05544ad79a...main)

Go8Team 按单人项目记录贡献。以下截图拍摄于 2026 年 12 月 13 日，来自本地终端。截图时 `main` 与 `origin/main` 均指向 `c191f2f7`。当时主线共有 80 条提交，Git 作者均为 `YuesaQie`，分布在 8 个日期。每条记录从左到右为提交短哈希、作者日期、Git 作者和提交标题。截图按由新到旧的顺序排列，每张 20 条。

- 11 月 15 日至 26 日的 40 条提交覆盖平台原型、协作与隔离、六项中期交付、工作台、验收记录和报告。
- 12 月 13 日截至截图的 40 条提交使用了 AI 编程辅助，涵盖状态恢复、审批、评测、模型配置、测试和文档。后续的经验记录校验、工具失败后的检索、文件写入保护及本页本身可从上方变更链接核对。
- Git 作者字段只能说明仓库记录的归属。运行时的多个 Agent 是程序角色。开发诊断所用模型及课程限制见[性能报告](performance_report.md#模型使用记录)。

有仓库读取权限的评阅人可在完整克隆中复核截图对应的固定版本。私有仓库需要另行授予评阅权限。

```sh
rev=c191f2f72a6b8a5d93c12db6ca5e6b05544ad79a
git rev-list --count "$rev"
git --no-pager log --date=short --format='%h %ad %an %s' "$rev"
```

## 第 1 至 20 条

![网关、评测、历史资料和记忆检索的变更](git-history/main-1-20.png)

## 第 21 至 40 条

![会话、安全写入、预约测试及恢复机制的变更](git-history/main-21-40.png)

## 第 41 至 60 条

![中期交付记录、工作台及课堂展示材料的变更](git-history/main-41-60.png)

## 第 61 至 80 条

![各场景的开发和验收、平台原型及初始提交](git-history/main-61-80.png)
