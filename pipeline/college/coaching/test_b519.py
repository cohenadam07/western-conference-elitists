"""B519 to B522: shot zones start in 2022-23, starters' minutes need five starters, an interim tag is its own man's."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as CF  # noqa: E402
import cts as CT  # noqa: E402
import modules as MD  # noqa: E402
import registry as RG  # noqa: E402
import wiki_seasons as WS  # noqa: E402

ZONES = ("rim", "mid", "c3", "o_rim", "o_mid")


class Zones(unittest.TestCase):
    # ESPN placed few shots before 2022-23: D1's median corner share reads 0.8% in 2021-22 and 20.6% a year later
    def test_zone_shares_start_when_college_savants_zones_do(self):
        for k in ZONES:
            self.assertFalse(CT.tracked(k, "2021-22"), k)
            self.assertTrue(CT.tracked(k, "2022-23"), k)

    def test_box_score_shares_keep_their_seasons(self):
        for k in ("fg3r", "o_fg3r", "ftr", "starters_min"):
            self.assertTrue(CT.tracked(k, "2013-14"), k)

    def test_every_stat_names_a_first_season(self):
        for k, x in CF.BY_KEY.items():
            self.assertRegex(x["first"], r"^\d{4}-\d\d$", k)


class Starters(unittest.TestCase):
    # made-up box rows: [id, team, points, minutes, starter]
    def box(self, flagged):
        return [[i, "A", 0, m, i < flagged] for i, m in enumerate([40, 38, 35, 30, 27, 20, 10])]

    def test_five_flagged(self):
        self.assertEqual(CT.starters_minutes(self.box(5)), 170)

    def test_one_flagged_is_not_a_game_of_starters(self):
        for n in (0, 1, 4, 6):
            self.assertIsNone(CT.starters_minutes(self.box(n)))


class AgainstHisYears(unittest.TestCase):
    """Made-up numbers in the real shape: the whole sport reads 8% in one season and 15% in the next, and no coach changed."""

    def build(self):
        rows, of = [], {}
        for cid, by in {"old": {"2016-17": 0.10}, "both": {"2016-17": 0.08, "2020-21": 0.15}, "new": {"2020-21": 0.13},
                        "mid1": {"2016-17": 0.08}, "mid2": {"2020-21": 0.15}}.items():
            of[cid] = [(s, {"trans": (v, 100), "fg3r": (0.4, 100)}, 100) for s, v in by.items()]
            rows += [(s, vals, {"trans": 50}) for s, vals, g in of[cid]]
        careers = {c: MD.career([(v, g) for s, v, g in x]) for c, x in of.items()}
        return careers, MD.on_his_years(careers, of, MD.middles(rows))

    def test_the_man_above_his_years_ranks_first(self):
        careers, on = self.build()
        pct, pools = MD.career_percentiles(on, set(on))
        self.assertEqual(max(pct, key=lambda c: pct[c]["trans"]), "old")      # 10% when everyone read 8%
        self.assertEqual(min(pct, key=lambda c: pct[c]["trans"]), "new")      # 13% when everyone read 15%
        self.assertEqual(pct["mid1"]["trans"], pct["mid2"]["trans"])
        self.assertEqual(pools["trans"], 5)
        self.assertEqual(max(careers, key=lambda c: careers[c]["trans"][0]), "mid2")     # the plain average put him first

    def test_the_value_shown_and_every_other_stat_stay(self):
        careers, on = self.build()
        self.assertEqual(careers["both"]["trans"][0], 0.115)
        self.assertEqual({c: v["fg3r"] for c, v in on.items()}, {c: v["fg3r"] for c, v in careers.items()})


class Interim(unittest.TestCase):
    # the infobox fields as Wikipedia has them
    def test_villanova_2024_25(self):
        name, link, interim = WS.person("[[Kyle Neptune]] (fired), [[Mike Nardi]] (interim)")
        self.assertEqual((link, interim), ("Kyle Neptune", False))

    def test_evansville_2019_20(self):
        v = "[[Walter McCarty]] (placed on admin. leave on Dec. 27, fired on Jan. 21)\n[[Bennie Seltzer]] (interim, from Dec. 27 to Jan. 21)"
        self.assertFalse(WS.person(v)[2])

    def test_his_own_tag_stays(self):
        for v in ("[[Mike Pegues]] (interim)", "[[Mike Pegues]]<br>(interim)", "[[Mike Pegues]]<br/>interim head coach", "Rob Burke (interim)"):
            self.assertTrue(WS.person(v)[2], v)


class TwoMen(unittest.TestCase):
    """B163. The articles' fields and the records as the sources have them; the games are made up to fit."""

    def run_it(self, ib, games, pr=(), es=()):
        gl = [(f"d{i:02}", str(i), c == "W") for i, c in enumerate(games)]
        w = games.count("W")
        rec = dict(men=WS.men(ib), source_url="article", w=w, l=len(games) - w)
        out = RG.two_men("1", "2015-16", rec, [dict(how="yearly_record", source_url="table", **r) for r in pr], [dict(source="espn", **c) for c in es], gl)
        return out and [(r["name"], r["w"], r["l"], r["interim"]) for r in out]

    def test_espn_has_the_second_mans_record(self):          # Wisconsin 2015-16
        got = self.run_it({"head_coach": "[[Bo Ryan]]", "head_coach2": "[[Greg Gard]]"}, "W" * 7 + "L" * 5 + "L" * 8 + "W" * 15, es=[dict(first="Greg", last="Gard", w=15, l=8)])
        self.assertEqual(got, [("Bo Ryan", 7, 5, False), ("Greg Gard", 15, 8, False)])

    def test_the_article_says_how_many_games(self):          # Charlotte 2017-18
        got = self.run_it({"head_coach": "[[Mark Price]] (First 9 games)", "head_coach2": "[[Houston Fancher]] (interim)"}, "WWWLLLLLL" + "WWW" + "L" * 17)
        self.assertEqual(got, [("Mark Price", 3, 6, False), ("Houston Fancher", 3, 17, True)])

    def test_the_second_named_can_come_first(self):          # Kansas 2022-23
        got = self.run_it({"head_coach": "[[Bill Self]]", "head_coach2": "[[Norm Roberts]]"}, "WWWW" + "W" * 20 + "L" * 5 + "WWWW" + "LLL",
                          pr=[dict(coach="Norm Roberts", w=4, l=0, interim=True), dict(coach="Bill Self", w=24, l=8)])
        self.assertEqual([g[:3] for g in got], [("Norm Roberts", 4, 0), ("Bill Self", 24, 8)])

    def test_no_record_no_split(self):                       # Utah 2003-04
        self.assertIsNone(self.run_it({"head_coach": "[[Rick Majerus]]", "head_coach2": "[[Kerry Rupp]]"}, "W" * 24 + "L" * 9))

    def test_records_that_do_not_fit_the_games_split_nothing(self):
        ib = {"head_coach": "[[A Bee]]", "head_coach2": "[[C Dee]]"}
        self.assertIsNone(self.run_it(ib, "WWWWLLLL", es=[dict(first="A", last="Bee", w=1, l=4)]))
        self.assertIsNone(self.run_it(ib, "WWWWLLLL", pr=[dict(coach="A Bee", w=2, l=0), dict(coach="C Dee", w=3, l=4)]))

    def test_two_cuts_that_fit_are_none(self):
        ib = {"head_coach": "[[Bill Self]]", "head_coach2": "[[Norm Roberts]]"}
        self.assertIsNone(self.run_it(ib, "WWWW" + "L" * 8 + "W" * 24, pr=[dict(coach="Norm Roberts", w=4, l=0), dict(coach="Bill Self", w=24, l=8)]))

    def test_one_closing_game_proves_nothing(self):          # Charleston Southern 2023-24
        self.assertIsNone(self.run_it({"head_coach": "[[Barclay Radebaugh]]", "head_coach2": "[[Saah Nimley]]"}, "W" * 10 + "L" * 20, es=[dict(first="Saah", last="Nimley", w=0, l=1)]))

    def test_the_names_in_one_field(self):
        self.assertEqual([m["name"] for m in WS.men({"head_coach": "{{ubl|[[Chris Holtmann]] (first 25 games)|[[Jake Diebler]]}}"})], ["Chris Holtmann", "Jake Diebler"])
        self.assertEqual([m["name"] for m in WS.men({"head_coach": "[[Kyle Neptune]] (fired), [[Mike Nardi]] (interim)"})], ["Kyle Neptune", "Mike Nardi"])


if __name__ == "__main__":
    unittest.main()
