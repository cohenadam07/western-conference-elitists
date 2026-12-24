"""The coaching pages follow CBB Savant's own rules (B350, Dec 2026): D1 games only where a stat says so (B311),
conference records from ESPN's standings (B319), LIU's two ESPN ids (B331) and the finals ESPN's day list leaves out
(B332). Made-up games run through the real functions; each case that is a real game says so."""
import gzip
import importlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]
import cts as CT  # noqa: E402
import espn_cbb as E  # noqa: E402
import games as GM  # noqa: E402
import test_b420 as B420  # noqa: E402
import tourney as TY  # noqa: E402

BOX = dict(pts=70.0, fgm=25.0, fga=60.0, fg3m=5.0, fg3a=15.0, ftm=15.0, fta=20.0, oreb=10.0, dreb=25.0, ast=12.0, tov=10.0, stl=5.0, blk=2.0, pf=15.0)


def game(gid, date, home, away, hs, as_, poss=(), non_d1=(), conf=0, stype=2, note="", neutral=False, pbp_ok=True, no_box=None):
    side = lambda t, a, b: dict(pts=a, opp_pts=b, poss=70.0, opp_poss=70.0, poss_g=70.0, box=dict.fromkeys(BOX, 0.0) if t == no_box else dict(BOX), pbp={})  # noqa: E731
    return dict(gid=gid, date=date, home=home, away=away, hs=hs, as_=as_, neutral=neutral, conf=conf, stype=stype, note=note, line=None, non_d1=list(non_d1), ot=0,
                pbp_ok=pbp_ok, media=[1], to=[], ch=[], poss=list(poss), team={home: side(home, hs, as_), away: side(away, as_, hs)},
                players=[[f"{t}-star", t, 2000, 33.0, 1] for t in (home, away) if t != no_box])


def trip(kind, pts, ato=0, caller=0, clutch=0):
    return [1, 1, 600, 585, kind, ato, caller, pts, 0, clutch, 0, 590, "fga"]


def season(G, rosters=None, **more):
    who = {g["gid"]: {g["home"]: "coach-" + g["home"], g["away"]: "coach-" + g["away"]} for g in G}
    nets = {t: dict(net=0.0, adjo=100.0, adjd=100.0, tempo=70.0) for g in G for t in (g["home"], g["away"]) if t not in g["non_d1"]}
    C = dict(games=G, who=who, nets=nets, margin=(11.0, 3.0, 0.95), spread_slope=0.15, expect={}, rosters=rosters or {}, lines={}, by_date={}, spend={}, res_b=None, **{"conf": {}, **more})
    return CT.season("2017-18", C)[0]


class D1Games(unittest.TestCase):
    """B311: ten trips of each kind worth 1 against a D1 team, five worth 2 against one that is not."""

    def test_the_shared_stats_leave_out_the_non_d1_game(self):
        def trips(n, pts):
            return [trip(k, pts) for k in ("steal", "dreb", "made") for _ in range(n)] + [trip("other", pts, 2, 1, 1) for _ in range(n)] + [[0] + trip("other", 0, clutch=1)[1:]]
        v = season([game("1", "2017-11-20", "A", "B", 70, 60, trips(10, 1)), game("2", "2017-11-10", "A", "X", 90, 40, trips(5, 2), non_d1=["X"])])[("A", "coach-A")]["values"]
        self.assertEqual({k: v[k] for k in ("ppp_stl", "ppp_dreb", "ppp_made", "ato")}, {k: [1.0, 10] for k in ("ppp_stl", "ppp_dreb", "ppp_made", "ato")})
        self.assertEqual(v["clutch_net"], [100.0, 11])
        self.assertEqual(v["ato_vs"], [0.0, 10])
        self.assertEqual(v["winpct"], [100.0, 2])                                         # the record keeps every game


class ConferenceRecord(unittest.TestCase):
    """B319: A and B share a conference: two league games, a November meeting and the conference tournament."""
    REC = {"A": [1, 1], "B": [1, 1], "Z": [0, 0]}

    def games(self):
        return [game("1", "2017-11-20", "A", "B", 70, 60, conf=1, neutral=True, note="MAUI INVITATIONAL"), game("2", "2018-01-10", "A", "B", 70, 60, conf=1),
                game("3", "2018-02-10", "B", "A", 70, 60, conf=1), game("4", "2018-03-08", "A", "B", 70, 60, conf=1, neutral=True, note="BIG EAST TOURNAMENT - FINAL"),
                game("5", "2017-12-10", "A", "Z", 70, 60)]

    def run_(self, rec, G=None):
        import confrec as CR
        G = G or self.games()
        with mock.patch.object(CR, "records", lambda s, log=print: rec):
            got = GM.conference("2017-18", G, log=lambda m: None)
        return G, got

    def test_the_tournament_and_the_november_meeting_are_not_in_it(self):
        G, rec = self.run_(self.REC)
        self.assertEqual([g["conf"] for g in G], [0, 1, 1, 2, 0])
        a = season(G, conf=rec)[("A", "coach-A")]
        self.assertEqual((a["w"], a["l"], a["cw"], a["cl"]), (4, 1, 1, 1))                 # 3-1 in conference before
        self.assertEqual([x[4] for x in a["games"]], [0, 1, 1, 1, 0])                       # the tournament stays in the conference split
        self.assertEqual((a["splits"]["conf:conf"]["g"], a["splits"]["conf:nonconf"]["g"]), (3, 2))

    def test_half_a_season_counts_his_own_and_no_standings_is_blank(self):
        G, rec = self.run_(self.REC)
        who = {g["gid"]: {g["home"]: "x", g["away"]: "x"} for g in G}
        who["2"]["A"] = "first"
        nets = {t: dict(net=0.0, tempo=70.0) for t in "ABZ"}
        C = dict(games=G, who=who, nets=nets, margin=(11.0, 3.0, 0.95), spread_slope=0.15, expect={}, rosters={}, lines={}, by_date={}, spend={}, res_b=None, conf=rec)
        out = CT.season("2017-18", C)[0]
        self.assertEqual([(out[("A", c)]["cw"], out[("A", c)]["cl"]) for c in ("first", "x")], [(1, 0), (0, 1)])
        self.assertEqual((season(self.games(), conf={})[("A", "coach-A")]["cw"]), None)

    def test_a_team_the_standings_leave_out_has_no_record_never_0_0(self):
        """UC San Diego: listed 0-0 over 18 league games in 2021-22, not listed at all in 2020-21. Made-up games."""
        league = [game(f"u{i}", f"2018-01-{11 + i}", "U", "AB"[i % 2], 60, 70, conf=1) for i in range(6)]
        for name, rec in (("0-0", {**self.REC, "U": [0, 0]}), ("not listed", self.REC)):
            with self.subTest(name):
                G, got = self.run_(rec, self.games() + league)
                self.assertNotIn("U", got)
                self.assertEqual([g["conf"] for g in G[-6:]], [1] * 6)                      # its league games stay league games
                out = season(G, conf=got)
                u, a = out[("U", "coach-U")], out[("A", "coach-A")]
                self.assertEqual((u["g"], u["w"], u["l"], u["cw"], u["cl"]), (6, 0, 6, None, None))
                self.assertEqual(u["splits"]["conf:conf"]["g"], 6)
                self.assertEqual((a["cw"], a["cl"]), (1, 1))                                # nobody else's record moves

    def test_a_left_out_team_with_a_proven_count_shows_it_as_counted(self):
        league = [game(f"u{i}", f"2018-01-{11 + i}", "U", "AB"[i % 2], 70 if i < 2 else 60, 65, conf=1) for i in range(6)]
        with mock.patch.object(GM, "COUNTED", {"2017-18": {"U": [2, 4], "A": [9, 9]}}):      # A is in the standings: never counted
            G, got = self.run_({**self.REC, "U": [0, 0]}, self.games() + league)
            out = season(G, conf=got)
            u, a = out[("U", "coach-U")], out[("A", "coach-A")]
            self.assertEqual((u["cw"], u["cl"], u["conf_src"]), (2, 4, "games"))
            self.assertEqual((a["cw"], a["cl"], "conf_src" in a), (1, 1, False))
            with self.assertRaises(SystemExit):                                              # a league game short of the school's record
                self.run_({**self.REC, "U": [0, 0]}, self.games() + league[:-1] + [game("u5", "2018-01-16", "U", "B", 60, 65)] + [game("u6", "2018-01-20", "U", "A", 90, 65, conf=1)])
        G, got = self.run_({**self.REC, "U": [0, 0]}, self.games() + league)
        self.assertNotIn("U", got)                                                           # not proven: no record

    def test_only_uc_san_diegos_second_season_is_proven(self):
        self.assertEqual(GM.COUNTED, {"2021-22": {"28": [7, 11]}})

    def test_a_team_yet_to_play_a_league_game_is_0_0(self):
        G, got = self.run_(self.REC)
        self.assertEqual((got["Z"], season(G, conf=got)[("Z", "coach-Z")]["cw"]), ([0, 0], 0))

    def test_it_stops_when_the_standings_say_something_else(self):
        with self.assertRaises(SystemExit):
            self.run_({"A": [9, 9], "B": [9, 9], "Z": [0, 0]})


class NoBox(unittest.TestCase):
    """B331: LIU at Fordham's kind of game: a D1 game now, with no box and no player lines for LIU (112358)."""

    def test_the_missing_box_is_in_no_rate_and_nobody_is_called_out(self):
        G = [game("1", "2017-11-20", "A", "B", 70, 60), game("2", "2017-11-24", "A", "112358", 70, 60, pbp_ok=False, no_box="112358")]
        star = lambda t: [dict(eid=f"{t}-man", role=0.9, rate=5.0, src="returning", cls="Sr")]  # noqa: E731
        out = season(G, rosters={"112358": star("112358")})
        a, liu = out[("A", "coach-A")], out[("112358", "coach-112358")]
        self.assertEqual([x[9] for x in a["games"]], [70.0, 69.5])                            # 34.8 possessions with the empty box in it
        self.assertEqual((a["values"]["drb_pct"], a["values"]["o_efg"]), ([71.4286, 1], [45.8333, 1]))      # 25 of 35, one game; 83.3 before
        self.assertEqual((liu["g"], liu["l"], liu["games"][0][9], liu["games"][0][16]), (1, 1, 69.5, 0.0))
        self.assertNotIn("drb_pct", liu["values"])


class MissedFinals(unittest.TestCase):
    """B332: March 14, 2017's ten finals, by their real ids, reach the season's games; a short season stops."""

    def run_(self, have):
        class Pool:                                                                       # the season's games one at a time, in this process
            def __init__(self, n): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def map(self, f, xs, chunksize=1): return [(dict(game(e["id"], e["date"], "A", "B", 70, 60, stype=3)), None) for _, e in xs]
        row = lambda i, t, day="2017-03-16": dict(id=str(i), date=day, status=E.FINAL, tourn=t, teams=[], stype=3)   # noqa: E731
        ids = E.MISSED["2016-17"]["2017-03-14"]

        def add(s, seen, log, ask=True):
            self.assertFalse(ask)                                                          # a build asks ESPN for nothing
            seen["2017-03-14"] = [row(g, 22 if n < 2 else 21, "2017-03-14") for n, g in enumerate(ids[:have])]
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "2016-17"))
            with open(os.path.join(d, "2016-17", "days.json"), "w") as fh:
                json.dump({"2017-03-16": [row(i, 22) for i in range(65)] + [row(100 + i, 21) for i in range(23)]}, fh)
            with mock.patch.object(E, "ROOT", d), mock.patch.object(GM, "OUT", d), mock.patch.object(E, "raw_path", lambda s, g: d), \
                    mock.patch.object(E, "add_missed", add), mock.patch.object(GM.cf, "ProcessPoolExecutor", Pool), mock.patch.object(GM, "census", lambda s, r: dict.fromkeys(("pbp_ok", "lineup_ok", "team_minutes_ok", "team_to"))):
                GM.run("2016-17", log=lambda m: None)
                return [g["gid"] for g in GM.load("2016-17")]

    def test_the_ten_are_in_the_season(self):
        self.assertTrue(set(E.MISSED["2016-17"]["2017-03-14"]) <= set(self.run_(10)))

    def test_a_season_short_of_its_tournaments_stops(self):
        with self.assertRaises(SystemExit):
            self.run_(1)


class BothTeamsBox(unittest.TestCase):
    """B419: a box that lists both teams' men under each team, through this page's own reader. The game is test_b420.py's
    made-up one (80-60, five men a side, 60 and 50 shots, no play-by-play)."""

    def test_no_overtimes_and_one_teams_possessions(self):
        summary = B420.game(B420.HOME + B420.AWAY, B420.HOME + B420.AWAY)
        with mock.patch.object(GM.N, "load_game", lambda s, ev: B420.read(summary, B420.ROSTER)):
            g = GM.parse("2019-20", None)[0]
        self.assertEqual((g["ot"], g["pbp_ok"]), (0, False))                                # eight overtimes before
        self.assertEqual({t: sorted(p[0] for p in g["players"] if p[1] == t) for t in ("H", "A")}, {"H": B420.HOME, "A": B420.AWAY})
        self.assertEqual({t: x["box"]["pts"] for t, x in g["team"].items()}, {"H": 80, "A": 60})
        self.assertEqual(CT.game_poss(g, "H"), 55.0)                                        # (60 + 50) / 2; 110 before


class Tournaments(unittest.TestCase):
    """tourney.py reads CBB Savant's own season tables: LIU's First Four of 2018 (B331) and the NIT games of March 14, 2017
    (B332). The two games and their scores are real; the tables hold nothing else."""

    def table(self, home, rows, teams):
        d = os.path.join(home, "rebuilt", "2017-18")
        os.makedirs(d)
        pd.DataFrame(rows, columns=["gid", "date", "home", "away", "hs", "as_", "stype", "note", "confgame"]).to_pickle(os.path.join(d, "games.pkl"))
        with open(os.path.join(d, "ids.json"), "w") as fh:
            json.dump(dict(teams={t: dict(name=n, conf="19") for t, n in teams.items()}), fh)

    def test_liu_is_one_school_in_the_bracket(self):
        raw = dict(header=dict(competitions=[dict(competitors=[
            dict(id=i, rank=16, team=dict(id=i, displayName=n)) for i, n in (("2515", "Radford Highlanders"), ("6446", "LIU Brooklyn Liu Brooklyn"))])]))
        link = lambda n, s: (n, n, 16, s)  # noqa: E731
        bracket = [dict(round="FF", region="East", ctx="", a=link("Radford Highlanders", 71), b=link("LIU Brooklyn", 61))]
        with tempfile.TemporaryDirectory() as d:
            self.table(d, [["401025856", "2018-03-13", "2515", "112358", 71, 61, 3, "MEN'S BASKETBALL CHAMPIONSHIP - EAST REGION - FIRST FOUR", False]],
                       {"2515": "Radford Highlanders", "112358": "Long Island University Sharks"})
            os.makedirs(os.path.join(d, "2017-18", "raw"))
            with gzip.open(os.path.join(d, "2017-18", "raw", "401025856.json.gz"), "wt") as fh:
                json.dump(raw, fh)
            with mock.patch.object(TY, "REBUILT", os.path.join(d, "rebuilt")), mock.patch.object(TY, "RAW", d), mock.patch.object(TY, "bracket", lambda y: (bracket, "")):
                got = TY.season_table(2018)[0]["teams"]
        self.assertEqual({t: (v["seed"], v["result"], v["games"]) for t, v in got.items()},
                         {"2515": (16, "FF", ["401025856"]), "112358": (16, "FF", ["401025856"])})

    def test_it_reads_the_tables_the_build_was_given(self):
        with mock.patch.dict(os.environ, {"COLLEGE_HOME": "/given"}):
            self.assertEqual(importlib.reload(TY).REBUILT, os.path.join("/given", "rebuilt"))
        importlib.reload(TY)


if __name__ == "__main__":
    unittest.main(verbosity=1)
