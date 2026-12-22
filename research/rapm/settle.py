"""Where RAPM's hatching goes: how many possessions until more than half of the number is the player.

The site's method (tools/savant-settle/measure.py) shrinks a stat by n / (n + k) and finds the k that best
predicts the player's next record. RAPM arrives already shrunk, by its own penalty, so that k should come out
near zero: (1) checks that. The question the hatching answers still has a direct answer from the fit itself:
(2) a player's reliability is 1 - (his error variance / the spread the model allows players), and the
threshold is where it passes one half.

    python3 research/rapm/settle.py > research/rapm/settle.txt
"""
import json, sys, statistics as st
import numpy as np
sys.path.insert(0, "pipeline/basketball")
import rapm as RP

arch = json.load(open("public/savant-data.json"))["data"]
doc = {}
for y in range(2003, 2026):
    doc[y] = json.load(open(f"{RP.SEED}/{RP.label(y)}.json"))
C = {c: i for i, c in enumerate(RP.COLS)}
qual = {y: {str(p["id"]): p["pos"] for p in arch[RP.label(y)]["players"] if p.get("qualified")} for y in doc}
val = lambda r, k: r[C["o"]] + r[C["d"]] if k == "t" else r[C[k]]  # noqa: E731
pos_ = lambda r, k: (r[C["poss_o"]] + r[C["poss_d"]]) / 2 if k == "t" else r[C["poss_" + k]]  # noqa: E731
GRID = [0] + [round(10 * 1.12 ** i) for i in range(70)]
print("(1) extra shrinking that best predicts the next record that shares no games (deviation from position average)")
for fit, gap in (("season_fit", 1), ("rapm3", 3)):
    for k in ("t", "o", "d"):
        pairs = []
        for y in doc:
            if y + gap not in doc or fit not in doc[y] or fit not in doc[y + gap]:
                continue
            mu = {}
            for yy in (y, y + gap):
                P = doc[yy][fit]["players"]
                for g in set(qual[yy].values()):
                    v = [val(P[p], k) for p, q in qual[yy].items() if q == g and p in P]
                    mu[(yy, g)] = st.mean(v) if v else 0
            for p, g in qual[y].items():
                if qual[y + gap].get(p) == g and p in doc[y][fit]["players"] and p in doc[y + gap][fit]["players"]:
                    a, b = doc[y][fit]["players"][p], doc[y + gap][fit]["players"][p]
                    pairs.append((val(a, k) - mu[(y, g)], pos_(a, k), val(b, k) - mu[(y + gap, g)]))
        d, n, t = map(np.array, zip(*pairs))
        sse = {q: float(((n / (n + q) * d - t) ** 2).sum()) for q in GRID}
        print(f"   {fit:10} {k}: k {min(sse, key=sse.get)} on {len(pairs)} pairs, r {np.corrcoef(d, t)[0, 1]:.2f}")
print("\n(2) possessions (one end) at which the reliability passes one half")
for fit in ("season_fit", "rapm3"):
    for k, lam in (("t", 1 / (1 / RP.LAM[0] + 1 / RP.LAM[1])), ("o", RP.LAM[0]), ("d", RP.LAM[1])):
        n, rel = [], []
        for y in doc:
            if fit not in doc[y]:
                continue
            s2 = doc[y][fit]["info"]["sigma"] ** 2
            for r in doc[y][fit]["players"].values():
                n.append(pos_(r, k)); rel.append(1 - (r[C["moe_" + k]] / RP.Z90) ** 2 * lam / s2)
        n, rel = np.array(n), np.array(rel)
        o = np.argsort(n); n, rel = n[o], rel[o]
        run = np.array([np.median(rel[max(0, i - 100):i + 100]) for i in range(len(n))])
        hit = np.argmax(run >= 0.5) if (run >= 0.5).any() else None
        at = lambda q: float(np.median(rel[(n > q * .93) & (n < q * 1.07)]))  # noqa: E731
        print(f"   {fit:10} {k}: " + (f"{n[hit]:.0f}" if hit is not None else "never") + "; reliability at " + ", ".join(f"{q}: {at(q):.2f}" for q in (500, 1000, 2000, 3000, 4000, 5000, 8000, 12000) if ((n > q * .93) & (n < q * 1.07)).sum() > 20))
