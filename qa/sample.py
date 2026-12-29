"""Hand-authored challenges. No live model calls or customer records."""

from collections import defaultdict
from .domain import task_record, image_record, result, change
from .corpus import corpus

# Each four-character code names artwork truth, A, B and independent review.
# q=faithful, x=error, -=unreviewed, m=manual, t=timeout, s=assisted, v=old version.
CASES = {
    "en": ["qqxq qqqq", "xxqx qxqq", "qqq- xxx-", "qqmq qqqq", "xxxx qxxq", "qqqq xqxx"],
    "es": ["qqtq xxtx", "qxtq qqtq", "xqt- xxtx", "qqtq qqt-", "qxxq xxxx", "qqqq xxx-"],
    "fr": ["qxxq qqqq", "qqqq qxqq", "xqxx qqqq", "qqsq qqqq", "qqxq qqqq", "xxqx qqmq"],
    "ja": ["qqqq qqqq", "qxqq qqqq", "xxmx qqqq", "qqqv qqqq", "xqxx xqxx", "qqxq qqq-"],
    "de": ["qqqq qqqq", "qxtq qqqq", "qqvq qqqq", "xqxx qqmq", "qxxq qqqq", "xxxx qqxq"],
    "pt": ["qqqq qqqq", "qqqq qqqq", "qqqq qqq-", "qqq- qqqq", "qxxq qqmq", "xxx- xxx-"],
}
VERDICTS = {"q": "Q", "x": "UQ", "m": "MR", "t": "timeout", "v": "Q", "s": "Q"}


def prediction(ch, faithful, row):
    if ch == "t":
        return result("timeout", 2, "模拟批处理未在时限内返回。")
    if ch == "s":
        return result("Q", 2, "归档结论参考过人审。", "assisted")
    if ch == "v":
        return result("Q", 1, "仅有上一版图稿的判定。")
    if ch == "x":
        why = ("疑似存在" + row["tag"] + "偏差，请复核。") if faithful else row["reason"]
    elif ch == "m":
        why = "置信度不足，请人工确认。"
    else:
        why = "未发现影响指令执行的差异。"
    return result(VERDICTS[ch], 2, why)


def seeds():
    grouped = defaultdict(list)
    for row in corpus():
        grouped[row["lang"]].append(row)
    tasks = []
    for lang, pairs in CASES.items():
        for n, codes in enumerate(pairs, 1):
            rows = grouped[lang][2 * n - 2 : 2 * n]
            tid = f"{lang.upper()}-{n:02d}"
            scope = "weekly" if n <= 4 else "targeted"
            batch = "W-01" if n <= 2 else "W-02" if n <= 4 else "R-01"
            task = task_record(
                tid, lang, lang, batch, scope, " · ".join(dict.fromkeys(r["topic"] for r in rows))
            )
            for i, (row, code) in enumerate(zip(rows, codes.split()), 1):
                truth, a, b, h = code
                good = truth == "q"
                target = row["good" if good else "bad"]
                review = (
                    None
                    if h == "-"
                    else dict(
                        verdict=VERDICTS[h],
                        version=1 if h == "v" else 2,
                        note="关键信息与原文一致。" if good else row["reason"],
                    )
                )
                models = {name: prediction(ch, good, row) for name, ch in zip(("A", "B"), (a, b))}
                has_data = not (tid == "PT-04" and i == 1)
                if not has_data:
                    models = {m: result("pending", None) for m in ("A", "B")}
                    review = None
                im = image_record(
                    str(i),
                    row["source"],
                    target if has_data else "",
                    2,
                    has_data,
                    row["tag"],
                    models,
                    review,
                )
                im["demo"] = {k: row[k] for k in ("good", "bad", "reason")}
                task["images"].append(im)
            if tid in ("FR-01", "JA-03", "EN-04", "DE-05", "FR-05"):
                change(task, dict(action="appeal", note="请按同一图稿的原文和实际含义重新判断。"))
            if tid in ("EN-04", "DE-05"):
                change(task, dict(action="uphold", note="争议部分的表达成立，仍需独立人审。"))
            if tid in ("JA-03", "FR-05"):
                change(task, dict(action="deny", note="该处仍需调整，请补交新图稿。"))
            if tid in ("FR-02", "EN-04", "JA-01", "DE-01", "PT-01", "PT-02", "JA-02", "DE-05"):
                change(task, dict(action="submit"))
            if tid in ("JA-01", "DE-01", "PT-01", "JA-02", "DE-05"):
                change(task, dict(action="accept", note="整单图稿已复查，符合本轮提交要求。"))
            if tid == "PT-02":
                change(
                    task,
                    dict(
                        action="return", images=["2"], note="请调整第二张海报的表达，使说明更简短。"
                    ),
                )
            tasks.append(task)
    return tasks
