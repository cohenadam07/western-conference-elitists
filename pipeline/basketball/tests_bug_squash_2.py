"""Checks for the Dec 8 2026 bug squash, wave 2 (B12, B13, B14, B15, B17, B26, B48 and the games with no ESPN
id). Offline: eleven cached ESPN games (coaching/fixtures/espn, ESPN's feed as normalized) and made-up rows.
Each check fails on the bug it is named for.

    python3 pipeline/basketball/tests_bug_squash_2.py
"""
import gzip
import hashlib
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))
FIX = os.path.join(HERE, "coaching", "fixtures", "espn")


def espn(gid):
    return json.load(gzip.open(os.path.join(FIX, f"{gid}.json.gz"), "rt"))


def game(gid, **extra):
    import gamefile as GF
    g = GF.game(espn(gid))
    g.update(extra)
    return g


def stint_points(g):
    """Each side's points over every stint row the game writes (rows: period, start, end, home5, away5,
    poss_h, poss_a, pts_h, pts_a, ...)."""
    return {g["home"]: sum(r[7] for r in g["stints"]), g["away"]: sum(r[8] for r in g["stints"])}


def short_lineups(g):
    return sum(1 for r in g["stints"] if r[1] - r[2] > 0 and (len(r[3]) != 5 or len(r[4]) != 5))


class B12(unittest.TestCase):
    """Zero-second stints hold points (a free throw before a dead-ball change): they are written."""

    def test_okc_opener_stints_add_up(self):
        g = game("401809243")     # HOU at OKC, Oct 21 2025: 125-124 (2OT); the stints had OKC 123
        self.assertEqual(stint_points(g), {"OKC": 125, "HOU": 124})

    def test_zero_second_stint_with_points_kept(self):
        g = game("401809243")
        zero = [r for r in g["stints"] if r[1] - r[2] <= 0]
        self.assertTrue(zero, "no zero-second stint written")
        self.assertTrue(all(any(x for x in r[5:]) for r in zero), "an empty zero-second stint was written")


class B13(unittest.TestCase):
    """Five a side in every stint with time on it."""

    def test_phantom_substitution(self):
        g = game("401909858")      # SAS at DAL, 2026-27: a substitution logged for a man already on (was 4 men)
        self.assertEqual(short_lineups(g), 0)

    def test_same_clock_correction_batch(self):
        g = game("401810517")      # MEM at HOU, 2025-26: a batch of corrections at one clock (was 4 men)
        self.assertEqual(short_lineups(g), 0)

    def test_man_missing_from_box_still_plays(self):
        g = game("401810372")      # CHI at DET, Jan 7 2026: Olbrich (5107156) is not in ESPN's box score
        self.assertNotIn("5107156", {p["eid"] for p in espn("401810372")["players"]})
        self.assertTrue(any("5107156" in r[3] + r[4] for r in g["stints"]))
        self.assertEqual(short_lineups(g), 0)
        self.assertEqual(stint_points(g)["CHI"], 93)    # the NBA's final; ESPN's box adds to 91 without him


class B17Threes(unittest.TestCase):
    """2021-22's feed has pointsAttempted 0 on every shot: threes from the text, the made value or x, y."""

    def test_threes_from_text(self):
        import espn_tables as T
        g = espn("401358773")      # BKN at MIL, 2021-22
        p = T.parse_game(g)
        fg3a = {t: sum(s.t[t]["fg3a"] for s in p["stints"]) for t in (g["home"], g["away"])}
        box = {t: sum(x["fg3a"] for x in g["players"] if x["team"] == t) for t in (g["home"], g["away"])}
        self.assertEqual(fg3a, box)
        self.assertEqual(fg3a, {"MIL": 45, "BKN": 32})

    def test_shot_value_corner_and_arc(self):
        import espn_tables as T
        base = {"text": "makes jumper", "scoring": False, "value": 0}
        self.assertEqual(T._shot_value({**base, "text": "Jones makes 24-foot three point jumper"}), 3)
        self.assertEqual(T._shot_value({**base, "scoring": True, "value": 3}), 3)


class B48TwiceLogged(unittest.TestCase):
    """A scoring play ESPN logged twice is counted once; free throws sharing a stale score are not dropped."""

    def test_min_den(self):
        g = game("401810087")      # DEN at MIN, Nov 15 2025: 112-123; the stints had 116 and 127
        self.assertEqual(stint_points(g), {"MIN": 112, "DEN": 123})
        self.assertTrue(g["stints_ok"])

    def test_free_throw_pair_at_one_score_kept(self):
        import espn_tables as T
        mk = lambda seq, text, tid: {"seq": seq, "period": 2, "clock": 30.0, "team": "PHI", "scoring": True, "tid": tid,
                                     "text": text, "score_home": 50, "score_away": 40, "ath": ["1"], "value": 1, "type": "", "pts_att": 1}
        # old feeds update the score after the pair, so "1 of 2" and "2 of 2" share it: both are real
        plays = [mk(1, "Iverson made Free Throw 1 of 2.", 97), mk(2, "Iverson made Free Throw 2 of 2.", 98)]
        self.assertEqual(len(T.chronological({"plays": plays})), 2)
        # the same numbered free throw, play type and clock twice is one free throw
        self.assertEqual(len(T.chronological({"plays": plays + [mk(3, "Iverson made Free Throw 1 of 2.", 97)]})), 2)


class B17Whole(unittest.TestCase):
    """A game whose play-by-play does not cover it keeps its result and loses its play-counted numbers;
    on/off adds up wherever stints_ok says so; points over the same games as possessions."""

    def logs(self, a, b):
        return [dict(gid="0022500900", date=a["date"], team="NOP", opp="OKC", home=True, wl="L", pts=109, pm=-17, type="RS"),
                dict(gid="0022500900", date=a["date"], team="OKC", opp="NOP", home=False, wl="W", pts=126, pm=17, type="RS"),
                dict(gid="0022500901", date=b["date"], team="MIN", opp="DEN", home=True, wl="L", pts=112, pm=-11, type="RS"),
                dict(gid="0022500901", date=b["date"], team="DEN", opp="MIN", home=False, wl="W", pts=123, pm=11, type="RS")]

    def rows(self):
        import context as CX
        a = game("401810102", stype=2, nba_gid="0022500900")    # OKC at NOP, Nov 17 2025: ESPN's plays stop at OKC 120 of 126
        b = game("401810087", stype=2, nba_gid="0022500901")
        self.assertFalse(a["pbp_ok"])
        self.assertTrue(b["pbp_ok"])
        rows = CX.build("2025-26", sorted(self.logs(a, b), key=lambda r: r["date"]), {"games": [a, b]}, lambda r: "c", {}, {})
        return {r["team"]: r for r in rows}

    def test_incomplete_game_nulls_play_counts(self):
        r = self.rows()
        for t in ("NOP", "OKC"):
            self.assertIs(r[t]["pbp_ok"], False)
            self.assertIs(r[t]["stints_ok"], False)
            for k in ("poss", "opp_poss", "pace", "ortg", "drtg", "efg", "tov_pct", "luck"):
                self.assertIsNone(r[t].get(k), f"{t} {k}")
        self.assertEqual((r["OKC"]["pts"], r["OKC"]["w"]), (126, 1))     # the result stays
        self.assertEqual(r["OKC"]["missing"], [])                         # and availability

    def test_whole_game_keeps_them(self):
        r = self.rows()
        self.assertIs(r["DEN"]["stints_ok"], True)
        self.assertGreater(r["DEN"]["poss"], 90)
        self.assertEqual(r["DEN"]["ortg"], round(100.0 * 123 / r["DEN"]["poss"], 1))   # the final score, not ESPN's running one

    def test_net_over_games_with_possessions(self):
        import cts as C
        rs = [dict(type="RS", w=1, pts=110, opp_pts=100, poss=100, opp_poss=100, margin=10, home=True, date="2025-11-01", opp="X", pace=100.0),
              dict(type="RS", w=1, pts=120, opp_pts=90, poss=None, opp_poss=None, margin=30, home=True, date="2025-11-02", opp="Y", pace=None)]
        out = C.results(rs)
        self.assertEqual(out["net"], 10.0)        # was (230 - 190) / 100 = 40
        self.assertEqual(out["ortg"], 110.0)
        self.assertEqual(out["margin"], 20.0)     # the margin is over every game

    def test_empty_game_is_null_not_zero(self):
        import context as CX
        a = game("401810087", stype=2, nba_gid="0022500901")
        for t in a["team"].values():
            t["poss"] = t["opp_poss"] = 0
        logs = self.logs(a, a)[2:]
        rows = CX.build("2025-26", logs, {"games": [a]}, lambda r: "c", {}, {})
        self.assertTrue(all(r["poss"] is None and r["pace"] is None for r in rows))

    def test_two_espn_games_for_one_nba_game(self):
        import context as CX
        full = {"gid": "230104006", "nba_gid": "0020200470", "stints": [[1]] * 30}
        empty = {"gid": "400222658", "nba_gid": "0020200470", "stints": []}
        self.assertEqual(CX.index_by_nba([full, empty])["0020200470"]["gid"], "230104006")
        self.assertEqual(CX.index_by_nba([empty, full])["0020200470"]["gid"], "230104006")


class B17Parser(unittest.TestCase):
    """A season file made by other parsing code is read again, whatever its game count."""

    def test_stale(self):
        import process as P
        self.assertTrue(P.stale({"n_games": 1230, "parser": "0123456789ab"}, 1230))
        self.assertFalse(P.stale({"n_games": 1230, "parser": P.parser_version()}, 1230))
        self.assertTrue(P.stale({"n_games": 1229, "parser": P.parser_version()}, 1230))

    def test_fingerprint_covers_the_shared_parser(self):
        import process as P
        h = hashlib.sha1()
        for f in ("coaching/gamefile.py", "espn_tables.py", "ext_pbp.py"):
            h.update(open(os.path.join(HERE, f), "rb").read())
        self.assertEqual(P.parser_version(), h.hexdigest()[:12])


class B14(unittest.TestCase):
    """Challenges: the team from the bracket, every result line, calls with no result kept, rate over results."""

    def ch(self, gid):
        return [(c["team"], c["per"], c["clock"], c["result"], c["timeout_lost"]) for c in game(gid)["challenges"]]

    def test_results(self):
        self.assertEqual(self.ch("401909846"), [("TOR", 1, 3.7, "overturned", False), ("WAS", 2, 416.0, "stands", True), ("TOR", 2, 53.5, "stands", True)])
        self.assertEqual(self.ch("401909866"), [("DET", 1, 31.2, "overturned", False), ("DET", 2, 145.0, "overturned", False)])
        self.assertEqual(self.ch("401810028"), [("BKN", 3, 614.0, "stands", True)])
        self.assertEqual(self.ch("401909282"), [("MIA", 2, 74.0, "supported", True), ("IND", 4, 206.0, "overturned", False)])

    def test_success_rate_over_known_results(self):
        import cts as C
        g = game("401909846")
        g["challenges"].append(dict(team="TOR", per=3, clock=100.0, result=None, timeout_lost=None, text="call, no result logged"))
        gm = C.game_management([g], "TOR", {}, 2026)
        self.assertEqual(gm["challenges"]["n"], 3)
        self.assertEqual(gm["ch_success"], 0.5)   # 1 overturned of 2 with a result (was 1 of 3)


class B15(unittest.TestCase):
    """Every man who played is in the rotation table, not only the coach's Rotation Map regulars."""

    def test_everyone_who_played(self):
        import rotation as RT
        g = game("401809243", stype=2)
        out = RT.build("2025-26", [g], lambda gg, t: "dagnami01" if t == "OKC" else None)
        row = out[("OKC", "dagnami01")]["game_rows"][0]
        played = {pid for pid, p in g["players"].items() if p["team"] == g["team"]["OKC"]["espn"] and not p["dnp"] and p["sec"] > 0}
        self.assertEqual(len(played), 11)
        self.assertEqual(set(row["iv"]) | set(row.get("iv_other") or {}), played)   # one game: nobody has 100 minutes

    def test_man_missing_from_box_is_in_the_rotation(self):
        import rotation as RT
        g = game("401810372", stype=2)      # CHI at DET, Jan 7 2026: Olbrich (5107156) played, ESPN's box leaves him out
        p = g["players"].get("5107156")
        self.assertIsNotNone(p)
        self.assertEqual(p["team"], "CHI")
        self.assertGreater(p["sec"], 600)
        out = RT.build("2025-26", [g], lambda gg, t: "donovbi01" if t == "CHI" else None)
        row = out[("CHI", "donovbi01")]["game_rows"][0]
        on = sum(b - a for ivs in list(row["iv"].values()) + list((row.get("iv_other") or {}).values()) for a, b in ivs)
        self.assertAlmostEqual(on, 5 * 2880, delta=60)        # five men for the whole game

    def test_bench_technical_is_not_a_quarter_on_the_floor(self):
        g = game("401810900")      # POR, Mar 23 2026: Robert Williams III (4066211) drew a technical from the bench in the 4th
        self.assertFalse(any("4066211" in r[3] + r[4] for r in g["stints"] if r[1] - r[2] > 0))
        self.assertEqual(g["players"]["4066211"]["sec"], 0)
        self.assertAlmostEqual(g["players"]["5217746"]["sec"] / 60, 9.0, delta=1.0)    # Yang Hansen: 9 box minutes
        por = sum(p["sec"] for p in g["players"].values() if p["team"] == "POR")
        self.assertAlmostEqual(por, 5 * 2880, delta=1)

    def test_table_rows_null_off_script(self):
        import build as B
        rot = {("OKC", "c"): {"game_rows": [{"gid": "1", "date": "2025-10-21", "iv": {"7": [[0, 600]]}, "pc": {"7": [1, 2, 3, 4, 5]},
                                              "iv_other": {"9": [[600, 700]]}}]}}
        with tempfile.TemporaryDirectory() as d:
            B.write_rotation_table(d, "2025-26", rot, {}, {"7": "A", "9": "B"})
            t = json.load(gzip.open(os.path.join(d, "data", "rotation", "2025-26.json.gz"), "rt"))
        by = {r[5]: r for r in t["rows"]}
        self.assertEqual(by["7"][8:], [1, 2, 3, 4, 5])
        self.assertEqual(by["9"][7], [[600, 700]])
        self.assertEqual(by["9"][8:], [None] * 5)


class B26(unittest.TestCase):
    """A play-in game after a coach's last regular-season game keeps him (Kerr, GSW, Apr 15 2026)."""

    TS = [{"coach": "kerrst01", "first": "2025-10-21", "last": "2026-04-12"}]

    def test_play_in(self):
        import build as B
        self.assertIsNone(B.coach_on(self.TS, "2026-04-15"))
        self.assertEqual(B.coach_on(self.TS, "2026-04-15", latest=True), "kerrst01")
        self.assertIsNone(B.coach_on(self.TS, "2025-10-01", latest=True))      # nobody before his first game


class NoGid(unittest.TestCase):
    """Every game played from 2002-03 has an ESPN id: a finished season stops, the season in progress warns."""

    ROWS = [dict(date="2026-05-04", team="CLE", opp="DET", nba_gid="0042500211", gid=None), dict(date="2026-05-04", team="DET", opp="CLE", nba_gid="0042500211", gid="")]

    def test_finished_season_stops(self):
        import build as B
        with self.assertRaises(SystemExit) as e:
            B.check_gids("2025-26", 2025, self.ROWS, finished=True, log=lambda m: None)
        self.assertIn("espn_games.py fetch 2025-26", str(e.exception))

    def test_season_in_progress_warns(self):
        import build as B
        said = []
        B.check_gids("2026-27", 2026, self.ROWS, finished=False, log=said.append)
        self.assertTrue(said and said[0].startswith("::warning::"))

    def test_before_espn_nothing(self):
        import build as B
        B.check_gids("2001-02", 2001, self.ROWS, finished=True, log=lambda m: None)

    def test_cancelled_game_dropped(self):
        import registry as R
        rows = [dict(gid="0021201214", team="BOS", pts=0, pm=0), dict(gid="0021201214", team="IND", pts=0, pm=0), dict(gid="0021201213", team="NYK", pts=90, pm=0)]
        self.assertEqual([r["gid"] for r in R.played(rows)], ["0021201213"])

    def test_failed_fetch_is_named(self):
        import espn_games as E
        saved = (E.CACHE_ROOT, E.season_events, E.S._get)
        said = []
        with tempfile.TemporaryDirectory() as d:
            try:
                E.CACHE_ROOT = d
                E.season_events = lambda season, log=print: [("401869402", "2026-05-04", "STATUS_FINAL", 3)]
                def boom(url):
                    raise TimeoutError("read timed out")
                E.S._get = boom
                E.fetch("2025-26", workers=1, log=said.append)
            finally:
                E.CACHE_ROOT, E.season_events, E.S._get = saved
        self.assertTrue(any(m.startswith("::warning::") and "401869402" in m for m in said), said)


class B48Gate(unittest.TestCase):
    """The refresh's check of the published stints against the games table's final scores."""

    def write(self, d, stints, games, ok=True):
        st = dict(columns=["gid", "home", "away", "seconds", "home5", "away5", "pts_home", "pts_away"], rows=stints)
        gcols = ["gid", "team", "pts"] + (["stints_ok"] if ok else [])
        gm = dict(columns=gcols, rows=[r if ok else r[:3] for r in games])
        for name, doc in (("s", st), ("g", gm)):
            with gzip.open(os.path.join(d, f"{name}.json.gz"), "wt") as fh:
                json.dump(doc, fh)
        return os.path.join(d, "s.json.gz"), os.path.join(d, "g.json.gz")

    FIVE = ["1", "2", "3", "4", "5"]
    STINTS = [["9", "MIN", "DEN", 1440.0, FIVE, FIVE, 60, 61], ["9", "MIN", "DEN", 0.0, FIVE, FIVE, 1, 0], ["9", "MIN", "DEN", 1440.0, FIVE, FIVE, 51, 62]]

    def test_clean(self):
        import refresh_live as RL
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(RL.stints_check(*self.write(d, self.STINTS, [["9", "MIN", 112, True], ["9", "DEN", 123, True]])), [])

    def test_dropped_zero_second_stint(self):
        import refresh_live as RL
        with tempfile.TemporaryDirectory() as d:
            out = RL.stints_check(*self.write(d, [self.STINTS[0], self.STINTS[2]], [["9", "MIN", 112, True], ["9", "DEN", 123, True]]))
        self.assertEqual(out, ["game 9 MIN: stints 111 points, final 112"])

    def test_four_men(self):
        import refresh_live as RL
        bad = [r[:] for r in self.STINTS]
        bad[2][4] = ["1", "2", "3", None, "5"]
        with tempfile.TemporaryDirectory() as d:
            out = RL.stints_check(*self.write(d, bad, [["9", "MIN", 112, True], ["9", "DEN", 123, True]]))
        self.assertEqual(out, ["game 9: 1 stint(s) without five named men a side"])

    def test_labelled_game_not_held(self):
        import refresh_live as RL
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(RL.stints_check(*self.write(d, [self.STINTS[0]], [["9", "MIN", 112, False], ["9", "DEN", 123, False]])), [])

    def test_old_table_not_checked(self):
        import refresh_live as RL
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(RL.stints_check(*self.write(d, [self.STINTS[0]], [["9", "MIN", 112, True], ["9", "DEN", 123, True]], ok=False)), [])


if __name__ == "__main__":
    unittest.main(verbosity=1)
