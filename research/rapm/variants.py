"""The three comparisons Adam asked for on Nov 22 2026 and Module 4 left out: does RAPM predict lineups it
has not seen better with (a) every shot at league average, both sides, (b) no luck adjustment, or
(c) garbage time removed, than with the version chosen (shooters' own shrunk percentages, garbage kept)?

    python3 research/rapm/variants.py run 2005-06 2025-26     -> $RAPM_OUT/m4/variants_<season>.json
    python3 research/rapm/variants.py report

Each season is cut at its median date. A version is fit on the first half (season RAPM), or on it plus the
two seasons before (3-year RAPM, weights 0.5 and 0.25), and scored on the second half's stint margins by
possession-weighted correlation, home court out. Scored against the raw margin (what happened on the
scoreboard, so no version is graded on its own adjustment), the adjusted margin, and the raw margin with
garbage time left out.
"""
import json, os, sys
import numpy as np
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching")
import rapm as RP

M4 = os.path.join(RP.OUT, "m4"); os.makedirs(M4, exist_ok=True)
LAM = (1500, 3000)
VERS = {"chosen": ("c", False), "league rates": ("a", False), "unadjusted": ("raw", False), "no garbage": ("c", True)}
lab = lambda y: f"{y}-{str(y + 1)[2:]}"


def rows_of(season, games, w=1.0):
    k3, kft = RP.settle_k()
    pct, l3, lf = RP.shooters(games, k3, kft)
    return RP.frame(games, pct, l3, lf, weight=w, season=season)[0]


def targets(R):
    by = {}
    for r in R:
        by.setdefault(r[13], {})[r[14]] = r
    out = []
    for s in by.values():
        if 0 in s and 1 in s:
            h, a = s[0], s[1]
            m = lambda i: 100 * (h[i] / h[4] - a[i] / a[4])  # noqa: E731
            out.append((h[0], a[0], h[2], m(5), m(6), (h[4] + a[4]) / 2, h[9] or a[9]))
    return out


def fit(R, outcome, drop):
    D = RP.Design([r for r in R if not (drop and r[9])], outcome)
    F = RP.fit(D, *LAM)
    return {p: float(F["o"][i] + F["d"][i]) for i, p in enumerate(D.ids)}, F["home"]


def wcorr(x, y, w):
    x, y = x - np.average(x, weights=w), y - np.average(y, weights=w)
    return float((w * x * y).sum() / np.sqrt((w * x * x).sum() * (w * y * y).sum()))


def run(season):
    y = int(season[:4])
    kept = {a: RP.gate(lab(y - a), RP.load_games(lab(y - a)))[0] for a in (2, 1, 0)}
    dates = sorted(g["date"] for g in kept[0]); cut = dates[len(dates) // 2]
    R1 = rows_of(season, [g for g in kept[0] if g["date"] < cut])
    S2 = targets(rows_of(season, [g for g in kept[0] if g["date"] >= cut]))
    prior = rows_of(lab(y - 2), kept[2], 0.25) + rows_of(lab(y - 1), kept[1], 0.5)
    H = np.array([s[2] for s in S2]); w = np.array([s[5] for s in S2]); garb = np.array([s[6] for s in S2], bool)
    out = {"season": season, "stints": len(S2), "garbage_poss_share": round(float(w[garb].sum() / w.sum()), 4), "scores": {}}
    for kind, R in (("season", R1), ("3-year", prior + R1)):
        for v, (oc, drop) in VERS.items():
            rt, home = fit(R, oc, drop)
            pred = np.array([sum(rt.get(p, 0.0) for p in s[0]) - sum(rt.get(p, 0.0) for p in s[1]) for s in S2]) + 2 * home * H
            raw, adj = np.array([s[3] for s in S2]), np.array([s[4] for s in S2])
            out["scores"][f"{kind}|{v}"] = {"raw": wcorr(pred, raw, w), "adj": wcorr(pred, adj, w),
                                            "raw_nogarb": wcorr(pred[~garb], raw[~garb], w[~garb]),
                                            "mse_raw": float((w * (raw - pred) ** 2).sum() / w.sum())}
    json.dump(out, open(os.path.join(M4, f"variants_{season}.json"), "w"))
    print(season, {k: round(v["raw"], 4) for k, v in out["scores"].items()}, flush=True)


def report():
    D = [json.load(open(os.path.join(M4, f))) for f in sorted(os.listdir(M4)) if f.startswith("variants_")]
    print(f"{len(D)} seasons, {sum(d['stints'] for d in D):,} second-half stints, garbage time {100 * np.mean([d['garbage_poss_share'] for d in D]):.1f}% of possessions")
    for kind in ("season", "3-year"):
        for tgt in ("raw", "adj", "raw_nogarb"):
            base = np.array([d["scores"][f"{kind}|chosen"][tgt] for d in D])
            print(f"\n{kind} RAPM, scored on {tgt}: chosen {base.mean():.4f}")
            for v in list(VERS)[1:]:
                x = np.array([d["scores"][f"{kind}|{v}"][tgt] for d in D]); df = base - x
                print(f"   {v:13} {x.mean():.4f}   chosen better by {df.mean():+.4f} (se {df.std(ddof=1) / len(df) ** .5:.4f}), in {int((df > 0).sum())} of {len(df)} seasons")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        for y in range(int(sys.argv[2][:4]), int(sys.argv[3][:4]) + 1):
            run(lab(y))
    else:
        report()
