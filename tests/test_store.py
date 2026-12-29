"""Exercise revision consistency with tiny synthetic tasks, independent of the corpus."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from qa import service
from qa.store import Conflict, Missing, Store


def sample(key="A", value=None):
    return {"id": key, "rev": 0, "entries": [{"decision": value}]}


def edit(task, payload):
    task["entries"][0]["decision"] = payload["value"]
    if payload["action"] == "invalid":
        raise ValueError("invalid decision")
    return "已核对"


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = tmp.name
        for name, replacement in [("change", edit), ("parse_csv", json.loads)]:
            stub = patch.object(service, name, replacement, create=True)
            stub.start()
            self.addCleanup(stub.stop)

    def test_first_start_is_transactional_and_seeds_once(self):
        with patch.object(service, "seeds", create=True) as seeds:
            seeds.return_value = [sample("Z"), sample("B"), sample("B", False)]
            with self.assertRaises(Conflict):
                Store(self.directory)
            seeds.return_value = [sample("Y"), sample("A")]
            expected = [sample("A"), sample("Y")]
            self.assertEqual(Store(self.directory).list_tasks(), expected)
            self.assertEqual(Store(self.directory, empty=True).list_tasks(), expected)
            self.assertEqual(Store(self.directory).list_tasks(), expected)
            self.assertEqual(seeds.call_count, 2)

    def test_empty_workspace_stays_empty_on_restart(self):
        with patch.object(service, "seeds", create=True) as seeds:
            Store(self.directory, empty=True)
            self.assertEqual(Store(self.directory).list_tasks(), [])
            seeds.assert_not_called()

    def test_roundtrip_snapshots_and_idempotent_reimport(self):
        store = Store(self.directory, empty=True)
        key = "00001234567890123456789"
        initial = sample(key)
        self.assertEqual(store.ingest(json.dumps([initial, initial])), {"count": 1, "skipped": 1})
        for rev, value in enumerate([False, True]):
            self.assertEqual(
                store.act(dict(id=key, rev=rev, action="review", value=value)), {"rev": rev + 1}
            )
        reopened = Store(self.directory)
        self.assertEqual(
            reopened.ingest(json.dumps([initial], sort_keys=True)), {"count": 0, "skipped": 1}
        )
        result = reopened.detail(key)
        self.assertEqual(reopened.list_tasks(), [result["task"]])
        self.assertEqual(result["task"], {**sample(key, True), "rev": 2})
        events = result["events"]
        self.assertEqual([event["rev"] for event in events], [2, 1, 0])
        self.assertEqual([event["action"] for event in events], ["review", "review", "create"])
        self.assertEqual(events[0]["note"], "已核对")
        self.assertEqual(events[1]["task"], {**sample(key, False), "rev": 1})
        self.assertEqual(events[2]["task"], initial)
        for event in events:
            self.assertIsNotNone(datetime.fromisoformat(event["at"]).tzinfo)

    def test_conflict_rolls_back_every_new_row_even_for_bool_vs_int(self):
        store = Store(self.directory, empty=True)
        store.ingest(json.dumps([sample("A", 1)]))
        with self.assertRaises(Conflict):
            store.ingest(json.dumps([sample("B"), sample("A", True)]))
        with self.assertRaises(Conflict):
            store.ingest(json.dumps([sample("C"), sample("C", False)]))
        self.assertEqual(store.list_tasks(), [sample("A", 1)])
        with self.assertRaises(Missing):
            store.detail("B")

    def test_invalid_changes_leave_no_partial_revision(self):
        store = Store(self.directory, empty=True)
        store.ingest(json.dumps([sample()]))
        original = store.detail("A")
        cmd = dict(id="A", rev=0, action="review", value=True)
        with self.assertRaises(Missing):
            store.act({**cmd, "id": "missing"})
        for bad in (
            {"action": "create"},
            {"action": "invalid"},
            {"rev": True},
            {"rev": "0"},
            {"rev": -1},
            {"id": []},
            {"action": None},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                store.act({**cmd, **bad})
        self.assertEqual(store.detail("A"), original)

    def test_two_connections_cannot_accept_one_revision_twice(self):
        store = Store(self.directory, empty=True)
        store.ingest(json.dumps([sample()]))
        gate = Barrier(2, timeout=5)

        def submit(value):
            other = Store(self.directory)
            gate.wait()
            try:
                other.act(dict(id="A", rev=0, action="review", value=value))
                return "saved"
            except Conflict:
                return "stale"

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(submit, [True, False]), ["saved", "stale"])
        self.assertEqual(len(store.detail("A")["events"]), 2)
        self.assertEqual(store.detail("A")["task"]["rev"], 1)
