# AI QA Lab

**[Try the live demo](https://rita020903.github.io/AI-QA-Lab/)** · [中文](README.zh-CN.md) · [Download source](https://github.com/Rita020903/AI-QA-Lab/archive/refs/heads/main.zip)

Why does model B agree with reviewers more often even though all eight Spanish requests timed out? Open **Alignment** to check coverage, then follow an appeal on **EN-01** through acceptance.

> The demo runs Python and SQLite in your browser using Pyodide. Reloading resets the sample workspace. Use the local app for a persistent review history and HTTP access.

Compare two simulated model versions against independent human assessments, inspect individual localized signs, handle task-level appeals and accept or return submissions. English is the default. Switch with **EN / 中文**. Source signs, translations and reviewer input stay in their original languages. The detailed [metrics](docs/metrics.md) and [API guide](docs/api.md) are in Chinese.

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
- **Spanish**. Select **Spanish**, then retry B's eight timed-out examples. Only six have a comparable human assessment. Fill gaps in **Alignment**. A missing denominator displays as a dash.

Q means approved, UQ rejected and MR referred to a human. Only independent binary judgments on the same image revision are paired. Over-rejection is measured among paired model rejections. Missed defects are measured among paired model approvals. A/B comparisons use the intersection of both paired sets. Historical appeal and acceptance rates count completed decisions separately.

## Use your own examples

```sh
python3 run.py --empty --data .qalab/custom --port 8762
```

Open [the separate workspace](http://127.0.0.1:8762/) and choose **Import** to download the CSV template. It can be imported unchanged. A task contains 1–12 signs. Declare independent predictions with `blind` and human-informed outputs with `assisted`. Only the former can enter alignment metrics. For imported material, record your own model results manually or via the local API.

By default SQLite data persists under `.qalab/`. Use a fresh data directory to start over. The server is loopback-only, without user isolation. Do not expose it to the internet or share database files. Sample artwork uses typeset text and simulated verdicts. Replays match scripted translations, with unfamiliar revisions sent to manual review. There is no live AI or OCR integration. The examples illustrate review decisions. They cannot measure real-world language performance.

Run `python3 -m unittest discover -v` for isolated tests. HTTP tests require a loopback socket. Source code is supplied under the [MIT License](LICENSE).

## Earlier examples

- [Early sign-review prototype](examples/prototype/)

[Build and deploy the browser demo](demo/README.md)
