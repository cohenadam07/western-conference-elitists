#!/usr/bin/env python3
"""
point.py: the three numbers worth takes from real contracts, and the test that they still suit the tab's own rating (point.json).

free   By titles, which is worth on the Value tab (title_price.py): points a game an average starter is above a man any team can have.
load   Beside it: how much further above him a starter is for each point his usage is over his position's, as far as his shooting earns it.
eras   By wins, shown beside it: what a point costs. A price belongs to the points it was fitted on. These four came from GM Savant's
       market fit (salary share on the Savant value it projected at signing), and mix.py keeps this tab's rating on Savant value's
       spread, so they fit here too. When GM Savant forecasts better, its forecasts bunch closer together and its price per point goes up to
       match; put on this tab's points, that higher price would only push the best players further above what anyone has been paid.
       So the tab keeps its own, and this file checks it against real contracts instead of copying the other one.

Winning says where free and load can be; contracts only choose inside that. Teams overpay for minutes and for shots (Adam, Dec 24, 2026: "it's all just
volume", and "there's a huge survivorship bias issue with grading heavily based on minutes"), so what they pay can't say what a minute is worth. Three
things that have nothing to do with pay can. When a regular sat out, the man behind him was 1.2 points per 100 under average (star_wins.missed). Men signed for the
minimum were expected at 1.5 under (forecast_fit.at_the_minimum). And 2 under is the replacement level of Basketball-Reference's VORP. Over a starter's 34 minutes that is
.8, 1.1 and 1.4 points a game, so free runs from .8 to 1.4. Contracts would have 4 to 6.5, so it is the far end, 1.4: the most a minute can be worth. load is what a point of
extra usage won beyond his level (star_wins.missed again, as far as he makes his shots): .05 per 100, give or take .12, so it can be 0 to .12 a game. Contracts want the most of it: .12.
Less usage than others at his position cost nothing at all, so it is not held against anyone.

The test: each season's worth solved again with `free` from .8 to 10, with `load` from 0 to .24, with five rules for how poor shooting takes usage away, and by wins with every price multiplied by .7 to 1.5. Every negotiated deal and every
maximum since 2006 is then set beside the worth of the season before it. A maximum counts as "at least this much": no
miss when worth is above it. "miss" is the average miss as a share of the cap, "lean" is how far the players worth
15% of the cap or more sit above their next deal (below, when negative), by era and for all of them. "unseen" takes each era's
numbers from the other three and says how both prices did on it.

  python3 pipeline/basketball/contract_value/point.py       about three minutes; writes the tests, never the numbers

Run it when the rating (mix.py) or a finished season's salaries change. check.mjs fails when free or load leaves what winning allows, or when contracts would
sooner have another number inside it. Both are changed by hand, and then build.py,
title_price.py, forecast_fit.py and forecast.py run again. Each fall the finished season joins the last era.
"""
import importlib.util
import json
import os
from multiprocessing import Pool

import forecast

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FILE = os.path.join(HERE, "point.json")
TIMES = (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5)
FREE = (0.8, 1.1, 1.4, 2, 3, 4, 4.5, 5, 6, 7, 8, 10)
LOADS = (0, 0.04, 0.08, 0.12, 0.16, 0.24)
SHOTS = (0.015, 0.03, 0.045, 0.06, 1)      # true shooting this far under his position's and extra shots are worth nothing (forecast.CLANKS); 1 counts them however he shoots
STAR = 0.15


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def name(y):
    return f"{y}-{(y + 1) % 100:02d}"


def by_season():
    """{season: (era, {price, lo, hi})}, the finished seasons with a price."""
    return {name(y): (era, p) for era, p in load(FILE)["eras"].items() for y in range(p["from"], p["to"] + 1)}


def again(season):
    """That season's worth by wins at each multiple of the price, and by titles at each level of a free player: {"wins": {multiple: {id: share
    of the cap}}, "titles": {level: ...}}."""
    spec = importlib.util.spec_from_file_location("second", os.path.join(ROOT, "tools", "savant-paid", "second.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    S.KEYS, S.beside = [], lambda *_: {}            # worth only: no need to count or rank every stat here
    asked = {}
    for f in ("solve", "titled"):
        def noted(*a, real=getattr(S, f), f=f):
            r = real(*a)
            asked.setdefault(f, []).append((a, r))
            return r
        setattr(S, f, noted)
    worth = {i: x[0] for i, x in S.work(season)["worth"].items()}
    # the league as it stood at the end of the season, not on its own play alone
    odds, pay, mins, good, came, floor, _, carry, *_ = next(a for a, r in reversed(asked["titled"]) if r["worth"] == worth)
    pts, free = asked["solve"][-1][0][2], load(FILE)["free"]
    return season, {"wins": {m: S.solve(pay, mins, {i: x * m for i, x in pts.items()}, floor)[1] for m in TIMES},
                    "titles": {k: S.titled(odds, pay, mins, good, came, floor, k, carry)["worth"] for k in FREE},
                    "loads": {k: S.titled(odds, pay, mins, good, came, floor, free["points"], {i: x * k / free["load"] for i, x in carry.items()})["worth"] for k in LOADS},
                    "shots": {k: S.titled(odds, pay, mins, good, came, floor, free["points"], {i: free["load"] * u for i, u in S.carried(season, 1, k).items()})["worth"] for k in SHOTS}}


def off(r, by, m):
    e = r[by][m] - r["pay"]
    return min(0.0, e) if r["max"] else e


def score(rows, by, tries, now):
    out = {"deals": len(rows), "maximums": sum(r["max"] for r in rows), "miss": {}, "lean": {}}
    for m in tries:
        a = [off(r, by, m) for r in rows]
        top = [e for e, r in zip(a, rows) if r[by][now] >= STAR]
        out["miss"][str(m)] = round(sum(map(abs, a)) / len(a), 5)
        out["lean"][str(m)] = round(sum(top) / len(top), 4)
    return out


def unseen(rows, eras):
    """Each era at the numbers that suit the other three best: [the number by titles, its miss, the multiple by wins, its miss]."""
    miss = lambda rows, by, m: sum(abs(off(r, by, m)) for r in rows) / len(rows)  # noqa: E731
    out = {}
    for e in eras:
        rest, here = [r for r in rows if r["era"] != e], [r for r in rows if r["era"] == e]
        a, b = min(FREE, key=lambda m: miss(rest, "titles", m)), min(TIMES, key=lambda m: miss(rest, "wins", m))
        out[e] = [a, round(miss(here, "titles", a), 5), b, round(miss(here, "wins", b), 5)]
    return out


def main():
    ids = {}
    for f in os.listdir(os.path.join(ROOT, "public", "contracts", "p")):
        d = load("public", "contracts", "p", f)
        if d.get("br_id"):
            ids[d["br_id"]] = str(d["id"])
    priced, caps, rows = by_season(), {}, []
    with Pool(min(3, os.cpu_count() or 1)) as pool:
        worth = dict(pool.imap_unordered(again, sorted(priced)))
    for c in load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        was = name(int(a["season"][:4]) - 1)
        i = ids.get(c["br_id"])
        if was not in priced or not (a["type"] == "negotiated" or c["max_deal"]) or i not in worth[was]["wins"][1.0]:
            continue
        if a["season"] not in caps:
            caps[a["season"]] = load("public", "contracts", "s", a["season"] + ".json")["cap"]
        rows.append({"era": priced[was][0], "max": bool(c["max_deal"]), "pay": a["pay"] / caps[a["season"]], **{k: {m: w[i] for m, w in v.items()} for k, v in worth[was].items()}})
    out = load(FILE)
    each = {"all": rows, **{e: [r for r in rows if r["era"] == e] for e in out["eras"]}}
    out["tested"] = {k: score(v, "wins", TIMES, 1.0) for k, v in each.items()}
    out["free"]["tested"] = {**{k: score(v, "titles", FREE, out["free"]["points"]) for k, v in each.items()}, "unseen": unseen(rows, out["eras"])}
    out["free"]["loads"] = {k: score(v, "loads", LOADS, out["free"]["load"]) for k, v in each.items()}
    out["free"]["shots"] = score(rows, "shots", SHOTS, forecast.CLANKS)
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    for k in each:
        print(k, len(each[k]), "by titles", out["free"]["tested"][k]["miss"], "by wins", out["tested"][k]["miss"])
    print(out["free"]["tested"]["unseen"])
    print("usage", {k: v["miss"] for k, v in out["free"]["loads"].items()})
    print("shooting", out["free"]["shots"]["miss"])


if __name__ == "__main__":
    main()
