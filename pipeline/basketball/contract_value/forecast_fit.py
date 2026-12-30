#!/usr/bin/env python3
"""
forecast_fit.py: learns and tests forecast.py's numbers (writes forecast_model.json and forecast_tests.json).

Run once a year, when a season has finished and point.py has been run for it.

  look      how far back each stat should look: a season back counts d as much as the one after it, and the average at his
            position counts as K attempts (or possessions). Picked on next seasons through 2014-15, scored on 2015-16 on.
  trust     the same with each season weighed by how far its sample can be trusted (forecast.TRUST), one to five seasons ahead. His level is read this way.
  short_or_long  a short, worse season after a full, better one: which of the two told the truth, and where the forecast stood.
  level     points per 100 against an average player at his position, for each of the next five seasons. One ridge
            regression with four things to answer to at once: every team's net rating that season given who played (weight
            3 a team), and each player's own on/off (1), BPM (0.5) and Savant value (0.3), by how much he played.
  minutes   share of his team's minutes. Out of the league is zero. First and second-year men have their own start and their own worth of a role, and a
            high pick with a role keeps it longer: read like everyone else, rookies came out low (Adam, Dec 24 2026: "it still hates rookies").
            Past 34 a game what the line says counts in part, and how much is learned with it (`top`): tests.top has it with and without.
  every     the same forecasts with the stats on file (forecast.whole_record) and without them: teams, players' own ratings and minutes, and in how
            many seasons they were closer. How strongly they are held (EVERY) was picked on the same tests: 5,000 to 20,000 and 2,000 to 8,000 are close.
  rapm_hold how many possessions move his RAPM half way from zero, read off RAPM's own margins of error (forecast.RAPM_HOLD). A year out leaves it
            fewer, and the empty part is filled from his box score and half of what he was beyond it before (forecast.filled), not with zero.
  test      every season from 2008-09 is forecast by a model that has seen nothing later than the season before it.
            Three outside answers: the net rating of every team, his minutes, and the salary of every negotiated deal that
            was not a maximum (gm_feed/contract_grades.json). The price of a point is the Value tab's own (point.json), not fitted here.
  growth    how far players under 27 end up above minutes times level, for each season ahead (forecast.growth_inputs),
            with a start of its own for everyone, for first-year men and for second-year men.
  aging     how much of what the lines take off past 30 is given back or taken off again (forecast.given_back),
            of his worth and, separately, of his minutes (forecast.stays_on): stars past 30 played 1 to 2.5 minutes a game more than the lines said.
  trees     the second opinion (forecast.like_him, trees.json.gz): decision trees on what every player was going into a summer and on what the
            lines said of him, learned each summer from the ones before. Counts for a third of next season and less of each one after
            it (forecast.TOGETHER), from the first summer with 900 behind it.
  titles    each season priced by titles instead of wins (title_price.py), against every deal since 2011, first salary against the forecast
            made before it, held to the most he was allowed. It has to come closer, or this stops (tests.titles). And whether a star
            wins more than the same points spread out (star_wins.py): he does not. A forecast can miss, and the title curve is steeper going up than
            down, so the chance is averaged over how far forecasts like his have missed by then: by his minutes, and wider for a young
            man in a small role (price.spread; price.off is one number for all regulars, which GM Savant uses). Read as exact, whole contracts missed by 9.9% of the cap,
            with the miss in by 9.2% (span.all).
  injuries  whether the minutes forecast is fair after each kind of long absence, all of them and since 2017 alone.
  if_healthy  the forecast with injuries off (forecast.never_hurt), against regulars who were hurt and then stayed healthy.
  tear      how far under his forecast level a man plays the season after a torn ACL, Achilles or knee tendon.
  under_way what the rest of a season holds for a man part way through it, and the minutes forecast made then (forecast.SO_FAR), and what his own injuries say about the games he will play (games).
  recovery  what each kind of long absence did to the players who had it, by age: their minutes in the three seasons after it
            against the 20 healthy players most like each of them the season before. Shown on the card; not an input.
  slot      what draft slot still says once a player has an NBA record, after each season.
  range     how far those forecasts missed: 1 player in 10 did worse than the low end, 1 in 10 better than the high end. `range`
            is for so many seasons together, `each` for that season alone.

The box scores are the Data Room's player_games tables (release assets), as past.py downloads them.

  python3 pipeline/basketball/contract_value/forecast_fit.py /tmp/player_games          about 4 minutes (needs scikit-learn)
  python3 pipeline/basketball/contract_value/forecast_fit.py draft                      rebuilds draft.json from the seed
  python3 pipeline/basketball/contract_value/forecast_fit.py playoffs                   rebuilds playoffs.json from the rotation files, once a
                                                                                        season's playoffs are over
  python3 pipeline/basketball/contract_value/forecast_fit.py trust                      prints forecast.TRUST as it would be learned today (needs scipy)
"""
import base64
import bisect
import collections
import glob
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

import forecast as F
import star_wins
import twos

TASKS = {"team": 3.0, "onoff": 1.0, "bpm": 0.5, "rate": 0.3}
RIDGE = 20.0
EVERY = {"level": 20000.0, "minutes": 8000.0}      # and on the stats on file (forecast.whole_record), about 200 of them: each moves a forecast a little, none of them much
TOP = 34 / 48            # minutes forecast past this many count only in part, learned with the line: stars were said to play up to 41 a game
ROLE = 0.0991            # what a point of minutes share flatters on/off by (Savant value's own gamma)
TEST = 2008              # the first season forecast in the tests
WHY = 2012               # minutes are learned from seasons since the injury log is good, once there are enough of them
DEAL_FIRST = 2009
TOGETHER = [("acl",), ("achilles_tear",), ("knee_surgery", "meniscus"), ("knee_ligament",), ("knee",), ("leg_break",), ("foot",), ("ankle",), ("back",), ("hip",), ("shoulder",), ("arm",),
            ("hamstring", "calf", "thigh")]              # kinds of long absence that are looked at as one
AGES = (("under 25", 0, 25), ("25 to 28", 25, 29), ("29 or older", 29, 99))
GROWTH_FIRST = 2013      # the first summer growth is tested on: four finished seasons of forecasts behind it
SIGNED_FROM = 2011       # deals the price by titles is tested on, and the forecasts (by wins) they are split at
BANDS = (0, 0.03, 0.06, 0.10, 0.14, 0.20, 0.27, 1)
LEVELS = {"points": (1.4, 2, 3, 4.5, 6, 8), "load": (0, 0.08, 0.12, 0.16, 0.24), "under": (1, 2, 3, 4, 1000), "titles": (0, 0.25, 0.5, 0.75, 1)}      # tried for each number behind the price (levels)
LIKE, FEWEST = 20, 8     # healthy players each hurt one is held against; fewest hurt players a row is given for


def draft():
    picks = {}
    for f in sorted(glob.glob(os.path.join(F.ROOT, "pipeline", "basketball", "seed", "*.json.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as h:
            x = json.load(h)
        if isinstance(x, dict) and "PERSON_ID" in x and "DRAFT_NUMBER" in x and len(x["PERSON_ID"]) > 1000:
            for i, p in x["PERSON_ID"].items():
                n = x["DRAFT_NUMBER"][i]
                if n and n == n:
                    picks[int(p)] = int(float(n))
    seen = {int(p["id"]) for name in ("savant-data.json", "savant-current.json") for s, b in F.load("public", name)["data"].items() if s >= F.FIRST for p in b["players"]}
    note = "Overall draft pick by NBA player id, from the NBA's PlayerIndex (pipeline/basketball/seed). A player who is not here went undrafted. Built by forecast_fit.py draft; add each June's class before the season."
    with open(os.path.join(F.HERE, "draft.json"), "w", encoding="utf-8") as h:
        json.dump({"note": note, "picks": {str(k): picks[k] for k in sorted(picks) if k in seen}}, h, separators=(",", ":"))


def playoffs():
    """playoffs.json: for every player who was in a playoff rotation, how many more minutes a game he played there than in the last
    41 games he played of that regular season. From Coaching Savant's rotation files (who was on the floor, game by game)."""
    out = {}
    for f in sorted(glob.glob(os.path.join(F.ROOT, "public", "bcs", "data", "rotation", "*.json.gz"))):
        with gzip.open(f, "rt", encoding="utf-8") as h:
            t = json.load(h)
        c = {k: i for i, k in enumerate(t["columns"])}
        mins = {"RS": collections.defaultdict(list), "PO": collections.defaultdict(list)}
        for r in t["rows"]:
            if r[c["kind"]] in mins and str(r[c["pid"]]).isdigit():
                mins[r[c["kind"]]][str(r[c["pid"]]), r[c["team"]]].append((r[c["date"]], sum(b - a for a, b in r[c["intervals"]]) / 60))
        there = {}
        for (i, team), games in mins["PO"].items():
            before = [m for _, m in sorted(mins["RS"].get((i, team), []))[-41:]]
            if len(before) >= 20 and len(games) >= 4:
                there[i] = round((sum(m for _, m in games) / len(games) - sum(before) / len(before)) * min(len(games), 15) / 15, 2)
        if there:
            out[os.path.basename(f)[:4]] = {i: there[i] for i in sorted(there, key=int)}
    note = "Minutes a game each player gained (or lost) in the playoffs against his last 41 games of that regular season, times his playoff games over 15 (15 at the most); players with 4 playoff games and 20 regular-season games for that team. By the year the season began. Built by forecast_fit.py playoffs from public/bcs/data/rotation; run it when a season's playoffs are over."
    with open(F.PLAYOFFS, "w", encoding="utf-8") as h:
        json.dump({"note": note, "seasons": out}, h, separators=(",", ":"))
    print({y: len(v) for y, v in out.items()})


def teams(folder, last):
    """Every team's net rating per 100 and every player's minutes for it, from the box scores."""
    net, mins = {}, []
    for y in range(2003, last + 1):
        with gzip.open(os.path.join(folder, F.season(y) + ".json.gz"), "rt", encoding="utf-8") as f:
            t = json.load(f)
        c = {k: i for i, k in enumerate(t["columns"])}
        side, foe, on = collections.defaultdict(lambda: [0, 0]), {}, collections.Counter()
        for r in t["rows"]:
            k = (r[c["game_id"]], r[c["team"]])
            side[k][0] += r[c["pts"]] or 0
            side[k][1] = max(side[k][1], r[c["team_poss"]] or 0)
            foe[k] = (r[c["game_id"]], r[c["opponent"]])
            on[(r[c["player_id"]], k[1])] += r[c["min"]] or 0
        s = collections.defaultdict(lambda: [0, 0])
        for k, (pts, poss) in side.items():
            if foe[k] in side:
                s[k[1]][0] += pts - side[foe[k]][0]
                s[k[1]][1] += (poss + side[foe[k]][1]) / 2
        net.update({(y, k): 100 * a / b for k, (a, b) in s.items()})
        mins += [(y, i, t_, m) for (i, t_), m in on.items() if m]
    return net, pd.DataFrame(mins, columns=["y", "id", "team", "m"])


# what chance alone does to a season's BPM, points per 100 squared times his possessions: 462 of them are as much luck as him (F.TRUST), and men differ by 2.6
LUCK = 462 * 2.6 ** 2
LEAST = 0.25             # a season with fewer of its games than this, the rest lost hurt, says nothing about what he is worth when he plays


def outcomes(b, d, last):
    """What each player went on to do, one frame for each season ahead. `ms` is his share of his team's minutes in the games he could play,
    so a game lost hurt counts neither for him nor against him, and a season lost nearly whole is not known. Out of the league is zero.
    `played` is his share of all his team's minutes, missed games and all. `usg` is the usage he is given credit for (F.carried): his usage and his
    true shooting against the average at his position, each held toward it."""
    def over(k, by):
        x = d[d[k].notna() & (d[by] > 0)]
        usual = x.assign(v=x[k].astype(float) * x[by]).groupby(["y", "pos"])[["v", by]].sum().pipe(lambda g: g.v / g[by])
        return lambda q: ((pd.to_numeric(q[k]) - F.at(usual, q.index.get_level_values(1), q.pos).values) * q[by] / (q[by] + F.LOOK[k][3])).fillna(0)
    use, shot = over("usg", "poss"), over("ts", "ts_n")
    k_ = d.assign(bc=d.bp - F.at(d.assign(v=d.bp * d.poss).groupby(["y", "pos"])[["v", "poss"]].sum().pipe(lambda g: g.v / g.poss), d.y, d.pos).values).set_index(["id", "y"])
    role = b.assign(lost=((b.hurt0 > F.OUT_LONG) & (b.gs0 < LEAST)).astype(float), role0=b.role0 * b.here0).set_index(["id", "y"])[["role0", "lost"]]
    out = []
    for h in range(1, F.AHEAD + 1):
        q, r = F.at(k_, b.id, b.y + h), F.at(role, b.id, b.y + h)
        o = pd.DataFrame({"known": (b.y + h <= last).values & ~(r.lost.fillna(0).values > 0), "poss": q.poss.fillna(0).values, "rate": q.rate.fillna(0).values, "bpm": q.bp.fillna(0).values, "bc": q.bc.fillna(0).values,
                          "usg": F.carried(use(q), shot(q)), "onoff": q.oo.fillna(0).values, "ow": np.where(q.oo.notna(), q.ow.fillna(0), 0), "ms": r.role0.fillna(0).values, "played": (q["min"] / (48 * q.G)).fillna(0).values})
        out.append(o)
    return out


def held_by(names, every):
    """The ridge on each input: `every` on the stats on file, or so much of it that they say nothing (None)."""
    return np.array([(every or 1e15) if k.startswith(F.ALL) else RIDGE for k in names])


class Level:
    """The four-way regression for one season ahead."""
    def __init__(s, b, o, h, net, mins):
        x = F.level_inputs(b, h)
        s.names, v = list(x.columns), x.values.astype(float)
        s.w = np.where(o.known, o.poss / (o.poss + 2000), 0)
        ref = np.maximum(s.w, 0.01)
        s.mean = np.average(v, axis=0, weights=ref)
        s.sd = np.sqrt(np.average((v - s.mean) ** 2, axis=0, weights=ref))
        s.sd[s.sd == 0] = 1
        s.z = np.c_[(v - s.mean) / s.sd, np.zeros((len(v), 2))]      # the last two: newcomers' share of the minutes, and their draft slots
        s.year = b.y.values + h
        s.tasks = [(o.rate.values, s.w, TASKS["rate"]), (o.bpm.values, s.w, TASKS["bpm"]),
                   (o.onoff.values - ROLE * 100 * (o.played.values - 0.22), np.where(o.ow > 0, o.ow / (o.ow + 800), 0), TASKS["onoff"])]
        keys = [k for k in net if k[0] >= 2004]
        at = {k: i for i, k in enumerate(keys)}
        m = mins[mins.y >= 2004].copy()
        m["t"] = [at[k] for k in zip(m.y, m.team)]
        m["sh"] = 5 * m.m / m.t.map(m.groupby("t").m.sum())
        m["row"] = F.at(pd.Series(np.arange(len(b)), index=pd.MultiIndex.from_arrays([b.id, s.year])), m.id, m.y).values
        lp = b.drop_duplicates("id").set_index("id").lp
        a = np.zeros((len(keys), s.z.shape[1]))
        old, new = m[m.row.notna()], m[m.row.isna()]
        np.add.at(a, old.t.values, s.z[old.row.values.astype(int)] * old.sh.values[:, None])
        np.add.at(a[:, -2], new.t.values, new.sh.values)
        np.add.at(a[:, -1], new.t.values, new.sh.values * lp.reindex(new.id).fillna(1.1).values)
        s.ty = np.array([k[0] for k in keys])
        s.a = a - pd.DataFrame(a).groupby(s.ty).transform("mean").values
        s.net = np.array([net[k] for k in keys])
        s.before = np.array([net.get((k[0] - 1, k[1]), 0.0) for k in keys])

    def fit(s, before, without=False):
        """Coefficients from outcomes in seasons earlier than `before`. `without`: and a second set, without the stats on file."""
        n = s.z.shape[1]
        h, g = np.zeros((n, n)), np.zeros(n)
        t = s.ty < before
        h += TASKS["team"] * s.a[t].T @ s.a[t]
        g += TASKS["team"] * s.a[t].T @ s.net[t]
        for y, w, much in s.tasks:
            w = np.where(s.year < before, w, 0)
            q = s.z - np.average(s.z, axis=0, weights=w)
            h += much * (q * w[:, None]).T @ q
            g += much * (q * w[:, None]).T @ (y - np.average(y, weights=w))
        held = [np.r_[held_by(s.names, every), 1, 1] for every in (EVERY["level"], None)]
        return tuple(np.linalg.solve(h + np.diag(x), g) for x in held) if without else np.linalg.solve(h + np.diag(held[0]), g)

    def plain(s, c):
        by = c[:-2] / s.sd
        return {"at": float(-(s.mean * by).sum()), "by": dict(zip(s.names, map(float, by)))}


def ridge(x, y, use, every=RIDGE):
    v, t = x.values.astype(float), y[use]
    mean, sd = v[use].mean(0), v[use].std(0)
    sd[sd < 1e-4] = 1                          # the same for all of them, or for all but one man by a hair: it says nothing here
    z = (v[use] - mean) / sd
    by = np.linalg.solve(z.T @ z + np.diag(held_by(x.columns, every)), z.T @ (t - t.mean())) / sd
    return {"at": float(t.mean() - (mean * by).sum()), "by": dict(zip(x.columns, map(float, by)))}


def minutes_line(x, y, use):
    """The same for minutes, where more of them in the playoffs may not count against a young player. `top`: past that share of a game, how much of what
    the line says over it men really played."""
    m = ridge(x, y, use, EVERY["minutes"])
    m["by"]["young_po"] = max(m["by"]["young_po"], -max(m["by"]["po"], 0.0))
    over = np.maximum(F.line(x[use], m) - TOP, 0)
    m["top"] = [TOP, float(np.clip((over * (y[use] - TOP)).sum() / (over**2).sum(), 0, 1))]
    return m


def recent(b, use):
    """The rows minutes are learned from: 2012-13 on. The first tests, with fewer than 900 of those behind them, use every season."""
    late = use & (b.y >= WHY).values
    return late if late.sum() >= 900 else use


def rms(e):
    return float(np.sqrt(np.mean(np.square(e))))


def closer_by(before, after, year, who, times=1.0):
    """Two sets of misses side by side: how many, the typical miss of each, and in how many seasons the second was closer."""
    e = pd.DataFrame({"a": np.square(before[who]), "b": np.square(after[who]), "y": year[who]}).dropna()
    by = e.groupby("y")[["a", "b"]].mean()
    return {"n": len(e), "miss_without": round(times * float(np.sqrt(e.a.mean())), 3), "miss": round(times * float(np.sqrt(e.b.mean())), 3), "closer_in": int((by.b < by.a).sum()), "seasons": len(by)}


def look(d, last):
    """How far back: for each stat, the d and K that guess next season best, and what other look-backs miss by."""
    out = {}
    for k in F.LOOK:
        x = d[["id", "y", "pos", k, k + "_n"]].set_axis(["id", "y", "pos", "v", "n"], axis=1)
        x = x.assign(v=pd.to_numeric(x.v), n=pd.to_numeric(x.n).fillna(0))
        x = x[x.v.notna() & (x.n > 0) & (x.y <= last)]
        g = x.assign(vn=x.v * x.n).groupby(["y", "pos"])[["vn", "n"]].sum()
        x["c"] = x.v - F.at(g.vn / g.n, x.y, x.pos).values
        z = x.set_index(["id", "y"])[["c", "n"]]
        x = x[x.y >= 2000]
        lag = [F.at(z, x.id, x.y - j).fillna(0).values for j in range(1, F.BACK + 1)]
        use = sum(q[:, 1] for q in lag[:3]) > 0
        med = float(x.n.median())
        y, w, tr = x.c.values[use], (x.n / (x.n + med)).values[use], (x.y <= 2014).values[use]
        lag = [q[use] for q in lag]

        def guess(back, own, upto=F.BACK):
            a, n = 0.0, own
            for j, q in enumerate(lag[:upto]):
                a, n = a + back ** j * q[:, 1] * q[:, 0], n + back ** j * q[:, 1]
            return a / np.where(n > 0, n, 1)
        miss = lambda e, m: float(np.sqrt((w[m] * (y[m] - e[m]) ** 2).sum() / w[m].sum()))  # noqa: E731
        owns = med * np.array([0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 1.5, 2, 3])
        best = lambda backs, upto=F.BACK: min((miss(guess(b, o, upto), tr), b, o) for b in backs for o in owns)  # noqa: E731
        one, all_ = best([1.0], 1), best(np.arange(0.05, 1.01, 0.05))
        used = F.LOOK[k][2:]
        out[k] = {"best": [round(float(all_[1]), 2), round(all_[2])], "used": list(used), "miss": {"average": round(miss(np.zeros(len(y)), ~tr), 4), "last_season": round(miss(guess(one[1], one[2], 1), ~tr), 4),
                  "best": round(miss(guess(all_[1], all_[2]), ~tr), 4), "used": round(miss(guess(*used), ~tr), 4)}}
    return out


def seasons_after(d, k, last):
    """For each of the next five seasons: what a stat was in up to F.BACK seasons before (newest first, `h` seasons back) against the average at his
    position, their samples, what it then was, how much that counts, and whether it is one of the seasons learned from."""
    x = d[["id", "y", "pos", k, k + "_n"]].set_axis(["id", "y", "pos", "v", "n"], axis=1)
    x = x.assign(v=pd.to_numeric(x.v), n=pd.to_numeric(x.n).fillna(0))
    x = x[x.v.notna() & (x.n > 0) & (x.y <= last)]
    g = x.assign(vn=x.v * x.n).groupby(["y", "pos"])[["vn", "n"]].sum()
    x["c"] = x.v - F.at(g.vn / g.n, x.y, x.pos).values
    z, med, out = x.set_index(["id", "y"])[["c", "n"]], float(x.n.median()), []
    for h in range(1, F.AHEAD + 1):
        t = x[x.y >= 2000 + h - 1]
        c, n = (np.stack(q, axis=1) for q in zip(*(F.at(z, t.id, t.y - h - j).fillna(0).values.T for j in range(F.BACK))))
        use = n[:, :3].sum(axis=1) > 0
        out.append((c[use], n[use], t.c.values[use], (t.n / (t.n + med)).values[use], (t.y <= 2014).values[use]))
    return out, med


def trusted(c, n, h, by):
    return (F.reads(n, np.broadcast_to(np.arange(1.0, F.BACK + 1), n.shape), *by, h) * c).sum(axis=1)


def trust(d, last):
    """F.TRUST against F.LOOK's set fade on 2015-16 on, one to five seasons ahead: {stat: [[miss with the fade, miss by how far each sample can be trusted], ...]}.
    `small`: next season for men with under a quarter of the usual sample this season and more than the usual one the season before, all seasons."""
    out = {}
    for k, by in F.TRUST.items():
        rows, small, (back, own), (sets, med) = [], None, F.LOOK[k][2:], seasons_after(d, k, last)
        for h, (c, n, y, w, learned) in enumerate(sets, 1):
            v = back ** np.arange(F.BACK) * n
            says = (v * c).sum(axis=1) / (v.sum(axis=1) + own), trusted(c, n, h, by)
            miss = lambda who: [float(f"{np.sqrt(np.average((y - q)[who] ** 2, weights=w[who])):.5g}") for q in says]  # noqa: E731,B023
            rows.append(miss(~learned))
            if h == 1:
                who = (n[:, 0] > 0) & (n[:, 0] < med / 4) & (n[:, 1] > med)
                small = [int(who.sum()), *miss(who)]
        out[k] = {"used": list(by), "miss": rows, "small": small}
    return out


def luck(d, k):
    """For a shooting percentage, the attempts at which chance alone counts as much as how far men truly differ, seasons through 2014-15. Makes and
    misses are coin flips, so this one is known and not learned: no sample settles sooner."""
    if k not in ("sh3", "sh2", "ft"):
        return 0.0
    x = d[["y", "pos", k, k + "_n"]].set_axis(["y", "pos", "v", "n"], axis=1)
    x = x.assign(v=pd.to_numeric(x.v), n=pd.to_numeric(x.n).fillna(0))
    x = x[x.v.notna() & (x.n > 0) & (x.y <= 2014)]
    g = x.assign(vn=x.v * x.n).groupby(["y", "pos"])[["vn", "n"]].sum()
    mean = F.at(g.vn / g.n, x.y, x.pos).values
    flip, w = mean * (100 - mean), x.n / (x.n + x.n.median())
    return float((w * flip).sum() / (w * ((x.v - mean) ** 2 - flip / x.n)).sum())


def learn_trust(only=None):
    """Prints F.TRUST as the seasons through 2014-15 have it. Needs scipy; run it by hand when a stat is added."""
    from scipy.optimize import minimize
    last = int(F.load("public", "contract-value", "model.json")["last_finished"][:4])
    d = F.cards(until=F.season(last))
    for k in only or F.TRUST:
        sets, med = seasons_after(d, k, last)
        least = luck(d, k)
        by = lambda p: (1 / (1 + np.exp(-p[0])), 1 / (1 + np.exp(-p[1])), max(med * np.exp(p[2]), least))  # noqa: E731,B023
        miss = lambda p: sum(np.average((y - trusted(c, n, h, by(p)))[tr] ** 2, weights=w[tr]) for h, (c, n, y, w, tr) in enumerate(sets, 1) if h != 4)  # noqa: E731,B023
        start = miss([0, 0.5, -1])
        best = min((minimize(miss, p, method="Nelder-Mead", options={"maxiter": 90, "xatol": 0.03, "fatol": 1e-5 * start}) for p in ([0, 1.5, -1], [-2, 2, -1.5])), key=lambda q: q.fun)
        print(k, [float(f"{v:.3g}") for v in by(best.x)], "in use", F.TRUST[k], flush=True)


def short_or_long(b, d, o, lev):
    """A short season (600 possessions or more, 55% of the one before or less) that was a point or more worse than the full one before it. Which told
    the truth? [players, what the short one said, what the full one said, what they went on to do, the forecast], points per 100, one and two seasons on."""
    m, z = {}, {}
    for k in ("bp", "rt"):
        x = d.assign(v=pd.to_numeric(d[k]), n=pd.to_numeric(d[k + "_n"]).fillna(0))
        x = x[x.v.notna() & (x.n > 0)]
        g = x.assign(vn=x.v * x.n).groupby(["y", "pos"])[["vn", "n"]].sum()
        z[k] = x.assign(c=x.v - F.at(g.vn / g.n, x.y, x.pos).values).set_index(["id", "y"])[["c", "n"]]
    for j in (0, 1):
        q = [F.at(z[k], b.id, b.y - j).fillna(0) for k in ("bp", "rt")]
        m[j] = (q[0].c.values + q[1].c.values) / 2, q[1].n.values
    who = (m[1][1] >= 3000) & (m[0][1] >= 600) & (m[0][1] <= 0.55 * m[1][1]) & (m[1][0] - m[0][0] >= 1) & ~np.isnan(lev[:, 0])
    out = []
    for h in (0, 1):
        q = o[h]
        k = who & q.known.values & (q.poss.values >= 1000) & ~np.isnan(lev[:, h])
        w = (q.poss.values / (q.poss.values + 2000))[k]
        out.append([int(k.sum()), *(round(float(np.average(v[k], weights=w)), 2) for v in (m[0][0], m[1][0], (q.rate.values + q.bc.values) / 2, lev[:, h]))])
    return out


def rapm_none(b):
    """What a player with no RAPM is taken to have: a line on his settled BPM and on/off, learned on players in their first
    three seasons through 2007-08 (before the first season tested) and scored on rookies since. `box`: what every player with
    1,500 possessions behind him has for his BPM alone, for the card's line on what his box score doesn't show."""
    has = b[(b.y >= F.RAPM_FIRST) & (b.ly == b.y)].copy()
    has[["rapm_o", "rapm_d"]] = F.rapm(has.id, has.y)[:, :2]
    has = has[has.rapm_o.notna()]
    x = np.c_[np.ones(len(has)), has.f_bp, has.f_onoff]
    learn, test = ((has.y < TEST) & (has.exp <= 3)).values, ((has.y >= TEST) & (has.exp <= 1) & (has.ev_rt >= 500)).values
    out = {}
    for k in F.RAPM_NONE:
        v = has[k].values
        c = np.linalg.lstsq(x[learn], v[learn], rcond=None)[0]
        out[k] = {"best": [round(float(q), 3) for q in c], "used": list(F.RAPM_NONE[k]), "rookies": int(test.sum()), "miss": {"zero": round(rms(v[test]), 3), "used": round(rms(v[test] - x[test] @ F.RAPM_NONE[k]), 3)}}
    seen = has[has.ev_rt >= 1500]
    for k in F.BOX:
        c = np.polyfit(seen.f_bp, seen[k], 1)[::-1]
        out.setdefault("box", {})[k] = {"best": [round(float(q), 3) for q in c], "used": list(F.BOX[k]), "seasons": len(seen)}
    return out


def rapm_hold(last):
    """The possessions that move a man's RAPM half way from zero, read off RAPM's own margins of error: one over the margin squared goes up in a
    line with the possessions, and it crosses zero that many below none. Against the ones in use (F.RAPM_HOLD)."""
    rows = []
    for y in range(F.RAPM_FIRST, last + 1):
        x = F.load("public", "savant-ext", "s", F.season(y) + ".json")
        at_ = [x["keys"].index(k) for k in ("orapm3", "orapm3_moe", "drapm3_moe")] if "orapm3_moe" in x["keys"] else None
        for p in x["players"].values() if at_ else ():
            r = p.get("season") or []
            if len(r) > max(at_) and all(r[i] for i in at_):
                rows.append((r[at_[0]][1], r[at_[1]][0], r[at_[2]][0]))
    n, *moe = np.array(rows, float).T
    out = {"seasons": len(rows)}
    for k, m in zip(F.RAPM_HOLD, moe):
        slope, start = np.polyfit(n, 1 / m ** 2, 1)
        out[k] = {"best": round(float(start / slope)), "used": F.RAPM_HOLD[k], "r": round(float(np.corrcoef(n, 1 / m ** 2)[0, 1]), 3)}
    return out


def learn(x, y):
    size = np.sqrt((x ** 2).mean(0))
    z = x / size
    return np.linalg.solve(z.T @ z + RIDGE * np.eye(z.shape[1]), z.T @ y) / size


def growth(b, w, raw, last):
    """Growth learned on every season finished, and the forecasts with it added as each summer would have learned it."""
    out, model = w.copy(), []
    for h in range(F.AHEAD):
        x, y = F.growth_inputs(b, w[:, h]), raw[:, h] - w[:, h]
        ok = ~np.isnan(w[:, h]) & ~np.isnan(raw[:, h])
        for t in range(GROWTH_FIRST, last + 2):
            now, use = (b.y == t - 1).values & ~np.isnan(w[:, h]), ok & (b.y + h + 1 <= t - 1).values
            if use.sum() >= 900:
                out[now, h] = np.maximum(w[now, h] + x[now] @ learn(x[use], y[use]), 0)
        model.append(learn(x[ok], y[ok]))
    return model, out


def turned(w, raw, y, prices, floor, age):
    """What good young players went on to be worth beyond what was said, two and more seasons ahead (F.turned): learned on every season finished, and the
    forecasts moved by it as each summer would have been. The next season is left as it is: it is what the price itself is set on. Each season counts by how
    large a miss is usual there. Last, which summers had enough behind them to move anything."""
    out, model, knew = w.copy(), [0.0], np.zeros(w.shape, bool)
    knew[:, 0] = True
    for h in range(1, F.AHEAD):
        x, much = F.got_further(w[:, h], floor, age), 1 / (0.03 + w[:, h])
        ok = ~np.isnan(w[:, h]) & ~np.isnan(raw[:, h]) & (x > 0)
        fit = lambda k: float(learn((x[k] * much[k])[:, None], (raw[k, h] - w[k, h]) * much[k])[0])  # noqa: B023, E731
        for t in prices:
            now, use = (y == t) & ~np.isnan(w[:, h]), ok & (y + h + 1 <= t)
            if use.sum() >= 500:
                out[now, h], knew[now, h] = w[now, h] + fit(use) * x[now], True
        model.append(fit(ok))
    return model, out, knew


def aging(b, w, at30, raw, last):
    """The same for how much of what the lines take off for the years past 30 is given back. `at30`: the lines with no birthday past it."""
    out, model = w.copy(), []
    for h in range(F.AHEAD):
        faded = np.maximum(at30[:, h] - w[:, h], 0)
        x, y = F.aging_inputs(b) * faded[:, None], raw[:, h] - w[:, h]
        older = (b.age > F.AGED).values & ~np.isnan(faded)
        ok = older & ~np.isnan(y)
        for t in range(GROWTH_FIRST, last + 2):
            now, use = (b.y == t - 1).values & older, ok & (b.y + h + 1 <= t - 1).values
            if use.sum() >= 200:
                out[now, h] = np.maximum(w[now, h] + F.given_back(b[now], learn(x[use], y[use])) * faded[now], 0)
        model.append(learn(x[ok], y[ok]))
    return model, out


def aging_minutes(b, ms, at30, o, last):
    """And how much of the minutes they take off. Two of them for the title step: worth alone given back left him the same worth in too few minutes."""
    model, share = [], np.zeros_like(ms)
    for h in range(F.AHEAD):
        faded = np.maximum(at30[:, h] - ms[:, h], 0)
        x, y = F.aging_inputs(b) * faded[:, None], np.where(o[h].known, o[h].ms, np.nan) - ms[:, h]
        older = (b.age > F.AGED).values & ~np.isnan(faded)
        ok = older & ~np.isnan(y)
        for t in range(GROWTH_FIRST, last + 2):
            now, use = (b.y == t - 1).values & older, ok & (b.y + h + 1 <= t - 1).values
            if use.sum() >= 200:
                share[now, h] = F.given_back(b[now], learn(x[use], y[use]))
        model.append(learn(x[ok], y[ok]))
    return model, share


LEAF = 12                # fewest players a tree may end on


def cut_points(v):
    """Up to 250 places to cut an input: half where the players are, half evenly over its range, so that the few best are told apart too.
    Never on a value anyone has."""
    u = np.unique(np.round(v[~np.isnan(v)], 7))
    if len(u) > 251:
        mid = (u[1:] + u[:-1]) / 2
        want = np.r_[np.quantile(v, np.linspace(0, 1, 127)[1:-1]), np.linspace(u[0], u[-1], 127)[1:-1]]
        return np.unique(mid[np.clip(np.searchsorted(mid, want), 0, len(mid) - 1)])
    return (u[1:] + u[:-1]) / 2


def grow_trees(x, y):
    """TREES trees on inputs already in steps, end to end, as forecast.trees() has them. Only this yearly fit needs scikit-learn."""
    from sklearn.ensemble import ExtraTreesRegressor
    m = ExtraTreesRegressor(F.TREES, min_samples_leaf=LEAF, max_features=0.4, random_state=1, n_jobs=-1).fit(x, y)
    out = {k: [] for k in ("starts", "by", "cut", "right", "say")}
    for e in m.estimators_:
        t = e.tree_
        end = t.children_left < 0
        assert (t.children_left[~end] == np.flatnonzero(~end) + 1).all()
        out["starts"].append(sum(map(len, out["by"])))
        out["by"].append(np.where(end, 255, t.feature))
        out["cut"].append(np.where(end, 0, np.floor(t.threshold)))
        out["right"].append(np.where(end, 0, t.children_right - np.arange(len(end))))
        out["say"].append(np.where(end, np.round(t.value[:, 0, 0] * 1e4), 0))
    return {k: np.array(v) if k == "starts" else np.concatenate(v).astype(np.int64) for k, v in out.items()}


def second_opinion(b, w, raw, last):
    """The trees for the seasons to come, and the forecasts with them in it as each summer would have had them."""
    x = F.tree_inputs(b)
    cuts = {**{k: cut_points(x[k].values.astype(float)) for k in x}, "line": cut_points(w[~np.isnan(w)])}
    z = F.steps(x, {k: c for k, c in cuts.items() if k != "line"})
    out, forest, alone = w.copy(), [], np.full_like(w, np.nan)
    for h in range(F.AHEAD):
        v, ok = np.c_[z, np.searchsorted(cuts["line"], w[:, h], side="right")], ~np.isnan(w[:, h]) & ~np.isnan(raw[:, h])
        for t in range(TEST, last + 2):
            now, use = (b.y == t - 1).values & ~np.isnan(w[:, h]), ok & (b.y + h + 1 <= t - 1).values
            if use.sum() >= 900 and now.any():
                said = F.like_him(b[now], w[now][:, [h]], {"cuts": cuts, "ahead": [grow_trees(v[use], raw[use, h])]})[:, 0]
                alone[now, h], out[now, h] = said, (1 - F.TOGETHER[h]) * w[now, h] + F.TOGETHER[h] * said
        forest.append(grow_trees(v[ok], raw[ok, h]))
    return {"cuts": cuts, "ahead": forest}, out, alone


def closer(b, w, both, alone, raw):
    """How much closer the two together were than the lines alone, by who and how far ahead: [players, miss of the lines, of the trees, of both,
    seasons both was closer in, seasons], priced by wins."""
    now, a = ((b.f_bp + b.f_rt) / 2).values, b.age.values
    out = {}
    for name, who in (("everyone", now > -99), ("stars 27 to 29", (now >= 2.5) & (a >= 27) & (a < 30)), ("stars 30 and up", (now >= 2.5) & (a >= 30)), ("stars under 27", (now >= 2.5) & (a < 27))):
        rows = []
        for h in range(F.AHEAD):
            m = who & ~np.isnan(alone[:, h]) & ~np.isnan(raw[:, h])
            e, y = [raw[m, h] - v[m, h] for v in (w, alone, both)], b.y.values[m]
            rows.append([int(m.sum()), *(round(rms(v), 4) for v in e), sum(rms(e[2][y == t]) < rms(e[0][y == t]) for t in np.unique(y)), len(np.unique(y))])
        out[name] = rows
    return out


def late(c, y, opened={}):  # noqa: B006
    """Signed after opening night: his first salary is for the part of a season that was left, and a forecast is for a whole one. The deals signed
    before it are scored by themselves too (before_opening_night)."""
    if y not in opened:
        g = twos.read(os.path.join(F.ROOT, "public", "bcs", "data", "games", F.season(y) + ".json.gz"))
        opened[y] = min(r[g[1]["date"]] for r in g[0] if r[g[1]["type"]] == "RS")
    return c["signed"] > opened[y]


def most_paid(years):
    """The most the league lets a team pay him next season, as a share of the cap: by how many seasons he has played."""
    return np.where(np.asarray(years, float) < 6.5, 0.25, np.where(np.asarray(years, float) < 9.5, 0.30, 0.35))


def signed(b, w, in_time=False):
    """Every deal since SIGNED_FROM that was not a minimum: first salary, forecast, and the most he could be paid, as shares of the cap. `in_time`:
    only those signed before opening night."""
    ids, row, caps, out = {}, {k: i for i, k in enumerate(zip(b.id, b.y))}, {}, []
    folder = os.path.join(F.ROOT, "public", "contracts", "p")
    for f in os.listdir(folder):
        c = F.load("public", "contracts", "p", f)
        if c.get("br_id"):
            ids[c["br_id"]] = int(c["id"])
    for c in F.load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        y = int(a["season"][:4])
        i = row.get((ids.get(c["br_id"]), y - 1))
        if a["type"] == "minimum" or y < SIGNED_FROM or i is None or np.isnan(w[i, 0]) or in_time and late(c, y):
            continue
        pay = a["pay"] / caps.setdefault(a["season"], F.load("public", "contracts", "s", a["season"] + ".json")["cap"])
        out.append((y, b.age.iloc[i], w[i, 0], pay, float(most_paid(b.exp.iloc[i])), i, c.get("team")))
    return pd.DataFrame(out, columns=["y", "age", "w", "pay", "most", "row", "team"])


def by_reference():
    """{Basketball-Reference's id: ours}, for everyone with a contract on file."""
    folder = os.path.join(F.ROOT, "public", "contracts", "p")
    return {c["br_id"]: int(c["id"]) for c in (F.load("public", "contracts", "p", f) for f in sorted(os.listdir(folder))) if c.get("br_id")}


def at_the_minimum(b, lev):
    """What a club could expect of a man it signed for the minimum: how far under the average at his position, points per 100, his forecast that summer was, and how
    far off that average could be (95 in 100). Everyone counts the same, whether he then played or not: those who did are the ones it worked out for."""
    ids, row = by_reference(), {k: i for i, k in enumerate(zip(b.id, b.y))}
    out = []
    for c in F.load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        i = row.get((ids.get(c["br_id"]), int(a["season"][:4]) - 1))
        if a["type"] == "minimum" and i is not None and not np.isnan(lev[i, 0]):
            out.append((int(a["season"][:4]), lev[i, 0]))
    y, v = np.array(out).T
    return {"deals": len(v), "from": F.season(int(y.min())), "to": F.season(int(y.max())), "under": [round(float(-v.mean()), 2), round(float(1.96 * v.std(ddof=1) / np.sqrt(len(v))), 2)]}


def titles(d, wins):
    """The price by titles (d.w) beside the price by wins (`wins`) on what players signed for, when nobody can be paid more than the most his
    years in the league allow. Nothing in either was learned from these deals, so every summer is one it had not seen."""
    off = lambda w: np.abs(np.minimum(w, d.most.values) - d.pay.values)  # noqa: E731
    d = d.assign(wins=wins.w.values, a=off(d.w.values), z=off(wins.w.values))
    out = {"from": F.season(SIGNED_FROM), "to": F.season(int(d.y.max()))}
    for name, x in (("all", d), ("over_6", d[d.wins >= 0.06]), ("over_12", d[d.wins >= 0.12]), ("at_the_maximum", d[d.pay >= d.most - 0.012]), ("under_the_maximum", d[d.pay < d.most - 0.012])):
        by = x.groupby("y")[["a", "z"]].mean()
        out[name] = {"deals": len(x), "miss": round(float(x.a.mean()), 4), "miss_by_wins": round(float(x.z.mean()), 4), "better_in": int((by.a < by.z).sum()), "summers": len(by)}
    out["bands"] = [[lo, hi, len(x)] + [round(float(v), 4) for v in (np.minimum(x.wins, x.most).mean(), np.minimum(x.w, x.most).mean(), x.pay.mean())]
                    for lo, hi in zip(BANDS, BANDS[1:]) for x in [d[(d.wins >= lo) & (d.wins < hi)]]]
    return out


def eats_minutes(d, lev, ms, net):
    """Do bad teams pay for minutes? (Adam, Dec 26, 2026: they "might pay guys a lot of money, even though they're not that good, just to eat minutes".) Men forecast within a point per 100
    of the average in 26 minutes or more, by how the team that signed them did the season before: [deals, first salary less what we said, give or take (95 in 100)], shares of the cap."""
    now = {"NJN": "BKN", "SEA": "OKC", "NOH": "NOP", "NOK": "NOP"}
    was = {(y, now.get(t, t)): v for (y, t), v in net.items()}
    x = d[(np.abs(lev[d.row, 0]) < 1) & (48 * ms[d.row, 0] >= 26)]
    team = np.array([was.get((y - 1, now.get(t, t)), np.nan) for y, t in zip(x.y, x.team)])
    e = (x.pay - np.minimum(x.w, x.most)).values
    return {k: [int(m.sum()), round(float(e[m].mean()), 4), round(float(1.96 * e[m].std(ddof=1) / np.sqrt(m.sum())), 4)] for k, m in (("bad", team < -3), ("middle", np.abs(team) <= 3), ("good", team > 3))}


def levels(b, plain, ms, credit, prices, floor):
    """Each number behind the price tried at other values, the rest as they are: {number: {value: {...}}}. price: what a title chance would then cost, the average summer's
    (`each`: every summer's, at the numbers in use: the league forecast then adds up to its pay, nobody counting for more than the most he can be paid); best: the price that lands closest
    to what players signed for; miss: how far off the first one is; by_size: how far above their pay it has them, in BANDS of what it says."""
    use = {"points": F.TP.market()["points"], "load": F.TP.market()["load"], "under": F.TP.UNDER, "titles": F.TP.TITLES}

    def one(x):
        F.TP.UNDER, F.TP.TITLES = x["under"], x["titles"]
        up, each = np.full((len(b), 1), np.nan), {}
        for y, p in prices.items():
            now = (b.y == y).values & ~np.isnan(plain[:, 0])
            up[now] = F.crowned(plain[now, :1], ms[now, :1], b.age[now], credit[now], {**p, "free": x["points"], "load": x["load"], "titles": 1.0, "spread": p["spread"][:1]}, -1.0)
            each[F.season(y + 1)] = round(float(F.TP.settle(up[now, 0], plain[now, 0].sum(), floor, most_paid(b.exp[now]))), 3)
        d, price = signed(b, up), float(np.mean(list(each.values())))
        say = lambda k: np.minimum(np.maximum(k * d.w, floor), d.most)  # noqa: E731
        tries = np.arange(0.6, 2, 0.02)
        size = [say(price)[(say(price) >= lo) & (say(price) < hi)].index for lo, hi in zip(BANDS, BANDS[1:])]
        return each, {"price": round(price, 3), "best": round(float(min(tries, key=lambda k: (say(k) - d.pay).abs().mean())), 2), "miss": round(float((say(price) - d.pay).abs().mean()), 5),
                      "by_size": [round(float((say(price) - d.pay)[i].mean()), 4) for i in size]}
    try:
        each = one(use)[0]
        return {"each": each, **{k: {str(v): one({**use, k: v})[1] for v in vs} for k, vs in LEVELS.items()}}
    finally:
        F.TP.UNDER, F.TP.TITLES = use["under"], use["titles"]


def held(q, level=0.0):
    """How good he turned out to be, in points per 100, held toward the average by 900 possessions, or toward `level`, what was forecast: a man who
    barely played says little either way. Neither is the ruler for whole contracts (luck_out is): toward the average every star looks worse than he was,
    and more so the steeper the price, and toward the forecast it looks better than it was. Both are kept beside it (span)."""
    did, n = (q.rate.values + q.bc.values) / 2, q.poss.values
    return np.where(n > 0, level + (np.nan_to_num(did) - level) * n / (n + 900), level)


def luck_out(worth, did, poss):
    """What a season was worth, fair on average: worth(did) less what luck adds. The price is steeper on the way up, so a season as good by luck as another
    is bad does not cancel out: a rating that is right but noisy comes out worth too much. Luck of one size up and down (LUCK, the less he played the
    more) shows by how much, and that comes off. One man's season can still be far out; the average of many is not."""
    s = np.minimum(np.sqrt(LUCK / np.maximum(poss, 1)), 4)
    did = np.nan_to_num(did)
    return np.where(poss > 0, 2 * worth(did) - (worth(did + s) + worth(did - s)) / 2, worth(0 * did))


def misses(b, w, ms, o, prices):
    """How far a forecast lands from what he does, in points a game, for each season ahead: two functions of the summer, which know only seasons played
    by then. The first summers borrow the first ones measured. One is the spread for a regular (F.THIN minutes a game or more), one number a season; the
    other what it is read from by minutes and age (F.spread). It is counted as the price counts it (TP.points_for): the rating that, in the minutes said, would have
    been worth what he did in the minutes he got. Minutes a bad player gains or loses change little, and until Dec 25, 2026 they counted as if he were average, which
    made his future look wide and his chance of turning out good worth money. The hot and cold shooting inside the season he is held to (LUCK) is
    taken out: every season behind the title odds already has its own."""
    e, by_luck = np.full_like(w, np.nan), np.zeros_like(w)
    credit = F.carried(b.f_usg, b.f_ts)
    for y, p in prices.items():
        now = (b.y == y).values
        for h in range(F.AHEAD):
            q = o[h][now]
            did = F.TP.above(held(q) * q.ms.values, 48 * q.ms.values, p["free"], p["load"] * q.usg.values)
            e[now, h] = np.where(q.known.values, F.TP.points_for(did, 48 * ms[now, h], p["free"], p["load"] * credit[now]) - F.points_in(w[now, h], ms[now, h], p), np.nan)
            by_luck[now, h] = LUCK * q.poss.values / (q.poss.values + 900) ** 2 * q.ms.values ** 2
    big = np.where(48 * ms < F.THIN, np.nan, e)

    def seen(y, h, v):
        return (b.y <= max(y - h - 1, int(b.y[~np.isnan(v[:, h])].min()) + 1)).values & ~np.isnan(v[:, h])

    def off(y):
        return [round(float(np.sqrt(np.var(big[k, h]) - by_luck[k, h].mean())), 3) for h in range(F.AHEAD) for k in [seen(y, h, big)]]

    def spread(y):
        return [[round(float(c), 4) for c in learn(F.spread_inputs(ms[k, h], b.age.values[k]).T, e[k, h] ** 2 - by_luck[k, h])] for h in range(F.AHEAD) for k in [seen(y, h, e)]]
    return off, spread


def deals(b, w, in_time=False):
    """Every negotiated deal that was not a maximum: his first salary, and the average, against the forecast made before it. `in_time`: only those
    signed before opening night."""
    ids = {}
    folder = os.path.join(F.ROOT, "public", "contracts", "p")
    for f in os.listdir(folder):
        c = F.load("public", "contracts", "p", f)
        if c.get("br_id"):
            ids[c["br_id"]] = int(c["id"])
    row = {k: i for i, k in enumerate(zip(b.id, b.y))}
    caps, out = {}, []
    for c in F.load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        y = int(a["season"][:4])
        i = row.get((ids.get(c["br_id"]), y - 1))
        if a["type"] != "negotiated" or c["max_deal"] or i is None or y < DEAL_FIRST or np.isnan(w[i, 0]) or in_time and late(c, y):
            continue
        ss = [s for s in c["seasons"] if s["type"] == "negotiated" and 0 < int(s["season"][:4]) - y + 1 <= F.AHEAD]
        pay = [s["pay"] / caps.setdefault(s["season"], F.load("public", "contracts", "s", s["season"] + ".json")["cap"]) for s in ss]
        at_ = [int(s["season"][:4]) - y for s in ss]
        if any(np.isnan(w[i, k]) for k in at_):
            continue
        out.append({"y": y, "first": pay[0], "w1": w[i, 0], "avg": float(np.mean(pay)), "w": float(np.mean([w[i, k] for k in at_]))})
    return pd.DataFrame(out)


def changed_teams(b, d, w, raw):
    """Players who signed for more than the minimum, at the same forecast and age: how much less those who went to a new team were
    worth a year over the next three seasons than those who stayed, as a share of the cap, with two standard errors. The same in the
    summers to 2018 and since."""
    ids, folder = {}, os.path.join(F.ROOT, "public", "contracts", "p")
    for f in os.listdir(folder):
        c = F.load("public", "contracts", "p", f)
        if c.get("br_id"):
            ids[c["br_id"]] = int(c["id"])
    team, row, out = dict(zip(zip(d.id, d.y), d.team)), {k: i for i, k in enumerate(zip(b.id, b.y))}, []
    for c in F.load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        who, y = ids.get(c["br_id"]), int(a["season"][:4])
        i, was, now = row.get((who, y - 1)), team.get((who, y - 1)), team.get((who, y))
        if a["type"] == "negotiated" and i is not None and was and now and not np.isnan(w[i, :3] + raw[i, :3]).any():
            out.append((who, y, was != now, w[i, :3].mean(), b.age.iloc[i], raw[i, :3].mean() - w[i, :3].mean()))
    t = pd.DataFrame(out, columns=["id", "y", "new", "w", "age", "e"]).drop_duplicates(["id", "y"])

    def gap(t):
        x = np.c_[t.new, np.ones(len(t)), t.w, t.age].astype(float)
        g = np.linalg.inv(x.T @ x)
        c = g @ x.T @ t.e.values
        s = pd.DataFrame(x * (t.e.values - x @ c)[:, None]).groupby(t.id.values).sum().values
        return {"new": int(t.new.sum()), "own": int((~t.new).sum()), "from": F.season(int(t.y.min())), "to": F.season(int(t.y.max())), "gap": round(float(c[0]), 4), "give_or_take": round(float(2 * np.sqrt((g @ s.T @ s @ g)[0, 0])), 4)}
    return {**gap(t), "halves": [gap(t[t.y <= 2018]), gap(t[t.y > 2018])]}


BUCKETS = (0, 0.015, 0.03, 0.05, 0.08, 0.12, 0.17, 0.24, 2)      # forecasts, as shares of the cap


def news(b, w):
    """How far what is said of a season moves before the summer it is decided in: {seasons of news: [[forecast, spread], ...]}.
    An option is picked up or turned down on what is known then, not on what is known now."""
    row = {k: i for i, k in enumerate(zip(b.id, b.y))}
    out = {}
    for h in range(1, F.AHEAD):
        then = np.array([row.get((i, y + h), -1) for i, y in zip(b.id, b.y)])
        ok = (then >= 0) & ~np.isnan(w[:, h]) & ~np.isnan(w[then, 0])
        x, y = w[ok, h], w[then[ok], 0]
        out[h] = []
        for lo, hi in zip(BUCKETS, BUCKETS[1:]):
            m = (x >= lo) & (x < hi)
            if m.sum() >= 40:
                out[h].append([round(float(np.median(x[m])), 4), round(float((y[m] - x[m]).std()), 4), int(m.sum())])
    return out


def span(b, w, real, now, middle=None):
    """Contracts with seasons still to come, priced the summer after each season played on them, against what those seasons went
    on to be worth (`real`): the forecast, next to saying he goes on being worth what he just was (`now`). Shares of the cap, pay taken off. A season lost to injury is
    left out by itself. Until Dec 25, 2026 it took the whole contract with it, and with it many of the worst ones.
    said, flat: how closely they go together, the usual size of a miss (squares) and the middle one. The forecast is an average over everything he may turn out to be, and
    an average is judged by squares. The middle miss is judged on the forecast's own middle (`middle`: the same without that allowance, as `now` is)."""
    ids = {}
    folder = os.path.join(F.ROOT, "public", "contracts", "p")
    for f in os.listdir(folder):
        c = F.load("public", "contracts", "p", f)
        if c.get("br_id"):
            ids[c["br_id"]] = int(c["id"])
    row, caps, out = {k: i for i, k in enumerate(zip(b.id, b.y))}, {}, []

    def share(q):
        return q["pay"] / caps.setdefault(q["season"], F.load("public", "contracts", "s", q["season"] + ".json")["cap"])
    for c in F.load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        ss = [q for q in c["seasons"] if q.get("pay")]
        for j, q in enumerate(ss[:-1]):
            t = int(q["season"][:4])
            i, was = row.get((ids.get(c["br_id"]), t)), row.get((ids.get(c["br_id"]), t - 1))
            later = [(int(z["season"][:4]) - t - 1, z) for z in ss[j + 1:]]
            if i is None or was is None or np.isnan(now[was, 0]) or any(h >= F.AHEAD or np.isnan(w[i, h]) for h, _ in later):
                continue
            later = [(h, z) for h, z in later if not np.isnan(real[i, h])]
            if not later:
                continue
            pay = sum(share(z) for _, z in later)
            out.append({"t": t, "n": len(later), "said": sum(w[i, h] for h, _ in later) - pay, "flat": len(later) * now[was, 0] - pay, "was": sum(real[i, h] for h, _ in later) - pay, "mid": sum((w if middle is None else middle)[i, h] for h, _ in later) - pay})
    d = pd.DataFrame(out)

    def score(x):
        r = {k: [round(float(np.corrcoef(x[k], x.was)[0, 1]), 3), round(rms(x[k] - x.was), 4), round(float((x[k] - x.was).abs().median()), 4)] for k in ("said", "flat")}
        return {"contracts": len(x), **r, "lean": round(float((x.said - x.was).mean()), 4)} | ({} if middle is None else {"middle": round(float((x.mid - x.was).abs().median()), 4)})
    ends = {}
    for k in ("said", "flat"):
        low = d.sort_values(k).groupby("t").head(10).was
        high = d.sort_values(k, ascending=False).groupby("t").head(10).was
        ends[k] = {"worst_10_below_zero": round(float((low < 0).mean()), 3), "worst_10": round(float(low.mean()), 4), "best_10_above_zero": round(float((high > 0).mean()), 3), "best_10": round(float(high.mean()), 4)}
    # the label at the top of the Value tab (savant-paid.js call), as it would have read then: how many got it, and how many of those went on to be worth less than their pay
    gap = d.said / d.n
    size = sum((gap.abs() + 1e-12 >= x).astype(int) for x in (0.02, 0.05, 0.1)) * np.sign(gap).astype(int)
    labels = {str(k): [int((size == k).sum()), round(float((d.was[size == k] < 0).mean()), 3)] for k in range(3, -4, -1)}
    return {"from": F.season(int(d.t.min())), "to": F.season(int(d.t.max())), "labels": labels, "all": score(d), "two_or_more": score(d[d.n >= 2]), "three_or_more": score(d[d.n >= 3]), "each_summer": ends}


def grew(b, base, w, raw):
    """Young starters (28 minutes or more, first four seasons, under 26): the forecast before growth, with it, and what they
    went on to be worth, season by season ahead."""
    young = (b.here0 == 1).values & (b.age < 26).values & (b.exp <= 4.5).values & ((b.f_mpg + b.mu_mpg) >= 28).values & (b.y >= GROWTH_FIRST - 1).values
    out = {}
    for name, m0 in (("young starters", young), ("usage of 24% or more", young & ((b.f_usg + b.mu_usg) >= 24).values)):
        rows = []
        for h in range(F.AHEAD):
            m = m0 & ~np.isnan(raw[:, h]) & ~np.isnan(w[:, h])
            rows.append([int(m.sum())] + [round(float(v[m, h].mean()), 4) for v in (base, w, raw)] + [round(rms(raw[m, h] - v[m, h]), 4) for v in (base, w)])
        out[name] = rows
    return out


def after_tear(b, q, lev, last):
    """How far under his forecast level a man plays the season after a torn ACL, Achilles or knee tendon: the average, possessions counting, held toward none
    as ten more like them would hold it. Each summer learns it from the ones before. (the number now, the levels with it, how it did)"""
    did, w = (q.rate.values + q.bc.values) / 2, q.poss.values / (q.poss.values + 900)
    who, out = (b.tear > 0).values & (b.y >= 2010).values & ~np.isnan(lev), lev.copy()

    def learn(before):
        m = who & q.known.values & (b.y.values + 1 < before)
        return min(float((w * (did - lev))[m].sum() / (w[m].sum() + 10)), 0.0)
    for t in range(2013, last + 3):
        now = who & (b.y.values + 1 == t)
        out[now] = lev[now] + learn(t)
    m = who & q.known.values & (b.y.values >= 2012) & (w > 0)
    miss = lambda v: round(float(np.sqrt(np.average((did - v)[m] ** 2, weights=w[m]))), 3)  # noqa: E731
    return round(learn(last + 2), 3), out, {"players": int(m.sum()), "lean_before": round(float(np.average((did - lev)[m], weights=w[m])), 3), "miss_before": miss(lev), "miss": miss(out)}


def under_way(b, o, model, folder):
    """A season part played: how many games of it say as much of his minutes a game from there as all of the last one (F.SO_FAR), after 14, 21, 28, 41 and
    55 games of every season since 2006-07. Then the minutes forecast made at each of those points against what he went on to play over the next
    three seasons, with his role of this season alone and moved toward it from last season's."""
    row, at_, seen = {(int(i), int(y)): n for n, (i, y) in enumerate(zip(b.id, b.y))}, (14, 21, 28, 41, 55), []
    for y in sorted(set(b.y[b.y >= 2006])):
        with gzip.open(os.path.join(folder, F.season(int(y)) + ".json.gz"), "rt", encoding="utf-8") as f:
            t = json.load(f)
        c = {k: i for i, k in enumerate(t["columns"])}
        g = pd.DataFrame([(int(r[c["player_id"]]), r[c["team"]], str(r[c["date"]])[:10], r[c["min"]]) for r in t["rows"] if (r[c["min"]] or 0) > 0], columns=["id", "team", "date", "min"])
        dates = {k: sorted(set(v)) for k, v in g.groupby("team").date}
        everyone = g.groupby("id").agg(n=("min", "size"), m=("min", "sum"))
        for n in at_:
            if min(map(len, dates.values())) < n + 10:
                continue
            cut = sorted(v[n - 1] for v in dates.values())[len(dates) // 2]
            p = g[g.date <= cut].groupby("id").agg(n=("min", "size"), m=("min", "sum"), team=("team", "last"))
            for i, q, m, team in p.itertuples():
                if (i, y) in row:
                    k, done, all_ = row[i, y], bisect.bisect_right(dates[team], cut), len(dates[team])
                    left = everyone.n[i] - q
                    seen.append((k, n, min(q / done, 1), m / q, done / all_, min(left / (all_ - done), 1), (everyone.m[i] - m) / left if left else np.nan))
    z = pd.DataFrame(seen, columns=["k", "n", "now", "mpg", "part", "rest", "rest_mpg"])
    q = b.loc[z.k].reset_index(drop=True)
    m = (z.rest_mpg.notna() & (q.mp1 > 0)).values
    games, w = (z.now * z.part * 82).values[m], (z.rest * (1 - z.part)).values[m]
    pull = min(range(31), key=lambda k: (w * (z.rest_mpg.values[m] - q.mp1.values[m] - games / (games + k) * (z.mpg.values - q.mp1.values)[m]) ** 2).sum())
    out = {"best": pull, "used": F.SO_FAR, "miss": {}}
    # the reasons he missed games, spread over the season in proportion to the games missed by then
    part, share = z.part.values, np.clip((1 - z.now) * z.part / np.maximum(1 - q.gs0, 0.02), 0, 1).values
    lag = [pd.DataFrame({k: q[f"{k}{j}"] for k in ("ms", "gs", "mp", "here") + F.PILES}) for j in range(3)]
    lag[0] = lag[0].assign(gs=z.now, mp=z.mpg, ms=z.now * z.mpg / 48, **{k: lag[0][k] * share / part for k in F.PILES})
    r = F.roles(lag, q.y.values)
    prior = (q.exp > 1).values & (r[1]["in"] > 0)
    seen = {"role": 82 * part * r[0]["could"], "can": 82 * part * z.now.values}
    now = {"role0": r[0]["role"], "can0": z.mpg.values}
    used = {c: np.where(prior, before + seen[c[:-1]] / (seen[c[:-1]] + F.SO_FAR) * (now[c] - before), now[c]) for c, before in (("role0", r[1]["role"]), ("can0", r[1]["mp"]))}
    regular = np.maximum(np.maximum(q.mp0, q.mp1), q.mp2).values >= 26
    groups = {"everyone": np.ones(len(z), bool), "regulars": regular, "lost_last_season_playing_now": regular & (q.gs1 < 0.5).values & (q.gs2 >= 0.5).values & (z.now >= 0.75).values,
              "rookies": (q.exp <= 1).values & (z.now >= 0.75).values & (z.mpg >= 20).values, "healthy_both": regular & (q.gs1 >= 0.8).values & (z.now >= 0.8).values}
    for name, who in groups.items():
        out["miss"][name] = {"players": int(who.sum())}
        for way, cols in (("this_season_alone", now), ("used", used)):
            e_ = []
            for h in range(3):
                level = np.nan_to_num(F.line(F.level_inputs(q, h + 1), model["ahead"][h]["level"]))
                e = 48 * (o[h].ms.values[z.k] - np.clip(F.minutes_of(q.assign(**cols), level, model["ahead"][h]["minutes"]), 0, model["ahead"][h]["most"]))[who & o[h].known.values[z.k]]
                e_.append([round(float(e.mean()), 2), round(rms(e), 2)])
            out["miss"][name][way] = e_
    return out


def games(b, d, last):
    """How much of who plays how many games can be told ahead, one to five seasons out: men who play 20 minutes a game and are still in the
    league, each season guessed from the ones before it. normal: age, minutes a game and draft slot alone. own: with his games and injuries of the last
    three seasons beside them. repeat: with the repeat-injury mark instead. Share of the differences explained, and the usual miss in games."""
    gs = d.assign(g=d.gp / d.G).set_index(["id", "y"])[["g"]]
    age = b.age.values.astype(float)
    base = np.c_[age, np.maximum(age - 30, 0), b.can0, F.slot(b)]
    own = np.c_[base, b[[f"{k}{j}" for k in ("gs",) + F.PILES for j in range(3)] + ["torn"]].values]
    out = {}
    for h in range(1, F.AHEAD + 1):
        y = F.at(gs, b.id, b.y + h).g.fillna(0).values
        row = {}
        for name, x in (("normal", base), ("own", own), ("repeat", np.c_[base, b.rep])):
            use = ((b.can0 >= 20) & (b.y >= WHY - 2) & (b.y + h <= last)).values & (y > 0) & ~np.isnan(x.astype(float)).any(1)
            said, was = [], []
            for t in range(WHY + 4, last + 1):
                learn, now = use & (b.y + h < t).values, use & (b.y + h == t).values
                if learn.sum() >= 300 and now.sum():
                    m = ridge(pd.DataFrame(x, columns=[f"x{i}" for i in range(x.shape[1])]), y, learn)
                    said += list(m["at"] + x[now].astype(float) @ np.array(list(m["by"].values())))
                    was += list(y[now])
            said, was = np.array(said), np.array(was)
            row[name] = {"explained": round(float(1 - np.mean((was - said) ** 2) / was.var()), 3), "miss_games": round(82 * float(np.abs(was - said).mean()), 1)}
        out[h] = {"players": len(was), "played": round(82 * float(was.mean())), **row}
    # what the repeat-injury mark says: games in the next three seasons, out of the league counted as none
    reg, out["repeat_games"] = ((b.can0 >= 20) & (b.y >= WHY)).values, []
    for h in (1, 2, 3):
        y = F.at(gs, b.id, b.y + h).g.fillna(0).values
        k = reg & (b.y + h <= last).values
        out["repeat_games"].append([int((k & (b.rep == 1)).sum()), round(82 * float(y[k & (b.rep == 1)].mean())), round(82 * float(y[k & (b.rep == 0)].mean()))])
    return out


def lost_a_season(b, o, lev, ms, w, raw):
    """Good young regulars who lost most of a season (F.lost_one), each season ahead: how many, how many minutes a team game they
    played beyond the forecast with its standard error, and how much more they were worth than it said, as a share of the cap.
    A lift for them (one number, learned as each summer would have) took away half the lean and left the misses as big, so there
    is none: the card says what became of players like him instead."""
    who, out = F.lost_one(b, np.nan_to_num(lev[:, 0])) & (b.y >= GROWTH_FIRST - 1).values, []
    for h in range(F.AHEAD):
        m = who & ~np.isnan(raw[:, h]) & ~np.isnan(w[:, h])
        e = 48 * (o[h].ms.values - ms[:, h])[m]
        if m.sum() < 40:                                    # too few to say anything of
            break
        out.append([int(m.sum()), round(float(e.mean()), 1), round(float(e.std(ddof=1) / np.sqrt(m.sum())), 1), round(float((raw - w)[m, h].mean()), 4)])
    return out


def if_healthy(b, d, o, lev, ms, ms_well):
    """Injuries off, against men it can be checked on: regulars (24 minutes a game or more in one of three seasons) who lost a third of one of their
    last two hurt and then played 60% of the games or more. For each of the next three seasons: [players, minutes a game over the usual forecast,
    over the one with injuries off, the average miss of each, points per 100 over how good he was said to be]. And `all`, the healthy or not:
    [players, minutes over the usual forecast]."""
    gs = d.assign(g=d.gp / d.G).set_index(["id", "y"])[["g"]]
    who = ((b.hurt0 >= 1 / 3) | (b.hurt1 >= 1 / 3)).values & (b[["can0", "can1", "can2"]].max(axis=1) >= 24).values & (b.y >= F.LOGGED).values
    out = {"back": {}, "all": {}}
    for h in range(3):
        q = o[h]
        k = who & q.known.values & ~np.isnan(ms[:, h])
        out["all"][h + 1] = [int(k.sum()), round(48 * float((q.ms.values - ms[:, h])[k].mean()), 2)]
        k &= F.at(gs, b.id, b.y + h + 1).g.fillna(0).values >= 0.6
        e, z, more = 48 * (q.ms.values - ms[:, h])[k], 48 * (q.ms.values - ms_well[:, h])[k], ((q.rate + q.bc) / 2 - lev[:, h])[k]
        out["back"][h + 1] = [int(k.sum())] + [round(float(v), 2) for v in (e.mean(), z.mean(), np.abs(e).mean(), np.abs(z).mean(), np.average(more, weights=q.poss[k]))]
    return out


def after_injury(b, o, ms):
    """Is the forecast fair after each kind of long absence? Minutes a team game he went on to play, less those forecast, for
    men who play 18 or more when they can: {kind: {"all"/"since_2017": {seasons ahead: [players, mean, standard error]}}}."""
    seasons = F.load("pipeline", "basketball", "contract_value", "injuries.json")["seasons"]
    had = [{q[0] for q in (seasons.get(str(y), {}).get(str(i)) or [0] * 4 + [[]])[4:5] for q in q} for i, y in zip(b.id, b.y)]
    regular = (b.f_mpg + b.mu_mpg >= 18).values & (b.y >= 2011).values
    out = {}
    for k in sorted(set().union(*had)):
        m0 = np.array([k in h for h in had]) & regular
        for name, since in (("all", 2011), ("since_2017", 2017)):
            for h in (1, 2, 3):
                m = m0 & (b.y >= since).values & o[h - 1].known.values & ~np.isnan(ms[:, h - 1])
                if m.sum() >= 15:
                    e = 48 * (o[h - 1].ms.values[m] - ms[m, h - 1])
                    out.setdefault(F.WORDS[k], {}).setdefault(name, {})[h] = [int(m.sum()), round(float(e.mean()), 1), round(float(e.std() / np.sqrt(m.sum())), 1)]
    return out


def recovery(b, d, last):
    """{kind: {"all" or an age: [[players, minutes against men like them, share still playing, the same for men like them], ...]}},
    a row for each of the three seasons after the one he was hurt in. Players: 15 minutes a game or more the season before.
    Like him: nearest in age (3 years), minutes a team game (6), minutes a game (6) and settled BPM (1.5), and no long absence
    in the season he was hurt in."""
    seasons = F.load("pipeline", "basketball", "contract_value", "injuries.json")["seasons"]
    long = lambda i, y: {k for k, _ in ((seasons.get(str(y), {}).get(str(i)) or [0] * 4) + [[]])[4]}  # noqa: E731
    next_ = [long(i, y + 1) for i, y in zip(b.id, b.y)]
    x = np.c_[b.age / 3, b.ms0 * 48 / 6, b.mp0 / 6, b.f_bp / 1.5]
    here = (b.here0 == 1).values & (b.y >= 2009).values
    ms = d.assign(ms=d["min"] / (48 * d.G)).set_index(["id", "y"]).ms
    ms = [F.at(ms, b.id, b.y + 1 + h).fillna(0).values for h in (1, 2, 3)]
    ids, years, age = b.id.values, b.y.values, b.age.values + 1
    out = {}
    for kinds in TOGETHER:
        hurt = [n for n in np.flatnonzero(here & (b.mp0 >= 15).values) if next_[n] & set(kinds) and not long(ids[n], years[n]) & set(kinds)]
        table = {}
        for h in (1, 2, 3):
            known = years + 1 + h <= last
            well = np.flatnonzero(here & known & np.array([not k for k in next_]))
            rows = []
            for n in hurt:
                if known[n]:
                    like = well[ids[well] != ids[n]]
                    like = like[np.argsort(((x[like] - x[n]) ** 2).sum(1), kind="stable")[:LIKE]]
                    rows.append((age[n], ms[h - 1][n], ms[h - 1][like].mean(), (ms[h - 1][like] > 0).mean()))
            rows = np.array(rows).reshape(-1, 4)
            for name, lo, hi in (("all", 0, 99),) + AGES:
                r = rows[(rows[:, 0] >= lo) & (rows[:, 0] < hi)]
                if len(r) >= FEWEST and len(table.get(name, [])) == h - 1:
                    table.setdefault(name, []).append([len(r), round(float(r[:, 1].sum() / r[:, 2].sum() - 1), 3), round(float((r[:, 1] > 0).mean()), 3), round(float(r[:, 3].mean()), 3)])
        for k in kinds:
            out[F.WORDS[k]] = {name: t for name, t in table.items() if len(t) == 3}
    return out


def slot_or_record(b, o):
    """How long draft slot says something his NBA record doesn't: share of the differences in what drafted players were worth
    over the next three seasons (minutes x points above 2 below average) that is explained by slot and age alone, by his
    record alone, and by both, after each number of seasons. Each fifth of the players is guessed from the other four."""
    y, known = 0, np.ones(len(b), bool)
    for q in o[:3]:
        did = (q.rate.values + q.bc.values) / 2 * q.poss.values / (q.poss.values + 900)
        y, known = y + q.ms.values * (did + 2), known & q.known.values
    base = known & (b.pick > 0).values & (b.age < 32).values & (b.y >= 2000).values
    b = b[[k for k in b.columns if not k.startswith(F.ALL)]]
    level = F.level_inputs(b).drop(columns="pick")
    record = pd.concat([level, F.minutes_inputs(b, F.line(level, ridge(level, o[0].rate.values, base))).drop(columns="pick").add_prefix("m_")], axis=1)
    slot = pd.DataFrame({"lp": b.lp, "lp2": b.lp ** 2, "age": b.age})
    out = {}
    for e in range(1, 9):
        m = base & (b.exp.round() == e).values
        r = []
        for x in (slot, record, pd.concat([record, slot[["lp", "lp2"]]], axis=1)):
            p = np.full(len(b), np.nan)
            for k in range(5):
                now = m & (b.id.values % 5 == k)
                p[now] = F.line(x[now], ridge(x, y, m & ~now))
            r.append(round(float(1 - np.mean((y[m] - p[m]) ** 2) / np.var(y[m])), 3))
        out[e] = [int(m.sum())] + r
    return out


def main(folder):
    last = int(F.load("public", "contract-value", "model.json")["last_finished"][:4])
    floor = F.load("public", "contract-value", "model.json")["floor"]
    d = F.cards(until=F.season(last))
    b, holds = F.whole_record(d, F.settled(d), until=F.season(last))
    net, mins = teams(folder, last)
    o = outcomes(b, d, last)
    price = F.PT.by_season()
    n = len(b)
    model = {"note": "Built by pipeline/basketball/contract_value/forecast_fit.py; do not edit by hand.", "last_finished": F.season(last), "every": holds, "ahead": []}
    lev, ms, lev30, ms30, ms_well, well30, lev_few, ms_few, straight = (np.full((n, F.AHEAD), np.nan) for _ in range(9))
    b30, well = F.at_thirty(b), F.whole_record(d, F.settled(d, unhurt=True), holds, F.season(last))[0]
    tests = {"team": {}, "minutes": {}, "every": {"stats": len(holds)}, "top": {}}
    for h in range(1, F.AHEAD + 1):
        q = o[h - 1]
        L = Level(b, q, h, net, mins)
        z30 = np.c_[(F.level_inputs(b30, h).values.astype(float) - L.mean) / L.sd, np.zeros((n, 2))]
        team, team_few = np.full(len(L.net), np.nan), np.full(len(L.net), np.nan)
        for t in range(TEST, last + 1 + h):                 # past the last season: its own model, for the seasons not played yet
            c, few = L.fit(min(t, last + 1), without=True)
            now = L.year == t
            lev_few[now, h - 1], team_few[L.ty == t] = L.z[now] @ few, L.a[L.ty == t] @ few
            lev[now, h - 1], lev30[now, h - 1] = L.z[now] @ c, z30[now] @ c
            team[L.ty == t] = L.a[L.ty == t] @ c
        ok = ~np.isnan(team)
        x, y = team[ok], L.net[ok]
        rest = lambda v: v - np.polyval(np.polyfit(L.before[ok], v, 1), L.before[ok])  # noqa: E731
        tests["team"][h] = {"teams": int(ok.sum()), "r": round(float(np.corrcoef(x, y)[0, 1]), 3), "miss": round(rms(y - x), 3), "r_beyond_last_rating": round(float(np.corrcoef(rest(x), rest(y))[0, 1]), 3)}
        lv = np.nan_to_num(lev[:, h - 1])
        # minutes are learned on levels as they would have been forecast; the first years use the full fit
        early = L.year < TEST
        full = L.fit(last + 1)
        lv[early] = L.z[early] @ full
        u, lv_few = F.minutes_inputs(b, lv), np.where(early, L.z @ L.fit(last + 1, without=True)[1], np.nan_to_num(lev_few[:, h - 1]))
        u_few = F.minutes_inputs(b, lv_few)[[k for k in u if not k.startswith(F.ALL)]]
        b_few = b[[k for k in b.columns if not k.startswith(F.ALL)]]
        for t in range(TEST, last + 1 + h):
            use = recent(b, (L.year < min(t, last + 1)) & q.known.values)
            now = L.year == t
            m_, most = minutes_line(u, q.ms.values, use), q.ms.values[use].max()
            for who, level, out in ((b, lv, ms), (b30, lev30[:, h - 1], ms30)):
                out[now, h - 1] = np.clip(F.minutes_of(who[now], level[now], m_), 0, most)
                out[now, h - 1] = F.no_later_rise(who[now], out[now, h - 1], out[now, h - 2] if h > 1 else None)
            ms_few[now, h - 1] = F.no_later_rise(b[now], np.clip(F.minutes_of(b_few[now], lv_few[now], minutes_line(u_few, q.ms.values, use)), 0, most), ms_few[now, h - 2] if h > 1 else None)
            straight[now, h - 1] = np.clip(F.minutes_of(b[now], lv[now], {**m_, "top": [1.0, 1.0]}), 0, most)
            if now.any():
                for who, level, usual, out in ((well, lv, ms, ms_well), (F.at_thirty(well), lev30[:, h - 1], ms30, well30)):
                    off_ = np.maximum(usual[now, h - 1], np.clip(F.minutes_of(who[now], level[now], m_), 0, most))
                    out[now, h - 1] = F.no_later_rise(who[now], off_, out[now, h - 2] if h > 1 else None)
        use = recent(b, q.known.values)
        model["ahead"].append({"level": L.plain(full), "minutes": minutes_line(u, q.ms.values, use), "most": round(float(q.ms.values[use].max()), 4)})
        # with the stats on file and without them: teams, players' own ratings, minutes; and the most minutes anyone plays, with the bend and without
        tests["every"][h] = {"teams": closer_by(L.net - team_few, L.net - team, L.ty, ok)}
        did, played = (q.rate.values + q.bc.values) / 2, (L.year >= TEST) & q.known.values
        tests["every"][h]["ratings"] = closer_by(lev_few[:, h - 1] - did, lev[:, h - 1] - did, L.year, played & (q.poss.values >= 1000))
        tests["every"][h]["minutes"] = closer_by(ms_few[:, h - 1] - q.ms.values, ms[:, h - 1] - q.ms.values, L.year, played, 48)
        high = played & (straight[:, h - 1] > TOP)
        tests["top"][h] = closer_by(straight[:, h - 1] - q.ms.values, ms[:, h - 1] - q.ms.values, L.year, high, 48)
        tests["top"][h] |= {k: round(48 * float((v[high, h - 1] - q.ms.values[high]).mean()), 2) for k, v in (("high_without", straight), ("high", ms))}
        if h == 1:                                          # not all the way back, the season after a tear
            before = lev[:, 0].copy()
            model["ahead"][0]["tear"], lev[:, 0], tests["tear"] = after_tear(b, q, lev[:, 0], last)
            lev30[:, 0] += lev[:, 0] - before
    # yardsticks for the team test: the same regression with one input
    for name, col in (("bpm_alone", "bp"), ("savant_value_alone", "rt")):
        L = Level(b, o[0], 1, net, mins)
        k = L.names.index(col)
        z = np.zeros_like(L.z)
        z[:, k] = L.z[:, k]
        a = np.zeros_like(L.a)
        a[:, [k, -2, -1]] = L.a[:, [k, -2, -1]]
        L.z, L.a = z, a
        p = np.concatenate([L.a[L.ty == t] @ L.fit(t) for t in range(TEST, last + 1)])
        y = np.concatenate([L.net[L.ty == t] for t in range(TEST, last + 1)])
        tests["team"][name] = {"r": round(float(np.corrcoef(p, y)[0, 1]), 3), "miss": round(rms(y - p), 3)}
    model["price"] = F.pricing(d, model)
    # the money, as it would have been said the summer before
    w, w30 = (np.full((n, F.AHEAD), np.nan) for _ in range(2))
    raw = np.full((n, F.AHEAD), np.nan)
    prices, curve = {}, F.TP.odds()
    for t in range(DEAL_FIRST, last + 2):
        now = (b.y == t - 1).values
        s = F.season(min(t, last))
        point = price[s][1]["price"]
        a = (F.pays(s) - point * F.FULL * np.nansum(ms[now, 0] * lev[now, 0])) / np.nansum(ms[now, 0])
        prices[t - 1] = {"a": a, "point": point, **{k: model["price"][k] for k in ("free", "load", "titles")}}
        w[now] = F.worth(lev[now], ms[now], {"a": a, "point": point}, floor)
        w30[now] = F.worth(lev30[now], ms30[now], {"a": a, "point": point}, floor)
        for h in range(F.AHEAD):
            q = o[h]
            k = now & q.known.values
            did = (q.rate.values + q.bc.values) / 2
            raw[k, h] = q.ms.values[k] * (a + point * F.FULL * did[k])
    # growth, each season's as it would have been learned by then
    model["growth"], base = [list(map(float, c)) for c in growth(b, w, raw, last)[0]], w
    young = w = growth(b, base, raw, last)[1]
    model["aging"], w = aging(b, base, w30, raw, last)
    model["aging"], w = [list(map(float, c)) for c in model["aging"]], young + w - base      # nobody is both under 27 and past 30
    tests["growth"] = grew(b, base, w, raw)
    lines = w
    forest, w, alone = second_opinion(b, lines, raw, last)
    tests["trees"] = closer(b, lines, w, alone, raw)
    tests["aging"] = closer(b, young, w, lines, raw)      # against the lines with neither: of aging alone, then of both
    # what the best keep of their minutes past 30, for the title step and everything said of minutes
    model["aging_minutes"], share = aging_minutes(b, ms, ms30, o, last)
    model["aging_minutes"], lines_ms = [list(map(float, c)) for c in model["aging_minutes"]], ms
    ms, ms_well = F.stays_on(b, ms, ms30, share), F.stays_on(b, ms_well, well30, share)
    for h, q in enumerate(o):
        m = (b.y + h + 1 >= TEST).values & q.known.values
        star = m & (b.age > F.AGED).values & (base[:, 0] >= 0.12) & (b.y + 1 >= GROWTH_FIRST).values
        miss = lambda v, m, h=h, q=q: round(48 * rms(v[m, h] - q.ms.values[m]), 2)  # noqa: E731
        tests["minutes"][h + 1] = {"players": int(m.sum()), "miss": miss(ms, m), "same_as_last_year": round(48 * rms(b.role0.values[m] - q.ms.values[m]), 2),
                                   "stars_past_30": {"players": int(star.sum()), "miss": miss(ms, star), "miss_of_the_lines": miss(lines_ms, star), "under": round(48 * float((q.ms.values - ms[:, h])[star].mean()), 2), "under_by_the_lines": round(48 * float((q.ms.values - lines_ms[:, h])[star].mean()), 2)}}
    # from wins to titles, at the one price a contender's payroll sets (point.json, contender.py). Beside it, for comparison, the price that summer's own league would set: forecast then, worth its pay in all, nobody
    # counting for more than the most he can be paid (what the best are worth beyond that is money their teams have for everyone else)
    plain, w = w, w.copy()
    real, got, raw, short, middle = (np.full((n, F.AHEAD), np.nan) for _ in range(5))
    off, spread = misses(b, plain, ms, o, prices)
    credit = F.carried(b.f_usg, b.f_ts)
    for y, p in prices.items():
        now = (b.y == y).values
        seen = now & ~np.isnan(plain[:, 0])
        p["off"], p["spread"] = off(y), spread(y)
        w[now] = F.crowned(plain[now], ms[now], b.age[now], credit[now], p, floor, curve)
        middle[now] = F.crowned(plain[now], ms[now], b.age[now], credit[now], {**p, "spread": [[0.0] * 4] * F.AHEAD}, floor, curve)      # the middle of what he may turn out to be, where w is the average
        for h in range(F.AHEAD):                            # what they went on to do: with luck out on average (raw), held toward what was forecast (real) or the average (short), and with the games they missed out
            q, k = o[h], now & o[h].known.values
            did, he, up = (q.rate.values + q.bc.values) / 2, 48 * q.ms.values, lambda x: F.TP.rise(x * he / 48, he, p["free"], curve, 0.0, p["load"] * q.usg.values)  # noqa: B023
            worth = lambda x: np.maximum(p["titles"] * up(x), floor)  # noqa: B023, E731      no season counts for less than the minimum, here as on the card
            was = up(held(q, lev[:, h]))
            raw[k, h], real[k, h], short[k, h] = luck_out(worth, did, q.poss.values)[k], worth(held(q, lev[:, h]))[k], worth(held(q))[k]
            here = was * np.divide(q.played.values, q.ms.values, out=np.zeros(n), where=q.ms.values > 0)
            if h == 0 and y < last:
                paid = F.pays(F.season(y + 1)) / np.nansum(here[now])
            k = now & (b.y + h + 1 <= last).values
            got[k, h] = np.maximum(paid * here[k], floor) if k.any() else np.nan
    crowned_only, moved = w, turned(w, raw, b.y.values, prices, floor, b.age.values)
    model["turned"], w, knew = moved
    tests["turned"] = closer(b, crowned_only, w, crowned_only, np.where(knew, raw, np.nan)) | {"contracts_without": span(b, crowned_only, raw, real)["all"]}
    model["price"] |= {k: prices[last - 1][k] for k in ("titles", "off", "spread")}
    tests["titles"] = titles(signed(b, w), signed(b, plain)) | {"levels": levels(b, plain, ms, credit, prices, floor)}
    tests["titles"]["eats_minutes"] = eats_minutes(signed(b, w), lev, ms, net)
    tests["titles"]["before_opening_night"] = {k: v for k, v in titles(signed(b, w, True), signed(b, plain, True)).items() if isinstance(v, dict)}
    tests["titles"]["wins"] = star_wins.study(b, lev)
    tests["titles"]["missed"] = star_wins.missed(b, lev)
    tests["titles"]["minimum"] = at_the_minimum(b, lev)
    # a new team against his own: the card says it only while it holds, by more than chance, over all of them and in both halves
    tests["moves"] = changed_teams(b, d, w, raw)
    model["moves"] = tests["moves"] if all(v["gap"] + v["give_or_take"] < 0 for v in (tests["moves"], *tests["moves"]["halves"])) else None
    no_max = deals(b, plain)                                  # no maximum among these, so a price that is steeper for stars can only look too high on them
    t = deals(b, w)
    e1, e = np.abs(t.w1 - t["first"]), np.abs(t.w - t.avg)
    top = t.w1 >= 0.12
    tests["deals"] = {"deals": len(t), "from": F.season(DEAL_FIRST), "first_season": {"r": round(float(np.corrcoef(t.w1, t["first"])[0, 1]), 3), "median_miss": round(float(e1.median()), 4), "within_2_5": round(float((e1 <= 0.025).mean()), 3), "lean": round(float((t.w1 - t["first"]).mean()), 4),
                                       "average_miss": round(float(e1.mean()), 4), "average_miss_by_wins": round(float(np.abs(no_max.w1 - no_max["first"]).mean()), 4), "lean_by_wins": round(float((no_max.w1 - no_max["first"]).mean()), 4),
                                       "r_by_wins": round(float(np.corrcoef(no_max.w1, no_max["first"])[0, 1]), 3)},
                      "whole_deal": {"r": round(float(np.corrcoef(t.w, t.avg)[0, 1]), 3), "median_miss": round(float(e.median()), 4), "within_2_5": round(float((e <= 0.025).mean()), 3)},
                      "over_12": {"deals": int(top.sum()), "lean": round(float((t.w1 - t["first"])[top].mean()), 4), "lean_by_wins": round(float((no_max.w1 - no_max["first"])[top].mean()), 4)}}
    x, y = deals(b, w, True), deals(b, plain, True)
    tests["deals"]["before_opening_night"] = {"deals": len(x), "r": round(float(np.corrcoef(x.w1, x["first"])[0, 1]), 3), "average_miss": round(float(np.abs(x.w1 - x["first"]).mean()), 4), "lean": round(float((x.w1 - x["first"]).mean()), 4), "lean_by_wins": round(float((y.w1 - y["first"]).mean()), 4)}
    # the range: 1 in 10 below, 1 in 10 above, by what was forecast and how many seasons, together (range) and that season alone (each)
    def ends(x, y):
        rows_ = []
        for lo, hi in zip(BUCKETS, BUCKETS[1:]):
            m = (x >= lo) & (x < hi)
            if m.sum() >= 40:
                rows_.append([round(float(v), 4) for v in (np.median(x[m]), np.quantile(y[m], 0.1), np.quantile(y[m], 0.9))] + [int(m.sum()), round(float(np.median(np.abs(y[m] - x[m]))), 4)])
        for i in range(1, len(rows_)):                       # a better forecast never has a lower end that is lower
            rows_[i][1], rows_[i][2] = max(rows_[i][1], rows_[i - 1][1]), max(rows_[i][2], rows_[i - 1][2])
        return rows_
    model["range"], model["each"] = {}, {}
    for k in range(1, F.AHEAD + 1):
        ok = ~np.isnan(w[:, k - 1]) & ~np.isnan(real[:, k - 1])
        model["each"][k] = ends(w[ok, k - 1], real[ok, k - 1])
        ok = ~np.isnan(w[:, :k]).any(1) & ~np.isnan(real[:, :k]).any(1)
        x, y = w[ok, :k].mean(1), real[ok, :k].mean(1)
        model["range"][k] = ends(x, y)
        tests.setdefault("turned_out", {})[k] = {"players": int(ok.sum()), "forecast": round(float(x.mean()), 4), "was": round(float(y.mean()), 4), "r": round(float(np.corrcoef(x, y)[0, 1]), 3)}
    model["news"] = news(b, w)
    model["lost"] = lost_a_season(b, o, lev, ms, w, raw)
    tests["span"] = span(b, w, raw, real, middle)
    for k_, v_ in (("held_to_forecast", real), ("held_to_average", short)):
        tests["span"][k_] = {k: v for k, v in span(b, w, v_, real, middle).items() if k in ("all", "two_or_more", "three_or_more")}
    tests["span"]["missed_games_in"] = span(b, w, got, real)["all"]      # against what they delivered, games lost and all
    # does it lean for one kind of player? What was forecast and what he turned out to be worth, season by season ahead
    tests["groups"] = {}
    for name, who in (("under 24", b.age < 24), ("24 to 27", (b.age >= 24) & (b.age < 28)), ("28 to 31", (b.age >= 28) & (b.age < 32)), ("32 and up", b.age >= 32)):
        for size, much in (("everyone", 0.0), ("forecast at 15% of the cap or more", 0.15)):
            t_ = {}
            for h in range(F.AHEAD):
                m = who.values & (w[:, 0] >= much) & ~np.isnan(real[:, h]) & ~np.isnan(w[:, h])
                if m.sum() >= 25:
                    t_[h + 1] = [round(float(w[m, h].mean()), 4), round(float(raw[m, h].mean()), 4), int(m.sum())]
            tests["groups"][f"{name}, {size}"] = t_
    tests["games"] = games(b, d, last)
    model["tested"] = {"games": [tests["games"][1]["players"], tests["games"][1]["own"]["explained"], *tests["games"]["repeat_games"][0]], "teams": tests["team"][1], "bpm": tests["team"]["bpm_alone"], "savant": tests["team"]["savant_value_alone"], "minutes": [tests["minutes"][1]["miss"], tests["minutes"][1]["same_as_last_year"]],
                       "deals": [tests["deals"]["deals"], tests["deals"]["first_season"]["median_miss"], tests["deals"]["first_season"]["within_2_5"]], "stars": tests["deals"]["over_12"]["lean"], "from": F.season(TEST), "to": F.season(last),
                       "titles": {k: tests["titles"][k] for k in ("from", "to", "all", "over_6", "at_the_maximum")} | {"games": sum(v["games"] for v in tests["titles"]["wins"].values())},
                       "young": [tests["growth"]["young starters"][2][0], *tests["growth"]["usage of 24% or more"][3][:4]],
                       "trees": tests["trees"],
                       # how many stats; then for teams, ratings and minutes, how many of the seasons ahead came closer with them, and of how many
                       "every": [tests["every"]["stats"]] + [sum(tests["every"][h][k][x] for h in range(1, F.AHEAD + 1)) for k in ("teams", "ratings", "minutes") for x in ("closer_in", "seasons")],
                       "aging": tests["aging"],
                       "span": {k: tests["span"][k] for k in ("from", "to", "labels", "all", "each_summer")}}
    tests["look"] = look(d, last)
    tests["trust"], tests["short_or_long"] = trust(d, last), short_or_long(b, d, o, lev)
    model["tested"]["short"] = tests["short_or_long"][0]
    tests["rapm_none"] = rapm_none(b)
    tests["rapm_hold"] = rapm_hold(last)
    tests["after_injury"] = after_injury(b, o, ms)
    tests["if_healthy"] = if_healthy(b, d, o, lev, ms, ms_well)
    model["well"] = {"from": F.season(F.LOGGED)} | {k: list(v.values()) for k, v in tests["if_healthy"].items()}
    # the kinds he comes back from further off the forecast than luck, or by four minutes or more: [players, minutes, seasons ahead] for the season
    # it is most off. Said on the card, and not in the price: injuries are not forecast for anyone. Tested Dec 24 2026: a line for a torn Achilles
    # missed those men by more, one for a sore knee by about 7% less, two and three seasons out
    model["leans"] = {k: [*max(([n_, e, h] for h, (n_, e, _) in v["all"].items()), key=lambda q: abs(q[1]))] for k, v in tests["after_injury"].items()
                      if any(abs(e) >= 3 * se for q in v.values() for _, e, se in q.values()) or any(abs(e) >= 4 for _, e, _ in v["all"].values())}
    tests["under_way"] = under_way(b, o, model, folder)
    model["recovery"] = recovery(b, d, last)
    tests["slot_or_record"] = slot_or_record(b, o)
    tests["note"] = "Built by forecast_fit.py; do not edit by hand. Every forecast scored here came from a model that had seen nothing later than the season before it."

    def tidy(v):
        return {k: tidy(x) for k, x in v.items()} if isinstance(v, dict) else [tidy(x) for x in v] if isinstance(v, list) else float(f"{v:.8g}") if isinstance(v, float) else v
    for name, v in (("forecast_model.json", model), ("forecast_tests.json", tests)):
        with open(os.path.join(F.HERE, name), "w", encoding="utf-8") as f:
            f.write(json.dumps(tidy(v), indent=1) + "\n")
    pack = lambda v, kind: base64.b64encode(v.astype(kind).tobytes()).decode()  # noqa: E731
    text = json.dumps({"note": "The second opinion in forecast.py (trees). Built by forecast_fit.py; do not edit by hand.", "cuts": {k: [float(f"{q:.12g}") for q in c] for k, c in forest["cuts"].items()},
                       "ahead": [{"starts": t["starts"].tolist(), "by": pack(t["by"], "u1"), "cut": pack(t["cut"], "u1"), "right": pack(t["right"], "<u2"), "say": pack(t["say"], "<i2")} for t in forest["ahead"]]})
    with open(F.TREES_FILE, "wb") as f:
        f.write(gzip.compress(text.encode(), mtime=0))
    print(json.dumps({k: tests[k] for k in ("team", "minutes", "deals", "turned_out", "trees")}, indent=1))
    print(json.dumps(model["price"]), json.dumps(model["range"][3]))
    for k, v in tests["look"].items():
        print(f"{k:6}", v)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    {"draft": draft, "playoffs": playoffs, "trust": learn_trust}.get(sys.argv[1], lambda: main(sys.argv[1]))()
