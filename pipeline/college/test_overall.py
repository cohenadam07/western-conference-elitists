"""Tests for overall value (college_value.overall, position_worth.py): python3 -W ignore pipeline/college/test_overall.py"""
import json
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "basketball")]
import college_value as CV  # noqa: E402
import config as C  # noqa: E402
import position_worth as PW  # noqa: E402

WORTH = {"Guard": 0.0, "Wing": 0.5, "Forward": 1.0, "Center": 2.0}


class Overall(unittest.TestCase):
    def test_by_hand(self):
        # rates plus worth: 5, 2.5, 1, -1 (qualified) and 9 (not). 25th percentile of the four is 0.5.
        rate = np.array([5.0, 2.0, 0.0, -3.0, 9.0])
        pos = np.array(["Guard", "Wing", "Forward", "Center", "Guard"], dtype=object)
        v, repl = CV.overall(rate, pos, np.array([True, True, True, True, False]), np.array([1000.0, 1000, 500, 200, 100]), WORTH)
        self.assertAlmostEqual(repl, 0.5)
        np.testing.assert_allclose(v, [45.0, 20.0, 2.5, -3.0, 8.5])

    def test_no_position_is_no_value_not_zero(self):
        v, _ = CV.overall(np.array([1.0, 2.0]), np.array([None, "Guard"], dtype=object), np.array([False, True]), np.array([100.0, 100]), WORTH)
        self.assertTrue(np.isnan(v[0]))
        self.assertEqual(v[1], 0.0)

    def test_nobody_qualified_yet(self):
        v, repl = CV.overall(np.array([1.0]), np.array(["Wing"], dtype=object), np.array([False]), np.array([100.0]), WORTH)
        self.assertEqual((repl, v[0]), (0.0, 1.5))

    def test_the_frozen_worths_cover_every_position(self):
        w = json.load(open(PW.OUT))
        self.assertEqual(set(w["worth"]), set(CV.POSITIONS))
        self.assertEqual(w["worth"]["Guard"], 0.0)
        self.assertEqual(C.POOL["ovalue"], "all")


class Worth(unittest.TestCase):
    def test_a_known_worth_is_found_again(self):
        """Made-up games where a wing is worth 1, a forward 2, a center 3 and the rate counts 0.8."""
        rng = np.random.default_rng(7)
        data = []
        for g in range(400):
            home = rng.normal(0, 8)          # a game's own margin, which must not leak in
            for _ in range(12):
                x = np.r_[rng.normal(0, 6), rng.integers(-2, 3, 3)]
                data.append((x, home + 0.8 * x[0] + x[1:] @ [1, 2, 3] + rng.normal(0, 4), rng.uniform(1, 5), g))
        b, se = PW.fit(data, boot=60)
        np.testing.assert_allclose(b, [0.8, 1, 2, 3], atol=0.2)
        self.assertTrue((se > 0).all() and (se < 0.2).all())

    def test_rows_leaves_out_garbage_time_and_unknown_men(self):
        men = {str(k): ("Guard" if k % 5 else "Center", float(k)) for k in range(10)}

        def stretch(garbage=0, away=tuple("56789")):
            w = [0] * 34
            w[3], w[4], w[5], w[6], w[7], w[20], w[21] = list("01234"), list(away), garbage, 4, 6, 5, 5
            return w
        got = PW.rows(men, [["g", "h", "a", [stretch(), stretch(1), stretch(0, tuple("5678x"))]]], "s")
        self.assertEqual(len(got), 1)
        x, y, w, g = got[0]
        self.assertEqual(x, [10.0 - 35.0, 0, 0, 0])
        self.assertAlmostEqual(y, 100 * (6 / 4 - 1))
        self.assertAlmostEqual(w, 2 / (1 / 4 + 1 / 5))
        self.assertEqual(g, "s|g")


if __name__ == "__main__":
    unittest.main()
