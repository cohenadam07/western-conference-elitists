"""A value's percentile in a pool, as the CBB card prints it (public/savant-cbb.js pct). Its own module so the
offline checks can import it without build.py's model dependencies (scipy is not in bug-checks.yml)."""
import math

import numpy as np


def pct(values, v, lower=False):
    if v is None:
        return None
    a = np.array([x for x in values if x is not None], float)
    if not len(a):
        return None
    less = (a < v).sum()
    eq = (a == v).sum()
    p = 100 * (less + 0.5 * eq) / len(a)
    # 1..99, halves rounded up like Math.round, not to even (B49: career views printed "100th")
    return max(1, min(99, int(math.floor((100 - p if lower else p) + 0.5))))
