# Should Portuguese enter a pilot? · 葡语可以试点吗？

[Open release review](https://rita020903.github.io/AI-QA-Lab/?lang=en) · [评审工作台](https://rita020903.github.io/AI-QA-Lab/?lang=zh) · [Reproduce / 复算](../evaluate_product.py)

**One shared sign, two wrong decisions.** Select Targeted review and Portuguese. Both A and B rejected the same valid sign. The old rule counted zero regressions and allowed a pilot. The new decision form explains why this requires more evidence. Try German in regular sampling across all batches to see a supervised shadow trial that qualifies.

**两版一起错，退步数仍为零。** 选「专项复核 → 葡萄牙语 → 记录决策」。两版都误杀了唯一可比样本，现要求补充证据。切回常规抽检、全部批次，德语符合人工复核的影子试点条件。保存建议不会发布模型。

## Decision checks · 试点决策

The [old eligibility test](https://github.com/Rita020903/AI-QA-Lab/blob/fe69065/qa/release.py#L19-L27) required a shared example, no regression and no false approval. I ran both policies on the same eight deliberately selected scopes. The expected outcome is a product requirement for this demo. It does not estimate production accuracy.

| Scope / 样本 | Previous / 原提名 | Current / 现提名 | Why / 判断依据 |
| --- | --- | --- | --- |
| Regular DE / 常规德语 | Yes | Yes | Both outcomes, critical rejection, no regression / 含关键错译拒绝和通过 |
| Regular PT, JA / 常规葡语、日语 | Yes | No | No matched critical rejection / 关键错译证据不足 |
| Regular FR / 常规法语 | Yes | No | False rejection / 误杀 |
| Regular EN, ES / 常规英语、西语 | No | No | Regressions or no matches / 退步或无交集 |
| EN W-02 / 单批英语 | Yes | No | Single batch hides errors / 需回到全部批次 |
| Targeted PT / 专项葡语 | Yes | No | 0/1, false rejection / 唯一配对是误杀 |

**3/8 → 8/8** decisions match the acceptance criteria. The new server rule requires all regular batches, at least five same-revision shared signs per language, one valid sign and a rejected critical example involving negation, conditions, omissions, directions, quantities or time. No B regression, false approval or false rejection may appear. The floor of five is illustrative. All trial output still needs review. Unpaired records remain separate.

同组 8 个定向验收场景，旧版符合 3 个，新版符合 8 个。按语种核对常规抽检全部批次，至少五张同版共同样本且同时覆盖人审通过和关键错译拒绝，排除退步、误杀和漏放。五张仅用于演示。单批、专项和未配对样本仍可单独查看，不作为试点依据。

## What if only 32 reviews are available? · 只能复核 32 条怎么办？

I replayed [144 existing decisions](model-evaluation.md) without new inference. Of 128 model approvals, 56 were wrong. Compare the saved order with a queue prioritizing disagreement between two prompt orders, then source wording about constraints or lists. Ties keep the saved order. Only the scorer sees preset labels and error tags. The simulation assumes each inspected item is resolved correctly. Both policies keep zero false rejections in this sample.

| Reviews / 复核量 | Missed errors, saved → priority / 剩余漏错 | Conditions & omissions, saved → priority / 条件与遗漏剩余漏错 |
| ---: | ---: | ---: |
| 0 | 56 → 56 | 14 → 14 |
| 16 | 50 → 47 | 13 → 10 |
| 32 | 39 → 38 | 9 → 4 |
| 64 | 29 → 26 | 8 → 2 |
| 128 | 0 → 0 | 0 → 0 |

At 32 checks, five fewer condition or omission errors remained, but overall misses fell by just one. Other error categories paid a cost. This is an exploratory policy simulation on known examples, with no measured human accuracy, effort or production savings. Keep human sign-off.

使用已记录的同组译文和两种提示顺序的输出。原顺序与优先队列都只处理模型放行项。优先检查两次判断不同的样本，再看原文是否出现条件、限制或列举用词。排序不读取错因标签或参考答案。假设复核能正确纠错，32 个名额下，条件与遗漏类漏错少 5 个，总漏错只少 1 个。其他类型多漏了 4 个。该模拟用于比较取舍，没有真实人效或成本结论。

Run locally / 离线复算

```sh
python3 -B evaluate_product.py
python3 -B -m unittest tests.test_pilot_gate tests.test_release
```
