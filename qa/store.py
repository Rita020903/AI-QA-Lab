"""Append-only task revisions and transactional imports for one local workspace."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from . import release, service


class Conflict(ValueError):
    """The submitted revision or original task conflicts with persisted data."""


class Missing(LookupError):
    """Unknown task ID."""


def pack(value, *, canonical=False):
    return json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=canonical
    )


def task_id(value):
    if (
        not isinstance(value, str)
        or not value.isascii()
        or not value.isprintable()
        or not value.strip()
    ):
        raise ValueError("请提供有效的任务编号。")
    return value


class Store:
    def __init__(self, directory, empty=False):
        folder = Path(directory)
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "qa.sqlite3"
        with self.connect(write=True) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS history (
                    id TEXT NOT NULL,
                    rev INTEGER NOT NULL CHECK(rev >= 0),
                    at TEXT NOT NULL,
                    action TEXT NOT NULL,
                    note TEXT NOT NULL,
                    snapshot TEXT NOT NULL,
                    PRIMARY KEY (id, rev)
                )""")
            db.execute("""
                CREATE TABLE IF NOT EXISTS release_notes (
                    id INTEGER PRIMARY KEY,
                    scope TEXT NOT NULL,
                    at TEXT NOT NULL,
                    revisions TEXT NOT NULL,
                    note TEXT NOT NULL,
                    evidence TEXT NOT NULL
                )""")
            db.execute("CREATE INDEX IF NOT EXISTS note_scope ON release_notes(scope, id)")
            # Mark even an explicitly empty workspace as initialized. Reopening
            # it without the flag must not mix sample tasks into personal data.
            db.execute("CREATE TABLE IF NOT EXISTS metadata (name TEXT PRIMARY KEY)")
            if not db.execute("SELECT 1 FROM metadata WHERE name='initialized'").fetchone():
                if not empty and not db.execute("SELECT 1 FROM history LIMIT 1").fetchone():
                    self._add(db, service.seeds(), "模拟任务建档")
                db.execute("INSERT INTO metadata(name) VALUES ('initialized')")

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                # Lock before comparing revisions, even for concurrent HTTP requests.
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    @staticmethod
    def _append(db, task, action, note):
        at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        db.execute(
            "INSERT INTO history(id,rev,at,action,note,snapshot) VALUES (?,?,?,?,?,?)",
            (task["id"], task["rev"], at, action, note, pack(task)),
        )

    @classmethod
    def _add(cls, db, tasks, note):
        count = skipped = 0
        for task in tasks:
            key = task_id(task.get("id"))
            if type(task.get("rev")) is not int or task["rev"] != 0:
                raise ValueError("新建任务的修订号必须为 0。")
            # Compare to the original submission, not the current review state.
            created = db.execute(
                "SELECT snapshot FROM history WHERE id=? AND rev=0", (key,)
            ).fetchone()
            if created is not None:
                if pack(json.loads(created[0]), canonical=True) != pack(task, canonical=True):
                    raise Conflict(f"任务 {key} 与原始记录有冲突，整批未导入。")
                skipped += 1
                continue
            cls._append(db, task, "create", note)
            count += 1
        return {"count": count, "skipped": skipped}

    def ingest(self, csv_text):
        if not isinstance(csv_text, str) or not csv_text.strip():
            raise ValueError("请提供 CSV 文本。")
        tasks = service.parse_csv(csv_text)
        with self.connect(write=True) as db:
            return self._add(db, tasks, "从 CSV 导入")

    def list_tasks(self, initial=False):
        with self.connect() as db:
            if initial:
                return [
                    json.loads(row[0])
                    for row in db.execute("SELECT snapshot FROM history WHERE rev=0 ORDER BY id")
                ]
            rows = db.execute("""
                SELECT snapshot FROM history
                JOIN (SELECT id, MAX(rev) AS rev FROM history GROUP BY id) USING(id, rev)
                ORDER BY id""")
            return [json.loads(raw) for (raw,) in rows]

    def comparison(self, query):
        # Read both versions together, so a concurrent import cannot change one denominator.
        with self.connect() as db:
            rows = db.execute("""
                SELECT first.snapshot, last.snapshot
                FROM (SELECT id, MAX(rev) AS rev FROM history GROUP BY id) AS heads
                JOIN history AS first ON first.id=heads.id AND first.rev=0
                JOIN history AS last ON last.id=heads.id AND last.rev=heads.rev
                ORDER BY heads.id""")
            initial, current = [], []
            for before, after in rows:
                initial.append(json.loads(before))
                current.append(json.loads(after))
            result = service.comparison(initial, current, query)
            result["release"] = release.evidence(result, query)
            selected = release.filters(query)
            result["release_filters"] = selected
            head = pack({t["id"]:t["rev"] for t in result["tasks"]}, canonical=True)
            result["decisions"] = [
                dict(id=key, at=at, outdated=versions != head, evidence=json.loads(evidence), **json.loads(note))
                for key, at, versions, note, evidence in db.execute(
                    "SELECT id,at,revisions,note,evidence FROM release_notes WHERE scope=? ORDER BY id DESC LIMIT 20",
                    (pack(selected, canonical=True),)
                )
            ]
        return result

    def record_decision(self, payload):
        """Append a scoped decision only if the signs and last note are still current."""
        selected = release.filters(payload.get("filters"))
        scope = pack(selected, canonical=True)
        with self.connect(write=True) as db:
            rows = db.execute("""
                SELECT snapshot FROM history
                JOIN (SELECT id, MAX(rev) AS rev FROM history GROUP BY id) USING(id, rev)
                ORDER BY id""")
            view = service.view([json.loads(row[0]) for row in rows], selected)
            revisions = {t["id"]:t["rev"] for t in view["tasks"]}
            last = db.execute("SELECT COALESCE(MAX(id),0) FROM release_notes WHERE scope=?",
                              (scope,)).fetchone()[0]
            supplied = payload.get("revisions")
            if (not isinstance(supplied, dict) or any(type(v) is not int for v in supplied.values())
                    or supplied != revisions or type(payload.get("previous")) is not int
                    or payload["previous"] != last):
                raise Conflict("评审数据或记录已更新，请刷新后重试。")
            evidence = release.evidence(view, selected)
            note = release.recommendation(payload, evidence)
            at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            key = db.execute(
                "INSERT INTO release_notes(scope,at,revisions,note,evidence) VALUES (?,?,?,?,?)",
                (scope, at, pack(revisions, canonical=True), pack(note), pack(evidence)),
            ).lastrowid
        return dict(id=key, at=at)

    def detail(self, key):
        key = task_id(key)
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT at,rev,action,note,snapshot FROM history
                WHERE id=? ORDER BY rev DESC""",
                (key,),
            )
            events = [
                dict(at=at, rev=rev, action=action, note=note, task=json.loads(raw))
                for at, rev, action, note, raw in rows
            ]
        if not events:
            raise Missing("没有找到这个任务。")
        return {"task": events[0]["task"], "events": events}

    @staticmethod
    def _current(db, key, rev):
        if type(rev) is not int or rev < 0:
            raise ValueError("请提供非负整数修订号。")
        row = db.execute(
            """
            SELECT rev,snapshot FROM history
            WHERE id=? ORDER BY rev DESC LIMIT 1""",
            (key,),
        ).fetchone()
        if row is None:
            raise Missing("没有找到这个任务。")
        if row[0] != rev:
            raise Conflict("任务已被更新，本次操作未保存。请刷新后重新核对。")
        return json.loads(row[1])

    def _change(self, db, task, payload):
        key, rev = task["id"], task["rev"]
        note = service.change(task, payload)
        if task["id"] != key or task["rev"] != rev:
            raise ValueError("处理过程中不能更改任务标识。")
        task["rev"] = rev + 1
        self._append(db, task, payload["action"], note)

    def act(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("请提供 JSON 对象。")
        key = task_id(payload.get("id"))
        action = payload.get("action")
        if not isinstance(action, str) or not action.strip() or action == "create":
            raise ValueError("请提供有效的操作。")
        with self.connect(write=True) as db:
            task = self._current(db, key, payload.get("rev"))
            self._change(db, task, payload)
        return {"rev": task["rev"]}

    def retry(self, payload):
        """Replay timed-out examples only. Each image produces one durable revision."""
        if not isinstance(payload, dict) or payload.get("model") not in ("A", "B"):
            raise ValueError("请选择模型 A 或 B。")
        model, items = payload["model"], payload.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 100:
            raise ValueError("一次可补跑 1 至 100 张图稿。")
        selected = {}
        total = 0
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("请核对补跑任务。")
            key = task_id(item.get("id"))
            if key in selected:
                raise ValueError("补跑请求中不能重复任务编号。")
            ids = item.get("images")
            if not isinstance(ids, list) or not ids or total + len(ids) > 100:
                raise ValueError("每单至少选择一张图稿，合计不超过 100 张。")
            if not all(isinstance(i, str) and i.strip() for i in ids) or len(set(ids)) != len(ids):
                raise ValueError("同一任务内的图稿编号不能为空或重复。")
            total += len(ids)
            selected[key] = (item.get("rev"), ids)
        with self.connect(write=True) as db:
            for key, (rev, ids) in selected.items():
                task = self._current(db, key, rev)
                images = {im["id"]: im for im in task["images"]}
                for iid in ids:
                    image = images.get(iid)
                    if image is None:
                        raise Missing("任务中没有这张图稿。")
                    if not image.get("demo") or image["models"][model]["verdict"] != "timeout":
                        raise ValueError("只能批量补跑所选模型超时的模拟图稿。")
                    # Reuse the normal transition checks, including frozen review and
                    # acceptance states. Never trust a client-supplied prediction.
                    self._change(db, task, {"action": "replay", "image": iid, "model": model})
        return {"tasks": len(selected), "images": total}
