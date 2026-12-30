"""One local, blind text-only evaluation on AI QA Lab's fixed synthetic examples.

No arguments: preview the design. --check: recompute the saved results without MLX.
--model-dir: explicitly run the verified MLX checkpoint, with no network access.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import random
import time

from qa.corpus import corpus
from qa.metrics import classify, PAIR_CODES
from qa.sample import seeds

ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "docs" / "qwen-local.json"
REVISION = "8b403126fc14f14cfc99bb4cfa72ecbc129ea677"
WEIGHTS = "0979f33d1bc58afcf696d13f57977644e7b11a6f0eec3e631d8e9463d18c0717"
LANGS = {"en": "英语", "es": "西班牙语", "fr": "法语", "ja": "日语", "de": "德语", "pt": "葡萄牙语"}
RULES = [
    "如果译文准确、完整地保留了原文指令的含义，允许自然意译，输出 PASS。",
    "如果译文遗漏、增加或改变了重要信息，输出 FAIL。",
]
SEED = 1406


def messages(source, target, lang, reverse=False):
    rules = list(reversed(RULES)) if reverse else RULES
    return [
        {"role": "system", "content": "你负责公共场所指示牌的翻译质检。请逐项核对原文和译文中的动作、对象、数量、时间、方向、条件和否定。"
         + "".join(rules) + "只输出一个判定词，不要解释。"},
        {"role": "user", "content": f"中文原文：{source}\n{LANGS[lang]}译文：{target}"},
    ]


def parse(raw):
    return {"PASS": "Q", "FAIL": "UQ"}.get(raw.strip(), "invalid")


def fixtures():
    # Join by language and source, and never replace a missing target with a reference.
    catalog = {(r["lang"], r["source"]): r for r in corpus()}
    examples = []
    rng = random.Random(SEED)
    for task in seeds():
        for im in task["images"]:
            lang = task["lang"]
            original = catalog.pop((lang, im["source"]))
            pair = f'{task["id"]}-{im["id"]}'
            variants = [("good", "Q"), ("bad", "UQ")]
            rng.shuffle(variants)
            for letter, (field, ref) in zip("AB", variants):
                target = original[field]
                examples.append(dict(id=f"{pair}-{letter}", pair=pair, lang=lang, tag=original["tag"],
                    scope=task["scope"], source=im["source"], target=target, reference=ref,
                    in_sample=bool(im["resource"] and target == im["target"])))
    if catalog or len(examples) != 144:
        raise ValueError("Unexpected corpus revision")
    rng.shuffle(examples)
    return examples


def score(rows):
    """Use the application's current-version matching rules only on the original seed sign."""
    actual = {(r["pair"], r["target"]): r for r in rows if r["in_sample"]}
    scopes = defaultdict(Counter)
    for task in seeds():
        for im in task["images"]:
            counts = scopes[task["scope"]]
            counts["total"] += 1
            if not im["resource"]:
                counts["no_resource"] += 1
                continue
            row = actual.pop((f'{task["id"]}-{im["id"]}', im["target"]))
            pred = row["prediction"]
            if pred == "invalid":
                counts["invalid"] += 1
                continue
            im["models"]["local"] = dict(verdict=pred, origin="blind", version=im["version"])
            counts[classify(im, "local")] += 1
    if actual:
        raise ValueError("Extra sample match")
    for counts in scopes.values():
        counts["paired"] = sum(counts[k] for k in PAIR_CODES)
        counts["aligned"] = counts["QQ"] + counts["UQUQ"]
        counts["always_pass"] = counts["QQ"] + counts["UQQ"]
    summary = dict(overall=group(rows), by_language={}, by_tag={}, sample=scopes)
    for key, field in (("by_language", "lang"), ("by_tag", "tag")):
        for value in sorted({r[field] for r in rows}):
            summary[key][value] = group([r for r in rows if r[field] == value])
    return summary


def group(rows):
    counts = {c: 0 for c in PAIR_CODES}
    pairs = defaultdict(list)
    invalid = reverse_correct = changed = comparable = 0
    for r in rows:
        pred, ref, reverse = r["prediction"], r["reference"], r["reversed_prediction"]
        pairs[r["pair"]].append(pred == ref)
        if pred == "invalid":
            invalid += 1
        else:
            counts[pred + ref] += 1
        reverse_correct += reverse == ref
        if "invalid" not in (pred, reverse):
            comparable += 1
            changed += pred != reverse
    return dict(n=len(rows), correct=counts["QQ"]+counts["UQUQ"], invalid=invalid, **counts,
                pairs=len(pairs), both_correct=sum(flags == [True, True] for flags in pairs.values()),
                reversed_correct=reverse_correct, comparable=comparable, changed=changed)


def reviewer_comparison(rows, reviews):
    """Compare disclosed human ratings by immutable item ID, outside synthetic scores."""
    lookup = {r["id"]: r for r in rows}
    if len(lookup) != len(rows):
        raise ValueError("Duplicate item")
    counts = Counter()
    for item in reviews:
        row = lookup.pop(item["id"], None)
        if row is None or item["verdict"] not in ("Q", "UQ"):
            raise ValueError("Unknown, duplicate or invalid review")
        if row["prediction"] == "invalid":
            counts["invalid"] += 1
        else:
            counts["paired"] += 1
            counts["aligned"] += row["prediction"] == item["verdict"]
            counts["model_only_differs"] += row["prediction"] != item["verdict"] == row["reference"]
            counts["reviewer_only_differs"] += item["verdict"] != row["prediction"] == row["reference"]
    return dict(counts)


def check(report):
    expected = fixtures()
    if len(expected) != len(report["cases"]):
        raise ValueError("Wrong sample count")
    for base, row in zip(expected, report["cases"]):
        if any(row.get(k) != v for k, v in base.items()):
            raise ValueError("Mismatched sample " + base["id"])
        for prefix in ("", "reversed_"):
            if parse(row[prefix+"output"]) != row[prefix+"prediction"]:
                raise ValueError("Incorrect verdict for " + base["id"])
    if report["summary"] != score(report["cases"]):
        raise ValueError("Summary does not match cases")
    if report["protocol"] != protocol():
        raise ValueError("Protocol changed")


def protocol():
    return dict(name="sign-qa-v1", revision=REVISION, weights_sha256=WEIGHTS, seed=SEED,
                temperature=0, max_tokens=8, calls_per_item=2,
                system=[messages("", "", "en", reverse)[0]["content"] for reverse in (False, True)],
                user="中文原文：{source}\n{language}译文：{target}", languages=LANGS)


def evaluate(path):
    path = path.resolve(strict=True)
    digest = hashlib.sha256()
    with (path / "model.safetensors").open("rb") as weights:
        for chunk in iter(lambda: weights.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != WEIGHTS:
        raise ValueError("Expected the pinned 4-bit checkpoint")
    os.environ["HF_HUB_OFFLINE"] = "1"
    from mlx_lm import generate, load
    from mlx_lm.sample_utils import make_sampler
    model, tokenizer = load(str(path), trust_remote_code=False)
    sampler = make_sampler(temp=0.0)
    rows = fixtures()
    for reverse, prefix in ((False, ""), (True, "reversed_")):
        for i, row in enumerate(rows, 1):
            chat = messages(row["source"], row["target"], row["lang"], reverse)
            tokens = tokenizer.apply_chat_template(chat, tokenize=True, add_generation_prompt=True)
            start = time.perf_counter()
            output = generate(model, tokenizer, prompt=tokens, max_tokens=8, sampler=sampler, verbose=False)
            row[prefix+"ms"] = round(1000 * (time.perf_counter() - start))
            row[prefix+"output"] = output
            row[prefix+"prediction"] = parse(output)
            if i % 12 == 0:
                print(prefix or "primary", i, "/", len(rows), flush=True)
    return dict(model="Qwen2.5-1.5B-Instruct", quantization="4-bit", protocol=protocol(),
                environment={k: version(k) for k in ("mlx", "mlx-lm", "transformers")},
                utc=datetime.now(timezone.utc).isoformat(timespec="seconds"), summary=score(rows), cases=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", type=Path, nargs="?", const=REPORT)
    mode.add_argument("--model-dir", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if bool(args.model_dir) != bool(args.out):
        parser.error("Provide both --model-dir and a new --out file for a local run")
    if args.check:
        report = json.loads(args.check.read_text(encoding="utf-8"))
        check(report)
    elif args.model_dir:
        if args.out.exists():
            parser.error("Choose a new path to preserve previous results")
        report = evaluate(args.model_dir)
        check(report)
        with args.out.open("x", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
            f.write("\n")
    else:
        print(len(fixtures()), "translations, two fixed rule orders. No model loaded.")
        return
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))
    reviews = json.loads((ROOT / "docs" / "reviewer-check.json").read_text(encoding="utf-8"))
    print("Separate single-reader exercise", reviewer_comparison(report["cases"], reviews["reviews"]))


if __name__ == "__main__":
    main()
