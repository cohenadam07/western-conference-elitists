"""test_b224_b228.py — the CBB Savant bugs of Dec 22 2026 (B224 to B228), each on the real case that showed it.

    python3 -W ignore pipeline/college/test_b224_b228.py

No network and no season tables: the three players' games below are the published game logs and possession logs
(public/cbb t/ and pos/) of that day, written out, so a later refresh cannot move them.
"""
import collections
import contextlib
import io
import math
import os
import sys
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import aggregate as A  # noqa: E402

# minutes, overtimes, his offensive possessions outside and inside garbage time, the team's possessions and how many
# were garbage time, the team's FGA, FTA and turnovers, pbp_ok, lineup_ok: every D1 game
FOGLE = [[10,0,0,21,74,26,69,21,13,1,1],[7,0,0,13,74,17,70,13,6,1,1],[15,0,7,22,81,32,72,20,9,1,1],[1,0,2,0,78,4,72,26,11,1,1],[6,0,0,10,70,18,64,15,12,1,1],[8,0,0,15,81,29,74,15,11,1,1],[3,0,0,6,70,16,63,16,9,1,1],[18,0,8,29,79,30,70,18,12,1,1],[4,0,0,8,81,10,66,24,15,1,1],[16,0,9,21,73,22,67,19,9,1,1],[6,1,11,0,78,2,59,25,10,1,1],[10,0,9,8,69,20,67,10,8,1,1],[0,0,1,0,75,9,59,21,13,1,1],[13,0,23,0,68,7,68,17,8,1,1],[24,0,37,7,70,7,60,13,14,1,1],[26,0,36,10,72,15,66,24,7,1,1],[32,0,56,0,69,0,61,22,7,1,1],[16,0,28,2,67,2,58,21,10,1,1],[25,0,47,1,73,1,65,26,9,1,1],[24,0,30,4,56,4,56,16,2,1,1],[23,0,24,18,70,18,62,14,10,1,1],[14,0,25,5,76,5,64,29,9,1,1],[25,0,36,3,66,3,62,8,7,1,1],[28,0,42,1,60,1,56,29,4,1,0],[26,0,30,17,68,20,63,11,10,1,1],[27,0,41,1,64,1,56,12,11,1,1],[20,0,33,1,62,3,53,13,10,1,1],[27,0,38,3,60,3,53,23,8,1,1],[25,0,42,1,69,1,63,23,10,1,1],[24,0,37,0,64,0,60,12,7,1,1]]  # noqa: E231,E501
HUFF = [[21,0,34,2,74,26,69,21,13,1,1],[25,0,43,3,75,6,79,11,7,1,1],[22,0,31,10,74,17,70,13,6,1,1],[20,0,36,0,71,2,51,35,14,1,1],[22,0,35,10,81,32,72,20,9,1,1],[26,0,50,0,78,4,72,26,11,1,1],[24,0,33,10,70,18,64,15,12,1,1],[25,0,41,8,81,29,74,15,11,1,1],[31,0,44,9,70,16,63,16,9,1,1],[26,0,44,4,79,30,70,18,12,1,1],[24,0,44,0,70,5,56,32,7,1,1],[33,0,64,3,81,10,66,24,15,1,1],[26,0,42,0,68,1,62,28,5,1,1],[27,0,45,4,73,22,67,19,9,1,1],[21,0,37,0,79,8,69,24,15,1,1],[39,1,66,0,78,2,59,25,10,1,1],[20,0,28,9,69,20,67,10,8,1,1],[27,0,51,3,75,9,59,21,13,1,1]]  # noqa: E231,E501
SAYLER = [[36,0,61,0,67,0,57,13,10,1,1],[33,0,50,7,68,8,57,26,7,1,1],[31,0,47,4,69,13,65,19,12,1,1],[36,0,54,6,66,6,59,15,10,1,1],[35,0,61,1,70,1,55,43,10,1,1],[38,0,0,0,0,0,54,22,11,0,0],[33,0,0,0,0,0,60,7,7,0,0],[34,0,49,5,66,5,49,20,13,1,1],[38,0,58,2,63,2,63,21,6,1,1],[39,1,64,1,74,1,63,31,5,1,1],[11,0,19,0,64,1,50,19,13,1,1]]  # noqa: E231,E501


def frame(rows, eid="1", **over):
    """aggregate.frame's columns for one man's games; what a case does not set is 0."""
    out = []
    for i, r in enumerate(rows):
        d = dict(gid=f"{eid}-{i}", eid=eid, team="1", tm_opp="2", non_d1=0, starter=0, sec=60.0)
        d.update(zip(("min", "tm_ot", "pos_o", "pos_og", "tm_poss", "tm_poss_g", "tm_b_fga", "tm_b_fta", "tm_b_tov", "pbp_ok", "lineup_ok"), map(float, r)))
        d["pbp_ok"], d["lineup_ok"] = bool(r[9]), bool(r[10])
        d["pos_d"], d["pos_dg"] = d["pos_o"], d["pos_og"]
        for k in A.BOX:
            for pre in ("b_", "g_", "tm_b_", "op_b_"):
                d.setdefault(pre + k, 0.0)
        for k in A.PBPK:
            for pre in ("c_", "g_"):
                d.setdefault(pre + k, 0.0)
        d["tm_est"] = d["op_est"] = d["tm_b_fga"] + d["tm_b_tov"] + 0.475 * d["tm_b_fta"]
        d["op_poss"] = d["tm_poss"]
        d.update(over)
        out.append(d)
    f = pd.DataFrame(out)
    f["seat"] = (f["min"] / (40.0 + 5.0 * f.tm_ot)).clip(upper=1.0)
    return f


def old_keep(f):
    """The part of his seat the code before B225 kept: his team's, whoever he was."""
    k = np.where(f.pbp_ok, 1 - f.tm_poss_g / f.tm_poss.clip(lower=1), 1.0)
    return [k, k]


@contextlib.contextmanager
def old_rule():
    real = A.keep_share
    A.keep_share = old_keep
    try:
        yield
    finally:
        A.keep_share = real


class B225(unittest.TestCase):
    """Garbage time comes off a man's share of the team by his own possessions, not his team's."""

    def usage(self, rows, plays):
        t = A.sumby(frame(rows), gt=False)
        return 100 * plays / float((t.Tfga + 0.475 * t.Tfta + t.Ttov).iloc[0])

    def test_gonzaga_2025_26(self):
        # his plays outside garbage time are the published sample (n_u); 19.3 and 28.8 were on the cards
        self.assertAlmostEqual(self.usage(FOGLE, 167), 22.6, delta=0.1)
        self.assertAlmostEqual(self.usage(HUFF, 230), 25.7, delta=0.1)
        with old_rule():
            self.assertAlmostEqual(self.usage(FOGLE, 167), 19.3, delta=0.1)
            self.assertAlmostEqual(self.usage(HUFF, 230), 28.8, delta=0.1)

    def test_fogle_by_the_floor(self):
        # no minutes in it: each game, his possessions outside garbage time x the team's plays per possession. Minutes
        # and possessions never agree exactly (22.1 here), but this is 22.6's side of the question, not 19.3's
        f = frame(FOGLE)
        plays = f.tm_b_fga + 0.475 * f.tm_b_fta + f.tm_b_tov
        self.assertAlmostEqual(100 * 167 / float((f.pos_o * plays / f.tm_poss).sum()), 22.1, delta=0.1)

    def test_offense_and_defense_are_weighed_apart(self):
        # 10 possessions on offense, all of them outside garbage time; 10 on defense, half of them in it
        f = frame([[20, 0, 10, 0, 70, 35, 60, 20, 10, 1, 1]], pos_d=5.0, pos_dg=5.0,
                  **{"tm_b_oreb": 10.0, "op_b_dreb": 30.0, "tm_b_dreb": 30.0, "op_b_oreb": 10.0, "tm_b_fgm": 30.0, "op_b_fga": 60.0, "op_b_fg3a": 20.0})
        c = {k: float(v[0]) for k, v in A.counts(f, False).items()}
        self.assertEqual((c["Tfga"], c["Tfgm"], c["Toreb"], c["Odreb"]), (30, 15, 5, 15))   # half the seats, all of his offense
        self.assertEqual((c["Tdreb"], c["Ooreb"], c["Ofga"], c["Ofg3a"]), (7.5, 2.5, 15, 5))  # and half of his defense

    def test_the_team_share_where_lineups_are_not_known(self):
        f = frame([[20, 0, 0, 0, 70, 35, 60, 20, 10, 1, 0]])
        self.assertEqual(float(A.counts(f, False)["Tfga"][0]), 15.0)
        f = frame([[20, 0, 0, 0, 70, 35, 60, 20, 10, 1, 1]])                               # lineups, and he had no possession
        self.assertEqual(float(A.counts(f, False)["Tfga"][0]), 15.0)

    def test_nothing_leaves_a_game_whose_log_failed(self):
        # its garbage-time shots cannot be told from the rest, so his line keeps them: so must his possessions
        f = frame([[20, 0, 20, 15, 70, 35, 60, 20, 10, 0, 1]], b_pts=10.0, g_pts=4.0)
        n, g = A.counts(f, False), A.counts(f, True)
        for k in ("pts", "poss", "dposs", "Tfga", "Odreb"):
            self.assertEqual(float(n[k][0]), float(g[k][0]), k)

    def test_garbage_time_in_is_untouched(self):
        for rows in (FOGLE, HUFF, SAYLER):
            f = frame(rows)
            c = A.counts(f, True)
            np.testing.assert_allclose(c["Tfga"], f.seat * f.tm_b_fga)


class B225Gate(unittest.TestCase):
    """audit_onoff.floor_shares: a second count, from the possession log, holds the published denominators."""

    def season(self):
        rng = np.random.default_rng(7)
        rows, log = [], []
        for t in range(60):
            team, opp = str(2 * t), str(2 * t + 1)
            for g in range(8):
                gid = f"{t}-{g}"
                n, gb = 70, [0, 6, 14, 24][g % 4]
                for tm, other in ((team, opp), (opp, team)):
                    men = [f"{tm}.{i}" for i in range(10)]
                    # possessions 0..n-1; the last gb are garbage time, and the bench plays most of those
                    on = [(rng.choice(10, 5, replace=False, p=np.array([.17] * 5 + [.03] * 5)) if k < n - gb
                           else rng.choice(10, 5, replace=False, p=np.array([.05] * 5 + [.15] * 5))) for k in range(n)]
                    for k, five in enumerate(on):
                        log.append([gid, tm, other, int(k >= n - gb), [men[i] for i in five]])
                    for i, e in enumerate(men):
                        a = sum(i in on[k] for k in range(n - gb))
                        b = sum(i in on[k] for k in range(n - gb, n))
                        r = dict(gid=gid, eid=e, team=tm, tm_opp=other, min=40 * (a + b) / n, pos_o=a, pos_og=b, pos_d=a, pos_dg=b)
                        if a + b:
                            rows.append(r)
        by = collections.defaultdict(list)
        for x in log:
            by[(x[0], x[1])].append(x[4])
        seen = collections.Counter()
        out = []
        for gid, tm, other, g, f5 in log:
            k = seen[(gid, tm)]
            seen[(gid, tm)] += 1
            out.append([gid, tm, f5, by[(gid, other)][k], g, 1, 1])
        PL = pd.DataFrame(out, columns=["gid", "team", "five", "dfive", "g", "pbp_ok", "lineup_ok"])
        d = pd.concat([frame([[r["min"], 0, r["pos_o"], r["pos_og"], 70, [0, 6, 14, 24][int(r["gid"].split("-")[1]) % 4], 58, 18, 12, 1, 1]],
                             **{**r, "tm_b_oreb": 10.0, "op_b_dreb": 24.0, "tm_b_dreb": 24.0, "op_b_oreb": 10.0, "op_b_fga": 58.0, "op_b_fg3a": 20.0}) for r in rows], ignore_index=True)
        return d, PL

    def doc(self, d):
        t = A.sumby(d, gt=False, by="eid")
        u = 0.2 * t.poss.round()
        col = lambda x: [round(float(v), 0) for v in x]  # noqa: E731
        return {"players": [[e] for e in t.index],
                "values": {"usg": {"r": [round(float(v), 2) for v in 100 * u / (t.Tfga + 0.475 * t.Tfta + t.Ttov)]}},
                "samples": {"n_u": list(u), "n_orbd": col(t.Toreb + t.Odreb), "n_drbd": col(t.Tdreb + t.Ooreb), "n_blkd": col(t.Ofga - t.Ofg3a)}}

    def test_the_gate(self):
        import audit_onoff as AO
        d, PL = self.season()
        probs, facts = AO.floor_shares("2026-27", d, PL, self.doc(d))
        self.assertEqual(probs, [], facts)
        self.assertGreaterEqual(facts["floor_usg"]["men"], AO.FLOOR_MEN)
        with old_rule():
            stale = self.doc(d)
        probs, facts = AO.floor_shares("2026-27", d, PL, stale)
        for k in ("usg", "orb_pct", "drb_pct", "blk_pct"):
            self.assertTrue(any(f" {k} takes garbage time off by the team's share" in p for p in probs), (k, facts))
            self.assertAlmostEqual(facts[f"floor_{k}"]["slope"], -1.0, delta=0.15)


class B226(unittest.TestCase):
    """A count from the play-by-play games is per the possessions of those games."""

    def test_joe_sayler_2026_27(self):
        f = frame(SAYLER)
        f.loc[0, "c_uast_m"] = 27.0        # 0.0466 x 580 on the card: his 27 unassisted makes outside garbage time
        t = A.sumby(f, gt=False)
        r = A.rates(t)
        self.assertEqual(float(r.poss_pbp.iloc[0]), 463)
        self.assertAlmostEqual(70 * float(r.uast70.iloc[0]), 4.08, delta=0.01)      # 3.26 before
        self.assertAlmostEqual(70 * 27 / 580, 3.26, delta=0.01)             # over all his possessions, as published

    def test_every_rate_of_the_same_shape(self):
        f = frame([[20, 0, 40, 0, 70, 0, 60, 20, 10, 1, 1], [20, 0, 40, 0, 70, 0, 60, 20, 10, 0, 1]])
        for k in ("c_uast_m", "c_dunk_m", "c_pb_a"):
            f[k] = [4.0, 0.0]
        r = A.rates(A.sumby(f, gt=True))
        for k in ("uast70", "dunk70", "pb70"):
            self.assertAlmostEqual(float(r[k].iloc[0]), 0.1, msg=k)
        r = A.rates(A.sumby(f.iloc[1:], gt=True))                 # no play-by-play game: no value, not zero
        for k in ("uast70", "dunk70", "pb70"):
            self.assertTrue(math.isnan(float(r[k].iloc[0])), k)

    def test_the_sample_is_published(self):
        import build as B
        src = open(B.__file__).read()
        self.assertIn('for k in ("poss", "poss_pbp",', src)

    def test_the_gate(self):
        import audit_onoff as AO
        f = frame(SAYLER)
        shots = pd.DataFrame([dict(gid="1-0", eid="1", team="1", ast=None, g=0)] * 27 + [dict(gid="1-1", eid="1", team="1", ast=None, g=1)] * 3
                             + [dict(gid="1-0", eid="1", team="1", ast="1", g=0)] * 5 + [dict(gid="1-5", eid="1", team="1", ast=None, g=0)] * 4)
        doc = lambda r, rg, n, ng: {"players": [["1"]], "values": {"uast70": {"r": [r], "rg": [rg]}}, "samples": {"poss_pbp": [n], "poss_pbp_g": [ng]}}  # noqa: E731
        probs, facts = AO.unassisted("2026-27", f, shots, doc(round(27 / 463, 4), round(30 / 489, 4), 463, 489))
        self.assertEqual(probs, [], facts)
        self.assertTrue(AO.unassisted("2026-27", f, shots, doc(0.0466, 0.0495, 463, 489))[0])     # the published ones
        self.assertTrue(AO.unassisted("2026-27", f, shots, doc(0.0466, 0.0495, 580, 606))[0])
        self.assertTrue(AO.unassisted("2026-27", f, shots, {**doc(1, 1, 1, 1), "samples": {}})[0])
        # a passer the box lists at 0 minutes is not in the frame, and the make is still assisted
        fed = pd.concat([shots, pd.DataFrame([dict(gid="1-0", eid="1", team="1", ast="77", g=0)])], ignore_index=True)
        good = doc(round(27 / 463, 4), round(30 / 489, 4), 463, 489)
        pg = pd.concat([f[["gid", "eid", "team"]], pd.DataFrame([dict(gid="1-0", eid="77", team="1")])], ignore_index=True)
        self.assertEqual(AO.unassisted("2026-27", f, fed, good, pg)[0], [])

    def test_the_gate_reads_the_season_s_own_files(self):
        """check_shares end to end on tables written to disk, as the refresh runs it."""
        import tempfile
        import audit_onoff as AO
        import season as SZ
        f = frame(SAYLER)
        was = SZ.OUT
        with tempfile.TemporaryDirectory() as tmp:
            SZ.OUT = tmp
            try:
                self.assertIn("no poss.pkl, shots.pkl, pg.pkl", AO.check_shares("2026-27", f, {})[0][0])
                os.makedirs(os.path.join(tmp, "2026-27"))
                put = lambda x, n: x.to_pickle(os.path.join(tmp, "2026-27", n))  # noqa: E731
                put(f, "pg.pkl")
                put(pd.DataFrame([["1-0", 1, "1", 0, ["1", "a", "b", "c", "d"], ["v", "w", "x", "y", "z"], 1]], columns=["gid", "lineup_ok", "team", "g", "five", "dfive", "pbp_ok"]), "poss.pkl")
                put(pd.DataFrame([dict(gid="1-0", eid="1", team="1", ast=None, g=0, made=1)] * 27 + [dict(gid="1-0", eid="1", team="1", ast=None, g=0, made=0)] * 9), "shots.pkl")
                doc = {"players": [["1"]], "values": {"usg": {"r": [27.0]}, "uast70": {"r": [round(27 / 463, 4)], "rg": [round(27 / 489, 4)]}},
                       "samples": {"n_u": [179], "poss_pbp": [463], "poss_pbp_g": [489]}}
                self.assertEqual(AO.check_shares("2026-27", f, doc)[0], [])
                doc["samples"]["poss_pbp"] = [580]
                self.assertEqual(len(AO.check_shares("2026-27", f, doc)[0]), 1)
            finally:
                SZ.OUT = was


STAT = ("min", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")


def line(eid, name="A Man", team="1", dnp=False, **v):
    return {**{k: 0 for k in STAT + ("reb",)}, "eid": eid, "name": name, "team": team, "dnp": dnp, "starter": False, "jersey": None, **v}


class B227(unittest.TestCase):
    """One man under two ESPN ids on one team in one season."""
    NAMES = {"5176670": "Jae Slack", "5314189": "Jae Slack", "3160885": "Marcus Love", "3160886": "Marcus Love", "5456903": "Elijah Thomas",
             "5241164": "Elijah Thomas", "a": "Kellen McGhee III", "b": "Kellen McGhee IV", "c": "José Pérez Jr.", "d": "Jose Perez", "e": "Sam Lee", "f": "Sam Lee"}

    def names(self, *men):
        import same_player as SP
        return SP.same_names([(g, "1", e, v) for e, games in men for g, v in games], self.NAMES)

    def test_the_pairs(self):
        import same_player as SP
        for drop, keep in (("5314189", "5176670"), ("4292461", "3137731"), ("4284241", "4067686"), ("4610174", "4066499"), ("4288561", "3115471"),
                           ("5313439", "5189243"), ("5113540", "4897268"), ("5182905", "5105433"), ("5183145", "4897309"), ("5250656", "5175369"), ("49753", "49283")):
            self.assertEqual(SP.canon(drop), keep)
        self.assertNotIn("3160885", SP.MAP)          # Marcus Love: not proven, so not joined
        self.assertNotIn("5456903", SP.MAP)          # Elijah Thomas: two men

    def test_the_check_finds_them(self):
        one, two = [("g1", (10, 4)), ("g2", (12, 6))], [("g3", (5, 0))]
        self.assertEqual(len(self.names(("5176670", one), ("5314189", two))[0]), 1)              # split across games
        self.assertEqual(len(self.names(("c", one), ("d", two))[0]), 1)                          # accents and a suffix one lacks
        self.assertEqual(len(self.names(("e", one), ("f", [("g1", (10, 4))]))[0]), 1)            # one line listed twice
        self.assertEqual(self.names(("e", one), ("f", [("g1", (22, 9))])), ([], []))             # two men in one game
        self.assertEqual(self.names(("a", one), ("b", two)), ([], []))                           # III and IV
        self.assertEqual(self.names(("5456903", one), ("5241164", two)), ([], []))               # settled: apart
        todo, watched = self.names(("3160885", one), ("3160886", two))                           # known, not proven
        self.assertEqual((todo, len(watched)), ([], 1))

    def test_a_settled_pair_needs_its_reason(self):
        import json
        import tempfile
        import same_player as SP
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"pairs": [], "apart": [{"ids": ["1", "2"], "why": " "}]}, fh)
        with self.assertRaises(SystemExit):
            SP.settled("apart", fh.name)

    def test_the_season_build_stops_on_one(self):
        import season as SZ
        src = open(SZ.__file__).read()
        self.assertLess(src.index("SP.same_names("), src.index('to_pickle(os.path.join(d, "games.pkl"))'))
        self.assertIn("if twice:", src)

    def test_one_box_two_lines(self):
        import same_player as SP
        # Gytis Nemeiksa, Nov 8 2024: the same 14 minutes and 14 points under both ids. One line, not two and not 28
        v = dict(min=14, pts=14, fgm=5, fga=9, ftm=4, fta=6, reb=9)
        box = [line("5175369", **v), line("9", min=26, pts=3), line("5250656", **v)]
        SP.apply(box, [])
        self.assertEqual([(p["eid"], p["min"], p["pts"]) for p in box], [("5175369", 14, 14), ("9", 26, 3)])
        for order in (0, 1):                                      # a "did not play" under the other id is not his line
            box = [line("5176670", dnp=True), line("5314189", min=6, pts=2)][::1 if order else -1]
            SP.apply(box, [])
            self.assertEqual([(p["eid"], p["min"], p["dnp"]) for p in box], [("5176670", 6, False)])
        box = [line("5176670", min=6, pts=2, reb=1), line("5314189", min=5, pts=3)]
        with contextlib.redirect_stderr(io.StringIO()) as err:    # two different lines: his two parts
            SP.apply(box, [])
        self.assertEqual([(p["min"], p["pts"], p["reb"]) for p in box], [(11, 5, 1)])
        self.assertIn("two different lines", err.getvalue())

    def test_nobody_else_is_touched(self):
        import same_player as SP
        box = [line("7", min=20), line("8", min=20)]
        self.assertEqual(SP.apply(box, []), 0)
        self.assertEqual(len(box), 2)


class B228(unittest.TestCase):
    """Overtimes from both boxes' minutes and the log's periods."""

    def ot(self, home, away, periods, whole=False):
        import rebuild as R
        return R.overtimes([line("1", team="H", min=home), line("2", team="A", min=away), line("3", team="H", min=99, dnp=True)], "H", "A", periods, whole)

    def test_the_games(self):
        for name, home, away, periods, whole, want in (
                ("Towson at UNC Wilmington, Jan 2 2025: the log stops in regulation", 225, 225, 2, False, 1),
                ("Grambling at Southern, 2024-25: the same", 225, 225, 2, False, 1),
                ("Harvard at William & Mary, 2009-10: one logged of three", 275, 275, 4, False, 3),
                ("Georgia State at Coastal Carolina, 2020-21: overtime inside the second half", 225, 225, 2, True, 1),
                ("FIU at Middle Tennessee, 2017-18: two logged, one played", 225, 225, 4, False, 1),
                ("Southern at Alcorn State, 2023-24: two logged, none played", 200, 200, 4, True, 0),
                ("the 2018 NIT: four quarters", 200, 200, 4, True, 0),
                ("Harvard at Columbia, Jan 31 2020: 300 minutes listed, two played, a whole log", 300, 300, 4, True, 2),
                ("a clean regulation game", 200, 200, 2, True, 0),
                ("a clean overtime", 225, 225, 3, True, 1),
                ("ESPN's rounding", 198, 203, 2, True, 0),
                ("one box a line short", 225, 190, 3, True, 1),
                ("both boxes fit nothing", 212, 212, 3, False, 1)):
            self.assertEqual(self.ot(home, away, periods, whole), want, name)
        self.assertEqual(self.ot(225, 225, None), 1)       # no log at all, as before
        self.assertEqual(self.ot(250, 212, None), 2)

    def test_everyone_listed_under_both_teams_is_not_eight_overtimes(self):
        """Wisconsin v Tennessee, Nov 21 2016, and Kansas State v Bradley, Nov 27 2019: 400 minutes a side."""
        import rebuild as R
        both = lambda m: [line(str(i), team=t, min=m) for t in ("H", "A") for i in range(10)]
        self.assertEqual(R.overtimes(both(40), "H", "A", 2, True), 0)
        self.assertEqual(R.overtimes(both(40), "H", "A"), 0)              # no log
        self.assertEqual(R.overtimes(both(45), "H", "A", 3, True), 1)
        self.assertEqual(R.overtimes(both(45), "H", "A", 2, False), 1)

    def test_the_game_rebuild_uses_it(self):
        """A log that ends in the second half and a 225-minute box: every place the count is written says 1."""
        import rebuild as R
        men = [line(f"{t}{i}", name=f"{t}{i}", team=t, min=45.0) for t in ("A", "B") for i in range(5)]
        men[0].update(pts=2, fgm=1, fga=1)
        men[5].update(fga=1)
        P = [dict(i=i, seq=i, pid=f"p{i}", type=tid, tid=tid, text=text, period=per, clock=float(clock), team=t, score_home=h, score_away=0,
                  scoring=bool(made), shooting=True, value=2, pts_att=2, x=None, y=None, ath=[t + "0"])
             for i, (per, clock, t, tid, text, made, h) in enumerate(((1, 600, "A", "572", "A0 makes layup", 1, 2), (2, 600, "B", "558", "B0 misses jumper", 0, 2)))]
        g = {"gid": "t", "home": "A", "away": "B", "non_d1": [], "plays": P, "season": "2024-25", "players": men,
             "teams": {"A": {"id": "A", "abbr": "A", "score": 80}, "B": {"id": "B", "abbr": "B", "score": 75}}}
        r = R.rebuild_game(g)
        self.assertEqual([t["ot"] for t in r["team"]], [1, 1])
        self.assertEqual((r["gate"]["ot"], r["gate"]["expect_sec"]), (1, 2700.0))
        g["plays"] = []
        self.assertEqual(R.rebuild_game(g)["gate"]["ot"], 1)

    def test_the_gate(self):
        import audit_onoff as AO
        G = pd.DataFrame([dict(gid=g, non_d1=n, ot=o, pbp_ok=p) for g, n, o, p in (("ok", 0, 0, True), ("ot", 0, 1, True), ("towson", 0, 0, False), ("columbia", 0, 2, True), ("short", 0, 0, True), ("out", 1, 0, False))])
        mins = dict(ok=(200, 199), ot=(225, 224), towson=(225, 225), columbia=(300, 300), short=(225, 190), out=(225, 225))
        PG = pd.DataFrame([dict(gid=g, team=t, min=m) for g, ms in mins.items() for t, m in zip("AB", ms)])
        self.assertEqual(AO.overtime_check(G, PG), [("towson", 0, 1)])
        self.assertIn("overtime_check(G, PG)", open(AO.__file__).read().split("def check_tables")[1])


class B224(unittest.TestCase):
    """No raw value, no adjusted value, in the career rows and comps of seasons not yet rebuilt."""

    def test_the_cleaner(self):
        import build as B
        V = {"fg3": {"r": [None, 33.3, 0.0], "a": [34.1, 35.0, 1.0], "rg": [None, 33.3, None], "ag": [34.1, 35.0, 30.0]}, "usg": {"r": [None, 20.0, 1.0]}}
        self.assertEqual(B.no_ghosts(V), 3)
        self.assertEqual(V["fg3"], {"r": [None, 33.3, 0.0], "a": [None, 35.0, 1.0], "rg": [None, 33.3, None], "ag": [None, 35.0, None]})
        self.assertEqual(B.adjusted_without_raw(V), [])
        self.assertEqual(B.no_ghosts(V), 0)

    def test_it_runs_before_the_careers(self):
        import build as B
        src = open(B.__file__).read().split("def main():")[1]
        self.assertLess(src.index('no_ghosts(d["values"])'), src.index("careers(docs, public, log)"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
