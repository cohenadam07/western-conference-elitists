"""adjust.py — schedule adjustment for players. §7B. CBB's two candidates, chosen by a test:

  mult   a per-game multiplicative factor by opponent: every team gets an allowed rate from a
         two-way fit (team x opponent / league) on team-game totals, and a game's counts are scaled by
         league / allowed before they're summed (pipeline/college/adjust.py, which won CBB's test)
  reg    Engelmann's regression: y = player + opponent + home/away, weighted by den, ridge

THE TEST (`test`): players who changed teams within a competition, or moved between the EuroLeague
and the EuroCup, from one season to the next. Predict next season's RAW rate from this season's
value and next season's schedule; each (from, to) competition pair's average drift is taken out for
every method alike. Possession-weighted RMSE; the winner must beat raw numbers. Until two seasons
exist, `mult` (CBB's winner) is used and the report says the test hasn't run.

Adjusted values are what the default percentile pool reads; the raw value stays alongside, and the
page draws a thin tick where the player would sit before the adjustment.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse.linalg import lsqr

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import aggregate as A  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import season as SZ  # noqa: E402

OUT = os.path.join(SZ.OUT, "adjust")
RATE = {
    "pts": ("pts", "poss"), "ts": ("pts", "tsa"), "efg": ("efgm", "fga"), "fg2": ("fgm2", "fga2"), "fg3": ("fg3m", "fg3a"),
    "ast_pct": ("ast", "astd"), "tov_pct": ("tov", "u"), "orb_pct": ("oreb", "orbd"), "drb_pct": ("dreb", "drbd"),
    "stl_pct": ("stl", "dposs"), "blk_pct": ("blk", "blkd"), "reb": ("reb", "poss"), "ast": ("ast", "poss"),
    "pf": ("pf", "dposs"), "fd": ("fd", "poss"), "ftr": ("fta", "fga"),
}
SCALE = {"ts": 100, "efg": 100, "fg2": 100, "fg3": 100, "ast_pct": 100, "tov_pct": 100, "orb_pct": 100, "drb_pct": 100,
         "stl_pct": 100, "blk_pct": 100, "ftr": 100}
MIN_TEST = 150


def team_fit(df, c, key, it=12):
    """Allowed rate per defense from a two-way multiplicative fit on team-game totals.
    -> ({opponent: league / allowed, clipped 0.6-1.5}, league rate)"""
    n, d = RATE[key]
    g = pd.DataFrame({"t": df.team.values, "o": df.opp.values, "n": c[n].values, "d": c[d].values}).groupby(["t", "o"], sort=False).sum().reset_index()
    g = g[g.d > 0]
    lg = g.n.sum() / g.d.sum()
    teams = pd.unique(np.r_[g.t.values, g.o.values])
    ix = {t: i for i, t in enumerate(teams)}
    ti, oi = g.t.map(ix).values, g.o.map(ix).values
    of, de = np.ones(len(teams)), np.ones(len(teams))
    nn, dd = g.n.values, g.d.values
    pad = np.median(dd)
    for _ in range(it):
        num = np.bincount(ti, nn, len(teams)) + pad * lg
        den = np.bincount(ti, dd * lg * de[oi], len(teams)) + pad * lg
        of = num / den
        num = np.bincount(oi, nn, len(teams)) + pad * lg
        den = np.bincount(oi, dd * lg * of[ti], len(teams)) + pad * lg
        de = num / den
    return {t: float(np.clip(1.0 / de[ix[t]], 0.6, 1.5)) for t in teams}, lg


def mult_values(df, c, keys=None):
    out, fac = {}, {}
    for key in keys or RATE:
        f, lg = team_fit(df, c, key)
        n, d = RATE[key]
        fo = df.opp.map(f).fillna(1.0).values
        t = pd.DataFrame({"e": df.eid.values, "n": c[n].values * fo, "d": c[d].values, "fw": fo * c[d].values}).groupby("e").sum()
        with np.errstate(invalid="ignore", divide="ignore"):
            out[key] = t.n / t.d * SCALE.get(key, 1)
            fac[key] = t.fw / t.d
    return out, fac


def level_at(rate, b, w):
    """The level that makes the published rates, none below zero, average the league's own over everyone's chances (B569:
    lifting the men under zero after the level was set raised the average, by 1.7% in an opening week of blocks and free throws)."""
    lv = rate - float(np.average(b, weights=w))
    for _ in range(200):
        gap = rate - float(np.average(np.maximum(lv + b, 0.0), weights=w))
        lv += gap
        if abs(gap) < 1e-13:
            break
    return lv


def reg_values(df, c, keys=None, damp=1.0):
    out = {}
    pl, op = pd.Categorical(df.eid.values), pd.Categorical(df.opp.values)
    np_, no = len(pl.categories), len(op.categories)
    home = np.where(df.tm_neutral.values.astype(bool) if "tm_neutral" in df else np.zeros(len(df), bool), 0.0,
                    np.where(df.home.values.astype(bool), 1.0, -1.0))
    for key in keys or RATE:
        n, d = RATE[key]
        nn, dd = c[n].values, c[d].values
        m = dd > 0
        if m.sum() < 10:
            continue
        y, w = nn[m] / dd[m], np.sqrt(dd[m])
        lg = nn[m].sum() / dd[m].sum()
        rows = np.arange(m.sum())
        pc, oc = pl.codes[m].astype(np.int64), op.codes[m].astype(np.int64)
        X = sp.csr_matrix((np.r_[w, w, w * home[m]], (np.r_[rows, rows, rows], np.r_[pc, np_ + oc, np.full(m.sum(), np_ + no)])),
                          shape=(m.sum(), np_ + no + 1))
        b = lsqr(X, w * (y - lg), damp=damp * float(np.sqrt(np.median(dd[m]))), iter_lim=120)[0]
        # B524 (Dec 2026): the fit splits the league's rate between the men, their opponents and the home court, and
        # only the men's part was kept, so nearly everyone came out above his raw rate (2025-26 college scoring .189
        # raw, .212 adjusted). The level is the league's own: over all chances the adjusted rates average the raw one.
        # Over every game: free throws in a game with no shot count in the raw free-throw rate, and the fit has no row for them.
        # A man with free throws and no shot all season has no free-throw rate, so his free throws are not in the average (B569).
        rated = np.isin(pl.codes, pc)
        level = level_at(nn[rated].sum() / dd[m].sum(), b[pc], dd[m])
        out[key] = pd.Series(np.maximum(level + b[:np_], 0.0) * SCALE.get(key, 1), index=pl.categories)
    return out


def level_gate(df, c, vals, tol=0.01):
    """B524's check: over everyone's chances, the adjusted rates average what the raw ones do. -> [what is off]"""
    bad = []
    for key, s in vals.items():
        n, d = RATE[key]
        t = pd.DataFrame({"e": df.eid.values, "n": np.asarray(c[n], float), "d": np.asarray(c[d], float)}).groupby("e").sum()
        t["a"] = s.reindex(t.index).astype(float) / SCALE.get(key, 1)
        t = t[(t.d > 0) & t.a.notna()]
        if t.d.sum() <= 0 or t.n.sum() <= 0:
            continue
        raw, adj = t.n.sum() / t.d.sum(), (t.a * t.d).sum() / t.d.sum()
        if abs(adj / raw - 1) > tol:
            bad.append(f"{key}: adjusted averages {adj:.4f}, raw {raw:.4f}")
    return bad


def values(league, lbl, method="mult", gt=True):
    """{key: Series by eid} adjusted, plus each player's schedule factor (mult only)."""
    df = A.frame(league, lbl)
    if df is None or df.empty:
        return {}, {}
    c = A.counts(df, gt)
    if method == "reg":
        out = reg_values(df, c)
        off = level_gate(df, c, out)
        if off:
            raise SystemExit(f"{league} {lbl}: the schedule adjustment moved the league average; nothing published. " + "; ".join(off))
        return out, {}
    return mult_values(df, c)


def test(log=print):
    """Movers between consecutive seasons, within a competition or EuroLeague <-> EuroCup."""
    comps = L.pro_leagues()
    have = {(lg, s) for lg in comps for s in L.season_labels(lg) if A.load(lg, s, "rows")}
    seasons = sorted({s for _, s in have})
    rec = []
    cache = {}

    def get(lg, s):
        if (lg, s) not in cache:
            df = A.frame(lg, s)
            c = A.counts(df)
            raw = {k: (c.assign(e=df.eid.values).groupby("e")[RATE[k][0]].sum()
                       / c.assign(e=df.eid.values).groupby("e")[RATE[k][1]].sum().replace(0, np.nan)) * SCALE.get(k, 1) for k in RATE}
            mv, fac = mult_values(df, c)
            rv = reg_values(df, c)
            team = df.groupby("eid").team.agg(lambda s: s.value_counts().index[0])
            poss = c.assign(e=df.eid.values).groupby("e").poss.sum()
            cache[(lg, s)] = (raw, mv, fac, rv, team, poss)
        return cache[(lg, s)]

    for s0, s1 in zip(seasons, seasons[1:]):
        if L.year_of(s1) != L.year_of(s0) + 1:
            continue
        for a in comps:
            for b in comps:
                if (a, s0) not in have or (b, s1) not in have:
                    continue
                ra, ma, fa, ga, ta, pa = get(a, s0)
                rb, mb, fb, gb, tb, pb = get(b, s1)
                ids = pa.index.intersection(pb.index)
                ids = [e for e in ids if pa[e] >= MIN_TEST and pb[e] >= MIN_TEST and (a != b or ta[e] != tb[e])]
                for e in ids:
                    for k in RATE:
                        y = rb[k].get(e)
                        if y is None or not np.isfinite(y):
                            continue
                        fnext = fb.get(k, pd.Series(dtype=float)).get(e, 1.0)
                        rec.append({"pair": f"{a}->{b}", "k": k, "e": e, "w": float(min(pa[e], pb[e])), "y": float(y),
                                    "raw": float(ra[k].get(e, np.nan)),
                                    "mult": float(ma[k].get(e, np.nan)) / (fnext if fnext else 1.0),
                                    "reg": float(ga.get(k, pd.Series(dtype=float)).get(e, np.nan))})
    if not rec:
        return {"ran": False, "why": "needs two consecutive seasons with movers"}
    df = pd.DataFrame(rec).dropna()
    res = {"ran": True, "pairs": int(df.e.nunique()), "by_pair": df.groupby("pair").e.nunique().to_dict(), "stats": {}}
    wins = {"raw": 0, "mult": 0, "reg": 0}
    for k, g in df.groupby("k"):
        r = {}
        for m in ("raw", "mult", "reg"):
            drift = (g.y - g[m]).groupby(g.pair).transform(lambda s: s.mean())
            r[m] = float(np.sqrt(np.average((g.y - g[m] - drift) ** 2, weights=g.w)))
        best = min(r, key=r.get)
        wins[best] += 1
        res["stats"][k] = {m: round(v, 4) for m, v in r.items()} | {"best": best, "n": int(len(g))}
    res["wins"] = wins
    tot = {m: float(np.mean([v[m] / v["raw"] for v in res["stats"].values()])) for m in ("raw", "mult", "reg")}
    res["mean_rmse_vs_raw"] = {m: round(v, 4) for m, v in tot.items()}
    res["winner"] = min(("mult", "reg"), key=lambda m: tot[m])
    res["beats_raw"] = tot[res["winner"]] < 1.0
    log(json.dumps({k: v for k, v in res.items() if k != "stats"}))
    return res


def chosen():
    p = os.path.join(OUT, "test.json")
    if os.path.exists(p):
        t = json.load(open(p))
        if t.get("ran") and t.get("beats_raw"):
            return t["winner"]
    return "mult"


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    r = test()
    with open(os.path.join(OUT, "test.json"), "w") as f:
        json.dump(r, f, indent=1)
    print(r.get("winner"), r.get("beats_raw"), r.get("mean_rmse_vs_raw"))
