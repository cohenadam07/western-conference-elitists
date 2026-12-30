"""
Does a college team shut down one KIND of player (inside big men, shooters, ball handlers), beyond how good its defense is?
Adam, Dec 30, 2026: "how the other team usually performs against this type of player or this type of stat".

A night = one man with 10+ minutes against a D1 team. What is left of a stat after (1) his own usual, (2) what that defense does to everybody and
(3) the site is the leftover. A type effect = a defense's average leftover against one type, less its average against everybody.
  repeat   the type effect from half a team's games against the other half (random halves of games, 20 splits, all seasons pooled)
  ahead    games before Feb 1 only: does the effect so far say anything about games after? slope 1 = all of it carries over, 0 = none; r with the leftovers' averages later
    python3 study.py            from the repo root or here; about 3 minutes
"""
import os, sys, json
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../pipeline/college"))
import next_data as D
import numpy as np, pandas as pd

STATS = {  # per man-night: value, weight. Rates carry their own tries as the weight
    "pts40": lambda p: (40 * p.pts / p["min"], p["min"]),
    "ts": lambda p: (100 * p.pts / (2 * (p.fga + .475 * p.fta)).replace(0, np.nan), p.fga + .475 * p.fta),
    "fg2": lambda p: (100 * (p.fgm - p.fg3m) / (p.fga - p.fg3a).replace(0, np.nan), p.fga - p.fg3a),
    "fg3": lambda p: (100 * p.fg3m / p.fg3a.replace(0, np.nan), p.fg3a),
    "fga40": lambda p: (40 * p.fga / p["min"], p["min"]), "fg3a40": lambda p: (40 * p.fg3a / p["min"], p["min"]), "fta40": lambda p: (40 * p.fta / p["min"], p["min"]),
    "reb40": lambda p: (40 * p.reb / p["min"], p["min"]), "ast40": lambda p: (40 * p.ast / p["min"], p["min"]), "tov40": lambda p: (40 * p.tov / p["min"], p["min"])}


def types(q):
    big, w = q.pos.isin(["Center", "Forward"]), {}
    w["Guards"], w["Wings"], w["Forwards"], w["Centers"] = (q.pos == x for x in ("Guard", "Wing", "Forward", "Center"))
    w["Inside big men"] = big & (q.tpar < 15) & (q.usg >= 20)
    w["Big men who shoot threes"] = big & (q.tpar >= 35)
    w["Three-point shooters"] = (q.tpar >= 55) & (q.fg3 >= 34)
    w["Ball handlers"] = (q.pos == "Guard") & (q.ast_pct >= 25)
    w["Stars (28%+ usage)"] = q.usg >= 28
    w["Guards who drive"] = q.pos.isin(["Guard", "Wing"]) & (q.tpar < 30) & (q.usg >= 20)
    return w


def panel(s):
    p = D.logs(s); p = p[(p.non_d1 == 0) & (p["min"] >= 10)].copy()
    q = D.players(s).set_index("id"); q = q[q.qual.astype(bool)]
    p = p[p.player_id.isin(q.index)]; p = p[p.groupby("player_id").gid.transform("size") >= 8]
    for c in ("tpar", "usg", "ast_pct", "fg3"): q[c] = pd.to_numeric(q[c], errors="coerce")
    if q.tpar.max() <= 1.5: q["tpar"] *= 100
    p["site"] = np.where(p.neutral == 1, 0, np.where(p.home == 1, 1, -1))
    for k, m in types(q).items(): p["T:" + k] = p.player_id.map(m).fillna(False).astype(bool)
    return p.reset_index(drop=True)


def leftover(p, y, w, fit):
    """-> leftover as a share of his usual, and its weight. Expected = his usual x what the defense does to everybody (a share) x the site, all worked
    out on the rows in `fit` only. A share, because a defense that takes threes away takes more of them from a man who shoots more: with a flat
    number for all, every center would look as if he got open looks from exactly the defenses that guard the line."""
    f = (fit & y.notna() & (w > 0)).values; P, O = p.player_id.factorize()[0], p.opponent_id.factorize()[0]; nP, nO = P.max() + 1, O.max() + 1
    Y, W, S = np.nan_to_num(y.values.astype(float)), np.where(f, w.values, 0.), p.site.values.astype(float); op, site = np.ones(nO), 0.
    for _ in range(15):
        x = op[O] * (1 + site * S)
        with np.errstate(all="ignore"): pl = np.bincount(P, W * Y, nP) / np.bincount(P, W * x, nP)          # nobody in `fit`: no usual, no leftover
        q = np.nan_to_num(pl); e = q[P] * (1 + site * S); n = np.bincount(O, W * e, nO); k = np.median(n[n > 0]) * .15
        op = (np.bincount(O, W * Y, nO) + k) / (n + k); e = q[P] * op[O]
        site = float((W * S * (Y - e)).sum() / (W * S * S * e).sum())
    u = pl[P] * op[O] * (1 + site * S); good = y.notna().values & (w.values > 0) & np.nan_to_num(u > 0)
    with np.errstate(all="ignore"): return pd.Series(np.where(good, 100 * (Y / u - 1), np.nan), index=p.index), pd.Series(np.where(good, w.values * np.nan_to_num(u), 0.), index=p.index)


def wavg(e, w, by):
    n = np.bincount(by, w); t = np.bincount(by, e * w); j = np.flatnonzero(n > 0); return pd.Series(t[j] / n[j], index=j), pd.Series(n[j], index=j)


def wcorr(x, y, w):
    x, y = x - np.average(x, weights=w), y - np.average(y, weights=w)
    return float((w * x * y).sum() / np.sqrt((w * x * x).sum() * (w * y * y).sum()))


def season(s):
        RNG = np.random.default_rng(D.year(s)); half, ahead, whole = {}, {}, {}
        p = panel(s); cut = pd.Timestamp(f"{D.year(s) + 1}-02-01"); early = p.date < cut
        gk = (p.gid + "/" + p.opponent_id).factorize()[0]; opp = p.opponent_id.factorize()[0]
        flips = [RNG.integers(0, 2, gk.max() + 1)[gk] for _ in range(20)]
        for st, f in STATS.items():
            y, w = f(p); w = w.astype(float); ok = y.notna() & (w > 0)
            (e, we), (e2, w2) = leftover(p, y, w, ok), leftover(p, y, w, ok & early)
            # what the defense does to everybody, for scale: halves, and early against late
            z = y - p.player_id.map(((y * w)[ok]).groupby(p.player_id[ok]).sum() / w[ok].groupby(p.player_id[ok]).sum())
            for h in flips[:5]:
                side = h
                A, na = wavg(z[ok & (side == 0)], w[ok & (side == 0)], opp[ok & (side == 0)]); B, nb = wavg(z[ok & (side == 1)], w[ok & (side == 1)], opp[ok & (side == 1)])
                j = A.index.intersection(B.index); whole.setdefault(st, []).append(wcorr(A[j], B[j], np.minimum(na[j], nb[j])))
            for c in [c for c in p if c.startswith("T:")]:
                
                def eff(rows, resid, w):
                    m, o = resid.notna() & p[c], resid.notna() & ~p[c]
                    a, n = wavg(resid[m & rows], w[m & rows], opp[m & rows]); b, n2 = wavg(resid[o & rows], w[o & rows], opp[o & rows])
                    j = a.index.intersection(b.index); return (a[j] - b[j]), 1 / (1 / n[j] + 1 / n2[j])
                for h in flips:
                    side = h; A, na = eff(side == 0, e, we); B, nb = eff(side == 1, e, we); j = A.index.intersection(B.index)
                    half.setdefault((c[2:], st), []).append((A[j].values, B[j].values, np.minimum(na[j], nb[j]).values))
                A, na = eff(early, e2, w2); late = ok & ~early & p[c] & e2.notna(); lo = ok & ~early & ~p[c] & e2.notna()
                a, n = wavg(e2[late], w2[late], opp[late]); b, n2 = wavg(e2[lo], w2[lo], opp[lo]); j = A.index.intersection(a.index).intersection(b.index)
                ahead.setdefault((c[2:], st), []).append((A[j].values, (a[j] - b[j]).values, (1 / (1 / n[j] + 1 / n2[j])).values, na[j].values, [s] * len(j)))
        print(s, len(p), flush=True); return half, ahead, whole


def main():
    seasons = [s for s in D.SEASONS if s != D.NOW]; half, ahead, whole = {}, {}, {}
    with ProcessPoolExecutor(4) as ex:
        for r in ex.map(season, seasons):
            for to, x in zip((half, ahead, whole), r):
                for k, v in x.items(): to.setdefault(k, []).extend(v)
    out = []
    for k in half:
        # reliability of half a season, then of a whole one (Spearman-Brown)
        r = np.mean([wcorr(*[np.concatenate([half[k][20 * q + i][c] for q in range(len(half[k]) // 20)]) for c in range(3)]) for i in range(20)])
        x, y, w, n = (np.concatenate([a[c] for a in ahead[k]]) for c in range(4)); se = np.concatenate([a[4] for a in ahead[k]])
        xc, yc = x - np.average(x, weights=w), y - np.average(y, weights=w); b = (w * xc * yc).sum() / (w * xc * xc).sum()
        by = [float((w[se == s] * xc[se == s] * yc[se == s]).sum() / (w[se == s] * xc[se == s] ** 2).sum()) for s in np.unique(se)]
        sd = np.std(by, ddof=1) / np.sqrt(len(by)); A = np.concatenate([a[0] for a in half[k]]); spread = float(np.sqrt(max(0, r) * np.average((A - A.mean()) ** 2, weights=np.concatenate([a[2] for a in half[k]]))))
        out.append(dict(type=k[0], stat=k[1], repeat_half=round(r, 3), repeat_season=round(2 * r / (1 + r), 3), true_spread=round(spread, 2), ahead_r=round(wcorr(x, y, w), 3), ahead_slope=round(b, 3), slope_se=round(sd, 3), t=round(np.mean(by) / sd, 1), team_seasons=len(x)))
    o = pd.DataFrame(out).sort_values("ahead_r", ascending=False); o.to_csv("types.csv", index=False)
    print(o.to_string(index=False)); print("what a defense does to everybody, half against half:", {k: round(float(np.mean(v)), 3) for k, v in whole.items()})
    json.dump({k: round(float(np.mean(v)), 3) for k, v in whole.items()}, open("whole.json", "w"))


if __name__ == "__main__":
    main()
