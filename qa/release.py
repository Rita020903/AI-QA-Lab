"""Evidence for model B release recommendations, independent of task acceptance."""
from .domain import require, text
from .metrics import PAIR_CODES


def filters(query):
    require(isinstance(query, dict), "请检查评审范围。")
    selected = {key:query.get(key, default) for key, default in
                (("scope", "weekly"), ("lang", ""), ("batch", ""))}
    require(all(isinstance(v, str) for v in selected.values()), "请检查评审范围。")
    return selected


# A small demo floor for a supervised shadow trial, never an automatic release.
MIN_PAIRS = 5
CRITICAL = {"否定", "条件", "遗漏", "方向", "数量", "时间"}


def evidence(view, selection=None):
    """Capture counts, paired deltas and sign references, excluding raw translations."""
    summary = view["summary"]
    groups = summary["languages"]
    missing = {}
    pilots, blocked = [], {}
    for row in groups:
        lang = row["name"]
        counts = row["models"]["B"]["counts"]
        missing[lang] = counts["no_human"] + counts["human_version"]
        # Single-batch filters are diagnostic only. Use the whole regular
        # sampling frame for a language before recording a shadow trial.
        common = row["common"]
        matched = [i for task in view["tasks"] if task["lang"] == lang
                   for i in task["images"] if i["codes"]["A"] in PAIR_CODES and i["codes"]["B"] in PAIR_CODES]
        gates = {
            "batch": bool((selection or {}).get("batch")),
            "regular": (selection or {}).get("scope") != "weekly",
            "sample": common["n"] < MIN_PAIRS,
            "positive": not any(i["human"] == "Q" for i in matched),
            "challenge": not any(i["human"] == "UQ" and i["tag"] in CRITICAL for i in matched),
            "regression": bool(common["loss"]),
            "false_pass": bool(counts["QUQ"]),
            "false_reject": bool(counts["UQQ"]),
        }
        blocked[lang] = [k for k, failed in gates.items() if failed]
        if not blocked[lang]:
            pilots.append(lang)
    losses = [dict(id=t["id"], image=i["id"], version=i["version"], code=i["codes"]["B"])
              for t in view["tasks"] for i in t["images"] if i["delta"] == "loss"]
    return dict(common=summary["common"], total=summary["total"], losses=losses,
                empty=[g["name"] for g in groups if not g["common"]["n"]],
                by_language={g["name"]:g["common"] for g in groups},
                pilots=pilots, blocked=blocked, min_pairs=MIN_PAIRS, missing=missing, leaks=summary["models"]["B"]["leakage"])


def recommendation(payload, evidence):
    require(evidence["total"], "请检查评审范围。")
    decision = payload.get("decision")
    require(decision in ("hold", "sample", "pilot"), "请选择评审建议。")
    pilot = payload.get("pilot", "")
    require(pilot in evidence["pilots"] if decision == "pilot" else pilot == "",
            "请选择可试点的语种。")
    return dict(decision=decision, pilot=pilot, reason=text(payload.get("reason"), 500))
