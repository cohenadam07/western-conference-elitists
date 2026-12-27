"""test_rating_proof.py: "Why it matters" (rating_proof.py) on made-up teams whose answers are worked by hand.

    python3 -W ignore test_rating_proof.py        a second, no data needed
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rating_proof as P  # noqa: E402


def men(rows):
    return pd.DataFrame(rows, columns=["id", "team", "poss", "ppg"]).set_index("id")


class ByHand(unittest.TestCase):
    def setUp(self):
        self.before = men([("a", "1", 100.0, 20.0), ("b", "2", 100.0, 10.0), ("c", "2", 200.0, 0.0)])        # 7.5 a game by possessions
        self.rating = pd.Series({"a": 8.0, "b": 2.0, "c": -4.0})
        self.now = men([("a", "1", 300.0, 1.0), ("b", "1", 100.0, 1.0), ("new", "1", 100.0, 30.0), ("c", "2", 50.0, 1.0)])
        self.nets = {"1": (10.0, "One"), "2": (-5.0, "Two")}

    def test_a_team_is_its_men_from_last_season(self):
        """Team 1: 60% a at 8, 20% b at 2, 20% a man with no season. Five men of that: 5 x (4.8 + 0.4) = 26."""
        t = P.table(self.before, self.now, self.rating, self.nets, self.nets).set_index("t")
        self.assertAlmostEqual(t.rating["1"], 26.0)
        self.assertAlmostEqual(t.points["1"], 5 * (.6 * 12.5 + .2 * 2.5))
        self.assertAlmostEqual(t.new["1"], .2)
        self.assertAlmostEqual(t.moved["1"], .2)         # b came from team 2
        self.assertAlmostEqual(t.rating["2"], -20.0)

    def test_this_season_never_reaches_the_guess(self):
        a = P.table(self.before, self.now, self.rating, self.nets, self.nets)
        b = P.table(self.before, self.now.assign(ppg=99.0), self.rating, self.nets, {k: (v[0] + 50, v[1]) for k, v in self.nets.items()})
        for k in ("rating", "points", "team", "new"):
            self.assertEqual(a[k].tolist(), b[k].tolist())

    def test_a_program_new_to_d1_is_left_out(self):
        self.assertEqual(P.table(self.before, self.now, self.rating, {"1": (10.0, "One")}, self.nets).t.tolist(), ["1"])

    def test_pairs(self):
        """Of three teams at 10, 0 and -10, guessed 5, 7 and -3: two pairs right of three. A tie is half."""
        self.assertEqual(P.right(np.array([5., 7., -3.]), np.array([10., 0., -10.])), (2.0, 3))
        self.assertEqual(P.right(np.array([5., 5.]), np.array([10., 0.])), (0.5, 1))

    def test_a_season_is_never_in_its_own_line(self):
        rng = np.random.default_rng(2)
        q = pd.concat([pd.DataFrame(dict(s=s, t=[str(i) for i in range(60)], rating=rng.normal(size=60), points=rng.normal(size=60), team=rng.normal(size=60), new=rng.uniform(size=60), moved=0.0, net=rng.normal(size=60))) for s in ("a", "b", "c")])
        x, _ = P.guesses(q)
        y, _ = P.guesses(q.assign(net=np.where(q.s == "a", 1000.0, q.net)))
        self.assertTrue(np.allclose(x.g_rating[x.s == "a"], y.g_rating[y.s == "a"]))
        self.assertFalse(np.allclose(x.g_rating[x.s == "b"], y.g_rating[y.s == "b"]))


class Gate(unittest.TestCase):
    def doc(self):
        n = 320
        return dict(net=list(range(n)), s=[0] * n, t=list(range(n)), new=[10] * n, moved=[0] * n, **{m: list(range(n)) for m in P.MEASURES}, judge={m: [5.0, 80.0] for m in P.MEASURES})

    def test_a_broken_file_is_refused(self):
        P.check(self.doc())
        for k, v in (("rating", [0]), ("net", [5000] * 320), ("new", [120] * 320), ("t", [1] * 320), ("judge", {m: [5.0, 40.0] for m in P.MEASURES})):
            with self.assertRaises(SystemExit, msg=k):
                P.check({**self.doc(), k: v})


if __name__ == "__main__":
    unittest.main()
