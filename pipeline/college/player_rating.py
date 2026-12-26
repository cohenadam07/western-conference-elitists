"""
player_rating.py — the player rating: how good he is now, in points per 100 possessions over an average
D1 player, at any position. Savant value asks what a man has done this season against replacements at his
own position; this asks which of two men helps a team more, a guard against a center or a man on a good
team against one on a poor team, so it knows three things Savant value leaves out: his team, his position
on one scale, and his past seasons.

  1. The line. Savant value's ten box-score features (college_value.features: opponent-adjusted, pulled in
     by the settle points), how good his team is, how much box score his teammates put up beside him, his
     share of the minutes, how thin his sample is, his recruiting stars while it is thin, and his position.
     The weights are learned from who won the NEXT season: each man's line in one season against every game
     of his in the season after, by the ten men who played (fit).
  2. History. Last season's line counts as HIST possessions of this one, less if last season was thin,
     and the season before that gets a tenth.
  3. The floor. From 2024-25, where lineups exist: a ridge on every clean stint, garbage time out, for what
     the ten men's ratings do not explain. Zero is no change, LAM possessions of doubt.
  4. The scale. The five men's ratings, by minutes, add up to the team's own net rating, and the
     average D1 possession is played by a man at zero.

Offense and defense are the same steps on two targets. The line is fitted to the margin (what the men of
one side do that the other's do not) and to the total (what all ten do to the scoring), and offense is half
of the sum, defense half of the difference: the two always add up to the rating.

    python3 player_rating.py fit DIR     the weights, from the Data Room's cbb-player_games-*.parquet and
                                         cbb-coaching_games-*.parquet in DIR -> seed/player_rating.json.
                                         Once a summer, on finished seasons only; never in season
"""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cbbd_client as CC  # noqa: E402
import college_value as CV  # noqa: E402
import config as C  # noqa: E402

MODEL = os.path.join(HERE, "seed", "player_rating.json")
HIST, HIST_SOFT, TWO_BACK = 700.0, 300.0, 0.1       # chosen on 2017-18 to 2022-23, confirmed on the four after
THIN = 300.0
FIRST_FIT = "2013-14"                              # player games before this have two seasons with a gap after them
LAM = 6000.0                                        # possessions of doubt in the lineup step: 3,000 to 12,000 tie
RIDGE = 50.0
POS = ["Wing", "Forward", "Center"]                 # each against a guard
BOX = ["x_" + f for f in CV.FEATS]
LINE = BOX + ["net", "tbox", "share", "thin", "starthin"] + POS
GAME = ["home", "un", "newprog"]                    # the game's own terms, never a player's


def years_back(season, k):
    y = int(season[:4]) - k
    return f"{y}-{str(y + 1)[2:]}"


def team_table(season):
    """{team: (net, total)}: adjusted offense less defense, and how far the two together sit from the league's."""
    p = os.path.join(CC.HOME, "ratings", f"{season}.json")
    if not os.path.exists(p):
        return {}
    t = {k: (v["adjo"], v["adjd"]) for k, v in json.load(open(p))["teams"].items() if v.get("adjo") is not None and v.get("adjd") is not None}
    mid = float(np.mean([a + b for a, b in t.values()])) if t else 0.0
    return {str(k): (a - b, a + b - mid) for k, (a, b) in t.items()}


def ingredients(doc, settle, teams, beta):
    """One row a player who has played a possession: LINE, and what the later steps read."""
    P = doc["players"]
    n = len(P)
    X = CV.features(doc, settle)
    f = pd.DataFrame({"x_" + k: X[k] for k in CV.FEATS})
    f.index = [str(p[0]) for p in P]
    team = [str(p[2]) for p in P]
    f["poss"] = CV.nums(doc["samples"]["poss"], n)
    share = np.nan_to_num(CV.nums(doc["values"]["min_share"]["r"], n)) / 100
    box = sum(beta[k] * X[k] for k in CV.FEATS)
    f["tbox"] = pd.Series(share * box).groupby(pd.Series(team)).transform("sum").values
    f["net"] = [teams.get(t, (0.0, 0.0))[0] for t in team]
    f["tot"] = [teams.get(t, (0.0, 0.0))[1] for t in team]
    f["share"] = share
    f["thin"] = THIN / (np.nan_to_num(f.poss.values) + THIN)
    f["starthin"] = np.nan_to_num(CV.nums([p[16] for p in P], n)) * f.thin
    for k in POS:
        f[k] = [float(p[3] == k) for p in P]
    f["team"] = team
    f = f[f.poss > 0]
    return f[~f.index.duplicated()]


def line(f, w):
    """The box line's rating: margin and total, before the scale."""
    m = sum(w["margin"][k] * f[k] for k in LINE)
    t = sum(w["total"][k] * f[k] for k in LINE + ["tot"])
    return pd.DataFrame({"m": m, "t": t})


def with_history(now, f, last=None, f1=None, two=None):
    """now, last, two: line() of this season and the two before it, each on its own possessions."""
    out = now
    if last is not None:
        q = f1.poss.reindex(now.index).fillna(0.0)
        w = HIST * q / (q + HIST_SOFT) / (f.poss + HIST)
        out = now.mul(1 - w, axis=0) + last.reindex(now.index).fillna(0.0).mul(w, axis=0)
    if two is not None:
        b = two.reindex(now.index)
        out = out.where(b.m.isna(), (1 - TWO_BACK) * out + TWO_BACK * b)
    return out


def floor(rows, o, d, lam=LAM):
    """What the clean stints say beyond the ratings: {id: change} for offense and for defense.
    rows: rapm.load_stints. o, d: per 100, defense positive when it holds the other side down."""
    import rapm as RP
    import scipy.sparse as sp
    from scipy.sparse.linalg import lsqr
    if not rows:
        return pd.Series(dtype=float), pd.Series(dtype=float), None
    ids = sorted({e for r in rows for e in r[3] + r[4]})
    w = np.array([r[0] for r in rows], float)
    y = np.array([100.0 * r[1] / r[7] for r in rows], float)
    X = RP.design(rows, ids)
    n = len(ids)
    b0 = np.r_[o.reindex(ids).fillna(0.0).values, -d.reindex(ids).fillna(0.0).values, 0.0]
    x = X @ b0                                       # what the ten ratings expect of the possession
    Z = np.c_[np.ones(len(y)), [r[2] for r in rows], x]
    c = np.linalg.lstsq((Z.T * w) @ Z, (Z.T * w) @ y, rcond=None)[0]
    slope = max(float(c[2]), 0.5)
    M = X[:, :2 * n]
    b = lsqr(sp.diags(np.sqrt(w)) @ M, np.sqrt(w) * (y - Z @ c), damp=lam ** 0.5, iter_lim=200, atol=1e-6, btol=1e-6)[0]
    return pd.Series(b[:n] / slope, index=ids), pd.Series(-b[n:] / slope, index=ids), slope


def scaled(r, model):
    """margin and total -> offense and defense on the published scale."""
    m, t = model["scale"]["margin"] * r.m, model["scale"]["total"] * r.t
    return (m + t) / 2, (m - t) / 2


def centred(o, d, poss):
    """The average D1 possession is played by a man at zero, on each end."""
    return o - np.average(o, weights=poss), d - np.average(d, weights=poss)


PARTS = [("scoring", ["x_sceff", "x_usg", "x_tp3r", "x_ftr"]), ("playmaking", ["x_ast", "x_tov"]), ("rebounding", ["x_oreb", "x_dreb"]), ("stocks", ["x_stl", "x_blk"]),
         ("team", ["net", "tbox"]), ("minutes", ["share", "thin"]), ("recruiting", ["starthin"]), ("position", POS)]


def rate(season, F, model, rows=None):
    """One season's ratings. F: {season: ingredients}, this one and any of the two before it.
    rows: the season's clean stints (rapm.load_stints), or None where lineups are not tracked.
    -> a frame by id: o, d, r, and the parts r adds up from; and the lineup step's slope."""
    f, w = F[season], model["weights"]
    a, b = years_back(season, 1), years_back(season, 2)
    now = line(f, w)
    r = with_history(now, f, line(F[a], w) if a in F else None, F.get(a), line(F[b], w) if b in F else None)
    mean = lambda x: float(np.average(x, weights=f.poss))  # noqa: E731
    o, d = centred(*scaled(r, model), f.poss)
    c, slope = o + d, None
    if rows:
        do, dd, slope = floor(rows, o, d)
        o, d = centred(o + do.reindex(o.index).fillna(0.0), d + dd.reindex(d.index).fillna(0.0), f.poss)
    k = model["scale"]["margin"]
    out = pd.DataFrame({"o": o, "d": d, "r": o + d})
    for name, cols in PARTS:
        x = k * sum(w["margin"][z] * f[z] for z in cols)
        out[name] = x - mean(x)
    out["history"] = c - sum(out[name] for name, _ in PARTS)
    out["lineups"] = out.r - c
    return out, slope


def find_doc(season, public):
    for p in (public, CV.PUBLIC):
        if season in C.SEASONS and os.path.exists(os.path.join(p, "cbb", "s", f"{season}.json.gz")):
            return CV.read_doc(season, p)


def apply_doc(doc, season, public=CV.PUBLIC, rows=None):
    """Writes the rating, its two halves and its parts into a season's table, in place. The two seasons before
    it are read from the published tables."""
    import rapm as RP
    model = json.load(open(MODEL))
    settle = json.load(open(os.path.join(CC.HOME, "settle.json")))
    beta = json.load(open(CV.MODEL))["beta"]
    F = {}
    for s in (season, years_back(season, 1), years_back(season, 2)):
        x = doc if s == season else find_doc(s, public)
        if x is None:
            continue
        t = team_table(s)
        if not t:
            raise SystemExit(f"{s}: no team ratings in {CC.HOME}, so no player ratings for {season}")
        F[s] = ingredients(x, settle, t, beta)
    if season >= RP.FIRST and rows is None:
        rows = RP.load_stints(season)
        if not rows:
            raise SystemExit(f"{season}: no lineups in {CC.HOME}, so no player ratings (they would be box score only and look like the real thing)")
    r, slope = rate(season, F, model, rows)
    ids = [str(p[0]) for p in doc["players"]]
    col = lambda k, n: [None if x is None or not np.isfinite(x) else round(float(x), n) + 0.0 for x in r[k].reindex(ids).tolist()]  # noqa: E731
    o, d = col("o", 1), col("d", 1)
    doc["values"]["prtg_o"], doc["values"]["prtg_d"] = {"r": o}, {"r": d}
    # the halves are rounded first, so the three numbers a reader sees always add up
    doc["values"]["prtg"] = {"r": [None if a is None else round(a + b, 1) + 0.0 for a, b in zip(o, d)]}
    doc["rparts"] = {k: col(k, 2) for k in [n for n, _ in PARTS] + ["history", "lineups"]}
    doc["rating"] = {"model": model["version"], "fit": model["fit"], "games": model["games"], "past": [s for s in F if s != season], "lineups": bool(rows)}
    return slope


# ---------------------------------------------------------------- the fit
class Games:
    """A season's D1 games, by the men who played: each side's shares add up to five, by usual minutes."""

    def __init__(self, folder, season):
        import scipy.sparse as sp
        d = pd.read_parquet(os.path.join(folder, f"cbb-player_games-{season}.parquet"), columns=["gid", "team_id", "player_id", "home", "neutral", "team_pts", "opp_pts", "min", "non_d1"])
        g = pd.read_parquet(os.path.join(folder, f"cbb-coaching_games-{season}.parquet"), columns=["gid", "team", "poss"]).drop_duplicates("gid")
        d = d[(d.non_d1 == 0) & (d["min"] > 0)]
        t = d.drop_duplicates(["gid", "team_id"])
        t = t[t.groupby("gid").team_id.transform("size") == 2]
        u = t.sort_values(["gid", "home", "team_id"], ascending=[True, False, True]).drop_duplicates("gid").merge(g[["gid", "poss"]], on="gid")
        u = u[u.poss > 0]
        row = {x: i for i, x in enumerate(u.gid)}
        d = d[d.gid.isin(row)]
        am = d.groupby(["team_id", "player_id"])["min"].mean().rename("am")
        d = d.merge(am, on=["team_id", "player_id"])
        m = 5 * d.am / d.groupby(["gid", "team_id"]).am.transform("sum")
        first = dict(zip(u.gid, u.team_id))
        sign = np.array([1.0 if first[x] == t_ else -1.0 for x, t_ in zip(d.gid, d.team_id)])
        self.ids = np.unique(d.player_id)
        col = {e: i for i, e in enumerate(self.ids)}
        at = ([row[x] for x in d.gid], [col[e] for e in d.player_id])
        self.W = {"margin": sp.csr_matrix((m.values * sign, at), shape=(len(u), len(self.ids))), "total": sp.csr_matrix((m.values, at), shape=(len(u), len(self.ids)))}
        self.pts = (u.team_pts - u.opp_pts).values.astype(float)
        per = 100.0 / u.poss.values
        tot = (u.team_pts + u.opp_pts).values * per
        self.per = per
        self.y = {"margin": self.pts * per, "total": tot - tot.mean()}
        self.home = np.where(u.neutral == 1, 0, np.where(u.home == 1, 1, -1)).astype(float)
        self.team = dict(zip(d.player_id, d.team_id))
        self.season = season

    def design(self, f, cols, teams, what):
        """The men's ingredients added up over each game, with the game's own terms."""
        x = f[cols].reindex(self.ids)
        W = self.W[what]
        un = x.iloc[:, 0].isna().astype(float).values
        prog = np.array([teams.get(str(self.team[e]), (0.0, 0.0))[0 if what == "margin" else 1] for e in self.ids])
        out = [W @ x[k].fillna(0.0).values for k in cols]
        # a program's past belongs to the men who made it. Given to everyone who suits up for it (tried first), it
        # took half the credit from the men who stayed, and rated a man leaving a weak team 4 points too high; the
        # transfers say the program itself is worth nothing extra. Only men with no season behind them get it:
        # a strong program signs better freshmen
        out += [self.home if what == "margin" else np.ones(len(self.home)), W @ un, W @ (prog * un) / 5]
        return np.column_stack(out)


def ridge(X, y, lam=RIDGE):
    sd = np.sqrt((X ** 2).mean(0)) + 1e-9
    Z = X / sd
    return np.linalg.solve(Z.T @ Z + lam * np.eye(len(sd)), Z.T @ y) / sd


def learn(F, G, T, pairs):
    """The weights, from pairs of (a season, the season after)."""
    out = {}
    for what, cols in (("margin", LINE), ("total", LINE + ["tot"])):
        X = np.vstack([G[b].design(F[a], cols, T[a], what) for a, b in pairs])
        y = np.concatenate([G[b].y[what] for _, b in pairs])
        out[what] = {k: float(v) for k, v in zip(cols + GAME, ridge(X, y))}
    return out


def find_scale(F, w, seasons):
    """What makes the men, by minutes, add up to their team: the margin to its net rating, the total to its total."""
    s = {}
    for what, c, t in (("margin", "m", "net"), ("total", "t", "tot")):
        a, b = [], []
        for x in seasons:
            r = with_history(line(F[x], w), F[x], *([line(F[years_back(x, 1)], w), F[years_back(x, 1)]] if years_back(x, 1) in F else [None, None]),
                             line(F[years_back(x, 2)], w) if years_back(x, 2) in F else None)
            g = (r[c] * F[x].share).groupby(F[x].team).sum()
            n = F[x].groupby("team")[t].first()
            a.append(g - g.mean()); b.append(n - n.mean())
        a, b = np.concatenate(a), np.concatenate(b)
        s[what] = float((a * b).sum() / (a * a).sum())
    return s


def tables(seasons, public=CV.PUBLIC):
    settle = json.load(open(os.path.join(CC.HOME, "settle.json")))
    beta = json.load(open(CV.MODEL))["beta"]
    T = {s: team_table(s) for s in seasons}
    return {s: ingredients(CV.read_doc(s, public), settle, T[s], beta) for s in seasons}, T


def finished():
    return [s for s in C.SEASONS if s != C.CURRENT]


def fit(folder):
    """The weights on every finished pair of seasons, and the scale on every finished season."""
    F, T = tables(finished())
    pairs = [(a, years_back(a, -1)) for a in finished() if a >= FIRST_FIT and years_back(a, -1) in F]
    G = {b: Games(folder, b) for _, b in pairs}
    w = learn(F, G, T, pairs)
    model = {"version": 1, "fit": f"{pairs[0][0]} to {pairs[-1][1]}: a season's line against the next season's games", "games": int(sum(len(g.pts) for g in G.values())),
             "scale": {k: round(v, 4) for k, v in find_scale(F, w, [s for s in finished() if s >= FIRST_FIT]).items()},
             "weights": {k: {a: round(b, 5) for a, b in v.items()} for k, v in w.items()}}
    json.dump(model, open(MODEL, "w"), indent=1)
    print(json.dumps(model))
    return model


if __name__ == "__main__":
    {"fit": fit}[sys.argv[1]](sys.argv[2])
