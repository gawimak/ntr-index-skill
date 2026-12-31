import unittest, json, subprocess, sys
from pathlib import Path
from datetime import datetime, timedelta
from tempfile import TemporaryDirectory
from scripts.analyze import analyze, read, level


class Offline(unittest.TestCase):
    def setUp(self):
        self.rows = list(read("examples/demo.txt"))
        self.r = analyze(self.rows)

    def test_video(self):
        r = self.r
        self.assertEqual(
            (r["牛头人指数"], r["特征匹配度"], r["人物"]), (89, 96, "学长")
        )
        self.assertEqual(list(r["黄毛雷达"][0].values()), ["学长", 47, 14, 3])
        self.assertEqual(
            (r["邀约"], r["拒绝"], r["接受"], len(r["同日关联日期"])), (12, 7, 5, 4)
        )

    def test_no_outing(self):
        r = analyze([(d, w, m.replace("[单独外出]", "")) for d, w, m in self.rows])
        self.assertEqual((r["牛头人指数"], r["同日关联日期"]), (44, []))

    def test_empty(self):
        self.assertRaises(ValueError, analyze, [])

    def test_sparse(self):
        self.assertIsNone(analyze(self.rows[:3])["牛头人指数"])

    def test_no_match(self):
        self.assertIsNone(analyze(self.rows, focus="路人")["牛头人指数"])

    def test_clown(self):
        r = analyze(self.rows, clown=True)
        self.assertEqual(r["对方主动"], 1)
        self.assertIsInstance(r["小丑指数"], int)

    def test_duplicate(self):
        self.assertEqual(analyze(self.rows * 2)["去重数量"], len(self.rows))

    def test_order(self):
        self.assertEqual(analyze(reversed(self.rows)), self.r)

    def test_boundaries(self):
        self.assertEqual(
            [level(n) for n in [0, 20, 21, 50, 51, 80, 81, 99, 100]],
            ["安全区"] * 2
            + ["黄毛在附近"] * 2
            + ["牛角已长出"] * 2
            + ["纯爱战士倒下"] * 2
            + ["牛头人本牛"],
        )

    def test_window(self):
        old = (datetime(2026, 10, 31), "other", "学长")
        self.assertEqual(analyze([old] + self.rows), self.r)

    def test_before(self):
        rows = [
            (d.replace(hour=12) if m.startswith("[单独外出]") else d, w, m)
            for d, w, m in self.rows
        ]
        self.assertFalse(analyze(rows)["同日关联日期"])

    def test_overlaps(self):
        self.assertEqual(len(analyze(self.rows, "长,学长")["黄毛雷达"]), 1)

    def test_formats(self):
        with TemporaryDirectory() as tmp:
            for ext, s in [
                ("csv", "time,sender,text\n2026-01-01 12:00,我,你好"),
                ("json", '[{"time":"2026-01-01 12:00","sender":"我","text":"你好"}]'),
                ("md", "2026-01-01 12:00 我：你好"),
            ]:
                p = Path(tmp) / ("a." + ext)
                p.write_text(s, encoding="utf-8-sig")
                self.assertEqual(list(read(p))[0][1:], ("me", "你好"))

    def test_invalid(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "a.txt"
            p.write_text("bad")
            self.assertRaises(ValueError, list, read(p))

    def test_cli(self):
        data = subprocess.check_output(
            [sys.executable, "scripts/analyze.py", "examples/demo.txt", "--json"]
        )
        self.assertEqual(json.loads(data), self.r)

    def test_card(self):
        from scripts.analyze import card
        from xml.etree import ElementTree as ET

        with TemporaryDirectory() as tmp:
            p = Path(tmp) / "report.svg"
            card(self.r, p)
            self.assertIn("89%", "".join(ET.parse(p).getroot().itertext()))
            self.assertRaises(FileExistsError, card, self.r, p)

    def test_two_files(self):
        with TemporaryDirectory() as tmp:
            lines = Path("examples/demo.txt").read_text(encoding="utf8").splitlines()
            paths = []
            for i in range(2):
                path = Path(tmp) / f"{i}.txt"
                path.write_text("\n".join(lines[i::2]), encoding="utf8")
                paths.append(path)
            self.assertEqual(analyze(row for p in paths for row in read(p)), self.r)

    def test_other_score(self):
        self.assertIsNone(analyze(self.rows[:1], clown=True)["小丑指数"])

    def test_my_mentions_excluded(self):
        self.assertEqual(
            analyze(self.rows + [(datetime(2026, 11, 29, 17), "me", "学长")])[
                "黄毛雷达"
            ],
            self.r["黄毛雷达"],
        )
