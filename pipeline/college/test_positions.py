"""
The position rules (positions.py), through the code the nightly run and the full build call: apply_cuts and relabel.

    python3 pipeline/college/test_positions.py       (npm run check:cbb-positions)

The scales and cuts are the published ones (positions/report.json on the cbb-bundles branch, Dec 24 2026). The
players' lines are the published 2026-27 table's through December 23, 2026, garbage time in. A second calculation,
`by_hand` below, works the score out from the docstring's formula without positions.py.
"""
import gzip
import json
import os
import re
import sys
import tempfile
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import positions as P  # noqa: E402

CUTS = {"box_mean": 2.6246855663938065, "box_sd": 0.5399897560151569, "ht_mean": 77.46676363636364, "ht_sd": 3.336186621365949,
        "trb_center": 15.17067954034107, "cut_guard_wing": -0.40129281568486913, "cut_wing_big": 0.6874392827526792}


def man(eid, listed, ht, trb, ast, stl, blk, pf, poss):
    est = 2.130 + 8.668 * trb / 100 - 2.486 * stl / 100 + 0.992 * pf - 3.536 * ast / 100 + 1.667 * blk / 100
    return dict(eid=eid, listed=listed, ht=ht, trb=trb, est_raw=est, poss=poss, name=eid)


HOLT = man("5142722", "G", 77.0, 13.78476, 9.16, 4.42, 0.88, 0.0484, 710)


def by_hand(m):
    """The score from the published formula, one man at a time."""
    zb = (m["est_raw"] - 2.6246856) / 0.5399898
    zh = (m["ht"] - 77.4667636) / 3.3361866
    listed = {"G": -1.0, "F": 0.6, "C": 1.5}[m["listed"]]
    trust = m["poss"] / (m["poss"] + 300)
    return 0.5 * (trust * zb + (1 - trust) * zh) + 0.3 * zh + 0.2 * listed


class Rules(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.was = (P.OUT, P.frame)
        P.OUT = self.dir.name
        json.dump(CUTS, open(os.path.join(P.OUT, "report.json"), "w"))

    def tearDown(self):
        P.OUT, P.frame = self.was
        self.dir.cleanup()

    def run_season(self, men, how="apply_cuts", last=None):
        P.frame = lambda season: pd.DataFrame(men)
        if last:
            json.dump(last, open(os.path.join(P.OUT, "2025-26.json"), "w"))
        if how == "apply_cuts":
            P.apply_cuts("2026-27", log=lambda m: None)
        else:
            P.relabel(["2026-27"], log=lambda m: None)
        return json.load(open(os.path.join(P.OUT, "2026-27.json")))

    def test_holt_scores_as_a_wing_and_is_a_guard(self):
        self.assertAlmostEqual(by_hand(HOLT), -0.05, places=2)          # the site's own score that day
        for how in ("apply_cuts", "relabel"):
            self.assertEqual(self.run_season([HOLT], how)["5142722"], [-0.05, "Guard"], how)

    def test_the_line_is_6_5(self):
        men = [dict(HOLT, eid="65"), dict(HOLT, eid="66", ht=78.0), dict(HOLT, eid="fwd", listed="F"), dict(HOLT, eid="none", ht=float("nan"))]
        out = self.run_season(men)
        self.assertEqual({e: v[1] for e, v in out.items()}, {"65": "Guard", "66": "Wing", "fwd": "Wing", "none": "Wing"})
        for m in men[:3]:
            self.assertAlmostEqual(out[m["eid"]][0], by_hand(m), delta=0.0051)

    def test_every_guard_listing_counts(self):
        out = self.run_season([dict(HOLT, eid=x, listed=x) for x in ("G", "PG", "SG", "SF")])
        self.assertEqual({e: v[1] for e, v in out.items()}, {"G": "Guard", "PG": "Guard", "SG": "Guard", "SF": "Wing"})

    def test_a_big_is_still_a_big(self):
        big = man("big", "F", 80.0, 17.0, 32.0, 2.0, 2.0, 0.04, 900)    # a passing big: the size rule's case
        self.assertLess(by_hand(big), CUTS["cut_wing_big"])
        self.assertEqual(self.run_season([big])["big"][1], "Big")

    def test_a_thin_sample_cannot_carry_wing_over_the_rule(self):
        """Last season's file still says Wing until it is relabelled: the nightly run must not bring that back."""
        thin = dict(HOLT, poss=120)
        tall = dict(HOLT, eid="tall", ht=78.0, poss=120)
        out = self.run_season([thin, tall], last={"5142722": [0.0, "Wing"], "tall": [0.8, "Big"]})
        self.assertEqual(out["5142722"][1], "Guard")
        self.assertEqual(out["tall"][1], "Big", "everyone else still keeps last season's on a thin sample")

    def test_the_gate_stops_a_publish(self):
        pub, was = os.path.join(self.dir.name, "public"), P.CC.HOME
        os.makedirs(os.path.join(pub, "cbb", "s")), os.makedirs(os.path.join(self.dir.name, "identity"))
        json.dump({"a": {"listed": "G"}, "b": {"listed": "G"}, "c": {"listed": "F"}}, open(os.path.join(self.dir.name, "identity", "2026-27.json"), "w"))

        def publish(pos_a, extra=()):
            rows = [["a", "A", 77.0, pos_a], ["b", "B", 78.0, "Wing"], ["c", "C", 76.0, "Wing"], *extra]
            with gzip.open(os.path.join(pub, "cbb", "s", "2026-27.json.gz"), "wt") as fh:
                json.dump({"cols": ["id", "name", "ht", "pos"], "players": rows}, fh)
            return P.gate(["2026-27"], pub)

        try:
            P.CC.HOME = self.dir.name
            self.assertEqual(publish("Guard"), [])
            self.assertEqual(len(publish("Wing")), 1)
            self.assertEqual(len(publish("Guard", [["x", "X", 75.0, "Guard"]])), 1, "a listing file that is mostly missing is not a pass")
        finally:
            P.CC.HOME = was

    def test_the_page_says_what_the_code_does(self):
        t = open(os.path.join(HERE, "..", "..", "public", "college-basketball-savant.html"), encoding="utf-8").read()
        note = re.search(r"function posNote\(\)\{.*?\n", t).group(0)
        for k, words in (("box", "box score"), ("height", "height"), ("listed", "ESPN listing")):
            self.assertIn(f"his {words} ({round(100 * P.WEIGHTS[k])}%)", note)
        feet = lambda n: f"{n // 12}′{n % 12}″"  # noqa: E731
        self.assertIn(f"guard who is {feet(P.GUARD_MAX_HT)} or shorter is always a Guard", note)
        self.assertIn(f"forward or center who is {feet(P.BIG_MIN_HT)} or taller", note)
        self.assertEqual(t.count("+posNote()"), 2, "on the player card and under the All-Savant Teams")


if __name__ == "__main__":
    unittest.main(verbosity=1)
