"""Replay the release policy and a hypothetical review queue. No model calls."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from evaluate_model import check
from qa.store import Store

# Explicit acceptance examples, selected before changing the eligibility rule.
PROBES = [
    ("weekly", "de", "", True), ("weekly", "pt", "", False),
    ("targeted", "pt", "", False), ("weekly", "en", "W-02", False),
    ("weekly", "en", "", False), ("weekly", "fr", "", False),
    ("weekly", "es", "", False), ("weekly", "ja", "", False),
]


def compare():
    results = []
    with TemporaryDirectory() as d:
        store = Store(d)
        for scope, lang, batch, expected in PROBES:
            v = store.comparison(dict(scope=scope, lang=lang, batch=batch))
            row = v["summary"]["languages"][0]
            common = row["common"]
            legacy = bool(common["n"] and not common["loss"] and not row["models"]["B"]["counts"]["QUQ"])
            results.append(dict(scope=scope, lang=lang, batch=batch, expected=expected, legacy=legacy,
                                current=lang in v["release"]["pilots"]))
    return results


def risk(row):
    # Only model outputs and text visible before routing. Never access defect tags or keys.
    return (row["prediction"] != row["reversed_prediction"],
            bool(re.search("如果|若|时请|务必|禁止|不得|必须|仅限|和|同时|一并", row["source"])))


def review(rows, budget, prioritize):
    queue = [i for i, row in enumerate(rows) if row["prediction"] == "Q"]
    if prioritize:
        queue.sort(key=lambda i: risk(rows[i]), reverse=True)
    selected = set(queue[:budget])
    missed = [r for i, r in enumerate(rows) if i not in selected and r["reference"] == "UQ" and r["prediction"] == "Q"]
    return dict(reviewed=len(selected), remaining=len(missed),
                condition_or_omission=sum(r["tag"] in ("条件","遗漏") for r in missed),
                false_rejects=sum(r["prediction"] == "UQ" and r["reference"] == "Q" for r in rows))


def main():
    result = compare()
    for item in result:
        print(item)
    print("Eligibility checks", {k: sum(r[k] == r["expected"] for r in result) for k in ("legacy", "current")})
    data = json.loads((Path(__file__).parent / "docs/qwen-local.json").read_text(encoding="utf-8"))
    check(data)
    for n in (0, 16, 32, 64, 128):
        for priority in (False, True):
            print("prompt + source" if priority else "recorded order", review(data["cases"], n, priority))


if __name__ == "__main__":
    main()
