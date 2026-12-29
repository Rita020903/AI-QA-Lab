"""Offline exchange with human reviewers and external prediction tools."""

import csv
import io
import re
from .domain import (
    LANGS,
    SCOPES,
    STAGES,
    RESULTS,
    RUN_VALUES,
    result,
    task_record,
    image_record,
    require,
    text,
    stage,
)
from .metrics import classify

HEADER = (
    "task,image,lang,batch,scope,topic,source,target,version,resource,tag,"
    "a,a_version,a_origin,b,b_version,b_origin,human,human_version"
).split(",")
EXAMPLE = [
    [
        "TRY-01",
        "1",
        "en-US",
        "Trial",
        "weekly",
        "图书馆",
        "服务台在二楼。",
        "The desk is on the second floor.",
        1,
        1,
        "数量",
        "Q",
        1,
        "blind",
        "UQ",
        1,
        "blind",
        "",
        "",
    ],
    [
        "TRY-01",
        "2",
        "en-US",
        "Trial",
        "weekly",
        "图书馆",
        "请在此处还书。",
        "Return books here.",
        1,
        1,
        "条件",
        "Q",
        1,
        "blind",
        "Q",
        1,
        "blind",
        "Q",
        1,
    ],
]


def identifier(value):
    require(re.fullmatch(r"[0-9A-Za-z][A-Za-z0-9_-]{0,39}", value), "编号格式错误。")
    return value


def number(raw):
    if not raw:
        return None
    require(re.fullmatch("[1-9][0-9]{0,7}", raw), "版本须为正整数。")
    return int(raw)


def parse_row(row):
    tid, iid = identifier(row["task"]), identifier(row["image"])
    raw = text(row["lang"], 20)
    require(re.fullmatch("[a-zA-Z]{2}([-_][a-zA-Z]{2,4})?", raw), "语种格式错误。")
    lang = re.split("[-_]", raw.lower())[0]
    lang = {"vn": "vi", "jp": "ja", "kr": "ko", "cn": "zh"}.get(lang, lang)
    require(lang in LANGS and row["scope"] in SCOPES, "语种或抽样范围不支持。")
    task = task_record(tid, lang, raw, text(row["batch"], 40), row["scope"], text(row["topic"], 50))
    v = number(row["version"])
    require(v and row["resource"] in ("0", "1"), "请填写图稿版本与素材状态 0 或 1。")
    resource = row["resource"] == "1"
    models = {}
    for model in ("a", "b"):
        ch = row[model] or "pending"
        version = number(row[model + "_version"])
        raw_origin = row[model + "_origin"]
        require(
            ch == "pending" or raw_origin in ("blind", "assisted"),
            "已有模型结果须声明 blind 或 assisted。",
        )
        origin = raw_origin or "blind"
        require(ch in RUN_VALUES and origin in ("blind", "assisted"), "判定或模型来源不支持。")
        require(ch != "pending" or (not version and not raw_origin), "未执行时请留空版本与来源。")
        require(resource or ch == "pending", "缺素材时不能导入模型结论。")
        models[model.upper()] = result(ch, version, "外部导入" if ch != "pending" else "", origin)
    human = None
    if row["human"]:
        require(resource and row["human"] in ("Q", "UQ"), "人工判定须为有素材的 Q 或 UQ。")
        human = dict(
            verdict=row["human"], version=number(row["human_version"]), note="导入的独立人审。"
        )
    else:
        require(not row["human_version"], "人审缺失时请留空人审版本。")
    require(resource or not row["target"], "缺素材时译文须留空。")
    im = image_record(
        iid,
        text(row["source"]),
        text(row["target"]) if resource else "",
        v,
        resource,
        text(row["tag"] or "其他", 24),
        models,
        human,
    )
    return task, im


def parse_csv(raw):
    require(isinstance(raw, str) and 0 < len(raw) <= 1000000, "请导入最多 100 万字符的 CSV。")
    reader = csv.reader(io.StringIO(raw.lstrip("\ufeff"), newline=""), strict=True)
    tasks = {}
    try:
        require(next(reader, None) == HEADER, "表头与模板不一致。")
        for n, fields in enumerate(reader, 1):
            require(n <= 1000, "每次最多 1000 行。")
            if not fields:
                continue
            require(len(fields) == len(HEADER), "字段数与模板不一致。")
            task, im = parse_row(dict(zip(HEADER, (v.strip() for v in fields))))
            current = tasks.setdefault(task["id"], task)
            require(
                all(current[k] == task[k] for k in ("raw_lang", "batch", "scope", "topic")),
                "同一任务属性冲突。",
            )
            old = next((x for x in current["images"] if x["id"] == im["id"]), None)
            if old:
                require(old == im, "同一任务的图稿编号重复且内容冲突。")
                continue
            require(len(current["images"]) < 12, "每单最多 12 张图稿。")
            current["images"].append(im)
    except (csv.Error, ValueError) as ex:
        raise ValueError(f"CSV 第 {reader.line_num} 行异常。{ex}") from None
    require(tasks, "没有可导入的图稿。")
    for task in tasks.values():
        task["images"].sort(key=lambda im: im["id"])
    return sorted(tasks.values(), key=lambda t: t["id"])


def render(rows):
    stream = io.StringIO(newline="")
    out = csv.writer(stream)

    def safe(value):
        if value is None:
            return ""
        raw = str(value)
        return (
            "'" + raw
            if raw.lstrip().startswith(("=", "+", "-", "@", "＝", "＋", "－", "＠"))
            else raw
        )

    for row in rows:
        out.writerow([safe(val) for val in row])
    return stream.getvalue()


def download(tasks, summary, kind, scope):
    if kind == "template":
        return render([HEADER, *EXAMPLE])
    if kind == "summary":
        rows = [
            [
                "抽样范围",
                "分组",
                "组名",
                "模型",
                "总图",
                "有素材",
                "同版独立返回",
                "配对图",
                "同判图",
                "误杀",
                "已配对模型UQ",
                "漏放",
                "已配对模型Q",
                "共同样本",
                "共同样本同判",
                "B改善",
                "B退步",
            ]
        ]
        for level, group in [
            ("总计", [summary]),
            ("语种", summary["languages"]),
            ("批次", summary["batches"]),
        ]:
            for g in group:
                for model in "AB":
                    m, c = g["models"][model], g["common"]
                    rows.append(
                        [
                            scope,
                            level,
                            g.get("name", "筛选范围"),
                            model,
                            g["total"],
                            g["eligible"],
                            m["returned"],
                            m["paired"],
                            m["aligned"],
                            m["overkill"],
                            m["uq"],
                            m["leakage"],
                            m["q"],
                            c["n"],
                            c[model.lower()],
                            c["gain"],
                            c["loss"],
                        ]
                    )
        return render(rows)
    base = ["任务", "范围", "批次", "语种", "原始语种", "任务版本", "当前节点"]
    if kind == "appeals":
        rows = [base + ["争议轮次", "争议图稿与版本", "申诉依据", "裁决", "裁决说明"]]
    elif kind in ("images", "issues"):
        rows = [
            base
            + [
                "图稿",
                "图稿版本",
                "有素材",
                "场景",
                "关注点",
                "原文",
                "当前译文",
                "人审",
                "人审版本",
                "人审依据",
            ]
            + [m + k for m in "AB" for k in ("判定", "版本", "来源", "依据", "分类")]
        ]
    else:
        raise ValueError("不支持的导出类型。")
    for t in tasks:
        lead = [
            t["id"],
            t["scope"],
            t["batch"],
            t["lang"],
            t["raw_lang"],
            t["rev"],
            STAGES[stage(t)],
        ]
        if kind == "appeals":
            for a in t["appeals"]:
                refs = " / ".join(f"{r['id']}@v{r['version']} {r['verdict']}" for r in a["images"])
                rows.append(lead + [a["round"], refs, a["reason"], a["state"], a.get("ruling")])
            continue
        for im in t["images"]:
            if kind == "issues" and not any(classify(im, m) in ("QUQ", "UQQ") for m in "AB"):
                continue
            h = im["human"] or {}
            row = lead + [
                im["id"],
                im["version"],
                int(im["resource"]),
                t["topic"],
                im["tag"],
                im["source"],
                im["target"],
                h.get("verdict"),
                h.get("version"),
                h.get("note"),
            ]
            for m in "AB":
                run = im["models"][m]
                row.extend(
                    [run[k] for k in ("verdict", "version", "origin", "note")]
                    + [RESULTS[classify(im, m)]]
                )
            rows.append(row)
    return render(rows)
