"""Review and release rules. A task holds several independently versioned artwork cards."""

import copy

LANGS = {
    "en": "英语",
    "es": "西班牙语",
    "fr": "法语",
    "ja": "日语",
    "de": "德语",
    "pt": "葡萄牙语",
    "vi": "越南语",
    "zh": "中文",
    "ko": "韩语",
    "th": "泰语",
    "id": "印尼语",
    "it": "意大利语",
    "ar": "阿拉伯语",
    "ru": "俄语",
    "tr": "土耳其语",
    "nl": "荷兰语",
    "hi": "印地语",
}
SCOPES = {"weekly": "常规抽检", "targeted": "专项复核"}
STAGES = {
    "supply": "缺素材",
    "model": "待模型处理",
    "review": "待人审",
    "revise": "待返修",
    "dispute": "待处理分歧",
    "ruling": "待仲裁",
    "ready": "可送验",
    "submitted": "待验收",
    "returned": "验收退回",
    "accepted": "已验收",
}
RESULTS = {
    "QQ": "共同通过",
    "QUQ": "漏放",
    "UQQ": "误杀",
    "UQUQ": "共同拒绝",
    "no_resource": "无素材",
    "pending": "未执行",
    "timeout": "运行超时",
    "assisted": "非独立结果",
    "model_version": "模型版本未对齐",
    "MR": "转人工",
    "no_human": "缺人审",
    "human_version": "人审版本未对齐",
}
ACTIONS = {
    "create": "任务入库",
    "record": "录入模型结果",
    "replay": "模拟重跑",
    "review": "独立人审",
    "appeal": "提交申诉",
    "uphold": "支持申诉",
    "deny": "驳回申诉",
    "revise": "更新图稿",
    "submit": "整单送验",
    "accept": "验收通过",
    "return": "验收退回",
}
RUN_VALUES = ("Q", "UQ", "MR", "timeout", "pending")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, limit=500):
    require(
        isinstance(value, str)
        and 0 < len(value.strip()) <= limit
        and len(value) <= limit
        and not any(ord(ch) < 32 and ch not in "\r\n\t" for ch in value)
        and not any(0xD800 <= ord(ch) <= 0xDFFF for ch in value),
        f"请填写 1–{limit} 字的有效文本。",
    )
    return " ".join(value.split())


def task_record(pid, lang, raw_lang, batch, scope, topic):
    return dict(
        id=pid,
        rev=0,
        lang=lang,
        raw_lang=raw_lang,
        batch=batch,
        scope=scope,
        topic=topic,
        images=[],
        appeal={"state": "none"},
        acceptance={"state": "open"},
        appeals=[],
        inspections=[],
        round=1,
    )


def result(verdict, version, note="", origin="blind"):
    return dict(verdict=verdict, version=version, note=note, origin=origin)


def image_record(pid, source, target, version, resource, tag, models, human):
    return dict(
        id=pid,
        source=source,
        target=target,
        version=version,
        resource=resource,
        tag=tag,
        models=models,
        human=human,
        waiver=False,
        repair="",
    )


def usable(image, model="B"):
    run = image["models"][model]
    return (
        image["resource"]
        and run["origin"] == "blind"
        and run["version"] == image["version"]
        and run["verdict"] in ("Q", "UQ", "MR")
    )


def reviewed(im):
    return bool(im["human"] and im["human"]["version"] == im["version"])


def disputed(task):
    return [
        im
        for im in task["images"]
        if usable(im)
        and im["models"]["B"]["verdict"] in ("UQ", "MR")
        and not im["waiver"]
        and not im["repair"]
    ]


def stage(task):
    require(bool(task["images"]), "请先导入至少一张图稿。")
    state = task["acceptance"]["state"]
    if state != "open":
        return state
    if task["appeal"]["state"] == "pending":
        return "ruling"
    images = task["images"]
    if any(not im["resource"] for im in images):
        return "supply"
    if not all(usable(im) for im in images):
        return "model"
    if any(im["repair"] for im in images):
        return "revise"
    if not all(reviewed(im) for im in images):
        return "review"
    if any(im["human"]["verdict"] == "UQ" for im in images):
        return "revise"
    if any(im["models"]["B"]["verdict"] == "UQ" for im in disputed(task)):
        return "dispute"
    return "ready"


def allowed(task):
    phase = stage(task)
    if phase == "ruling":
        return ["uphold", "deny"]
    if phase == "submitted":
        return ["accept", "return"]
    if phase == "accepted":
        return []
    if phase == "returned":
        return ["revise"]
    out = []
    if (
        task["appeal"]["state"] == "none"
        and all(usable(i) for i in task["images"])
        and disputed(task)
        and not any(i["repair"] for i in task["images"])
    ):
        out.append("appeal")
    if phase == "ready":
        out.append("submit")
    return out


def image_actions(task, im):
    phase = stage(task)
    if phase in ("ruling", "submitted", "accepted"):
        return []
    if phase == "returned":
        return ["revise"] if im["repair"] else []
    if not im["resource"]:
        return ["revise"]
    actions = []
    for model in ("A", "B"):
        if not usable(im, model):
            actions.append("record" + model)
            if im.get("demo"):
                actions.append("replay" + model)
    if not reviewed(im):
        actions.append("review")
    if (
        im["repair"]
        or (reviewed(im) and im["human"]["verdict"] == "UQ")
        or (usable(im) and im["models"]["B"]["verdict"] == "UQ" and not im["waiver"])
    ):
        actions.append("revise")
    return actions


def replay(image):
    """Scripted only. Never read the independent review or use it as a fallback."""
    given = image["target"]
    demo = image["demo"]
    if given == demo["good"]:
        return "Q", "模拟规则匹配预设正确译文。"
    if given == demo["bad"]:
        return "UQ", demo["reason"]
    return "MR", "不在预设译文中，转人工核对。"


def change(task, payload):
    """Mutate the in-transaction copy only. The store controls optimistic revision checks."""
    action = payload.get("action")
    require(isinstance(action, str) and action in ACTIONS and action != "create", "未知操作。")
    if action in ("record", "replay", "review", "revise"):
        im = next((x for x in task["images"] if x["id"] == payload.get("image")), None)
        require(im is not None, "图稿不属于此单。")
        model = payload.get("model")
        if action in ("record", "replay"):
            require(model in ("A", "B"), "须指定 A 或 B。")
        key = action + model if action in ("record", "replay") else action
        require(
            key in image_actions(task, im), "当前状态不允许此操作，已有同版判定时请先核查历史。"
        )
        if action in ("record", "replay"):
            if action == "replay":
                verdict, note = replay(im)
            else:
                verdict = payload.get("verdict")
                require(verdict in ("Q", "UQ", "MR", "timeout"), "请选择返回状态。")
                note = text(payload.get("note"))
            im["models"][model] = result(verdict, im["version"], note)
            return f"{im['id']} · {model} · {verdict} · {note}"
        note = text(payload.get("note"))
        if action == "review":
            verdict = payload.get("verdict")
            require(verdict in ("Q", "UQ"), "须明确给出人工 Q 或 UQ。")
            im["human"] = {"verdict": verdict, "version": im["version"], "note": note}
            return f"{im['id']} · 人工 {verdict} · {note}"
        target = text(payload.get("target"))
        require(target != im["target"] or not im["resource"], "修订稿须与当前译文不同。")
        im.update(
            target=target,
            resource=True,
            version=im["version"] + 1,
            human=None,
            waiver=False,
            repair="",
            models={m: result("pending", None) for m in ("A", "B")},
        )
        task["round"] += 1
        task["appeal"] = {"state": "none"}
        task["acceptance"] = {"state": "open"}
        return f"{im['id']} · 更新为 v{im['version']} · {note}"

    require(
        action in allowed(task),
        "请先完成当前节点。未配齐人审、未处理的拒绝或已封存的任务不能直接送验。",
    )
    note = text(payload.get("note")) if action != "submit" else "已核对全部图稿，提交本轮验收。"
    if action == "appeal":
        issue = {
            "state": "pending",
            "round": task["round"],
            "reason": note,
            "images": [
                dict(id=i["id"], version=i["version"], verdict=i["models"]["B"]["verdict"])
                for i in disputed(task)
            ],
        }
        task["appeal"] = issue
        task["appeals"].append(copy.deepcopy(issue))
    elif action in ("uphold", "deny"):
        state = "upheld" if action == "uphold" else "denied"
        task["appeal"].update(state=state, ruling=note)
        task["appeals"][-1].update(state=state, ruling=note)
        for ref in task["appeal"]["images"]:
            im = next(i for i in task["images"] if i["id"] == ref["id"])
            if state == "upheld":
                im["waiver"] = True
            else:
                im["repair"] = note
    elif action == "submit":
        submission = dict(
            state="submitted",
            round=task["round"],
            versions={i["id"]: i["version"] for i in task["images"]},
        )
        task["acceptance"] = submission
        task["inspections"].append(copy.deepcopy(submission))
    else:
        state = "accepted" if action == "accept" else "returned"
        flagged = payload.get("images", [])
        require(
            isinstance(flagged, list)
            and all(isinstance(x, str) for x in flagged)
            and len(flagged) == len(set(flagged))
            and set(flagged) <= {i["id"] for i in task["images"]},
            "退回的图稿编号无效。",
        )
        require(bool(flagged) == (state == "returned"), "退回须勾选问题图稿，通过时请清空勾选。")
        for im in task["images"]:
            if im["id"] in flagged:
                im["repair"] = note
        for current in (task["acceptance"], task["inspections"][-1]):
            current.update(state=state, note=note, images=flagged)
    return f"第 {task['round']} 轮 · {note}"
