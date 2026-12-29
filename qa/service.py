"""Read models for dashboard, inspection drawer and CSV endpoints."""

from collections import Counter
from .domain import (
    LANGS,
    SCOPES,
    STAGES,
    RESULTS,
    ACTIONS,
    stage,
    allowed,
    image_actions,
    disputed,
    change,
    require,
)
from .sample import seeds
from .metrics import summarize, classify, PAIR_CODES, ALIGNED
from .exchange import parse_csv, download

__all__ = ["seeds", "parse_csv", "change", "view", "comparison", "info", "export_csv"]


def info(task):
    return dict(
        stage=stage(task),
        allowed=allowed(task),
        disputed=[i["id"] for i in disputed(task)],
        images={
            i["id"]: dict(actions=image_actions(task, i), codes={m: classify(i, m) for m in "AB"})
            for i in task["images"]
        },
    )


def select(tasks, query):
    scope = query.get("scope", "weekly")
    require(scope in SCOPES, "未知抽样范围。")
    pool = [t for t in tasks if t["scope"] == scope]
    subset = [
        t for t in pool if all(not query.get(k) or query[k] == t[k] for k in ("lang", "batch"))
    ]
    return pool, subset


def export_csv(tasks, query):
    _, subset = select(tasks, query)
    return download(subset, summarize(subset), query.get("kind"), query.get("scope", "weekly"))


def comparison(initial, current, query):
    first = select(initial, query)[1]
    latest = select(current, query)[1]
    result = view(current, query)
    samples = {(t["id"], im["id"]): im for t in first for im in t["images"]}
    edits = 0
    for task in latest:
        for im in task["images"]:
            if im["version"] != samples[task["id"], im["id"]]["version"]:
                edits += 1
    result["initial"] = summarize(first)
    result["changed"] = sum(t["rev"] > 0 for t in latest)
    result["revised"] = edits
    return result


def view(tasks, query):
    pool, subset = select(tasks, query)
    summary = summarize(subset)
    listing = []
    for t in subset:
        images = []
        for i in t["images"]:
            a, b = (classify(i, m) for m in "AB")
            common = a in PAIR_CODES and b in PAIR_CODES
            delta = (
                "gain"
                if common and a not in ALIGNED and b in ALIGNED
                else ("loss" if common and a in ALIGNED and b not in ALIGNED else "")
            )
            images.append(
                dict(
                    id=i["id"],
                    version=i["version"],
                    tag=i["tag"],
                    source=i["source"],
                    target=i["target"],
                    A=i["models"]["A"]["verdict"],
                    B=i["models"]["B"]["verdict"],
                    human=(i["human"] or {}).get("verdict"),
                    codes=dict(A=a, B=b),
                    delta=delta,
                )
            )
        retries = {
            m: [
                i["id"]
                for i in t["images"]
                if i.get("demo")
                and i["models"][m]["verdict"] == "timeout"
                and "replay" + m in image_actions(t, i)
            ]
            for m in "AB"
        }
        listing.append(
            dict(
                id=t["id"],
                rev=t["rev"],
                retries=retries,
                lang=t["lang"],
                batch=t["batch"],
                topic=t["topic"],
                round=t["round"],
                stage=stage(t),
                can_appeal="appeal" in allowed(t),
                appeal=t["appeal"]["state"],
                acceptance=t["acceptance"]["state"],
                images=images,
                appeals=t["appeals"],
                inspections=t["inspections"],
            )
        )
    return dict(
        summary=summary,
        tasks=listing,
        stages=dict(Counter(t["stage"] for t in listing)),
        rulings=dict(Counter(a["state"] for t in subset for a in t["appeals"])),
        outcomes=dict(Counter(i["state"] for t in subset for i in t["inspections"])),
        options={k: sorted({t[k] for t in pool}) for k in ("lang", "batch")},
        demos=[t["id"] for t in tasks if t["images"][0].get("demo")],
        scope_counts=dict(Counter(t["scope"] for t in tasks)),
        languages=LANGS,
        scopes=SCOPES,
        labels=STAGES,
        results=RESULTS,
        actions=ACTIONS,
    )
