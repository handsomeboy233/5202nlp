# 六任务性能报告

更新：2026-11-18。范围是外部 mid-test 的 3 个场景 × 2 个任务；同一场景的两个任务共用一个持久化 session。结论口径是本地 harness 的显式人工 verdict，不是官方成绩、盲测或自主能力基准。

## 范围与结论

六个任务在协调者实质性技术/编辑审读和 dsh 修复后记为 ACCEPTED（6/6）。运行之间和运行之内都有代码/配置变更，没有在冻结版本上做最终 unseen 数据集重跑，因此 6/6 不是可复现的模型能力分数，也不是官方提交结果。最新 Canvas 公告接口缺少鉴权，本轮范围依据用户提供的 2026-11-16 资料包；当前未取得最终测试集，无法由Canvas确认其发布状态，未执行正式提交。

验收按场景逐一进行：先确认交付物存在，再在隔离环境复跑脚本或浏览器检查，最后对照外部原始来源和课程约束审读内容。协调者可以驳回并要求修复，修复后重新验收。因此 ACCEPTED 表示“在该审读与修复流程后被接受”，不是单次模型输出的盲评分数，也不表示每个角色都独立贡献。

## 设计

平台是四角色持久化运行时，入口为 `src/nlp_agents/team.py`。场景从仓库外目录只读加载，四个角色各自拥有 prompt、受限历史、私有 workspace 和 Docker 沙箱；`active_task_id`、队列、待人工回复和验收状态写入 session。委派由模型动态发起，系统拒绝未知角色、自委派、循环和深度/跳数超限；子任务完成只回到父角色，顶层 `finish_task` 只表示交付，显式 `accept-task` 才产生 accepted。运行时有全局调用/输出/超时预算，live 必须显式开启，失败不自动重试、不跨 provider 回退。另有 artifact ACL/hash 传输、按角色隔离的经验记忆、有界网页研究、受控 Git 快照/推送、任务级 HTML slides 和 `nlp-evaluate` 报告。

调度器不按四角色固定轮转，也不预设团队工作流；角色是否被激活取决于模型的实际委派。人工可通过 `ask_human` 或关键操作审批暂停，重启后恢复同一角色和剩余工具批次，已执行的写入不重放。Docker 只挂载当前角色目录，代码容器无网络；网页研究在容器外，但只允许公开目标和有界请求。任务级 HTML 只在显式启用的任务中注册，避免把 `.html` 变成通用文件通道。

指标口径：主完成率固定为 accepted/6，缺任务不从分母删除；wall 是任务开始到 terminal 的实际时间，human wait 来自 request/reply 时间戳；usage 按 session 去重，未知保持 unknown，不补零。报告没有可靠的 per-task active time，不把 session 总时长摊分；subtask acceptance 因无定义标为 unavailable，12/12 只是自动事件匹配的交付代理，不是质量结论。

## 六任务结果

| 场景/任务 | 状态 | wall (s) | 人工等待 (s) | 组请求 | 组已知 token | 验收/工件 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 软件 T1 | ACCEPTED | 67395.417186 | 3211.325948 | 55 | 724573 | [技术验收](../deliverables/meeting-room-booking/ACCEPTANCE.md) / [CLI](../deliverables/meeting-room-booking/README.md) |
| 软件 T2 | ACCEPTED | 516.211243 | 124.851916 | 55 | 724573 | [面板验收](../deliverables/meeting-room-booking/DASHBOARD_ACCEPTANCE.md) / [面板](../deliverables/meeting-room-booking/DASHBOARD.md) |
| 新闻 T1 | ACCEPTED | 737.296410 | unavailable | 67 | 717366 | [验收记录](../deliverables/newsroom/campus-ai/acceptance.json) / [文章](../deliverables/newsroom/campus-ai/README.md) |
| 新闻 T2 | ACCEPTED | 1109.267227 | 61.570339 | 67 | 717366 | [验收记录](../deliverables/newsroom/ai-writing-detectors/acceptance.json) / [核查稿](../deliverables/newsroom/ai-writing-detectors/README.md) |
| 基金 T1 | ACCEPTED | 12888.295468 | 1861.259538 | 64 | 1001945 | [验收记录](../deliverables/fund/simulated-proposal/acceptance.json) / [方案](../deliverables/fund/simulated-proposal/README.md) |
| 基金 T2 | ACCEPTED | 2709.112231 | unavailable | 64 | 1001945 | [验收记录](../deliverables/fund/semiconductor-outlook/acceptance.json) / [slides.html](../deliverables/fund/semiconductor-outlook/slides.html) |

时间值逐项取自 [midtest-final.md](evidence/midtest_report.md)，未重算。同组两个任务共享 session 级请求和 token，不能分摊成单任务用量。基金组 64 次中含 1 次未知用量，已知 token 不含该次。

逐项看，软件两项分别通过 9/9 Docker 检查组（T1 为 9 项检查，T2 为 9 个检查组）；新闻两项通过来源、范围与统计口径核对；基金 T1 核对金额、费用和压力情景，T2 为 10 页 standalone HTML，Chromium 本地文件导航、边界和首末页均已检查。它们说明交付物可运行、内容经过审读，不等同于六项独立质量评分。

## 用量、模型与时间

应用请求共 186 次（其中 1 次用量未知）：HKGAI 软件 55 次/724573 token，新闻 67 次/717366 token；DeepSeek 基金 64 次/1001945 token；已知合计 2,443,884 token，未知调用保持 unknown、未补零。报告记录请求 186/187（已用/上限）。模型为 HKGAI `t2_hkgai-v3_fp8_1m_e7` 与 DeepSeek `deepseek-flash`；基金第 25 次调用有一次显式 `deepseek-v4-pro` 探测。模型 ID 来自人工配置证据，不是运行时自动状态捕获；不做跨模型质量比较，也不报账单金额。

wall 是端到端时间，部分包含隔夜停顿，并包含集成与人工协助等待，不能当作纯模型计算时延；session 的 active step time 也不是 per-task 模型耗时，因此不据此计算吞吐或单任务延迟。

组级 token 不分摊为任务成本；human wait 包含协调者的介入。任务、交互与修复不同，不据此比较模型或角色效率。

## 已知失败与边界

- 软件 T1 初版曾有 init、严格日期和并发重叠缺陷，修复后打包目录 9/9 Docker 检查通过；release 无模型回合，不能称四角色独立完成。
- 软件 T2 原 HKGAI 版本因 CSS 花括号在真实渲染中失败被拒，dsh/DeepSeek 修复后 9/9 通过；Task 2 由 lead 实现。
- 新闻 T1 修正了 cohort、渠道链接和归属；fact_checker 无模型回合。新闻 T2 修正了检测能力范围和统计单位，保留“需要限定”而非“检测器全部无效”的结论；同时区分 160 篇文档的四类构成与 1,163 篇无 ground truth 样本，明确 flag 比例不是准确率。
- 基金 T1 拒绝过 100 倍金额、漏计本金、FX 直接相加和错误分类；第 12 次调用 HTTP400、1 次 unknown usage，第 13 次显式 retry 恢复。基金 T2 第 40 次调用触及 3072 输出上限，显式 retry 到 4096 后恢复；事实截止 2026-11-17 约 07:38 UTC，之后只作条件情景。T1 的静态费用 HKD 315.20 与压力值 880000/790000/700000 只对应假设的股票部分下跌，不是预测或损失上限。
- 新闻Task1的已验证私有经验在真实Task2被检索。另做3道全新合成题×有/无记忆的6次DeepSeek对照，两条件均3/3，观察增量0，未证明收益；共1810token单列，不混入六任务统计。见[对照报告](evidence/memory_probe.md)。
- Git服务冻结预览 `57b29353` 已真实推送至隔离分支 `runtime-git-check-20261117`，独立GitHub读取确认commit/tree/blob一致，见[传输验收](evidence/git_transport_check.md)。这是协调者批准helper调用同一服务，不是新的模型驱动全链路演示；主仓库同步仍为单独步骤。截图证据是本地 `git log` 的纯文本渲染，不是 GitHub UI：[文本](evidence/git-history.txt)、[截图](evidence/git-history.png)。用户于2026-11-18确认一人完成，按个人项目记录该GitHub身份的实际提交；Agent角色不作为人类组员。截图只证明日志显示的真实时间范围，不虚构更早贡献。
- 归档报告记录生成时HEAD `261e78c`及实际evaluator源码SHA256；指标修复随本节点提交。历史任务运行代码不相同，不能把报告代码当作六任务冻结重跑版本。
- 默认测试 227 passed、7 skipped；实际 Docker 另跑 7 passed（记录 7.40 秒），分开计数。子任务质量不可用，12/12 交付代理不是人工验收。

## 复现

```bash
uv run pytest -q
NLP_DOCKER_TESTS=1 uv run pytest -q -m docker
uv run nlp-evaluate \
  --scenario-dir /path/to/course-project-materials/mid-test \
  --session <software-session.json> \
  --session <newsroom-session.json> \
  --session <fund-session.json> \
  --output runs/midtest/report.md
```

软件两个交付目录各自提供可复跑的 Docker 验收脚本；半导体演示可直接用本地浏览器打开 `slides.html`，不需要网络、模型密钥或新前端。

## 剩余边界

没有官方/盲测/最终 unseen 运行，没有正式提交，也没有跨模型质量或费用结论。验收包含协调者修复、来源线索和预算/模型配置调整，不能当作完全自主成功率。小型记忆对照未观察到收益，Git服务真实传输已验收；最新 Canvas 公告未能鉴权核实。按课程材料口径，这些结论只说明本地 harness、隔离和交付管线可用，不说明通用模型能力或正式成绩。

新增冻结小规模复验已实际进行：见[冻结新任务复验](evidence/frozen_rehearsal.md)。两组Task1均因子Agent文本返回未恢复父级而停住，后续Task2未运行，预定四个实例accepted为0/4；这暴露原6/6辅助验收无法代表新任务稳定性。调度修复经227项回归及原回复离线回放验证；另开恢复会话14次/64911token，生成草稿但未正式交付，Task2未运行，0/2。它没有触发新增文本返回分支，也不作为该分支live通过证据。重复确认和额外工具回合消耗预算，下一步应优先改善调用效率。此新结果不覆盖冻结失败。最终unseen仍需取得后在固定模型和预算下运行；per-task active time/token目前不可用，不能从session总量摊分。
