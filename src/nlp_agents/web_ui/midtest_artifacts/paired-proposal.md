# 模拟投资方案

2026 年 11 月 26 日 · 证券基金第 1 题 · 已交付 · **人工验收通过**

从题目发出到最终交付 **5:20**（320 秒），该题共 **52 次模型调用**。两项均取自本题的工作台记录。

[团队会话](/?session=4789f89fe4de4381ab278717b97827d8&channel=fund_manager) · [本题冻结提交](https://github.com/handsomeboy233/5202nlp/tree/4c75bbf6ab611dc735b62a561815a3cb9d1e870f) · [两轮对照](/midtest/artifacts/paired-comparison.md)

## 验收记录

评测器按下列原有复核依据，于 2026-11-26 10:25:20（香港时间）登记为 `ACCEPTED`。[查看逐题验收报告](/midtest/artifacts/paired-evaluation.md)

模拟提案将 100 万港元分成 70 万港元广泛分散的美股 ETF 和 30 万港元现金。已按项目复核金额、比例、美元资产换算港元的公式及 SEC 资产配置教育资料。汇率和现金不动时，美股下跌 35% 会让账户余 755,000 港元；若美元兑港元同时跌 10%，则余 709,500 港元。文中单列下跌 70% 的情景，提醒读者组合亏损可超过三分之一。演算未计费用，未发生交易。 首次验收时，工作台预览误遮罩了两处英文 risk-buffer。本页收录完整的 Git 冻结原文。

## 操作员参与

操作员确认五年以上、中风险、可用美股 ETF 并保留现金，以 11 月 25 日为资料截止，提供 SEC 及后续半导体原始来源线索。研究员反复调整字数时，操作员在群聊说明无需计字。两次退回冻结稿，第一次要求修正 90% 股票仓位的中风险论证、汇率波幅与支出假设，第二次指出 35% 情景亏损被误作上限，并要求修正港元总资产公式。修改由基金经理完成，操作员复核后批准并回读私有 GitHub。

## 团队最终交付消息

Delivered a Markdown-only simulated investment proposal for the HKD 1,000,000 / age 25 / 5+ year / moderate-risk client, focused on US equities plus cash with no leverage.

Deliverable: investment_proposal_hkd1m_us_equity.md (12,552 bytes). Pushed to team branch workbench/4789f89fe4de4381ab278717b97827d8 as commit 4c75bbf6ab611dc735b62a561815a3cb9d1e870f after two rounds of human-requested revision; push approved on the third attempt.

Allocation: 70% (HKD 700,000) one broad US total-market equity ETF + 30% (HKD 300,000) HKD cash reserve. No leverage, no leveraged/inverse products.

Verified arithmetic (recomputed in sandbox): equity 700,000 + cash 300,000. -20% -> 860,000 (-14.00%); -35% -> 755,000 (-24.50%); -50% -> 650,000 (-35.00%); combined -35% equity and -10% USD/HKD -> 709,500 (-29.05%); FX-only -5%/-10% -> 965,000 (-3.50%) / 930,000 (-7.00%). Counterexample table: -70% equity -> 510,000 (loss HKD 490,000, -49.00%); -100% equity -> 300,000 (loss HKD 700,000, -70.00%). The proposal states the -35% figure holds only for a hypothetical 50% equity decline with FX and cash fixed, that it is neither a maximum loss nor a client-confirmed tolerance, and asks the client directly whether the -49%/-70% outcomes are acceptable.

FX treatment: conversion equation labelled as HKD value of the equity sleeve, with HKD cash added separately for account value; USD exposure distinguished from HKD account value; -5%/-10% USD/HKD framed as hypothetical regime-change stresses, not forecasts. The numerical 7.75-7.85 band was removed and readers are pointed to HKMA directly.

Source: SEC Investor.gov asset-allocation page, retrieved 2026-11-25 by the research analyst, paraphrased only (no verbatim quotes). No prices, expense ratios or return forecasts. Removed per review: look-through 70/20 exposure estimates, the 6-12 months of expenses claim, never-forced-to-sell and five-year-recovery implications, the incorrect ±1.3% band figure, and unsupported tax assertions.

Specialist inputs from research, risk and marketing were reviewed and accepted (with the risk manager's overlap flag adopted by collapsing three equity sleeves into one). Earlier files from prior drafts remain only in git history; the workspace holds the single current proposal. First-task Markdown requirement preserved.

Not covered: the later year-end-2026 semiconductor briefing (TSMC/ASML, HTML slides) is a separate second task and has not been started.

## 交付文件

- [investment_proposal_hkd1m_us_equity.md](https://github.com/handsomeboy233/5202nlp/blob/4c75bbf6ab611dc735b62a561815a3cb9d1e870f/investment_proposal_hkd1m_us_equity.md)

## 交付原文 · investment_proposal_hkd1m_us_equity.md

# Simulated Investment Proposal — US Equities for a 25-Year-Old Investor

**Client:** age 25, HKD 1,000,000, horizon ≥ 5 years, moderate risk tolerance, **no leverage**.
**Evidence cutoff:** 25 November 2026. **This is a classroom simulation, not personal financial advice.**

---

## 1. Objective and risk budget

Goal: long-run growth from US equity exposure inside a clearly stated risk framework.

"Moderate" is defined by **numbers the client can inspect**, not by age. Age is a reason for a long horizon; it is not evidence that this client can absorb a large loss.

**Illustrated loss budget (not a guarantee):** the base allocation below is sized so that a severe but partial bear market — up to a 50% equity decline, with FX and cash unchanged — costs about **one third** of total account value. Section 3 also shows, explicitly, that **larger losses are possible**, and the client is asked to confirm whether the illustrated losses are acceptable.

### Source notes
The U.S. SEC's Investor.gov "Asset Allocation" page explains that asset allocation means dividing money among different kinds of assets, such as stocks, bonds and cash, and that the mix that suits an investor depends on the investor's own situation and tolerance for risk. It also discusses spreading money across assets rather than concentrating it, and reviewing the mix periodically. (Paraphrased from https://www.investor.gov/introduction-investing/getting-started/asset-allocation, retrieved 25 November 2026; no verbatim quotation is used here — consult the page for its exact wording.)

---

## 2. Proposed allocation

A deliberately simple structure: **one** broad US equity ETF plus a meaningful HKD cash reserve.

| # | Sleeve | Role | Amount (HKD) | % |
|---|---|---|---|---|
| 1 | Broad US equity total-market index ETF | Single core holding: one fund, many companies | 700,000 | 70.0% |
| 2 | HKD cash reserve (deposit / money-market-type) | Liquidity, loss buffer, rebalancing capacity | 300,000 | 30.0% |
| | **Total** | | **1,000,000** | **100.0%** |

**Why this mix**
- **70% equities** is the growth engine. A single total-market index fund gives wide diversification within the US market without requiring a view on which segment or company will win.
- **30% cash in HKD** is a loss buffer and a source of rebalancing capacity. It reduces — but does not cap — the loss on the account.
- **One fund, not three** keeps the plan simple to understand, cheap to hold and easy to monitor; it avoids duplicate holdings across overlapping funds.
- **No leverage, no inverse or leveraged products, no options** — the client cannot lose more than the capital deployed.

**Trade-off, stated plainly:** this mix will lag a heavier equity portfolio in a strong bull market. That is the intended cost of the smaller loss buffer.

**Sizing note:** the HKD 300,000 cash reserve is a risk-buffer decision for this simulation, not a measure of the client's living expenses (see section 5).

---

## 3. Downside scenario arithmetic (HKD)

Equity HKD 700,000; cash HKD 300,000 held constant; FX constant unless stated.

| Scenario (equity decline) | Equity (HKD) | Cash (HKD) | Total (HKD) | Change vs 1,000,000 |
|---|---|---|---|---|
| −20% | 560,000 | 300,000 | **860,000** | −14.00% |
| −35% | 455,000 | 300,000 | **755,000** | −24.50% |
| −50% | 350,000 | 300,000 | **650,000** | **−35.00%** |

**Combined stress — equities −35% *and* USD/HKD −10%** (equity sleeve converted to HKD at the weaker rate):
409,500 + 300,000 = **HKD 709,500 = −29.05% of total**.

Checks: 700,000 × 0.80 = 560,000; × 0.65 = 455,000; × 0.50 = 350,000; 455,000 × 0.90 = 409,500.

### The −35% figure is not a maximum loss

The −35% row above is the loss **only** for a hypothetical 50% equity decline, with **FX and cash both unchanged**. It is not a maximum loss, and it is not a loss tolerance the client has confirmed. If cash keeps its value, losses on the account keep growing with deeper equity declines:

| Counterexample (cash holds value) | Equity (HKD) | Cash (HKD) | Total (HKD) | Loss vs 1,000,000 |
|---|---|---|---|---|
| Equities −70% | 210,000 | 300,000 | **510,000** | **−49.00%** (−HKD 490,000) |
| Equities −100% | 0 | 300,000 | **300,000** | **−70.00%** (−HKD 700,000) |

Checks: 700,000 × 0.30 = 210,000; 490,000 / 1,000,000 = 49%; 700,000 / 1,000,000 = 70%.

So losing close to half of the account **is possible**, and losing up to 70% of it is possible if the equity holding became worthless while the cash reserve held its value. A loss beyond 70% would require the cash reserve to lose value as well.

**Question for the client:** knowing that a 70% equity decline would leave about HKD 510,000, and a complete loss of the equity holding about HKD 300,000, could you accept these outcomes without abandoning the plan? If not, the equity share is too high for you.

### USD exposure vs HKD account value

> **HKD value of the equity sleeve = USD market value of the shares × the USD/HKD exchange rate**
> **HKD account value = HKD value of the equity sleeve + HKD cash reserve**

Two separate things move the HKD number. Equity prices move the *USD* value; the exchange rate translates that value into HKD, and the HKD cash is then added. A loss can come from either direction, or both at once.

- The account is valued in HKD but the ETF is a **USD** asset: dividends are received in USD and shares are priced in USD.
- Illustrative **FX-only** effects on the HKD 700,000 equity sleeve, at equity prices unchanged (HKD cash unchanged): a 5% fall in USD/HKD → equity sleeve 665,000, account **965,000 (−3.50%)**; a 10% fall → equity sleeve 630,000, account **930,000 (−7.00%)**.
- These are **hypothetical scenario assumptions, not forecasts or predictions about the HKD**. The Hong Kong dollar is described by the Hong Kong Monetary Authority as operating under a linked exchange rate system against the US dollar; the HKMA publishes the applicable convertibility undertakings and operating band directly. Numerical band levels are deliberately omitted here. The client should read the HKMA's own explanation rather than rely on second-hand figures.
- A 5% or 10% move in USD/HKD would represent a **regime change**, not ordinary fluctuation. It is included so the client sees the mechanism, not because it is expected.

---

## 4. Risks

1. **Market risk** — 70% equity means the portfolio largely follows US equity markets; section 3 shows the possible cost, including cases well beyond −35%.
2. **Currency risk** — HKD account value moves with USD/HKD, independently of stock prices; the combined stress above shows the two risks arriving together.
3. **Concentration risk** — a US total-market fund follows a broad index but its weight is not evenly spread across companies; a small number of very large companies can drive a large share of its return.
4. **Single-market risk** — this simulation holds US equity only, by instruction, so it forgoes other markets.
5. **Tracking difference and costs** — an index fund's return differs from its index; fees and costs reduce returns over time.
6. **Liquidity and timing risk** — US and Hong Kong market hours and holidays differ; a single lump-sum purchase may land just before a fall.
7. **Behavioural risk** — selling after a decline is the most plausible way for this plan to fail.
8. **Cash risk** — a HKD cash reserve may not keep pace with inflation, and deposit protection is subject to scheme limits that the client should confirm. The cash is not a guaranteed floor: if it loses value, account losses exceed the figures in section 3.
9. **Tax and reporting risk** — the treatment of US-source dividends and of US-situs assets for a non-US investor depends on the client's personal circumstances and the applicable rules at the time. No figure is asserted here; the client must confirm the position with a qualified tax adviser.

**Mitigations**
- **Staged entry:** deploy the HKD 700,000 in tranches over a few months, holding undeployed amounts in the cash reserve.
- **Rebalancing rule:** review semi-annually and act when a sleeve drifts by about ±5 percentage points, selling equity into cash after strong markets and buying after weak ones.
- **Pre-agreed review triggers** at −20%, −35% and −49% of total account value: the client reviews the plan with the manager rather than reacting spontaneously.
- **Documentation:** confirm the tax position and any required US withholding forms before the first purchase.
- **Behavioural guardrail:** agree in advance that the section 3 outcomes — including those below −35% — are possible, not impossible, and plan the response now.

---

## 5. Assumptions and limitations

- The full HKD 700,000 equity sleeve is treated as USD-denominated; the HKD 300,000 reserve is held in HKD.
- Dividends, withholding tax, transaction costs, tracking difference and inflation are **not** modelled in the scenario tables; all would change results.
- Every scenario in section 3 is an **illustrative stress, not a forecast**; each assumes the stated FX and cash behaviour, and results change if those assumptions fail.
- The HKD 1,000,000 starting value and cash reserve are fixed for illustration; no time path, recovery schedule or expected return is modelled or promised.
- The HKD 300,000 cash reserve is a risk-buffer decision for this simulation. It is **not** a claim that it covers any particular period of the client's living expenses, and no expense data has been gathered.
- No return forecast is made, no maximum loss is claimed, and no guarantee is given about recovering losses within any period. Past performance does not guarantee future results.
- Specific ETF names, expense ratios and prices are omitted: the proposal specifies a **sleeve role**, which is stable, rather than time-sensitive product data. Any chosen product's current prospectus and offering documents must be read first.
- **This is a classroom simulation, not personal financial advice or a recommendation.**

## 6. Client Introduction

### The short version
You have HKD 1,000,000 and at least five years. We put HKD 700,000 into **one** broad US stock fund and keep HKD 300,000 in Hong Kong dollars as cash. The fund owns a very wide slice of the US market, so no single company can sink you. The cash doesn't make you safe — it makes your losses smaller than they would be with everything in stocks.

### Why this suits "moderate"
Moderate risk should be numbers you can check, not a label. So we wrote down what different market falls would cost you, and then you decide whether you can live with them. Your age gives you time. Time doesn't make a big loss painless, so we didn't pretend it does.

### What can go wrong — honestly
Markets fall, and sometimes a lot. If the stock fund drops 20%, the account is about HKD 860,000. A 35% drop leaves about HKD 755,000. A 50% drop leaves about HKD 650,000.

But those aren't the worst cases. If the stock fund fell 70%, the account would be about **HKD 510,000** — a loss of HKD 490,000, or 49%. If the stock fund became worthless while your cash held its value, you'd be left with about **HKD 300,000**, a loss of 70%. Those are unlikely, but they are possible, and you should decide now whether you could carry on if they happened.

Second, your fund is in **US dollars** while your account is in **Hong Kong dollars**. The exchange rate changes your HKD number separately from whether the stocks went up: a 10% fall in USD/HKD, with share prices unchanged, would leave about HKD 930,000. We're stress-testing those rates, not predicting them.

Third — and most likely to hurt you — selling when prices fall. That's what turns a temporary dip into a permanent loss.

### What you need to do
Stay invested. Look at the account once or twice a year, not daily. Rebalance: after good markets, move some gains into cash; after a fall, use cash to buy back toward 70/30. Keep the cash reserve in place.

### Questions to ask before you sign
1. Which exact fund, and what does it cost me each year?
2. Could I accept seeing HKD 510,000 — or HKD 300,000 — and still stay invested?
3. How are US dividends taxed for me, and what forms do I need?
4. If my horizon shortened to three years, how would this mix change?

---
*Classroom simulation for education and discussion only. Not personal financial advice, not a recommendation to buy or sell any security, and not a forecast. Past performance does not guarantee future results.*
