"""Task transitions, independent evidence and per-image revision boundaries."""

import copy
import unittest

from qa import domain as d
from qa.metrics import classify


def card(key, candidate="Q", review="Q", *, demo=False, resource=True):
    models = {
        "A": d.result("Q", 1),
        "B": d.result(candidate, None if candidate == "pending" else 1),
    }
    human = None if review is None else dict(verdict=review, version=1, note="独立核对")
    image = d.image_record(key, "请向左走。", "Turn left.", 1, resource, "方向", models, human)
    if demo:
        image["demo"] = dict(good="Turn left.", bad="Turn right.", reason="方向与原文相反。")
    return image


def job(*images):
    task = d.task_record("T-20", "en", "en", "W1", "weekly", "城市出行")
    task["images"].extend(images)
    return task


def act(task, action, **fields):
    return d.change(task, {"action": action, "note": "人工核对依据", **fields})


class DomainTests(unittest.TestCase):
    def reject(self, task, action, **fields):
        snapshot = copy.deepcopy(task)
        with self.assertRaises(ValueError):
            act(task, action, **fields)
        self.assertEqual(task, snapshot, "A rejected transition must leave the task untouched")

    def test_empty_task_cannot_be_submitted_or_accepted(self):
        task = job()
        with self.assertRaises(ValueError):
            d.stage(task)
        self.reject(task, "submit")
        self.reject(task, "accept")

    def test_upheld_appeal_never_creates_human_reference(self):
        a, b = card("I1", "UQ", None), card("I2")
        task = job(a, b)
        original = copy.deepcopy(a["models"])
        self.assertEqual(d.stage(task), "review")
        self.reject(task, "submit")
        act(task, "appeal", note="译文方向符合原文")
        self.assertEqual(d.stage(task), "ruling")
        self.assertEqual(task["appeal"]["images"], [dict(id="I1", version=1, verdict="UQ")])
        self.reject(task, "appeal")
        self.reject(task, "review", image="I1", verdict="Q")
        self.reject(task, "revise", image="I1", target="Go left.")
        self.reject(task, "submit")
        act(task, "uphold")
        self.assertEqual(task["appeals"][0]["state"], "upheld")
        self.assertTrue(a["waiver"])
        self.assertFalse(b["waiver"])
        self.assertIsNone(a["human"])
        self.assertEqual(a["models"], original)
        self.assertEqual(classify(a, "B"), "no_human")
        self.assertEqual(d.stage(task), "review")
        self.reject(task, "submit")
        self.reject(task, "deny")
        act(task, "review", image="I1", verdict="Q")
        self.assertEqual(classify(a, "B"), "UQQ")
        self.assertEqual(d.stage(task), "ready")
        self.reject(task, "review", image="I1", verdict="UQ")
        act(task, "submit")
        self.assertEqual(d.stage(task), "submitted")

    def test_upheld_appeal_does_not_clear_a_human_rejection(self):
        image = card("I", "UQ", "UQ")
        task = job(image)
        act(task, "appeal")
        act(task, "uphold")
        self.assertEqual(classify(image, "B"), "UQUQ")
        self.assertEqual(d.stage(task), "revise")
        self.reject(task, "submit")
        act(task, "revise", image="I", target="Go left.")
        self.assertFalse(image["waiver"])
        self.assertEqual(task["appeal"]["state"], "none")
        self.assertEqual(task["appeals"][0]["state"], "upheld")

    def test_denied_appeal_requires_actual_change_and_a_new_review(self):
        image = card("I", "UQ")
        task = job(image)
        self.assertEqual(d.stage(task), "dispute")
        self.reject(task, "submit")
        act(task, "appeal")
        act(task, "deny", note="需修改措辞")
        self.assertEqual(d.stage(task), "revise")
        self.assertEqual(image["repair"], "需修改措辞")
        self.assertEqual(image["human"]["verdict"], "Q")
        self.reject(task, "appeal")
        self.reject(task, "submit")
        self.reject(task, "revise", image="I", target=" Turn  left. ")
        act(task, "revise", image="I", target="Please turn left.")
        self.assertEqual(image["version"], 2)
        self.assertIsNone(image["human"])
        self.assertFalse(image["repair"])
        self.assertEqual(task["appeals"][0]["state"], "denied")
        for key in ("A", "B"):
            self.assertEqual(image["models"][key]["verdict"], "pending")
            self.assertIsNone(image["models"][key]["version"])
        self.assertEqual(d.stage(task), "model")
        self.reject(task, "submit")
        act(task, "record", image="I", model="B", verdict="Q")
        self.assertEqual(d.stage(task), "review")
        self.reject(task, "submit")
        act(task, "review", image="I", verdict="Q")
        self.assertEqual(image["human"]["version"], 2)
        self.assertEqual(d.stage(task), "ready")
        self.assertEqual(classify(image, "B"), "QQ")
        self.assertEqual(classify(image, "A"), "pending")

    def test_manual_review_does_not_turn_mr_into_a_binary_result(self):
        image = card("I", "MR", None)
        task = job(image)
        self.assertEqual(d.stage(task), "review")
        self.reject(task, "record", image="I", model="B", verdict="Q")
        self.reject(task, "submit")
        act(task, "review", image="I", verdict="Q")
        self.assertEqual(classify(image, "B"), "MR")
        self.assertEqual(d.stage(task), "ready")
        act(task, "submit")
        act(task, "accept")
        self.assertEqual(image["models"]["B"]["verdict"], "MR")

    def test_replay_matches_demo_content_and_never_copies_human(self):
        for target, review, expected in (
            ("Turn left.", "UQ", "Q"),
            ("Turn right.", "Q", "UQ"),
            ("Keep to the left.", "Q", "MR"),
        ):
            with self.subTest(target=target):
                image = card("I", "timeout", review, demo=True)
                image["target"] = target
                task = job(image)
                original = copy.deepcopy(image["human"])
                self.assertEqual(d.stage(task), "model")
                act(task, "replay", image="I", model="B")
                result = image["models"]["B"]
                self.assertEqual(
                    (result["verdict"], result["version"], result["origin"]), (expected, 1, "blind")
                )
                self.assertEqual(image["human"], original)
                self.reject(task, "replay", image="I", model="B")

    def test_manual_record_only_fills_unusable_models(self):
        image = card("I", "timeout", None)
        task = job(image)
        self.reject(task, "replay", image="I", model="B")
        self.reject(task, "record", image="I", model="A", verdict="Q")
        act(task, "record", image="I", model="B", verdict="timeout")
        self.assertEqual(d.stage(task), "model")
        act(task, "record", image="I", model="B", verdict="UQ")
        self.assertEqual(d.stage(task), "review")
        self.reject(task, "record", image="I", model="B", verdict="Q")

    def test_nonindependent_or_wrong_version_cannot_unlock_submission(self):
        for version, origin in ((None, "blind"), (2, "blind"), (1, "assisted")):
            with self.subTest(version=version, origin=origin):
                image = card("I")
                image["models"]["B"].update(version=version, origin=origin)
                image["human"]["version"] = None
                task = job(image)
                self.assertEqual(d.stage(task), "model")
                self.reject(task, "submit")
                act(task, "record", image="I", model="B", verdict="Q")
                self.assertEqual(d.stage(task), "review")
                self.reject(task, "submit")
                act(task, "review", image="I", verdict="Q")
                self.assertEqual(d.stage(task), "ready")

    def test_missing_resource_needs_resupply_before_any_judgment(self):
        image = card("I", "pending", None, resource=False)
        task = job(image)
        self.assertEqual(d.stage(task), "supply")
        self.assertEqual(d.image_actions(task, image), ["revise"])
        self.reject(task, "record", image="I", model="B", verdict="Q")
        self.reject(task, "review", image="I", verdict="Q")
        self.reject(task, "submit")
        act(task, "revise", image="I", target="Turn left.")
        self.assertTrue(image["resource"])
        self.assertEqual(image["version"], 2)
        self.assertEqual(d.stage(task), "model")

    def test_multi_image_dispute_includes_only_eligible_candidates(self):
        first, second, third = card("I1", "UQ"), card("I2", "MR"), card("I3", "pending")
        task = job(first, second, third)
        self.reject(task, "appeal")
        act(task, "record", image="I3", model="B", verdict="Q")
        act(task, "appeal")
        self.assertEqual([i["id"] for i in task["appeal"]["images"]], ["I1", "I2"])
        act(task, "deny", note="需重做两张")
        self.assertEqual([i["repair"] for i in task["images"]], ["需重做两张", "需重做两张", ""])
        self.reject(task, "submit")

    def test_return_only_marked_images_and_resubmit_after_both_rechecks(self):
        task = job(card("I1"), card("I2"), card("I3"))
        preserved = copy.deepcopy(task["images"][2])
        act(task, "submit")
        self.assertEqual(task["acceptance"]["versions"], {"I1": 1, "I2": 1, "I3": 1})
        self.reject(task, "submit")
        for invalid in ([], ["I4"], ["I1", "I1"], ["I1", 2], [["I1"]], None, "I1"):
            with self.subTest(images=invalid):
                self.reject(task, "return", images=invalid)
        self.reject(task, "return", images=["I1"], note=" ")
        self.reject(task, "accept", images=["I1"])
        act(task, "return", images=["I1", "I2"], note="两张需统一措辞")
        self.assertEqual(d.stage(task), "returned")
        self.reject(task, "revise", image="I3", target="Go left.")
        self.reject(task, "submit")
        self.reject(task, "accept")
        act(task, "revise", image="I1", target="Go left.")
        act(task, "record", image="I1", model="B", verdict="Q")
        act(task, "review", image="I1", verdict="Q")
        self.assertEqual(d.stage(task), "revise")
        self.reject(task, "submit")
        act(task, "revise", image="I2", target="Go left.")
        act(task, "record", image="I2", model="B", verdict="Q")
        self.reject(task, "submit")
        act(task, "review", image="I2", verdict="Q")
        act(task, "submit")
        act(task, "accept", images=[])
        first, second = task["inspections"]
        self.assertEqual((first["state"], first["images"]), ("returned", ["I1", "I2"]))
        self.assertEqual(first["versions"], {"I1": 1, "I2": 1, "I3": 1})
        self.assertEqual(second["versions"], {"I1": 2, "I2": 2, "I3": 1})
        self.assertEqual(second["state"], "accepted")
        self.assertEqual(task["images"][2], preserved)

    def test_submission_locks_evidence_and_final_acceptance_seals_task(self):
        image = card("I", "MR", demo=True)
        image["models"]["A"] = d.result("pending", None)
        task = job(image)
        self.reject(task, "accept")
        self.reject(task, "return", images=["I"])
        act(task, "submit")
        self.assertEqual(set(d.allowed(task)), {"accept", "return"})
        self.assertEqual(d.image_actions(task, image), [])
        self.reject(task, "replay", image="I", model="A")
        self.reject(task, "appeal")
        self.reject(task, "accept", note=None)
        act(task, "accept")
        self.assertEqual(d.stage(task), "accepted")
        self.assertEqual(d.allowed(task), [])
        self.assertEqual(d.image_actions(task, image), [])
        for action in d.ACTIONS:
            with self.subTest(action=action):
                self.reject(
                    task, action, image="I", images=["I"], target="Go left.", model="A", verdict="Q"
                )

    def test_invalid_payloads_do_not_mutate_task(self):
        task = job(card("I", "pending", None))
        for action in ("create", "other", None, [], {}):
            self.reject(task, action)
        for bad_id in (None, "I2", "", [], 1):
            self.reject(task, "review", image=bad_id, verdict="Q")
        for model in ("C", None, "a", ["B"]):
            self.reject(task, "record", image="I", model=model, verdict="Q")
        for verdict in (None, "pending", "good", {"Q": True}, False):
            self.reject(task, "record", image="I", model="B", verdict=verdict)
        for verdict in ("MR", "timeout", None, [], 0):
            self.reject(task, "review", image="I", verdict=verdict)
        for bad_note in ("", "   ", "x" * 501, "ab\x00cd", "\ud800", None, 3):
            self.reject(task, "review", image="I", verdict="Q", note=bad_note)
        self.reject(task, "deny")
        self.reject(task, "uphold")
        self.reject(task, "revise", image="I", target="Left.")


if __name__ == "__main__":
    unittest.main()
