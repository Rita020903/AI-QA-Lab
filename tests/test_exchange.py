"""Real CSV, dashboard and SQLite integration on hand-built review cases."""

import csv
import io
from tempfile import TemporaryDirectory
import unittest

from qa import exchange, service
from qa.store import Conflict, Store


def row(**changes):
    values = dict(
        task="T1",
        image="01",
        lang="en-AU",
        batch="Run-B",
        scope="weekly",
        topic="展馆",
        source="从东门入场。",
        target="Enter through the east gate.",
        version="2",
        resource="1",
        tag="方向",
        a="Q",
        a_version="2",
        a_origin="blind",
        b="Q",
        b_version="2",
        b_origin="blind",
        human="Q",
        human_version="2",
    )
    return {**values, **changes}


def encode(*rows):
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=exchange.HEADER)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def exported(tasks, kind, **filters):
    data = service.export_csv(tasks, dict(kind=kind, **filters))
    return list(csv.DictReader(io.StringIO(data, newline="")))


def unavailable(**kwargs):
    return row(
        resource="0",
        target="",
        a="",
        a_version="",
        a_origin="",
        b="",
        b_version="",
        b_origin="",
        human="",
        human_version="",
        **kwargs,
    )


class ExchangeTests(unittest.TestCase):
    def test_template_with_utf8_bom_and_quoted_text(self):
        template = service.export_csv([], {"kind": "template"})
        tasks = exchange.parse_csv("\ufeff" + template)
        self.assertTrue(tasks and tasks[0]["images"])
        title = 'Please enter at "Gate 4", east side.'
        key = "00012345678901234567890"
        tasks = exchange.parse_csv(encode(row(task=key, target=title)))
        (image,) = exported(tasks, "images")
        self.assertEqual((image["任务"], image["图稿"], image["当前译文"]), (key, "01", title))

    def test_full_task_is_the_import_unit_and_original_revision_is_immutable(self):
        first = row(human="", human_version="")
        second = row(image="02")
        with TemporaryDirectory() as folder:
            store = Store(folder, empty=True)
            self.assertEqual(
                store.ingest(encode(second, first, second)), {"count": 1, "skipped": 0}
            )
            store.act(
                dict(id="T1", rev=0, action="review", image="01", verdict="Q", note="入口对应。")
            )
            self.assertEqual(store.ingest(encode(first, second)), {"count": 0, "skipped": 1})
            for different in ([first], [first, row(image="02", target="Changed.")]):
                with self.assertRaises(Conflict):
                    store.ingest(encode(row(task="A0"), *different))
            (task,) = Store(folder).list_tasks()
            self.assertEqual(task["rev"], 1)
            self.assertEqual([i["id"] for i in task["images"]], ["01", "02"])
            self.assertEqual(task["images"][0]["human"]["verdict"], "Q")
            self.assertIsNone(store.detail("T1")["events"][-1]["task"]["images"][0]["human"])

    def test_task_and_image_conflicts_are_not_merged(self):
        for conflicting in (
            row(b="UQ"),
            row(version="3"),
            row(image="02", lang="en-US"),
            row(image="02", scope="targeted"),
            row(image="02", batch="Run-C"),
            row(image="02", topic="书店"),
        ):
            with self.subTest(row=conflicting), self.assertRaisesRegex(ValueError, "冲突"):
                exchange.parse_csv(encode(row(), conflicting))
        independent = exchange.parse_csv(encode(row(task="T2"), row(task="T1")))
        self.assertEqual([r["任务"] for r in exported(independent, "images")], ["T1", "T2"])

    def test_canonical_language_preserves_input_and_filters_do_not_mix_scopes(self):
        tasks = exchange.parse_csv(
            encode(
                row(task="A", lang="VN_vn"),
                row(task="B", lang="vi-VN"),
                row(task="C", lang="JP", batch="Run-C"),
                row(task="D", lang="vi", scope="targeted"),
            )
        )
        selected = exported(tasks, "images", lang="vi", batch="Run-B")
        self.assertEqual(
            [(r["任务"], r["语种"], r["原始语种"]) for r in selected],
            [("A", "vi", "VN_vn"), ("B", "vi", "vi-VN")],
        )
        self.assertEqual([r["任务"] for r in exported(tasks, "images", lang="ja")], ["C"])
        self.assertEqual([r["任务"] for r in exported(tasks, "images", scope="targeted")], ["D"])
        self.assertFalse(exported(tasks, "images", lang="ja", batch="Run-B"))
        with self.assertRaises(ValueError):
            exported(tasks, "summary", scope="all")

    def test_known_origin_is_required_and_pending_has_no_model_metadata(self):
        for m in "ab":
            for verdict in ("Q", "UQ", "MR", "timeout"):
                for origin in ("", "unknown"):
                    with (
                        self.subTest(m=m, verdict=verdict, origin=origin),
                        self.assertRaises(ValueError),
                    ):
                        exchange.parse_csv(encode(row(**{m: verdict, m + "_origin": origin})))
            for verdict in ("", "pending"):
                for version, origin in [("1", ""), ("", "blind"), ("", "assisted")]:
                    with (
                        self.subTest(m=m, version=version, origin=origin),
                        self.assertRaises(ValueError),
                    ):
                        exchange.parse_csv(
                            encode(
                                row(**{m: verdict, m + "_version": version, m + "_origin": origin})
                            )
                        )

    def test_exclusions_do_not_create_spurious_error_rows_or_pairs(self):
        tasks = exchange.parse_csv(
            encode(
                row(image="1", a="UQ", a_origin="assisted", b="UQ", b_version="1"),
                row(image="2", human_version="1", a="UQ", b="UQ"),
                row(image="3", a="MR", b="timeout"),
                row(image="4", a_version="", b_version=""),
                row(image="5", human="", human_version=""),
                unavailable(image="6"),
            )
        )
        rows = exported(tasks, "images")
        self.assertEqual(
            [(r["A分类"], r["B分类"]) for r in rows],
            [
                ("非独立结果", "模型版本未对齐"),
                ("人审版本未对齐", "人审版本未对齐"),
                ("转人工", "运行超时"),
                ("模型版本未对齐", "模型版本未对齐"),
                ("缺人审", "缺人审"),
                ("无素材", "无素材"),
            ],
        )
        self.assertEqual(rows[3]["A版本"], "")
        self.assertEqual(rows[4]["人审"], "")
        self.assertEqual(rows[5]["人审版本"], "")
        self.assertEqual(rows[5]["当前译文"], "")
        self.assertFalse(exported(tasks, "issues"))
        for item in exported(tasks, "summary"):
            self.assertEqual(
                (item["总图"], item["有素材"], item["配对图"], item["共同样本"]),
                ("6", "5", "0", "0"),
            )

    def test_exported_counts_match_the_same_image_denominators(self):
        tasks = exchange.parse_csv(
            encode(
                row(image="1", a="UQ"),
                row(image="2", a="UQ", human="UQ"),
                row(image="3", human="UQ"),
                row(image="4", b="UQ"),
                row(image="5", a="", a_version="", a_origin="", b="MR"),
                unavailable(image="6"),
            )
        )
        # Both models missed image 3, but a regression set must contain that image only once.
        self.assertEqual([r["图稿"] for r in exported(tasks, "issues")], ["1", "2", "3", "4"])
        cols = (
            "总图",
            "有素材",
            "同版独立返回",
            "配对图",
            "同判图",
            "误杀",
            "已配对模型UQ",
            "漏放",
            "已配对模型Q",
            "共同样本",
            "共同样本同判",
            "B改善",
            "B退步",
        )
        expected = {
            "A": (6, 5, 4, 4, 2, 1, 2, 1, 2, 4, 2, 1, 2),
            "B": (6, 5, 5, 4, 1, 1, 1, 2, 3, 4, 1, 1, 2),
        }
        rows = exported(tasks, "summary")
        self.assertEqual(len(rows), 6)
        self.assertEqual({r["分组"] for r in rows}, {"总计", "语种", "批次"})
        for r in rows:
            self.assertEqual(tuple(int(r[col]) for col in cols), expected[r["模型"]])

    def test_one_appeal_remembers_multiple_versions_without_relabeling_images(self):
        tasks = exchange.parse_csv(encode(row(image="A", b="UQ"), row(image="B", b="MR")))
        (task,) = tasks
        service.change(task, dict(action="appeal", note="=再次核对方向"))
        (pending,) = exported(tasks, "appeals")
        self.assertEqual((pending["裁决"], pending["裁决说明"]), ("pending", ""))
        self.assertEqual(pending["申诉依据"], "'=再次核对方向")
        self.assertEqual(pending["争议图稿与版本"], "A@v2 UQ / B@v2 MR")
        service.change(task, dict(action="uphold", note="原译文正确"))
        service.change(task, dict(action="submit"))
        service.change(task, dict(action="accept", note="本轮通过"))
        (closed,) = exported(tasks, "appeals")
        self.assertEqual(
            (closed["裁决"], closed["裁决说明"], closed["当前节点"]),
            ("upheld", "原译文正确", "已验收"),
        )
        (issue,) = exported(tasks, "issues")
        self.assertEqual((issue["图稿"], issue["B判定"], issue["人审"]), ("A", "UQ", "Q"))

    def test_csv_formula_prefixes_and_blank_values(self):
        danger = [" \t" + c + "abc" for c in "=+-@＝＋－＠"]
        raw = exchange.render([danger + [None, 0, "a,b"]])
        (values,) = csv.reader(io.StringIO(raw, newline=""))
        self.assertEqual(values, ["'" + x for x in danger] + ["", "0", "a,b"])
        tasks = exchange.parse_csv(encode(row(source="@example", target="+998", batch="=2+2")))
        (image,) = exported(tasks, "images")
        self.assertEqual(
            (image["批次"], image["原文"], image["当前译文"]), ("'=2+2", "'@example", "'+998")
        )

    def test_bad_schema_incoherent_rows_and_limits(self):
        no_resource = unavailable()
        invalid = [
            row(version="0"),
            row(version="1.1"),
            row(b_version="-1"),
            row(human="MR"),
            row(human=""),
            row(image="=123"),
            row(resource="2"),
            row(lang="?"),
            {**no_resource, "target": "invented"},
            {**no_resource, "human": "Q"},
            {**no_resource, "b": "Q", "b_version": "2", "b_origin": "blind"},
        ]
        for bad in invalid:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                exchange.parse_csv(encode(bad))
        for malformed in (
            None,
            "",
            encode(),
            encode() + "short,row",
            "wrong,header\n",
            "x" * 1_000_001,
            encode(*([row()] * 1001)),
            encode(*(row(image=str(i)) for i in range(13))),
        ):
            with self.assertRaises(ValueError):
                exchange.parse_csv(malformed)
        with self.assertRaises(ValueError):
            exported([], "invalid")
