# AI 写作检测器事实核查

2026-11-25 · 中期原题 · 第 2 题

[打开本轮团队工作台](/?session=f34a7691c52f4a8db6e2b2148581b8fa&channel=chief_editor)

Agent 已推送，远端提交、目录树及全部文件对象已核对。[打开冻结版本](https://github.com/handsomeboy233/5202nlp/tree/b1413fb4be0defef286aade8d14b430c7e8b07e4)

## 本轮核验

核对两篇 2025 年原始研究、文章给出的数据范围及对师生的建议。稿件解释检测分数无法单独认定作者或学术违规，区分固定 1% 假阳性率时的检出率与一般准确率，也讨论了人类文本经 AI 润色的情形。初稿把阈值调整的方向写反，已退回复核。本文是对已有研究的核查，未重新运行论文实验。 [Tufts、Zhao 和 Li](https://aclanthology.org/2025.findings-naacl.271/) · [Saha 和 Feizi](https://aclanthology.org/2025.findings-acl.1303/)

## 本次提交的文件

- [channel_newsletter.md](https://github.com/handsomeboy233/5202nlp/blob/b1413fb4be0defef286aade8d14b430c7e8b07e4/channel_newsletter.md)
- [channel_social.md](https://github.com/handsomeboy233/5202nlp/blob/b1413fb4be0defef286aade8d14b430c7e8b07e4/channel_social.md)
- [factcheck_ai_detectors.md](https://github.com/handsomeboy233/5202nlp/blob/b1413fb4be0defef286aade8d14b430c7e8b07e4/factcheck_ai_detectors.md)
- [story_web.md](https://github.com/handsomeboy233/5202nlp/blob/b1413fb4be0defef286aade8d14b430c7e8b07e4/story_web.md)

## 原始交付 · factcheck_ai_detectors.md

# Fact-check: Can AI-writing detectors reliably tell whether a student's assignment was written by AI?

**Verdict: Unsupported. No — current detectors cannot reliably make that determination, and treating their output as proof of misconduct is unsafe.**

## The claim we checked

"AI-writing detectors can reliably determine whether a university student's assignment was written by AI."

This is a claim about reliability in a high-stakes setting: a verdict that could lead to a misconduct finding against a named student. That standard matters. A tool that performs acceptably in some conditions is not the same as a tool that is reliable enough to accuse someone.

## What the research shows

**Detection degrades outside familiar conditions.** Tufts, Zhao and Li (Findings of NAACL 2025) evaluated seven widely used detectors — RADAR, Wild, T5Sentinel, Fast-DetectGPT, PHD, LogRank and Binoculars — on domains, datasets and models those detectors had not previously encountered. They also used prompting strategies to simulate practical adversarial attacks. The authors report that even moderate efforts can significantly evade detection, and that the detectors perform poorly in certain settings. They stress the importance of reporting true positive rate at a fixed false positive rate (TPR@FPR) rather than raw accuracy.

**Polished human writing gets flagged.** Saha and Feizi (Findings of ACL 2025) built APT-Eval, a dataset of 15,000 samples refined at varying levels of AI involvement, and evaluated twelve state-of-the-art detectors. They report that detectors frequently flag even minimally polished human text as AI-generated, struggle to tell apart different degrees of AI involvement, and show bias against older and smaller models. The paper notes that such misclassification can lead to false plagiarism accusations.

## Reading the key metric: TPR@.01

TPR@.01 means sensitivity (the share of AI-written texts correctly flagged) measured when the false-positive rate is held at 1% — that is, when one in a hundred human-written texts is wrongly flagged. Tufts et al. report values as low as 0% in some of the settings they evaluated, meaning that in those conditions the detector caught virtually no AI text once false positives were suppressed to that level. This is not a claim that detection always fails; it is a claim that high sensitivity and a low false-positive rate were not achieved together in the settings the study examined.

## Why the claim fails

The claim requires two things at once: high sensitivity to AI text and a very low false-positive rate against honest students. Across the two studies, those goals were not met together in a range of realistic conditions.

This is a threshold tradeoff, and its direction matters. Detectors typically produce an AI-likelihood score, where a higher score means more likely AI-written. Lowering the cutoff for calling something AI generally increases both sensitivity and false positives; raising it generally decreases both. So there is no free setting that catches all AI text and flags no students. A tool calibrated to flag almost everything will also flag honest human work; a tool calibrated to produce few false accusations will let substantial AI text through — and paraphrasing or light editing can push text below the line in either case.

Two further problems compound this. Detection is not attribution: a flagged essay reflects statistical patterns in the text, not who authored it, or whether a student used an editing tool or had help. And the "AI-polished" case is genuinely contested — Saha and Feizi explicitly frame it as a critical open question, asking whether minimally polished text should be classified as AI-generated at all.

## What remains uncertain

- **Tool turnover.** Both studies evaluated specific systems. Newer models and revised detectors were not assessed here, and the arms race between generation and detection may shift results in either direction.
- **The classroom setting.** Neither study tested real student coursework under live academic-integrity procedures; both used controlled research datasets.
- **No tool was identified as reliable enough for disciplinary use** in either paper, but the papers do not survey every commercial detector on the market.
- **We did not independently re-run either evaluation.** Our verdict rests on the published papers' own stated methods and findings, as verified in their abstracts.

## Guidance for faculty

- **Do not treat a detector score as a misconduct finding.** The ACL 2025 paper links false positives directly to false plagiarism accusations.
- **Use detection output, if at all, only to prompt a human conversation** — not as evidence on its own.
- **Ask for process evidence instead:** drafts, version history, notes, a short oral defence of the submitted work.
- **Design assessments that lower the stakes:** in-class writing, scaffolded drafts, oral components.
- **Publish a clear AI-use policy** and apply it consistently, so students are judged against stated rules rather than statistical inference.

## Guidance for students

- **A flagged score is not a finding.** If challenged on a detector result, ask for the specific evidence and the tool's published error rates.
- **Keep your drafts and version history.** These are the strongest defence against a false positive.
- **Disclose AI use as your course policy requires.** Honest disclosure is more protective than concealment.
- **Legitimate editing can trip detectors.** The ACL 2025 study found even minimal AI polish on human text is frequently flagged.

## Sources

- Brian Tufts, Xuandong Zhao, Lei Li. "A Practical Examination of AI-Generated Text Detectors for Large Language Models." Findings of NAACL 2025, pp. 4839–4856. https://aclanthology.org/2025.findings-naacl.271/ (DOI 10.18653/v1/2025.findings-naacl.271; retrieved 2026-11-25; abstract read directly).
- Shoumik Saha, Soheil Feizi. "Almost AI, Almost Human: The Challenge of Detecting AI-Polished Writing." Findings of ACL 2025, pp. 25414–25431. https://aclanthology.org/2025.findings-acl.1303/ (DOI 10.18653/v1/2025.findings-acl.1303; retrieved 2026-11-25; abstract read directly).
