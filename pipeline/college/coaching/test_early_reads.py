"""Early reads: the bars that fill before a coach is ranked (Adam, Dec 21 2026). A coach short of the ranked line is
placed against the ranked coaches and never joins them, so nobody else's percentile moves.

    python3 -W ignore pipeline/college/coaching/test_early_reads.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]      # this folder's config.py, not College Savant's
import modules as MD  # noqa: E402


class EarlyReads(unittest.TestCase):
    def setUp(self):
        self.values = {f"c{i}": {"drtg": (90.0 + 4 * i, 30), "winpct": (80.0 - 10 * i, 30)} for i in range(4)}
        self.values["rookie"] = {"drtg": (92.0, 8), "winpct": (55.0, 8)}
        self.ranked = {f"c{i}": {"drtg": p, "winpct": p} for i, p in enumerate((88, 62, 38, 12))}

    def test_placed_by_hand_both_directions(self):
        # drtg 92 beats 94, 98 and 102, three of four: 75th. A win rate of 55 beats only the 50: 25th
        self.assertEqual(MD.early_reads(self.values, self.ranked), {"rookie": {"drtg": 75, "winpct": 25}})

    def test_ranked_coaches_and_empty_samples_get_none(self):
        self.values["rookie"]["drtg"] = (92.0, 0)
        out = MD.early_reads(self.values, self.ranked)
        self.assertEqual({k: set(v) for k, v in out.items()}, {"rookie": {"winpct"}})

    def test_a_pool_of_one_is_no_pool(self):
        self.assertEqual(MD.early_reads(self.values, {"c0": {"drtg": 50}}), {})


if __name__ == "__main__":
    unittest.main()
