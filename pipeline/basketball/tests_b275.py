"""B275 to B289: NBA Coaching Savant, the finds of Dec 22 2026.

    python3 pipeline/basketball/tests_b275.py

Names and numbers in the hand-made cases are made up; the cases that read public/bcs are the published seasons.
"""
import datetime as dt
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
import context as CX  # noqa: E402
import cts  # noqa: E402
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


class B277SeasonInProgress(unittest.TestCase):
    """The last ten games and the playoff field are not known in December."""

    @staticmethod
    def logs(games, playoffs=()):
        d0 = dt.date(2025, 10, 21)
        def pair(i, a, b, kind):
            day = str(d0 + dt.timedelta(days=2 * i))
            return [dict(gid=f"{kind}{i}{a}", date=day, team=t, opp=o, home=t == a, wl="W" if t == a else "L", pts=110 if t == a else 100, pm=10 if t == a else -10, type=kind) for t, o in ((a, b), (b, a))]
        out = [r for i in range(games) for r in pair(i, "BOS", "NYK", "RS")]
        return out + [r for j, (a, b) in enumerate(playoffs) for r in pair(games + j, a, b, "PO")]

    def bos(self, *a):
        rows = CX.build("2025-26", self.logs(*a), None, lambda r: "c", {}, {}, log=lambda *x: None)
        return [r for r in rows if r["team"] == "BOS" and r["type"] == "RS"]

    def test_december(self):
        rs = self.bos(28)
        self.assertEqual([r["phase"] for r in rs[:10]], ["first10"] * 10)
        self.assertNotIn("last10", {r["phase"] for r in rs})
        self.assertEqual({r["opp_playoff"] for r in rs}, {None})
        self.assertEqual(cts.splits(rs)["opp_playoff"], {})

    def test_the_last_ten_of_82_before_the_playoffs(self):
        self.assertEqual([r["game_no"] for r in self.bos(82) if r["phase"] == "last10"], list(range(73, 83)))
        self.assertEqual([r["game_no"] for r in self.bos(75) if r["phase"] == "last10"], [73, 74, 75])

    def test_a_short_season_once_it_is_over(self):
        field = [("BOS", "MIA"), ("CLE", "ORL"), ("MIL", "IND"), ("PHI", "ATL"), ("OKC", "LAL"), ("DEN", "MIN"), ("HOU", "GSW"), ("DAL", "PHX")]
        rs = self.bos(66, field)
        self.assertEqual([r["game_no"] for r in rs if r["phase"] == "last10"], list(range(57, 67)))
        self.assertEqual({r["opp_playoff"] for r in rs}, {False})       # the Knicks are not in this made-up field
        self.assertEqual({r["opp_playoff"] for r in self.bos(66, field[:4])}, {None})      # half the field: not known yet


class B287AfterTimeouts(unittest.TestCase):
    def test_the_words_leave_out_what_the_number_leaves_out(self):
        # cts.game_management puts the last two minutes under own_late and opp_late, which only Late-game ATO reads
        for key in ("ato", "ato_vs", "ato_d"):
            self.assertIn("outside the last two minutes of the fourth and overtime", CF.BY_KEY[key]["what"], key)


class B329AddedUp(unittest.TestCase):
    def test_every_published_career_is_the_sum_of_its_seasons(self):
        first = lambda key: CF.BY_KEY[key]["first"]  # noqa: E731
        got = {}
        for f in glob.glob(os.path.join(BCS, "c", "*.json")):
            with open(f) as fh:
                page = json.load(fh)
            values = {(s["season"], s["team"], page["id"]): {k: tuple(v) for k, v in s["values"].items()} for s in page["seasons"]}
            c = MD.career(list(values.items()), values, first).get("w_spread")
            if c:
                got[page["name"]] = c[0]
                self.assertAlmostEqual(c[0], sum(v["w_spread"][0] for k, v in values.items() if "w_spread" in v and k[0] >= "2015-16"), 3, page["name"])
        self.assertGreater(len(got), 80)

    def test_two_seasons_by_hand(self):
        a, b = ("2023-24", "AAA", "x"), (S, "AAA", "x")
        values = {a: dict(winpct=(50.0, 82), w_spread=(6.0, 82)), b: dict(winpct=(50.0, 29), w_spread=(-1.0, 29))}
        self.assertEqual(MD.career([(a, values[a]), (b, values[b])], values)["w_spread"], (5.0, 111, 2))


class B289CountChange(unittest.TestCase):
    def test_both_stats_say_the_count_changed(self):
        for key in ("sec_touch", "drives"):
            self.assertIn("The NBA changed its count in 2024-25", CF.BY_KEY[key]["what"], key)


class B288WholeTeam(unittest.TestCase):
    """The NBA's team tables cannot be split between two men who coached one season: the row says so."""

    def test_tracking_rows_of_a_shared_season(self):
        vals = dict(winpct=(50.0, 36), pace=(98.3, 36), defl=(14.14, 36), passes=(270.0, 36))
        self.assertEqual(MD.whole_team(dict(identity=dict(pace=98.3)), vals, True), ["passes", "defl"])
        self.assertEqual(MD.whole_team(dict(identity=dict(pace=98.3)), vals, False), [])

    def test_the_box_score_rows_where_there_is_no_play_by_play(self):
        vals = dict(winpct=(50.0, 12), pace=(92.95, 12), ortg=(106.1, 12), closes_best=(1.0, 5))
        self.assertEqual(MD.whole_team(dict(identity=None), vals, True), ["pace", "ortg"])


if __name__ == "__main__":
    unittest.main()
