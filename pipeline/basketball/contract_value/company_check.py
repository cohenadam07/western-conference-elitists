#!/usr/bin/env python3
"""
company_check.py: do role players borrow credit from good teammates, and do points count the same in the playoffs? (prints; writes nothing)

mix.py takes a little off role players who played beside good teammates, because their next season came in under their ratings.
This asks the same thing another way, lineup by lineup instead of season by season: every stretch of play since 2004-05 is one
row, the points per 100 possessions one five beat the other by, against what the ten men's SEASON BEFORE said about them (the
five measures together, and for role players how good their teammates had been). A man who keeps his level when his company
changes leaves the second term at zero. Age, how much a man played, position and newcomers are held level.

It then takes the five measures from the same season's regular season into its playoffs: a slope of 1 means a point is worth the same there.

  python3 pipeline/basketball/contract_value/company_check.py            half a minute
"""
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import mix  # noqa: E402

FIRST = 2005


def known():
    """One row for each player-season: what a lineup is told about a man. The last row is a man with nothing on file."""
    d = mix.everyone()
    five = tuple(F.load("pipeline", "basketball", "contract_value", "mix.json")["five"].values())
    x = mix.ratings(d, five)
    a, p = d.age.fillna(27).values.astype(float), d.poss.values.astype(float)
    m = np.column_stack([x[list(mix.FIVE)].values @ np.array(five), x.beside.values, (a - 27) / 4, np.maximum(23 - a, 0) / 2, np.maximum(a - 30, 0) / 3,
                         np.maximum(a - 34, 0) / 3, np.minimum(p / 1000, 1), np.minimum(p / 3000, 1), np.log(p + 200) - 8,
                         *[(d.pos == k).values * 1.0 for k in ("Center", "Forward", "Wing", "Guard")], np.zeros(len(d))])
    return d.id.values.astype(int), d.y.values.astype(int), np.r_[m, np.eye(m.shape[1])[-1:]]


def season(job):
    """Sums of squares for one season's lineups: the regular season on last season's numbers, the playoffs on this season's."""
    y, now, before = job
    with gzip.open(os.path.join(F.ROOT, "public", "bcs", "data", "stints", F.season(y) + ".json.gz"), "rt", encoding="utf-8") as h:
        t = json.load(h)
    with gzip.open(os.path.join(F.ROOT, "public", "bcs", "data", "games", F.season(y) + ".json.gz"), "rt", encoding="utf-8") as h:
        g = json.load(h)
    c, k = {q: i for i, q in enumerate(t["columns"])}, {q: i for i, q in enumerate(g["columns"])}
    kind = {r[k["gid"]]: r[k["type"]] for r in g["rows"]}
    out = {}
    for name, men, want in (("RS", before, "RS"), ("PO", now, "PO")):
        blank = men[None]
        x, m, n = [], [], []
        for r in t["rows"]:
            ph, pa = r[c["poss_home"]] or 0, r[c["poss_away"]] or 0
            if kind.get(r[c["gid"]]) != want or not ph or not pa or len(r[c["home5"]] or []) != 5 or len(r[c["away5"]] or []) != 5:
                continue
            x.append(sum(men.get(i, blank) for i in r[c["home5"]]) - sum(men.get(i, blank) for i in r[c["away5"]]))
            m.append(100 * (r[c["pts_home"]] / ph - r[c["pts_away"]] / pa))
            n.append((ph + pa) / 2)
        a = np.c_[np.array(x), np.ones(len(x)), m]
        out[name] = ((a * np.array(n)[:, None]).T @ a, len(x))
    return y, out


def fit(sums, years, cols):
    """The first `cols` terms and all the level ones, every level term held lightly to zero."""
    a = sum(sums[y] for y in years)
    j = cols + list(range(2, a.shape[0] - 1))
    hold = np.diag([0.0 if q < 2 or q == a.shape[0] - 2 else 2e3 for q in j])
    return np.linalg.solve(a[np.ix_(j, j)] + hold, a[j, -1])[:len(cols)]


def main():
    ids, ys, m = known()
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    by = {y: {None: m[-1], **{int(ids[r]): m[r] for r in np.flatnonzero(ys == y)}} for y in range(FIRST - 1, last + 1)}
    with ProcessPoolExecutor(3) as pool:
        got = dict(pool.map(season, [(y, by[y], by[y - 1]) for y in range(FIRST, last + 1)]))
    for name, cols, what in (("RS", [0, 1], ["five measures", "good teammates (role players)"]), ("PO", [0], ["five measures, same season, in the playoffs"])):
        s = {y: v[name][0] for y, v in got.items()}
        b, years = fit(s, list(s), cols), sorted(s)
        drop = np.array([fit(s, [q for q in years if q != y], cols) for y in years])
        err = np.sqrt((len(years) - 1) / len(years) * ((drop - drop.mean(0)) ** 2).sum(0))
        half = len(years) // 2
        print(f"{name}: {sum(v[name][1] for v in got.values()):,} stretches of play")
        for q, w in enumerate(what):
            print(f"  {w}: {b[q]:+.3f}, give or take {err[q]:.3f}  (first half {fit(s, years[:half], cols)[q]:+.2f}, second {fit(s, years[half:], cols)[q]:+.2f})")


if __name__ == "__main__":
    main()
