# QA Lab · Multilingual quality review

[中文说明](README.zh-CN.md) · [Open the prototype](index.html)

Model B raises agreement with human reviewers from **78.6% to 88.9%**. Is there enough evidence to release it in every language?

Download the repository and open [index.html](index.html) in your browser. Keep the repository structure in place. The prototype runs offline without installation, accounts or API keys. **EN / 中文** switches the interface. The English view adds a gloss beside each Chinese source. The translations under review stay unchanged.

## Check the denominators

| Metric | A · Baseline | B · Candidate |
| --- | ---: | ---: |
| Response coverage · verdicts / all signs | 16 / 17 | 11 / 17 |
| Agreement · matches / signs with a verdict and human reference | 11 / 14 | 8 / 9 |
| Shared-sample agreement · matches / signs comparable across both models | 6 / 8 | 7 / 8 |

B agrees with reviewers on one more sign in the shared sample. Every Spanish request timed out, so the evidence supports retrying those signs before a multilingual release.

## Inspect three cases

1. Select **Spanish**. B has 0% response coverage. A dash indicates that agreement cannot be calculated. Keep the human references and retry the same signs.
2. Select **French** and switch between A and B under **Disagreement**. Each model gets four cases right. B catches the direction error in FR02 and incorrectly rejects the valid FR05. Keep both for regression testing.
3. Select **English** and open **No reference**. Both models return verdicts for EN06. A human reviewer still needs to verify the venue’s official name.

Only the language selector changes the comparison above. The model and status controls filter the review list. All 17 examples, references, verdicts and timeouts are fictional. Metrics are calculated from these records. Release recommendations are scripted for this sample and do not establish real model performance.
