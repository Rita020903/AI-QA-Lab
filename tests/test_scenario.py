"""End-to-end examples using the same synthetic tasks, SQLite store and views as the UI."""

from collections import Counter
import csv
import io
import tempfile
import unittest

from qa import service
from qa.store import Store


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = folder.name
        self.store = Store(self.path)

    def dashboard(self, **query):
        return service.view(self.store.list_tasks(), query)

    def export(self, kind, **query):
        data = service.export_csv(self.store.list_tasks(), dict(kind=kind, **query))
        return list(csv.DictReader(io.StringIO(data)))

    def step(self, key, action, expected_stage, **fields):
        before = self.store.detail(key)["task"]
        payload = dict(id=key, rev=before["rev"], action=action, note="按本轮原图复核", **fields)
        reply = self.store.act(payload)
        after = self.store.detail(key)["task"]
        self.assertEqual(reply["rev"], before["rev"] + 1)
        self.assertEqual(after["rev"], reply["rev"])
        self.assertEqual(service.info(after)["stage"], expected_stage)
        return after

    def test_default_dashboard_counts_match_image_rows_and_exports(self):
        weekly = self.dashboard()
        targeted = self.dashboard(scope="targeted")
        self.assertEqual(weekly["scope_counts"], {"weekly": 24, "targeted": 12})
        self.assertEqual(weekly["summary"]["total"], 48)
        self.assertEqual(targeted["summary"]["total"], 24)
        self.assertTrue(
            {t["id"] for t in weekly["tasks"]}.isdisjoint(t["id"] for t in targeted["tasks"])
        )
        self.assertEqual(len(weekly["options"]["lang"]), 6)
        self.assertEqual(sum(weekly["stages"].values()), 24)
        images = [i for t in weekly["tasks"] for i in t["images"]]
        summary = weekly["summary"]
        self.assertEqual(
            (summary["eligible"], summary["human"], summary["human_valid"]), (47, 42, 41)
        )
        self.assertEqual(summary["common"], dict(n=29, a=23, b=26, gain=5, loss=2))
        for key in ("gain", "loss"):
            self.assertEqual(sum(i["delta"] == key for i in images), summary["common"][key])
        for model, expected in (("A", (47, 41, 33)), ("B", (36, 29, 26))):
            stats = summary["models"][model]
            self.assertEqual((stats["returned"], stats["paired"], stats["aligned"]), expected)
            self.assertEqual(Counter(i["codes"][model] for i in images), Counter(stats["counts"]))

        totals = [r for r in self.export("summary") if r["分组"] == "总计"]
        self.assertEqual(len(totals), 2)
        for row in totals:
            stats = summary["models"][row["模型"]]
            for label, key in (
                ("配对图", "paired"),
                ("同判图", "aligned"),
                ("误杀", "overkill"),
                ("已配对模型UQ", "uq"),
                ("漏放", "leakage"),
                ("已配对模型Q", "q"),
            ):
                self.assertEqual(int(row[label]), stats[key])
        wrong = {
            (t["id"], im["id"])
            for t in weekly["tasks"]
            for im in t["images"]
            if {"QUQ", "UQQ"}.intersection(im["codes"].values())
        }
        exported = self.export("issues")
        self.assertEqual(len(exported), len(wrong))
        self.assertEqual({(r["任务"], r["图稿"]) for r in exported}, wrong)

    def test_en01_ruling_and_acceptance_do_not_improve_model_metrics(self):
        initial = self.dashboard()
        task = self.store.detail("EN-01")["task"]
        self.assertEqual(service.info(task)["images"]["1"]["codes"], {"A": "QQ", "B": "UQQ"})
        pending = self.step("EN-01", "appeal", "ruling")
        self.assertEqual(pending["appeal"]["images"], [dict(id="1", version=2, verdict="UQ")])
        self.assertEqual(self.dashboard()["rulings"]["pending"], initial["rulings"]["pending"] + 1)
        self.step("EN-01", "uphold", "ready")
        self.step("EN-01", "submit", "submitted")
        self.step("EN-01", "accept", "accepted")
        self.store = Store(self.path)
        final = self.dashboard()
        self.assertEqual(final["rulings"]["upheld"], initial["rulings"]["upheld"] + 1)
        self.assertEqual(final["outcomes"]["accepted"], initial["outcomes"]["accepted"] + 1)
        for key in ("models", "common", "human", "human_valid"):
            self.assertEqual(final["summary"][key], initial["summary"][key])
        events = self.store.detail("EN-01")["events"]
        self.assertEqual(
            [e["action"] for e in events], ["accept", "submit", "uphold", "appeal", "create"]
        )
        self.assertEqual(events[3]["task"]["appeal"]["state"], "pending")
        self.assertEqual(events[4]["task"], task)
        self.assertEqual(self.export("appeals", lang="en", batch="W-01")[0]["裁决"], "upheld")
        self.assertIn(("EN-01", "1"), {(r["任务"], r["图稿"]) for r in self.export("issues")})

    def test_en02_fix_requires_a_new_review_and_keeps_prior_leakage_auditable(self):
        initial = self.store.detail("EN-02")["task"]
        problem = initial["images"][0]
        self.assertEqual(service.info(initial)["images"]["1"]["codes"]["B"], "QUQ")
        self.assertNotEqual(problem["target"], problem["demo"]["good"])
        revised = self.step("EN-02", "revise", "model", image="1", target=problem["demo"]["good"])
        self.assertEqual(revised["images"][1], initial["images"][1])
        self.assertIsNone(revised["images"][0]["human"])
        self.assertEqual(revised["images"][0]["version"], problem["version"] + 1)
        interim = self.step("EN-02", "replay", "review", image="1", model="B")
        self.assertEqual(service.info(interim)["images"]["1"]["codes"]["B"], "no_human")
        with self.assertRaises(ValueError):
            self.store.act(dict(id="EN-02", rev=interim["rev"], action="submit"))
        self.assertEqual(self.store.detail("EN-02")["task"], interim)
        reviewed = self.step("EN-02", "review", "ready", image="1", verdict="Q")
        self.assertEqual(
            service.info(reviewed)["images"]["1"]["codes"], {"A": "pending", "B": "QQ"}
        )
        self.step("EN-02", "replay", "ready", image="1", model="A")
        self.step("EN-02", "submit", "submitted")
        self.step("EN-02", "accept", "accepted")
        history = Store(self.path).detail("EN-02")["events"]
        self.assertEqual(service.info(history[-1]["task"])["images"]["1"]["codes"]["B"], "QUQ")
        self.assertEqual(history[-1]["task"]["images"][0]["target"], problem["target"])
        self.assertEqual(history[0]["task"]["acceptance"]["versions"], {"1": 3, "2": 2})
        issues = {(r["任务"], r["图稿"]) for r in self.export("issues", lang="en")}
        self.assertNotIn(("EN-02", "1"), issues)
        self.assertIn(("EN-02", "2"), issues)

    def test_es01_timeout_replay_changes_only_its_own_cohort(self):
        targeted = self.dashboard(scope="targeted")
        other_batch = self.dashboard(lang="es", batch="W-02")
        before = self.dashboard(lang="es")["summary"]
        self.assertEqual(before["models"]["B"]["counts"]["timeout"], 8)
        self.assertEqual(before["common"]["n"], 0)
        self.step("ES-01", "replay", "model", image="1", model="B")
        self.assertEqual(self.dashboard(lang="es")["summary"]["common"]["n"], 1)
        task = self.step("ES-01", "replay", "revise", image="2", model="B")
        self.assertEqual(service.info(task)["images"]["2"]["codes"]["B"], "UQUQ")
        after = self.dashboard(lang="es")["summary"]
        self.assertEqual(after["models"]["A"], before["models"]["A"])
        self.assertEqual(after["models"]["B"]["counts"]["timeout"], 6)
        self.assertEqual(after["common"], dict(n=2, a=2, b=2, gain=0, loss=0))
        self.assertEqual(self.dashboard(scope="targeted"), targeted)
        self.assertEqual(self.dashboard(lang="es", batch="W-02"), other_batch)

    def test_ja04_recheck_recovers_a_pair_without_double_counting_a_review(self):
        before = self.dashboard(lang="ja")["summary"]
        old = self.store.detail("JA-04")["task"]
        self.assertEqual(service.info(old)["images"]["1"]["codes"]["B"], "human_version")
        current = self.step("JA-04", "review", "ready", image="1", verdict="Q")
        self.assertEqual(service.info(current)["images"]["1"]["codes"]["B"], "QQ")
        after = self.dashboard(lang="ja")["summary"]
        self.assertEqual(after["human"], before["human"])
        self.assertEqual(after["human_valid"], before["human_valid"] + 1)
        self.assertEqual(after["common"]["n"], before["common"]["n"] + 1)

    def test_pt02_second_submission_preserves_the_first_return_in_history(self):
        initial = self.dashboard(lang="pt")
        self.assertEqual(initial["outcomes"]["returned"], 1)
        updated = self.step(
            "PT-02",
            "revise",
            "model",
            image="2",
            target="Compre uma passagem só de ida na máquina.",
        )
        self.assertEqual(updated["inspections"][0]["state"], "returned")
        self.step("PT-02", "replay", "review", image="2", model="B")
        task = self.step("PT-02", "review", "ready", image="2", verdict="Q")
        self.assertEqual(service.info(task)["images"]["2"]["codes"]["B"], "MR")
        self.step("PT-02", "submit", "submitted")
        checked = self.step("PT-02", "accept", "accepted")
        self.assertEqual([r["state"] for r in checked["inspections"]], ["returned", "accepted"])
        after = self.dashboard(lang="pt")
        self.assertEqual(after["summary"]["acceptance"]["returned"], 0)
        self.assertEqual(after["outcomes"]["returned"], 1)
        self.assertEqual(after["outcomes"]["accepted"], initial["outcomes"]["accepted"] + 1)

    def test_duplicate_replay_cannot_replace_the_new_independent_result(self):
        for key, excluded in (("FR-04", "assisted"), ("DE-03", "model_version")):
            with self.subTest(key=key):
                initial = self.store.detail(key)["task"]
                self.assertEqual(service.info(initial)["images"]["1"]["codes"]["B"], excluded)
                first = self.step(key, "replay", "ready", image="1", model="B")
                self.assertEqual(service.info(first)["images"]["1"]["codes"]["B"], "QQ")
                with self.assertRaises(ValueError):
                    self.store.act(
                        dict(id=key, rev=first["rev"], action="replay", image="1", model="B")
                    )
                events = self.store.detail(key)["events"]
                self.assertEqual(len(events), 2)
                self.assertEqual(events[0]["task"], first)
                self.assertEqual(events[1]["task"], initial)


if __name__ == "__main__":
    unittest.main()
