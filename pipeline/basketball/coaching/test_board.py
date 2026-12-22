"""Hand-worked cases for board.py (the front page's file and the follows-the-coach dots).

    python3 pipeline/basketball/coaching/test_board.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402


class Pairs(unittest.TestCase):
    def test_next_season_crosses_the_century(self):
        self.assertEqual(B.next_season("1998-99"), "1999-00")
        self.assertEqual(B.next_season("1999-00"), "2000-01")

    def test_stay_and_move(self):
        rows = [("2010-11", "AAA", "ann", {"pace": 80}), ("2011-12", "AAA", "ann", {"pace": 70}),
                ("2012-13", "BBB", "ann", {"pace": 60}), ("2013-14", "BBB", "ann", {"pace": 50})]
        self.assertEqual(B.pairs(rows, "pace"), ([(80, 70), (60, 50)], [(70, 60)]))

    def test_a_shared_team_season_is_not_a_stay(self):
        rows = [("2010-11", "AAA", "ann", {"pace": 80}), ("2011-12", "AAA", "ann", {"pace": 70}), ("2011-12", "AAA", "bob", {"pace": 20})]
        self.assertEqual(B.pairs(rows, "pace"), ([], []))

    def test_a_gap_year_is_not_a_stay_but_a_later_team_is_a_move(self):
        rows = [("2010-11", "AAA", "ann", {"pace": 80}), ("2012-13", "AAA", "ann", {"pace": 70}), ("2015-16", "BBB", "ann", {"pace": 40})]
        self.assertEqual(B.pairs(rows, "pace"), ([], [(70, 40)]))

    def test_a_season_without_the_stat_makes_no_pair(self):
        rows = [("2010-11", "AAA", "ann", {}), ("2011-12", "AAA", "ann", {"pace": 70})]
        self.assertEqual(B.pairs(rows, "pace"), ([], []))


class Levels(unittest.TestCase):
    def test_too_few_pairs_is_none(self):
        self.assertIsNone(B.correlation([(i, i) for i in range(24)]))
        self.assertEqual(B.correlation([(i, i) for i in range(25)]), 1.0)

    def test_the_smaller_correlation_sets_the_level(self):
        def level(stay, move):
            real = B.correlation
            B.correlation = lambda ps: ps
            try:
                pairs, B.pairs = B.pairs, lambda rows, key: (Fake(stay), Fake(move))
                return B.travels([], ["k"])["k"]["level"]
            finally:
                B.correlation, B.pairs = real, pairs
        self.assertEqual(level(.80, .30), 3)
        self.assertEqual(level(.80, .29), 2)
        self.assertEqual(level(.15, .90), 2)
        self.assertEqual(level(.14, .90), 1)
        self.assertEqual(level(.70, -.40), 1)


class Fake(float):
    def __len__(self):
        return 30


class Board(unittest.TestCase):
    def page(self, **season):
        s = dict(season="2026-27", team="AAA", w=3, l=2, ranked=False, values={"pace": [99.1, 5], "ato": [None, 0]}, pct={}, early={"pace": 61})
        s.update(season)
        return dict(name="Ann", seasons=[s], career=dict(all_time=dict(seasons=1), stats={"pace": dict(v=99.1, pct=None, early=58), "net": dict(v=1.5, pct=70)}))

    def test_an_early_read_is_marked(self):
        e = B.coach_entry(self.page(), "2026-27")
        self.assertEqual(e["career"], {"pace": [99.1, 58, 1], "net": [1.5, 70]})
        self.assertEqual(e["now"], {"pace": [99.1, 61, 1]})

    def test_a_ranked_season_reads_its_percentile(self):
        e = B.coach_entry(self.page(ranked=True, pct={"pace": 44}, early={}), "2026-27")
        self.assertEqual(e["now"], {"pace": [99.1, 44]})

    def test_a_coach_without_this_season_is_left_out(self):
        self.assertIsNone(B.coach_entry(self.page(season="2025-26"), "2026-27"))


if __name__ == "__main__":
    unittest.main()
