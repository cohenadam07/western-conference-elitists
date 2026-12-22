"""B113: how many possessions on the thinner side (on or off the floor) on/off needs before it means
something. Split-half: each season's clean games split in two by game id; on/off per player in each
half; reliability r of half A vs half B in bins of the thinner side; fit r(n) = n / (n + k) by least
squares over the bins, weighted by players. k is where reliability reaches 0.5, the same meaning as a
settle point. Output JSON on stdout."""
import sys, os, json, hashlib
import numpy as np, pandas as pd
sys.path.insert(0, sys.argv[1])
import aggregate as A, build as B
out = {}
pairs = []
for s in sys.argv[2:]:
    pg = A.frame(s)
    gids = sorted(set(pg.gid))
    half = {g: int(hashlib.md5(str(g).encode()).hexdigest(), 16) % 2 for g in gids}
    res = []
    for h in (0, 1):
        sub = pg[pg.gid.map(half) == h]
        oo, _, _ = B.onoff_table(s, sub)
        res.append(oo)
    a, b = res
    j = a.join(b, lsuffix="_a", rsuffix="_b", how="inner").dropna(subset=["onoff_a", "onoff_b", "oo_n_a", "oo_n_b"])
    j["n"] = j[["oo_n_a", "oo_n_b"]].min(axis=1)
    j["season"] = s
    pairs.append(j)
J = pd.concat(pairs)
edges = [0, 25, 50, 75, 100, 150, 200, 300, 400, 600, 900, 5000]
bins = []
for lo, hi in zip(edges[:-1], edges[1:]):
    x = J[(J.n >= lo) & (J.n < hi)]
    if len(x) < 30:
        continue
    for key in ("onoff", "onoff_luck"):
        r = float(np.corrcoef(x[key + "_a"], x[key + "_b"])[0, 1])
        bins.append(dict(key=key, lo=lo, hi=hi, n_mean=float(x.n.mean()), players=int(len(x)), r=round(r, 3)))
for key in ("onoff", "onoff_luck"):
    bb = [b for b in bins if b["key"] == key]
    grid = np.arange(10, 40001, 10)
    def loss(k):
        return sum(b["players"] * (b["r"] - b["n_mean"] / (b["n_mean"] + k)) ** 2 for b in bb)
    k = int(grid[np.argmin([loss(k) for k in grid])])
    x = J[J.n >= 50]
    rh = float(np.corrcoef(x[key + "_a"], x[key + "_b"])[0, 1]); nh = float(x.n.mean())
    out[key] = dict(k=k, bins=bb, pooled=dict(r_half=round(rh, 3), n_half_mean=round(nh, 1), k=round(nh * (1 - rh) / rh) if rh > 0 else None, players=int(len(x))))
out["pairs"] = int(len(J))
out["seasons"] = sys.argv[2:]
print(json.dumps(out, indent=1))
