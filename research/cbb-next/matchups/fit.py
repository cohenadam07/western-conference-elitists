"""
How far to believe what a defense has done to each position so far, and what believing it is worth.
Every night after Feb 1 is forecast from the nights before it three ways: the man's usual; his usual x what the defense did to everybody; and x what it did
to his position beyond that. How hard to pull the last two toward "no different" is picked on 2009-10 to 2020-21 and scored on 2021-22 to 2025-26.
    python3 fit.py      about 3 minutes. Writes pipeline/college/seed/next/matchups.json.gz and fit.json
"""
import os, sys, json
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "../../../pipeline/college"))
import next_data as D
import next_matchups as X
import numpy as np, pandas as pd

ST = [*X.STATS, "fg3a", "ts"]
GRID = [.5, 1, 2, 4, 8, 16, 32, 64, 1e9]            # in games' worth of what is expected of everybody (all), or of the position


def one(s):
    p = X.panel(s); early = (p.date < pd.Timestamp(f"{D.year(s) + 1}-02-01")).values; out = {}
    for st in ST:
        y, w = X.value(p, st); F0 = X.fit(p, st, early); us, op, site, P, O = F0
        seen = np.bincount(P, np.where(early, 1, 0))[P] >= 6; late = ~early & seen & (us[P] > 0) & (w > 0)
        e = np.where(early, w * us[P], 0); g = e.sum() / p[early].groupby(["gid", "opponent_id"]).ngroups; gp = np.array([e[(p.pos == q).values].sum() for q in X.POS]) * g / e.sum()
        base = us[P] * (1 + site * p.site.values); ps = p.pos.map(X.POS.index).values; r = {"n": late.sum(), "g": g, "gp": gp.tolist()}
        sse = lambda f: np.bincount(ps[late], w[late] * (y[late] - f[late]) ** 2, 4)             # noqa: E731
        r["usual"] = sse(base); r["w"] = np.bincount(ps[late], w[late], 4)
        for ko in GRID:
            F = X.fit(p, st, early, ko * g); b = F[0][P] * F[1][O] * (1 + F[2] * p.site.values); r["all", ko] = sse(b)
            if ko in (2, 4, 8, 16):
                for kt in GRID:
                    t, _ = X.by_position(p, st, F, early, kt * gp); r["pos", ko, kt] = sse(b * t[O, ps])
        out[st] = r
    print(s, len(p), flush=True); return s, out


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: R = dict(ex.map(one, [s for s in D.SEASONS if s != D.NOW]))
    old, new = [s for s in R if s < "2021"], [s for s in R if s >= "2021"]; seed, res = {"season": D.NOW}, {}
    for st in ST:
        tot = lambda S, k: sum(R[s][st][k] for s in S)                                            # noqa: E731
        ko = min(GRID, key=lambda k: tot(old, ("all", k)).sum()); kj = min((2, 4, 8, 16), key=lambda k: abs(np.log(k / ko)))
        kt = [min(GRID, key=lambda k: tot(old, ("pos", kj, k))[i]) for i in range(4)]
        g, gp = np.mean([R[s][st]["g"] for s in old]), np.mean([R[s][st]["gp"] for s in old], 0)
        if st != "fg3a": seed[st] = dict(all=round(float(ko * g), 3), pos=[round(float(min(k, 1e6) * v), 3) for k, v in zip(kt, gp)])
        u, a = tot(new, "usual"), tot(new, ("all", kj)); t = np.array([tot(new, ("pos", kj, kt[i]))[i] for i in range(4)])
        by = [sum(R[s][st]["pos", kj, kt[i]][i] - R[s][st]["all", kj][i] for i in range(4)) / R[s][st]["all", kj].sum() * 100 for s in new]
        res[st] = dict(pull_all=ko, pull_pos=dict(zip(X.POS, kt)), nights=int(sum(R[s][st]["n"] for s in new)), usual_to_all_pct=round(100 * (a.sum() / u.sum() - 1), 2), all_to_pos_pct=round(100 * (t.sum() / a.sum() - 1), 3), by_pos_pct=dict(zip(X.POS, np.round(100 * (t / a - 1), 3).tolist())), by_season_pct=np.round(by, 3).tolist())
        print(st, res[st])
    json.dump(res, open(os.path.join(HERE, "fit.json"), "w"), indent=1)
    open(os.path.join(HERE, "../../../pipeline/college/seed/next/matchups.json.gz"), "wb").write(D.pack(seed)); print(seed)
