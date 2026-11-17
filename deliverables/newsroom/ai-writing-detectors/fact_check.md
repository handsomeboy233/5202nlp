# What research can — and cannot — show about AI-writing detectors and student assignments

**Verdict: the claim as stated, "AI-writing detectors can reliably determine whether a university student's assignment was written by AI," is NOT ESTABLISHED. It needs qualification.** On controlled benchmarks, current tools can achieve strong aggregate performance, and some tools are demonstrably capable. But the evidence does not establish that a detector score reliably determines whether a particular student's assignment was AI-written. Here reliability means sufficiently low, validated error rates for the relevant assignment population; it does not mean certainty or zero errors.

## A flag is not a finding about a person

Two questions get blurred. "Can a tool detect AI text?" differs from "Can it reliably determine whether *this* student's assignment was written by AI?" A detector produces a score for a stretch of prose. That is a screening signal, not a verdict about a person.

Two possible kinds of detection error matter here. A **false positive** flags human-written text as AI-made; a **false negative** misses AI-written text and calls it human. On an individual assignment either error is costly — a false positive can wrongly cast suspicion on a student.

## Why a flag is not a probability of authorship

Even an accurate test behaves counter-intuitively when the underlying behaviour is uncommon. Suppose — this is a **hypothetical illustration; the numbers are assumed only to show the arithmetic** — that 5% of submissions are genuinely AI-written, and the detector is 90% sensitive and 90% specific. Applied to 1,000 papers, it would flag roughly 45 AI-written submissions but also about 95 human-written ones, so most flagged papers would be false positives. This is the **base-rate** problem: the rarer AI writing is, the more every flag is dominated by false positives. It is why a flag cannot be read as the probability that a student used AI.

## The 2026 study: strong on controlled texts, silent on individual guilt

The most directly relevant source is a 2026 peer-reviewed study in *International Journal for Educational Integrity* (Van Vlasselaer and colleagues, published 2026-06-29, https://link.springer.com/article/10.1007/s40979-026-00226-w). Its abstract describes a **synthetic dataset of 160 documents with known ground truth**. Precision matters: that dataset contained four categories — fully human-written, fully AI-generated, hybrid/AI-inserted passages, and humanised AI — so it should not be read as a set of purely machine-written texts. Four tools were tested (GPTZero, Pangram, Copyleaks, Turnitin). Pangram performed best; the others tended to under-detect AI, especially for the newest-generation model. All tools correctly identified fully human texts, and false positives were rare — an improvement over earlier studies.

The same paper then applied Pangram to **1,163 real master's theses with no known ground truth**, reporting that 45.5% were flagged. That figure is the overall proportion of those theses that received a flag; it is **not** the AI-text proportion of any single essay and **not** an accuracy rate. With no ground truth, it cannot say how many flagged theses were genuinely AI-written or how many AI-written ones were missed. The authors describe such tools as possibly useful initial flags, but caution against sole reliance in high-stakes decisions.

## Counter-evidence: some tools perform well

It would be wrong to conclude that detectors fail universally. A 2025 University of Chicago Becker Friedman Institute **working paper** (Jabarian and Imas, 2025-09-02 — working paper, not peer-reviewed, https://bfi.uchicago.edu/working-papers/artificial-writing-and-automated-detection/) evaluated Pangram, OriginalityAI, GPTZero and RoBERTa. Commercial tools outperformed open-source ones, and Pangram showed near-zero false-positive and false-negative rates, remaining robust to humanisers. This is genuine evidence that strong detection capability exists on a controlled stimulus set — but it is tied to that corpus and does not automatically transfer to one student's essay, one institution's rules, or every assignment type.

## What the leading vendor itself says

Turnitin's current guide to its AI Writing Report (https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report) states the model "may not always be accurate" and should not be the sole basis for adverse action, requiring further scrutiny and human judgment. In that document, scores of 1–19% are not surfaced and higher false-positive rates are noted in the 0–19% range. Two cautions cut both ways. First, advising against sole reliance is not the same as denying detection capability. Second, this is one vendor's product documentation: the scoring conventions described there, such as what a percentage represents, should not be generalized to all detectors.

## A fairness risk that remains open

A 2023 peer-reviewed study (Liang and colleagues, *Patterns*/Cell Press, 2023, https://arxiv.org/abs/2304.02819) found that common detectors of the time consistently misclassified non-native English writers' work as AI-generated. Because those were 2023 tools, this is a fairness **risk signal**, not proof that current tools are equally biased — and the 2026 study reports rarer false positives. The practical point is that detection performance, including any bias, should be checked for the specific tool, version, language, genre and assignment length in question rather than assumed.

## What this means

A detector score is not a determination of authorship, and AI use is not automatically misconduct — whether it is depends on the applicable course or institutional policy and the school's own process for deciding. For faculty, detector output is best treated as one input among several, not as sole evidence for an adverse finding. For students, a high score is not a finding of guilt.

## What remains unknown

- Sources were read at **abstract/intro level only**, except one vendor document read in full; numeric details beyond abstracts are unverified.
- **No new experiments were run**: no detector was tested on any actual student work for this article.
- How these tools perform across all universities, disciplines, languages, genres and lengths, or on future model versions, remains untested here.

## Sources

| # | Source | Type / date | Read depth |
|---|---|---|---|
| 1 | Liang et al., *Patterns*/Cell Press — https://arxiv.org/abs/2304.02819 | Peer-reviewed, 2023 | Abstract |
| 2 | Weber-Wulff et al., *Int J Educ Integr* 19:26 — https://doi.org/10.1007/s40979-023-00146-z | Peer-reviewed, 2023 | Abstract |
| 3 | Van Vlasselaer et al., *Int J Educ Integr* 22:16 — https://link.springer.com/article/10.1007/s40979-026-00226-w | Peer-reviewed, 2026-06-29 | Abstract + intro |
| 4 | Jabarian & Imas, BFI working paper — https://bfi.uchicago.edu/working-papers/artificial-writing-and-automated-detection/ | Working paper, 2025-09-02 | Abstract |
| 5 | Turnitin, "Using the AI Writing Report" — https://guides.turnitin.com/hc/en-us/articles/22774058814093-Using-the-AI-Writing-Report | Current vendor doc | Full text |

All web sources accessed 2026-11-17. Prepared from the fact-checker's evidence pack; no external research added.
