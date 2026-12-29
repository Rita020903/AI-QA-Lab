"""Atomic timeout recovery using the real sample generator and replay rules."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import csv
import http.client
import io
import json
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
import unittest

from qa import service
from qa.server import Server
from qa.store import Conflict, Missing, Store


def ref(key="ES-01", rev=0, images=("1", "2")):
    return {"id": key, "rev": rev, "images": list(images)}


def batch(*items, model="B"):
    return {"model": model, "items": list(items)}


class RetryTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.store = Store(tmp.name)

    def test_recovery_preserves_initial_comparison_and_each_intermediate_result(self):
        query = {"scope": "weekly", "lang": "es"}
        before = self.store.comparison(query)
        self.assertEqual(before["summary"]["models"]["B"]["returned"], 0)
        items = [ref(t["id"], t["rev"], t["retries"]["B"]) for t in before["tasks"]]
        self.assertEqual(self.store.retry(batch(*items)), {"tasks": 4, "images": 8})
        reopened = Store(self.folder)
        after = reopened.comparison(query)
        self.assertEqual(after["initial"], before["summary"])
        self.assertEqual(after["changed"], 4)
        self.assertEqual(after["revised"], 0)
        self.assertEqual(after["summary"]["models"]["B"]["returned"], 8)
        self.assertEqual(after["summary"]["models"]["A"], before["summary"]["models"]["A"])
        self.assertFalse(any(t["retries"]["B"] for t in after["tasks"]))
        events = reopened.detail("ES-01")["events"]
        self.assertEqual(
            [(e["rev"], e["action"]) for e in events], [(2, "replay"), (1, "replay"), (0, "create")]
        )
        self.assertEqual(
            [[i["models"]["B"]["verdict"] for i in e["task"]["images"]] for e in events],
            [["Q", "UQ"], ["Q", "timeout"], ["timeout", "timeout"]],
        )
        for row in after["tasks"]:
            unchanged = reopened.detail(row["id"])["events"]
            initial = unchanged[-1]["task"]
            for event in unchanged:
                for im, old in zip(event["task"]["images"], initial["images"]):
                    self.assertEqual(im["human"], old["human"])
                    self.assertEqual(im["models"]["A"], old["models"]["A"])

    def test_late_error_rolls_back_revisions_across_tasks_and_within_one_task(self):
        first = self.store.detail("ES-01")
        for bad, err in [
            (ref("ES-02", rev=1), Conflict),
            (ref("ES-02", rev=False), ValueError),
            (ref("EN-01"), ValueError),
            (ref("unknown"), Missing),
            (ref("ES-02", images=["1", "missing"]), Missing),
        ]:
            with self.subTest(bad=bad), self.assertRaises(err):
                self.store.retry(batch(ref(), bad))
            self.assertEqual(self.store.detail("ES-01"), first)
            self.assertEqual(len(self.store.detail("ES-02")["events"]), 1)
        self.store.retry(batch(ref(images=["2"])))
        with self.assertRaises(Conflict):
            self.store.retry(batch(ref(images=["1"])))
        with self.assertRaises(ValueError):
            self.store.retry(batch(ref(rev=1, images=["1", "2"])))
        self.assertEqual(self.store.detail("ES-01")["task"]["rev"], 1)

    def test_malformed_or_repeated_entries_are_rejected(self):
        for invalid in (
            None,
            [],
            {},
            batch(),
            batch(None),
            batch(ref(), model="C"),
            batch(ref(), model="A"),
            batch(ref(), ref()),
            batch(ref(images=["1", "1"])),
            batch(ref(images=[])),
            batch(ref(images=[1])),
            batch(ref(images=[{}])),
            batch({"id": "ES-01", "rev": 0, "images": "1"}),
            batch(ref(images=[str(i) for i in range(101)])),
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.store.retry(invalid)
        self.assertEqual(self.store.detail("ES-01")["task"]["rev"], 0)

    def test_imported_timeouts_and_frozen_tasks_cannot_be_replayed(self):
        template = service.export_csv([], {"kind": "template"})
        reader = csv.DictReader(io.StringIO(template))
        row = next(reader)
        row.update(b="timeout", b_origin="blind", b_version=row["version"])
        out = io.StringIO(newline="")
        writer = csv.DictWriter(out, fieldnames=reader.fieldnames)
        writer.writeheader()
        writer.writerow(row)
        self.store.ingest(out.getvalue())
        external = ref(row["task"], images=[row["image"]])
        with self.assertRaises(ValueError):
            self.store.retry(batch(ref(), external))
        self.assertEqual(self.store.detail("ES-01")["task"]["rev"], 0)
        self.assertEqual(self.store.detail(row["task"])["task"]["rev"], 0)

        # An A timeout can coexist with a completed B-based acceptance.
        accepted = self.store.detail("JA-01")["task"]
        self.assertEqual(accepted["acceptance"]["state"], "accepted")
        accepted["id"] = "closed"
        accepted["images"][0]["models"]["A"]["verdict"] = "timeout"
        with self.store.connect(write=True) as db:
            self.store._add(db, [accepted], "已封存")
        with self.assertRaises(ValueError):
            self.store.retry(batch(ref("closed", images=["1"]), model="A"))
        self.assertEqual(self.store.detail("closed")["task"], accepted)

    def test_hundred_image_limit_is_batch_wide_and_model_specific(self):
        base = self.store.detail("ES-01")["task"]
        for image in base["images"]:
            image["models"]["A"]["verdict"] = "timeout"
        tasks = [{**deepcopy(base), "id": f"R{n}"} for n in range(51)]
        with self.store.connect(write=True) as db:
            self.store._add(db, tasks, "边界测试")
        refs = [ref(t["id"]) for t in tasks[:50]]
        with self.assertRaises(ValueError):
            self.store.retry(batch(*refs, ref("R50", images=["1"]), model="A"))
        self.assertEqual(self.store.retry(batch(*refs, model="A")), {"tasks": 50, "images": 100})
        self.assertEqual(self.store.detail("R50")["task"]["rev"], 0)
        first = self.store.detail("R0")["task"]["images"][0]
        self.assertEqual(first["models"]["A"]["verdict"], "Q")
        self.assertEqual(first["models"]["B"]["verdict"], "timeout")

    def test_competing_batches_commit_only_once(self):
        barrier = Barrier(2, timeout=5)

        def run(_):
            barrier.wait()
            try:
                self.store.retry(batch(ref(), ref("ES-02")))
                return "saved"
            except Conflict:
                return "stale"

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(run, range(2)), ["saved", "stale"])
        for key in ["ES-01", "ES-02"]:
            self.assertEqual(len(self.store.detail(key)["events"]), 3)

    def test_http_retry_uses_same_origin_json_and_version_checks(self):
        try:
            server = Server(0, self.folder)
        except PermissionError:
            self.skipTest("Loopback access is unavailable")
        self.addCleanup(server.server_close)
        worker = Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        worker.start()
        self.addCleanup(worker.join, 5)
        self.addCleanup(server.shutdown)

        def post(payload, expected, **extra):
            conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            headers = {"Content-Type": "application/json", "X-QA": "1", **extra}
            try:
                conn.request("POST", "/api/retry", body=json.dumps(payload), headers=headers)
                response = conn.getresponse()
                data = json.loads(response.read())
                self.assertEqual(response.status, expected, data)
                return data
            finally:
                conn.close()

        body = batch(ref())
        for headers in (
            {"X-QA": ""},
            {"Content-Type": "text/plain"},
            {"Origin": "https://example.org"},
        ):
            self.assertIn("error", post(body, 403, **headers))
        post(batch(ref("EN-01")), 400)
        post(batch(ref("missing")), 404)
        post(batch(ref(images=["unknown"])), 404)
        self.assertEqual(post(body, 200), {"tasks": 1, "images": 2})
        post(body, 409)
        self.assertEqual(len(self.store.detail("ES-01")["events"]), 3)
