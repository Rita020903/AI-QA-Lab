"""Offline checks on the published evaluation. No inference or network."""
from collections import Counter
from copy import deepcopy
import json
import unittest

import evaluate_model as study


class LocalStudy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads(study.REPORT.read_text(encoding="utf-8"))
        cls.rows = cls.report["cases"]

    def test_saved_predictions_and_prompt(self):
        study.check(self.report)
        self.assertEqual(len(self.rows), 144)
        for row in self.rows:
            for reversed_order in (False, True):
                chat = study.messages(row["source"], row["target"], row["lang"], reversed_order)
                self.assertEqual([r["role"] for r in chat], ["system", "user"])
                self.assertEqual(chat[1]["content"],
                                 f'中文原文：{row["source"]}\n{study.LANGS[row["lang"]]}译文：{row["target"]}')
                self.assertNotIn(row["id"], str(chat))
        self.assertEqual(Counter((r["pair"], r["reference"]) for r in self.rows),
                         Counter((k, v) for k in {x["pair"] for x in self.rows} for v in ("Q", "UQ")))
        self.assertEqual(Counter(r["lang"] for r in self.rows), {k: 24 for k in study.LANGS})

    def test_same_revision_only(self):
        rows = [dict(r, prediction="Q") for r in self.rows]
        scopes = study.score(rows)["sample"]
        self.assertEqual((scopes["weekly"]["paired"], scopes["weekly"]["aligned"]), (41, 35))
        self.assertEqual((scopes["targeted"]["paired"], scopes["targeted"]["aligned"]), (20, 13))
        self.assertEqual([scopes["weekly"][key] for key in ("no_resource", "human_version", "no_human")],
                         [1, 1, 5])
        self.assertEqual(sum(r["in_sample"] for r in self.rows), 71)
        self.assertEqual(study.group(rows)["both_correct"], 0)

    def test_error_directions(self):
        for forced, missed, rejected, both in [("Q", 72, 0, 0), ("UQ", 0, 72, 0), (None, 0, 0, 72)]:
            scores = study.group([dict(r, prediction=forced or r["reference"]) for r in self.rows])
            self.assertEqual((scores["QUQ"], scores["UQQ"], scores["both_correct"]), (missed, rejected, both))

    def test_format_errors_do_not_become_passes(self):
        for raw in ("", "PASS or FAIL", "pass", "FAIL."):
            self.assertEqual(study.parse(raw), "invalid")
        rows = [dict(r, prediction="invalid") for r in self.rows]
        summary = study.score(rows)
        self.assertEqual(summary["overall"]["invalid"], 144)
        self.assertEqual(summary["overall"]["comparable"], 0)
        self.assertEqual(summary["sample"]["weekly"]["paired"], 0)

    def test_saved_review_is_not_a_reference_override(self):
        reviews = json.loads((study.ROOT / "docs/reviewer-check.json").read_text(encoding="utf-8"))["reviews"]
        original = deepcopy(self.rows)
        counts = study.reviewer_comparison(self.rows, reviews)
        self.assertEqual(counts, dict(paired=4, aligned=1, model_only_differs=1, reviewer_only_differs=2))
        self.assertEqual(self.rows, original)
        for bad in (reviews + [reviews[0]], [{"id": "absent", "verdict": "Q"}]):
            with self.assertRaises(ValueError):
                study.reviewer_comparison(self.rows, bad)

    def test_detect_edited_labels_and_totals(self):
        for key in ("prediction", "reference", "source", "output"):
            modified = deepcopy(self.report)
            modified["cases"][0][key] = "edited"
            with self.assertRaises(ValueError):
                study.check(modified)
        modified = deepcopy(self.report)
        modified["summary"]["overall"]["correct"] += 1
        with self.assertRaises(ValueError):
            study.check(modified)
