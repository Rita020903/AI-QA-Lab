"""Evidence for model B release recommendations, independent of task acceptance."""
from .domain import require, text


def filters(query):
    require(isinstance(query, dict), "请检查评审范围。")
    selected = {key:query.get(key, default) for key, default in
                (("scope", "weekly"), ("lang", ""), ("batch", ""))}
    require(all(isinstance(v, str) for v in selected.values()), "请检查评审范围。")
    return selected


def evidence(view):
    """Capture counts, paired deltas and sign references, excluding raw translations."""
    summary = view["summary"]
    groups = summary["languages"]
    missing = {}
    pilots = []
    for row in groups:
        lang = row["name"]
        counts = row["models"]["B"]["counts"]
        missing[lang] = counts["no_human"] + counts["human_version"]
        # A pilot is only a proposal for the compared signs. Unpaired work
        # remains subject to separate review and never gets auto-approved.
        comparable = row["common"]
        if comparable["n"] and not comparable["loss"] and not counts["QUQ"]:
            pilots.append(lang)
    losses = [dict(id=t["id"], image=i["id"], version=i["version"], code=i["codes"]["B"])
              for t in view["tasks"] for i in t["images"] if i["delta"] == "loss"]
    return dict(common=summary["common"], total=summary["total"], losses=losses,
                empty=[g["name"] for g in groups if not g["common"]["n"]],
                by_language={g["name"]:g["common"] for g in groups},
                pilots=pilots, missing=missing, leaks=summary["models"]["B"]["leakage"])


def recommendation(payload, evidence):
    require(evidence["total"], "请检查评审范围。")
    decision = payload.get("decision")
    require(decision in ("hold", "sample", "pilot"), "请选择评审建议。")
    pilot = payload.get("pilot", "")
    require(pilot in evidence["pilots"] if decision == "pilot" else pilot == "",
            "请选择可试点的语种。")
    return dict(decision=decision, pilot=pilot, reason=text(payload.get("reason"), 500))
