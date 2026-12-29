"""Decision notes preserve exactly the reviewed sample, even after retries."""
import base64
import json
from tempfile import TemporaryDirectory
import unittest

from qa.store import Conflict, Store


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)
        self.query = {"scope": "weekly", "lang": "", "batch": ""}

    def view(self):
        return self.store.comparison(self.query)

    def submit(self, view, **kwargs):
        payload = dict(filters=self.query, revisions={t["id"]: t["rev"] for t in view["tasks"]},
                       previous=view["decisions"][0]["id"] if view["decisions"] else 0,
                       decision="hold", reason="Check the English leakage.", pilot="")
        return self.store.record_decision({**payload, **kwargs})

    def test_preserve_audit_evidence_after_spanish_retry(self):
        before = self.view()
        self.assertEqual(before["release"]["common"]["n"], 29)
        self.assertEqual(before["release"]["empty"], ["es"])
        self.assertEqual([x["id"] for x in before["release"]["losses"]], ["EN-01", "EN-02"])
        self.submit(before)
        self.store.retry(dict(model="B", items=[
            dict(id=t["id"], rev=t["rev"], images=t["retries"]["B"])
            for t in before["tasks"] if t["lang"] == "es"
        ]))
        after = self.view()
        self.assertEqual(after["release"]["common"]["n"], 35)
        self.assertEqual(after["release"]["common"]["b"], 32)
        self.assertEqual(after["release"]["missing"]["es"], 2)
        self.assertEqual(after["release"]["empty"], [])
        self.assertTrue(after["decisions"][0]["outdated"])
        self.assertEqual(after["decisions"][0]["evidence"], before["release"])
        self.submit(after, decision="sample")
        final = self.view()
        self.assertEqual(final["summary"], after["summary"])
        self.assertFalse(final["decisions"][0]["outdated"])
        self.assertEqual(len(final["decisions"]), 2)

    def test_reject_stale_and_duplicate_submissions(self):
        before = self.view()
        self.submit(before)
        with self.assertRaises(Conflict):
            self.submit(before)
        current = self.view()
        with self.assertRaises(Conflict):
            self.submit(current, revisions={"ES-01": 0})
        with self.assertRaises(Conflict):
            self.submit(current, revisions={t["id"]: False for t in current["tasks"]})

    def test_scope_and_controlled_pilot(self):
        before = self.view()
        for fields in [dict(decision="ship"), dict(reason=" "), dict(decision="pilot"),
                       dict(decision="pilot", pilot="en"), dict(decision="pilot", pilot="es"),
                       dict(decision="hold", pilot="pt")]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                self.submit(before, **fields)
        self.submit(before, decision="pilot", pilot="pt")
        self.query["lang"] = "en"
        scoped = self.view()
        self.assertEqual(scoped["decisions"], [])
        self.assertEqual(scoped["release"]["common"]["n"], 5)
        self.assertEqual(scoped["release"]["common"]["a"], 4)
        self.assertEqual(scoped["release"]["common"]["b"], 3)
        self.submit(scoped)
        self.query.update(scope="targeted", lang="")
        self.assertEqual(self.view()["decisions"], [])

    def test_demo_scenario_only_replays_eligible_sample_signs(self):
        from demo.dispatch import prepare_scenario
        self.assertEqual(prepare_scenario(self.store, "unknown"), 0)
        self.assertEqual(prepare_scenario(self.store, "es-retry"), 8)
        self.assertEqual(prepare_scenario(self.store, "es-retry"), 0)
        view = self.view()
        self.assertEqual(view["release"]["common"]["n"], 35)
        self.assertEqual(view["initial"]["common"]["n"], 29)
        self.assertEqual(view["summary"]["models"]["B"]["counts"]["timeout"], 1)

    def test_in_memory_browser_api_preserves_server_evidence(self):
        from demo.dispatch import initialize, dispatch

        def api(path, payload=None, status=200):
            body = base64.b64encode(json.dumps(payload).encode()).decode() if payload else ""
            response = json.loads(dispatch("POST" if payload else "GET", "/api/" + path, body))
            self.assertEqual(response["status"], status)
            return json.loads(base64.b64decode(response["body"]))

        initialize("qa", "es-retry")
        view = api("view?scope=weekly&compare=1")
        self.assertEqual(view["release"]["common"]["n"], 35)
        payload = dict(previous=0, decision="hold", reason="Check EN-02.",
                       filters=view["release_filters"], evidence={"leaks":0},
                       revisions={t["id"]:t["rev"] for t in view["tasks"]})
        api("decisions", payload, 201)
        api("decisions", payload, 409)
        note = api("view?scope=weekly&compare=1")["decisions"][0]
        self.assertEqual(note["evidence"], view["release"])
        self.assertEqual(note["evidence"]["leaks"], 1)
