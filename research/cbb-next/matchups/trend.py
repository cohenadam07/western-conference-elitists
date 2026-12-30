"""
Adam, Dec 30, 2026: "Are the number weighted by which exact players went off? Like Mo Krivas dominating a team and then some really bad center dominating a team
matter differently right? But it can't be blown out of proportion it only really matters if there's a trend."

Four other ways to work out what a defense does to each position, against the one on the page. Every night after Feb 1 is forecast from the nights before it, as in
fit.py. Each way's own settings are picked on 2009-10 to 2020-21 and scored on 2021-22 to 2025-26. What a defense does to everybody is the page's own, except under cap.
  who    a night counts more, or less, the better a scorer the man is: usual to the power a. a = 1 is the page (points against points expected), 0 every man the same
  cap    a night can miss what was expected by no more than c typical misses. The capped total is put back to the real one by position, so nobody's level moves
  trend  how many nights went that way as well as by how much: a share of nights above expected, pulled toward the average, beside the page's number
  agree  the page's number believed more where most nights went its way
    python3 trend.py      about 10 seconds -> trend.json
"""
import os, sys, json
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "../../../pipeline/college"))
import next_data as D
import next_matchups as X
import numpy as np, pandas as pd

FIT = json.load(open(os.path.join(HERE, "fit.json")))
A, CAP, KS = [0, .5, 1, 1.5, 2], [.5, 1, 1.5, 2, 3], [8, 16, 32, 64, 128, 1e9]


def one(s):
    p = X.panel(s); early = (p.date < pd.Timestamp(f"{D.year(s) + 1}-02-01")).values; out = {}; ps = p.pos.map(X.POS.index).values
    for st in X.STATS:
        y, w = X.value(p, st); F0 = X.fit(p, st, early); us, _, site, P, O = F0; nO = O.max() + 1; c = O * 4 + ps
        seen = np.bincount(P, np.where(early, 1, 0))[P] >= 6; late = ~early & seen & (us[P] > 0) & (w > 0)
        e0 = np.where(early, w * us[P], 0); g = e0.sum() / p[early].groupby(["gid", "opponent_id"]).ngroups; gp = np.array([e0[ps == q].sum() for q in range(4)]) * g / e0.sum()
        ko = FIT[st]["pull_all"] * g; F = X.fit(p, st, early, ko); us, op, site, P, O = F; S = 1 + site * p.site.values
        base = us[P] * S; b = base * op[O]; e = np.where(early, w * b, 0.); d = np.where(early, w * y, 0.); ok = e > 0
        add = lambda v: np.bincount(c, v, nO * 4).reshape(-1, 4)                                                    # noqa: E731
        sse = lambda f: np.bincount(ps[late], w[late] * (y[late] - f[late]) ** 2, 4)                                 # noqa: E731
        r = {"all": sse(b), "n": int(late.sum())}
        lvl = us / np.average(us[P][early], weights=w[early])
        for a in A:
            m = np.where(ok, np.clip(lvl[P], .2, 5) ** (a - 1), 0.); m = m * (e.sum() / (e * m).sum())
            for k in KS: r["who", a, k] = sse(b * ((add(d * m) + k * gp) / (add(e * m) + k * gp))[O, ps])
        sd = np.sqrt(((d - e)[ok] ** 2).sum() / e[ok].sum()) * np.sqrt(e)                                            # a typical miss, for what was expected of him that night
        for q in CAP:
            v = np.where(ok, np.clip(d, e - q * sd, e + q * sd), 0.); v = v * (np.bincount(ps, d, 4) / np.bincount(ps, v, 4))[ps]
            o2 = (np.bincount(O, v, nO) + ko) / (np.bincount(O, np.where(early, w * base, 0.), nO) + ko); b2, e2 = base * o2[O], np.where(early, w * base * o2[O], 0.)
            for k in KS: r["cap", q, k] = sse(b2 * ((add(v) + k * gp) / (add(e2) + k * gp))[O, ps])
        """ for the two regressions: the page's number, the share of nights above, and what came after """
        k = np.minimum(np.array([FIT[st]["pull_pos"][q] for q in X.POS]), 1e6) * gp
        t = (add(d) + k) / (add(e) + k); n = add(ok * 1.); up = add(ok * (d > e)); mean = up.sum(0) / n.sum(0); sh = (up + 20 * mean) / (n + 20) - mean
        raw = np.divide(add(d), add(e), out=np.ones_like(t), where=add(e) > 0) - 1; went = np.where(raw > 0, up / np.maximum(n, 1), 1 - up / np.maximum(n, 1)) - np.where(raw > 0, mean, 1 - mean)
        """ is it one night? the biggest surprise in the direction of the total, taken out """
        z = pd.DataFrame(dict(c=c[ok], v=(d - e)[ok], e=e[ok])); hi = z.sort_values("v").groupby("c").tail(1).set_index("c"); less = add(d - e).ravel(); den = add(e).ravel()
        no = np.zeros(nO * 4); no[hi.index] = (less[hi.index] - hi.v) / np.maximum(den[hi.index] - hi.e, 1e-9)
        L = pd.DataFrame(dict(pos=ps, o=O, w=w, y=y, b=b, t=t[O, ps] - 1, sh=sh[O, ps], agree=((t - 1) * went)[O, ps], raw=raw[O, ps], went=went[O, ps], n=n[O, ps], no=no.reshape(-1, 4)[O, ps]))[late]
        r["late"] = L.assign(s=s); out[st] = r
    print(s, len(p), flush=True); return s, out


if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex: R = dict(ex.map(one, [s for s in D.SEASONS if s != D.NOW]))
    old, new = [s for s in R if s < "2021"], [s for s in R if s >= "2021"]; res = {}
    for st in X.STATS:
        tot = lambda S, k: sum(R[s][st][k] for s in S)                                              # noqa: E731
        pick = lambda v, q: [min(KS, key=lambda k: tot(old, (v, q, k))[i]) for i in range(4)]         # noqa: E731
        at = lambda S, v, q, ks: sum(tot(S, (v, q, ks[i]))[i] for i in range(4))                      # noqa: E731
        page = pick("who", 1); al = tot(new, "all").sum(); r = {"nights": sum(R[s][st]["n"] for s in new), "page_off_everybody_pct": round(100 * (at(new, "who", 1, page) / al - 1), 3), "pull": page,
             "as_fit_py": round(100 * (at(new, "who", 1, [min(FIT[st]["pull_pos"][q], 1e9) for q in X.POS]) / al - 1), 3)}                                    # has to be fit.json's all_to_pos_pct
        for v, Q in (("who", A), ("cap", CAP)):
            ks = {q: pick(v, q) for q in Q}; best = min(Q, key=lambda q: at(old, v, q, ks[q]))
            cmp = lambda S, q: round(100 * (at(S, v, q, ks[q]) / at(S, "who", 1, page) - 1), 4)        # noqa: E731
            r[v] = {"picked_on_old": best, "old_pct": {str(q): cmp(old, q) for q in Q}, "new_pct": {str(q): cmp(new, q) for q in Q}, "seasons_better": sum(at([s], v, best, ks[best]) < at([s], "who", 1, page) for s in new)}
        L = {k: pd.concat([R[s][st]["late"] for s in S]) for k, S in (("old", old), ("new", new))}
        def ls(x, cols):
            f = np.column_stack([x.b * x[c] for c in cols]); q = np.sqrt(x.w.values)[:, None]; return np.linalg.lstsq(f * q, (x.y - x.b).values * q[:, 0], rcond=None)[0]
        miss = lambda x, cols, B: (x.w * (x.y - x.b * (1 + x[cols].values @ B)) ** 2).sum()             # noqa: E731
        for v, cols in (("trend", ["t", "sh"]), ("agree", ["t", "agree"])):
            B1, B2 = ls(L["old"], ["t"]), ls(L["old"], cols)
            r[v] = {"weights": np.round(B2, 3).tolist(), "alone": round(float(B1[0]), 3), "old_pct": round(100 * (miss(L["old"], cols, B2) / miss(L["old"], ["t"], B1) - 1), 4), "new_pct": round(100 * (miss(L["new"], cols, B2) / miss(L["new"], ["t"], B1) - 1), 4),
                    "seasons_better": int(sum(miss(x, cols, B2) < miss(x, ["t"], B1) for _, x in L["new"].groupby("s")))}
        """ in plain sight: positions that were 8% or more above what was expected on Feb 1, over 8 nights or more, and what they did after
            (against that season's own level: men score a little more late), all 15 seasons """
        x = pd.concat(L.values()); x = x.assign(y=x.y / x.s.map({k: (q.w * q.y).sum() / (q.w * q.b).sum() for k, q in x.groupby("s")})); x = x[(x.raw >= .08) & (x.n >= 8)]; one_ = x.no < .02; many = ~one_ & (x.went > .08)
        did = lambda q: dict(teams=int(q.groupby(["s", "o", "pos"]).ngroups), nights=len(q), before=round(100 * float(np.average(q.raw, weights=q.w * q.b)), 1), after=round(100 * float((q.w * q.y).sum() / (q.w * q.b).sum() - 1), 1))   # noqa: E731
        r["up_so_far"] = {"one big night": did(x[one_]), "most nights": did(x[many]), "all": did(x)}
        res[st] = r; print(st, json.dumps(r, indent=1, default=float))
    json.dump(res, open(os.path.join(HERE, "trend.json"), "w"), indent=1, default=float)
