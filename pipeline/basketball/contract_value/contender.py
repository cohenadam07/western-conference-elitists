#!/usr/bin/env python3
"""
contender.py: the numbers behind worth, taken from what wins and from a contender's payroll (writes contender.json).

Adam, Dec 26, 2026: teams without many good players "might pay guys a lot of money, even though they're not that good, just to eat minutes... So not all minutes are created
equal." And what the number is for: "at what price players are worth it if they're trying to fit everyone into their salary cap and trying to build a contender."

Until then two of the numbers came from contracts: an average starter was 6 points a game above a man any team can have, because teams pay for minutes as if he were, and a title cost
what teams paid. Winning says that man is 1 or 2 points behind. So the numbers are now picked by what wins, and contracts are only compared with them (forecast_tests.json titles).

  free, titles   Every team's men are priced, at each `free` (points a game an average starter is above a man any team can have) and each `titles` (how much of the price is title chances,
                 the rest being wins), and added up. Three questions of the sum, 2005-06 on:
                   playoffs   how much of the margin of a playoff game it explains, one team's sum less the other's (every playoff game; both teams are good, so this is about contenders)
                   champion   how well it picks the champion out of the thirty teams (what is left unexplained, less is better)
                   season     how closely it goes with a team's margin over the season, correlation, the average season's
                 The one used does better than the contracts' (6 and half) on all three, and nothing tried beats it on all three.
  price          what a sure title costs so that the players of the three best teams of a season (by margin) add up to the first apron, the line a contender can't pass without losing
                 some of the ways to add a player. One price for every season, as a share of the cap.
  behind         the men contenders pay the least: teams at +4 per 100 or better, men paid under 2.2% of the cap, how good they were (points per 100 against the average, by minutes).

  python3 pipeline/basketball/contract_value/contender.py FOLDER      about four minutes; FOLDER as in forecast_fit.py. It writes the tests, never the numbers: those are point.json's, by hand

Run it when mix.py's rating changes or a season's playoffs are over. check.mjs fails when point.json's numbers are not the ones it backs.
"""
import gzip
import importlib.util
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

import title_price as TP

HERE, ROOT = TP.HERE, TP.ROOT
FILE = os.path.join(HERE, "contender.json")
FIRST = 2005
FREE, TITLES = (0.7, 1.4, 2, 3, 4.5, 6), (0, 0.25, 0.5)
MARKET = (6, 0.5)          # what contracts suit best (point.py), and what was used until Dec 26, 2026
BEST = 3                   # teams a season that count as contenders for the price
UNKNOWN = -2.0             # a man with no rating
REDRAWS = 400
NOW = {"NJN": "BKN", "SEA": "OKC", "NOH": "NOP", "NOK": "NOP"}      # one code a franchise


def season(y):
    return f"{y}-{(y + 1) % 100:02d}"


def rated(y):
    """{id: points per 100 over the average at his position}, by the second calculation, as the season ended."""
    spec = importlib.util.spec_from_file_location("second", os.path.join(ROOT, "tools", "savant-paid", "second.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    S.KEYS, S.beside = [], lambda *_: {}
    return y, {int(i): v[0] * 48 / v[3] for i, v in S.work(season(y))["level"].items() if v and v[3] > 0}


def men(folder, last):
    """Every man on every team: his share of its 240 minutes a game over the season, his rating, the usage he is given credit for and his share of the cap; and every team's margin per 100."""
    import forecast_fit
    net, m = forecast_fit.teams(folder, last)
    m = m[m.y >= FIRST].copy()
    with Pool(min(3, os.cpu_count() or 1)) as pool:
        rate = dict(pool.imap_unordered(rated, range(FIRST, last + 1)))
    court = {y: TP.load("public", "contract-value", "court", season(y) + ".json") for y in rate}
    pay = {y: TP.load("public", "contracts", "s", season(y) + ".json")["players"] for y in rate}
    cap = {y: TP.load("public", "contracts", "s", season(y) + ".json")["cap"] for y in rate}
    m["rate"] = [rate[y].get(i, UNKNOWN) for y, i in zip(m.y, m.id)]
    m["usage"] = [(court[y].get(str(i)) or [0] * 6)[5] or 0.0 for y, i in zip(m.y, m.id)]
    m["pay"] = [((pay[y].get(str(i)) or [0])[0] or 0) / cap[y] for y, i in zip(m.y, m.id)]
    m["minutes"] = 240 * m.m / m.groupby(["y", "team"]).m.transform("sum")
    m["team"] = [NOW.get(t, t) for t in m.team]
    return m, {(y, NOW.get(t, t)): v for (y, t), v in net.items() if y >= FIRST}


def playoffs(y):
    """Every playoff game: (year, home, away, home margin per 100)."""
    with gzip.open(os.path.join(ROOT, "public", "bcs", "data", "games", season(y) + ".json.gz"), "rt", encoding="utf-8") as f:
        t = json.load(f)
    c = {k: i for i, k in enumerate(t["columns"])}
    return [(y, NOW.get(r[c["team"]], r[c["team"]]), NOW.get(r[c["opp"]], r[c["opp"]]), 100 * r[c["margin"]] / (r[c["poss"]] or 95)) for r in t["rows"] if r[c["type"]] == "PO" and r[c["home"]]]


def lifts(m, free, titles):
    """What each man's part of the season is worth, in title chances."""
    was, TP.TITLES = TP.TITLES, titles
    try:
        return TP.rise(m.rate.values * m.minutes.values / 48, m.minutes.values, free, TP.odds(), 0.0, TP.market()["load"] * m.usage.values)
    finally:
        TP.TITLES = was


def explained(gap, margin):
    return float(np.corrcoef(gap, margin)[0, 1] ** 2)


def main(folder):
    last = int(TP.load("public", "contract-value", "model.json")["last_finished"][:4])
    m, net = men(folder, last)
    teams = sorted(net)
    at = {k: i for i, k in enumerate(teams)}
    year, margin = np.array([k[0] for k in teams]), np.array([net[k] for k in teams])
    won = TP.load("pipeline", "basketball", "gm", "out", "title_odds.json")["seasons"]
    champion = np.array([NOW.get(won[season(y)]["champion"], won[season(y)]["champion"]) == t for y, t in teams])
    assert champion.sum() == last - FIRST + 1, "a season without its champion"
    of = np.array([at[k] for k in zip(m.y, m.team)])
    games = [g for y in range(FIRST, last + 1) for g in playoffs(y)]
    home, away = (np.array([at[g[0], g[j]] for g in games]) for j in (1, 2))
    gy, gm = np.array([g[0] for g in games]), np.array([g[3] for g in games])
    years = np.unique(year)

    def missed(total):
        s = total / total.std()
        return float(minimize_scalar(lambda k: -sum(k * s[(year == y) & champion][0] - np.log(np.exp(k * s[year == y]).sum()) for y in years), bounds=(0, 6), method="bounded").fun)

    total, tried = {}, {}
    for free in FREE:
        for titles in TITLES:
            x = total[free, titles] = np.bincount(of, lifts(m, free, titles), len(teams))
            tried[f"{free} {titles}"] = {"playoffs": round(explained(x[home] - x[away], gm), 4), "champion": round(missed(x), 2),
                                         "season": round(float(np.mean([np.corrcoef(x[year == y], margin[year == y])[0, 1] for y in years])), 4)}
    q = TP.market()
    use, market = total[q["points"], q["titles"]], total[MARKET]
    rng, rows, better = np.random.default_rng(3), {y: np.flatnonzero(gy == y) for y in years}, 0
    for _ in range(REDRAWS):
        k = np.concatenate([rows[y] for y in rng.choice(years, len(years))])
        better += explained((use[home] - use[away])[k], gm[k]) > explained((market[home] - market[away])[k], gm[k])
    best = np.concatenate([sorted(np.flatnonzero(year == y), key=lambda i: -margin[i])[:BEST] for y in years])
    lines = TP.load("public", "contracts", "thresholds.json")["seasons"]
    to = max(s for s, v in lines.items() if (v.get("first_apron") or {}).get("status") == "published")
    apron = lines[to]["first_apron"]["value"] / lines[to]["salary_cap"]["value"]
    least = m[(m.pay > 0) & (m.pay < 0.022) & (margin[of] >= 4)]
    out = {"note": "What wins, and what a contender's roster adds up to: the tests behind point.json's free, titles and price. Built by pipeline/basketball/contract_value/contender.py; do not edit by hand.",
           "from": season(FIRST), "to": season(last), "games": len(games), "team_seasons": len(teams), "free": q["points"], "titles": q["titles"], "load": q["load"], "tried": tried,
           "closer_than_market": round(better / REDRAWS, 3), "seasons_closer": int(sum(explained((use[home] - use[away])[rows[y]], gm[rows[y]]) > explained((market[home] - market[away])[rows[y]], gm[rows[y]]) for y in years)), "seasons": len(years),
           "apron": [to, round(apron, 4)], "best_teams": len(best), "price": round(float(apron / use[best].mean()), 3), "price_if_champions": round(float(apron / use[champion].mean()), 3),
           "behind": {"men": len(least), "rating": round(float(np.average(least.rate, weights=least.minutes)), 2)}}
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
