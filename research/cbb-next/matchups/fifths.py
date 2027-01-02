"""
Read off the estimate as the page makes it: on Feb 1 of each season the pulls had not seen (2021-22 to 2025-26), defenses are put in fifths by how much
less each position was expected to score against them, and then their games after Feb 1 say how much less it did.   python3 fifths.py -> fifths.json
"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "../../../pipeline/college"))
import next_data as D
import next_matchups as X
import numpy as np, pandas as pd
k, rows = D.frozen("matchups"), []
for s in [s for s in D.SEASONS if "2021" < s < D.NOW]:
    p = X.panel(s); early = (p.date < pd.Timestamp(f"{D.year(s) + 1}-02-01")).values
    for st in X.STATS:
        y, w = X.value(p, st); F = X.fit(p, st, early, k[st]["all"]); us, op, site, P, O = F; t, _ = X.by_position(p, st, F, early, k[st]["pos"])
        late = ~early & (np.bincount(P, early * 1)[P] >= 6) & (us[P] > 0); b = us[P] * (1 + site * p.site.values) * w; c = p.pos.map(X.POS.index).values
        rows.append(pd.DataFrame(dict(s=s, st=st, o=O[late], pos=p.pos[late], did=(y * w)[late], usual=b[late], exp=(op[O] * t[O, c])[late], beyond=t[O, c][late], all=op[O][late])))
d = pd.concat(rows); out = {}
for st in X.STATS:
    for q in ["Everybody", *X.POS]:
        x = d[(d.st == st) & ((d.pos == q) | (q == "Everybody"))].copy(); lvl = x.did.sum() / x.usual.sum()             # men shoot a little less late: the season's own level
        r = {"nights": len(x)}
        for by in ("exp", "beyond"):
            if q == "Everybody" and by == "beyond": continue
            u = x.assign(k=x.s + x.o.astype(str)).drop_duplicates("k"); cut = u[by].quantile([.2, .4, .6, .8]).values if u[by].std() > 1e-6 else None
            if cut is None: continue
            f = np.searchsorted(cut, x[by]); g = x.assign(f=f, pr=x.usual * (x[by] if by == "exp" else x["all"] * x[by]), al=x.usual * x["all"]).groupby("f")[["did", "usual", "pr", "al"]].sum()
            den = "usual" if by == "exp" else "al"
            r[by] = {"expected": (100 * (g.pr / g[den] - 1)).round(1).tolist(), "did": (100 * (g.did / g[den] / lvl - 1)).round(1).tolist()}
        out[f"{st} {q}"] = r; print(st, q, r)
json.dump(out, open(os.path.join(HERE, "fifths.json"), "w"), indent=1)
