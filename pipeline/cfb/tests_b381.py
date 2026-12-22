"""College football plays: what a play gained, and who it belongs to (Dec 2026, B381 on).

    python3 pipeline/cfb/tests_b381.py

Every play below is made up, written the way ESPN writes them, unless a line says it is real.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ["CFB_HOME"] = tempfile.mkdtemp(prefix="cfb-tests-")
sys.path[0] = str(Path(__file__).resolve().parents[2])      # not this folder: its numbers.py would hide Python's own

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pipeline.cfb import plays as P  # noqa: E402
from pipeline.cfb import teamgame as T  # noqa: E402

FLAGS = ["f_rush", "f_pass", "f_comp", "f_att", "f_sack", "f_int", "f_fum", "f_fum_lost", "f_kneel", "f_pen_noplay"]


def frame(rows):
    """Raw plays, as both routes hand them to plays.finish(). Each row overrides a 3rd and 8 at midfield."""
    out = []
    for i, r in enumerate(dict(r) for r in rows):
        x = dict(game_id=1, play_id=i + 1, season=2026, week=1, season_type=2, period=1, half=1, off=10.0, deff=20.0,
                 down=3.0, dist=8.0, ytg=50.0, ptype="Rush", text="", yards=0)
        x.update({f: False for f in FLAGS})
        for f in r.pop("flags", ()):
            x["f_" + f] = True
        x.update(r)
        out.append(x)
    return pd.DataFrame(out)


def finished(rows):
    d = P.finish(frame(rows))
    d["sc"] = T.scrimmage(d)
    d["is_pass"], d["is_rush"] = d.sc & (d.cat == "pass"), d.sc & (d.cat == "rush")
    return d


PICK = dict(ptype="Pass Interception Return", yards=26, flags=("pass", "att", "int"),
            text="#7 A.One pass intercepted by #4 B.Two at HOM30 #4 B.Two return 26 yards to the AWY44")
MISS = dict(ptype="Pass Incompletion", yards=15, flags=("pass", "att"),
            text="A One pass incomplete to C Three for a 1ST down HOME Penalty, personal foul (15 Yards) to the Home 35")
CATCH = dict(ptype="Pass Reception", yards=22, flags=("pass", "att", "comp"), text="A One pass complete to C Three for 22 yds for a 1ST down")
RUN = dict(ptype="Rush", yards=9, flags=("rush",), text="D Four run for 9 yds for a 1ST down")


class Gains(unittest.TestCase):
    def test_an_interception_return_is_not_the_offence_gaining_yards(self):
        d = finished([PICK, MISS, CATCH, RUN])
        self.assertEqual(d.yards.tolist(), [0, 0, 22, 9])
        self.assertEqual(d.stat_yards.tolist(), [26, 15, 22, 9])           # ESPN's own number is kept beside it

    def test_a_turnover_is_no_conversion_and_no_explosive_play(self):
        lost = dict(ptype="Fumble Recovery (Opponent)", yards=20, flags=("pass", "att", "comp", "fum", "fum_lost"),
                    text="A One pass complete to C Three for 20 yds C Three fumbled, recovered by AWY B Two")
        d = T.outcomes(finished([PICK, lost, CATCH, RUN]))
        self.assertEqual(d.third.tolist(), [True] * 4)
        self.assertEqual(d.third_conv.tolist(), [False, False, True, True])
        self.assertEqual(d.expl.tolist(), [False, False, True, False])

    def test_an_impossible_gain_is_left_out_not_guessed(self):
        d = finished([dict(RUN, yards=561)])
        self.assertTrue(np.isnan(d.yards[0]))
        # real: the penalty on UConn's incompletion at Virginia, Sep 16 2017, was typed as 11,131 yards
        self.assertEqual(finished([dict(MISS, yards=11131)]).yards[0], 0)

    def test_the_gate_stops_a_season_whose_yards_changed_meaning(self):
        d = finished([PICK, MISS, CATCH, RUN] * 50)
        self.assertEqual(P.check_gains(d, 2026), 0)
        with self.assertRaises(SystemExit):
            P.check_gains(d.assign(yards=d.stat_yards), 2026)
        with self.assertRaises(SystemExit):
            P.check_gains(d.assign(ytg=5.0), 2026)                         # most plays longer than the field


if __name__ == "__main__":
    unittest.main(verbosity=1)
