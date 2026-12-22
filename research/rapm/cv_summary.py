import json, os, sys, numpy as np, pandas as pd
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching")
import rapm as RP
rows = []
for s in sys.argv[1:]:
    info = json.load(open(os.path.join(RP.OUT, "fit", f"{s}.json")))
    cv = {tuple(map(float, k.split(","))): v for k, v in info["cv"].items()}
    k3, kft = RP.settle_k(); g, _ = RP.gate(s, RP.load_games(s)); pct, l3, lf = RP.shooters(g, k3, kft)
    R, _ = RP.frame(g, pct, l3, lf); D = RP.Design(R)
    base = RP.cross_validate(D, grid=[1e12])[(1e12, 1e12)]          # intercept and home only
    lo, ld, l1 = info["lam_o"], info["lam_d"], info["lam_single"]
    best2, best1 = cv[(lo, ld)], cv[(l1, l1)]
    gain = base - best2
    G = sorted({a for a, _ in cv})
    half = max(x for x in G if x <= l1 / 2) if any(x <= l1 / 2 for x in G) else G[0]
    dbl = min(x for x in G if x >= l1 * 2)
    rows.append(dict(season=s, lam_o=lo, lam_d=ld, lam_single=l1,
                     gain_rmse=round(float(np.sqrt(base) - np.sqrt(best2)), 3),
                     separate_vs_single_pct=round(100 * (best1 - best2) / gain, 1),
                     at_half_pct=round(100 * (cv[(half, half)] - best1) / gain, 1), half=half,
                     at_double_pct=round(100 * (cv[(dbl, dbl)] - best1) / gain, 1), dbl=dbl))
print(pd.DataFrame(rows).to_string(index=False))
