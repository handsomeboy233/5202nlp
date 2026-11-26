# 半导体行业 HTML 演示

2026 年 11 月 26 日 · 证券基金第 2 题 · 已交付 · **人工验收通过**

从题目发出到最终交付 **4:04**（244 秒），该题共 **40 次模型调用**。两项均取自本题的工作台记录。

[团队会话](/?session=4789f89fe4de4381ab278717b97827d8&channel=fund_manager) · [本题冻结提交](https://github.com/handsomeboy233/5202nlp/tree/2098019bd1c12426ddf518ad218ca9da055cb75f) · [两轮对照](/midtest/artifacts/paired-comparison.md)

## 验收记录

评测器按下列原有复核依据，于 2026-11-26 10:25:21（香港时间）登记为 `ACCEPTED`。[查看逐题验收报告](/midtest/artifacts/paired-evaluation.md)

16 页半导体展望区分了台积电 2026 年三季度营收 467.2 亿美元的实际值、四季度管理层指引、ASML 三季度销售接近自家指引上沿，以及 WSTS、SEMI 的行业预测。分别核对四家发布方资料。仓位情景中，若 100 万港元组合的 15% 投向半导体，板块跌 40% 且其他资产不变，组合将损失 6 万港元，即 6%。首题文件在第二个 Git 快照中逐字节保留。 Chromium 实际下载 14,322 字节，与导出记录及 Git 冻结稿的 SHA-256 一致；16 页逐页双向浏览和首末页边界均通过。

## 操作员参与

操作员事先提供 11 月 25 日资料截止与两家公司的原始线索，在工作台群聊勾选 HTML，再按「下一题」发送完整原题，工作台随即自动运行。基金经理直接核读两家公司的季报，研究员补充 WSTS 和 SEMI。两次退回，分别纠正 ASML 营收是否超过指引、台积电利润率比较期与幻灯片的表格显示，以及行业机构链接和监测规则。操作员核对冻结文件、批准并回读私仓，并用 Chromium 检验实际下载。

通过同一团队群聊中的「下一题」启动。第一题的冻结交付仍可从结果页单独打开。

[打开 HTML 演示](/midtest/artifacts/paired-semiconductor.html)

## 团队最终交付消息

Delivered both tasks. Pushed to team branch workbench/4789f89fe4de4381ab278717b97827d8 as commit 2098019bd1c12426ddf518ad218ca9da055cb75f (approved after three revision rounds on task 2).

TASK 2 — HTML slides: semiconductors_2026_briefing.html (14,322 bytes, 16 slides), source semis_briefing_source.md. Rendered via render_html_slides; verified 0 literal pipe rows, 0 '**', 0 stray separators, so slides render as plain headings and bullets of at most four per dense slide.

Evidence (cutoff 25 Nov 2026), all retrieved in full without max_bytes:
- TSMC Q3 2026: revenue US$46.72bn actual vs Q3 guide US$44.6-45.8bn (beat); GM 66.4% actual within Q3 guide 65.0-67.0%; OM 58.7% actual vs Q3 guide 56.0-58.0% (above). Q4 2026 guidance kept separate: revenue 52.3-54.3bn, GM 65.0-67.0%, OM 56.5-58.5%.
- ASML Q3 2026: net sales EUR 11.662bn, described by the CEO as "towards the high end of our guidance"; GM 57.5% and Installed Base sales EUR 3.289bn both above guidance; net income EUR 4.960bn, EPS EUR 12.95. Q4/FY2026 guidance labelled as guidance only.
- WSTS Spring 2026 (US$1.51tn 2026) and SEMI 300mm Fab Outlook 1 Apr 2026 (US$133bn 2026, US$151bn 2027) shown as forecasts with exact release URLs.
Every figure is labelled actual, guidance or forecast; the pricing-power, recurring-revenue and visibility views are stated as hypotheses; interest in 2029/2030 orders is explicitly not a backlog.

Corrected this round: added the WSTS and SEMI release URLs, deleted the unverifiable "spot-checked against the two company sources" claim for trade-body forecasts, and fixed the margin monitor to a fall below TSMC's 65.0% Q4 guide floor, noting margin alone cannot prove causality.

Position arithmetic verified in sandbox: HKD 10,000,000 sleeve -25/-40/-60% -> 7,500,000/6,000,000/4,000,000; HKD 1,000,000 portfolio at 5% weight -12,500/-20,000/-30,000 (-1.25/-2.00/-3.00%) and at 15% weight -37,500/-60,000/-90,000 (-3.75/-6.00/-9.00%). Presented as hypothetical scenario, not forecast.

TASK 1 — investment_proposal_hkd1m_us_equity.md preserved byte-for-byte: SHA-256 9ad738d0836149f9ae310dc01937065010700142daa2659dbfdf64e59b3c2a00, 12,552 bytes, identical to the previously approved version.

Known limits: no share prices, multiples or expense ratios cited (deliberately); FX, currency, geography and tax out of scope; WSTS and SEMI figures are trade-body forecasts that cannot be verified from the two company sources.

## 交付文件

- [investment_proposal_hkd1m_us_equity.md](https://github.com/handsomeboy233/5202nlp/blob/2098019bd1c12426ddf518ad218ca9da055cb75f/investment_proposal_hkd1m_us_equity.md)
- [semiconductors_2026_briefing.html](https://github.com/handsomeboy233/5202nlp/blob/2098019bd1c12426ddf518ad218ca9da055cb75f/semiconductors_2026_briefing.html)
- [semis_briefing_source.md](https://github.com/handsomeboy233/5202nlp/blob/2098019bd1c12426ddf518ad218ca9da055cb75f/semis_briefing_source.md)

## 交付原文 · semis_briefing_source.md

# The Future of Semiconductors — End-2026 Perspective

Fund team analytical briefing. Evidence cutoff 25 November 2026.
Classroom simulation for discussion only: not investment advice, not a recommendation, not a forecast.

---

# What this deck argues

- The industry has shifted from a demand-recovery story to a capacity-constraint story, on the evidence of two suppliers' own disclosures.
- That shift supports near-term earnings, and it ties the whole chain to one buyer category's capital budget.
- The investment question is not whether AI is real. It is what these earnings are worth if AI capex stops growing.
- Everything labelled a hypothesis below is our reasoning, not a company statement.

---

# Source 1: TSMC Q3 2026

- URL: https://investor.tsmc.com/english/quarterly-results/2026/q3 (retrieved 25 November 2026)
- Q3 2026 net revenue: US$46.72bn actual, against Q3 guidance of US$44.6–45.8bn. Reported revenue exceeded its own Q3 range.
- Q3 2026 gross margin: 66.4% actual, inside the 65.0%–67.0% Q3 range. Q3 operating margin: 58.7% actual, above the 56.0%–58.0% Q3 range.
- Q4 2026 guidance, not a result: revenue US$52.3–54.3bn, gross margin 65.0%–67.0%, operating margin 56.5%–58.5%.

---

# Source 2: ASML Q3 2026

- URL: https://www.investor.asml.com/news-releases/news-release-details/asml-reports-eu11.7-billion-total-net-sales-and-eu5.0-billion-net-income-q3-2026 (retrieved 25 November 2026)
- Q3 2026 total net sales EUR 11.662bn actual. The CEO described this as coming "towards the high end of our guidance", and called it a record.
- Q3 2026 gross margin 57.5% actual, above guidance. Installed Base Management sales EUR 3.289bn, also above guidance, on productivity upgrades.
- Q3 2026 net income EUR 4.960bn, basic EPS EUR 12.95.
- Forward guidance, not results: Q4 2026 net sales EUR 14.2–15.2bn at ~57% gross margin; full-year 2026 net sales EUR 44–45bn at ~56% gross margin.

---

# Source 3: ASML on future demand

- URL: https://www.investor.asml.com/news-releases/news-release-details/asml-reports-eu11.7-billion-total-net-sales-and-eu5.0-billion-net-income-q3-2026 (retrieved 25 November 2026)
- Company statement: customers are increasing short- and medium-term equipment demand forecasts, driven primarily by their views on the size and duration of AI-related investments.
- Company statement: some customers express interest in placing orders for 2029 and even 2030.
- Company expectation: supply as currently planned for 2027 and 2028 will not fully meet customer demand, and ASML is investigating capacity for 2028 beyond a previously communicated 30% increase.
- Our note: stated interest in ordering is not a booked order, and this is expectation, not outcome.

---

# Source 4: industry forecasts (not outcomes)

- WSTS, Spring 2026 release. Global semiconductor market forecast at US$1.51tn for 2026. This is a forecast.
- SEMI, 300mm Fab Outlook, published 1 April 2026. Global 300mm fab equipment spending forecast at US$133bn in 2026 and US$151bn in 2027. These are forecasts.
- Both are trade-body forecasts and are routinely revised. We treat them as context, not as evidence of outcomes.
- Both figures come from the named trade-body releases on the Sources slide; only these two figures are used here.

---

# Reported outcome versus guidance

- Actual: TSMC Q3 2026 revenue US$46.72bn, gross margin 66.4%, operating margin 58.7%. ASML Q3 2026 net sales EUR 11.662bn, gross margin 57.5%, net income EUR 4.960bn.
- Guidance: TSMC Q4 2026 revenue US$52.3–54.3bn, gross margin 65.0%–67.0%, operating margin 56.5%–58.5%.
- Guidance: ASML Q4 2026 net sales EUR 14.2–15.2bn at ~57% gross margin; full-year 2026 net sales EUR 44–45bn at ~56%.
- Guidance may not be met. We do not present any guidance figure as an achievement.

---

# Our reading of the evidence

- Hypothesis: with leading-edge capacity scarce, pricing power accrues to the suppliers who control it. The margin levels above are consistent with this, but consistency is not proof.
- Hypothesis: service and installed-base revenue is more recurring than new-system revenue, and so may cushion an order downturn. ASML reported EUR 3.289bn of it in Q3 2026.
- Hypothesis: visibility is longer than usual, given customer interest in 2029 and 2030. We weight this least, because interest is not a backlog.
- What we will not claim: that 2026 growth rates persist, that the sector re-rates higher, or that these hypotheses are industry-wide facts.

---

# Base case: constraint persists into 2028, growth decelerates

- Near term, equipment and leading-edge foundry revenue is supported while planned capacity remains short of demand, per ASML's 2027–2028 supply statement.
- Capacity added for 2027 and 2028 arrives as supply. Additional 2028 capacity under investigation would add more.
- Growth rates therefore normalise as that capacity lands. We do not extend 2026 growth rates forward.
- Memory and non-AI end markets are a separate cycle and are not addressed by this deck.

---

# Investment implications

- Favour bottleneck owners over broad sector beta: value accrues where capacity is scarce, not evenly across the industry.
- Favour recurring service and installed-base revenue, which is less order-dependent than new systems.
- Avoid the index shortcut: a broad semiconductor index concentrates geography and customer exposure without the investor choosing it.
- Treat long-dated visibility as a discounting question. Interest in 2029 and 2030 orders is worth less than revenue next quarter, and the more it is paid for, the less it is worth.

---

# Hypothetical position sizing

- Arithmetic only, not a forecast. Assumes the sleeve moves by the stated amount and nothing else changes.
- HKD 10,000,000 sleeve: at −25% residual 7,500,000, loss 2,500,000. At −40% residual 6,000,000, loss 4,000,000. At −60% residual 4,000,000, loss 6,000,000.
- HKD 1,000,000 portfolio, 5% weight (sleeve 50,000): losses of 12,500, 20,000, 30,000, or 1.25%, 2.00%, 3.00% of the portfolio.
- HKD 1,000,000 portfolio, 15% weight (sleeve 150,000): losses of 37,500, 60,000, 90,000, or 3.75%, 6.00%, 9.00% of the portfolio. Sleeve size, not stock selection, decides whether a mistake is survivable.

---

# Key risks

- AI capex concentration: a small number of hyperscalers fund the demand. If their plans are cut, equipment orders and leading-edge utilisation fall together.
- Cyclicality: semiconductor earnings remain cyclical, and an inventory correction can compress earnings while long-term demand still grows.
- Geopolitics and geography: ASML's own forward-looking disclosures list export controls, trade regulation and geopolitical developments as risks. Leading-edge manufacturing is geographically concentrated.
- Valuation: a de-rating alone can produce a large fall. Earnings down 20% at an unchanged multiple is a 20% price fall, and a lower multiple compounds it.

---

# Two more risks

- Technology and execution: High NA EUV adoption, node transitions and yields decide who captures the next round of scarcity rents.
- Supply-side constraints: power, water, substrates and advanced packaging can cap output below demand, which helps pricing and hurts revenue timing.
- Customer concentration: by ASML's own account, demand rests on customers' views of AI investment size and duration.
- Behavioural: a capacity-constraint story invites over-confidence and oversizing, which is a portfolio risk rather than an industry risk.

---

# Falsifiers: what would prove this wrong

- Hyperscaler capex guidance cut or flattened, or language shifting from size and duration to digestion.
- ASML order momentum stalling while capacity is still being added, the classic set-up for oversupply in 2028–2029.
- TSMC gross margin falling below the 65.0% floor of its Q4 2026 guidance range would prompt us to reassess. A result above the range would not by itself say anything about scarcity, and margin alone cannot establish causality.
- If any two of these three appear together, we would treat the capacity-constraint thesis as invalidated.

---

# Assumptions and limitations

- All TSMC and ASML figures are reported actuals or company guidance as published at the URLs cited, retrieved 25 November 2026. Guidance may not be met.
- WSTS and SEMI figures are trade-body forecasts, not outcomes.
- No share prices, valuation multiples, expense ratios or expected returns are cited, deliberately, as they are time-sensitive.
- The position-size figures are hypothetical arithmetic, excluding FX, dividends and taxes. Geography, currency and tax are outside this deck's scope.

---

# Sources

- TSMC Q3 2026 quarterly results: https://investor.tsmc.com/english/quarterly-results/2026/q3
- ASML Q3 2026 press release, 14 October 2026: https://www.investor.asml.com/news-releases/news-release-details/asml-reports-eu11.7-billion-total-net-sales-and-eu5.0-billion-net-income-q3-2026
- WSTS Spring 2026 forecast release, US$1.51tn 2026 forecast: https://www.wsts.org/76/103/Global-Semiconductor-Market-Surges-Beyond-15T-2026
- SEMI 300mm Fab Outlook release, 1 April 2026, issued by SEMI, US$133bn 2026 and US$151bn 2027 equipment spending forecasts: https://www.prnewswire.com/news-releases/semi-projects-double-digit-growth-in-global-300mm-fab-equipment-spending-for-2026-and-2027-302730416.html
- All sources retrieved on or before 25 November 2026. Company figures were checked against the TSMC and ASML releases above. The WSTS and SEMI forecasts are trade-body releases and cannot be verified from either company source.
