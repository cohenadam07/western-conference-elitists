"""Early reads: the bars that fill before a coach is ranked (Adam, Dec 21 2026). A coach short of the ranked line is
placed against the ranked coaches and never joins them, so nobody else's percentile moves.

    python3 -W ignore pipeline/basketball/coaching/test_early_reads.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import modules as MD  # noqa: E402


class EarlyReads(unittest.TestCase):
    def setUp(self):
        # four ranked coaches, defensive ratings 100, 104, 108, 112 (lower is better), and a rookie at 102
        self.values = {("2010-11", f"T{i}", f"c{i}"): {"drtg": (100.0 + 4 * i, 82)} for i in range(4)}
        self.values[("2010-11", "T9", "rookie")] = {"drtg": (102.0, 30)}
        self.games = {k: v["drtg"][1] for k, v in self.values.items()}
        self.by_coach = {k[2]: [k] for k in self.values}
        self.pl = MD.season_placements(self.values, self.games)
        self.ranked, _, self.pools = MD.career_season_ranks(self.by_coach, self.values, self.pl, self.games, lambda k: "1996-97", lambda slug, k: slug != "rookie")

    def early(self):
        return MD.early_reads(self.by_coach, self.values, self.pl, self.games, lambda k: "1996-97", self.ranked)

    def test_a_first_season_is_placed_by_hand(self):
        # ranked placements are 88, 62, 38, 12 (midrank of four). The rookie beats 104, 108 and 112 but not 100: 75th
        # in the season, and three of the four ranked averages sit below 75, so 75th against the careers too
        self.assertEqual(self.pl[("2010-11", "T9", "rookie")]["drtg"], 75)
        self.assertEqual(self.early()["rookie"]["drtg"], 75)

    def test_nobody_ranked_gets_one_and_the_pool_does_not_grow(self):
        before = {s: dict(d) for s, d in self.ranked.items()}
        self.assertEqual(set(self.early()), {"rookie"})
        self.assertEqual({s: dict(d) for s, d in self.ranked.items()}, before)
        self.assertEqual(self.pools["drtg"], 4)

    def test_no_ranked_pool_no_read(self):
        self.assertEqual(MD.early_reads(self.by_coach, self.values, self.pl, self.games, lambda k: "1996-97", {}), {})

    def test_the_season_in_progress_keeps_one_pool_after_the_first_coach_reaches_41_games(self):
        # mid-January: two coaches at 41 games, two at 39. Until Dec 2026 the last two were placed against the first two alone
        g = {("2026-27", f"T{i}", f"c{i}"): (41 if i < 2 else 39) for i in range(4)}
        v = {k: {"drtg": (100.0 + 4 * i, g[k])} for i, k in enumerate(g)}
        pl = MD.season_placements(v, g, "2026-27")
        self.assertEqual([pl[k]["drtg"] for k in g], [88, 62, 38, 12])


if __name__ == "__main__":
    unittest.main()
