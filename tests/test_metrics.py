"""Regression tests for the sampling units and the four model/human outcomes."""

import copy
import unittest

from qa.metrics import classify, summarize


def picture(number, a="Q", b="Q", human="Q", *, human_version=1, resource=True):
    def result(verdict):
        return dict(verdict=verdict, version=1, origin="blind", note="")

    review = None if human is None else dict(verdict=human, version=human_version, note="")
    return dict(
        id=str(number),
        version=1,
        resource=resource,
        human=review,
        models={"A": result(a), "B": result(b)},
    )


def job(key, images, lang="en", batch="W1", scope="weekly", appeal="none", state="open"):
    return dict(
        id=key,
        lang=lang,
        raw_lang=lang,
        batch=batch,
        scope=scope,
        images=images,
        appeal={"state": appeal},
        acceptance={"state": state},
    )


class MetricTests(unittest.TestCase):
    def test_zero_denominators_and_stable_keys(self):
        report = summarize([])
        self.assertEqual(report["languages"], [])
        self.assertEqual(report["batches"], [])
        self.assertEqual(report["common"], dict(n=0, a=0, b=0, gain=0, loss=0))
        for model in ("A", "B"):
            stat = report["models"][model]
            self.assertEqual(
                set(stat["counts"]),
                {
                    "no_resource",
                    "pending",
                    "timeout",
                    "assisted",
                    "model_version",
                    "MR",
                    "no_human",
                    "human_version",
                    "QQ",
                    "QUQ",
                    "UQQ",
                    "UQUQ",
                },
            )
            self.assertTrue(all(n == 0 for n in stat["counts"].values()))
            self.assertEqual((stat["q"], stat["uq"], stat["paired"]), (0, 0, 0))

    def test_exclusions_have_unambiguous_priority(self):
        image = picture(1, "pending", human=None, resource=False)
        model = image["models"]["A"]
        model.update(origin="assisted", version=None)
        self.assertEqual(classify(image, "A"), "no_resource")
        image["resource"] = True
        self.assertEqual(classify(image, "A"), "pending")
        model["verdict"] = "timeout"
        self.assertEqual(classify(image, "A"), "timeout")
        model["verdict"] = "MR"
        self.assertEqual(classify(image, "A"), "assisted")
        model["origin"] = "blind"
        self.assertEqual(classify(image, "A"), "model_version")
        model["version"] = 1
        self.assertEqual(classify(image, "A"), "MR")
        model["verdict"] = "Q"
        self.assertEqual(classify(image, "A"), "no_human")
        image["human"] = {"version": None, "verdict": "Q"}
        self.assertEqual(classify(image, "A"), "human_version")

    def test_two_stale_versions_cannot_agree_with_each_other(self):
        image = picture(1)
        image["version"] = 2
        image["models"]["B"]["version"] = 2
        self.assertEqual(classify(image, "A"), "model_version")
        self.assertEqual(classify(image, "B"), "human_version")
        report = summarize([job("j1", [image])])
        self.assertEqual((report["human"], report["human_valid"], report["human_q"]), (1, 0, 1))
        self.assertEqual(report["common"]["n"], 0)

    def test_each_error_uses_its_own_denominator(self):
        images = [
            picture(1),
            picture(2),
            picture(3, "Q", "UQ", "UQ"),
            picture(4, "UQ", "Q", "UQ"),
            picture(5, "UQ", "Q", "Q"),
        ]
        report = summarize([job("j1", images)])
        a = report["models"]["A"]
        self.assertEqual((a["aligned"], a["paired"]), (3, 5))
        self.assertEqual((a["overkill"], a["uq"]), (1, 2))
        self.assertEqual((a["leakage"], a["q"]), (1, 3))
        b = report["models"]["B"]
        self.assertEqual((b["overkill"], b["uq"]), (0, 1))
        self.assertEqual((b["leakage"], b["q"]), (1, 4))
        self.assertEqual(report["common"], dict(n=5, a=3, b=4, gain=2, loss=1))

    def test_independent_coverage_and_same_image_intersection(self):
        images = [
            picture(1, b="timeout"),
            picture(2, a="timeout"),
            picture(3, a="UQ", b="Q"),
            picture(4, a="Q", b="UQ"),
            picture(5, a="UQ", b="UQ"),
            picture(6, human=None),
            picture(7, human_version=None),
            picture(8, b="MR"),
            picture(9, b="pending"),
            picture(10, resource=False),
            picture(11),
            picture(12),
        ]
        images[10]["models"]["A"]["origin"] = "assisted"
        images[11]["models"]["B"]["version"] = None
        report = summarize([job("j1", images)])
        self.assertEqual((report["total"], report["eligible"]), (12, 11))
        self.assertEqual((report["human"], report["human_valid"], report["human_q"]), (10, 9, 10))
        a, b = report["models"]["A"], report["models"]["B"]
        self.assertEqual((a["returned"], a["binary"], a["paired"]), (9, 9, 7))
        self.assertEqual((b["returned"], b["binary"], b["paired"]), (8, 7, 5))
        self.assertEqual(report["common"], dict(n=3, a=1, b=1, gain=1, loss=1))
        for stat in (a, b):
            self.assertEqual(sum(stat["counts"].values()), 12)
            self.assertEqual(stat["paired"], stat["aligned"] + stat["leakage"] + stat["overkill"])

    def test_task_decisions_do_not_annotate_images(self):
        tasks = [
            job(
                "j1",
                [picture(1, a="UQ", human=None), picture(2, a="MR", human=None)],
                appeal="upheld",
                state="accepted",
            ),
            job("j2", [picture(3, a="UQ", human="UQ")], appeal="pending", state="submitted"),
            job("j3", [picture(4, a="UQ")], appeal="denied", state="returned"),
        ]
        before = copy.deepcopy(tasks)
        report = summarize(tasks)
        self.assertEqual(tasks, before)
        self.assertEqual((report["tasks"], report["total"], report["human"]), (3, 4, 2))
        self.assertEqual(report["appeals"], dict(none=0, pending=1, upheld=1, denied=1))
        self.assertEqual(report["acceptance"], dict(open=0, submitted=1, accepted=1, returned=1))
        a = report["models"]["A"]
        self.assertEqual((a["paired"], a["overkill"], a["uq"]), (2, 1, 2))

    def test_group_by_normalized_language_and_count_images_not_job_averages(self):
        tasks = [
            job("j1", [picture(1), picture(2), picture(3)], lang="fr", batch="W2"),
            job("j2", [picture(1, a="UQ")], lang="fr", batch="W1"),
            job("j3", [picture(1, human=None)], lang="en", batch="W1"),
        ]
        tasks[0]["raw_lang"] = "fr-FR"
        report = summarize(tasks)
        self.assertEqual([g["name"] for g in report["languages"]], ["en", "fr"])
        self.assertEqual([g["name"] for g in report["batches"]], ["W1", "W2"])
        fr = report["languages"][1]
        self.assertEqual((fr["tasks"], fr["total"]), (2, 4))
        self.assertEqual((fr["models"]["A"]["aligned"], fr["models"]["A"]["paired"]), (3, 4))
        for group in report["languages"] + report["batches"]:
            self.assertNotIn("languages", group)
            self.assertNotIn("batches", group)
        self.assertEqual(sum(g["total"] for g in report["batches"]), report["total"])

    def test_no_pooling_across_sampling_scopes(self):
        with self.assertRaises(ValueError):
            summarize([job("j1", [picture(1)]), job("j2", [picture(2)], scope="targeted")])


if __name__ == "__main__":
    unittest.main()
