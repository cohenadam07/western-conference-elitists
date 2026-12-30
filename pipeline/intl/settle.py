"""settle.py — how much sample each stat needs before it means something, per competition. §7D.

CBB's method (pipeline/college/settle.py, itself NBA Savant's settle_points.py with the split moved
inside the season): for each player-season, his last WINDOW games are the small sample and the games
before them a separate, larger record of the same man in the same year. The estimate of where he'll
settle is

    settle = (n x + k prior) / (n + k)

and k is the value that lands the small-sample estimate closest to the larger record, out of sample,
pooled over the competition's play-by-play seasons. The prior is the qualified mean at his position
that season. 3P% gets a better prior: a regression on FT% and three-point attempt rate.

Next Gen: tournaments are 4-6 games, so the split is the last 2 games against the rest of the
tournament year. Where a competition has fewer than 200 usable pairs for a stat, it borrows the
pooled EuroLeague + EuroCup k and says so (`borrowed`). Its tiny samples will hatch a lot: correct.

On/off and luck-adjusted on/off (added Dec 2 at Adam's review: a +46 on 293 possessions showed with no
warning) are measured the same way, over on-court possessions in clean-lineup games: the last WINDOW games'
on/off against the earlier games', shrunk toward the position mean, k chosen out of sample. Only seasons
that pass the court gate count. Neither NBA nor CBB Savant settles on/off, so there was nothing to copy.
Measured Dec 2 2026: the two parts of a season correlate 0.04-0.07, and in EuroLeague and EuroCup the
error is still falling at k = 10,000 on-court possessions, so the k is recorded as `beyond` 10,000: on/off
does not settle inside one season (the most anyone played in 2024-25 was 2,189), every on/off is hatched,
and its likely value sits near the position mean. Next Gen measures 7,080 (on/off) and 1,679 (luck-adjusted),
both far above a tournament's 500. The curve is flat from about 3,000 on, so those two are loose.

Output OUT/settle/<league>.json: {key: {k, pairs, rmse_raw, rmse_prior, unit, borrowed}, "_three_prior": [...]}.
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import aggregate as A  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import positions as P  # noqa: E402
from intl import season as SZ  # noqa: E402

OUT = os.path.join(SZ.OUT, "settle")
MIN_FIRST = 0.5
QUAL = 300.0
K_GRID = sorted({round(10 ** (i / 40), 1) for i in range(0, 161)})
STATS = {
    "ts": ("pts", "tsa", 100, "shooting chances"), "efg": ("efgm", "fga", 100, "FGA"), "fg2": ("fgm2", "fga2", 100, "2PA"),
    "fg3": ("fg3m", "fg3a", 100, "3PA"), "ft": ("ftm", "fta", 100, "FTA"), "tpar": ("fg3a", "fga", 100, "FGA"),
    "ftr": ("fta", "fga", 100, "FGA"), "usg": ("u", "Tu", 100, "possessions"), "ast_pct": ("ast", "astd", 100, "team makes"),
    "tov_pct": ("tov", "u", 100, "plays used"), "orb_pct": ("oreb", "orbd", 100, "chances"), "drb_pct": ("dreb", "drbd", 100, "chances"),
    "stl_pct": ("stl", "dposs", 100, "possessions"), "blk_pct": ("blk", "blkd", 100, "opp. 2PA"),
    "pts": ("pts", "poss", 1, "possessions"), "ast": ("ast", "poss", 1, "possessions"), "reb": ("reb", "poss", 1, "possessions"),
    "pf": ("pf", "dposs", 1, "possessions"), "fd": ("fd", "fd_poss", 1, "possessions"),
}


# Shot zones (B305): made ÷ taken in the zone, and the two shares of located shots. fit_zones() measures them the
# same way; api/_intl.js ZONE_SETTLE holds the answer.
ZONES = {
    "rim_fg": (("rim_m",), ("rim_a",), "FGA there"), "smid_fg": (("smid_m",), ("smid_a",), "FGA there"),
    "lmid_fg": (("lmid_m",), ("lmid_a",), "FGA there"), "c3_fg": (("c3_m",), ("c3_a",), "FGA there"),
    "ab3_fg": (("ab3_m",), ("ab3_a",), "FGA there"),
    "rim_freq": (("rim_a",), ("n_loc",), "located shots"), "mid_freq": (("smid_a", "lmid_a"), ("n_loc",), "located shots"),
}


ONOFF = {"onoff": "on-court possessions", "onoff_luck": "on-court possessions"}


def window(league):
    return 2 if L.LEAGUES[league].get("minors") else 10


def rows(league, lbl):
    df = A.frame(league, lbl)
    if df is None or df.empty:
        return None
    df = df.sort_values(["eid", "date", "gid"]).reset_index(drop=True)
    c = A.counts(df)
    c["e"] = df.eid.values
    c["rank"] = df.groupby("eid").cumcount(ascending=False).values
    w = window(league)
    last = c[c["rank"] < w].groupby("e").sum(numeric_only=True)
    first = c[c["rank"] >= w].groupby("e").sum(numeric_only=True)
    pos = {e: v[1] for e, v in P.load(league, lbl).items()}
    return last, first, pos


def court_ok(league, lbl):
    p = os.path.join(SZ.OUT, league, lbl, "gates.json")
    return os.path.exists(p) and bool(json.load(open(p)).get("pass_court"))


def onoff_rows(league, lbl):
    """{key: (last, first)} on/off over the last WINDOW games and the games before, plus the on-court
    possessions and total possessions of each part. Garbage time out, as published."""
    if not court_ok(league, lbl):
        return None
    from intl import rapm as RP          # heavy import, only here
    df = A.frame(league, lbl)
    if df is None or df.empty:
        return None
    df = df.sort_values(["eid", "date", "gid"]).reset_index(drop=True)
    rank = df.groupby("eid").cumcount(ascending=False)
    w = window(league)
    c = A.counts(df, gt=False)
    c["e"] = df.eid.values
    parts = {}
    for name, m in (("last", rank < w), ("first", rank >= w)):
        t = c[m.values].groupby("e").sum(numeric_only=True)
        r = A.rates(t)
        luck = RP.onoff_luck(league, lbl, df=df[m.values])
        parts[name] = pd.DataFrame({"onoff": r["onoff"], "onoff_luck": luck.reindex(t.index),
                                    "on_poss": t.on_poss, "poss": t.poss})
    return parts


def rmse(est, y):
    return math.sqrt(float(np.mean((est - y) ** 2)))


def best_k(nw, vw, vf, prior):
    best = None
    for k in K_GRID:
        e = rmse((nw * vw + k * prior) / (nw + k), vf)
        if best is None or e < best[1]:
            best = (k, e)
    return best


def fit_three_prior(tables):
    X, y, w = [], [], []
    for t, r in tables:
        q = (t.fg3a >= 40) & (t.fta >= 15)
        X += list(zip(r.ft[q] / 100, r.tpar[q] / 100))
        y += list(r.fg3[q] / 100)
        w += list(t.fg3a[q])
    if len(X) < 30:
        return [0.0, 0.45, 0.05], len(X)
    X, y, w = np.array(X), np.array(y), np.array(w, float)
    B = np.c_[np.ones(len(X)), X]
    W = np.sqrt(w)[:, None]
    b = np.linalg.lstsq(B * W, y * W[:, 0], rcond=None)[0]
    return [float(v) for v in b], len(X)


def fit(league, seasons, log=print):
    cache = {s: rows(league, s) for s in seasons}
    cache = {s: v for s, v in cache.items() if v is not None}
    tables = [A.player_table(league, s) for s in cache]
    three, n3 = fit_three_prior([t for t in tables if t is not None])
    out = {"_three_prior": three, "_three_prior_n": n3, "_window": window(league), "_seasons": list(cache)}
    for key, (n, d, scale, unit) in STATS.items():
        nw, vw, vf, pri = [], [], [], []
        for s, (last, first, pos) in cache.items():
            ids = last.index.intersection(first.index)
            Lw, F = last.reindex(ids), first.reindex(ids)
            ok = (Lw[d] > 0) & (F[d] >= MIN_FIRST * (Lw[d] + F[d])) & ((Lw.poss + F.poss) >= (QUAL if window(league) > 2 else 60))
            Lw, F = Lw[ok], F[ok]
            if Lw.empty:
                continue
            v1, v2 = Lw[n] / Lw[d], F[n] / F[d]
            ps = pd.Series([pos.get(e, "Wing") for e in Lw.index], index=Lw.index)
            whole = (Lw[n] + F[n]) / (Lw[d] + F[d])
            if key == "fg3":
                ft = ((Lw.ftm + F.ftm) / (Lw.fta + F.fta).replace(0, np.nan)).fillna(0.72)
                tp = ((Lw.fg3a + F.fg3a) / (Lw.fga + F.fga).replace(0, np.nan)).fillna(0.35)
                prior = three[0] + three[1] * ft + three[2] * tp
            else:
                prior = ps.map(whole.groupby(ps).mean())
            nw += list(Lw[d]); vw += list(v1); vf += list(v2); pri += list(prior)
        nw, vw, vf, pri = map(lambda a: np.array(a, float), (nw, vw, vf, pri))
        if len(nw) < 200:
            out[key] = {"k": None, "pairs": int(len(nw)), "unit": unit}
            continue
        k, e = best_k(nw, vw, vf, pri)
        raw = rmse(vw, vf)
        out[key] = {"k": k, "pairs": int(len(nw)), "rmse_raw": round(raw * scale, 3), "rmse_prior": round(e * scale, 3), "unit": unit}
        log(f"{league:10} {key:8} pairs {len(nw):6} k {k:8.1f} {unit:16} rmse {raw * scale:7.3f} -> {e * scale:7.3f}")
    out.update(fit_onoff(league, seasons, cache, log))
    return out


def fit_zones(league, seasons, log=print):
    """k for the shot-zone stats: fit()'s split (last WINDOW games against the games before), its sample rules, its
    prior (the position mean) and its out-of-sample choice, over the located shots. The larger record must be at
    least half his shots there, as in fit(); under 200 pairs there is no k of its own (build() borrows)."""
    pairs = {k: ([], [], [], []) for k in ZONES}
    for lbl in seasons:
        df, shots = A.frame(league, lbl), [s for s in A.load(league, lbl, "shots") or [] if not s.get("garbage")]
        if df is None or df.empty or not shots:
            continue
        df = df.sort_values(["eid", "date", "gid"]).reset_index(drop=True)
        rank = df.groupby("eid").cumcount(ascending=False)
        late = set(zip(df.eid[rank < window(league)], df.gid[rank < window(league)]))
        poss = df.groupby("eid").poss.sum()
        part = [pd.DataFrame.from_dict(A.shot_counts([s for s in shots if ((s.get("eid"), s.get("gid")) in late) == last], lbl),
                                       orient="index") for last in (True, False)]
        cols = sorted({c for _, (n, d, _) in ZONES.items() for c in n + d})
        ids = part[0].index.intersection(part[1].index)
        Lw, F = (t.reindex(index=ids, columns=cols).fillna(0.0) for t in part)
        pos = {e: v[1] for e, v in P.load(league, lbl).items()}
        if not pos:                          # without them every man gets the league mean and k comes out far too low
            raise SystemExit(f"{league} {lbl}: no positions; run positions.py --apply first")
        enough = poss.reindex(ids) >= (QUAL if window(league) > 2 else 60)
        for key, (n, d, _) in ZONES.items():
            n1, n2, d1, d2 = Lw[list(n)].sum(axis=1), F[list(n)].sum(axis=1), Lw[list(d)].sum(axis=1), F[list(d)].sum(axis=1)
            ok = (d1 > 0) & (d2 >= MIN_FIRST * (d1 + d2)) & enough
            if not ok.any():
                continue
            ps = pd.Series([pos.get(e, "Wing") for e in ids[ok]], index=ids[ok])
            prior = ps.map(((n1 + n2) / (d1 + d2))[ok].groupby(ps).mean())
            for box, v in zip(pairs[key], (d1[ok], (n1 / d1)[ok], (n2 / d2)[ok], prior)):
                box += list(v)
    out = {}
    for key, cols in pairs.items():
        nw, vw, vf, pri = (np.array(c, float) for c in cols)
        if len(nw) < 200:
            out[key] = {"k": None, "pairs": int(len(nw)), "unit": ZONES[key][2]}
            continue
        k, e = best_k(nw, vw, vf, pri)
        out[key] = {"k": k, "pairs": int(len(nw)), "rmse_raw": round(100 * rmse(vw, vf), 2), "rmse_k": round(100 * e, 2),
                    "rmse_prior_only": round(100 * rmse(pri, vf), 2), "unit": ZONES[key][2]}
        if k >= K_GRID[-1]:
            out[key]["beyond"] = True
        log(f"{league:10} {key:8} {json.dumps(out[key])}")
    return out


def fit_onoff(league, seasons, cache, log=print):
    """k for on/off over on-court possessions; same split, same out-of-sample choice, prior = position mean."""
    halves = {s: onoff_rows(league, s) for s in seasons}
    halves = {s: v for s, v in halves.items() if v is not None}
    out = {}
    for key, unit in ONOFF.items():
        nw, vw, vf, pri = [], [], [], []
        for s, h in halves.items():
            Lw, F = h["last"], h["first"]
            ids = Lw.index.intersection(F.index)
            Lw, F = Lw.reindex(ids), F.reindex(ids)
            tot = Lw.on_poss + F.on_poss
            ok = ((Lw.on_poss > 0) & (F.on_poss >= MIN_FIRST * tot) & ((Lw.poss + F.poss) >= (QUAL if window(league) > 2 else 60))
                  & Lw[key].notna() & F[key].notna())
            Lw, F = Lw[ok], F[ok]
            if Lw.empty:
                continue
            pos = cache[s][2] if s in cache else {}
            ps = pd.Series([pos.get(e, "Wing") for e in Lw.index], index=Lw.index)
            whole = (Lw[key] * Lw.on_poss + F[key] * F.on_poss) / tot[ok]
            prior = ps.map(whole.groupby(ps).mean())
            nw += list(Lw.on_poss); vw += list(Lw[key]); vf += list(F[key]); pri += list(prior)
        nw, vw, vf, pri = map(lambda a: np.array(a, float), (nw, vw, vf, pri))
        if len(nw) < 200:
            out[key] = {"k": None, "pairs": int(len(nw)), "unit": unit}
            continue
        k, e = best_k(nw, vw, vf, pri)
        raw = rmse(vw, vf)
        out[key] = {"k": k, "pairs": int(len(nw)), "rmse_raw": round(raw, 3), "rmse_prior": round(e, 3), "unit": unit,
                    "seasons": len(halves), "split_corr": round(float(np.corrcoef(vw, vf)[0, 1]), 3)}
        if k >= K_GRID[-1]:
            # the error is still falling at the top of the grid: the settle point is beyond it, and beyond any
            # season (EuroLeague's most on-court possessions in a 2024-25 season: 2,189). Said as "beyond".
            out[key]["beyond"] = True
        log(f"{league:10} {key:8} pairs {len(nw):6} k {k:8.1f} {unit:16} rmse {raw:7.3f} -> {e:7.3f}")
    return out


def build(log=print, only=None):
    """Every published league; `only` fits one and leaves the others' files as they are (a new league's first build)."""
    os.makedirs(OUT, exist_ok=True)
    res = {}
    for l in L.published():
        if only and l["key"] != only:
            if load(l["key"]):
                res[l["key"]] = load(l["key"])
            continue
        seasons = [s for s in L.season_labels(l["key"]) if A.load(l["key"], s, "rows")]
        res[l["key"]] = fit(l["key"], seasons, log)
    # a competition short of pairs borrows the pooled professional k
    pro = [res[k] for k in L.pro_leagues() if k in res]
    for lg, out in res.items():
        if only and lg != only:
            continue
        for key in list(STATS) + list(ONOFF):
            if (out.get(key) or {}).get("k") is None:
                ks = [p[key]["k"] for p in pro if (p.get(key) or {}).get("k")]
                if ks:
                    out[key] = dict(out.get(key) or {}, k=float(np.median(ks)), borrowed="pooled " + " + ".join(L.LEAGUES[k]["name"] for k in L.pro_leagues()))
        with open(os.path.join(OUT, f"{lg}.json"), "w") as f:
            json.dump(out, f, indent=1)
    return res


def load(league):
    p = os.path.join(OUT, f"{league}.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def likely(x, n, k, prior):
    """Where a stat is likely to settle: (n x + k prior) / (n + k)."""
    if x is None or k is None or n is None or prior is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return (n * x + k * prior) / (n + k)


if __name__ == "__main__":
    if sys.argv[1:] == ["zones"]:            # prints, writes nothing
        for l in L.published():
            fit_zones(l["key"], [s for s in L.season_labels(l["key"]) if A.load(l["key"], s, "shots")])
    else:
        build(only=sys.argv[1] if sys.argv[1:] else None)
