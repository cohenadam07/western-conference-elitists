"""
star_wins.py: do the same points win more when one star scores them? (called by forecast_fit.py)

Every game since 2008-09 with a rotation on file: the margin per 100 possessions against the gap between the two teams' talent,
and against how much of that talent sits in players over a line. Talent is each man's forecast level, made before the season
(regular season) or before the playoffs, times his usual minutes, so neither the result nor the coach's choices that night
leak in. If stars won more than their points say, the second number would be above zero.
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
