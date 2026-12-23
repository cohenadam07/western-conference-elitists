#!/usr/bin/env python3
"""
title_value.py: what a player adds to a contender's chance of winning the title (writes contract_value/titles.json).

Worth counts every point the same, on a bad team or a great one. Titles don't work that way: the playoffs shorten the bench, so
the best men play more of the minutes, and a team near the top gains more from the next few points than an ordinary one does.
So championship value takes the same six measures as worth (mix.py) and asks a different question: put him on a contender in
place of an average player at his position. How much likelier is a title?

  1. points a game   his six measures (points per 100 possessions against the average at his position), over the minutes he would
                     play in a playoff game. The minutes are learned here, from every man who played 20 or more games for a playoff team
                     since 2004-05: his minutes a game, how many of the season's games he played, and how good he was
  2. title odds      those points added to a contender's strength, through the title model GM Savant uses (gm/titles.py): the
                     average over the eight strongest teams in each of the last ten seasons, one team at a time, every season
                     replayed 10,000 times

Titles themselves are far too few to learn from (one a season), which is why the second step goes through team strength.
A point is worth about the same in the playoffs as in the regular season (1.10 for 1, give or take .09: company_check.py),
and no more when a star is the one who brings it, so nothing is added for either.

  python3 pipeline/basketball/contract_value/title_value.py            fits, tests, writes titles.json (about 20 seconds)

Run it when mix.json or gm/out/title_odds.json changes, or once a season's playoffs are over; then build.py. The page's own sum is
SavantPaid.title in public/savant-paid.js; the second calculation is title() in tools/savant-paid/second.py.
"""
import collections
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import mix  # noqa: E402

FIRST = 2004               # the first season with lineups, starts and RAPM behind the six measures
HOLD = 4                   # past 4 points either way, being better buys no more playoff minutes
MOST = 42                  # minutes a game, at the most
LAST_GAMES = 20            # regular-season games for that team to be counted
SEASONS, TOP = 10, 8       # contenders: the eight strongest teams in each of the last ten finished seasons
STEP = 2                   # the title model's own grid: -16 to +16 points, two at a time


def rotation(y):
    """[(player, team, share of the team's games he played, minutes for each playoff game his team played)] for one season's playoff teams."""
    f = os.path.join(F.ROOT, "public", "bcs", "data", "rotation", F.season(y) + ".json.gz")
    with gzip.open(f, "rt", encoding="utf-8") as h:
        t = json.load(h)
    c = {k: i for i, k in enumerate(t["columns"])}
    mins, dates = {"RS": collections.Counter(), "PO": collections.Counter()}, {"RS": collections.defaultdict(set), "PO": collections.defaultdict(set)}
    games = collections.Counter()
    for r in t["rows"]:
        k, who, team = r[c["kind"]], str(r[c["pid"]]), r[c["team"]]
        if k in mins and who.isdigit():
            dates[k][team].add(r[c["date"]])
            mins[k][int(who), team] += sum(b - a for a, b in r[c["intervals"]]) / 60
            games[k, int(who), team] += 1
    return [(i, y, team, mins["PO"][i, team] / len(dates["PO"][team])) for i, team in mins["RS"] if dates["PO"].get(team) and games["RS", i, team] >= LAST_GAMES]


def shape(mpg, share, v):
    """What his playoff minutes are read from."""
    v = np.clip(v, -HOLD, HOLD)
    return np.column_stack([np.ones(len(v)), share, share * mpg, v])


def solve(x, y):
    return np.linalg.solve(x.T @ x, x.T @ y)


def men(last):
    """Everyone in a playoff team's regular-season rotation, with his season and what he then played."""
    d, m = mix.everyone(), F.load("pipeline", "basketball", "contract_value", "mix.json")
    x = mix.ratings(d, tuple(m["five"].values()))
    d = d.assign(v=x[list(m["weights"])].values @ np.array(list(m["weights"].values())))
    r = pd.DataFrame([z for y in range(FIRST, last + 1) for z in rotation(y)], columns=["id", "y", "team", "played"])
    r = r.merge(d[["id", "y", "v", "min", "gp", "G", "pos"]], on=["id", "y"])
    return r.assign(mpg=r["min"] / r.gp, share=(r.gp / r.G).clip(upper=1))


def contenders():
    """The title chance of the average contender with -16 to +16 points a game added, and who they were."""
    s = F.load("pipeline", "basketball", "gm", "out", "title_odds.json")["seasons"]
    done = [k for k in sorted(s) if s[k].get("champion")][-SEASONS:]
    top = [t for k in done for t in sorted(s[k]["teams"].values(), key=lambda t: -t["rating"])[:TOP]]
    return np.array([t["grid"] for t in top]).mean(0), done, len(top), float(np.mean([t["rating"] for t in top]))


def main():
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    r = men(last)
    x, y = shape(r.mpg.values, r["share"].values, r.v.values), r.played.values
    miss = {"with": [], "without": []}                          # each season's playoffs guessed from the seasons before it
    for s in range(FIRST + 5, last + 1):
        old, new = (r.y < s).values, (r.y == s).values
        for k, cols in (("with", [0, 1, 2, 3]), ("without", [0, 1, 2])):
            miss[k].append(y[new] - np.clip(x[new][:, cols] @ solve(x[old][:, cols], y[old]), 0, MOST))
    rms = {k: round(float(np.sqrt((np.concatenate(v) ** 2).mean())), 2) for k, v in miss.items()}
    grid, done, n, rating = contenders()
    assert len(grid) == 17 and (np.diff(grid) >= 0).all(), "the title curve must rise from -16 to +16"
    out = {"note": "Built by pipeline/basketball/contract_value/title_value.py; do not edit by hand.",
           "minutes": [round(float(q), 5) for q in solve(x, y)], "hold": HOLD, "most": MOST,
           "curve": [round(float(q), 6) for q in grid], "step": STEP, "teams": n, "seasons": [done[0], done[-1]], "rating": round(rating, 2),
           "tests": {"players": len(r), "from": F.season(FIRST), "to": F.season(last), "minutes_miss": rms["with"], "minutes_miss_without_how_good": rms["without"]}}
    with open(os.path.join(HERE, "titles.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out))


if __name__ == "__main__":
    main()
