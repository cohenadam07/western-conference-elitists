"""ratings.py — team ratings per competition-season: adjusted offense, defense and net per 100. §7A.

Each team-game is one row: points per 100 possessions = league + offense(team) + defense(opponent)
+ home x side, weighted by possessions, ridge-shrunk toward average (LAM possessions' worth).
side = +1 at home, -1 away, 0 on a neutral floor (Final Fours, Next Gen tournaments), so the home
edge is fitted, not assumed. Defense is reported as points allowed per 100 (lower is better), net
= adjO - adjD. Possessions are the rebuilt counts where play-by-play exists and the box formula
otherwise; tempo is possessions per 40 minutes, adjusted the same way.

The adjustment matters little in a double round-robin (the EuroLeague since 2016-17) and more in
the EuroCup's groups and Next Gen's four-day tournaments.

THE CHECK (`test`): 5-fold cross-validation over games. Fit on four fifths, predict the margin of the
held-out fifth; mean absolute error against a plain baseline (each team's raw net per 100 in the
training games plus the league's average home margin). The adjusted ratings must win.
"""
import os
import sys

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse.linalg import lsqr

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import aggregate as A  # noqa: E402

LAM = 300.0          # ridge, in possessions: about four games' worth toward average
FOLDS = 5


def game_table(league, lbl):
    t = A.load(league, lbl, "team")
    if not t:
        return None
    df = pd.DataFrame(t)
    df = df[df.poss > 0].copy()
    df["eff"] = 100.0 * df.pts / df.poss
    df["side"] = np.where(df.neutral, 0.0, np.where(df.home, 1.0, -1.0))
    df["min"] = 200.0  # tempo per 40 team-minutes; overtime games scale below
    return df


def fit(df, lam=LAM):
    teams = sorted(set(df.team) | set(df.opp))
    ix = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    rows = np.arange(len(df))
    w = np.sqrt(df.poss.values.astype(float))
    lg = float(np.average(df.eff, weights=df.poss))
    ti, oi = df.team.map(ix).values, df.opp.map(ix).values
    X = sp.csr_matrix((np.r_[w, w, w * df.side.values], (np.r_[rows, rows, rows], np.r_[ti, n + oi, np.full(len(df), 2 * n)])),
                      shape=(len(df), 2 * n + 1))
    b = lsqr(X, w * (df.eff.values - lg), damp=float(np.sqrt(lam)), iter_lim=500)[0]
    o, d, h = b[:n], b[n:2 * n], b[2 * n]
    # tempo: possessions per game, team + opponent effects, same ridge
    pg = df.poss.values.astype(float)
    lt = float(pg.mean())
    Xt = sp.csr_matrix((np.r_[np.ones(len(df)), np.ones(len(df))], (np.r_[rows, rows], np.r_[ti, n + oi])), shape=(len(df), 2 * n))
    bt = lsqr(Xt, pg - lt, damp=float(np.sqrt(lam / lt)), iter_lim=300)[0]
    tempo = lt + bt[:n] + bt[n:]
    out = pd.DataFrame({"adjo": lg + o, "adjd": lg + d, "tempo": tempo}, index=teams)
    out["net"] = out.adjo - out.adjd
    return out, lg, h, lt


def predict(r, lg, h, lt, home, away, neutral):
    side = 0.0 if neutral else 1.0
    poss = (r.tempo.get(home, lt) + r.tempo.get(away, lt)) / 2
    eh = r.adjo.get(home, lg) + (r.adjd.get(away, lg) - lg) + h * side
    ea = r.adjo.get(away, lg) + (r.adjd.get(home, lg) - lg) - h * side
    return (eh - ea) * poss / 100.0


def games(df):
    g = df[df.home | df.neutral].drop_duplicates("gid")
    g = g.rename(columns={"team": "h", "opp": "a"})
    g["margin"] = g.pts - g.opp_pts
    return g[["gid", "h", "a", "neutral", "margin"]]


def test(df, seed=7):
    """-> {"mae_adj", "mae_net", "n", "home_per100"} over 5 folds."""
    gm = games(df)
    rng = np.random.default_rng(seed)
    fold = rng.integers(0, FOLDS, len(gm))
    err_a, err_b = [], []
    for k in range(FOLDS):
        train_g = set(gm.gid[fold != k])
        tr = df[df.gid.isin(train_g)]
        if tr.empty:
            continue
        r, lg, h, lt = fit(tr)
        raw = tr.groupby("team").apply(lambda x: 100 * (x.pts.sum() - x.opp_pts.sum()) / x.poss.sum(), include_groups=False)
        hm = tr[tr.side > 0]
        home_margin = float((hm.pts - hm.opp_pts).mean()) if len(hm) else 0.0
        for _, g in gm[fold == k].iterrows():
            err_a.append(abs(predict(r, lg, h, lt, g.h, g.a, g.neutral) - g.margin))
            base = (raw.get(g.h, 0.0) - raw.get(g.a, 0.0)) / 2 * lt / 100 + (0.0 if g.neutral else home_margin)
            err_b.append(abs(base - g.margin))
    return {"n": len(err_a), "mae_adj": round(float(np.mean(err_a)), 3) if err_a else None,
            "mae_net": round(float(np.mean(err_b)), 3) if err_b else None}


def records(meta):
    """{team: gp, w, l, d, luck} from the final scores (the season's games table, what games.json shows): every
    game counts, whether or not its box or its possessions can be rated. A EuroCup two-leg tie can end a leg
    level: that is a draw (d), not a loss.

    luck: wins (a draw is half) above a Pythagorean expectation on points (exponent 13.91, the NBA's; FIBA
    scoring is close enough that the exponent's choice moves luck by < 1 win a season)."""
    out = {}
    for m in (meta or {}).values():
        h, a = m["home"], m["away"]
        hs, as_ = m["teams"][h]["score"], m["teams"][a]["score"]
        for t, pf, pa in ((h, hs, as_), (a, as_, hs)):
            r = out.setdefault(t, {"gp": 0, "w": 0, "l": 0, "d": 0, "pf": 0, "pa": 0})
            r["gp"] += 1
            r["w" if pf > pa else "l" if pf < pa else "d"] += 1
            r["pf"] += pf
            r["pa"] += pa
    for r in out.values():
        f, g = float(r["pf"]) ** 13.91, float(r["pa"]) ** 13.91
        r["luck"] = r["w"] + r["d"] / 2 - r["gp"] * f / (f + g) if f + g else None
    return out


def build(league, lbl):
    df = game_table(league, lbl)
    if df is None or df.empty:
        return None
    r, lg, h, lt = fit(df)
    raw = df.groupby("team").agg(pts=("pts", "sum"), opp=("opp_pts", "sum"), poss=("poss", "sum"),
                                 opp_poss=("opp_poss", "sum"))
    r["ortg"] = 100 * raw.pts / raw.poss
    r["drtg"] = 100 * raw.opp / raw.opp_poss
    r["raw_net"] = r.ortg - r.drtg
    # schedule strength: mean adjusted net of opponents, game-weighted
    opp_net = df.opp.map(r.net)
    r["sos"] = opp_net.groupby(df.team).mean()
    return {"table": r, "league_eff": lg, "home_per100": h, "tempo": lt, "test": test(df)}


if __name__ == "__main__":
    lg, lbl = sys.argv[1], sys.argv[2]
    b = build(lg, lbl)
    print(b["test"], "home per 100 (each side):", round(b["home_per100"], 2), "league eff", round(b["league_eff"], 1))
    print(b["table"].sort_values("net", ascending=False).round(1).head(20))
