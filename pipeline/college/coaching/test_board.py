"""Hand-worked cases for board.py (the front page's file) and the NCAA Tournament rate in a season without a field.

    python3 -W ignore pipeline/college/coaching/test_board.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]      # this folder's config.py, not College Savant's
import board as B  # noqa: E402
import build  # noqa: E402


def page(cid, team, value, pct=None, early=None, season="2026-27"):
    s = dict(season=season, team=team, w=9, l=2, ranked=False, values={"tempo": [value, 11]}, live_pools={"tempo": 2},
             live_pct={"tempo": pct} if pct else {}, early={"tempo": early} if early else {}, pct={})
    return dict(id=cid, name=cid.title(), seasons=[s], career=dict(all_time=dict(seasons=4), stats={"tempo": dict(v=value, pct=pct, early=early, pool=573)}))


class Board(unittest.TestCase):
    def test_columns_line_up_with_the_coaches(self):
        self.assertEqual(B.column([[67.9, 20], None, [71.0, 55, 1]]), dict(v=[67.9, None, 71.0], p=[20, None, None], e=[None, None, 55]))

    def test_no_early_column_when_nobody_has_one(self):
        self.assertEqual(B.column([[67.9, 20], None]), dict(v=[67.9, None], p=[20, None]))

    def test_the_board_from_three_pages(self):
        index = dict(meta=dict(current="2026-27", through="2026-12-21"), stats=[dict(key="tempo"), dict(key="unused")])
        pages = [page("zed", "41", 67.9, pct=20), page("ann", "2", 71.0, early=55), page("old", "9", 60.0, pct=5, season="2025-26")]
        b = B.make(index, pages, [dict(id=41, conf=4, rank=6), dict(id="2", conf=999)])
        self.assertEqual([(c["id"], c["conf"], c["rank"], c["w"], c["l"]) for c in b["coaches"]], [("ann", None, None, 9, 2), ("zed", "Big East", 6, 9, 2)])
        self.assertEqual(b["stats"], {"tempo": dict(career=dict(v=[71.0, 67.9], p=[None, 20], e=[55, None]), now=dict(v=[71.0, 67.9], p=[None, 20], e=[55, None]))})
        self.assertEqual((b["pools"], b["live_pools"]), ({"tempo": 573}, {"tempo": 2}))


class TournamentRate(unittest.TestCase):
    def season(self, *seeds, stored=False):
        return dict(cts={i: dict(tournament=dict(seed=x, other=[]), values={"ncaa_rate": [0.0, 1]} if stored else {}) for i, x in enumerate(seeds)})

    def rates(self, b):
        return [c["values"].get("ncaa_rate") for c in b["cts"].values()]

    def test_a_season_with_a_field_reads_yes_or_no(self):
        b = self.season(2, None)
        self.assertFalse(build.ncaa_rate(b))
        self.assertEqual(self.rates(b), [[100.0, 1], [0.0, 1]])

    def test_before_selection_sunday_there_is_no_rate(self):
        b = self.season(None, None)
        self.assertFalse(build.ncaa_rate(b))
        self.assertEqual(self.rates(b), [None, None])

    def test_a_stored_season_with_no_tournament_loses_its_zeros(self):
        # 2019-20, cancelled, as the bundles built before Dec 2026 hold it
        b = self.season(None, None, stored=True)
        self.assertTrue(build.ncaa_rate(b))
        self.assertEqual(self.rates(b), [None, None])


if __name__ == "__main__":
    unittest.main()
