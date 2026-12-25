#!/usr/bin/env python3
"""
title_price.py: what a season is worth when the goal is a title (writes contract_value/title_price.json).

Adam, Dec 24, 2026: "a 1a is just more valuable if they can be the driver of a championship team. The goal is championships."
Until then every point a player adds cost the same, so three good players and one great one with the same points were worth the
same. That is right for wins. It is not for titles: five men play, so a contender can only be made by points stacked in one place.

  1. How good    points a game he adds over an average player at his position (mix.py's rating, over his minutes).
  2. By titles   his full season goes on a contender in place of a man any team can have for nothing: how much likelier is a title? The
                 curve is title_value.py's (eight best teams of each of the last ten seasons, every season replayed 10,000 times).
                 An average starter, 34 minutes a game, is FREE points a game above that man, and fewer minutes are the same share of it. A man who
                 carries more of the offense than others at his position is a little further above him: LOAD points for each point of extra usage.
  3. The price   of a title chance is whatever makes the whole league worth what it is paid. A man who missed games gets the share he played.

FREE is point.json's "free": 1.4, one for every season, which is 2 points per 100 over 34 minutes. It comes from winning, not from pay. It was 6 and then 4.5, the numbers that
suit contracts, and Adam kept finding the same flaw (Dec 24, 2026, on Darius Acuff Jr. as the 7th best contract in the league: "it's all just volume and big
minutes", and then "there's a huge survivorship bias issue with grading heavily based on minutes"). Teams overpay for minutes, so pay can't say what a minute is worth.
When a regular sat out, the man behind him played 1.2 points per 100 under average; men signed for the minimum were expected at 1.5 under; and 2 under is what VORP calls a
replacement. point.py has the rest: 1.4 is the most any of them allows, and the page shows the range from .8. So a minute earns next to nothing by itself: a man who
plays 40 a night well under the average is worth nothing, whoever keeps playing him.

LOAD is the other one (point.json "load": .12 for each point of usage over his position's, held toward it like every rate). Without it a starter who
finishes few plays was worth as much as one the offense runs through, as long as they rated the same (Adam, Dec 24, 2026: "Davion Mitchell, quikley, etc
worth more than Lamelo ball?"). Teams pay for the second. Winning can't tell: when such a man sat, a point of usage beyond his level was worth .05 per 100, give or take .12. So contracts
choose inside that. Extra shots count only as far as he makes them (forecast.carried): in full from average true shooting at his position up, and not at all from
three points under it. Finishing fewer plays than others costs a man nothing, since his team missed him just as much.

A man can't be worth less than nothing. One who turns out worse than the man any team can have sits, and that one plays, so a forecast that may miss never counts for less
(`least` in chance).

Is it right? What contracts went on to be worth is the ruler (tests.span): the forecast has to come closer than saying he stays as he was, and it can't lean. It also has to come
closer to what players sign for than a price by wins, where every point costs the same and that price is the one that suits the same deals best (`titles` in
forecast_tests.json; forecast_fit.py and check.mjs stop if it doesn't). Nothing is added on top for being a star: over 22,417 games a point from a star won as much as anyone else's, in the
playoffs too (star_wins.py, tests.titles.wins).

  python3 pipeline/basketball/contract_value/title_price.py      about three minutes: every finished season's prices, for GM Savant

share(season, per100, minutes, games) is the whole thing for one player's season. Run it when point.json, mix.json, titles.json or a
finished season's salaries change. The page's own sum is `priced` in public/savant-paid.js; the second calculation is titled() in tools/savant-paid/second.py.
"""
import importlib.util
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FILE = os.path.join(HERE, "title_price.json")
STARTER = 34               # minutes a game of an average starter


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def odds():
    return load("pipeline", "basketball", "contract_value", "titles.json")


def chance(t, x, off=0.0, least=None):
    """A contender's title chance with x points a game added. With `off`, the average chance when x is a guess that misses by that much (a
    bell curve): the curve gets steeper on the way up, so a man who may turn out better or worse is worth more than his middle.
    least: x never counts for less than this, however badly the guess turns out."""
    c = np.array(t["curve"])
    at = (np.arange(len(c)) - (len(c) - 1) / 2) * t["step"]
    if least is not None:
        at, c = np.r_[least, at[at > least]], np.r_[np.interp(least, at, c), c[at > least]]
    if not np.any(off):
        return np.interp(x, at, c)
    x, off = np.broadcast_arrays(np.asarray(x, float), np.maximum(off, 1e-9))
    d = (at - x[..., None]) / off[..., None]
    under = 0.5 + 0.5 * np.vectorize(math.erf, otypes=[float])(d / math.sqrt(2))
    capped = x[..., None] * under - off[..., None] * np.exp(-d * d / 2) / math.sqrt(2 * math.pi) + at * (1 - under)      # his average, never more than each point of the curve
    return c[0] + (np.diff(capped) * np.diff(c) / np.diff(at)).sum(-1)


def rise(points, minutes, free, t, off=0.0, carry=0.0):
    """How much likelier a title gets with a full season of him in place of a man any team can have. points: a game, over the average at his
    position in the same minutes; free: points a game an average starter is above that man; off: how far a forecast of him misses, points a game;
    carry: points a game a starter is further above him for the share of the offense he carries, load() times the usage he is given credit for (forecast.carried).
    Never under nothing: a man who turns out worse than that one sits, and that one plays."""
    m = np.asarray(minutes, float) / STARTER
    return chance(t, np.asarray(points, float) + np.asarray(carry, float) * m - free * (1 - m), off, -free) - chance(t, -free)


def settle(up, total, floor=0.0, most=np.inf):
    """What a title chance costs when the league, nobody under the floor, adds up to `total`. most: nobody counts for more than this (one number a
    man), which is how a summer's money goes round: what a star is worth over the league's maximum is left for everyone else."""
    up, lo, hi = np.asarray(up, float), 0.0, 1.0
    say = lambda k: np.minimum(np.maximum(k * up, floor), most).sum()  # noqa: E731
    if np.minimum(np.where(up > 0, np.inf, floor), most).sum() <= total:
        raise ValueError("the league at its maximums adds up to less than it is paid")
    while say(hi) < total:
        hi *= 2
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if say(mid) < total else (lo, mid)
    return hi


def free():
    return load("pipeline", "basketball", "contract_value", "point.json")["free"]["points"]


def per_usage():
    """LOAD: points a game over a starter's minutes for each point of usage above the average at his position."""
    return load("pipeline", "basketball", "contract_value", "point.json")["free"]["load"]


def share(season, per100, minutes, games=82, t=None, off=0.0, usage=0.0):
    """One player's season as a share of that season's cap. per100: his rating (points per 100 against the average at his position, mix.py's scale);
    minutes: a game, in the games he played; games: how many of 82 he gives. From 2005-06 to the last finished season. For a season still to come, off is
    how far such a forecast misses, points a game (forecast_model.json price.off, one for each season ahead). usage: the usage over the average at
    his position he is given credit for, settled and as far as his shooting earns it (forecast.carried; the sixth number in public/contract-value/court/<season>.json)."""
    p = load("pipeline", "basketball", "contract_value", "title_price.json")
    return max(p["seasons"][season] * float(rise(per100 * minutes / 48, minutes, p["free"], t or odds(), off, p["load"] * usage)) * games / 82, p["floor"])


def main():
    spec = importlib.util.spec_from_file_location("second", os.path.join(ROOT, "tools", "savant-paid", "second.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    S.KEYS, S.beside = [], lambda *_: {}
    import point
    out = {s: round(S.work(s)["titles"]["price"], 6) for s in sorted(point.by_season())}
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps({"note": "What a title chance costs each season, a share of the cap. Built by pipeline/basketball/contract_value/title_price.py; do not edit by hand.",
                            "free": free(), "load": per_usage(), "floor": load("public", "contract-value", "model.json")["floor"], "seasons": out}, indent=1) + "\n")
    print(out)


if __name__ == "__main__":
    main()
