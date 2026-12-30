"""
next_matchups.py: what a defense does to each kind of player, against that player's own usual (public/cbb/next/matchups.json.gz, rebuilt each
morning by next_refresh.py). A team's How they play tab and a player's page for one game read it.

A man's night is expected to be his usual x what that defense does to everybody x what it does to his position beyond that x the site. The last two
are pulled toward "no different" by how little they carried over in finished seasons (seed/next/matchups.json.gz, fitted by
research/cbb-next/matchups/fit.py on 2009-10 to 2020-21 and tested on the five seasons after).

What held up, and so what is in the file (research/cbb-next/matchups/RESULTS.md): a defense does change WHO shoots against it, by position, and some of
who scores. What did not, and so is not here: making one kind of player miss. A center who shot badly against a team says nothing about the next one.

Who beats them (beaters): the best nights against a team this season next to each man's own usual, in game score. What happened, not a forecast: a man who
had a big night against a team did no better than against anybody else the next time they met (research/cbb-next/matchups/beats.py).
"""
import next_data as D                       # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

POS = ["Guard", "Wing", "Forward", "Center"]
STATS = {"fga": "fga", "pts": "pts"}                                 # counted for every 40 minutes; ts is of the shots and trips he takes
LEAST_MIN, LEAST_GAMES, LEAST_AGAINST = 10, 8, 5                     # a night, a usual, a defense
BEST = ["player_id", "team_id", "gid", "date", "score", "usual", "pts", "reb", "ast", "team_pts", "opp_pts"]


def tries(p):
    return p.fga + .475 * p.fta


def panel(season, least=LEAST_GAMES):
    """Every night of 10 or more minutes against a D1 team by a man with a usual. season: D.logs' own"""
    p, q = D.logs(season), D.players(season)
    p = p[(p.non_d1 == 0) & (p["min"] >= LEAST_MIN)]
    p = p[p.groupby("player_id").gid.transform("size") >= least]
    p = p.assign(pos=p.player_id.map(q.set_index("id").pos), site=np.where(p.neutral == 1, 0, np.where(p.home == 1, 1, -1)))
    return p[p.pos.isin(POS)].sort_values(["date", "gid", "team_id", "player_id"], ignore_index=True)


def value(p, stat):
    """-> what he did (a rate) and its weight"""
    if stat == "ts":
        w = tries(p).values.astype(float)
        return np.divide(p.pts.values / 2, w, out=np.zeros(len(p)), where=w > 0), w
    w = p["min"].values.astype(float)
    return p[stat].values / w, w


def fit(p, stat, rows=None, ko=0.):
    """-> (a man's usual by code, a defense's effect on everybody by code, the site's, the men's codes, the defenses'). Worked out on `rows` only."""
    y, w = value(p, stat)
    w = w if rows is None else np.where(rows, w, 0.)
    P, O = p.player_id.factorize()[0], p.opponent_id.factorize()[0]
    nP, nO, S, op, site = P.max() + 1, O.max() + 1, p.site.values.astype(float), np.ones(O.max() + 1), 0.
    for _ in range(25):
        x = op[O] * (1 + site * S)
        d = np.bincount(P, w * x, nP)
        us = np.divide(np.bincount(P, w * y, nP), d, out=np.zeros(nP), where=d > 0)
        e = w * us[P] * (1 + site * S)
        op = (np.bincount(O, w * y, nO) + ko) / (np.bincount(O, e, nO) + ko + 1e-12)
        op = np.where(np.bincount(O, e, nO) + ko > 0, op, 1.)
        e = w * us[P] * op[O]
        site = float((S * (w * y - e)).sum() / (S * S * e).sum())
    return us, op, site, P, O


def by_position(p, stat, F, rows=None, kt=0.):
    """What is left for each position after the rest, a share: rows defenses, columns POS. And what was expected of them, its weight."""
    us, op, site, P, O = F
    y, w = value(p, stat)
    w = w if rows is None else np.where(rows, w, 0.)
    e, c = w * us[P] * op[O] * (1 + site * p.site.values), O * 4 + p.pos.map(POS.index).values
    n = np.bincount(c, e, len(op) * 4).reshape(-1, 4)
    k = np.broadcast_to(np.asarray(kt, float), n.shape)
    return np.divide(np.bincount(c, w * y, len(op) * 4).reshape(-1, 4) + k, n + k, out=np.ones(n.shape), where=n + k > 0), n


def beaters(g):
    """g: next_refresh.scores(). -> {defense: {up: [nights a man beat his usual, nights], best: his five best, a man once}}, and D1's share.
    His usual is the average of his other games against D1 teams, as on his page for one game."""
    k = g.groupby("player_id").score
    n = k.transform("size")
    g = g.assign(usual=(k.transform("sum") - g.score) / (n - 1).clip(lower=1))[(n >= LEAST_GAMES) & (g["min"] >= LEAST_MIN)]
    g = g.assign(gap=g.score - g.usual, date=g.date.dt.strftime("%Y-%m-%d")).sort_values(["gap", "gid", "player_id"], ascending=[False, True, True])
    out = {}
    for o, q in g.groupby("opponent_id"):
        b = q[q.gap > 0].drop_duplicates("player_id").head(5)
        out[o] = dict(up=[int((q.gap > 0).sum()), len(q)], best=[[r[c] if isinstance(r[c], str) else round(float(r[c]), 1) if c in ("score", "usual") else int(r[c]) for c in BEST] for r in b.to_dict("records")])
    return out, round(100 * float((g.gap > 0).mean()), 1)


def docs(season, through, g):
    k, p = D.frozen("matchups"), panel(season)
    ids, teams = p.opponent_id.factorize()[1], set(D.teams(season).id)
    games = p.groupby("opponent_id").gid.nunique()
    out = {}
    nights = p.groupby(["opponent_id", "pos"]).size()
    for s in [*STATS, "ts"]:
        raw = fit(p, s)
        F = fit(p, s, ko=k[s]["all"])
        t_raw, n = by_position(p, s, raw)
        t, _ = by_position(p, s, F, kt=k[s]["pos"] if s != "ts" else 1e12)
        for i, o in enumerate(ids):
            if o not in teams or games[o] < LEAST_AGAINST:
                continue
            r = out.setdefault(o, dict(games=int(games[o]), n=[int(nights.get((o, q), 0)) for q in POS]))
            if s == "ts":
                r["ts"] = [round(100 * (float(v) - 1), 1) for v in (raw[1][i], F[1][i])]
            else:                                                                       # so far, and what to expect; both with what it does to everybody in
                r[s] = [[round(100 * (float(a * b) - 1), 1) if m > 0 else None for a, b, m in zip([raw[1][i]] * 4, t_raw[i], n[i])], [round(100 * (float(F[1][i] * b) - 1), 1) for b in t[i]]]
    beat, up = beaters(g)
    for o, r in out.items():
        r |= beat[o]
    rows = {q: (p.pos == q).values for q in POS}
    usual = {s: [round(40 * float(value(p, s)[0][m] @ value(p, s)[1][m] / value(p, s)[1][m].sum()), 1) for m in rows.values()] for s in STATS}
    return {"matchups": dict(through=through, pos=POS, usual=usual, up=up, best=BEST, men=int(p.player_id.nunique()), nights=len(p), teams=dict(sorted(out.items())))}


def gate(d, old, now):
    """Reasons not to publish, in words. now: next_refresh.site()."""
    bad, T = [], d["teams"]

    def want(ok, why):
        if not ok:
            bad.append("matchups: " + why)
    want(set(T) <= now["ids"] and len(T) >= .9 * len(now["ids"]), f"{len(T)} defenses of {len(now['ids'])} teams")
    want(all(sum(r["n"]) >= LEAST_AGAINST * 4 and r["games"] >= LEAST_AGAINST for r in T.values()), "a defense with too few nights against it")
    for s in STATS:
        a, b = (np.array([[np.nan if v is None else v for v in r[s][j]] for r in T.values()], float) for j in (0, 1))
        want(np.nanmax(np.abs(b)) <= 60 and np.abs(np.nanmean(b)) <= 3, f"{s}: what to expect runs {np.nanmean(b):.1f}% on average and to {np.nanmax(np.abs(b)):.0f}%")
        want(np.nanstd(b) < np.nanstd(a), f"{s}: what to expect is wilder than what happened")
    want(43 <= d["up"] <= 52, f"{d['up']}% of nights beat a man's usual: about 48% do")
    for r in T.values():
        gap = [b[4] - b[5] for b in r["best"]]
        if not (0 <= r["up"][0] <= r["up"][1] and len(gap) == len({b[0] for b in r["best"]}) == min(5, len(gap)) and all(x >= -.1 for x in gap) and all(x >= y - .11 for x, y in zip(gap, gap[1:]))):
            want(False, "the best nights against a team are out of order")
            break
    if old:
        want(d["nights"] >= .99 * old["nights"], f"{d['nights']} nights, down from {old['nights']}")
    return bad
