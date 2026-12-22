"""
tests_blend.py: the title model's weight on the preseason projection moves smoothly (B460). Seconds; no network.

    python3 tests_blend.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ast  # noqa: E402

# the one function under test, read out of titles.py: importing the module loads every season's games
SRC = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'titles.py')).read()
FN = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == 'average_weights')
NS = {'np': np}
exec(compile(ast.Module([FN], []), 'titles.py', 'exec'), NS)
avg = NS['average_weights']
GRID = [(1.0, w) for w in (0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75)]


def seasons(totals, n=20):
    return [{c: t / n for c, t in zip(GRID, totals)}] * n


class Blend(unittest.TestCase):
    def test_a_near_tie_no_longer_flips(self):
        """The scores before 2003-04, where no weight and a quarter were a quarter of a point apart: pushed either way, the weight
        moves under 0.02. The best single point went from 0 to 0.25."""
        t = np.array([0.0, 0.073, 0.249, 1.569, 3.529, 6.531, 10.752])
        a, b = avg(GRID, seasons(t)), avg(GRID, seasons(t + [0.15, 0, -0.15, 0, 0, 0, 0]))
        self.assertAlmostEqual(a[1], 0.137, delta=0.001)
        self.assertLess(abs(a[1] - b[1]), 0.02)

    def test_a_clear_winner_is_taken(self):
        self.assertAlmostEqual(avg(GRID, seasons([30, 30, 0, 30, 30, 30, 30]))[1], 0.25, places=3)

    def test_few_seasons(self):
        self.assertEqual(avg(GRID, seasons([9, 0, 0, 0, 0, 0, 0], 4)), GRID[0])


if __name__ == '__main__':
    unittest.main()
