"""test_b310_b321.py — the CBB Savant bugs of Dec 22 2026 (B310 to B321).

    python3 -W ignore pipeline/college/test_b310_b321.py

No network and no season tables. Small made-up games run through the real functions, and a few real box scores written
out where the case is one ESPN game; each test says which.
"""
import contextlib
import gzip
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import context as CX  # noqa: E402


def gz(path):
    return json.loads(gzip.decompress(open(path + ".gz", "rb").read()))


# ---------------------------------------------------------------- play context: made-up games, the real build
def poss(gid, team, n, pts, kind="dreb", pbp_ok=1, **over):
    """n possessions of `team`, each worth `pts`, all in transition (first action 4 seconds in)."""
    row = dict(gid=gid, lineup_ok=0, team=team, period=1, start=600.0, end=590.0, kind=kind, ato=0, pts=pts, g=0, clutch=0, margin=0,
               five=[], dfive=[], first=596.0, first_kind="fga", ato_by=0, tv=1, pbp_ok=pbp_ok)
    return [dict(row, **over) for _ in range(n)]


def shot(gid, team, opp, eid, n, made=1):
    return [dict(gid=gid, team=team, opp=opp, eid=eid, x=25.0, y=5.0, made=made, three=0, g=0, clutch=0, ato=0, ato_by=0, tv=1, t_in=5.0) for _ in range(n)]


def context(shots, plog, games):
    """context.build over these rows -> a reader of the files it wrote."""
    out = tempfile.mkdtemp()
    G = pd.DataFrame([dict(gid=g, date=d, home=h, away=a, non_d1=n, pbp_ok=ok) for g, d, h, a, n, ok in games])
    os.makedirs(os.path.join(out, "cbb", "teams"))
    with gzip.open(os.path.join(out, "cbb", "teams", "2026-27.json.gz"), "wt") as fh:
        json.dump({"teams": [{"id": "A"}, {"id": "B"}]}, fh)
    with mock.patch.object(CX, "load", lambda s: (pd.DataFrame(shots), pd.DataFrame(plog), [], G)), mock.patch.object(CX, "left_out", lambda *a: None):
        CX.build("2026-27", out, log=lambda m: None)
    return lambda *p: gz(os.path.join(out, "cbb", *p))


class B318(unittest.TestCase):
    """The charts take shots only from games whose play-by-play passed."""

    def setUp(self):
        self.read = context(shot("ok", "A", "B", "king", 10) + shot("twice", "A", "B", "king", 29) + shot("ok", "B", "A", "foe", 4),
                            poss("ok", "A", 20, 1) + poss("ok", "B", 20, 1),
                            [("ok", "2026-11-10", "A", "B", 0, True), ("twice", "2026-11-14", "A", "B", 0, False)])

    def test_a_failed_game_s_shots_are_in_no_chart(self):
        d = self.read("ctx", "2026-27", "A.json")
        self.assertEqual(d["players"]["king"]["fga"], 10)                 # 39 before
        self.assertEqual(sum(b[2] for b in d["players"]["king"]["shots"]), 10)
        self.assertEqual(sum(b[2] for b in d["shots"]["own"]), 10)
        self.assertEqual(sum(v[0] for v in d["clock"]["own"].values()), 10)
        self.assertEqual(sum(b[2] for b in self.read("ctx", "2026-27", "B.json")["shots"]["opp"]), 10)

    def test_nor_in_the_d1_average(self):
        self.assertEqual(sum(b[2] for b in self.read("ctx", "2026-27", "league.json")["bins"]), 14)


if __name__ == "__main__":
    unittest.main(verbosity=1)
