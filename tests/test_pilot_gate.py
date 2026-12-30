import tempfile
import unittest
from qa.store import Store


class GateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = Store(tmp.name)

    def test_batch_cannot_hide_english_regressions(self):
        v = self.store.comparison(dict(scope="weekly", batch="W-02", lang="en"))
        self.assertEqual(v["release"]["common"]["n"], 1)
        self.assertNotIn("en", v["release"]["pilots"])
        self.assertIn("batch", v["release"]["blocked"]["en"])

    def test_no_pilot_on_shared_false_rejection_even_with_forged_evidence(self):
        v = self.store.comparison(dict(scope="targeted", lang="pt"))
        self.assertEqual(v["release"]["common"]["b"], 0)
        with self.assertRaises(ValueError):
            self.store.record_decision(dict(filters=v["release_filters"], previous=0,
                decision="pilot", reason="PT", pilot="pt", evidence={"pilots":["pt"]},
                revisions={t["id"]: t["rev"] for t in v["tasks"]}))
        self.assertIn("false_reject", v["release"]["blocked"]["pt"])

    def test_support_and_scope(self):
        v = self.store.comparison({"scope":"weekly"})
        self.assertEqual(v["release"]["pilots"], ["de"])
        self.assertIn("challenge", v["release"]["blocked"]["pt"])
        self.assertIn("false_pass", v["release"]["blocked"]["en"])
        self.assertIn("sample", v["release"]["blocked"]["es"])
        self.assertEqual(v["release"]["blocked"]["de"], [])

    def test_product_report(self):
        import evaluate_product as product
        from pathlib import Path
        import json
        probes = product.compare()
        self.assertEqual([sum(r[k] == r["expected"] for r in probes) for k in ("legacy","current")], [3,8])
        rows = json.loads((Path(product.__file__).parent / "docs/qwen-local.json").read_text(encoding="utf-8"))["cases"]
        for priority, expected in [(False, (39,9)), (True,(38,4))]:
            stats = product.review(rows, 32, priority)
            self.assertEqual((stats["remaining"], stats["condition_or_omission"]), expected)
