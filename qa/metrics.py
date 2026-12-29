"""Image-level model comparisons and task-level outcomes for a single sampling scope.

Inputs are current task snapshots, one entry per task. Appeals and acceptance never
change an image's independent human or model verdict. Counts stay integral so that
clients can distinguish an empty denominator from a measured zero.
"""

from collections import defaultdict


PAIR_CODES = ("QQ", "QUQ", "UQQ", "UQUQ")
ALIGNED = ("QQ", "UQUQ")
CLASSIFICATIONS = (
    "no_resource",
    "pending",
    "timeout",
    "assisted",
    "model_version",
    "MR",
    "no_human",
    "human_version",
    *PAIR_CODES,
)


def _same_version(image, result):
    version = result["version"]
    return type(version) is int and version > 0 and version == image["version"]


def classify(image, model):
    """Choose exactly one category. In a pair code the model verdict comes first."""
    if not image["resource"]:
        return "no_resource"
    run = image["models"][model]
    predicted = run["verdict"]
    if predicted in ("pending", "timeout"):
        return predicted
    if run["origin"] != "blind":
        return "assisted"
    if not _same_version(image, run):
        return "model_version"
    if predicted == "MR":
        return "MR"
    human = image["human"]
    if human is None:
        return "no_human"
    if not _same_version(image, human):
        return "human_version"
    if predicted not in ("Q", "UQ") or human["verdict"] not in ("Q", "UQ"):
        raise ValueError("比较结果须为 Q 或 UQ。")
    return predicted + human["verdict"]


def _model_stats(counts):
    # The rejection and approval error rates have different denominators.
    q = counts["QQ"] + counts["QUQ"]
    uq = counts["UQQ"] + counts["UQUQ"]
    paired = q + uq
    binary = paired + counts["no_human"] + counts["human_version"]
    return dict(
        counts=counts,
        paired=paired,
        aligned=counts["QQ"] + counts["UQUQ"],
        overkill=counts["UQQ"],
        leakage=counts["QUQ"],
        q=q,
        uq=uq,
        returned=binary + counts["MR"],
        binary=binary,
    )


def _aggregate(tasks):
    counts = {model: dict.fromkeys(CLASSIFICATIONS, 0) for model in ("A", "B")}
    common = dict(n=0, a=0, b=0, gain=0, loss=0)
    appeals = dict(none=0, pending=0, upheld=0, denied=0)
    acceptance = dict(open=0, submitted=0, accepted=0, returned=0)
    total = eligible = human = human_valid = human_q = 0

    for task in tasks:
        appeals[task["appeal"]["state"]] += 1
        acceptance[task["acceptance"]["state"]] += 1
        for image in task["images"]:
            total += 1
            if image["resource"]:
                eligible += 1
                review = image["human"]
                if review is not None:
                    human += 1
                    human_valid += _same_version(image, review)
                    human_q += review["verdict"] == "Q"
            a = classify(image, "A")
            b = classify(image, "B")
            counts["A"][a] += 1
            counts["B"][b] += 1

            # Intersect at the image level before aggregating. Subtracting two
            # headline percentages would conflate quality and sample coverage.
            if a in PAIR_CODES and b in PAIR_CODES:
                a_ok, b_ok = a in ALIGNED, b in ALIGNED
                common["n"] += 1
                common["a"] += a_ok
                common["b"] += b_ok
                common["gain"] += b_ok and not a_ok
                common["loss"] += a_ok and not b_ok

    return dict(
        total=total,
        tasks=len(tasks),
        eligible=eligible,
        human=human,
        human_valid=human_valid,
        human_q=human_q,
        models={k: _model_stats(v) for k, v in counts.items()},
        common=common,
        appeals=appeals,
        acceptance=acceptance,
    )


def _groups(tasks, key):
    grouped = defaultdict(list)
    for task in tasks:
        grouped[task[key]].append(task)
    return [dict(name=name, **_aggregate(grouped[name])) for name in sorted(grouped)]


def summarize(tasks):
    """Roll up one sampling scope, weighting each image equally within that scope."""
    if len({task["scope"] for task in tasks}) > 1:
        raise ValueError("不同抽样范围须分别统计。")
    return dict(
        **_aggregate(tasks),
        languages=_groups(tasks, "lang"),
        batches=_groups(tasks, "batch"),
    )
