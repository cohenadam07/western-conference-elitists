"""
next_wild.py: how every game was won (public/cbb/next/wild-<season>.json.gz): the wildest games and the biggest comebacks, by each side's
chance to win at the start of every possession. The page draws the line for one game itself (05l-game.js), by the same formula.

    chance = Normal((margin + a x ball + b x our pregame margin x T^c) / sqrt(s0^2 + s1^2 x T))      T = seconds left / 2400

The last two minutes, of the game or of an overtime, are played out trip by trip instead (next_lead.py), blended in from 2:00 to 0:30.
Fitted on 2025-26 and tested on 2,180 games of 2026-27 (research/cbb-next/flow/ours.py, ends.py). The pregame margin is the Predictions tab's own,
made before the game; no betting line is used. Possessions are on file from 2025-26.
"""
import functools
import os

import next_data as D
import numpy as np
import pandas as pd
from scipy.special import ndtr, ndtri

Q = [1.198, 15.6302, .4627, 1.4447, .8579]           # s0, s1, a, b, c: seed-like, not refitted during a season
FROM = 2025
COLS = ["gid", "date", "home", "away", "hp", "ap", "ot", "drama", "low", "down", "left", "period", "changes"]
BACK = 10                                            # a comeback: down at a point where even an equal team would be under 10%. A long shot falling behind early is an upset
SHOW = 100                                           # games in each list


@functools.lru_cache(None)
def ending():
    """next_lead.py's table: [second - 1][margin of the team with the ball + 15][our pregame margin for it], a share; and those margins."""
    x = D.rd("cbb", "next", "lead")
    k = len(x["end"][0]) // 31
    return np.array(x["end"], float).reshape(len(x["end"]), 31, k) / 1000, x["mus"]


def played_out(m, left, ball, mu):
    """The home side's chance in the last two minutes, from the table; nobody known to have the ball (0) is half and half."""
    E, (lo, step) = ending()

    def has(m, mu):
        x = np.clip((mu - lo) / step, 0, E.shape[2] - 1)
        i = np.minimum(x.astype(int), E.shape[2] - 2)
        r, c = np.clip(np.rint(left).astype(int), 1, len(E)) - 1, np.clip(m, -15, 15).astype(int) + 15
        return E[r, c, i] * (1 - (x - i)) + E[r, c, i + 1] * (x - i)
    a, b = has(m, mu), 1 - has(-m, -mu)
    return np.where(ball > 0, a, np.where(ball < 0, b, (a + b) / 2))


def chance(m, left, ball, mu):
    """The home side's chance: its margin, the seconds left (in overtime, of that overtime), who has the ball (+1 home), our pregame margin."""
    m, left, ball, mu = np.broadcast_arrays(*(np.asarray(v, float) for v in (m, left, ball, mu)))
    T = left / 2400
    z = (m + Q[2] * ball + Q[3] * mu * T ** Q[4]) / np.sqrt(Q[0] ** 2 + Q[1] ** 2 * T)
    w = np.clip((120 - left) / 90, 0, 1) * (np.abs(m) <= 15)
    return ndtr(np.where(w > 0, (1 - w) * z + w * ndtri(np.clip(played_out(m, left, ball, mu), .0005, .9995)), z))


def pregame(season):
    """{gid: our margin for the home side, made before the game}. A replay stops the day the real predictions start; from then on they are in the locked file."""
    g, m = D.games(season), {}
    for kind in ("replay", "locked"):                                                  # the one really made before the game wins
        if kind == "locked" and not os.path.exists(os.path.join(D.F.PUBLIC, "cbb", "predictions", f"games-locked-{season}.json.gz")):
            continue
        x = D.rd("cbb", "predictions", f"games-{kind}-{season}")
        t = [str(r[0]) for r in x["teams"]]
        m.update({(x["days"][d], t[h], t[a]): v / 10 for d, h, a, v in zip(x["d"], x["h"], x["a"], x["m"])})
    return {i: m[k] for i, *k in zip(g.gid, g.date.dt.strftime("%Y-%m-%d"), g.home, g.away) if tuple(k) in m for k in [tuple(k)]}


def states(season):
    """One row a possession, in order: the home margin as it began, from adding up the points. A game whose points don't add to its score is left out."""
    g, mu, p = D.games(season).set_index("gid"), pregame(season), []
    for f in sorted(os.listdir(os.path.join(D.F.PUBLIC, "cbb", "pos", season))):
        d = D.rd("cbb", "pos", season, f.split(".")[0])
        k = [d["cols"].index(c) for c in ("gid", "period", "start", "end", "first_action", "pts", "margin")]
        p += [[str(d["team"]), *(r[i] for i in k)] for r in d["rows"]]
    p = pd.DataFrame(p, columns=["team", "gid", "period", "start", "end", "first", "pts", "own"])
    p = p[p.gid.isin(g.index) & p.gid.isin(mu) & ~((p.start == 0) & (p.pts == 0))].copy()              # nobody has a chance to score with no time left
    p["ball"] = np.where(p.team == p.gid.map(g.home), 1, -1)
    by = ["gid", "period", "start", "end", "first"]
    p = p.sort_values([*by, "ball"], ascending=[True, True, False, False, False, False], kind="stable").reset_index(drop=True)
    # two possessions at the same second: the score each began with says which came first (the page does the same, flowOf)
    n, s, had = p.shift(-1), p.ball * p.pts, p.ball * p.own
    tie = (p.gid.eq(n.gid) & p[by[1:]].fillna(-1).eq(n[by[1:]].fillna(-1)).all(axis=1)) & (p.ball != n.ball) & (had.shift(-1) + s.shift(-1) == had) & (had + s != had.shift(-1))
    i = np.arange(len(p))
    k = np.flatnonzero(tie.values)
    i[k], i[k + 1] = k + 1, k
    p = p.iloc[i].reset_index(drop=True)
    s = p.ball * p.pts
    run = s.groupby(p.gid).cumsum()
    p["m"], p["left"], p["mu"], p["fin"] = run - s, np.where(p.period == 1, p.start + 1200, p.start), p.gid.map(mu), p.gid.map(g.m)
    p = p[p.gid.map(run.groupby(p.gid).last()) == p.fin].copy()
    p["p"] = chance(p.m.values.astype(float), p.left.values.astype(float), p.ball.values, p.mu.values)
    return p


def games(season):
    """One row a game. drama: how far the chance travelled in all (1 = from 0 to 100% once). low: the lowest the winner ever was, how far
    down with how long left. changes: lead changes."""
    g, out = D.games(season).set_index("gid"), []
    for i, x in states(season).groupby("gid", sort=False):
        o, won = g.loc[i], x.fin.iloc[0] > 0
        p, m = np.r_[x.p.values, float(won)], x.m.values
        w = p if won else 1 - p
        j, s = int(w[:-1].argmin()), np.sign(np.r_[m, x.fin.iloc[0]])
        s = s[s != 0]
        out.append([i, o.date.strftime("%Y-%m-%d"), o.home, o.away, int(o.home_pts), int(o.away_pts), int(o.ot), round(float(np.abs(np.diff(p)).sum()), 2), round(100 * float(w[j]), 2),
                    int(-m[j] if won else m[j]), int(x.left.values[j]), int(x.period.values[j]), int((np.diff(s) != 0).sum()), 100 * float(chance(-abs(m[j]), x.left.values[j], 0, 0.)) if (m[j] < 0) == won else 100.])
    return pd.DataFrame(out, columns=COLS + ["even"])


def without(season, have):
    """Why the other games have no line: [the site doesn't trust the play-by-play, no prediction from before the game, the points don't add up]."""
    g, mu = D.games(season), pregame(season)
    g = g[~g.gid.isin(have)]
    ok, told = g.pbp_ok.astype(bool), g.gid.isin(mu)
    return [int((~ok).sum()), int((ok & ~told).sum()), int((ok & told).sum())]


def gate(d, old, now):
    """Reasons not to publish, in words. now: next_refresh.site()."""
    bad, at = [], {c: i for i, c in enumerate(d["cols"])}

    def want(ok, why):
        if not ok:
            bad.append("wild: " + why)
    want(d["games"] >= .95 * d["of"] and d["of"] > 0, f"only {d['games']} of {d['of']} games add up to their final score")
    want(d["of"] >= .99 * len(now["games"]), f"{d['of']} games, but the site has {len(now['games'])}")
    p = d["rate"].get("poss", {})
    want(len(p) >= .95 * d["of"] and all(40 <= v <= 130 for v in p.values()), f"possessions for {len(p)} of {d['of']} games, or a count no game has")
    want(1.5 <= d["typical"] <= 5, f"a normal game swings {d['typical']} times")
    n, of = d["under5"]
    want(of == d["games"] and n <= .08 * of, f"{n} of {of} winners were under 5%, more than the chance allows")          # a true 5% line gives at most about 5 in 100
    key = {(str(x.date())[:10], a, b): 1 for x, a, b in zip(now["games"].date, now["games"].home, now["games"].away)}
    for k, c, up in (("wildest", "drama", True), ("comebacks", "low", False)):
        v = [r[at[c]] for r in d[k]]
        want(len(v) >= 10 and v == sorted(v, reverse=up) and len({r[at["gid"]] for r in d[k]}) == len(v), f"{k} is short, out of order or has a game twice")
        want(all((r[at["date"]], r[at["home"]], r[at["away"]]) in key and r[at["hp"]] != r[at["ap"]] and 0 <= r[at["low"]] <= 100 and 0 <= r[at["left"]] <= 2400 for r in d[k]), f"{k} has a game or a line that cannot be")
    want(all(r[at["down"]] > 0 for r in d["comebacks"]), "a comeback from a team that was not behind")
    want(d["games"] + sum(d["no"]) == d["of"] and d["no"][2] <= .01 * d["of"], f"{d['of']} games, {d['games']} with a line and {d['no']} without")
    if old:                                                                            # ESPN rewrites a log now and then, and the site stops trusting it. Nothing else may take a game away
        pulled = max(0, d["no"][0] - old["no"][0])
        want(d["of"] >= old["of"] and d["games"] >= old["games"] - pulled, f"{d['games']} games, down from {old['games']}, and only {pulled} lost their play-by-play")
    return bad


def docs(season, through, rate):
    a = games(season)
    tidy = lambda q: q[COLS].values.tolist()                                           # noqa: E731
    return {"wild": dict(season=season, through=through, cols=COLS, q=Q, rate=rate, games=len(a), of=len(D.games(season)), no=without(season, set(a.gid)), typical=round(float(a.drama.median()), 1),
                         under5=[int((a.low < 5).sum()), len(a)], wildest=tidy(a.sort_values(["drama", "gid"], ascending=[False, True]).head(SHOW)),
                         comebacks=tidy(a[(a.down > 0) & (a.even < BACK)].sort_values(["low", "gid"]).head(SHOW)))}
