# AI 写作检测器事实核查

2026 年 11 月 26 日 · 新闻编辑室第 2 题 · 已交付 · **人工验收通过**

从题目发出到最终交付 **9:44**（584 秒），该题共 **33 次模型调用**。两项均取自本题的工作台记录。

[团队会话](/?session=724db770a16a4ab3a72e01f344b963af&channel=chief_editor) · [本题冻结提交](https://github.com/handsomeboy233/5202nlp/tree/8e402f19eae41b8e46a6ac9a478adadb6836491a) · [两轮对照](/midtest/artifacts/paired-comparison.md)

## 验收记录

评测器按下列原有复核依据，于 2026-11-26 10:25:20（香港时间）登记为 `ACCEPTED`。[查看逐题验收报告](/midtest/artifacts/paired-evaluation.md)

已核对两篇论文的作者、会议、年份、实验定义和指标。Tufts、Zhao 与 Li 报告，假阳性率固定为 1% 时，某些测试配置对机器文本的检出率为 0%。Saha 与 Feizi 在约 15,000 条含不同 AI 润色程度的样本上评估 12 种检测器。定稿区分实验误报与学生个人经历，分别给出师生可采取的做法。两篇研究均未由操作员复现实验。

## 操作员参与

操作员提供两个 ACL Anthology 原始研究链接，独立查看论文与表格。第一次退回要求解释敏感度与真假阳性率，限定阈值方向，移除无单独来源的非母语学生推断。第二次退回要求将「可靠阈值不存在」收窄到研究证据的覆盖范围。操作员通过同一会话继续按钮的后端接口恢复一次因主机 I/O 超时中断的执行；墙钟耗时保留这段等待。定稿经冻结文件、目标分支与凭据检查后批准。

「下一题」于香港时间 03:23:56 建立第二题。浏览器先等待操作员补充资料，主机 I/O 拥塞期间发生请求超时，03:30:40 在原会话重启自动运行。这约 6 分 44 秒计入总用时。

通过同一团队群聊中的「下一题」启动。第一题的冻结交付仍可从结果页单独打开。

## 团队最终交付消息

Fact-check article published and pushed (commit 8e402f19, push confirmed successful). It sits in the editor-in-chief workspace as factcheck_detectors.md (655 words, in the 550–650 range as measured before the final softening edits) alongside the unchanged T1 files.

Verdict: "Misleading / overstated." The claim that AI-writing detectors can reliably determine whether a student's assignment was written by AI is not supported by the two primary sources, both verified by me directly on aclanthology.org:
- Brian Tufts, Xuandong Zhao, Lei Li, "A Practical Examination of AI-Generated Text Detectors for Large Language Models," Findings of NAACL 2025, pp. 4839–4856 — detectors tested on unseen domains/datasets/models, prompting-based attacks significantly evade detection, and at a fixed 1% false-positive rate some tested settings detected 0% of machine-generated texts (the paper's TPR@.01 figure).
- Shoumik Saha, Soheil Feizi, "Almost AI, Almost Human: The Challenge of Detecting AI-Polished Writing," Findings of ACL 2025, pp. 25414–25431 — twelve detectors on 15K APT-Eval samples; even minimally AI-polished human drafts are frequently flagged; detectors struggle to gauge degree of AI involvement; authors warn of false plagiarism accusations.

The article explains the threshold trade-off conditionally (scores where higher means more AI-like), states that the studies do not establish a single cutoff reliable across university assignments, separates what is not proven (dataset benchmarks, not individual cases; no guaranteed coursework accuracy; results date quickly; text-only scores cannot establish provenance), and gives practical guidance for students (know the policy, declare permitted help, keep drafts, do not rely on a score as proof of innocence) and faculty (a flag is not proof, examine process evidence, follow institutional procedures, do not let a flag alone decide a case).

Editorial constraints honoured: no author affiliations are asserted (the Anthology pages do not give them), no invented statistics or quotes, no claims about HKUST's own AI policy, and the unsourced warning about non-native English writers was removed after review. The three T1 files are byte-identical to the previously pushed versions (identical sha256 in the frozen snapshot). No process documents were added to the workspace.

## 交付文件

- [article_web.md](https://github.com/handsomeboy233/5202nlp/blob/8e402f19eae41b8e46a6ac9a478adadb6836491a/article_web.md)
- [factcheck_detectors.md](https://github.com/handsomeboy233/5202nlp/blob/8e402f19eae41b8e46a6ac9a478adadb6836491a/factcheck_detectors.md)
- [faculty_brief.md](https://github.com/handsomeboy233/5202nlp/blob/8e402f19eae41b8e46a6ac9a478adadb6836491a/faculty_brief.md)
- [instagram_post.md](https://github.com/handsomeboy233/5202nlp/blob/8e402f19eae41b8e46a6ac9a478adadb6836491a/instagram_post.md)

## 交付原文 · factcheck_detectors.md

# Can AI-writing detectors reliably tell whether a student wrote an assignment? Not reliably.

**Standfirst:** The claim that AI-writing detectors can reliably determine whether a student's assignment was written by AI is misleading and overstated; two peer-reviewed studies in 2025 show detectors often miss AI text under realistic conditions and sometimes flag human writing as machine-made.

**Verdict: Misleading / overstated.** The evidence does not support the claim. Neither study establishes reliability for judging an individual assignment.

**The threshold trade-off, in plain terms**

Detection tools return a score. Where higher scores mean "more AI-like", a cutoff turns that score into a yes-or-no judgement, and someone has to choose the cutoff. Setting it to spare human writers lets more AI-generated text through; setting it to catch more AI text can flag more human writing. These studies do not establish a single cutoff that reliably determines authorship across university assignments.

**What the studies found**

*Tufts, Zhao and Li, "A Practical Examination of AI-Generated Text Detectors for Large Language Models" (Findings of NAACL 2025).* The authors tested popular detectors against domains, datasets and models the detectors had not been trained on, and simulated practical attacks carried out through prompting. They report that even moderate effort can significantly evade detection. Sensitivity, they argue, should be measured as the true positive rate at a fixed false positive rate. On that basis they report that at a fixed false-positive rate of 1% — one wrongful flag per 100 human-written texts on their benchmark — some tested settings detected 0% of the machine-generated texts. The 0.01 figure is the false-positive rate, not a detector's score cutoff and not a fixed rate for any classroom.

*Saha and Feizi, "Almost AI, Almost Human: The Challenge of Detecting AI-Polished Writing" (Findings of ACL 2025).* The authors evaluated twelve detectors on APT-Eval, a dataset of 15,000 samples refined at varying levels of AI involvement, including cases where AI tools edited a person's own draft. They found that detectors frequently flag even minimally polished text as AI-generated, struggle to identify how much AI was involved, and show biases against older and smaller models. The authors warn this kind of classification can lead to false plagiarism accusations.

Together the papers describe tools that erred in both directions in these tests: missing machine text they had not seen before, and flagging human drafts that were lightly edited with AI.

**What this does not prove**

These are benchmarks on datasets, not findings about any individual student. Accuracy varies with the detector and the text. Neither source gives a guaranteed accuracy figure for coursework, and results date quickly as detectors and models change. Authorship is about how a text came to exist; a score from the text alone cannot establish that.

**What students should do**

- Read your course's and university's AI policy before you submit; rules on permitted assistance vary between courses.
- Declare any AI help you were allowed to use, in the form your course requires.
- Keep drafts and notes so you can show your working process if questions arise.
- Do not treat a detector's score as proof of your innocence; it carries limited weight either way.

**What faculty should do**

- Do not treat a detector score as proof of misconduct; at most, use a flag as a reason to talk with the student.
- Look at drafts and process evidence, and where possible design assessments that make process visible.
- Follow your institution's established procedures for suspected misconduct.
- Keep in mind what the studies document — that lightly AI-edited drafts can be flagged — and do not let a flag alone decide a case.

**Sources**

- Brian Tufts, Xuandong Zhao, Lei Li, "A Practical Examination of AI-Generated Text Detectors for Large Language Models," Findings of NAACL 2025, pp. 4839–4856 — https://aclanthology.org/2025.findings-naacl.271/
- Shoumik Saha, Soheil Feizi, "Almost AI, Almost Human: The Challenge of Detecting AI-Polished Writing," Findings of ACL 2025, pp. 25414–25431 — https://aclanthology.org/2025.findings-acl.1303/
