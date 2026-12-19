# 离线核查流程

## 安装与测试

在仓库根目录使用 Python 3.12 和 uv。先安装锁文件中的依赖。测试使用本地替身、临时会话和合成题目。需要完整浏览器及容器验证时，确认 Chromium 在 PATH 中，Docker 本地已有 `python:3.12-slim` 镜像。检查测试输出中的跳过项。

```bash
uv sync --locked
uv run ruff check src tests experiments examples
node --check src/nlp_agents/web_ui/app.js
NLP_UI_TESTS=1 NLP_DOCKER_TESTS=1 uv run pytest -q -rs
uv build --wheel
```

运行测试无需提供模型密钥。可用 `NLP_MIDTEST_DIR` 指向已解压的中期套件。未指定时，外部题库检查会查找仓库旁的 `course-project-materials/mid-test`，不存在则单独跳过。独立的 `uv run --locked python examples/team_demo.py` 使用仓库内虚构题，覆盖双层委派、澄清恢复和双人审稿。集成用例通过真实容器核验断网、超时、清理、工作区隔离及自动 Python 无写权限。浏览器用例覆盖预算校验、任务授权、会话切换和演示翻页。

## 独立复核十二月的十题评测

使用 [12 月 18 日题包](https://drive.google.com/drive/folders/1lvQ6wbufW-P9-nSQL7vS7VwX12oHaQSJ)。两份输入的原文保留在课程 Drive，仓库只发布[输入哈希](results/evaluation-inputs.json)和[运行摘要](results/evaluation.json)。在仓库内可以先验证摘要。在提交包中可进一步复算全部文件哈希，并将记录与逐次调用、对话和输出核对。程序不运行评测产生的代码。

```bash
python3 -I -S experiments/verify_evaluation.py
python3 -I -S experiments/verify_evaluation.py --evidence evaluation
```

准备单题时，让 `SOURCE` 指向包含 `01_role_initialization.md` 和 `02_task.md` 的原始文件夹。每次使用新的目的目录。下面第一条命令仅校对并生成测试输入。只有第二条命令会调用学校 API，需要在本机设置 `SCHOOL_API_KEY`，软件题还需要已缓存的 Docker 镜像。

```bash
uv run --locked python experiments/evaluation_case.py 04 "$SOURCE" runs/verify-04
uv run --locked python experiments/evaluation_case.py 04 "$SOURCE" runs/live-04 --allow-live
```

[运行脚本](../experiments/evaluation_case.py)逐项检查原件摘要，为每题建立独立会话。四份角色文字分别初始化，发送给模型的请求人消息只包含题面代码块的正文。无历史记忆，不启用网页和 Git，不自动答复澄清问题或代替请求人验收。软件代码只在隔离环境中执行。重跑时模型的选择、输出和耗时都可能不同。

统一批次对应 [8906a69](https://github.com/handsomeboy233/5202nlp/tree/8906a695d1f0ecee1e2500e7fb1bc5df74a56753)，每次输出上限为 6,144 个 token。后续复测使用修正的审稿意见回传和分类工作提示，软件题和模拟基金题的单次上限改为 12,288。新闻、模拟基金和软件分别允许 28、32 和 40 次请求。每轮开始前检查 600 秒和 350,000 个已知 token 上限，最后一轮可能跨过阈值。每题的 `protocol.json` 记录对应参数，`metrics.json` 固定停止时的状态，`dialogue.json` 保存角色对话和工具结果。离线校验将并发请求按编号对应，单独标记未返回或无模型输出的请求。

第二轮独立评测使用 [462c9ff](https://github.com/handsomeboy233/5202nlp/tree/462c9ff3f51a3addd8a5626ce83bcb3bd831f025)。`recheck/` 保存十个停止点。软件交接保存在 `confirm/`，第 3 题延长输出的重试保存在 `retry/`，仅扩充预算的分支保存在 `repair/`。每个分支从同一道题的第二轮停止点复制。程序校对停止时的指标、请求和对话前缀。分支耗时含暂停时间，调用数和用量只把新增部分计入额外开销。

第三轮使用 [22ef294](https://github.com/handsomeboy233/5202nlp/tree/22ef294c3288738006133bee638c2caa3802a855)。选项 `--focused` 按角色精简可见工具，审稿时只发送本次委派和当前版本。题目原文、四份角色原文、停止条件与第二轮一致。完整历史保存在 `focused/`。以下命令仅准备输入，真实调用需要另加 `--allow-live`。当前源码还修正了第 5 题暴露的摘要截断误导和未指定短语时的多余提示。复现运行时的旧提示请以该轮提交为准。

```bash
uv run --locked python experiments/evaluation_case.py 04 "$SOURCE" runs/focused-04 --focused
```

在课程提交包根目录可复算模拟数字，再用本机 Docker 缓存的 `python:3.12-slim` 镜像检查离线应用。后两条命令均不挂载主机目录，也不联网。第三条对第三轮的草稿做 52 次独立进程检查，其中第 1 题明确复现缺少命令入口的现象。末项 `08-original` 的检查目标是复现原程序在认领冲突时允许处置物品的问题。修正版放在独立目录，原始输出保持不变。

```bash
python3 -I -S evaluation/checks/recompute.py
python3 -I -S evaluation/checks/run_software.py 01 02 07 08 08-original
python3 -I -S evaluation/checks/run_software.py focus-01 focus-02 focus-07 focus-08
```

复算第 6 题时，压力情境的第一年按股权部分当年跌 20% 处理。第三轮草稿在下跌后又加了一次正常年份的 4% 增长，把当年净跌幅写成了 16.8%。复算程序逐行比对修正表和原稿首行，输出每个方案的首次缺口。提交包内的修正版位于 `evaluation/checked/06/third-batch.md`。

## 复现第 4 号终测题

原件取自 11 月 25 日课堂展示时分发的 [Google Drive 第 4 号文件夹](https://drive.google.com/drive/folders/1KLm-Z_zqnuJiW_HnRN_EnsBa34VfHTCT)。将 `SOURCE` 指向持有的两份原始 Markdown 文件所在的目录。命令校验两份文件的 SHA-256，在全新目录中只更改题目标题的序号，再核对完整的套件指纹、题面指纹和单题分母。沿用[上次带文件规则的记录](results/hall-hkgai-rules.json)中保存的摘要和规则。不要把原件、会话或凭据提交到 Git。

```bash
uv run --locked python experiments/final_case.py "$SOURCE" runs/checked-input
uv run --locked nlp-evaluate --scenario-dir runs/checked-input/suite
```

下列命令通过课程 HKGAI 网关实际调用 12 月 18 日公布的 DeepSeek 部署。历史结果保留原模型名称。新实验需要在环境中配置课程 `SCHOOL_API_KEY`。运行记录写入另一个新目录。离线验证不需要这一步。

```bash
uv run --locked python experiments/final_case.py "$SOURCE" runs/independent --allow-live
uv run --locked nlp-evaluate --scenario-dir runs/independent/suite --session runs/independent/trial/session.json
```

**12 月 17 日独立复测方案**　固定使用新审稿提示、四个原始角色、空记忆、HKGAI 课程部署、最多 18 次请求、每次最多 4,096 个输出 token、75 秒超时和最多三路并行。已知用量到达 120,000 token 后不启动下一轮。禁用研究和 Git 工具。遇到提问、审批或额度暂停即记录停止状态，不手工代答、追加反馈、增加额度或重开。四个角色都能看到原始任务。两名指定审稿人只收到待审的两份文件和核对要求。

只运行一次，保留交付或停止的结果。分别核对任务交付、子任务回传、请求与时间、全文 400–500 词、独立回复至多 120 词和两份文件的模拟材料声明。内容复核另查判定、原话、替代表述、读者个案、各组的适用条件和数值证据。内容审读不写入用户验收状态。

## 复核流程

```bash
NLP_UI_TESTS=1 uv run pytest -q tests/test_peer_review.py tests/test_review_rules.py tests/test_rolling_web.py
```

测试通过合成角色检查模型收到的题面、稿件和工具权限，覆盖短历史、退回重审、修订、预算不足、存档损坏和文件变更。浏览器用例切换团队并检查发送的审稿人列表。`nlp-evaluate` 的 `peer_review` 计数按送审轮次汇总，含未决定的委派和全票批准的轮次。文件后续发生变动不追溯删除历史决定。该统计独立于子任务验收和用户验收。若有操作者发起的轮次，另列 `operator_rounds`。通过 CLI 明确执行 `queue-review` 才能在错过送审窗口后将预先指定的文件交给审稿人。参见[文件规则及恢复](cli_guide.md#可选的逐文件检查)。

## 题库与会话

先将环境变量 `SUITE` 指向解压后的题库目录。下列命令只读取清单，并生成一份尚未载入任何会话的基准报告。

```bash
uv run nlp-team scenarios list --scenario-dir "$SUITE"
uv run nlp-evaluate --scenario-dir "$SUITE" --output runs/verification/inventory.md
```

检查所有题目都是 `NOT_RUN`，总数与题库相符。默认中期布局为三个场景，每个场景四角色、两题。使用其他题量时需有 [任务清单](architecture.md)。角色表、题目编号和文本围栏仍要满足解析器要求。正式测试包如有变化应先核对，保留原始文件及其校验值。

复核实际运行时，令 `SESSION` 指向已保存的会话文件。每个场景只传一份会话，有多个场景时重复 `--session`。未提供的任务仍计入完整分母。

```bash
uv run nlp-team status --session "$SESSION"
uv run nlp-evaluate --scenario-dir "$SUITE" --session "$SESSION" --output runs/verification/results.md
```

检查每题的起止时间、人工介入、成功和失败原因、验收证据、产物存在性和摘要。独立核对工具失败及无法匹配的回执。存在计时缺口时只汇总可计时的部分。报告含本地路径和人工证据，分享前检查是否适合公开。

需要比较多轮结果时，可导出精简统计。每行任务按题库顺序编号，用原题摘要核对同一任务。文件不含题目正文、路径、会话标识、模型名称、人工评语或聊天记录。它保留统计时间、评测代码版本、每题状态、时长、人工介入、工具回执、子任务评审来源和使用量。零次评审或缺少计时的字段可能为 `null`。源摘要可关联同一题库，分享前仍须检查范围。

```bash
uv run nlp-evaluate --scenario-dir "$SUITE" --session "$SESSION" --summary-json --output runs/verification/metrics.json
```

评测会拒绝交付标记与任务状态矛盾、证据空白、评审时间缺失或最后一次人工决定不一致的会话。请保留原始文件并查明原因。时间倒置的任务不计入可计时数量，真实的零秒会保留。以上检查只能核对内部记录的一致性。

### 正式测试前后的核对方法

1. 先在没有会话的情况下生成清单和精简统计，保留原始题包及其文件摘要。记录 `suite_fingerprint`，它覆盖按声明顺序解析出的场景标识、角色标识、名称、提示词、任务标识、标题和正文。只更改目录位置或套件显示名不影响它。该值不能证明题包来自课程方。
2. 使用已获许可的实际模型和预先确定的预算运行，保留全部失败与人工介入。逐场景提供原始会话后重新生成报告。比较两份统计的 `suite_fingerprint` 和任务总数。即使题目文本相同，角色提示词改变也会使整套摘要发生变化。检查 `session_modes`，将离线运行与真实模型结果分开。
3. 核对最后一次交付之后的人工结论。重新交付后必须重新审核。评测检查审核的时区、顺序及通过与拒绝记录是否矛盾。查看执行时间覆盖和所有未运行任务，保留交付失败、超时与未验收记录。
4. 查看 `artifact_checks`。源文件对照同一会话最近一次通过验收时的工作区快照，HTML 对照导出时的摘要。`matched`、`changed`、`missing` 和 `unverified` 分别表示吻合、变更、缺失或无法核验。`accepted_without_snapshot` 统计没有源文件快照的已验收任务。文件数量与任务数量分别计算。文件有变化时应检查实际交付版本，历史验收结论原样保留。
5. 核对代码版本。只有平台自身 Git 工作区跟踪的模块才会记录其 HEAD。安装包嵌在其他项目中时显示 `unavailable`。HEAD 不能反映未提交的改动，正式测试另存工作区状态和构建产物摘要。

## 模型与经验对照

学校网关通过 `school` 适配器配置。按[12 月 18 日型号更新](https://canvas.ust.hk/courses/73253/discussion_topics/663942)使用 `https://test-new-api.hkchat.app/v1`、`t2_deepseek-v4-1-flash-1017_fp8_1m` 和 Bearer 鉴权。模板位于 [.env.example](../.env.example)。[12 月 17 日的双人审稿](results/hall-hkgai.json)保留当时的 HKGAI 型号，不能用旧型号向当前课程端点发送请求。HKUST 的 DeepSeek V4 Flash 使用 `https://hkust.azure-api.net/hkust-genai/v1`、模型 `deepseek/deepseek-v4-flash`、`api-key` 和 `max_tokens`，并核验返回的模型名。保持密钥在本机，禁止把本地配置、完整会话和工作区打入提交包。API 未授权、模型不匹配或预算不足时，保留失败记录并检查配置。

在共享 HKUST 网关上，配置检查只接受标明 DeepSeek 或 HKGAI 系列的部署名，并要求响应中的模型与请求完全一致。当前实际验证过的路径只有上述 Flash 型号。其他别名和部署即使通过本地格式检查，仍须确认课程许可和服务开通情况。其他自定义网关可以使用部署别名。明确指向课程禁用模型的配置或响应会被拒绝。校验失败仍会保留已发请求的计数及可用的用量，不会发起替补请求。

网页会话在已配置网关时记下配置摘要，CLI 会话在首次准备请求时记录。摘要覆盖服务器、端口、接口路径、鉴权方式和输出上限参数名。密钥可轮换，改用其他接口则应另建会话。旧档案没有记录的网关无法事后认定。配置通过仅表示本机检查通过，无法由此推断授权状态、可用余额或最终成绩。

以下命令只验证合成题的严格日期评分逻辑，无法证明记忆提升了模型表现。

```bash
uv run python experiments/memory_date_probe.py --self-check
```

特定历史对照需要具有相应已验证经验的新闻会话。默认只规划三对请求。启用实时模式会发送角色提示词和合成数据，有经验条件还会发送经过验证的经验。该实验只接受指定的学校网关及模型，API 错误会提前停止，输出目录必须是新的。分析时将未完成的对照单列，并标明样本数量和预算。

## 独立审稿与记忆对照

[独立审稿记录](results/hall-04-review.json)保留第 4 号题未交付状态、文件摘要、审稿结果和用量。先按相同题面、相同角色、相同网关和已记录版本复查。[限额复测](results/hall-04-review-retest.json)另列提出送审的回合、被拒原因和实际派发数。两份记录可按 `source_hashes` 核对输入，按 `aggregate.usage` 核对用量。`test_ten_request_two_file_review_cutoff` 用合成文本测试 10 次请求内的两条路径，覆盖第 7 次送审和错过后暂停。原始会话和课堂题面保存在本地。重新运行会产生新结果，不应覆盖原有记录。

[逐文件复跑](results/hall-hkgai-rules.json)和[辅助返修](results/hall-assisted-revision.json)有相同的前 12 次请求。后者按阶段记录新增请求和用量。统计总数时请去重。

以下命令不会访问模型。第一条在临时记忆库中检查候选、验证、角色隔离和撤销。第二条重新计算[四组答复](results/reply-memory.json)的分数与用量，检查实验脚本摘要，并用本地替身验证调用上限与模型不匹配时的处理。

```bash
uv run --locked python experiments/memory_reply_probe.py
uv run --locked python -m pytest -q tests/test_reply_memory.py tests/test_peer_review.py
```

如需另做付费实验，脚本要求显式传入 `--allow-live` 与指向新目录的 `--output`，密钥从宿主的 `SCHOOL_API_KEY` 读取。仅允许预设的 HKUST DeepSeek V4 Flash。至多 8 次请求，每次输出上限 640 token。输入为合成题、通用编辑角色和测试经验，题目和评分项在调用前固定。每次结果只保存该实验的答复和计量数据。

[数值迁移对照](../experiments/memory_transfer_probe.py)使用临时团队。离线命令只检查经验复制、不同角色之间的隔离及撤销。测试还会按预设判定重新计算逐题结果及总用量。实时模式需要显式的 `--allow-live`、新的 `--output` 目录和 `SCHOOL_API_KEY`，最多 8 次请求，每次最多输出 512 token，固定使用更正后的 HKGAI 网关及当前 DeepSeek 型号。

```sh
uv run --locked python experiments/memory_transfer_probe.py
uv run --locked pytest -q tests/test_transfer_probe.py tests/test_report_evidence.py
```

## 不依赖远端仓库核对交付文件

在代码仓库中运行第一条命令，核对[中期六个冻结版本](results/release-index.json)、[角色回传记录](results/mid-returns.json)、课堂输出摘要和预约修正版清单。解压提交包后，在首次运行预约样例之前执行第二条命令，以免生成的缓存文件影响核对。核对程序只把交付文件作为字节读取，无需网络、密钥或第三方依赖。

```sh
python3 -I -S experiments/verify_release.py
python3 -I -S experiments/verify_release.py --artifacts artifacts
```

完整检查核对 56 个文件的 SHA-256，包括 28 个中期文件、16 个终测文件和 12 个预约修正版文件。程序从终测原稿重新统计词数与模拟来源标记，按 Git 的文件模式、目录排序和对象格式重算六棵树与提交摘要。这些提交由运行时在各任务的交付仓库中生成。学生开发历史另见[终端截图](contributions.md)。摘要验证文件与已公布的记录一致，不能替代内容审读或第三方签名。

## 提交材料边界

[预约修正版](../experiments/booking_regression/README.md)单独核验。提交前另外核对正式终测、课程准许的模型、仓库可访问性、实际贡献和最新 Git 历史截图。用工作台查看归档页面，缺少本机会话的机器仍可下载已收录的成果。使用经过筛选的文件清单打包，避免包含密钥和私人历史。

## 经验检索对照

运行以下命令可以在临时目录里复现 27 次本地操作。它不访问模型，不读取真实会话，也不修改课程题库。

```bash
uv run --locked python -m pytest -q -s tests/test_recovery_benchmark.py
```

每组都执行 6 次预设错误和 3 次正常操作。错误包括找不到文本文件、扩展名错误、更新不存在的文件、找不到 Python 源文件、源文件已存在、源文件摘要不匹配。测试先检查实际回执，再重载会话，检查当前角色下一轮检索出的经验。只有目标经验出现且其他五条均未出现才算命中。另检查其他角色和下一题不因本轮错误得到这条经验。未导入和已撤销两组不应命中。

这些合成经验使用确切的工具名和错误码，衡量的是检索和隔离。需要另做同一模型、相同任务和预算下的真实对照，才能判断是否减少返工或提高最终完成率。

## 从仓库重建预约修正版

[原始交付提交](https://github.com/handsomeboy233/5202nlp/commit/1818255cd783b65eed4f6f39e220b21341643709)不在主线的工作目录中。以下步骤需要仓库读取权限、Git、Python 3.12 和 Chromium。在主仓库根目录运行。请使用本机的 Git 凭据管理器，命令和文件内均无需写入令牌。

```sh
(
  set -eu
  root=$(mktemp -d)
  release="$root/release"
  git init -q "$release"
  git -C "$release" fetch --depth=1 --no-tags https://github.com/handsomeboy233/5202nlp.git 1818255cd783b65eed4f6f39e220b21341643709
  git -C "$release" checkout --detach FETCH_HEAD
  cd experiments/booking_regression
  python3 repair.py "$release" "$root/corrected"
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/corrected" python3 check.py >"$root/sample.json"
  python3 browser.py <"$root/sample.json"
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root/corrected" python3 qa_contract.py
  echo "$root"
)
```

修复脚本检查[原版和修正版各 12 个文件的摘要](../experiments/booking_regression/digests.json)，仅在新目录中生成修正版。2026 年 12 月 13 日从远端取回原版后，通过 6 项 HTTP 与 SQLite 集成检查、浏览器筛选与重置检查和 41 项[按实际接口修订的回归测试](../experiments/booking_regression/README.md)。浏览器用例使用模拟返回值，服务接口由独立用例检查。最后一行输出临时目录，供复查产物。
