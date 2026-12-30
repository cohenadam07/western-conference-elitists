"""
star_wins.py: what wins, beside what teams pay for (called by forecast_fit.py)

study()   Do the same points win more when one star scores them?

Every game since 2008-09 with a rotation on file: the margin per 100 possessions against the gap between the two teams' talent,
and against how much of that talent sits in players over a line. Talent is each man's forecast level, made before the season
(regular season) or before the playoffs, times his usual minutes, so neither the result nor the coach's choices that night
leak in. If stars won more than their points say, the second number would be above zero.

missed()  What does a team lose when a regular sits? (Adam, Dec 24, 2026, on Darius Acuff Jr. as the 7th best contract: "it's all just volume")
Every man since 2008-09 who played 24 minutes a game in 20 or more of his team's games and missed 5 or more, with no other regular out in
those: the margin with him less the margin without him, for who was played and where. It is set against his level, forecast the summer
before, and his minutes, which leaves how good the man behind him was. Teams pay an average starter as if that man were far worse than
he is, and pay for shots; title_price.py says what the price makes of both.
"""
import gzip
import json
import os

import numpy as np

import forecast as F

LINE, UNKNOWN = 2.0, -2.0        # points per 100 above average that make a star here; a man with no forecast


def read(kind, y):
    with gzip.open(os.path.join(F.ROOT, "public", "bcs", "data", kind, F.season(y) + ".json.gz"), "rt", encoding="utf-8") as f:
        d = json.load(f)
    return {k: i for i, k in enumerate(d["columns"])}, d["rows"]


def study(b, lev):
    level = {(i, y): v for i, y, v in zip(b.id, b.y, lev[:, 0]) if not np.isnan(v)}
    games = {"RS": [], "PO": []}
    for y in range(2008, int(b.y.max()) + 1):
        c, rows = read("rotation", y)
        night, usual = {}, {}
        for r in rows:
            m = sum(q - p for p, q in r[c["intervals"]]) / 60
            night.setdefault((r[c["gid"]], r[c["team"]]), {})[r[c["pid"]]] = m
            if r[c["kind"]] == "RS":
                usual.setdefault((r[c["team"]], r[c["pid"]]), []).append(m)
        usual = {k: sum(v) / len(v) for k, v in usual.items()}
        c, rows = read("games", y)
        for r in rows:
            kind = r[c["type"]]
            if not r[c["home"]] or kind not in games or not r[c["poss"]]:
                continue
            sides = []
            for team in (r[c["team"]], r[c["opp"]]):
                men = night.get((r[c["gid"]], team), {})
                if sum(men.values()) < 200:
                    break
                share = np.array([usual.get((team, i), m) for i, m in men.items()])
                lv = np.array([level.get((i, y if kind == "PO" else y - 1), UNKNOWN) for i in men])
                share = 5 * share / share.sum()
                sides.append(np.array([(share * lv).sum(), (share * np.maximum(lv - LINE, 0)).sum()]))
            if len(sides) == 2:
                games[kind].append((y, *sorted((r[c["team"]], r[c["opp"]])), 100 * r[c["margin"]] / r[c["poss"]], *(sides[0] - sides[1])))
    out = {}
    for kind, g in games.items():
        x, y = np.array([[1, r[4], r[5]] for r in g]), np.array([r[3] for r in g])
        inv = np.linalg.inv(x.T @ x)
        be = inv @ x.T @ y
        # games between the same two teams in one season are not separate evidence
        pair = {k: i for i, k in enumerate(dict.fromkeys(r[:3] for r in g))}
        s = np.zeros((len(pair), 3))
        np.add.at(s, [pair[r[:3]] for r in g], x * (y - x @ be)[:, None])
        se = np.sqrt(np.diag(inv @ s.T @ s @ inv))
        out[{"RS": "regular season", "PO": "playoffs"}[kind]] = {"games": len(g), "a_point_of_talent": round(float(be[1]), 2), "more_if_a_star": round(float(be[2]), 2), "give_or_take": round(1.96 * float(se[2]), 2)}
    return out


REGULAR, OTHERS = 24, 12        # minutes a game that make a regular; and how many more another man played with him in, which means that man was out too


def missed(b, lev):
    """{"cases", "man_behind": points per 100 under average the man behind a regular was, "for_a_point": what a point of level was worth beside it,
    "for_usage": what a point of usage over his position was worth beyond his level, as far as he makes his shots (forecast.carried), "for_less": what a point
    of usage under it cost}, each with how far off it could be (95 in 100)."""
    said = {(i, y): (v, u, min(raw, 0)) for i, y, v, u, raw in zip(b.id, b.y, lev[:, 0], F.carried(b.f_usg, b.f_ts), b.f_usg) if not np.isnan(v)}
    out = []
    for y in range(2008, int(b.y.max()) + 1):
        c, rows = read("rotation", y)
        night = {}
        for r in rows:
            if r[c["kind"]] == "RS":
                night.setdefault(r[c["team"]], {}).setdefault(r[c["gid"]], {})[r[c["pid"]]] = sum(q - p for p, q in r[c["intervals"]]) / 60
        c, rows = read("games", y)
        rows = [(r[c["gid"]], r[c["team"]], r[c["opp"]], 100 * r[c["margin"]] / r[c["poss"]], 1.2 if r[c["home"]] else -1.2) for r in rows if r[c["type"]] == "RS" and r[c["poss"]]]
        team = {}
        for _, t, _, margin, _ in rows:
            team.setdefault(t, []).append(margin)
        margin = {(g, t): m + np.mean(team[o]) - home for g, t, o, m, home in rows}
        for t, games in night.items():
            games = {g: men for g, men in games.items() if 230 <= sum(men.values()) <= 270 and (g, t) in margin}
            men = sorted({i for v in games.values() for i in v})
            x, m = np.array([[v.get(i, 0) for i in men] for v in games.values()]), np.array([margin[g, t] for g in games])
            for n, i in enumerate(men):
                on, off = x[:, n] >= 18, x[:, n] == 0
                if on.sum() < 20 or off.sum() < 5 or x[on, n].mean() < REGULAR or (i, y - 1) not in said:
                    continue
                if (np.delete(x[on].mean(0) - x[off].mean(0), n) > OTHERS).any():
                    continue
                out.append((x[on, n].mean() / 48, *said[i, y - 1], m[on].mean() - m[off].mean(), 1 / (1 / on.sum() + 1 / off.sum())))
    share, level, usage, less, lost, w = np.array(out).T

    def line(*x):
        x = np.stack(x, 1)
        inv = np.linalg.inv((x * w[:, None]).T @ x)
        be = inv @ (x * w[:, None]).T @ lost
        se = np.sqrt(np.diag(inv) * (w * (lost - x @ be) ** 2).sum() / (len(lost) - x.shape[1]))
        return [[round(float(a), 2), round(1.96 * float(s), 2)] for a, s in zip(be, se)]
    behind, point = line(share, share * level)
    extra, under = line(share, share * level, share * usage, share * less)[2:]
    return {"cases": len(out), "man_behind": behind, "for_a_point": point, "for_usage": extra, "for_less": under}
