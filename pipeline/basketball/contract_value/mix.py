#!/usr/bin/env python3
"""
mix.py: how good a player was, for the price of a contract. Four ratings and his coach's trust together (writes contract_value/mix.json and
public/contract-value/court/<season>.json).

Worth used to read Savant value alone. That paid too much for steals: men who live on them signed for about 4.5% of the cap less
than they were priced at. One rating always has a blind spot, so worth now adds five things, each as its distance from the average
at his position that season:

  Savant value's rate      the box score, and what happened with him on the floor
  BPM                      the box score, held to how good his team was
  RAPM on offense, RAPM on defense    three seasons of lineups, no box score at all: who his teams did better with
  games started, % of games    what his coach sees that the ratings don't: with the four held level, starters' teams did better

The weights are learned on what came NEXT, never on pay: every team's net rating given its players' season before, and every
player's on/off the season after (less what playing a lot flatters it). Age, position, how much he played and newcomers are held
level, so a young player's growth is not credited to his stats. Then the whole is set on Savant value's own spread, because the
price of a point is a price of Savant value.

Tried and left out on Dec 22, 2026 (each scored on seasons it had not seen): all 196 stats on file one at a time, closing
minutes, minutes a game, matchup difficulty, tracking defense, curves, pairs of stats, weights by position and by usage, a mark
against men who live on steals, boosted trees and a random-feature network. None made the miss reliably smaller once these were in.

  python3 pipeline/basketball/contract_value/mix.py FOLDER    FOLDER holds the Data Room's player_games files, 2003-04 on. Ten
                                                              seconds. Then: validate.py, build.py, forecast_fit.py, forecast.py
  write(season)                                               the night's RAPM and starts for the page (gate.py)
"""
import functools
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402

RATINGS = ("rate", "bpm", "orapm", "drapm", "starts")
MANY = len(RATINGS)
FIRST = 2005               # the first season with a price, and the first with a 3-year RAPM
ROLE = 0.0991              # what a point of minutes share flatters on/off by (Savant value's own gamma)
TEAM = 3.0                 # a team's season against one player's on/off, as in forecast_fit.py
HOLD, LEVEL = 30.0, 100.0  # ridge on the ratings (per spread of each) and on what is held level
LEARN = 5                  # seasons to learn from before the first one forecast


@functools.lru_cache(None)
def players(file):
    return {s: [int(p["id"]) for p in x["players"] if str(p["id"]).isdigit()] for s, x in F.load("public", file)["data"].items()}


@functools.lru_cache(None)
def started(season):
    """{player id: % of his games he started}."""
    f = os.path.join(F.ROOT, "public", "savant-ext", "s", season + ".json")
    x = F.load("public", "savant-ext", "s", season + ".json") if os.path.exists(f) else {"keys": [], "players": {}}
    if "startp" not in x["keys"]:
        return {}
    k = x["keys"].index("startp")
    return {int(i): p["season"][k][0] for i, p in x["players"].items() if len(p.get("season") or []) > k and p["season"][k]}


def court(season):
    """{player id: [RAPM on offense, on defense, % of games started]}: his latest 3-year RAPM as of that season (forecast.py's rule:
    up to two seasons back), and this season's starts. None where there is none."""
    ids = players("savant-current.json").get(season) or players("savant-data.json")[season]
    got = F.rapm(ids, [int(season[:4])] * len(ids))
    num, st = lambda v: None if v is None or np.isnan(v) else round(float(v), 2), started(season)  # noqa: E731
    return {str(i): [num(o), num(q), num(st.get(i))] for i, (o, q) in zip(ids, got)}


def write(season):
    folder = os.path.join(F.ROOT, "public", "contract-value", "court")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, season + ".json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(court(season), separators=(",", ":")) + "\n")


def ratings(d):
    """Each as a distance from the average at his position that season (possessions count); 0 when he has none."""
    d = d.reset_index(drop=True)
    x = pd.DataFrame({"rate": d.rate, "bpm": pd.to_numeric(d.bpm)})
    r = F.rapm(d.id.values, d.y.values)
    x["orapm"], x["drapm"] = np.array(r, float).T
    x["starts"] = [started(F.season(int(y))).get(int(i), np.nan) for i, y in zip(d.id, d.y)]
    for k in RATINGS:
        g = pd.DataFrame({"y": d.y, "pos": d.pos, "v": x[k] * d.poss, "n": d.poss.where(x[k].notna())}).groupby(["y", "pos"])[["v", "n"]].transform("sum")
        x[k] = (x[k] - g.v / g.n.where(g.n > 0)).fillna(0)
    return x


def spread(v, w):
    return float(np.sqrt(np.average((v - np.average(v, weights=w)) ** 2, weights=w)))


def level(d):
    """What is held level while the ratings are learned."""
    a, p = d.age.fillna(27).values, d.poss.values
    x = [(a - 27) / 4, np.maximum(23 - a, 0) / 2, np.maximum(a - 30, 0) / 3, np.maximum(a - 34, 0) / 3]
    x += [(d.pos == q).values.astype(float) for q in F.POSITIONS] + [np.minimum(p / 1000, 1), np.minimum(p / 3000, 1), np.log(p + 200) - 8]
    return np.column_stack(x)


class Mix:
    def __init__(s, d, net, mins):
        d = d[d.poss > 0].reset_index(drop=True)
        x = ratings(d)
        use = (d.poss > 1000).values
        s.sd = x[use].std().values
        x, by = np.c_[x.values / s.sd, level(d)], pd.MultiIndex.from_arrays([d.id, d.y])
        s.raw, s.d = x[:, :MANY], d
        n = F.at(d.set_index(["id", "y"]), d.id, d.y + 1).reset_index(drop=True)
        ok = ((d.y >= 2003) & (d.poss > 300) & n.oo.notna() & (n.ow.fillna(0) > 0)).values
        s.w = (n.ow / (n.ow + 800)).values[ok]
        y = (n.oo - ROLE * 100 * (n["min"] / (48 * n.G) - 0.22)).values[ok]
        s.x, s.y, s.year = np.c_[x[ok] - np.average(x[ok], axis=0, weights=s.w), np.zeros(ok.sum())], y - np.average(y, weights=s.w), d.y.values[ok] + 1
        keys = [k for k in net if k[0] >= 2004]
        at = {k: i for i, k in enumerate(keys)}
        m = mins[mins.y >= 2004].copy()
        m["t"] = [at[k] for k in zip(m.y, m.team)]
        share = (5 * m.m / m.t.map(m.groupby("t").m.sum())).values
        row = pd.Series(np.arange(len(d)), index=by).reindex(pd.MultiIndex.from_arrays([m.id, m.y - 1])).values
        old = ~np.isnan(row)
        a = np.zeros((len(keys), x.shape[1] + 1))
        np.add.at(a, m.t.values[old], np.c_[x, np.zeros(len(x))][row[old].astype(int)] * share[old, None])
        np.add.at(a[:, -1], m.t.values[~old], share[~old])          # newcomers: no season before
        s.ty = np.array([k[0] for k in keys])
        flat = lambda q: q - pd.DataFrame(q).groupby(s.ty).transform("mean").values.reshape(q.shape)  # noqa: E731
        s.a, s.net = flat(a), flat(np.array([net[k] for k in keys]))
        s.seasons = sorted({int(t) for t in s.ty})
        s.hold = np.r_[np.full(MANY, HOLD), np.full(x.shape[1] - MANY, LEVEL), 1.0]

    def fit(s, seasons, only=RATINGS):
        p, t = np.isin(s.year, seasons), np.isin(s.ty, seasons)
        j = [i for i in range(s.x.shape[1]) if i >= MANY or RATINGS[i] in only]
        x, a = s.x[p][:, j], s.a[t][:, j]
        c = np.zeros(s.x.shape[1])
        c[j] = np.linalg.solve((x * s.w[p, None]).T @ x + TEAM * a.T @ a + np.diag(s.hold[j]), (x * s.w[p, None]).T @ s.y[p] + TEAM * a.T @ s.net[t])
        return c

    def test(s, only=RATINGS):
        """Every season from the ones before it: {season: (team miss squared, teams, on/off miss squared, weight)}."""
        out = {}
        for t in s.seasons[LEARN:]:
            c, p, m = s.fit([q for q in s.seasons if q < t], only), s.year == t, s.ty == t
            out[t] = (((s.net[m] - s.a[m] @ c) ** 2).sum(), m.sum(), (s.w[p] * (s.y[p] - s.x[p] @ c) ** 2).sum(), s.w[p].sum())
        return out

    def weights(s, c):
        """On the ratings' own units, the whole set on the spread Savant value has."""
        k = c[:MANY] / s.sd
        big = ((s.d.poss > 1000) & (s.d.y >= FIRST)).values
        v, w = s.raw[big] @ c[:MANY], s.d.poss.values[big]
        k = k * spread(s.d.rate.values[big], w) / spread(v, w)
        return {n: round(float(q), 4) for n, q in zip(RATINGS, k)}


def main(folder):
    import forecast_fit as T
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    d = F.cards(until=F.season(last))
    d["bpm"] = d.bp
    q = Mix(d, *T.teams(folder, last))
    miss = lambda r, i: round(float(np.sqrt(sum(v[i] for v in r.values()) / sum(v[i + 1] for v in r.values()))), 3)  # noqa: E731
    full = q.test()
    tests = {"seasons": len(full), "from": F.season(min(full)), "to": F.season(max(full)), "mix": {"team": miss(full, 0), "on_off": miss(full, 2)}}
    for name, only in [(k, (k,)) for k in RATINGS[:2]] + [("rapm", RATINGS[2:4])] + [("without_" + k, tuple(j for j in RATINGS if j != k)) for k in RATINGS]:
        r = q.test(only)
        tests[name] = {"team": miss(r, 0), "on_off": miss(r, 2), "mix_better": sum(bool(full[t][0] < r[t][0]) for t in full)}
    drop = np.array([q.fit([u for u in q.seasons if u != t])[:MANY] for t in q.seasons])      # each season left out in turn
    c, n = q.fit(q.seasons), len(q.seasons)
    err = np.sqrt((n - 1) / n * ((drop - drop.mean(0)) ** 2).sum(0))
    out = {"note": "Built by pipeline/basketball/contract_value/mix.py; do not edit by hand.", "learned": [F.season(q.seasons[0]), F.season(last)],
           "player_seasons": int(len(q.y)), "team_seasons": int(len(q.net)), "weights": q.weights(c),
           "sure": {k: round(float(a / b), 1) for k, a, b in zip(RATINGS, c, err)}, "tests": tests}
    with open(os.path.join(HERE, "mix.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    for y in range(FIRST, last + 2):
        write(F.season(y))
    print(json.dumps(out))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
