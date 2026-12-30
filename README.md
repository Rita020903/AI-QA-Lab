# AI QA Lab

**[Live demo](https://rita020903.github.io/AI-QA-Lab/?lang=en)** · [60-second tour](https://rita020903.github.io/AI-QA-Lab/?lang=en&tour=1) · [中文](README.zh-CN.md) · [Portfolio](https://rita020903.github.io/Rita020903/) · [Download source](https://github.com/Rita020903/AI-QA-Lab/archive/refs/heads/main.zip)

**Can two wrong decisions look safe?** A and B both rejected the only matched Portuguese sign. Try the new pilot gate and compare two ways to spend 32 review slots. [Product comparison](docs/product-evaluation.md)

Decide whether to roll out a model across six languages. Pick a sign to compare the Chinese source with its translation, trace a disagreement to the exact revision, and retry a single language. Follow disputed signs through appeal and acceptance.

**[Inspect the Qwen run](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en#ES-03-2-B)** · [Try a blind review](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en&mode=blind) · [Four human judgments](https://rita020903.github.io/AI-QA-Lab/docs/study.html?lang=en&mode=review) · [Report and reproduction](docs/model-evaluation.md)

**Would you trust 90.2% agreement?** I tested Qwen2.5-1.5B-Instruct locally on fictional sign translations. It matched 37 of 41 regular simulated reviews. Approving everything would match 35. Across 72 pairs in six languages, it accepted every faithful translation and 56 flawed ones, including every omission and every changed condition. I would keep human sign-off.

An anonymous reader also judged four English examples. Qwen agreed on one. The [side-by-side review](docs/model-evaluation.md) separates that exercise from the synthetic benchmark and the A/B workflow below. The browser displays saved results. No model runs online.

[![Six language rows show the eight Spanish timeouts beside a bilingual sign. Select a sign to inspect its translation or retry just that language.](docs/screenshots/demo-en.jpg)](https://rita020903.github.io/AI-QA-Lab/?lang=en)

**Would you release model B with 89.7% agreement?** B matched reviewers on 26 of 29 paired signs. All eight Spanish signs timed out. Select **ES** and **Retry B · 8 signs** to see why two of them still cannot count.

**[Resume after retrying Spanish](https://rita020903.github.io/AI-QA-Lab/?lang=en&tour=1&scenario=es-retry)** and inspect **EN-02**. B agrees on 32 of 35 matched signs, yet on the same five English signs A matched four and B matched three. Record a hold, a larger sample or a one-language pilot in **Model B release decision**. Your reasoning and counts stay tied to the revisions you saw. [Run the regression checks](tests/test_release.py).

> The demo runs Python and SQLite in your browser using Pyodide. Reloading resets the sample workspace. Use the local app for a persistent review history and HTTP access.

## Internship work and team outcome

**Team outcome.** The share of cases routed to manual processing fell by **about 20 percentage points**, measured consistently before and after the change. We tracked quality separately. For released work, we measured how often sampled items passed review. For model–reviewer agreement, we counted how often independent judgments on the same revision matched.

**My contribution.** I reconciled counts for **about 117,000 cases across 11 languages**. I ran evaluations, checked which judgments belonged in each metric and traced disagreements back to individual images. During one review, selecting a specific failure reason opened every failed image. After the fix, I checked that both the case list and the CSV export included only images with the selected issue.

## How I rebuilt the workflow

I designed the public demo around fictional signs. All results below come from the simulated workspace.

1. **Find the gap.** My [first prototype](examples/prototype/) compared 17 signs. It showed how omitting timeouts could make agreement look reassuring. A reviewer could spot the gap, but couldn't retry the affected signs.
2. **Check what changed.** In the current app, reviewers can retry a language, revise one sign and compare the original and current results. Editing a translation triggers a fresh review. Both earlier judgments remain in [the revision history](qa/store.py).
3. **Keep the appeal separate.** A reviewer can uphold an appeal for a submission with several signs. That resolves the delivery decision while preserving the original model and human judgments. The [scenario tests](tests/test_scenario.py) check that accepting `EN-01` leaves the model metrics unchanged.

## The rollout decision

Open **Alignment** with the default regular sample. Of 48 signs, 47 have source material. A pair requires independent pass/fail judgments on the same revision.

| What can we compare? | A · Baseline | B · Candidate |
| --- | ---: | ---: |
| Valid responses / signs with material | 47 / 47 | 36 / 47 |
| Matches / pairs available to each model | 33 / 41 (80.5%) | 26 / 29 (89.7%) |
| Matches on the same 29 signs | 23 / 29 | 26 / 29 |

B resolved five disagreements and introduced two on the shared sample. **I'd hold the six-language rollout.** Retry the eight Spanish signs, obtain the two missing human reviews, then check coverage and disagreement by language again.

English is the default. Switch with **EN / 中文**. Source signs, translations and reviewer input stay in their original languages. The detailed [metrics](docs/metrics.md) and [API guide](docs/api.md) are in Chinese.

## Run locally

Use Python 3.10+ with SQLite. Open the folder containing `run.py` and run the following command.

```sh
python3 run.py
```

Open [the local app](http://127.0.0.1:8761/). On Windows use `py -3 run.py`. No external dependencies, API keys or network services are required. Stop with Ctrl+C. For another port, pass `--port 8762`.

## Try these challenges

The initial workspace has 36 fictional tasks with 72 localized signs in English, Spanish, French, Japanese, German and Portuguese. The regular sample and targeted review sample stay separate. A is the baseline. B is used for operational decisions. The first view shows 48 signs from the regular sample.

- **EN-01**. Open **Guide** and select this case. The candidate rejected a correct instruction to turn left. Submit an appeal with evidence, uphold it and inspect both signs before submitting for acceptance. A successful appeal leaves the model rejection and independent human judgment intact.
- **EN-02**. A translation substituted the ticket office for the information desk. Apply the example correction, replay both models and review the new revision. The previous judgments stay in history. Compare intake and current results in **Overview**.
- **Spanish**. Select **ES** in Language coverage and retry B. Six of eight signs have a human judgment on the same revision. Use **Inspect sign** for a missing review or **All signs** to open Spanish in Alignment. Use the arrow keys on a cell to move between signs and languages.

Q means approved, UQ rejected and MR referred to a human. Only independent binary judgments on the same image revision are paired. Over-rejection is measured among paired model rejections. Missed defects are measured among paired model approvals. A/B comparisons use the intersection of both paired sets. Historical appeal and acceptance rates count completed decisions separately.

## Use your own examples

```sh
python3 run.py --empty --data .qalab/custom --port 8762
```

Open [the separate workspace](http://127.0.0.1:8762/) and choose **Import** to download the CSV template. It can be imported unchanged. A task contains 1–12 signs. Declare independent predictions with `blind` and human-informed outputs with `assisted`. Only the former can enter alignment metrics. For imported material, record your own model results manually or via the local API.

By default SQLite data persists under `.qalab/`. Use a fresh data directory to start over. The server is loopback-only, without user isolation. Do not expose it to the internet or share database files. Sample artwork uses typeset text and simulated verdicts. Replays match scripted translations, with unfamiliar revisions sent to manual review. There is no live AI or OCR integration. The examples illustrate review decisions. They cannot measure real-world language performance.

Run `python3 -m unittest discover -v` for isolated tests. HTTP tests require a loopback socket. Source code is supplied under the [MIT License](LICENSE).

[Build and deploy the browser demo](demo/README.md)
