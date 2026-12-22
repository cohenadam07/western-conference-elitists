"""3-year RAPM: weight recent seasons more? Each window fit with its own CV penalties, scored on the NEXT season's lineups."""
import sys, numpy as np, pandas as pd
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching")
import rapm as RP
rows = []
for end in ["2008-09", "2011-12", "2014-15", "2017-18", "2020-21", "2023-24"]:
    y = int(end[:4]); nxt = f"{y + 1}-{str(y + 2)[2:]}"
    k3, kft = RP.settle_k(); kept, _ = RP.gate(nxt, RP.load_games(nxt)); pct, l3, lf = RP.shooters(kept, k3, kft)
    Rt, _ = RP.frame(kept, pct, l3, lf, season=nxt); Dt = RP.Design(Rt)
    Hn = Dt.X[:, 2 * Dt.n].toarray().ravel()
    Z = np.c_[np.ones(len(Dt.y)), Hn]; bz = np.linalg.solve((Z * Dt.w[:, None]).T @ Z, (Z * Dt.w[:, None]).T @ Dt.y)
    base = Dt.y - Z @ bz
    mse0 = float(np.average(base ** 2, weights=Dt.w))
    for decay in (1.0, 0.75, 0.5, 0.35):
        D, rep = RP.window_design(end, decay)
        cv = RP.cross_validate(D, grid=RP.GRID3_O, grid_d=RP.GRID3_D)
        lo, ld = min(cv, key=cv.get)
        F = RP.fit(D, lo, ld)
        o = dict(zip(D.ids, F["o"])); d = dict(zip(D.ids, F["d"]))
        lin = np.array([sum(o.get(p, 0.0) for p in r[0]) - sum(d.get(p, 0.0) for p in r[1]) for r in Rt])
        Z2 = np.c_[np.ones(len(lin)), Hn]; resid = Dt.y - lin
        bz2 = np.linalg.solve((Z2 * Dt.w[:, None]).T @ Z2, (Z2 * Dt.w[:, None]).T @ resid)
        mse = float(np.average((resid - Z2 @ bz2) ** 2, weights=Dt.w))
        r = dict(window=end, next=nxt, decay=decay, lam_o=lo, lam_d=ld, gain=round(mse0 - mse, 2))
        rows.append(r); print(r, flush=True)
df = pd.DataFrame(rows)
print(df.pivot(index="window", columns="decay", values="gain").to_string())
print(df.groupby("decay").gain.mean().round(2).to_string())
