"""Loopback contract tests with isolated storage and stubbed business rules."""

import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from qa import server, service


def review(task, payload):
    task["review"] = payload["value"]
    return "已确认"


class HttpTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        static = root / "site"
        static.mkdir()
        (static / "index.html").write_text("<html>QA</html>", encoding="utf-8")
        patches = [
            patch.object(server, "STATIC", static),
            patch.object(service, "view", lambda rows, q: dict(rows=rows, filters=q), create=True),
            patch.object(service, "info", lambda task: {"version": task["rev"]}, create=True),
            patch.object(service, "change", review, create=True),
            patch.object(
                service,
                "parse_csv",
                lambda raw: [{"id": "QA-1", "rev": 0, "text": raw}],
                create=True,
            ),
            patch.object(
                service,
                "export_csv",
                lambda rows, q: f"范围,数量\r\n{q['scope']},{len(rows)}\r\n",
                create=True,
            ),
        ]
        for stub in patches:
            stub.start()
            self.addCleanup(stub.stop)
        try:
            app = server.Server(0, root / "store", empty=True)
        except PermissionError:
            self.skipTest("Loopback access is unavailable")
        self.addCleanup(app.server_close)
        self.port = app.server_port
        worker = Thread(target=app.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(app.shutdown)

    def request(self, path, payload=None, status=200, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=6)
        body = payload
        if body is not None:
            headers.setdefault("X-QA", "1")
            headers.setdefault("Content-Type", "application/json; charset=utf-8")
            if not isinstance(body, bytes):
                body = json.dumps(payload, ensure_ascii=False).encode()
        try:
            conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
            res = conn.getresponse()
            data = res.read()
            self.assertEqual(res.status, status, data[:200])
            self.assertEqual(res.getheader("Cache-Control"), "no-store")
            self.assertEqual(res.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(int(res.getheader("Content-Length")), len(data))
            kind = res.getheader("Content-Type").split(";")[0]
            if kind == "text/html":
                return data.decode()
            if kind == "text/csv":
                self.assertTrue(res.getheader("Content-Disposition").startswith("attachment;"))
                self.assertTrue(data.startswith(b"\xef\xbb\xbf"))
                return data.decode("utf-8-sig")
            self.assertEqual(kind, "application/json")
            obj = json.loads(data)
            if status >= 400:
                self.assertEqual(set(obj), {"error"})
                self.assertTrue(obj["error"])
            return obj
        finally:
            conn.close()

    def test_view_import_review_history_export(self):
        query = urlencode(dict(scope="weekly", topic="图书馆"))
        self.assertEqual(
            self.request("/api/view?" + query),
            {"rows": [], "filters": {"scope": "weekly", "topic": "图书馆"}},
        )
        row = {"csv": "示例"}
        self.assertEqual(self.request("/api/import", row, 201), {"count": 1, "skipped": 0})
        cmd = dict(id="QA-1", action="review", value="ok", rev=0)
        self.assertEqual(self.request("/api/act", cmd), {"rev": 1})
        self.request("/api/act", cmd, 409)
        self.request("/api/import", {"csv": "冲突"}, 409)
        self.assertEqual(self.request("/api/import", row, 201), {"count": 0, "skipped": 1})
        detail = self.request("/api/task?id=QA-1")
        self.assertEqual(detail["info"], {"version": 1})
        self.assertEqual(detail["task"]["review"], "ok")
        self.assertEqual([e["action"] for e in detail["events"]], ["review", "create"])
        self.assertEqual(self.request("/api/view")["rows"], [detail["task"]])
        for kind in ["template", "images", "summary", "appeals", "issues"]:
            self.assertEqual(
                self.request("/api/export?kind=" + kind + "&" + query), "范围,数量\r\nweekly,1\r\n"
            )

    def test_only_static_home_accepts_external_navigation(self):
        nav = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate"}
        self.assertEqual(self.request("/", **nav), "<html>QA</html>")
        self.request("/api/view", status=403, **nav)
        self.request("/api/import", {"csv": "test"}, 403, **nav)
        self.request("/", status=403, Host="other.invalid")
        self.request("/api/view", status=403, Origin="http://localhost:1234")
        for headers in ({"Content-Type": "text/plain"}, {"X-QA": ""}):
            self.request("/api/import", {"csv": "test"}, 403, **headers)
        for path in ("/qa/service.py", "/../run.py", "/.qalab/qa.sqlite3", "/api/task?id=unknown"):
            self.request(path, status=404)
        self.request("/api/act", dict(id="missing", action="review", rev=0), 404)
        self.assertEqual(self.request("/api/view")["rows"], [])

    def test_invalid_requests_are_rejected_without_echoing_input(self):
        self.request("/api/import", b"", 413)
        self.request("/api/import", b"x", 413, **{"Content-Length": str(server.MAX_BODY + 1)})
        for data in (
            b'{"private":"x"',
            b'{"private":NaN}',
            b'{"private":1e500}',
            b'"\\ud900"',
            b'{"private":1,"private":2}',
            b"\xff",
            b"[]",
            b"{}",
            b"null",
        ):
            result = self.request("/api/import", data, 400)
            self.assertNotIn("private", result["error"])
        self.request("/api/view?lang=en&lang=ko", status=400)
        self.request("/api/export?kind=unrecognized", status=400)
        self.request("/api/act", {}, 400)
        self.assertEqual(self.request("/api/view")["rows"], [])
