"""One penalty pair for every season: held-out error by game folds, summed over all seasons (Dec 2026 stints).

    python3 research/rapm/pooled_penalty.py     -> printed, and research/rapm/pooled_penalty.txt by redirect
"""
import sys
import numpy as np
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching")
import rapm as RP

O, Dd = [1000, 1500, 2000, 3000], [2000, 3000, 4000, 6000]
lab = lambda y: f"{y}-{str(y + 1)[2:]}"
for kind, y0 in (("season", 2003), ("3-year", 2005)):
    tot, best = {}, []
    for y in range(y0, 2026):
        if kind == "season":
            k3, kft = RP.settle_k(); kept, _ = RP.gate(lab(y), RP.load_games(lab(y)))
            pct, a, b = RP.shooters(kept, k3, kft)
            D = RP.Design(RP.frame(kept, pct, a, b, season=lab(y))[0])
        else:
            D, _ = RP.window_design(lab(y), 0.5)
        sse = RP.cross_validate(D, grid=O, grid_d=Dd)
        lo = min(sse, key=sse.get); best.append(lo)
        for k, v in sse.items():
            tot[k] = tot.get(k, 0.0) + v
    n = len(best); m = min(tot, key=tot.get)
    print(f"{kind} RAPM, {n} seasons: lowest pooled held-out error at O {m[0]} / D {m[1]}", flush=True)
    for d in Dd:
        print("   D %5d: " % d + "  ".join(f"O {o} {1000 * (tot[(o, d)] - tot[m]) / n:7.3f}" for o in O))
    print("   (mean squared error above the best, in thousandths; per season picks:", {k: best.count(k) for k in sorted(set(best))}, ")", flush=True)
