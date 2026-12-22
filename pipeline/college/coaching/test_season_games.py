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

    # B333: Saint Joseph's 2012-13 has 31 of its 32 games on file, 17-14, and its program's page gives no record a season
    SJ = "https://en.wikipedia.org/wiki/2012%E2%80%9313_Saint_Joseph%27s_Hawks_men%27s_basketball_team"

    def joes(self):
        return ({"coaches": {"phil-martelli": dict(name="Phil Martelli", wiki="Phil Martelli")},
                 "seasons": {"2603|2012-13": [dict(name="Phil Martelli", coach="phil-martelli", w=18, l=14, games=["2012-11-16", "2013-03-19", 31, 17, 14], src=[self.SJ])]}},
                {"Phil Martelli": dict(records=[["2012-13", "Saint Joseph's", 18, 14]])})

    def test_the_coachs_article_is_the_second_page_when_the_list_has_no_record(self):
        for lines in ([], [dict(season="2012-13", coach="Phil Martelli", w=None, l=None)]):
            reg, bio = self.joes()
            self.assertEqual(RG.short_games(reg, {"2603": {"seasons": lines}}, bio), ["2603|2012-13"])
            self.assertIsNone(B.season_games(reg["seasons"]["2603|2012-13"][0]))

    def test_the_coachs_article_never_overrules_a_list_or_a_different_record(self):
        reg, bio = self.joes()                                         # a made-up list line that disagrees
        self.assertEqual(RG.short_games(reg, {"2603": {"seasons": [dict(season="2012-13", coach="Phil Martelli", w=17, l=14)]}}, bio), [])
        bio["Phil Martelli"]["records"] = [["2012-13", "Saint Joseph's", 18, 13]]      # made up: his article disagrees
        self.assertEqual(RG.short_games(reg, {"2603": {"seasons": []}}, bio), [])
        self.assertEqual(RG.short_games(reg, {"2603": {"seasons": []}}, {}), [])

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



class OneIdAGame(unittest.TestCase):
    # B333: ESPN's real rows, (date, game id, home, away, home points, away points)
    DUKE = [("2012-11-22", "323270135", "135", "150", 71, 89), ("2012-11-22", "400408525", "135", "150", 71, 89)]
    BOISE = [("2012-12-23", "323580068", "2443", "68", 51, 67), ("2012-12-23", "400419108", "2443", "68", 49, 67)]
    KC = [("2020-12-19", "401270453", "140", "123410", 98, 42), ("2020-12-19", "401270454", "140", "123410", 95, 36)]
    IND = [("2004-12-21", "243560282", "282", "30", 64, 68), ("2004-12-21", "243560030", "30", "282", 81, 78)]

    def table(self, rows):
        """season_games() over a one-season table made of rows."""
        import tempfile
        import pandas as pd
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "rebuilt", "2012-13"))
            pd.DataFrame(rows, columns=["date", "gid", "home", "away", "hs", "as_"]).to_pickle(os.path.join(d, "rebuilt", "2012-13", "games.pkl"))
            was = RG.OUT, RG.CBB, RG.SEASONS
            RG.OUT, RG.CBB, RG.SEASONS = d, d, ["2012-13"]
            try:
                return RG.season_games()["2012-13"]
            finally:
                RG.OUT, RG.CBB, RG.SEASONS = was

    def test_a_game_with_two_ids_counts_once(self):
        by = self.table(self.DUKE + self.BOISE)
        self.assertEqual([(d, w) for d, _, w in by["150"]], [("2012-11-22", True)])
        self.assertEqual([(d, w) for d, _, w in by["135"]], [("2012-11-22", False)])
        self.assertEqual([(d, w) for d, _, w in by["68"]], [("2012-12-23", True)])

    def test_two_real_games_on_one_day_stay_two(self):
        by = self.table(self.KC + self.IND)
        self.assertEqual([w for _, _, w in by["140"]], [True, True])
        self.assertEqual(sorted(w for _, _, w in by["282"]), [False, False])

    def test_an_unplayed_row_beside_the_game(self):
        self.assertEqual(len(self.table([("2003-03-21", "230800218", "218", "103", 75, 62), ("2003-03-21", "230800103", "103", "218", 0, 0)])["218"]), 1)


CL_DECADE = "https://en.wikipedia.org/wiki/Clemson_Tigers_men's_basketball,_2000%E2%80%932009"
CL_LIST = "https://en.wikipedia.org/wiki/List_of_Clemson_Tigers_men's_basketball_seasons"
CL_0708 = "https://en.wikipedia.org/wiki/2007%E2%80%9308_Clemson_Tigers_men's_basketball_team"


class GroupArticles(unittest.TestCase):
    # B196: the Mac registry's real Clemson rows and the real season-list lines
    def reg(self):
        return {"coaches": {"larry-shyatt": dict(name="Larry Shyatt", teams=["228"]), "oliver-purnell": dict(name="Oliver Purnell", teams=["2168", "295"])},
                "seasons": {
                    "228|2002-03": [dict(name="Larry Shyatt", title="Larry Shyatt", w=10, l=20, src=[CL_DECADE, CL_LIST], coach="larry-shyatt",
                                         games=["2002-11-24", "2003-03-13", 28, 15, 13])],
                    "228|2003-04": [dict(name="Larry Shyatt", title="Larry Shyatt", w=10, l=20, src=[CL_DECADE], coach="larry-shyatt",
                                         games=["2003-11-21", "2004-03-11", 28, 10, 18])],
                    "228|2007-08": [dict(name="Oliver Purnell", title="Oliver Purnell", w=24, l=10, src=[CL_0708, CL_LIST], coach="oliver-purnell",
                                         games=["2007-11-12", "2008-03-21", 34, 24, 10])]}}

    def progs(self):
        return {"228": {"seasons": [dict(season="2002-03", coach="Larry Shyatt", coach_title="Larry Shyatt", w=15, l=13, source_url=CL_LIST, how="yearly_record"),
                                    dict(season="2003-04", coach="Oliver Purnell", coach_title="Oliver Purnell", w=10, l=18, source_url=CL_LIST, how="yearly_record"),
                                    dict(season="2007-08", coach="Oliver Purnell", coach_title="Oliver Purnell", w=24, l=10, source_url=CL_LIST, how="yearly_record")]}}

    def test_a_decade_article_gives_way_to_the_season_list(self):
        reg = self.reg()
        self.assertEqual(RG.group_articles(reg, self.progs()), [("228|2003-04", "larry-shyatt", "oliver-purnell")])
        r = reg["seasons"]["228|2003-04"][0]
        self.assertEqual((r["coach"], r["w"], r["l"], r["src"][0]), ("oliver-purnell", 10, 18, CL_LIST))
        self.assertEqual(r["games"][2:], [28, 10, 18])                                   # the games stay the team's
        self.assertIn("228", reg["coaches"]["oliver-purnell"]["teams"])
        r = reg["seasons"]["228|2002-03"][0]                                             # his own season: the list's record
        self.assertEqual((r["coach"], r["w"], r["l"]), ("larry-shyatt", 15, 13))
        self.assertEqual(reg["seasons"]["228|2007-08"][0]["w"], 24)                       # a season's own article is left alone

    def test_a_man_with_no_card_at_the_school_is_not_made(self):
        reg = self.reg()
        del reg["seasons"]["228|2007-08"]                                               # a made-up registry: no Purnell row at Clemson
        self.assertEqual(RG.group_articles(reg, self.progs()), [])
        self.assertEqual(reg["seasons"]["228|2003-04"][0]["coach"], "larry-shyatt")


if __name__ == "__main__":
    unittest.main()
