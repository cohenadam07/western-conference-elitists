"""1.7.0: how many possessions on the thinner side (on or off the floor) the on/off four factors and rim
protection need before they mean something. The same measurement as onoff_settle.py (B113): each season's
clean games split in two by game id, the stat per player in each half, the reliability of half A against
half B in bins of the thinner side, fitted to r(n) = n / (n + k). k is where reliability reaches 0.5. The
floors that blank a thin comparison are lifted for the halves, so every pair counts at its own size.

    python3 audit/court_settle.py <pipeline/college> 2024-25 2025-26 > audit/court-settle.json"""
import hashlib
import json
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, sys.argv[1])
import aggregate as A  # noqa: E402
import build as B  # noqa: E402
import config as C  # noqa: E402

B.OFF_FLOOR = B.RIM_OFF_FLOOR = 1
KEYS = list(B.COURT_FACTORS) + ["rim_fg", "rim_rate"]
EDGES = [25, 50, 75, 100, 150, 200, 300, 400, 600, 900, 5000]
start = {**{k: C.BY_KEY[k].start for k in B.COURT_FACTORS}, "rim_fg": C.BY_KEY["rimp_fg"].start, "rim_rate": C.BY_KEY["rimp_rate"].start}
pairs = []
for s in sys.argv[2:]:
    pg = A.frame(s)
    half = {g: int(hashlib.md5(str(g).encode()).hexdigest(), 16) % 2 for g in set(pg.gid)}
    res = []
    for h in (0, 1):
        sub = pg[pg.gid.map(half) == h]
        oo, _, _ = B.onoff_table(s, sub)
        x = oo[["oo_n"]].join(B.court_factors(s, sub))
        if s >= start["rim_fg"]:
            x = x.join(B.rim_protection(s, sub)[["rim_fg", "rim_rate"]])
        res.append(x.reindex(columns=["oo_n"] + KEYS))
    j = res[0].join(res[1], lsuffix="_a", rsuffix="_b", how="inner").dropna(subset=["oo_n_a", "oo_n_b"])
    j["n"] = j[["oo_n_a", "oo_n_b"]].min(axis=1)
    pairs.append(j)
J = pd.concat(pairs)
grid = np.arange(10, 40001, 10)
out = {}
for key in KEYS:
    x = J.dropna(subset=[key + "_a", key + "_b"])
    bb = []
    for lo, hi in zip(EDGES[:-1], EDGES[1:]):
        y = x[(x.n >= lo) & (x.n < hi)]
        if len(y) >= 30:
            bb.append(dict(lo=lo, hi=hi, n_mean=round(float(y.n.mean()), 1), players=int(len(y)), r=round(float(np.corrcoef(y[key + "_a"], y[key + "_b"])[0, 1]), 3)))
    loss = [sum(b["players"] * (b["r"] - b["n_mean"] / (b["n_mean"] + k)) ** 2 for b in bb) for k in grid]
    y = x[x.n >= 50]
    out[key] = dict(k=int(grid[int(np.argmin(loss))]), r_half=round(float(np.corrcoef(y[key + "_a"], y[key + "_b"])[0, 1]), 3), n_half_mean=round(float(y.n.mean()), 1), players=int(len(y)), bins=bb)
out["seasons"] = sys.argv[2:]
print(json.dumps(out, indent=1))
