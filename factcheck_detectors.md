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
