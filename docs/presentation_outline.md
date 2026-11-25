> **11 月 25 日更新**　课堂展示按 5 分钟执行。请使用[最新逐页框架](presentation/Go8Team-Slide-Framework.md)、[英文讲稿](presentation/Go8Team-5min-Script.md)和[核心数据](presentation/Go8Team-Core-Data.md)。下方保留早期内部排练草案。

# 展示提纲：四角色运行时与六任务集成验收

建议 10–12 分钟，纯 Markdown，不新增 HTML/PPT/前端。演示只读本地文件与已保存 session，不发起 live 模型、网络、GitHub 或提交操作。

## 1. 开场（约 1 分钟）

- 一句话：平台把外部 3 个场景 × 2 个任务载入四角色持久化运行时，六个任务均获辅助集成验收（6/6）。
- 先声明口径：这是本地 harness 的人工 verdict，不是官方成绩、盲测或自主能力证明；协调者做过实质性技术/编辑审读，dsh 做过修复。
- 运行间/运行内有代码与配置变更，已有小规模冻结新任务复验，但没有最终 unseen 数据集重跑。

## 2. 设计与关键机制（约 1.5 分钟）

- 外部场景只读加载；同一场景两个任务共用 session，四个角色各有 prompt、历史、workspace 和 Docker 沙箱。
- 模型动态委派，队列/active task/pending human 持久化；重启可恢复，不重放已执行写入。
- 顶层 `finish_task` 只是交付，显式 `accept-task` 才产生 accepted；预算、artifact ACL/hash、私有记忆、网页研究、Git 和 HTML gate 都是通用机制，不硬编码任务路线。

## 3. 六任务结果（约 1 分钟）

- 6/6 ACCEPTED；逐任务 wall、human wait、组请求/组 token 见 [性能报告](performance_report.md)。
- 应用请求 186 次（其中 1 次用量未知），已知 2,443,884 token；HKGAI 软件 55 次/724573、新闻 67 次/717366，DeepSeek 基金 64 次/1001945。
- 模型为 HKGAI `t2_hkgai-v3_fp8_1m_e7` 与 DeepSeek `deepseek-flash`；基金第 25 次有一次显式 `deepseek-v4-pro` 探测。不做跨模型质量比较，不报账单金额。

## 4. 时间与 API 预算（约 1 分钟）

- 展示时间预算：开场 1 分钟，设计 1.5 分钟，结果 1 分钟，预算 1 分钟，演示 2.5 分钟，失败与证据 2 分钟，限制 1 分钟。
- API 预算：186/187 请求、2.44M 已知 token、1 次未知；unknown 未补零。wall 含隔夜/集成/人工协助，active step time 不是 per-task 纯模型耗时。
- 默认 227 passed、7 skipped；实际 Docker 另跑 7 passed（7.40 秒）。12/12 是自动交付代理，不是子任务质量。

## 5. 演示顺序（约 2.5 分钟）

1. 打开 [midtest-final.md](evidence/midtest_report.md) 的结果表，指出 6/6、逐任务时间与组级 usage。
2. 预约 CLI：在演示临时目录复制软件源码后 `python3 meeting_room_booking.py init --seed`、正常预约、重叠被拒、相邻可约、取消后时段释放。
3. 面板：`python3 dashboard.py --serve`，本地打开后切换日期、查看取消率，实际取消一条记录再刷新。
4. 新闻：打开校园 AI 文章、两份渠道稿和检测器核查稿，说明来源核对与“需要限定”的结论，不做外发。
5. 基金：打开模拟方案与 [slides.html](../deliverables/fund/semiconductor-outlook/slides.html)，本地浏览器演示 10 页、左右键、边界；全程无外部资源。
6. 收尾：展示 `nlp-evaluate` 报告与 [本地 git log 证据](evidence/git-history.txt)，说明截图是纯文本 `git log`，不是 GitHub UI。

演示中不运行 live 模型、不读取 `.env`/密钥、不访问网络或 GitHub，避免把演示变成新的未记录运行。

## 6. 失败与修复（约 1 分钟）

- 软件 T2 初版 CSS 花括号在真实渲染中失败，驳回后修复并 9/9 通过；T1 初版 init/日期/并发缺陷修复后 9/9。
- 基金 T1 拒绝 100 倍金额、漏计本金和 FX 错误；第 12 次 HTTP400、1 次 unknown，第 13 次显式 retry 恢复。
- 基金 T2 第 40 次触及 3072 输出上限，显式 retry 到 4096 后恢复；新闻 T2 修正检测范围与统计单位。
- 归档报告记录生成时HEAD和实际evaluator源码哈希；六任务来自迭代运行，不说成冻结版本盲测。

## 7. 贡献与 Git 证据（约 1 分钟）

- Git服务已把冻结 `57b29353` 真正推送至隔离分支 `runtime-git-check-20261117`，远程哈希核验一致；这是协调者批准helper的传输验收，不是Agent自主live演示。见[证据](evidence/git_transport_check.md)。
- 仓库同步是单独的聊天连接器步骤。用户确认一人完成，展示该GitHub身份的真实提交范围；四个Agent不是四个人类组员。
- 截图证据是 [git-history.png](evidence/git-history.png) 与 [git-history.txt](evidence/git-history.txt)，为本地 `git log` 纯文本渲染，不是 GitHub 界面。

## 8. 新任务复验与限制（约 1 分钟）

- 没有官方/盲测/最终 unseen 运行，没有提交；最新 Canvas 公告缺鉴权，范围依据 2026-11-16 资料包。
- 记忆只观察到 Task 1 经验在真实 Task 2 被检索；合成新题对照已完成：有/无记忆均3/3，6次DeepSeek调用、1810token，未观察到收益，见[对照报告](evidence/memory_probe.md)。
- 诚实展示[冻结复验失败](evidence/frozen_rehearsal.md)：两组Task1因子Agent文本返回未恢复父级而停住，Task2未运行，0/4。调度修复后新验证单列：草稿已生成，但14次预算耗尽，0/2；不能删掉失败或当成live修复分支已通过。
- 展示软件Docker18项/组与HTML导航复演记录：[展示复演](evidence/demo_rehearsal.md)。
- 子任务质量不可用；没有跨模型质量或费用结论。结论是 harness、隔离和交付管线可用，不是正式成绩。
