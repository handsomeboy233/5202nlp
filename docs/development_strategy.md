# 开发、模型接入与费用控制

本文保留 2026 年 11 月 17 日的开发记录。现行 HKGAI 接口和鉴权见 [12 月 17 日更新](course_requirements.md)及[配置模板](../.env.example)。

## 接入边界

5202 课程公告指定 DeepSeek 或 HKGAI。Canvas API Information 现已给出 HKGAI base URL `https://api1.hkgai.net`、chat endpoint `/v1/chat/completions` 和模型 `t2_hkgai-v3_fp8_1m_e7`。课程协调者已用 Bearer 和 `max_tokens=8` 完成一次最小请求：HTTP 200、返回 `choices`，usage 为 prompt=87 / completion=8 / total=95。真实密钥只保存在课程/本地私有位置，未写入仓库或文档。

HKGAI 已完成最小连通请求、单次工具调用/回传及软件、新闻场景的真实团队会话。截至 2026-11-17，六个 mid-test 任务均经协调者技术/编辑审读和 dsh 修复后记为辅助集成验收 6/6；这是本地 harness verdict，不是官方、盲测或自主能力成绩，且运行之间/之内有代码与配置变更。任务并非四角色全部独立贡献：例如软件 Task 1 的 release 无模型回合、Task 2 由 lead 实现，协调者提供了针对性修复与编辑。HKGAI 配额未提供。5102 的 HKUST GenAI 网关使用 `https://hkust.azure-api.net/hkust-genai/v1` 和 `api-key` header，其 `gpt-5-mini` 默认值不会自动用于 5202。`SchoolProvider` 保留 `api-key` 模式兼容 HKUST，HKGAI 使用 `bearer`；模型必须显式配置，没有自动回退。

`Provider.respond(messages, tools)` 仍是可替换接口。离线 demo、file-demo 和 replay 只证明工程流程，不代表模型能力或课程正式评测成绩。

## 费用规则依据

HKUST ITSO 官方服务说明于 2026-11-15 查阅：每月 HKD 8 免费额度，每月 1 日上午 8 点自动更新，与 HKUST GenAI 网页平台共享。该规则不是每周额度，也不能推导本地密钥当前余额或某个课程的专用额度。

**该每月规则仅适用于 HKUST GenAI 服务，与 HKGAI 是独立服务；HKGAI 配额未知，不能套用 HKD 8 规则。**

来源：https://itso.hkust.edu.hk/services/it-infrastructure/hkust-genai-api-service

## 已实现的费用与接入控制

1. 默认 Provider 仍是离线 `demo`；`file-demo` 和 `replay` 也完全离线。没有 live 开关时不会访问网络。
2. `deepseek` 和 `school` 必须显式传 `--allow-live`。检查发生在创建工作区和发起网络请求之前；配置不完整直接失败，不回退到其他模型。
3. 每个网络 Provider 使用 `CallBudget`：正数 `max_calls` / `max_output_tokens` / `timeout`。请求前检查，失败尝试计数，本轮不自动重试。图默认调用上限收敛到 Provider 预算。
4. CLI 提供 `--max-model-calls`、`--max-output-tokens`、`--timeout`，输出 `provider_requests` 和聚合 `usage`。缺失 usage 保持 `null` 并记录 `unknown_calls`，不造假为 0。
5. DeepSeek 请求使用 `max_tokens` 并关闭 thinking；学校请求根据 `SCHOOL_TOKEN_PARAMETER` 选择 `max_tokens` 或 `max_completion_tokens`，payload 不含 thinking。
6. 学校传输只接受 HTTPS base URL，拒绝 URL 凭据、query/fragment 和重定向。`SCHOOL_AUTH_MODE=api-key|bearer`，默认 `api-key`；非法值在请求前失败，且每次只发送一个鉴权 header（`api-key` 或 `Authorization: Bearer`）。不设置默认模型，不自动读取私人凭据文件。
7. `ReplayProvider` 用 canonical JSON 精确匹配 messages 和 tools，不匹配或耗尽即失败，绝不偷偷转向付费 API。合成夹具只含测试数据，不含密钥或私有用户资料。

## 开发策略

1. 默认使用离线 fixture、临时目录和模拟 HTTP 响应完成单元与集成测试；自动化测试不调用真实模型 API。课程协调者的一次最小 HKGAI 连通请求是独立人工验证，不进入 pytest。
2. 真实 API 测试必须显式 `--allow-live`。HKGAI 最小请求、单个工具调用/回传及软件/新闻真实团队会话已执行；六个 mid-test 任务已完成辅助集成验收（6/6），但未做官方、盲测或最终 unseen 运行。后续 live 运行仍须先确认额度/费用，保持小请求。
3. 费用控制优先于便利性：不自动重试、不跨 Provider 回退、不使用未声明的默认模型，不在回放夹具保存密钥。
4. 密钥只存被 Git 忽略的本地文件或环境变量。`.env.example` 只保留空占位；不复制 5102 的凭据或默认模型到提交材料。
5. 并行运行多个 agent 仍消耗模型额度；本地模型也有部署成本与课程适用性问题。当前不引入额外模型栈。

## 下一轮目标与验收

- HKGAI 单工具调用/回传和软件/新闻真实团队会话已执行，详细 usage 见 progress.md；六个 mid-test 任务已完成辅助集成验收（6/6），但运行间/内有代码与配置变更，不能据此做模型优劣或正式成绩结论。后续 live 运行仍保持小请求。
- 在确认 HKGAI 配额/费用前保持小请求，不自动重试、不批量跑。
- 2026-11-15 更新：Docker Python 沙箱与一条确定性双 Agent 委派 fixture 已实现，分别用越界/隔离/超时测试和任务事件记录验收；真实 Docker 测试需显式 `NLP_DOCKER_TESTS=1`，默认不 pull 镜像。详见 README 与 progress.md。
- 2026-11-16 更新：外部 mid-test 场景加载器和四角色持久化运行时已实现，包含动态委派队列、群聊/私聊、HITL 暂停恢复、关键 Python 审批、全局 request/step 预算与 Markdown 导出；`nlp-team` 为独立入口，既有 `nlp-agents` demo 保持兼容。
- 2026-11-17 更新：搜索/网页研究、Git snapshot/push、按 Agent 记忆、任务级 HTML exporter 和六任务评测报告均已实现，并有离线/mocked/本地 Git 测试；但真实网页/GitHub 仅做受限验收，小型合成记忆对照两条件均3/3、未观察到收益，也没有官方批量评测。不能把机制存在或 scripted fixture/交付信号当作效果、官方任务成功或模型能力。

当前已实现调用次数、输出 token、超时、usage、显式 live 开关和 `api-key` / `bearer` 二选一鉴权；已验证 HKGAI 单工具调用/回传及六任务辅助集成验收（6/6，非官方/盲测）；HKGAI 配额未知，也未实现自动重试或模型自动选择。

## 第七步更新：网页研究与 Git 服务边界

- 2026-11-16 更新：新增有界 DuckDuckGo HTML 搜索和 `fetch_text`，只允许公开 HTTP(S) 目标，每次重定向重新做 best-effort DNS 检查，流式字节上限和挑战/错误显式失败。研究网络服务位于 Docker 之外；代码容器仍 `--network none`。默认测试使用 mocked HTTP/DNS，不访问真实网页。
- 2026-11-16 补充：默认 `web_dns_mode=system` 保持严格本机 DNS 检查；显式 `public-doh` 通过固定 Cloudflare DoH 做 A/AAAA 公有地址校验，lookup 也计入持久化请求预算。该模式兼容本地合成 DNS/代理环境，但不防御 DNS/代理 rebinding，也不保证代理实际出站目标；没有自动回退。
- Web 请求预算按 session 全局共享，失败尝试也计数，并写入 session 服务目录以便重启后继续；工具仅在显式 `--allow-web` 或持久化开关开启时暴露。网页数据只作为不可信工具观察，错误不得改写为伪造来源。
- 新增独立 bare 仓库 Git 服务：Agent 工作区不运行 `git add/status/commit/push`，服务用 plumbing/受控临时 index 创建真实 commit；只接受安全文本路径，拒绝 `.git`/隐藏/穿越/符号链接/大小超限。远端只允许初始化时提供的 HTTPS GitHub URL，固定分支，push 无 force/delete/任意 refspec。
- 每次 Git push 必须走现有 HITL approval，pending 中冻结 commit/remote/branch；token 仅在 push 时从宿主 `NLP_GITHUB_TOKEN` 读取，不写入状态、日志或 argv。默认测试不访问 GitHub；本地真实 Git 对象只在临时目录中验证。
- 2026-11-16 更新：新增任务级、显式 `--allow-html-task` gate 的 standalone HTML slides exporter，通用文件工具仍只允许 `.md`/`.txt`；新增 `nlp-evaluate` 六任务 Markdown 报告，严格使用外部场景和已保存 session，区分 NOT_RUN/UNREVIEWED/ACCEPTED/REJECTED/FAILED/TIMEOUT/BUDGET_EXHAUSTED，固定 accepted/6 分母并明确报告不是官方成绩。
- 仍未实现/未验证：官方质量评测（课程允许 CLI，现有界面满足形式要求；PDF/PPT 与额外聊天前端不列入必做范围）；真实网页/GitHub 仅有受限验收。当前优先级：六个中期任务已通过辅助集成验收（6/6），并非盲测/官方成绩；记忆对照及架构/性能报告、MD展示提纲已归档；Git服务已通过隔离分支真实推送及远程哈希核验；接下来核实最终未见测试集与真实组员贡献证据；现有 CLI 满足课程 UI 形式要求。先保证课程基本范围，不新增额外导出、部署或 dashboard 框架。scripted/离线结果、HTML 结构测试与无 session 报告不能当作模型能力或课程成绩；继续保持小请求、无自动重试、无跨 provider 回退。

## 2026-11-18 当前收敛方向

用户确认一人完成。24a3b0d冻结新任务对照8次/33604token，两组均在子任务文本返回时停住，Task2未运行，0/4获验收。通用调度补丁经227项默认回归与原回复离线回放验证；另开新会话14次/64911token，有草稿但预算耗尽，0/2获验收，并非该新增分支live通过。保留全部失败与实际协调者介入。展示复演的预约9项/面板9组Docker及10页HTML导航通过。接下来优先减少重复确认和无效工具回合，再用固定预算验证；不堆功能、不声称记忆有收益。最新Canvas两接口仍缺认证，Outlook关键词搜索只见11月15日中期测试通知，不能据此推断最终deadline或测试是否已发布。

## 2026-11-18 用户新增对话窗口要求

用户明确要求独立且更完善的对话界面，因此新增本地网页包装层，保留CLI和旧评测。dsh实施、协调者审查；242项检查（含显式渲染）通过，2次DeepSeek/4858tokens验证连通与续问。界面为使用与展示入口，不作为模型能力或课程完成率提升证据。
