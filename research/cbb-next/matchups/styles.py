"""
Can a style of play beat a team that is better? Adam, Dec 30, 2026: "The Mavs were really good, much better than the pacers ... So despite the Mavs
being the better team, the pacers perfectly countered them." 15 finished seasons, D1 games. A leftover = the margin less what the two teams' strengths and
the site said. Three questions, each on games the numbers had not seen:
  pairs     two teams meet twice: is the first leftover repeated in the second? (against the same schedule played by dice, where the answer is luck)
  counters  one rule for everybody: does style A do better than it should against style B? every pair of styles, learned on 2009-10 to 2020-21, scored on the five after
  own       one team's own weakness: has THIS team done worse than it should against, say, fast teams, and does that go on after Feb 1?
    python3 styles.py     from the repo root or here; about 2 minutes. Writes styles.json
"""
import os, sys, json
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../pipeline/college"))
import next_data as D
import numpy as np, pandas as pd

STY = ["pace", "threes taken", "two-point shooting", "rebounding", "free throws drawn", "assists", "turnovers forced", "threes allowed", "height", "one-man team"]


def games(s):
    g = D.games(s); g = g[g.m.notna()].copy()
    return g.assign(home=g.home.astype(str), away=g.away.astype(str), S=1 - g.neutral.astype(int)).sort_values(["date", "gid"], ignore_index=True)


def strength(H, A, S, m, n, k=2.):
    """Ridge: a number a team and the home edge, from these games"""
    X = np.zeros((n + 1, n + 1)); y = np.zeros(n + 1)
    np.add.at(X, (H, H), 1); np.add.at(X, (A, A), 1); np.add.at(X, (H, A), -1); np.add.at(X, (A, H), -1)
    np.add.at(X, (H, n), S); np.add.at(X, (n, H), S); np.add.at(X, (A, n), -S); np.add.at(X, (n, A), -S); X[n, n] += (S * S).sum()
    np.add.at(y, H, m); np.add.at(y, A, -m); y[n] += (S * m).sum()
    X[np.arange(n), np.arange(n)] += k; X[n, n] += 1e-6
    b = np.linalg.solve(X, y); return b[:n], b[n]


def styles(s, gids, ids):
    """Each team's style from the box scores of these games only, in standard deviations. ids: teams in order"""
    p = D.logs(s); p = p[(p.non_d1 == 0) & p.gid.isin(gids)]; ht = pd.to_numeric(D.players(s).set_index("id").ht, errors="coerce")
    p = p.assign(h=p.player_id.map(ht) * p["min"], hm=p["min"].where(p.player_id.map(ht).notna(), 0), top=p.pts)
    t = p.groupby(["gid", "team_id", "opponent_id"]).agg(**{c: (c, "sum") for c in ["fga", "fgm", "fg3m", "fg3a", "fta", "ast", "tov", "reb", "pts", "h", "hm"]}, top=("top", "max")).reset_index()
    t["poss"] = t.fga + .475 * t.fta + t.tov
    o = t.drop(columns="opponent_id").rename(columns=dict(team_id="opponent_id")); t = t.merge(o, on=["gid", "opponent_id"], suffixes=("", "_o"))
    a = t.groupby("team_id").sum(numeric_only=True).reindex(ids); n = t.groupby("team_id").size().reindex(ids)
    miss = (a.fga - a.fgm).clip(lower=1)
    z = pd.DataFrame({"pace": a.poss / n, "threes taken": a.fg3a / a.fga, "two-point shooting": (a.fgm - a.fg3m) / (a.fga - a.fg3a), "rebounding": a.reb / a.reb_o, "free throws drawn": a.fta / a.fga,
                      "assists": a.ast / a.fgm, "turnovers forced": a.tov_o / a.poss_o, "threes allowed": a.fg3a_o / a.fga_o, "height": a.h / a.hm, "one-man team": a.top / a.pts})[STY]
    z = (z - z.mean()) / z.std(); return z.clip(-3, 3).fillna(0).values, n.fillna(0).values


def season(s):
    g = games(s); ids = sorted(set(g.home) | set(g.away)); at = {t: i for i, t in enumerate(ids)}; n = len(ids)
    H, A, S, m = g.home.map(at).values, g.away.map(at).values, g.S.values.astype(float), g.m.values.astype(float)
    # pairs: strengths from the whole season
    def twice(m):
        b, h = strength(H, A, S, m, n); r = m - (b[H] - b[A] + h * S)
        lo = np.minimum(H, A); hi = np.maximum(H, A); r = np.where(H == lo, r, -r); q = pd.DataFrame(dict(k=lo * n + hi, r=r)); q["i"] = q.groupby("k").cumcount()
        w = q[q.i < 2].pivot(index="k", columns="i", values="r").dropna(); return w[0].values, w[1].values
    b, h = strength(H, A, S, m, n); r = m - (b[H] - b[A] + h * S); rng = np.random.default_rng(D.year(s)); sd = r.std() * 1.04
    dice = [twice(b[H] - b[A] + h * S + rng.normal(0, sd, len(m))) for _ in range(20)]
    # what was known on Feb 1, and the games after
    early = (g.date < pd.Timestamp(f"{D.year(s) + 1}-02-01")).values; e, l = np.flatnonzero(early), np.flatnonzero(~early)
    b, h = strength(H[e], A[e], S[e], m[e], n); Z, cnt = styles(s, set(g.gid[early]), ids)
    r = m - (b[H] - b[A] + h * S)
    return dict(s=s, pair=twice(m), dice=dice, H=H, A=A, e=e, l=l, r=r, Z=Z, n=n)


def corr(x, y): return float(np.corrcoef(x, y)[0, 1])


if __name__ == "__main__":
    past = [s for s in D.SEASONS if s < D.NOW]
    with ProcessPoolExecutor(4) as ex: R = list(ex.map(season, past))
    out = dict(seasons=past)
    x, y = (np.concatenate([q["pair"][i] for q in R]) for i in (0, 1)); luck = [corr(*(np.concatenate([q["dice"][k][i] for q in R]) for i in (0, 1))) for k in range(20)]
    out["pairs"] = dict(n=len(x), r=round(corr(x, y), 4), by_luck=round(float(np.mean(luck)), 4), luck_sd=round(float(np.std(luck)), 4)); print(out["pairs"])
    # counters: antisymmetric products, so swapping the teams swaps the sign
    iu = [(i, j) for i in range(len(STY)) for j in range(i + 1, len(STY))]
    F = lambda q, w: np.stack([q["Z"][q["H"][w], i] * q["Z"][q["A"][w], j] - q["Z"][q["A"][w], i] * q["Z"][q["H"][w], j] for i, j in iu], 1)
    L = lambda q, w: q["Z"][q["H"][w]] - q["Z"][q["A"][w]]                     # what a style is worth against everybody
    tr, te = [q for q in R if q["s"] <= "2020-21"], [q for q in R if q["s"] > "2020-21"]
    X1, X2, yt = np.concatenate([L(q, q["l"]) for q in tr]), np.concatenate([F(q, q["l"]) for q in tr]), np.concatenate([q["r"][q["l"]] for q in tr])
    V1, V2, yv = np.concatenate([L(q, q["l"]) for q in te]), np.concatenate([F(q, q["l"]) for q in te]), np.concatenate([q["r"][q["l"]] for q in te])
    a = np.linalg.solve(X1.T @ X1 + 50 * np.eye(X1.shape[1]), X1.T @ yt); rt, rv = yt - X1 @ a, yv - V1 @ a
    best = []
    for k in (0, 1000, 3000, 10000, 30000, 100000):
        folds = np.arange(len(rt)) % 5; sse = 0
        for f in range(5):
            w = folds != f; c = np.linalg.solve(X2[w].T @ X2[w] + (k + 1e-6) * np.eye(len(iu)), X2[w].T @ rt[w]); sse += ((rt[~w] - X2[~w] @ c) ** 2).sum()
        best.append((sse, k))
    k = min(best)[1]; c = np.linalg.solve(X2.T @ X2 + (k + 1e-6) * np.eye(len(iu)), X2.T @ rt); p = V2 @ c
    se = np.sqrt((rt ** 2).mean()); top = sorted(((float(X2[:, i] @ rt / np.sqrt((X2[:, i] ** 2).sum()) / se), float(V2[:, i] @ rv / np.sqrt((V2[:, i] ** 2).sum()) / se), STY[iu[i][0]], STY[iu[i][1]], float(X2[:, i] @ rt / (X2[:, i] ** 2).sum())) for i in range(len(iu))), key=lambda t: -abs(t[0]))
    out["counters"] = dict(games_learned=len(rt), games_scored=len(rv), pull=k, r=round(corr(p, rv), 4), miss_without=round(float(np.sqrt((rv ** 2).mean())), 4), miss_with=round(float(np.sqrt(((rv - p) ** 2).mean())), 4), typical_size=round(float(np.abs(p).mean()), 3), biggest=round(float(np.abs(p).max()), 2),
                           pairs=[dict(a=t[2], b=t[3], z_learned=round(t[0], 1), z_after=round(t[1], 1), points=round(t[4], 2)) for t in top[:12]]); print(json.dumps(out["counters"], indent=0))
    # own: each team's own slope on the other team's style
    out["own"] = {}
    for j, name in enumerate(STY):
        P = {k: [] for k in (0., 5., 15., 40., 100., 300., 1000.)}; Y = []; yr = []
        for q in R:
            H, A, r, z = q["H"], q["A"], q["r"], q["Z"][:, j]; e, l = q["e"], q["l"]; T = np.concatenate([H[e], A[e]]); Q = np.concatenate([z[A[e]], z[H[e]]]); rr = np.concatenate([r[e], -r[e]])
            cn = np.bincount(T, minlength=q["n"]).clip(1); mq, mr = np.bincount(T, Q, q["n"]) / cn, np.bincount(T, rr, q["n"]) / cn
            sxy = np.bincount(T, (Q - mq[T]) * (rr - mr[T]), q["n"]); sxx = np.bincount(T, (Q - mq[T]) ** 2, q["n"])
            for k in P: s1 = sxy / (sxx + k + 1e-9); P[k].append(s1[H[l]] * (z[A[l]] - mq[H[l]]) - s1[A[l]] * (z[H[l]] - mq[A[l]]))
            Y.append(r[l]); yr += [q["s"]] * len(l)
        Y = np.concatenate(Y); yr = np.array(yr); t1 = yr <= "2020-21"; P = {k: np.concatenate(v) for k, v in P.items()}
        k = min(P, key=lambda k: ((Y - P[k])[t1] ** 2).sum()); none = ((Y[~t1]) ** 2).mean(); w = ((Y - P[k])[~t1] ** 2).mean(); q5 = P[40.]
        out["own"][name] = dict(r=round(corr(q5, Y), 4), pull=k, off_the_squared_miss=round(100 * (1 - w / none), 3), n=len(Y))
        print(name, out["own"][name], flush=True)
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "styles.json"), "w"), indent=1)
