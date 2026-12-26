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
                 Under the average his minutes count for less and less, and from UNDER per 100 below it for nothing.
  3. The price   one price for a title chance in every season, the one teams pay when they sign players. A man who missed games gets the share he played.

  2b. And wins   half of the price is that, and half is wins, where every point counts the same (TITLES .5). The two are even for a good starter.

All five numbers are point.json's "free".

The price: what a sure title would cost, as a share of the cap (1.12: 112% of it). It is the market's. Every summer since 2008, given what was forecast of everybody that summer, one price makes
the whole league worth its pay when nobody counts for more than the maximum he may be paid. That price has hardly moved in 18 summers (tests.titles.levels.each, all within
8% of this one), so it is one number, and every season uses it. Until Dec 25, 2026 each season set its own, so that the league added up to its pay whatever its
players had done. That was the flaw behind Adam's "There's no way Wemby's worth $200 million this year": part of every payroll goes to men who are hurt or play badly, and once
their minutes were worth nothing, that money was handed to the players who were good. Now it is worth nothing to anyone, and a season's worth adds up to less than its pay.

TITLES: by titles alone the men worth 20% of the cap and more come out 2 to 3% of it above what they sign for, and by wins alone 2 to 4% under. Half and half is closest (tests.titles.levels.titles).

FREE and UNDER: a good player costs what teams pay for good players, and a bad one is worth nothing, whoever keeps playing him. The first is a market's question, and contracts answer it:
from 4.5 to 8 points is as close as anything to what players sign for next, and FREE is 6. The second is about winning, and contracts can't answer it, because teams
overpay for minutes (Adam, Dec 24, 2026: "there's a huge survivorship bias issue with grading heavily based on minutes"). When a regular under the average sat out, his team
lost next to nothing (star_wins.missed), and 2 per 100 under the average is what VORP calls a replacement. So from there down a minute counts for nothing, and in between it is a straight line.
FREE was 6, then 4.5, then 1.4 for everyone. The first two paid bad players for big minutes. The last paid nobody for them, and good players came out far above what any team has paid.

LOAD: .12 for each point of usage over his position's, held toward it like every rate. Without it a starter who
finishes few plays was worth as much as one the offense runs through, as long as they rated the same (Adam, Dec 24, 2026: "Davion Mitchell, quikley, etc
worth more than Lamelo ball?"). Teams pay for the second. Winning can't tell: when such a man sat, a point of usage beyond his level was worth .05 per 100, give or take .12. So contracts
choose inside that. Extra shots count only as far as he makes them (forecast.carried): in full from average true shooting at his position up, and not at all from
three points under it. Finishing fewer plays than others costs a man nothing, since his team missed him just as much.

A man can't be worth less than nothing. One who turns out worse than the man any team can have sits, and that one plays, so a forecast that may miss never counts for less.

Is it right? It has to come closer to what players sign for than a price by wins, where every point costs the same and that price is the one that suits the same deals best (`titles` in
forecast_tests.json; forecast_fit.py and check.mjs stop if it doesn't), and what contracts went on to be worth is the other ruler (tests.span): the forecast has to come closer than saying
he stays as he was. Nothing is added on top for being a star: over 22,417 games a point from a star won as much as anyone else's, in the
playoffs too (star_wins.py, tests.titles.wins).

  python3 pipeline/basketball/contract_value/title_price.py      writes the file GM Savant reads

share(season, per100, minutes, games) is the whole thing for one player's season. Run it when point.json changes or a season ends. The page's own sum is `priced` in public/savant-paid.js; the second calculation is titled() in tools/savant-paid/second.py.
"""
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FILE = os.path.join(HERE, "title_price.json")
STARTER = 34               # minutes a game of an average starter
EVEN = 2                   # points a game over an average starter where a price by wins and one by titles say the same


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def odds():
    return load("pipeline", "basketball", "contract_value", "titles.json")


def chance(t, x):
    """A contender's title chance with x points a game added."""
    c = np.array(t["curve"])
    return np.interp(x, (np.arange(len(c)) - (len(c) - 1) / 2) * t["step"], c)


def above(points, minutes, free, carry=0.0):
    """Points a game he is above a man any team can have. points: a game, over the average at his position in the same minutes; free: points a game an average
    starter is above that man; carry: as in rise. Minutes count for what a team pays an average player for them, less and less under the average, and for nothing
    from UNDER per 100 below it: that is the man any team can have, and playing him more wins nothing."""
    m, x = np.asarray(minutes, float) / STARTER, np.asarray(points, float)
    there = UNDER * np.asarray(minutes, float) / 48
    return x + np.asarray(carry, float) * m + free * m * np.clip(1 + x / np.maximum(there, 1e-12), 0, 1)


def points_for(over, minutes, free, carry=0.0):
    """The other way round: the points a game over the average that put a man with these minutes `over` a man any team can have. No minutes, nothing to say: nan."""
    m, over = np.asarray(minutes, float) / STARTER, np.asarray(over, float) - np.asarray(carry, float) * np.asarray(minutes, float) / STARTER
    there = UNDER * np.asarray(minutes, float) / 48
    return np.where(m > 0, np.where(over >= free * m, over - free * m, np.where(over <= -there, over, (over - free * m) * there / np.maximum(free * m + there, 1e-12))), np.nan)


def value(over, free, t):
    """What `over` points a game above a man any team can have are worth to a contender, in title chances: half how much likelier a title gets, half wins, where
    every point counts the same. The two are even for a good starter, EVEN points a game over an average one."""
    win = (chance(t, EVEN) - chance(t, -free)) / (free + EVEN)
    return TITLES * (chance(t, over - free) - chance(t, -free)) + (1 - TITLES) * win * over


def rise(points, minutes, free, t, off=0.0, carry=0.0):
    """How much likelier a title gets with a full season of him in place of a man any team can have. points: a game, over the average at his
    position in the same minutes; free: points a game an average starter is above that man; off: how far a forecast of him misses, points a game (his
    average over a bell curve that wide: the curve gets steeper on the way up, so a man who may turn out better or worse is worth more than his middle);
    carry: points a game a starter is further above him for the share of the offense he carries, load() times the usage he is given credit for (forecast.carried).
    Never under nothing: a man who turns out worse than that one sits, and that one plays."""
    up = lambda x, m, c: value(np.maximum(above(x, m, free, c), 0), free, t)  # noqa: E731
    if not np.any(off):
        return up(points, minutes, carry)
    x, m, c, off = np.broadcast_arrays(*(np.asarray(v, float) for v in (points, minutes, carry, off)))
    x, m, c, off = x[..., None], m[..., None], c[..., None], np.maximum(off, 1e-9)[..., None]
    # the ratings where the line bends: at the average, UNDER below it, where he passes the free man, and at every point of the curve
    there, mark = UNDER * m / 48, np.r_[0.0, [k for k in (np.arange(len(t["curve"])) - (len(t["curve"]) - 1) / 2) * t["step"] + free if k > 0], 500.0]
    top, low, slope = above(0.0, m, free, c), above(-there, m, free, c), 1 + free * 48 / STARTER / UNDER
    bend = np.where(mark >= top, mark - top, np.where(mark >= low, (mark - top) / slope, mark - low - there))
    bend = np.sort(np.concatenate([bend, -there, 0 * there], -1), -1)
    said, d = up(bend, m, c), (bend - x) / off
    less = 0.5 + 0.5 * np.vectorize(math.erf, otypes=[float])(d / math.sqrt(2))
    capped = x * less - off * np.exp(-d * d / 2) / math.sqrt(2 * math.pi) + bend * (1 - less)      # his average, never more than each bend
    gap = np.diff(bend)
    return said[..., 0] + (np.diff(capped) * np.divide(np.diff(said), gap, out=np.zeros_like(gap), where=gap > 1e-12)).sum(-1)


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


def market():
    """point.json's "free": points, load, under and price."""
    return load("pipeline", "basketball", "contract_value", "point.json")["free"]


def share(season, per100, minutes, games=82, t=None, off=0.0, usage=0.0):
    """One player's season as a share of that season's cap. per100: his rating (points per 100 against the average at his position, mix.py's scale);
    minutes: a game, in the games he played; games: how many of 82 he gives. From 2005-06 to the last finished season. For a season still to come, off is
    how far such a forecast misses, points a game (forecast_model.json price.off, one for each season ahead). usage: the usage over the average at
    his position he is given credit for, settled and as far as his shooting earns it (forecast.carried; the sixth number in public/contract-value/court/<season>.json)."""
    p = load("pipeline", "basketball", "contract_value", "title_price.json")
    return max(p["seasons"][season] * float(rise(per100 * minutes / 48, minutes, p["free"], t or odds(), off, p["load"] * usage)) * games / 82, p["floor"])


UNDER, TITLES = (market()[k] for k in ("under", "titles"))      # points per 100 below the average where a man's minutes stop counting; how much of the price is title chances, the rest being wins


def main():
    import point
    q = market()
    with open(FILE, "w", encoding="utf-8") as f:
        f.write(json.dumps({"note": "What a title chance costs each season, a share of the cap: one market price (title_price.py). Built by pipeline/basketball/contract_value/title_price.py; do not edit by hand.",
                            "free": q["points"], "load": q["load"], "under": q["under"], "titles": q["titles"], "floor": load("public", "contract-value", "model.json")["floor"], "seasons": {s: q["price"] for s in sorted(point.by_season())}}, indent=1) + "\n")


if __name__ == "__main__":
    main()
