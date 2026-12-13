# Go8Team 的开发记录

[项目仓库](https://github.com/handsomeboy233/5202nlp) · [原四张截图对应的提交](https://github.com/handsomeboy233/5202nlp/commit/c191f2f72a6b8a5d93c12db6ca5e6b05544ad79a) · [完整增量记录](https://github.com/handsomeboy233/5202nlp/compare/c191f2f72a6b8a5d93c12db6ca5e6b05544ad79a...main)

Go8Team 按单人项目记录贡献。六张终端截图覆盖截至 [dde2aac0](https://github.com/handsomeboy233/5202nlp/commit/dde2aac00d213fbb52c2f141840e55f960e7235a) 的 103 条提交，跨 9 个日期。最后收录截图本身的提交在截屏之后产生。所有日期按香港时间记录。

## 12 月 14 日补充记录

新增 23 条提交涵盖经验检索、评测证据、课堂实测、双人审稿、用量控制和记忆对照。以下两张截图按从早到晚的顺序展示。拍摄时本地 main 与远端跟踪分支指向同一版本。新增改动使用了 AI 编程辅助，评测中的模型和具体限制见[性能报告](performance_report.md)。

### 第 81 至 92 条提交

![经验检索、会话状态、评测器与课堂首次复跑](git-history/supplement-81-92.png)

### 第 93 至 103 条提交

![稿件复核、记忆对照、字数检查与实测报告](git-history/supplement-93-103.png)

可用以下命令复核新增记录。

```sh
git --no-pager log --reverse --date=short --format='%h %ad %an %s' c191f2f..dde2aac
```

## 12 月 13 日原始记录

以下四张截图拍摄于 2026 年 12 月 13 日，来自本地终端。截图时 `main` 与 `origin/main` 均指向 `c191f2f7`。当时主线共有 80 条提交，Git 作者均为 `YuesaQie`，分布在 8 个日期。每条记录从左到右为提交短哈希、作者日期、Git 作者和提交标题。截图按由新到旧的顺序排列，每张 20 条。

- 11 月 15 日至 26 日的 40 条提交覆盖平台原型、协作与隔离、六项中期交付、工作台、验收记录和报告。
- 12 月 13 日截至截图的 40 条提交使用了 AI 编程辅助，涵盖状态恢复、审批、评测、模型配置、测试和文档。后续的经验记录校验、工具失败后的检索、文件写入保护及本页本身可从上方变更链接核对。
- Git 作者字段只能说明仓库记录的归属。运行时的多个 Agent 是程序角色。开发诊断所用模型及课程限制见[性能报告](performance_report.md#模型使用记录)。

有仓库读取权限的评阅人可在完整克隆中复核截图对应的固定版本。私有仓库需要另行授予评阅权限。

```sh
rev=c191f2f72a6b8a5d93c12db6ca5e6b05544ad79a
git rev-list --count "$rev"
git --no-pager log --date=short --format='%h %ad %an %s' "$rev"
```

### 原截图第 1 至 20 条

![网关、评测、历史资料和记忆检索的变更](git-history/main-1-20.png)

### 原截图第 21 至 40 条

![会话、安全写入、预约测试及恢复机制的变更](git-history/main-21-40.png)

### 原截图第 41 至 60 条

![中期交付记录、工作台及课堂展示材料的变更](git-history/main-41-60.png)

### 原截图第 61 至 80 条

![各场景的开发和验收、平台原型及初始提交](git-history/main-61-80.png)
