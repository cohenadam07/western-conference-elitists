"""B275 to B289: NBA Coaching Savant, the finds of Dec 22 2026.

    python3 pipeline/basketball/tests_b275.py

Names and numbers in the hand-made cases are made up; the cases that read public/bcs are the published seasons.
"""
import copy
import datetime as dt
import glob
import gzip
import json
import os
import sys
import unittest
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))

import config as CF  # noqa: E402
import context as CX  # noqa: E402
import cts  # noqa: E402
import gamefile as GF  # noqa: E402
import habits as HB  # noqa: E402
import modules as MD  # noqa: E402
import nbatables as NT  # noqa: E402
import refresh_live as R  # noqa: E402
import registry as RG  # noqa: E402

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


def espn(gid):
    with gzip.open(os.path.join(HERE, "coaching", "fixtures", f"espn-{gid}.json.gz"), "rt") as fh:
        return json.load(fh)


class B279RunningScore(unittest.TestCase):
    """ESPN's stamped score jumps up and back where a play sits out of place: possessions worth -71 to +70."""

    @staticmethod
    def play(team, tid, made, pts, h, a):
        return dict(team=team, tid=tid, scoring=made, value=pts, pts_att=pts, score_home=h, score_away=a)

    def test_a_stamp_out_of_place_moves_nothing(self):
        P = self.play       # made up: a timeout stamped 75-69 in the first quarter, and one stamped before the basket at its clock
        plays = [P("H", 92, True, 2, 2, 0), P("H", 16, False, 0, 75, 69), P("A", 92, True, 3, 2, 3), P("H", 16, False, 0, 2, 0), P("H", 97, True, 1, 3, 3)]
        self.assertEqual(GF.running_score(plays, "H", "A"), ([(2, 0), (2, 0), (2, 3), (2, 3), (3, 3)], [(0, 0)] * 5))

    def test_a_basket_nobody_logged_counts_from_the_first_stamp_that_has_it(self):
        P = self.play
        plays = [P("H", 92, True, 2, 2, 0), P("A", 155, False, 0, 2, 2), P("H", 92, True, 2, 4, 2)]
        self.assertEqual(GF.running_score(plays, "H", "A"), ([(2, 0), (2, 2), (4, 2)], [(0, 0), (0, 2), (0, 0)]))

    def test_the_games_that_showed_it(self):
        for gid, final in (("291210026", {"UTA": 120, "ORL": 111}), ("280118021", {"PHX": 115, "MIN": 95})):
            g = GF.game(espn(gid))
            self.assertEqual({k: t["pts"] for k, t in g["team"].items()}, final)
            self.assertEqual(R.points_check({"games": [g]}), [], gid)
            for t in g["team"].values():
                self.assertEqual(sum(t["q_pts"]), t["pts"], gid)

    def test_a_long_gap_that_a_stray_stamp_closes_is_still_a_basket(self):
        P = self.play       # made up: a basket ESPN left out, on the stamps for 40 plays, then one play carrying the score without it
        plays = [P("H", 92, True, 2, 2, 0)] + [P("A", 155, False, 0, 2, 2)] * 40 + [P("H", 16, False, 0, 2, 0)] + [P("A", 155, False, 0, 2, 2)] * 3
        score, unlogged = GF.running_score(plays, "H", "A")
        self.assertEqual(score, [(2, 0)] + [(2, 2)] * 44)
        self.assertEqual([i for i, x in enumerate(unlogged) if any(x)], [1])

    def test_baskets_left_out_one_after_another_each_count_where_they_are_missing(self):
        P = self.play       # made up: ESPN leaves out two baskets, ten plays apart, and nothing takes either back
        plays = [P("H", 92, True, 2, 2, 0)] + [P("A", 155, False, 0, 2, 2)] * 10 + [P("A", 155, False, 0, 2, 4)] * 40
        score, unlogged = GF.running_score(plays, "H", "A")
        self.assertEqual(score, [(2, 0)] + [(2, 2)] * 10 + [(2, 4)] * 40)
        self.assertEqual([(i, x) for i, x in enumerate(unlogged) if any(x)], [(1, (0, 2)), (11, (0, 2))])

    def test_the_quarters_are_the_ones_espn_prints(self):
        q = {k: t["q_pts"] for k, t in GF.game(espn("400828544"))["team"].items()}       # MIL at NOP, Jan 23 2016
        self.assertEqual(q, {"NOP": [22, 30, 32, 32], "MIL": [23, 28, 23, 25]})

    def test_the_gate(self):
        g = dict(gid="1", date="d", poss=[["AAA", 1, 0, 9, -71], ["AAA", 1, 9, 20, 5], ["BBB", 2, 0, 9, 9]])
        self.assertEqual(R.points_check({"games": [g]}), ["game 1 (d): a AAA possession worth -71 points, period 1", "game 1 (d): a BBB possession worth 9 points, period 2"])
        self.assertEqual(R.points_check({"games": [dict(g, pbp_ok=False)]}), [])


class B408TheEndOfTheLog(unittest.TestCase):
    """The last stamp is not always the final score, and a log that stops short is not a covered game."""

    def test_plays_that_add_up_to_the_box_are_the_score(self):
        g = GF.game(espn("240115026"))      # MIA at UTA, Jan 15 2004: the closing stamps say 64-64
        self.assertEqual({k: (t["pts"], t["q_pts"]) for k, t in g["team"].items()}, {"UTA": (97, [22, 22, 20, 33]), "MIA": (85, [24, 16, 24, 21])})
        self.assertTrue(g["pbp_ok"])

    def test_a_log_short_of_the_nba_s_final_score_is_not_covered(self):
        import process as P
        def game(gid, a, b):                # made up
            return dict(gid=gid, nba_gid="n" + gid, pbp_ok=True, stints_ok=True, team=dict(AAA=dict(stint_pts=a), BBB=dict(stint_pts=b)))
        games = [game("1", 109, 98), game("2", 126, 120), game("3", 128, 117), game("4", 50, 50)]
        finals = {("n" + k, t): v for k in "123" for t, v in (("AAA", 128), ("BBB", 120))}       # no final for the fourth yet
        self.assertEqual(P.hold_to_final(games, finals), ["1", "3"])
        self.assertEqual([(x["pbp_ok"], x["stints_ok"]) for x in games], [(False, False), (True, True), (False, False), (True, True)])

    def test_the_season_reader_asks(self):
        import inspect
        import process as P
        self.assertIn("hold_to_final(games, nba_finals(season))", inspect.getsource(P.process))


class B418Fouls(unittest.TestCase):
    """A personal foul is what the box score charges, and a play for two men counts for both."""

    def test_every_man_has_his_box_score_fouls(self):
        # a double personal (Bell and Jones), an inbound foul (Shumpert), hanging on the rim (Jackson)
        for gid, names in (("240115026", ("Raja Bell", "Eddie Jones")), ("400974437", ("Iman Shumpert",)),
                           ("401071433", ("Jaren Jackson Jr.",))):
            e = espn(gid)
            got = {p["name"]: p["pf"] for p in GF.game(e)["players"].values()}
            for b in e["players"]:
                if b["name"] in names:
                    self.assertEqual(got[b["name"]], b["pf"], (gid, b["name"]))

    def as_type(self, tid):                 # his hanging technical, 9:21 of the 2nd, as another call (made up)
        e = espn("401071433")
        play = next(p for p in e["plays"] if str(p["tid"]) == "33")
        play["tid"] = tid
        return GF.game(e)["players"][play["ath"][0]]

    def test_a_flagrant_two_is_a_foul_and_no_choice_to_sit(self):
        hang, one, two = (self.as_type(t) for t in ("33", "32", "31"))
        self.assertEqual((one["pf"], two["pf"]), (hang["pf"] + 1, hang["pf"] + 1))
        at = lambda p: [x for x in p["trouble"] if x[:2] == [2, 561.0]]     # noqa: E731
        self.assertEqual(at(hang), [])
        self.assertIsNotNone(at(one)[0][3])
        self.assertIsNone(at(two)[0][3])

    def test_two_double_technicals_send_off_both(self):
        e = espn("401909327")               # one double technical, Thompson and Turner; a second is made up
        i = next(i for i, p in enumerate(e["plays"]) if str(p["tid"]) == "30")
        pair = e["plays"][i]["ath"]
        self.assertEqual([GF.game(copy.deepcopy(e))["players"][a]["exit"] for a in pair], [None, None])
        e["plays"].insert(i + 1, dict(e["plays"][i], pid="made-up"))
        self.assertEqual([GF.game(e)["players"][a]["exit"] for a in pair], ["ejected", "ejected"])


class B281Starters(unittest.TestCase):
    """ESPN's box flags no starters in many games of 2004-05 and 2005-06 (here MIA at MEM, Nov 2 2005): the five at
    the tip started."""

    def test_no_starter_flagged(self):
        raw = espn("251102029")
        self.assertEqual([p["name"] for p in raw["players"] if p.get("starter")], [])
        g = GF.game(raw)
        for t in g["team"].values():
            self.assertEqual(len(t["starters"]), 5)
        side = {True: 3, False: 4}
        for t in g["team"].values():
            self.assertEqual(set(t["starters"]), set(g["stints"][0][side[t["home"]]]))
            self.assertEqual({k for k, p in g["players"].items() if p["starter"] and p["team"] == t["espn"]}, set(t["starters"]))


class B278Missing(unittest.TestCase):
    """A regular who had already played for another team was still "missing" for his old one, for up to 20 days."""

    def test_when_he_is_with_another_team(self):
        # made up: eight games for AAA to Feb 1, then BBB from Feb 7
        his = [("2026-01-20", "AAA"), ("2026-02-01", "AAA"), ("2026-02-07", "BBB"), ("2026-02-10", "BBB")]
        for date, team, gone in (("2026-01-25", "AAA", False), ("2026-02-03", "AAA", False), ("2026-02-07", "AAA", True), ("2026-02-08", "AAA", True),
                                 ("2026-02-20", "AAA", True), ("2026-01-22", "BBB", True), ("2026-02-05", "BBB", False), ("2026-02-08", "BBB", False)):
            self.assertEqual(CX.with_another_team(his, team, date), gone, (date, team))
        self.assertFalse(CX.with_another_team([], "AAA", "2026-01-01"))

    def test_the_games_table(self):
        # made up: "x" plays three games for AAA, is traded, plays for CCC on Feb 7 and is not AAA's to miss on Feb 8
        def g(gid, date, home, away, on):
            box = defaultdict(float)
            team = lambda t, h: dict(espn=t, home=h, pts=100, opp_pts=99, poss=0, opp_poss=0, box=box, starters=[], stint_pts=100, diet={}, trans=[0, 0], lead_max=0, deficit_max=0, sec_leading=0, q_pts=[25] * 4, clutch={})  # noqa: E731
            return dict(gid=gid, date=date, home=home, away=away, stype=2, periods=4, team={home: team(home, True), away: team(away, False)},
                        players={p: dict(team=t, dnp=False, sec=600.0) for p, t in on.items()}, stints=[], poss=[], pbp_ok=False)
        games = [g("1", "2026-01-28", "AAA", "BBB", {"x": "AAA", "y": "AAA"}), g("2", "2026-02-01", "AAA", "BBB", {"x": "AAA", "y": "AAA"}),
                 g("3", "2026-02-03", "AAA", "BBB", {"y": "AAA"}), g("4", "2026-02-07", "CCC", "BBB", {"x": "CCC"}), g("5", "2026-02-08", "AAA", "BBB", {"y": "AAA"})]
        logs = [dict(gid="n" + x["gid"], date=x["date"], team=t, opp=o, home=t == x["home"], wl="W" if t == x["home"] else "L", pts=100, pm=1, type="RS")
                for x in games for t, o in ((x["home"], x["away"]), (x["away"], x["home"]))]
        rows = CX.build("2025-26", logs, dict(games=games), lambda r: "c", {"x": 4.0}, {}, log=lambda *a: None)
        self.assertEqual({r["date"]: (r["missing"], r["missing_impact"]) for r in rows if r["team"] == "AAA"},
                         {"2026-01-28": ([], 0), "2026-02-01": ([], 0), "2026-02-03": (["x"], 4.0), "2026-02-08": ([], 0)})


class B280TimeoutsNotLogged(unittest.TestCase):
    """ESPN logged none of Sacramento's timeouts from Dec 28 2007 to 2011-12: not tracked, not a coach who calls none."""

    @staticmethod
    def games(n, without):
        """n copies of PHX v MIN (Jan 18 2008), the first `without` of them with Phoenix's timeouts taken out."""
        g = GF.game(espn("280118021"))
        out = []
        for i in range(n):
            x = copy.deepcopy(g)
            x.update(gid=str(i), date=f"2008-02-{i + 1:02d}", stype=2)
            if i < without:
                x["timeouts"] = [t for t in x["timeouts"] if t["team"] != "PHX"]
                for r in x["runs"]:
                    r["timeout"] = r["timeout"] and r["team"] != "PHX"
            out.append(x)
        return out

    def test_ten_in_a_row(self):
        gs = self.games(12, 9)
        cts.mark_timeouts(gs)
        self.assertTrue(all("to_logged" not in t for g in gs for t in g["team"].values()))
        gs = self.games(12, 10)
        cts.mark_timeouts(gs)
        self.assertEqual([g["team"]["PHX"].get("to_logged", True) for g in gs], [False] * 10 + [True] * 2)
        self.assertTrue(all("to_logged" not in g["team"]["MIN"] for g in gs))

    def test_the_numbers(self):
        whole = cts.game_management(self.games(2, 0), "PHX", None, 2007)
        gs = self.games(12, 10)
        cts.mark_timeouts(gs)
        part = cts.game_management(gs, "PHX", None, 2007)
        self.assertGreater(whole["to_g"], 0)
        for k in ("to_games", "to_g", "to_run_share", "unused_close", "close_finishes", "adv_to", "runs"):
            self.assertEqual(part[k], whole[k], k)          # the two games on file, not two of twelve
        none = cts.game_management(gs[:10], "PHX", None, 2007)
        self.assertEqual([none[k] for k in ("to_games", "to_g", "to_run_share", "unused_close", "adv_to", "ato_own")], [0] + [None] * 5)
        self.assertEqual({(r["to_n"], r["no_n"]) for r in none["runs"].values()}, {(0, 0)})
        c = dict(results=dict(g=10, pct=0.5, net=None, adj_net=None, close_w=0, close_g=0), management=none)
        self.assertEqual({"to_g", "to_run", "unused", "adv_to", "run_stop", "ato", "ato_vs"} & set(MD.season_values(c, {})), set())

    def test_a_career_weighs_the_games_on_file(self):
        a, b = ("2007-08", "AAA", "x"), ("2012-13", "AAA", "x")
        values = {a: dict(winpct=(50.0, 82), to_g=(4.0, 30)), b: dict(winpct=(50.0, 82), to_g=(6.0, 90))}
        self.assertEqual(MD.career([(a, values[a]), (b, values[b])], values)["to_g"], (5.5, 120, 2))

    def test_runs_answered(self):
        rows = dict(games=[dict(gid="1", team="AAA", type="RS", coach="x", stints_ok=False), dict(gid="2", team="AAA", type="RS", coach="x", stints_ok=False)], stints=[],
                    decisions=[dict(gid=g, team="AAA", kind="run_against", b=9, c=c) for g, c in (("1", None), ("1", None), ("2", True), ("2", False))])
        saved, HB.table = HB.table, lambda folders, name, season: rows[name]
        try:
            self.assertEqual(HB.season([], "2007-08"), {("AAA", "x"): {"run_answer": (50.0, 2)}})
        finally:
            HB.table = saved


class B282BoxOuts(unittest.TestCase):
    """The NBA kept no box outs in 2016-17: its table has 0 for all thirty teams, and the page ranked everyone at 0.00."""

    def table(self, off):
        import pandas as pd
        df = pd.DataFrame([dict(TEAM_ID=t, SCREEN_ASSISTS=800, SCREEN_AST_PTS=1800, DEFLECTIONS=1100, CHARGES_DRAWN=c, OFF_BOXOUTS=o, DEF_BOXOUTS=0,
                                CONTESTED_SHOTS=5000, LOOSE_BALLS_RECOVERED=500) for t, c, o in ((1610612737, 0, off), (1610612738, 40, 0))])
        saved = NT._read, NT.team_stats
        NT._read, NT.team_stats = lambda *a, **k: df, lambda season: {"ATL": dict(poss=8000), "BOS": dict(poss=8000)}
        try:
            return NT.hustle("2016-17")
        finally:
            NT._read, NT.team_stats = saved

    def test_nobody_has_one(self):
        got = self.table(0)
        self.assertEqual([(r["off_box100"], r["def_box100"]) for r in got.values()], [(None, None)] * 2)
        self.assertEqual([r["charges100"] for r in got.values()], [0.0, 0.5])       # one team at 0 is a real 0

    def test_somebody_has(self):
        self.assertEqual([r["off_box100"] for r in self.table(80).values()], [1.0, 0.0])

    def test_the_words(self):
        self.assertEqual((CF.BY_KEY["off_box"]["first"], "2017-18 on" in CF.BY_KEY["off_box"]["source"]), ("2017-18", True))


class B283Overplay(unittest.TestCase):
    def test_by_the_teams_games(self):
        # made up: two men 4 and 6 minutes over a flat 20-minute line, in 40 and 30 of the team's 50 games
        rows = [dict(id=1, mpg=24.0, gp=40), dict(id=2, mpg=26.0, gp=30), dict(id=3, mpg=10.0, gp=50), dict(id=4, mpg=40.0, gp=20)]
        self.assertEqual(MD.overplay(rows, {1: 0.0, 2: 1.0, 3: -2.0}, lambda b: 20.0 if b is not None else None, 50), round((4 * 40 + 6 * 30) / 50, 2))
        self.assertIsNone(MD.overplay(rows, {}, lambda b: None, 0))
        self.assertIsNone(MD.overplay([], {1: 0.0}, lambda b: 20.0, 2))       # two games: nobody has a row, not a zero

    def test_the_build_gives_it_the_teams_games(self):
        with open(os.path.join(HERE, "coaching", "build.py")) as fh:
            self.assertIn('MD.overplay(rot_rs[key]["rows"], impact, fair, rot_rs[key]["games"])', fh.read())


class B285Staff(unittest.TestCase):
    """The NBA's 2019-20 table has Darko Rajakovic on Memphis's staff a year early; Basketball-Reference has him in Phoenix."""

    def test_a_row_only_the_nba_has(self):
        # made up, but for the shape of the one real case
        ast = lambda season, team: dict(season=season, franchise=team, lg="NBA", role="Assistant Coach")  # noqa: E731
        coaches = {"d": dict(name="D", hc=[], ast=[ast("2017-18", "OKC"), ast("2018-19", "OKC"), ast("2019-20", "PHX"), ast("2020-21", "MEM")]),
                   "h": dict(name="H", hc=[dict(season="2019-20", franchise="ORL", lg="NBA")], ast=[]),
                   "n": dict(name="N", hc=[], ast=[ast("2018-19", "MEM")])}
        nba = lambda i, *more: dict(id=i, name=str(i), role="Assistant Coach", src=["nba", *more])  # noqa: E731
        staff = {"2019-20": {"MEM": [nba("d"), nba("h"), nba("n"), nba(None)], "ORL": [nba("h")]}, "2020-21": {"MEM": [dict(nba("d"), src=["br", "nba"])]}}
        got = RG.drop_elsewhere(staff, coaches)
        self.assertEqual({s: {t: [r["id"] for r in rows] for t, rows in v.items()} for s, v in got.items()},
                         {"2019-20": {"MEM": ["n", None], "ORL": ["h"]}, "2020-21": {"MEM": ["d"]}})

    def test_his_mentor(self):
        with open(os.path.join(BCS, "data", "coaches.json")) as fh:
            d = json.load(fh)
        coaches = {c["id"]: c for c in d["coaches"]} if isinstance(d["coaches"], list) else d["coaches"]
        me = next(k for k, c in coaches.items() if c["name"].startswith("Darko Raj"))
        got = MD.suggest_mentors(coaches, d["tenures"], RG.drop_elsewhere(d["staff"], coaches))[me]
        self.assertEqual((coaches[got["mentor"]]["name"], got["seasons"]), ("Billy Donovan", 4))


class B286TimeoutsLeft(unittest.TestCase):
    """Six full timeouts before 2017-18, seven since; the 20-second ones of the old rule are not in the count."""

    def test_a_coach_who_used_them_all_has_none_left(self):
        for year, allowed in ((2005, 6), (2016, 6), (2017, 7), (2025, 7)):
            g = GF.game(espn("280118021"))
            g["team"]["PHX"].update(pts=100, opp_pts=98)
            g["garbage_from"] = None
            full = next(t for t in g["timeouts"] if t["team"] == "PHX")
            g["timeouts"] = [dict(full, kind="full")] * allowed + [dict(full, kind="short")]
            self.assertEqual(cts.game_management([g], "PHX", None, year)["unused_close"], 0, year)
            g["timeouts"] = g["timeouts"][2:]
            self.assertEqual(cts.game_management([g], "PHX", None, year)["unused_close"], 2, year)

    def test_the_words(self):
        self.assertIn("7 allowed from 2017-18, 6 before", CF.BY_KEY["unused"]["formula"])


class B288AgingWeight(unittest.TestCase):
    """Before 2002-03 the minutes are the team's whole season: a man with a tenth of its games has a tenth of the sample."""

    def test_share(self):
        now = {i: dict(min=2000, bpm_pct=60.0 + i, pos="G", age=25.0, whole_age=25) for i in range(3)}
        prev = {i: dict(min=2000, bpm_pct=50.0, pos="G") for i in range(3)}
        saved, MD.AGING = MD.AGING, MD.AGING or {}
        exp, MD.aging_expected = MD.aging_expected, lambda age: 1.0
        try:
            whole, part = (MD.development("1998-99", {i: 2000 for i in range(3)}, now, prev, s) for s in (1.0, 0.1))
        finally:
            MD.AGING, MD.aging_expected = saved, exp
        self.assertEqual((whole["aging"], whole["aging_w"]), (10.0, 6000))
        self.assertEqual((part["aging"], round(part["aging_w"], 6), part["players"]), (10.0, 600, whole["players"]))


class B284WithWithout(unittest.TestCase):
    """NBA Savant's With/Without files are built from the same games as the stints table: rebuilt apart from it, 13 past
    seasons held men who are not on that team's floor (John Wall in Sacramento's 2012-13) or seasons under a stand-in id."""

    def test_every_man_in_a_past_file_is_on_that_teams_floor(self):
        stray, files = [], 0
        for f in sorted(glob.glob(os.path.join(BCS, "data", "stints", "*.json.gz"))):
            season = os.path.basename(f)[:7]
            if season > S:                      # the season in progress: the two files go up at different hours
                continue
            with gzip.open(f, "rt") as fh:
                d = json.load(fh)
            i = {c: k for k, c in enumerate(d["columns"])}
            floor = defaultdict(set)
            for r in d["rows"]:
                floor[r[i["home"]]].update(map(str, r[i["home5"]]))
                floor[r[i["away"]]].update(map(str, r[i["away5"]]))
            for team, men in floor.items():
                p = os.path.join(BCS, "ww", f"{team}-{season}.json.gz")
                if not os.path.exists(p):
                    continue
                files += 1
                with gzip.open(p, "rt") as fh:
                    stray += [f"{season} {team} {name}" for pid, name in json.load(fh)["players"] if str(pid) not in men]
        self.assertGreaterEqual(files, 718)
        self.assertEqual(stray, [])


if __name__ == "__main__":
    unittest.main()
