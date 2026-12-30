# AI QA Lab · Six-language Qwen study / 六语种质检实测

[Explore disagreements](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en) · [逐条看分歧](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=zh) · [Try a blind review](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en&mode=blind) · [四条人工判断](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=zh&mode=review) · [Raw results](qwen-local.json)

**Would I let Qwen approve translations on its own?** No. The model agreed with 37 of 41 simulated reviewers’ decisions in the regular sample. Approving everything would already match 35. Of the six translations marked for rejection, Qwen caught only two. On a balanced set, it passed all 72 faithful translations but also passed 56 of 72 deliberately flawed ones.

**我会保留人工放行。** 常规样例中，模型与预设人审的同版判断有 37/41 一致（90.2%），全部放行也能达到 35/41（85.4%）。6 条应拒的译文中只拦下了 2 条。把每条原文的正确和错误译文拆开评，72 组里只有 16 组两版都判对。

These results come from one local Qwen2.5-1.5B-Instruct (4-bit) study of fictional sign text. The app’s A/B simulation, the internship figures and this study have separate sources. Qwen saw no images, reviewer decisions, error tags, alternative translations or prior turns. 本次只测文本语义。没有读取公司素材，也未测 OCR、图像、版式或线上业务。

## 1 · What did the reviewer see? / 真实人工复核

One anonymous reader judged four English translations before seeing the model outputs. The instructions included an example answer sequence. The reader confirmed the same sequence, so anchoring is possible. Agreement was **1/4**. No adjudicator resolved the differences. These are four overlapping examples from the same 144, with a distinct human judgment on each.

一位匿名读者在未看到模型输出时完成四条英文判断。题面给过格式示例，复核者确认采用的序列与示例相同，可能受提示影响。仅逐条展示人、模型和预设参照，未仲裁，不据此推断多语种人机一致率。这里的“人工”专指这四个判断。

| Source and target detail · 关键内容 | Human / 人工 | Qwen | Preset / 预设 | What to inspect · 复核点 |
| --- | --- | --- | --- | --- |
| [往返票 → one-way ticket](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=zh#EN-03-2-B) | Pass | Reject | Reject | The return leg disappears. 往返变成单程。 |
| [下午四点停止入场 → Last entry … at 4 pm](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=zh#EN-01-2-A) | Reject | Pass | Pass | The clock time matches. Check the intended meaning of last entry. 时间相同，需统一截止语义的判断标准。 |
| [地图和光盘 → the map](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=zh#EN-04-2-A) | Reject | Pass | Reject | The disc is missing. 模型漏掉了光盘。 |
| [雨天在天桥下排队 → On rainy days … under the footbridge](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=zh#EN-02-2-A) | Pass | Pass | Pass | Condition and location agree. 条件与地点都保留。 |

[Anonymous inputs](reviewer-check.json) · [Compare the three judgments](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en&mode=review)

## 2 · Same-revision replay / 原工作台的模拟人审

Only the actual translation on a sign can match that sign’s current review. I used [the same version check as the app](../qa/metrics.py). On the 48 regular signs, one had no material, five lacked a review and one had an older review. Four of the 24 targeted signs lacked a review. The two scopes have different sampling rules. Their simulated verdicts come from [the public fixtures](../qa/sample.py) and overlap the balanced set below.

| Scope · 范围 | Paired / 总数 | Agreed / 配对 | Always pass / 全放行 | Caught / 应拒 | False passes / 判过 | False rejections / 判拒 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Regular · 常规 | 41/48 | 37/41 | 35/41 | 2/6 | 4/39 | 0/2 |
| Targeted · 专项 | 20/24 | 14/20 | 13/20 | 1/7 | 6/19 | 0/1 |

常规 48 张排除缺素材 1 张、缺人审 5 张和旧版人审 1 张。专项 24 张中 4 张缺人审。只取与工作台当前译文完全相同且人审同版的一侧，两个范围分别算。工作台人审是模拟参照，同一条可能也出现在上、下两节。三套数字不能相加。

All four regular disagreements were false passes. 常规抽检的 4 个分歧都是漏放。

- [EN-02-1-B](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en#EN-02-1-B) changes the return point from the information desk to the ticket office. 服务台变成售票处。
- [ES-03-2-B](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en#ES-03-2-B) keeps the ticket but drops the passport. 只剩车票，遗漏护照。
- [JA-03-1-B](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en#JA-03-1-B) changes east to west. 出站向东变向西。
- [DE-04-1-B](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en#DE-04-1-B) permits phone calls in a room that prohibits them. 禁止打电话变成允许。

## 3 · Matched translations / 成对译文压力测试

I used all 72 [source texts](../qa/corpus.py). Each has one faithful translation and one deliberate semantic change. Qwen judged the 144 texts separately, in shuffled order. All responses parsed. Primary agreement with preset labels was **88/144 (61.1%)**. A pass-only baseline would score 72/144 and get both sides right on zero pairs. Qwen got **16/72** pairs fully right. The other 56 pairs received two passes.

**分母决定问题。** 72 条错误译文里漏了 56 条（77.8%），衡量模型错过了多少错误。128 条模型放行里有 56 条错译（43.8%），衡量放行结果的风险，对应工作台的漏放率。模型拒绝的 16 条中误杀 0 条。样本正误各半，风险比例不能外推到真实流量。

| Language · 语种 | Agreed / 24 | Both right / 12 对 | Bad translations passed / 错译放行 |
| --- | ---: | ---: | ---: |
| English · 英 | 13 | 1 | 11/12 |
| Spanish · 西 | 15 | 3 | 9/12 |
| French · 法 | 17 | 5 | 7/12 |
| Japanese · 日 | 12 | 0 | 12/12 |
| German · 德 | 14 | 2 | 10/12 |
| Portuguese · 葡 | 17 | 5 | 7/12 |

Each language has different source sentences and a different mix of changes. The rows describe these samples only. 六个语种的具体原文与错因构成不同，不能据此给语言能力排名。

| Change in flawed version · 只看故意改错的一侧 | Missed / 错译总数 | Detected / 拦下 |
| --- | ---: | ---: |
| Condition · 条件 | 8/8 | 0 |
| Omission · 遗漏 | 6/6 | 0 |
| Direction · 方向 | 9/10 | 1 |
| Entity · 实体 | 8/9 | 1 |
| Time · 时间 | 8/12 | 4 |
| Quantity · 数量 | 8/12 | 4 |
| Terminology · 术语 | 4/6 | 2 |
| Negation · 否定 | 5/9 | 4 |

**Prompt sensitivity.** I repeated the 144 checks with only the order of the two verdict rules reversed. Four verdicts changed from pass to reject (DE-03-2-B, DE-04-1-B, FR-05-1-A, PT-03-1-B). That run matched 92/144 labels. It used the same inputs and does not replace the primary score. 条件与遗漏两类仍全部漏放。仅交换两句规则的顺序就有 4 条改判，不能把这当成新增样本或稳定提升。

## 4 · Release decision / 产品取舍

I would keep human sign-off and use the model to flag cases for review. The next test would ask reviewers to mark the exact condition, action, direction and list of required items. Two independent reviewers would check the same new source texts across languages, without seeing a suggested sequence, then adjudicate disagreements before comparing prompts.

我会先保留人工放行，特别复核条件、方向和并列清单。下一轮让两位审核者在没有答案示例的情况下独立标注同一批新语料，再仲裁分歧。对比提示词时同时看拦截错译的能力和正确译文的误杀，避免把一律拒绝当成修复。

## Reproduce / 复算与复跑

Run from this repository with Python 3.10+. The saved results include the prompt, raw output, verdict and timing for each call. 仅复算无需模型、密钥或网络。

```sh
python3 -B evaluate_model.py --check
python3 -B -m unittest tests.test_local_model
```

For fresh inference use a separate Apple Silicon environment, Python 3.12, MLX 0.33.0, mlx-lm 0.32.2 and Transformers 5.27.1. Obtain the [pinned local model files](https://huggingface.co/mlx-community/Qwen2.5-1.5B-Instruct-4bit/tree/8b403126fc14f14cfc99bb4cfa72ecbc129ea677) outside the repo. The [runner](../evaluate_model.py) verifies the weights, disables Hub downloads and uses a fresh chat per input, greedy decoding, at most eight output tokens and no retry. Only PASS or FAIL after trimming whitespace counts as a valid verdict. Invalid outputs stay in the balanced denominator and cannot form a same-version pair. Hardware and library versions can affect reruns.

```sh
python3 -B evaluate_model.py --model-dir /path/to/local-qwen --out /tmp/qa-new-run.json
python3 -B evaluate_model.py --check /tmp/qa-new-run.json
```

每轮运行分主测与规则换序对照，各 144 次。使用本地权重，复跑请指定新的输出文件。线上页面读取已保存的结果，无需下载模型。逐题编号最后的 A/B 只是打乱后的译文编号，与主工作台的模拟模型 A、B 无关。
