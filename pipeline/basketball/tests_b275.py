"""B275 to B289: NBA Coaching Savant, the finds of Dec 22 2026.

    python3 pipeline/basketball/tests_b275.py

Names and numbers in the hand-made cases are made up; the cases that read public/bcs are the published seasons.
"""
import glob
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))

import config as CF  # noqa: E402
import modules as MD  # noqa: E402

BCS = os.path.join(ROOT, "public", "bcs")
S = "2025-26"


class B275Careers(unittest.TestCase):
    """A career value over some of his games is weighted by those games, not by all he coached."""

    def test_close_games_by_hand(self):
        # 20-10 in 30 close games of 82, then 2-8 in 10 close games of 82: 22 of 40 is 55%, not the mean of 66.7 and 20
        a, b = ("2023-24", "AAA", "x"), (S, "AAA", "x")
        values = {a: dict(winpct=(50.0, 82), close_pct=(100 * 20 / 30, 30)), b: dict(winpct=(50.0, 82), close_pct=(20.0, 10))}
        v, n, seasons = MD.career([(a, values[a]), (b, values[b])], values)["close_pct"]
        self.assertEqual((round(v, 2), n, seasons), (55.0, 40, 2))

    def test_every_published_career(self):
        seen = 0
        for f in glob.glob(os.path.join(BCS, "c", "*.json")):
            with open(f) as fh:
                page = json.load(fh)
            values = {(s["season"], s["team"], page["id"]): {k: tuple(v) for k, v in s["values"].items()} for s in page["seasons"]}
            close = [v["close_pct"] for v in values.values() if "close_pct" in v]      # (win %, close games) of each season
            g = sum(n for _, n in close)
            if not g:
                continue
            v, sample, _ = MD.career(list(values.items()), values)["close_pct"]
            self.assertEqual(sample, g, page["name"])
            self.assertAlmostEqual(v, 100.0 * sum(round(pct * n / 100) for pct, n in close) / g, 3, page["name"])
            seen += 1
        self.assertGreater(seen, 150)

    def test_every_stat_over_part_of_his_games_is_weighted_by_that_part(self):
        for key in ("closes_near", "run_answer", "late_swaps", "gap_top10", "gap_b2b", "gap_road", "gap_missing", "gap_trail", "gap_fav"):
            a, b = ("2023-24", "AAA", "x"), (S, "AAA", "x")
            values = {a: {"winpct": (50.0, 82), key: (10.0, 30)}, b: {"winpct": (50.0, 82), key: (2.0, 10)}}
            self.assertEqual(MD.career([(a, values[a]), (b, values[b])], values)[key], (8.0, 40, 2), key)


class B276LeftOnTheTable(unittest.TestCase):
    def test_the_words_are_the_number(self):
        # build.py: sum of minutes x (best projected - projected) over his units, divided by their minutes
        d = CF.BY_KEY["left_table"]
        self.assertIn("in points per 100, each weighted by its minutes", d["what"])
        self.assertNotIn("Minutes per game", d["what"])
        self.assertIn("÷ Σ minutes", d["formula"])
        self.assertNotIn("÷ games", d["formula"])


if __name__ == "__main__":
    unittest.main()
