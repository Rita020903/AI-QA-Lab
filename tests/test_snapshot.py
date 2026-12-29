"""End-to-end smoke checks against the actual application, without mocked endpoints."""

import csv
import io
import json
import tempfile
import threading
import unittest
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError
from qa.server import Server


class SnapshotAPI(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        try:
            server = Server(0, folder.name)
        except PermissionError:
            self.skipTest("Loopback access is unavailable")
        self.addCleanup(server.server_close)
        th = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        th.start()
        self.addCleanup(th.join, 4)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}/"
        self.client = build_opener(ProxyHandler({}))

    def call(self, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(
            self.url + path, data=data, headers={"Content-Type": "application/json", "X-QA": "1"}
        )
        with self.client.open(req, timeout=6) as r:
            body = r.read().decode("utf-8-sig")
            if r.headers.get_content_type() == "application/json":
                return json.loads(body)
            return body

    def test_initial_and_live_share_identical_selection(self):
        path = "api/view?compare=1&scope=weekly&lang=es&batch=W-01"
        before = self.call(path)
        self.assertEqual(before["initial"], before["summary"])
        self.assertEqual(before["summary"]["total"], 4)
        task = before["tasks"][0]
        self.call(
            "api/retry",
            {"model": "B", "items": [dict(id=task["id"], rev=0, images=task["retries"]["B"])]},
        )
        after = self.call(path)
        self.assertEqual((after["changed"], after["revised"]), (1, 0))
        self.assertEqual(after["initial"], before["summary"])
        self.assertEqual(after["summary"]["models"]["B"]["returned"], 2)
        for snap, expected in [("initial", 4), ("current", 2)]:
            raw = self.call(
                "api/export?kind=images&scope=weekly&lang=es&batch=W-01&snapshot=" + snap
            )
            rows = list(csv.DictReader(io.StringIO(raw)))
            self.assertEqual(len(rows), 4)
            self.assertEqual(sum(row["B判定"] == "timeout" for row in rows), expected)
        with self.assertRaises(HTTPError) as err:
            self.call("api/export?kind=images&snapshot=invalid")
        self.assertEqual(err.exception.code, 400)

    def test_revision_leaves_original_leakage_in_snapshot(self):
        detail = self.call("api/task?id=EN-02")
        self.assertEqual(detail["info"]["images"]["1"]["codes"]["B"], "QUQ")
        self.call(
            "api/act",
            dict(
                id="EN-02",
                rev=0,
                action="revise",
                image="1",
                target=detail["task"]["images"][0]["demo"]["good"],
                note="核对地点",
            ),
        )
        after = self.call("api/view?compare=1&lang=en")
        self.assertEqual((after["changed"], after["revised"]), (1, 1))
        self.assertEqual(after["initial"]["models"]["B"]["leakage"], 1)
        self.assertEqual(after["summary"]["models"]["B"]["leakage"], 0)
        self.assertEqual(after["summary"]["models"]["B"]["counts"]["pending"], 1)
        self.assertEqual(self.call("api/view?compare=1&scope=targeted")["changed"], 0)

    def test_assets_and_local_only_review_flow(self):
        for asset in ("", "app.js", "task.js", "style.css", "icon.svg"):
            self.assertTrue(self.call(asset))
        template = self.call("api/export?kind=template")
        created = self.call("api/import", {"csv": template})
        self.assertEqual(created, dict(count=1, skipped=0))
        for rev, step in enumerate(
            [
                dict(action="review", image="1", verdict="Q", note="编号匹配"),
                dict(action="appeal", note="请求复核楼层"),
                dict(action="uphold", note="同意本轮申诉"),
                dict(action="submit"),
                dict(action="accept", note="两图通过"),
            ]
        ):
            self.assertEqual(
                self.call("api/act", dict(step, id="TRY-01", rev=rev)), dict(rev=rev + 1)
            )
        last = self.call("api/task?id=TRY-01")
        self.assertEqual(last["info"]["stage"], "accepted")
        self.assertEqual(last["info"]["images"]["1"]["codes"]["B"], "UQQ")
        self.assertEqual(len(last["events"]), 6)
