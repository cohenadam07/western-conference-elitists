#!/usr/bin/env python3
"""
company_check.py: worth's rating, lineup by lineup. Is each part counted the right amount, does it hold for a man who changes teams,
how far does a man land from them, and do points count the same in the playoffs? (prints; mix.py takes two of the answers)

mix.py learns on whole teams, on each man's on/off and on lineups at once. This asks the lineups alone: every stretch of play since
2004-05 is one row, the points per 100 possessions one five beat the other by, against what the ten men's SEASON BEFORE said
about them. A part counted the right amount has a slope of 1. Age, how much a man played, position and newcomers are held level.

  parts      his box score, what his lineups did beyond it, and games started, each by itself; and how much each changes for a man who
             changed teams (his old teammates can't be holding him up) or who came back from a season all but lost
  off()      how far a man's level a season later is from his rating: the spread that best forecasts one half of a season's games from
             the other half, once the rating has had its say
  Playoffs   the same season's rating taken into its playoffs: 1 means a point is worth the same there

  python3 pipeline/basketball/contract_value/company_check.py            two minutes
"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import mix  # noqa: E402

FIRST = 2005


PARTS = ("box score", "lineups beyond it", "games started")
FREE = 3 * len(PARTS) + 2      # the columns that are asked about; the rest are held level


def known(weights, start):
    """One row for each player-season, what a lineup is told about a man: the three parts of his rating, each at its weight; the same again
    if he changed teams the summer after, and whether he did; the same if he was back from a lost season, and whether he was; then
    what is held level. The last row is a man with nothing on file."""
    d = mix.everyone()
    now = {int(y): mix.lifted(int(y), start) for y in d.y.unique()}
    v = np.array([now[y].get(i, np.full(4, np.nan)) for i, y in zip(d.id.astype(int), d.y.astype(int))])
    k = np.array([weights["off"], weights["def"]])
    guards = {int(y): mix.saved(int(y)) for y in d.y.unique()}
    saves = np.array([guards[y].get(i, 0.0) for i, y in zip(d.id.astype(int), d.y.astype(int))]) * weights["saves"]
    x = pd.DataFrame({"box": v[:, :2] @ k, "more": v[:, 2:] @ k + saves, "starts": [mix.started(F.season(int(y))).get(int(i), np.nan) * weights["starts"] for i, y in zip(d.id, d.y)]})
    x = mix.centred(d, x).values
    a, p = d.age.fillna(27).values.astype(float), d.poss.values.astype(float)
    team, gp = dict(zip(zip(d.id, d.y), d.team)), dict(zip(zip(d.id, d.y), d.gp))
    moved = np.array([team.get((i, y + 1), t) != t for i, y, t in zip(d.id, d.y, d.team)]) * 1.0
    back = np.array([gp.get((i, y - 1), 0) <= 25 and gp.get((i, y - 2), 0) >= 45 and g >= 20 for i, y, g in zip(d.id, d.y, d.gp)]) * 1.0
    m = np.column_stack([x, x * moved[:, None], moved, x * back[:, None], back, (a - 27) / 4, np.maximum(23 - a, 0) / 2, np.maximum(a - 30, 0) / 3,
                         np.maximum(a - 34, 0) / 3, np.minimum(p / 1000, 1), np.minimum(p / 3000, 1), np.log(p + 200) - 8,
                         *[(d.pos == q).values * 1.0 for q in ("Center", "Forward", "Wing", "Guard")], np.zeros(len(d))])
    return d.id.values.astype(int), d.y.values.astype(int), np.r_[m, np.eye(m.shape[1])[-1:]]


def season(job):
    """Sums of squares for one season's lineups: the regular season on last season's numbers, the playoffs on this season's."""
    y, now, before = job
    out = {}
    for kind, men in (("RS", before), ("PO", now)):
        blank, rows = men[None], [r for r in mix.lineups(y) if r[1] == kind]
        a = np.array([np.r_[sum(men.get(i, blank) for i in h) - sum(men.get(i, blank) for i in w), 1, m] for _, _, _, m, h, w in rows])
        out[kind] = ((a * np.array([r[2] for r in rows])[:, None]).T @ a, len(rows))
    return y, out


def fit(a, cols):
    """The columns asked about, every level one held lightly to zero, and the home edge."""
    top = a.shape[0] - 1
    j = [*cols, *range(FREE, top)]
    hold = np.diag([0.0 if q < FREE or q == top - 1 else 2e3 for q in j])
    return np.linalg.solve(a[np.ix_(j, j)] + hold, a[j, -1])


def sure(sums, cols):
    """[(slope, give or take)], each season left out in turn."""
    b, n = fit(sum(sums.values()), cols)[:len(cols)], len(sums)
    drop = np.array([fit(sum(v for k, v in sums.items() if k != y), cols)[:len(cols)] for y in sums])
    return list(zip(b, np.sqrt((n - 1) / n * ((drop - drop.mean(0)) ** 2).sum(0))))


def miss(sums, times):
    """{season: squared miss} with the three parts at these multiples, each season on what the ones before it taught."""
    out, years = {}, sorted(sums)
    for y in years[mix.LEARN:]:
        a = sum(sums[q] for q in years if q < y)
        turn = np.eye(a.shape[0])
        turn[:len(PARTS), 0] = times
        a, b = turn.T @ a @ turn, turn.T @ sums[y] @ turn
        c = np.zeros(a.shape[0] - 1)
        c[[0, *range(FREE, a.shape[0] - 1)]] = fit(a, [0])
        out[y] = b[-1, -1] - 2 * c @ b[:-1, -1] + c @ b[:-1, :-1] @ c
    return out


def men(weights, start):
    ids, ys, m = known(weights, start)
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    return {y: {None: m[-1], **{int(ids[r]): m[r] for r in np.flatnonzero(ys == y)}} for y in range(FIRST - 1, last + 1)}


def summed(by, start=FIRST):
    with ProcessPoolExecutor(3) as pool:
        got = dict(pool.map(season, [(y, by[y], by[y - 1]) for y in range(start, max(by) + 1)]))
    return {k: {y: v[k][0] for y, v in got.items()} for k in ("RS", "PO")}, {k: sum(v[k][1] for v in got.values()) for k in ("RS", "PO")}


SPREADS = np.arange(1.0, 3.55, 0.1)


def halves(job):
    """One season: what the rating left over, laid on the men, one half of the games forecast from the other at each spread."""
    y, before, b, home = job
    blank, spot, rows = before[None] @ b, {}, [r for r in mix.lineups(y) if r[1] == "RS"]
    half = {g: i % 2 for i, g in enumerate(sorted({r[0] for r in rows}))}
    said = {i: v @ b for i, v in before.items() if i is not None}
    for r in rows:
        for i in (*r[4], *r[5]):
            spot.setdefault(i, len(spot))
    n, sign = len(spot), np.repeat([1.0, -1.0], 5)
    a, z, left = np.zeros((2, n, n)), np.zeros((2, n)), 0.0
    for g, _, p, m, h, w in rows:
        e, q, k = m - home - sum(said.get(i, blank) for i in h) + sum(said.get(i, blank) for i in w), [spot[i] for i in (*h, *w)], half[g]
        a[k][np.ix_(q, q)] += p * np.outer(sign, sign)
        z[k][q] += p * e * sign
        left += p * e * e
    noise, out = left / len(rows), []
    for s in SPREADS:
        got = [np.linalg.solve(a[k] + noise / s ** 2 * np.eye(n), z[k]) for k in (0, 1)]
        out.append(sum(u @ a[1 - k] @ u - 2 * u @ z[1 - k] for k, u in enumerate(got)))
    return out


def off(weights, start):
    """(the spread of men about their ratings a season later, the same in each half of the seasons), points per 100."""
    by = men(weights, start)
    c = fit(sum(summed(by)[0]["RS"].values()), list(range(len(PARTS))))
    b = np.r_[c[:len(PARTS)], np.zeros(FREE - len(PARTS)), c[len(PARTS):-1]]
    years = range(FIRST, max(by) + 1)
    with ProcessPoolExecutor(3) as pool:
        got = np.array(list(pool.map(halves, [(y, by[y - 1], b, c[-1]) for y in years])))
    best = lambda q: round(float(SPREADS[q.sum(0).argmin()]), 1)  # noqa: E731
    return best(got), best(got[:len(got) // 2]), best(got[len(got) // 2:])


def main():
    m = F.load("pipeline", "basketball", "contract_value", "mix.json")
    n = len(PARTS)
    sums, rows = summed(men(m["weights"], m["start"]))
    say = lambda name, v: print(f"  {name:24s}{v[0]:+.2f}, give or take {v[1]:.2f}")  # noqa: E731
    print(f"{rows['RS']:,} stretches of play. Each part, 1 = counted the right amount:")
    for k, v in zip(PARTS, sure(sums["RS"], list(range(n)))):
        say(k, v)
    for who, at in (("changed teams", n), ("came back from a lost season", 2 * n + 1)):
        print(f"The difference for men who {who}:")
        for k, v in zip(PARTS, sure(sums["RS"], [*range(n), *range(at, at + n + 1)])[n:]):
            say(k, v)
    as_is = miss(sums["RS"], np.ones(n))
    for name, k, x in (("lineups at half", 1, .5), ("lineups out", 1, 0), ("box score at half", 0, .5), ("starts out", 2, 0)):
        t = np.ones(n)
        t[k] = x
        r = miss(sums["RS"], t)
        print(f"  {name}: worse in {sum(r[y] > as_is[y] for y in r)} of {len(r)} seasons, forecast from the ones before")
    print("A season later the middle man is off by a spread of", off(m["weights"], m["start"]), "points per 100 (all seasons, first half, second half)")
    turn = np.eye(sums["PO"][FIRST].shape[0])
    turn[:n, 0] = 1
    print(f"{rows['PO']:,} stretches in the playoffs, same season's rating:")
    say("a point", sure({y: turn.T @ a @ turn for y, a in sums["PO"].items()}, [0])[0])


if __name__ == "__main__":
    main()
