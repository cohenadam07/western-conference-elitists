"""B194: a season the school played outside D1 keeps its listed record, not its few games against D1 teams."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as B  # noqa: E402
import registry as RG  # noqa: E402

MO = "https://en.wikipedia.org/wiki/2011%E2%80%9312_Missouri_Tigers_men's_basketball_team"
MO_LIST = "https://en.wikipedia.org/wiki/List_of_Missouri_Tigers_men's_basketball_seasons"
EV = "https://en.wikipedia.org/wiki/2011%E2%80%9312_Evansville_Purple_Aces_men's_basketball_team"
EV_PAGE = "https://en.wikipedia.org/wiki/Evansville_Purple_Aces_men's_basketball"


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



class ShortGames(unittest.TestCase):
    # B195: the Mac registry's real 2011-12 rows and the programs' real season-list lines
    def reg(self):
        return {"seasons": {
            "142|2011-12": [dict(name="Frank Haith", w=30, l=5, games=["2011-11-11", "2012-03-16", 34, 29, 5], src=[MO, MO_LIST])],
            "339|2011-12": [dict(name="Marty Simmons", w=16, l=16, games=["2011-11-12", "2012-03-03", 31, 16, 15], src=[EV, EV_PAGE])]}}

    def progs(self):
        return {"142": {"seasons": [dict(season="2011-12", coach="Frank Haith", w=30, l=5, how="yearly_record")]},
                "339": {"seasons": [dict(season="2011-12", coach="Marty Simmons", w=16, l=15, how="table")]}}

    def test_two_pages_alike_over_espn_short(self):
        reg = self.reg()
        self.assertEqual(RG.short_games(reg, self.progs()), ["142|2011-12"])
        mo, ev = reg["seasons"]["142|2011-12"][0], reg["seasons"]["339|2011-12"][0]
        self.assertIsNone(B.season_games(mo))                        # Missouri reads 30-5, not ESPN's 29-5
        self.assertEqual(B.season_games(ev), ev["games"])             # the article and the list give Evansville apart

    def test_only_with_the_season_list_alike(self):
        reg, progs = self.reg(), self.progs()
        progs["142"]["seasons"][0]["w"] = 31                          # a made-up list line that disagrees
        self.assertEqual(RG.short_games(reg, progs), [])
        reg = self.reg()
        reg["seasons"]["142|2011-12"][0]["src"] = [MO_LIST]            # no one-season article behind the row
        self.assertEqual(RG.short_games(reg, self.progs()), [])

    def test_a_record_that_lacks_one_of_espn_s_wins_keeps_the_games(self):
        reg = self.reg()
        reg["seasons"]["142|2011-12"][0].update(w=28, l=6)              # a made-up record with fewer wins than ESPN's
        progs = self.progs(); progs["142"]["seasons"][0].update(w=28, l=6)
        self.assertEqual(RG.short_games(reg, progs), [])


if __name__ == "__main__":
    unittest.main()
