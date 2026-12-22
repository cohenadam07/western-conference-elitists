"""3-year RAPM's penalty, on a wider grid than pooled_penalty.py, and whether the choice matters: the held-out
error by game folds, and how well each pair's ratings from the first half of a season (with the two seasons
before) predict the second half's stints, for the approved pair and the ones the folds like best.

    python3 research/rapm/penalty3.py > research/rapm/penalty3.txt
"""
import sys
import numpy as np
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching"); sys.path.insert(0, "research/rapm")
import rapm as RP, variants as V

O, Dd = [250, 500, 750, 1000, 1500], [500, 1000, 1500, 2000, 3000]
tot, best, base = {}, [], 0.0
for y in range(2005, 2026):
    D, _ = RP.window_design(RP.label(y), RP.DECAY)
    sse = RP.cross_validate(D, grid=O, grid_d=Dd)
    best.append(min(sse, key=sse.get))
    for k, v in sse.items():
        tot[k] = tot.get(k, 0.0) + v
n, m = len(best), min(tot, key=tot.get)
print(f"3-year RAPM, {n} seasons: lowest pooled held-out error at O {m[0]} / D {m[1]}, {tot[m] / n:.1f} per possession")
for d in Dd:
    print("   D %5d: " % d + "  ".join(f"O {o} {100 * (tot[(o, d)] / tot[m] - 1):8.5f}%" for o in O))
print("   (percent above the best; per season picks:", {k: best.count(k) for k in sorted(set(best))}, ")", flush=True)

pairs = [m, (1000, 2000), (1500, 3000), (2000, 4000), (3000, 6000)]
pairs = list(dict.fromkeys(pairs))
acc = {p: [] for p in pairs}
gap = []
for y in range(2005, 2026):
    kept = {a: RP.gate(RP.label(y - a), RP.load_games(RP.label(y - a)))[0] for a in (2, 1, 0)}
    dates = sorted(g["date"] for g in kept[0]); cut = dates[len(dates) // 2]
    R = V.rows_of(RP.label(y - 2), kept[2], 0.25) + V.rows_of(RP.label(y - 1), kept[1], 0.5) + V.rows_of(RP.label(y), [g for g in kept[0] if g["date"] < cut])
    S2 = V.targets(V.rows_of(RP.label(y), [g for g in kept[0] if g["date"] >= cut]))
    H = np.array([s[2] for s in S2]); w = np.array([s[5] for s in S2]); raw = np.array([s[3] for s in S2])
    D = RP.Design(R); A, b, _ = D.normal(); at = {p: i for i, p in enumerate(D.ids)}; rate = {}
    for p in pairs:
        beta = RP.solve(A, b, RP.penalty(D.n, *p)); r = rate[p] = beta[:D.n] + beta[D.n:2 * D.n]
        f = lambda five: sum(r[at[q]] for q in five if q in at)  # noqa: E731
        acc[p].append(V.wcorr(np.array([f(s[0]) - f(s[1]) for s in S2]) + 2 * beta[2 * D.n] * H, raw, w))
    gap.append(np.corrcoef(rate[m], rate[(1500, 3000)])[0, 1])
print("\nfirst half + two seasons before -> second half's raw stint margins (weighted correlation, mean of", len(gap), "seasons)")
ref = np.array(acc[(1500, 3000)])
for p in pairs:
    x = np.array(acc[p]); d = x - ref
    print(f"   O {p[0]} / D {p[1]}: {x.mean():.4f}" + ("   the approved pair" if p == (1500, 3000) else f"   {d.mean():+.4f} against the approved pair (se {d.std(ddof=1) / len(d) ** .5:.4f}), better in {int((d > 0).sum())} of {len(d)}"))
print(f"\nplayers' ratings under O {m[0]} / D {m[1]} and under the approved pair correlate {np.mean(gap):.4f}")
