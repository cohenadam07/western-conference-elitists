"""Overnight squash, Dec 18 2026: CBB on/off (B113, B114). Offline, synthetic data.

    python3 -W ignore pipeline/college/test_overnight_onoff.py
"""
import os
import sys
import tempfile
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "..", "basketball"))


def game(tmp):
    """One clean game, team 1 vs team 2. Player a (team 1) plays 60 possessions outside garbage time and 10
    inside it; player b plays the other 20 outside garbage time and 5 inside it, so team 1 has 80 + 15."""
    os.makedirs(os.path.join(tmp, "S"), exist_ok=True)
    zero = {k: 0.0 for k in ("o_fg3a", "o_fg3m", "o_fta", "o_ftm", "og_fg3a", "og_fg3m", "og_fta", "og_ftm", "c_fg3a", "c_fg3m", "c_fta", "c_ftm")}
    rows = [dict(gid="g1", eid="a", team="1", sec=1800, min=30, pos_o=60, pos_d=60, pos_og=10, pos_dg=10, t_pts=72, o_pts=54, tg_pts=6, og_pts=14, **zero),
            dict(gid="g1", eid="b", team="1", sec=600, min=10, pos_o=20, pos_d=20, pos_og=5, pos_dg=5, t_pts=18, o_pts=26, tg_pts=4, og_pts=6, **zero)]
    pg = pd.DataFrame(rows)
    pg.to_pickle(os.path.join(tmp, "S", "pg.pkl"))
    t = lambda team, opp, p, pts, gp, gpts: dict(gid="g1", team=team, opp=opp, p_poss=p, p_pts=pts, pg_poss=gp, pg_pts=gpts, p_fg3a=0, p_fg3m=0, p_fta=0, p_ftm=0,
                                              pg_fg3a=0, pg_fg3m=0, pg_fta=0, pg_ftm=0)
    pd.DataFrame([t("1", "2", 95, 100, 15, 10), t("2", "1", 95, 100, 15, 20)]).to_pickle(os.path.join(tmp, "S", "tg.pkl"))
    f = pg.copy()
    f["lineup_ok"], f["non_d1"] = True, 0
    return f


class OnOffGarbageTime(unittest.TestCase):
    def setUp(self):
        import build as B
        import season as SZ
        self.B, self.SZ = B, SZ
        self.keep = SZ.OUT
        self.tmp = tempfile.TemporaryDirectory()
        SZ.OUT = self.tmp.name
        self.pg = game(self.tmp.name)

    def tearDown(self):
        self.SZ.OUT = self.keep
        self.tmp.cleanup()

    def test_garbage_time_moves_on_off(self):
        out, _, _ = self.B.onoff_table("S", self.pg)
        ing, _, _ = self.B.onoff_table("S", self.pg, gt=True)
        a, ag = out.loc["a"], ing.loc["a"]
        # out: on 72-54 over 60 = +30.0; off (team 90-80 minus his) 18-26 over 20 = -40.0; on/off +70.0
        self.assertAlmostEqual(a.onoff, 70.0, places=6)
        # in: on 78-68 over 70 = +14.29; off 22-32 over 25 = -40.0; on/off +54.29
        self.assertAlmostEqual(ag.onoff, 100 * (10 / 70) + 40.0, places=6)
        self.assertNotAlmostEqual(a.onoff, ag.onoff)

    def test_both_sides_are_published_and_the_thinner_one_decides(self):
        out, _, _ = self.B.onoff_table("S", self.pg)
        ing, _, _ = self.B.onoff_table("S", self.pg, gt=True)
        self.assertEqual((out.loc["a"].on_poss, out.loc["a"].off_poss, out.loc["a"].oo_n), (60, 20, 20))
        self.assertEqual((ing.loc["a"].on_poss, ing.loc["a"].off_poss, ing.loc["a"].oo_n), (70, 25, 25))
        self.assertEqual(out.loc["b"].oo_n, 20)

    def test_the_settle_point_is_measured_and_registered(self):
        import config as C
        self.assertGreater(C.ONOFF_SETTLE["onoff"], 1000)
        s = {x.key: x for x in C.STATS}
        self.assertEqual(s["onoff"].n, "oo_n")
        self.assertEqual(s["onoff_luck"].n, "oo_n")
        self.assertTrue(os.path.exists(os.path.join(HERE, "audit", "onoff-settle.json")))


if __name__ == "__main__":
    unittest.main()
