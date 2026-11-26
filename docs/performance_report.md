# 六任务性能报告

更新：2026-11-18。范围是外部 mid-test 的 3 个场景 × 2 个任务；同一场景的两个任务共用一个持久化 session。结论口径是本地 harness 的显式人工 verdict，不是官方成绩、盲测或自主能力基准。

## 2026-11-25 更新

- 工作台 `/midtest` 归档六项已验收交付，原始文本可在浏览器阅读和下载。仪表盘图来自实际交付代码和演示数据。两项软件交付各再次通过 9 项 Docker 验收，半导体原始 10 页 HTML 可在工作台打开和翻页。
- 使用更新后的评测器重新读取三个历史会话，得到本地辅助验收 6/6。历史日志中的 12 条委派都有回传记录，也都缺少有效子任务验收结论。新的父 Agent 和人工复核将各项 verdict 写入日志供后续统计。 [原始中期报告](evidence/midtest_report.md)
- 使用 DeepSeek Flash 验证 Git 模型工具链。4 次模型请求完成写入、提交、申请推送和交付。审批后在 GitHub 的隔离分支核对 commit、tree 和 blob。 [远端提交](https://github.com/handsomeboy233/5202nlp/commit/d9e011cefb991d43faa366678c57b11656158534)
- 跨会话私有记忆对照使用三道新的合成新闻日期题、相同模型和六次请求。导入后成功检索 3/3 次，严格整题通过率两组都是 0/3。复用功能得到运行验证，测试尚未观察到整题表现改善。
- 11 月 25 日已重新核对 Canvas 项目公告。仍待获取官方终测包并执行正式评测。 [课程要求汇总](course_requirements.md)

## 范围与结论

六个任务在技术或编辑审读及必要修复后记为 ACCEPTED（6/6）。运行之间和运行之内都有代码或配置变更。分数描述的是该历史流程下获人工验收的产物。中期运行使用官方中期数据包，最终测试与正式提交仍待进行。

验收按场景逐一进行：先确认交付物存在，再在隔离环境复跑脚本或浏览器检查，最后对照外部原始来源和课程约束审读内容。协调者可以驳回并要求修复，修复后重新验收。因此 ACCEPTED 表示“在该审读与修复流程后被接受”，不是单次模型输出的盲评分数，也不表示每个角色都独立贡献。

## 设计

平台是四角色持久化运行时，入口为 `src/nlp_agents/team.py`。场景从仓库外目录只读加载，四个角色各自拥有 prompt、受限历史、私有 workspace 和 Docker 沙箱；`active_task_id`、队列、待人工回复和验收状态写入 session。委派由模型动态发起，系统拒绝未知角色、自委派、循环和深度/跳数超限；子任务完成只回到父角色，顶层 `finish_task` 只表示交付，显式 `accept-task` 才产生 accepted。运行时有全局调用/输出/超时预算，live 必须显式开启，失败不自动重试、不跨 provider 回退。另有 artifact ACL/hash 传输、按角色隔离的经验记忆、有界网页研究、受控 Git 快照/推送、任务级 HTML slides 和 `nlp-evaluate` 报告。

调度器不按四角色固定轮转，也不预设团队工作流；角色是否被激活取决于模型的实际委派。人工可通过 `ask_human` 或关键操作审批暂停，重启后恢复同一角色和剩余工具批次，已执行的写入不重放。Docker 只挂载当前角色目录，代码容器无网络；网页研究在容器外，但只允许公开目标和有界请求。任务级 HTML 只在显式启用的任务中注册，避免把 `.html` 变成通用文件通道。

中期主完成率用 accepted/6。wall 从任务开始算到终态，human wait 来自实际请求和回复时间戳，usage 按会话去重。缺失任务保留在分母，未知用量继续标记为 unknown。历史子任务无验收 verdict，因此验收率无法计算。12/12 指自动匹配的回传事件。任务级模型活跃时间缺少独立计时。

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

正式终测运行和提交待完成。现有验收包含修复、来源线索和预算或模型配置调整，衡量的是人工协助下的交付效果。两个记忆对照均未观察到整题通过率提升。

新增冻结小规模复验已实际进行：见[冻结新任务复验](evidence/frozen_rehearsal.md)。两组Task1均因子Agent文本返回未恢复父级而停住，后续Task2未运行，预定四个实例accepted为0/4；这暴露原6/6辅助验收无法代表新任务稳定性。调度修复经227项回归及原回复离线回放验证；另开恢复会话14次/64911token，生成草稿但未正式交付，Task2未运行，0/2。它没有触发新增文本返回分支，也不作为该分支live通过证据。重复确认和额外工具回合消耗预算，下一步应优先改善调用效率。此新结果不覆盖冻结失败。最终unseen仍需取得后在固定模型和预算下运行；per-task active time/token目前不可用，不能从session总量摊分。

## 11 月 25 日工作台限字与来源复查

课堂宿舍核查题要求正文 400–500 词，读者回复最多 120 词。按空白分词，工作台留存的整份文章文件为 563 词，其中从论证首段到结论末段为 405 词，单独回复文件为 115 词。标题、导语、材料说明和文末重复的裁定框会改变文章计数。这里记录两种口径，原会话仍保留当时发布的版本。

本轮为团队的文本读取、创建和更新工具补上整文件词数，同时提示有明确范围时核对指定段落。本轮另建两次独立会话，以同一道合成校园地图服务台通知测试。题目只给出周五搬迁、两间教室名称、开放时间及携带学生证，要求无标题的英文通知 55–65 词、短答至多 18 词。模型均为 DeepSeek Flash，预算上限均为 10 次。以下计数由保存的文件独立复算。

| 运行 | 通知 | 短答 | 模型请求 | 内容复核 |
| --- | ---: | ---: | ---: | --- |
| 加入词数反馈 | 58 | 12 | 2 | 通知把“带学生证”延伸为无证将被拒绝服务，材料未说明该后果。 |
| 加入通用来源核对提示后同题再跑 | 62 | 17 | 4 | 两份文件使用题设地点、时间及学生证提醒；先前的拒绝服务说法已消失。 |

两次都到达交付状态。该同题样本用于核对反馈和发现具体错误，独立新题的事实准确率仍待测量。

## 11 月 26 日工作台同队续题复验

用相同的三条输入和 DeepSeek Flash 比较旧版 `35a67c8` 和新版 `e25489b`。第一题要求新闻团队将虚构的周五接驳安排写入 `notice.txt`，第二题根据该公告制作独立的 `faq.txt`，最后在负责人私聊中将 FAQ 的末班时间由 20:10 改成 20:30。两次实跑的请求上限均为 24。旧版在隔离的工作台使用群聊续题，新版在 kail 工作台点击「下一题」所用的同一接口启动第二题。这里检验任务归属和文件保留，两次实跑不计入中期六题的成绩。

| 版本 | 第一题最终状态 | 第二题最终状态 | 可核实的请求数 |
| --- | --- | --- | --- |
| 旧版 | 已交付 | 待处理 | 会话共 10 次，第二题被记录成第一题的修订 |
| 新版 | 已交付 | 已交付 | 第一题 3 次，第二题初稿 3 次、修订 3 次，会话共 9 次 |

独立读取两份交付文件确认，FAQ 采用 20:30，原公告保留 20:10，修订前后原公告的 SHA-256 相同。团队结束时队列为空。单次对照足以检查任务归属，不据此估计模型速度或用量的总体变化。11 月 25 日的六份交付记录仍按当时的人工复核口径展示。[打开本轮验收会话](http://127.0.0.1:17860/?session=d55d3c1a06f14e65b0e553b1b29c55ee&channel=chief_editor) · [六题工作台归档](http://127.0.0.1:17860/midtest)

同轮通过工作台页面另建两组隔离会话，使用确定性的工具调用脚本以便重复比较权限。只给第二题启用 HTML 时，第一题及其修订均不能调用渲染器，第二题下载的 87,241 字节演示与登记的 SHA-256 一致。Chromium 能从第一页翻到第二页，再返回第一页。独立文件回归中，同一份 83,144 字节的导出件由原先只下载 65,536 字节变为完整下载。勾选公开网页检索的会话从公网读取了 Example Domain，未启用检索的团队没有该工具。

## 11 月 26 日六道中期原题复跑

三个四角色团队在 kail 工作台依次作答，每组第二题都从群聊点击「下一题」。课程题库的六道原文和十二份角色提示均与保存的会话相符。两轮均交付六份作品，工作台中可直接核验的独立任务记录由 3 条增至 6 条。

| 实测指标 | 11 月 25 日 | 11 月 26 日 |
| --- | ---: | ---: |
| 六题耗时之和，按原始时间戳相加后取整 | 25 分 19 秒 | 55 分 59 秒 |
| 模型请求 | 299 | 460 |
| 12 分钟内交付 | 6/6 | 5/6 |

房间使用仪表盘的用时从 3 分 58 秒增至 24 分 33 秒。统计函数、页面服务和跨小时分摊均经历返修。新闻事实核查从发题到恢复自动运行等待约 6 分 44 秒，已计入该题用时。这次单人辅助复跑验证了独立记账与交付保留，整体耗时和模型用量均上升。逐题对照收录了两轮的计量口径、操作员参与、真实会话和冻结稿。[工作台结果页](http://127.0.0.1:17860/midtest) · [完整对照与六份验收记录](../src/nlp_agents/web_ui/midtest_artifacts/paired-comparison.md)

11 月 26 日依据原有复核记录，已对本轮六道根任务逐题登记人工验收。评测器现计为 **6/6 ACCEPTED**，每条结论关联最终交付的 Git 提交。登记沿用原会话的 460 次模型请求与 3,358.544667 秒交付耗时。[六条验收登记记录](evidence/paired-midtest-human-verdicts.json) · [评测器逐题报告](../src/nlp_agents/web_ui/midtest_artifacts/paired-evaluation.md) · [工作台报告](http://127.0.0.1:17860/midtest/artifacts/paired-evaluation.md)
