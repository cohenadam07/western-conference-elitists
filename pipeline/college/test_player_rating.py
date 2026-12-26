"""test_player_rating.py: the player rating (player_rating.py) on made-up seasons whose answers are worked by hand.

    python3 -W ignore test_player_rating.py        a few seconds, no data needed
"""
import copy
import json
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C  # noqa: E402
import player_rating as R  # noqa: E402

ZERO = {k: 0.0 for k in R.LINE + ["tot"]}


def men(**cols):
    """A season's ingredients for a few men, everything not given at zero."""
    n = len(cols["poss"])
    f = pd.DataFrame({k: [0.0] * n for k in R.LINE + ["tot"]}, index=[str(i) for i in range(n)])
    f["team"] = "1"
    for k, v in cols.items():
        f[k] = v
    return f


def model(margin, total=None, scale=(1.0, 1.0)):
    return {"scale": {"margin": scale[0], "total": scale[1]}, "weights": {"margin": {**ZERO, **margin}, "total": {**ZERO, **(total or {})}}}


class ByHand(unittest.TestCase):
    def test_the_line(self):
        """Two men, 1,000 possessions each. Scoring 4 and 0 at 0.5 a point: 2 and 0, so 1 and -1 around the average."""
        r, _ = R.rate("2020-21", {"2020-21": men(poss=[1000.0, 1000.0], x_sceff=[4.0, 0.0])}, model({"x_sceff": 0.5}))
        self.assertEqual(r.r.tolist(), [1.0, -1.0])
        self.assertEqual(r.scoring.tolist(), [1.0, -1.0])

    def test_offense_and_defense(self):
        """The margin says +6 for the first man, the total +2: offense is half the sum, 4, and defense half the
        difference, 2. Centred between two men: 2 and 1, a rating of 3."""
        r, _ = R.rate("2020-21", {"2020-21": men(poss=[500.0, 500.0], x_stl=[1.0, 0.0])}, model({"x_stl": 6.0}, {"x_stl": 2.0}))
        self.assertEqual((r.o.iloc[0], r.d.iloc[0], r.r.iloc[0]), (2.0, 1.0, 3.0))

    def test_history(self):
        """700 possessions this season at 10 and 700 last season at 0. Last season is worth 700 x 700/(700+300) = 490
        possessions of the 1,400, a weight of .35: 6.5. Two seasons back, at 0, takes a tenth more: 5.85."""
        now, was = pd.DataFrame({"m": [10.0], "t": [0.0]}, index=["0"]), pd.DataFrame({"m": [0.0], "t": [0.0]}, index=["0"])
        f = men(poss=[700.0])
        self.assertAlmostEqual(R.with_history(now, f, was, f).m.iloc[0], 6.5)
        self.assertAlmostEqual(R.with_history(now, f, was, f, was).m.iloc[0], 5.85)

    def test_a_man_with_no_past_keeps_his_line(self):
        now = pd.DataFrame({"m": [10.0], "t": [4.0]}, index=["0"])
        gone = pd.DataFrame({"m": [-9.0], "t": [0.0]}, index=["someone else"])
        out = R.with_history(now, men(poss=[100.0]), gone, men(poss=[900.0]).set_axis(["someone else"]), gone)
        self.assertEqual(out.iloc[0].tolist(), [10.0, 4.0])

    def test_the_average_possession_is_zero(self):
        """300 possessions at +8 and 900 at 0: the average is 2, so +6 and -2."""
        r, _ = R.rate("2020-21", {"2020-21": men(poss=[300.0, 900.0], x_oreb=[8.0, 0.0])}, model({"x_oreb": 1.0}))
        self.assertEqual(r.r.tolist(), [6.0, -2.0])

    def test_the_parts_add_up(self):
        rng = np.random.default_rng(3)
        F = {}
        for s in ("2018-19", "2019-20", "2020-21"):
            F[s] = men(poss=rng.uniform(50, 2000, 40).tolist(), **{k: rng.normal(size=40).tolist() for k in R.LINE})
        r, _ = R.rate("2020-21", F, model({k: float(v) for k, v in zip(R.LINE, rng.normal(size=len(R.LINE)))}, scale=(1.3, 1.1)))
        parts = r[[n for n, _ in R.PARTS] + ["history", "lineups"]].sum(axis=1)
        self.assertLess(float((parts - r.r).abs().max()), 1e-9)
        self.assertLess(float((r.o + r.d - r.r).abs().max()), 1e-9)
        self.assertGreater(float(r.history.abs().max()), 0.1)


class Lineups(unittest.TestCase):
    def stints(self, bump, n=400, poss=40):
        """Made-up stints: twenty men, five random ones a side, 1.05 points a possession, and man "0" worth `bump`
        points per 100 more on offense than his rating says."""
        rng, ids, rows = np.random.default_rng(5), [str(i) for i in range(20)], []
        for g in range(n):
            x = rng.permutation(ids)
            for a, b, h in ((x[:5], x[5:10], 1.0), (x[5:10], x[:5], -1.0)):
                rows.append((poss, poss * (1.05 + (bump / 100 if "0" in a else 0.0)), h, list(a), list(b), "2025-01-01", str(g), poss))
        return rows

    def test_the_man_the_box_score_misses_is_found(self):
        zero = pd.Series(0.0, index=[str(i) for i in range(20)])
        o, d, _ = R.floor(self.stints(10.0), zero, zero, lam=50.0)
        self.assertEqual(o.idxmax(), "0")
        self.assertGreater(o["0"] - o.drop("0").mean(), 5.0)
        self.assertLess(abs(d["0"] - d.drop("0").mean()), 1.0)

    def test_a_few_stints_move_nobody_much(self):
        zero = pd.Series(0.0, index=[str(i) for i in range(20)])
        o, _, _ = R.floor(self.stints(10.0, n=6), zero, zero)
        self.assertLess(float(o.abs().max()), 0.5)


class Production(unittest.TestCase):
    """apply_doc, the build's own path, on a small published-shaped season."""

    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.was = R.CC.HOME
        R.CC.HOME = self.home
        os.makedirs(os.path.join(self.home, "ratings"))
        json.dump({"teams": {"1": {"adjo": 110.0, "adjd": 100.0}, "2": {"adjo": 100.0, "adjd": 110.0}}}, open(os.path.join(self.home, "ratings", "2009-10.json"), "w"))
        json.dump({k: {"k": 100.0} for k in ("ts", "usg", "tpar", "ftr", "ast_pct", "tov_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct")}, open(os.path.join(self.home, "settle.json"), "w"))
        n = 12
        P = []
        for i in range(n):
            p = [None] * 19
            p[0], p[1], p[2], p[3], p[11] = str(i), f"Man {i}", "1" if i < 6 else "2", ("Guard", "Wing", "Forward", "Center")[i % 4], 1
            P.append(p)
        rng = np.random.default_rng(1)
        V = {k: {"r": rng.uniform(10, 30, n).round(1).tolist()} for k in ("ts", "usg", "tpar", "ftr", "ast_pct", "tov_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct", "min_share")}
        V["pts"] = {"r": [.2] * n}
        poss = [800.0] * (n - 1) + [0.0]                 # the last man never played a possession
        S = {k: [200.0] * (n - 1) + [0.0] for k in ("n_tsa", "n_u", "n_fga", "n_astd", "n_orbd", "n_drbd", "dposs", "n_blkd")}
        self.doc = {"season": "2009-10", "players": P, "values": V, "samples": {"poss": poss, **S}}

    def tearDown(self):
        R.CC.HOME = self.was

    def test_it_writes_the_table_twice_the_same(self):
        a, b = copy.deepcopy(self.doc), copy.deepcopy(self.doc)
        R.apply_doc(a, "2009-10", self.home)
        R.apply_doc(b, "2009-10", self.home)
        self.assertEqual(json.dumps(a), json.dumps(b))
        V = a["values"]
        self.assertIsNone(V["prtg"]["r"][11])            # no possessions: no rating, never a zero
        for r, o, d in list(zip(V["prtg"]["r"], V["prtg_o"]["r"], V["prtg_d"]["r"]))[:11]:
            self.assertAlmostEqual(o + d, r, 6)
        self.assertFalse(a["rating"]["lineups"])
        self.assertGreater(np.mean(V["prtg"]["r"][:6]), np.mean(V["prtg"]["r"][6:11]))      # the strong team's men

    def test_no_team_ratings_stops_the_build(self):
        os.remove(os.path.join(self.home, "ratings", "2009-10.json"))
        with self.assertRaises(SystemExit):
            R.apply_doc(copy.deepcopy(self.doc), "2009-10", self.home)

    def test_a_lineup_season_without_lineups_stops_the_build(self):
        d = copy.deepcopy(self.doc)
        os.rename(os.path.join(self.home, "ratings", "2009-10.json"), os.path.join(self.home, "ratings", "2025-26.json"))
        was, R.find_doc = R.find_doc, lambda s, public: None
        try:
            with self.assertRaises(SystemExit):
                R.apply_doc(d, "2025-26", self.home)
        finally:
            R.find_doc = was
        self.assertNotIn("prtg", d["values"])


class TheModel(unittest.TestCase):
    def test_the_published_weights(self):
        m = json.load(open(R.MODEL))
        for what in ("margin", "total"):
            self.assertEqual(set(m["weights"][what]), set(R.LINE + R.GAME + (["tot"] if what == "total" else [])))
        w = m["weights"]["margin"]
        for good in ("x_sceff", "x_ast", "x_oreb", "x_dreb", "x_stl", "x_blk", "net", "share"):
            self.assertGreater(w[good], 0, good)
        self.assertLess(w["x_tov"], 0)
        self.assertNotIn(C.CURRENT, m["fit"])            # never fitted on a season in progress


if __name__ == "__main__":
    unittest.main()
