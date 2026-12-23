#!/usr/bin/env python3
"""
point.py: the price of a point on the Value tab, and the test that it still suits the tab's own points (point.json).

A price belongs to the points it was fitted on. These four came from GM Savant's market fit (salary share on the Savant
value it projected at signing), and mix.py keeps this tab's rating on Savant value's spread, so they fit here too. When
GM Savant forecasts better, its forecasts bunch closer together and its price per point goes up to match; put on this
tab's points, that higher price would only push the best players further above what anyone has been paid. So the tab
keeps its own price, and this file checks it against real contracts instead of copying the other one.

The test: every price is multiplied by .7 to 1.5 and each season's worth solved again. Every negotiated deal and every
maximum since 2006 is then set beside the worth of the season before it. A maximum counts as "at least this much": no
miss when worth is above it. "miss" is the average miss as a share of the cap, "lean" is how far the players worth
15% of the cap or more sit above their next deal (below, when negative), by era and for all of them.

  python3 pipeline/basketball/contract_value/point.py       about 3 minutes; writes "tested", never the prices

Run it when the rating (mix.py) or a finished season's salaries change. check.mjs fails when some other multiplier would
have missed by over 1% less across all the deals. The prices are changed by hand, and then build.py, forecast_fit.py and
forecast.py run again. Each fall the finished season joins the last era.
"""
import importlib.util
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FILE = os.path.join(HERE, "point.json")
TIMES = (0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5)
STAR = 0.15


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def name(y):
    return f"{y}-{(y + 1) % 100:02d}"


def by_season():
    """{season: (era, {price, lo, hi})}, the finished seasons with a price."""
    return {name(y): (era, p) for era, p in load(FILE)["eras"].items() for y in range(p["from"], p["to"] + 1)}


def again(S, season):
    """That season's worth under each multiplier: {multiplier: {id: share of the cap}}."""
    seen, solve = [], S.solve

    def noted(*a):
        r = solve(*a)
        seen.append((a, r[1]))
        return r
    S.solve = noted
    try:
        worth = S.work(season)["worth"]
    finally:
        S.solve = solve
    pay, mins, points, floor = [a for a, w in seen if all(abs(w[i] - worth[i][0]) < 1e-9 for i in worth)][-1]
    return {m: solve(pay, mins, {i: x * m for i, x in points.items()}, floor)[1] for m in TIMES}


def score(rows):
    out = {"deals": len(rows), "maximums": sum(r["max"] for r in rows), "miss": {}, "lean": {}}
    for m in TIMES:
        off = [min(0.0, r["w"][m] - r["pay"]) if r["max"] else r["w"][m] - r["pay"] for r in rows]
        top = [e for e, r in zip(off, rows) if r["w"][1.0] >= STAR]
        out["miss"][str(m)] = round(sum(map(abs, off)) / len(off), 5)
        out["lean"][str(m)] = round(sum(top) / len(top), 4)
    return out


def main():
    spec = importlib.util.spec_from_file_location("second", os.path.join(ROOT, "tools", "savant-paid", "second.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    S.KEYS, S.beside = [], lambda *_: {}            # worth only: no need to count or rank every stat here
    ids = {}
    for f in os.listdir(os.path.join(ROOT, "public", "contracts", "p")):
        d = load("public", "contracts", "p", f)
        if d.get("br_id"):
            ids[d["br_id"]] = str(d["id"])
    priced, worth, caps, rows = by_season(), {}, {}, []
    for c in load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        was = name(int(a["season"][:4]) - 1)
        if a.get("to_come") or was not in priced or c["br_id"] not in ids or not (a["type"] == "negotiated" or c["max_deal"]):
            continue
        if was not in worth:
            worth[was] = again(S, was)
        if a["season"] not in caps:
            caps[a["season"]] = load("public", "contracts", "s", a["season"] + ".json")["cap"]
        i = ids[c["br_id"]]
        if i in worth[was][1.0]:
            rows.append({"era": priced[was][0], "max": bool(c["max_deal"]), "pay": a["pay"] / caps[a["season"]],
                         "w": {m: worth[was][m][i] for m in TIMES}})
    out = load(FILE)
    out["tested"] = {"all": score(rows), **{e: score([r for r in rows if r["era"] == e]) for e in out["eras"]}}
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    for k, v in out["tested"].items():
        print(k, v["deals"], v["maximums"], v["miss"], v["lean"])


if __name__ == "__main__":
    main()
