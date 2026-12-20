"""B194: a season the school played outside D1 keeps its listed record, not its few games against D1 teams."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as B  # noqa: E402


class SeasonGames(unittest.TestCase):
    # the Mac registry's own rows: [first game, last game, games, won, lost] is what ESPN has for the season
    def test_a_division_ii_season_keeps_its_listed_record(self):
        ucsd = dict(name="Greg Lanthier", w=7, l=21, games=["2002-12-02", "2002-12-14", 2, 0, 2])          # UC San Diego 2002-03
        fgcu = dict(name="Dave Balza", w=27, l=6, games=["2006-11-15", "2007-02-13", 3, 0, 3])            # Florida Gulf Coast 2006-07
        self.assertIsNone(B.season_games(ucsd))
        self.assertIsNone(B.season_games(fgcu))

    def test_a_partial_d1_season_keeps_its_listed_record(self):
        hcu = dict(name="Ron Cottrell", w=13, l=15, games=["2007-11-09", "2008-01-22", 10, 1, 9])          # Houston Christian 2007-08
        self.assertIsNone(B.season_games(hcu))

    def test_a_d1_season_is_its_games(self):
        g = ["2006-11-10", "2007-03-31", 38, 35, 3]                                                         # a made-up D1 season
        self.assertEqual(B.season_games(dict(w=35, l=4, games=g)), g)     # a vacated or miscounted line: the games stand
        self.assertEqual(B.season_games(dict(w=None, l=None, games=g)), g)
        self.assertIsNone(B.season_games(dict(w=20, l=10)))


if __name__ == "__main__":
    unittest.main()
