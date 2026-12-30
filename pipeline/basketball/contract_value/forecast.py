#!/usr/bin/env python3
"""
forecast.py: what a player would be worth on a new deal, season by season (writes public/contract-value/forecast.json).

The Value tab's worth prices the season being played. Signing a player is a bet on the next ones, so this prices those:

  1. Settle every stat. For how good he will be, each season counts by how big its sample is, how big a sample that stat needs, and how much
     of the stat lasts from one season to the next and to the fifth (TRUST and reads): so a short season counts for less than a full one, and a
     long good record for more the further ahead the forecast looks. For his minutes, and for how proven he is, a season back counts a set
     share of the one after it (LOOK). Everything is a distance from the average at his position that season, pulled toward that average.
     And every other stat on file, about 200 of them, over every season on file (whole_record; Adam, Dec 24 2026: "every single individual
     stat", "every single season of data"). One at a time almost none adds anything; together, each with a small say, they do.
  2. How good he will be, in points per 100 possessions against an average player at his position. A ridge regression for
     each of the next five seasons on the settled stats, how many threes and shots he takes, his BPM, Savant value and
     on/off, 3-year RAPM on offense and on defense (rapm.py: his effect with teammates and opponents held constant, which
     on/off alone cannot separate), age, draft slot (his first three seasons only), height, and how much he plays. It is taught on what his NEXT teams did with him: every
     team's net rating, given who played, together with his own later on/off, BPM and Savant value.
  3. How much he will play: the same kind of regression on his role (minutes a team game in the games he could play), age, level,
     draft slot (first three seasons only), height and weight. A player who is out of the league plays zero, so the risk of that
     is inside the number. Missed games are not forecast for anyone (Adam, Dec 23 2026: "we should just probably stop modeling missed
     games"): every season ahead is what he is worth when he can play, taught on what players did in the games they could play, and
     the league priced the same way still adds up to what it is paid. A season lost hurt but for a quarter of its games teaches nothing.
     Repeat injuries and a tear he is not back from are said on the card and are not in the price. A star is as proven as if he had played
     the games he lost, and a good young regular as if he had played half of them (YOUNG_HURT). Minutes said past 34 a game count only in part.
     And whether his coach played him more or less once the playoffs came (playoffs.json), over the last three of them: the one
     thing about the playoffs that said something about later seasons his regular seasons had not.
  4. Price: share of the cap = minutes x (a + price x level). The price of a point is the Value tab's own (point.json);
     a is set so that the last finished season's league is worth what the league was paid. Never below the lowest minimum.
  5. Growth, for players under 27. Minutes times level is the middle of what may happen; the ones who break out also play more,
     so on average they end up above it, high-usage starters most of all. A down year counts for less the younger he is: his best
     minutes of the last three seasons are in it too. How far, for each season ahead, is learned from what players that young went
     on to be worth, the ones who washed out counted at zero. And aging, past 30: the lines take the same off
     every older player, and they take too much off the best and too little off the rest. So how much of what they took off is given back,
     or taken off again, is learned from two numbers, one for everyone and one for how far his BPM is over 2. At most all of it comes back:
     a birthday never makes anyone worth more. His minutes are done the same way, with two numbers of their own (stays_on), for step 7.
  6. Players most like him (trees.json.gz). Lines on each stat miss what only shows in combinations: an old star who still shoots ages
     nothing like one who lived at the rim. So a third of what next season is worth, and less of each one after it (TOGETHER), comes from decision trees that sort every
     player-season since 2008-09 by the same inputs and by the number the lines above came to, and answer with what the ones who ended up
     beside him went on to be worth. Scored season by season on what neither had seen, the two together were closer than the lines alone
     in most of them.
  7. Priced by titles (title_price.py). Everything above is priced by wins, where a point costs the same whoever adds it. The last step
     puts each season on a contender and asks how much likelier a title gets, because the goal is championships (Adam, Dec 24, 2026): the points
     of one great player are worth more than the same points spread over three good ones. It came closer than the price by wins to what
     players signed for, in most summers. Until then a star premium learned from contracts stood here, at zero.

The file also carries what the whole-contract numbers on the tab need (savant-paid.js, wholeDeal): the cap each season is priced
at, what is left on every contract (terms.py), and how far a forecast moves before an option has to be decided ("news").

forecast_model.json holds every learned number; this file only applies them, nightly, to the cards as they are. Part way
through a season the older seasons keep more weight, by how much of this one is left, his role moves from last season's to
this one's, and a season under way counts as lost only by the games already missed in it.

  python3 pipeline/basketball/contract_value/forecast.py        about 25 seconds, run by gate.py every night
"""
import base64
import datetime as dt
import functools
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(ROOT, "public", "contract-value", "forecast.json")
MODEL = os.path.join(HERE, "forecast_model.json")
TREES_FILE = os.path.join(HERE, "trees.json.gz")
INJURIES = os.path.join(HERE, "injuries.json")
PLAYOFFS = os.path.join(HERE, "playoffs.json")
sys.path.insert(0, os.path.join(ROOT, "tools", "savant-value"))
sys.path.insert(0, HERE)
import point as PT  # noqa: E402
import terms as TERMS  # noqa: E402
import title_price as TP  # noqa: E402
import value as SV  # noqa: E402
from injuries import WORDS  # noqa: E402

FIRST = "1996-97"                 # the first season with counted possessions
PROVEN = 2.0                      # a rating a point above this is a star, whose games lost hurt count as played in how proven he is; none at it or below. And
                                  # part way through a season, whose missing possessions so far are filled in at his role before his minutes are read
BACK = 8                          # seasons a stat may look back, this one included
AHEAD = 5                         # seasons forecast
SO_FAR = 5               # games of a season under way that say as much of his role as all of the last one
LOGGED = 2010            # the first season with an injury log: before it, nothing says why a game was missed
BENCH = (16, 24)         # minutes a game: up to the first, a game missed with no injury on file was the coach's choice; from the second, it was not
OUT_LONG, OUT_ALL = 0.3, 0.88      # a season this much of it lost hurt says nothing about his role once he has missed nearly all of it
REPEAT = 0.4             # the share of a season lost hurt, in two of his last three, that makes it a repeat injury
TEARS = {"acl", "achilles_tear", "tendon_tear"}
PILES = ("heals", "lasts", "nags", "sat")      # why games were missed, as injuries.py sorts them
SLOT = 3                          # seasons draft slot counts for, less each time: past them his own record says it all
# days from a torn ACL, Achilles or knee tendon to the first game back: 368 in the middle of the 82 long recoveries on file, and
# about the same at every age
BACK_IN = 365
RAPM_FIRST, RAPM_BACK = 2005, 3      # 3-year RAPM starts in 2005-06; how many seasons back his last one still counts
# no RAPM on file: what men in their first three seasons with his BPM and on/off had (forecast_fit.py, rapm_none): start, per point of BPM, of on/off
RAPM_NONE = {"rapm_o": (-0.262, 0.401, 0.237), "rapm_d": (0.022, 0.07, 0.195)}
# what a player with his box score usually has, a start and so much per point of settled BPM (forecast_fit.py, rapm_none). His RAPM and
# on/off beyond this are what the team gets from him that his own stats don't show
BOX = {"rapm_o": (-0.137, 0.513), "rapm_d": (0.018, 0.131), "f_onoff": (0.403, 0.675)}
# RAPM starts every man at zero and moves him as far as his possessions can show, so a star who missed a year is pulled toward an average player just
# for the possessions he is short. These are the possessions that move him half way, read off RAPM's own margins of error (forecast_fit.py, rapm_hold)
RAPM_HOLD = {"rapm_o": 8820, "rapm_d": 13450}
RAPM_BEFORE = 1 / 2               # and how much what he was beyond his box score in the three seasons before those counts in that empty part
OPENS, CLOSES = {2011: (12, 25), 2020: (12, 22)}, {2020: (5, 16)}      # seasons not played from Oct 21 to Apr 12
GROWN = 27                        # the age growth is over by
AGED = 30                         # the age from which how well he ages is learned apart
TREES = 60               # trees for each season ahead
CLANKS = 0.03            # true shooting this far under the average at his position, and the extra shots he takes are worth nothing (point.py tests it)
# and how much they count for: a third for next season and less further out, in step with how many past seasons are in to learn from
TOGETHER = np.array([0.33, 0.29, 0.25, 0.20, 0.16])
POSITIONS = ("Wing", "Forward", "Center")      # against Guard
FULL = 82 * 48 * 2.08 / 100       # hundreds of possessions in a season of never sitting
# stat -> (where it is on the card, its sample, a season back counts, sample that counts as much as the average)
LOOK = {
    "ts": ("ts", "ts", 0.50, 266), "sh3": ("tp3", "tp3", 0.95, 41), "sh2": ("tp2", "tp2", 0.55, 213), "ft": ("ft", "ft", 0.55, 40),
    "a3": ("tp3a", "poss", 0.25, 437), "fta": ("fta", "poss", 0.15, 109), "tsa": (None, "poss", 0.25, 219), "usg": ("usg", "poss", 0.25, 219),
    "ast": ("ast", "poss", 0.45, 437), "tov75": ("tov75", "poss", 0.45, 665), "oreb": ("oreb", "poss", 0.45, 1094), "dreb": ("dreb", "poss", 0.50, 656),
    "stl": ("stl", "poss", 0.70, 1094), "blk": ("blk", "poss", 0.55, 437), "onoff": ("onoffadj", "ow", 0.65, 1112),
    "mpg": (None, "gp", 0.20, 11), "rt": (None, "poss", 0.45, 1108), "bp": ("bpm", "poss", 0.35, 443),
}
# how big a sample each stat needs, and how much of it lasts, for how good he will be (Adam, Dec 24 2026: "how long it takes for samples to become reliable").
# stat -> (how much of what sets a man apart is his for good, how much of the rest he keeps from one season to the next, the sample at which luck still
# counts as much as he does). Learned by forecast_fit.py trust on the five seasons after every season through 2014-15, scored on the ones since. For a
# shooting percentage no fewer attempts than chance alone calls for
TRUST = {
    "ts": (0.445, 0.753, 184), "sh3": (0.707, 0.783, 144), "sh2": (0.364, 0.803, 178), "ft": (0.5, 0.899, 41.5), "a3": (0.192, 0.85, 253),
    "fta": (0.097, 0.887, 45.5), "tsa": (0.403, 0.888, 146), "usg": (0.401, 0.897, 152), "ast": (0.5, 0.87, 322), "tov75": (0.146, 0.936, 839),
    "oreb": (0.074, 0.893, 969), "dreb": (0.675, 0.789, 686), "stl": (0.621, 0.896, 974), "blk": (0.534, 0.669, 224), "onoff": (0, 0.868, 815),
    "rt": (0.108, 0.895, 620), "bp": (0.125, 0.892, 462),
}
SHORT = {1998: 50, 2011: 66, 2019: 72, 2020: 72}      # seasons that were not 82 games
# every stat on file, over every season on file (whole_record). A stat joins by itself once this many finished seasons have it: before that nothing can be
# learned from it. Left out: how many games he played (not forecast for anyone) and RAPM's margins of error, which say only how much he has played
SEASONS_ON_FILE = 7
NOT_READ = {"avail", "minshare", "x_rapm3_moe", "x_orapm3_moe", "x_drapm3_moe", "x_rapm1_moe", "x_orapm1_moe", "x_drapm1_moe"}
ALL = "all_"
# a good young regular gets half the games he lost hurt back in how proven he is: how much, all of it to the first age and none from the second, none at the
# first rating and all from the second, and the same for his best minutes a game of the last three seasons
YOUNG_HURT = {"back": 0.5, "age": (27, 30), "rating": (0.0, 1.5), "minutes": (24, 30)}


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def past_deals():
    """GM Savant's contract list (gm_feed/contract_grades.json) with its finished seasons only. It also holds the seasons to come (B457), whose pay may
    still hang on an option and whose cap may not be set: nothing here learns from those."""
    c = load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]
    c = [{**x, "seasons": [s for s in x["seasons"] if not s.get("to_come")]} for x in c]
    return [x for x in c if x["seasons"]]


def season(y):
    return f"{y}-{(y + 1) % 100:02d}"


def cards(until=None):
    """Every player-season since 1996-97, one row each, with Savant value's rate worked out by its own code."""
    data = load("public", "savant-data.json")["data"]
    data.update(load("public", "savant-current.json")["data"])
    beta_of = load("public", "savant-value.json")
    feats = beta_of["feats"]
    beta = [beta_of["intercept"]] + [beta_of["beta"][f] for f in feats]
    if SV._FIX is None:
        SV._FIX = SV.pos_fix()
    picks = load("pipeline", "basketball", "contract_value", "draft.json")["picks"]
    out = []
    for s in sorted(data):
        if s < FIRST or (until and s > until):
            continue
        ps = data[s]["players"]
        rs = [SV.row_of(s, p) for p in ps]
        SV.season_features(rs)
        live = s == max(data)
        for r, p in zip(rs, ps):
            if not r.get("x"):
                continue
            cell = lambda k: ((p.get("m") or {}).get(k) or {}).get("season") or {}  # noqa: E731
            rate, _ = SV.rate_of(r, beta, feats, beta_of["K"], beta_of["gamma"], beta_of["credit"])
            g = SHORT.get(int(s[:4]), 82)
            if live and cell("avail").get("v"):
                g = max(round(100 * r["gp"] / cell("avail")["v"]), r["gp"], 1)
            tsa = r["pts100"] / (2 * r["ts"]) if r["ts"] and r["pts100"] is not None else 0.0
            o = {"id": int(p["id"]), "y": int(s[:4]), "name": p["name"], "pos": r["pos"], "team": p.get("team"), "age": p.get("age"), "exp": p.get("exp"),
                 "ht": cell("height").get("v"), "wt": cell("strength").get("v"), "pick": picks.get(str(p["id"]), 0), "poss": r["poss"], "min": r["min"],
                 "gp": r["gp"], "G": g, "rate": beta_of["scale"] * rate, "ow": SV.onoff_w(r), "oo": r["onoff"]}
            for k, (card, n, _, _) in LOOK.items():
                v = tsa if k == "tsa" else o["rate"] if k == "rt" else (r["min"] / r["gp"] if r["gp"] else None) if k == "mpg" else cell(card).get("v")
                if k == "bp" and v is not None:
                    v = min(max(v, -15), 18)
                o[k] = v
                o[k + "_n"] = (cell(card).get("n") or 0) if n in ("ts", "tp3", "tp2", "ft") else o[n]
            out.append(o)
    d = pd.DataFrame(out)
    d["ht"] = pd.to_numeric(d.ht).fillna(d.groupby("pos").ht.transform("median")).fillna(79)
    d["wt"] = pd.to_numeric(d.wt).fillna(215)
    return d


@functools.lru_cache(2)
def on_file(until=None):
    """Every stat on every card since 1996-97, the card's own and the deeper file's ("x_"): {stat: (player ids, seasons, values, samples)}."""
    got = {}

    def put(k, i, y, v, n):
        if v is not None:
            for q, x in zip(got.setdefault(k, ([], [], [], [])), (int(i), y, float(v), np.nan if n is None else float(n))):
                q.append(x)
    data = load("public", "savant-data.json")["data"]
    data.update(load("public", "savant-current.json")["data"])
    for s in sorted(data):
        if s < FIRST or (until and s > until):
            continue
        y = int(s[:4])
        for p in data[s]["players"]:
            for k, v in (p.get("m") or {}).items() if str(p["id"]).isdigit() else ():
                v = (v or {}).get("season") or {}
                put(k, p["id"], y, v.get("v"), v.get("n"))
        if os.path.exists(os.path.join(ROOT, "public", "savant-ext", "s", s + ".json")):
            x = load("public", "savant-ext", "s", s + ".json")
            for i, p in x["players"].items():
                for k, v in zip(x["keys"], p.get("season") or []) if i.isdigit() else ():
                    if v:
                        put("x_" + k, i, y, v[0], v[1] if len(v) > 1 else None)
    return {k: tuple(map(np.array, v)) for k, v in got.items()}


def whole_record(d, b, holds=None, until=None):
    """b with a column for every stat on file: how far he has been from the average at his position, over every season on file through that one, each
    counting for its sample and none for less because it is old. Held toward that average by half the middle season's sample (`holds`, by stat; the
    ones in the model when given, and only those stats). Returns the frame and the holds."""
    who, first, n = {i: k for k, i in enumerate(sorted(set(d.id)))}, int(d.y.min()), int(d.y.max() - d.y.min()) + 1
    pos, poss = np.full((len(who), n), -1), np.zeros((len(who), n))
    kinds = ("Guard",) + POSITIONS
    at_ = d.id.map(who).values, d.y.values - first
    pos[at_], poss[at_] = d.pos.map(kinds.index).values, d.poss.values
    row, col, out, used = b.id.map(who).values, b.y.values - first, {}, {}
    for k, (i, y, v, much) in on_file(until).items():
        if (holds is None and (k in NOT_READ or y.min() > int(d.y.max()) - SEASONS_ON_FILE + 1)) or (holds is not None and k not in holds):
            continue
        r, c = np.array([who.get(q, -1) for q in i]), y - first
        much = np.where(np.isnan(much), np.where(r >= 0, poss[r, c], 0), much)
        ok = (r >= 0) & (much > 0) & (pos[r, c] >= 0)
        r, c, v, much = r[ok], c[ok], v[ok], much[ok]
        cell = c * len(kinds) + pos[r, c]
        size = np.bincount(cell, much, n * len(kinds))
        mean = np.bincount(cell, much * v, n * len(kinds)) / np.maximum(size, 1e-9)
        top, seen = np.zeros(pos.shape), np.zeros(pos.shape)
        top[r, c], seen[r, c] = much * (v - mean[cell]), much
        used[k] = holds[k] if holds else round(float(np.median(much)) / 2, 4)
        out[ALL + k] = (top.cumsum(1) / (seen.cumsum(1) + used[k]))[row, col]
    if holds is not None and set(out) != {ALL + k for k in holds}:
        raise ValueError(f"stats the forecast reads are not on file: {sorted(set(holds) - {k[len(ALL):] for k in out})}")
    return pd.concat([b.reset_index(drop=True), pd.DataFrame(out)], axis=1), used


def record_of(b):
    """Those columns, for the lines."""
    return b[[k for k in b.columns if k.startswith(ALL)]].reset_index(drop=True)


def at(frame, ids, years):
    return frame.reindex(pd.MultiIndex.from_arrays([ids, years]))


def missed(ids, years):
    """Share of each season he missed for each kind of reason: players x piles."""
    f = load("pipeline", "basketball", "contract_value", "injuries.json")
    n = np.array([f["games"] if y == f["live"] else SHORT.get(y, 82) for y in years], float)
    got = [f["seasons"].get(str(y), {}).get(str(i), (0, 0, 0, 0))[:4] for i, y in zip(ids, years)]
    return np.minimum(np.array(got, float).reshape(-1, len(PILES)) / np.maximum(n, 1)[:, None], 1)


def playoffs(ids, years):
    """Minutes a game his coaches added (or took away) in his last three playoffs as of each summer: each against his last 41
    games of that regular season, counted in full from 15 playoff games on, not at all under 4, and a third less a season back.
    A season whose playoffs are still to come looks at the three before it. Zero for a man who has not been there."""
    f = load("pipeline", "basketball", "contract_value", "playoffs.json")["seasons"]
    ids, years = list(ids), [int(y) for y in years]
    late = [0 if str(y) in f else 1 for y in years]
    return np.array([sum(0.7 ** j * f.get(str(y - n - j), {}).get(str(i), 0.0) for j in range(3)) / 3 for i, y, n in zip(ids, years, late)])


def torn(ids, years):
    """Share of the season after each of these he should still miss with a tear he had not come back from."""
    f = load("pipeline", "basketball", "contract_value", "injuries.json")["torn"]
    out = np.zeros(len(ids))
    for n, (i, y) in enumerate(zip(ids, years)):
        day = f.get(str(y), {}).get(str(i))
        if day:
            first, last = dt.date(y + 1, *OPENS.get(y + 1, (10, 21))), dt.date(y + 2, *CLOSES.get(y + 1, (4, 12)))
            out[n] = min(max((dt.date.fromisoformat(day) + dt.timedelta(BACK_IN) - first).days / (last - first).days, 0), 1)
    return out


def tore(ids, years):
    """1 for a man who lost 20 games in a row or more of each of these seasons to a torn ACL, Achilles or knee tendon, or was not back from one."""
    f = load("pipeline", "basketball", "contract_value", "injuries.json")
    why = lambda i, y: {q[0] for q in (f["seasons"].get(str(y), {}).get(str(i), ()) or ())[4:5] for q in q}  # noqa: E731
    return np.array([float(bool(why(i, y) & TEARS) or str(i) in f["torn"].get(str(y), {})) for i, y in zip(ids, years)])


def roles(lag, years):
    """For each season back: his role (share of his team's minutes in the games he could play), his minutes a game, the share of
    games he lost hurt, and whether he was in the league. A game a bench player sat out healthy is a coach's choice and stays in
    his role; a game lost hurt does not. No coach benches a man who plays 24 minutes, so what such a man missed with no reason on
    file stays out of his role too (BENCH), but is not called an injury. A season lost hurt nearly whole takes the role and the
    minutes a game of the one before it."""
    out = []
    for j, q in enumerate(lag):
        gs, mp, sat, here = q.gs.values, q.mp.values, q.sat.values, q.here.values > 0
        logged = np.asarray(years) - j >= LOGGED
        known = np.minimum((q.heals + q.lasts + q.nags).values, 1)
        hurt = np.where(here & logged, np.clip(1 - gs - sat, 0, 1), known)
        sat = sat * np.clip((BENCH[1] - mp) / (BENCH[1] - BENCH[0]), 0, 1)
        could = gs + np.where(logged, sat, 0)
        out.append({"role": np.where(gs > 0, mp / 48 * gs / np.maximum(could, 0.01), 0), "mp": mp, "sat": sat, "hurt": hurt, "in": (here | (hurt > OUT_LONG)).astype(float), "could": could,
                    "lost": (hurt > OUT_LONG) & (gs < 1 - OUT_ALL)})
    for j in range(len(out) - 2, -1, -1):
        for k in ("role", "mp"):
            out[j][k] = np.where(out[j]["lost"], np.maximum(out[j][k], out[j + 1][k]), out[j][k])
    return out


def rapm(ids, years, since=0):
    """His latest 3-year RAPM as of each season: offense and defense, points per 100, and the possessions behind it. A season back at a time, two
    at most, when there is none yet (a new season before its first fit, a season missed); nan when he has none (settled fills it in). `since` 1
    leaves the season itself out."""
    f = {}
    for y in {int(q) - j for q in set(years) for j in range(RAPM_BACK)}:
        path = os.path.join(ROOT, "public", "savant-ext", "s", season(y) + ".json")
        if y >= RAPM_FIRST and os.path.exists(path):
            x = load("public", "savant-ext", "s", season(y) + ".json")
            at_ = [x["keys"].index(k) for k in ("orapm3", "drapm3") if k in x["keys"]]
            if len(at_) == 2:
                rows = {int(i): (p.get("season") or []) for i, p in x["players"].items()}
                f[y] = {i: (r[at_[0]][0], r[at_[1]][0], r[at_[0]][1]) for i, r in rows.items() if len(r) > max(at_) and r[at_[0]] and r[at_[1]]}
    got = [next((f[y - j][i] for j in range(since, RAPM_BACK) if i in f.get(y - j, ())), (np.nan, np.nan, np.nan)) for i, y in zip(ids, years)]
    return np.array(got, float).reshape(-1, 3)


def filled(fit, bpm, before, bpm_before):
    """RAPM with what its possessions can't show filled in, where the fit itself has a zero: with what a man with his box score usually has, and
    RAPM_BEFORE of what he was beyond his box score in the three seasons before the ones it covers. So a year out does not make him average."""
    out = []
    for n, (k, hold) in enumerate(RAPM_HOLD.items()):
        (at_, by), missing = BOX[k], hold / (hold + fit[:, 2])
        beyond = before[:, n] - (1 - hold / (hold + before[:, 2])) * (at_ + by * bpm_before)
        out.append(fit[:, n] + missing * (at_ + by * bpm + RAPM_BEFORE * np.nan_to_num(beyond)))
    return np.array(out).T


def reads(n, when, stays, keeps, half, h=1):
    """How much each of his seasons counts, `h` seasons ahead: a row a man, a column a season, `n` its sample and `when` how long before next season it was.
    Two seasons say the same thing about him as far as he is the same man in both, and each has luck in it, less the bigger its sample. What the
    weights leave short of one goes to the average."""
    same = stays + (1 - stays) * keeps ** np.abs(when[:, :, None] - when[:, None, :])
    same[:, range(n.shape[1]), range(n.shape[1])] += half / np.maximum(n, half * 1e-7)
    return np.linalg.solve(same, (stays + (1 - stays) * keeps ** (when + h - 1))[:, :, None])[:, :, 0]


def bpm_then(d, ids, years):
    """His BPM against the average at his position as each of these seasons ended, settled as it is in settled()."""
    _, _, back, own = LOOK["bp"]
    x = d[["id", "y", "pos", "bp", "bp_n"]].set_axis(["id", "y", "pos", "v", "n"], axis=1)
    x = x.assign(v=pd.to_numeric(x.v), n=pd.to_numeric(x.n).fillna(0))
    x = x[x.v.notna() & (x.n > 0)]
    g = x.assign(vn=x.v * x.n).groupby(["y", "pos"])[["vn", "n"]].sum()
    z = x.assign(c=x.v - at(g.vn / g.n, x.y, x.pos).values).set_index(["id", "y"])[["c", "n"]]
    top, n = 0.0, float(own)
    for j in range(BACK):
        q = at(z, ids, years - j).fillna(0)
        top, n = top + back ** j * q.n.values * q.c.values, n + back ** j * q.n.values
    return top / n


USUAL = 0.35              # a season back counts this much of the one after it in the minutes a man had been getting


def never_hurt(lag, years):
    """The same seasons with every game he lost hurt played, for the minutes he had been getting: his games over that season and the four before it.
    Everything his minutes are read from follows. Adds `extra`, the share of a season put back, and `usual`, those minutes a game."""
    out = []
    for j, q in enumerate(lag[:3]):
        gs, known = q.gs.values, np.minimum((q.heals + q.lasts + q.nags).values, 1)
        hurt = np.where((q.here > 0).values & (np.asarray(years) - j >= LOGGED), np.clip(1 - gs - q.sat.values, 0, 1), known)
        w = np.array([USUAL ** k * lag[j + k].gs.values for k in range(5)])
        usual = (w * np.array([lag[j + k].mp.values for k in range(5)])).sum(0) / np.maximum(w.sum(0), 1e-9)
        hurt = np.where(w.sum(0) > 0, hurt, 0)
        out.append(q.assign(gs=gs + hurt, mp=np.where(hurt > 0, (gs * q.mp.values + hurt * usual) / np.maximum(gs + hurt, 1e-9), q.mp.values), ms=q.ms.values + hurt * usual / 48,
                            here=np.where(hurt > OUT_LONG, 1.0, q.here.values), heals=0.0, lasts=0.0, nags=0.0, extra=hurt, usual=usual))
    return out + lag[3:]


def settled(d, part=1.0, only=None, unhurt=False):
    """One row per player and season he could be signed after: everything known about him then, settled.
    A player who missed the season (or two) still has a row. `part`: how much of the last season has been played.
    `only`: rows for this season alone. `unhurt`: as if he had not lost a game hurt in the last three seasons (never_hurt)."""
    played = set(zip(d.id, d.y))
    top = d.y.max()
    keys = sorted(played | {(i, y + j) for i, y in played for j in (1, 2) if y + j <= top})
    b = pd.DataFrame([k for k in keys if only is None or k[1] == only], columns=["id", "y"])
    last = d[["id", "y", "name", "pos", "age", "ht", "wt", "pick", "exp", "team"]].assign(ly=d.y).sort_values("ly")
    b = pd.merge_asof(b.sort_values("y"), last, on="y", by="id").sort_values(["id", "y"]).reset_index(drop=True)
    gap = b.y - b.ly
    b["age"] = (pd.to_numeric(b.age) + gap).fillna(27.0)
    b["exp"] = pd.to_numeric(b.exp).fillna(5) + gap
    b["lp"] = np.log(np.where(b.pick > 0, b.pick, 75)) - 3.2
    now = (b.y == top).values
    t = d.assign(ms=d["min"] / (48 * d.G), gs=d.gp / d.G, mp=d["min"] / d.gp.clip(lower=1), here=1.0).set_index(["id", "y"])[["ms", "gs", "mp", "here"]]
    lag = [at(t, b.id, b.y - j).fillna(0).reset_index(drop=True) for j in range(7)]
    for j in range(4):
        lag[j][list(PILES)] = missed(b.id, b.y - j)
    if unhurt:
        lag = never_hurt(lag, b.y.values)
    lag = lag[:4]
    new = {}
    for k, (_, _, back, own) in LOOK.items():
        x = d[["id", "y", "pos", k, k + "_n"]].set_axis(["id", "y", "pos", "v", "n"], axis=1)
        x = x.assign(v=pd.to_numeric(x.v), n=pd.to_numeric(x.n).fillna(0))
        x = x[x.v.notna() & (x.n > 0)]
        g = x.assign(vn=x.v * x.n).groupby(["y", "pos"])[["vn", "n"]].sum()
        mean = g.vn / g.n
        x["c"] = x.v - at(mean, x.y, x.pos).values
        z = x.set_index(["id", "y"])[["c", "n"]]
        top_, n, each = 0.0, float(own), []
        for j in range(BACK):
            q = at(z, b.id, b.y - j)
            each.append((q.n.fillna(0).values, q.c.fillna(0).values))
            # part way through a season the older ones are nearer: half the season left is half a season nearer
            w = back ** (j + np.where(now, (part - 1) / 2, 0.0) if j else 0) * q.n.fillna(0).values
            top_, n = top_ + w * q.c.fillna(0).values, n + w
            if unhurt and k == "mpg" and j < 3:
                games = np.array([SHORT.get(y, 82) for y in b.y - j]) * np.where(now, part, 1.0) if j == 0 else np.array([SHORT.get(y, 82) for y in b.y - j])
                w_ = back ** (j + np.where(now, (part - 1) / 2, 0.0) if j else 0) * lag[j].extra.values * games
                top_, n = top_ + w_ * (lag[j].usual.values - at(mean, b.y - j, b.pos).values), n + w_
            if j == 0:
                new["n0_" + k] = w
        new["f_" + k], new["ev_" + k], new["mu_" + k] = top_ / n, n - own, at(mean, b.y, b.pos).values
        if k in TRUST:                         # and for how good he will be, each season weighed by how far its sample can be trusted
            much, was = (np.stack(v, axis=1) for v in zip(*each))
            when = np.arange(1.0, BACK + 1) + np.where(now, (1 - part) / 2, 0.0)[:, None] * (np.arange(BACK) == 0)
            for h in range(1, AHEAD + 1):
                w = reads(much, when, *TRUST[k], h)
                new[f"t{h}_{k}"] = (w * was).sum(axis=1)
                if h == 1:
                    new["now_" + k] = np.where(much.sum(axis=1) > 0, w[:, 0] / np.maximum(w.sum(axis=1), 1e-9), np.nan)
    b = pd.concat([b, pd.DataFrame(new, index=b.index)], axis=1)
    been = [(lag[j].here > 0).values for j in range(4)]
    for c in ("ms", "gs", "mp", "here") + PILES:
        for j in range(3):
            a, older = lag[j][c].values, lag[j + 1][c].values
            if part < 1 and c != "here":       # his team's last 82 games: this season's, then the end of the one before
                a = np.where(now & been[j + 1], part * a + (1 - part) * older, a)
            b[f"{c}{j}"] = a
    r = roles(lag, b.y.values)
    if part < 1:
        prior = now & (b.exp > 1).values & (r[1]["in"] > 0)      # a rookie has nothing to be read against
        for k, games in (("role", "could"), ("mp", None)):
            seen = 82 * part * (r[0][games] if games else lag[0].gs.values)
            r[0][k] = np.where(prior, r[1][k] + seen / (seen + SO_FAR) * (r[0][k] - r[1][k]), r[0][k])
        r[0]["hurt"] = np.where(now, part * r[0]["hurt"], r[0]["hurt"])      # so far, as a share of the whole season
    for j in range(3):
        for k in ("role", "in", "hurt", "sat"):
            b[f"{k}{j}"] = r[j][k]
        b[f"can{j}"] = r[j]["mp"]
    # how much he has played, in possessions, an older season counting for less, a season under way at the pace it is going. A star gets the games
    # he lost hurt back, at his role: without them a year out made him look like a newer player than he is, and the men it happened to went on to
    # play one to two and a half minutes a game more than they were said to. Everyone else goes without: a role player often does lose his job that way
    d_rt = d.set_index(["id", "y"]).poss
    # But a good young regular does come back to his minutes: men under 27 who had lost a third of a season or more went on to play one and a half to
    # two and a half more than they were said to, two to five seasons on. So he gets half of them back (YOUNG_HURT)
    rating = (b.f_bp + b.f_rt).fillna(-9).values / 2
    part_of = lambda v, ends: np.clip((np.asarray(v, float) - ends[0]) / (ends[1] - ends[0]), 0, 1)  # noqa: E731
    young = YOUNG_HURT["back"] * (1 - part_of(b.age, YOUNG_HURT["age"])) * part_of(rating, YOUNG_HURT["rating"]) * part_of(np.max([r[j]["mp"] for j in range(3)], axis=0), YOUNG_HURT["minutes"])
    b["know"], proven = 0.0, np.maximum(np.clip(rating - PROVEN, 0, 1), young)
    for j in range(BACK):
        n = at(d_rt, b.id, b.y - j).fillna(0).values
        if j < 3:
            hurt = np.minimum(lag[j][["heals", "lasts", "nags"]].sum(axis=1).values, 1) * (np.where(now, part, 1.0) if j == 0 else 1.0)
            n = n + (lag[j].extra.values * lag[j].usual.values / 48 * (np.where(now, part, 1.0) if j == 0 else 1.0) if unhurt else proven * hurt * r[j]["role"]) * 100 * FULL
        b["know"] += LOOK["rt"][2] ** j * n / (np.where(now, part, 1.0) if j == 0 else 1.0)
        if j == 0:
            # and what he is short of a season under way, at his role, for the part still to come: "at its pace" reads 3 games of 30 as a whole season lost.
            # It counts for a star's minutes and nowhere else (minutes_inputs)
            b["owed"] = np.where(now, (1 - part) * np.maximum(r[0]["role"] * 100 * FULL - n / part, 0), 0.0)
    # one torn ACL, Achilles or knee tendon can take two seasons, and is still one injury
    bad, tear = [r[j]["hurt"] >= REPEAT for j in range(3)], [tore(b.id, b.y - j) > 0 for j in range(3)]
    same = sum((bad[j] & bad[j + 1] & tear[j] & tear[j + 1]).astype(int) for j in range(2))
    b["rep"] = (sum(q.astype(int) for q in bad) - same >= 2).astype(float)
    b["torn"], b["tear"] = (0.0, 0.0) if unhurt else (torn(b.id, b.y), tore(b.id, b.y))
    b["due"] = lag[0].mp.values
    b["po"] = playoffs(b.id, b.y)
    # his settled BPM as each season ended: what his RAPM of three seasons back is held against
    was = {j: bpm_then(d, b.id, b.y - j) for j in (3, 4)}
    b[["rapm_o", "rapm_d"]] = filled(rapm(b.id, b.y), b.f_bp.values, rapm(b.id, b.y - 3), was[3])
    b["rapm_own"] = b.rapm_o.notna()
    for k, (a, bpm, onoff) in RAPM_NONE.items():
        b[k] = b[k].fillna(a + bpm * b.f_bp + onoff * b.f_onoff)
    if part < 1:
        # a fit with a third of a season in it is worth a third of a full one: the rest is what stood when the season began
        began = filled(rapm(b.id, b.y, 1), b.f_bp.values, rapm(b.id, b.y - 4), was[4])
        for n, (k, (a, bpm, onoff)) in enumerate(RAPM_NONE.items()):
            before = np.where(np.isnan(began[:, n]), a + bpm * b.f_bp + onoff * b.f_onoff, began[:, n])
            b[k] = np.where(now, part * b[k] + (1 - part) * before, b[k])
    return b


def slot(b):
    """Draft slot, in full after one season, a third less after each one more, gone after the fourth."""
    return b.lp * np.clip((SLOT + 1 - b.exp) / SLOT, 0, 1)


def level_inputs(b, h=1):
    """What his level `h` seasons ahead is read from."""
    a, t = b.age, {k: b[f"t{h}_{k}"] for k in TRUST}
    x = pd.DataFrame({k: t[k] for k in ("tsa", "usg", "ast", "tov75", "oreb", "dreb", "stl", "blk", "a3", "fta", "onoff", "bp", "rt")})
    x["eff"] = 2 * (t["tsa"] + b.mu_tsa) * t["ts"]
    x["sh3"] = t["sh3"] * (t["a3"] + b.mu_a3).clip(lower=0)
    x["ft"] = t["ft"] * (t["fta"] + b.mu_fta).clip(lower=0)
    young, old = np.maximum(23 - a, 0), np.maximum(a - 30, 0)
    x["age"], x["young"], x["old"], x["older"] = a - 27, young, old, np.maximum(a - 34, 0)
    x["pick"], x["exp"] = slot(b), b.exp
    x["mpg"], x["sample"] = b.f_mpg, np.log(b.know + 500)
    x["young_usg"], x["young_bp"], x["old_bp"], x["old_stl"], x["old_fta"] = young * t["usg"], young * t["bp"], old * t["bp"], old * t["stl"], old * t["fta"]
    x["star"], x["superstar"] = np.maximum(t["bp"] - 2, 0), np.maximum(t["bp"] - 4, 0)
    x["height"] = b.ht - 79
    x["rapm_o"], x["rapm_d"] = b.rapm_o, b.rapm_d
    for p in POSITIONS:
        x[p] = (b.pos == p).astype(float)
    return pd.concat([x.reset_index(drop=True), record_of(b)], axis=1)


def minutes_inputs(b, level):
    a = b.age
    young, old, older = np.maximum(23 - a, 0), np.maximum(a - 30, 0), np.maximum(a - 34, 0)
    x = pd.DataFrame({"role0": b.role0, "role1": b.role1, "role2": b.role2, "in0": b.in0, "in1": b.in1, "in2": b.in2, "mp0": b.can0, "mp1": b.can1,
                      "low": np.maximum(0.2 - b.role0, 0)})
    x["age"], x["young"], x["old"], x["older"] = a - 27, young, old, older
    x["young_role"], x["old_role"], x["older_role"] = young * b.role0, old * b.role0, older * b.role0
    # a star who has played little of the season under way is not less proven for it: forecasts made 15, 30 and 45 games into 2011 to 2024 had such men
    # at 29.9 minutes, and they played 31.4. Closer for them in 12 of 14 seasons next year and 10 of 13 the year after; worse for anyone below a star
    s = np.log(b.know + 500 + b.owed * np.clip(level - PROVEN, 0, 1))
    x["level"], x["good"], x["poor"] = level, np.maximum(level, 0), np.minimum(level + 3, 0)
    x["level_role"], x["level_old"], x["sample"], x["level_sample"] = level * b.role0, level * old, s, level * s
    # a good player keeps his minutes longer. Counted up to +3 only: past that there are too few old stars to learn from,
    # and an uncapped line had the very best gaining minutes with every birthday
    x["good_old"] = np.minimum(x.good, 3) * old
    x["pick"], x["exp"] = slot(b), np.minimum(b.exp, 12)
    play = (b.f_mpg + b.mu_mpg) / 48
    x["sat"] = (b.sat0 + b.sat1 / 2 + b.sat2 / 4) * play      # games he sat out healthy
    # the role a man had in his first season or his second says less about the next one than it does later on, and his draft slot more
    x["first"], x["second"] = (b.exp < 1.5).astype(float), ((b.exp >= 1.5) & (b.exp < 2.5)).astype(float)
    x["first_role"], x["second_role"] = x["first"] * b.role0, x["second"] * b.role0
    x["pick_role"], x["pick_new"] = x["pick"] * b.role0, x["pick"] * 1000 / (1000 + b.know)
    x["po"], x["young_po"] = b.po, b.po * np.clip(GROWN + 0.5 - b.age, 0, 3) / 3
    x["height"], x["weight"], x["weight_old"] = b.ht - 79, (b.wt - 215) / 10, (b.wt - 215) / 10 * old
    # coaches keep the men who carry an offense on the floor longer than their level says
    x["usg"], x["usg_good"] = b.f_usg, b.f_usg * np.clip(level, 0, 3)
    return pd.concat([x.reset_index(drop=True), record_of(b)], axis=1)


def line(x, m):
    """A fitted line: {"at": intercept, "by": {input: coefficient}}."""
    return m["at"] + sum(x[k].values.astype(float) * c for k, c in m["by"].items())


def healthy(b):
    """The same player without the torn ACL, Achilles or knee tendon he is coming back from."""
    return b.assign(tear=0.0)


def lost_one(b, level):
    """A good young regular who just lost most of a season: under 45% of the games, 27 or younger, 25 minutes a game or more in one
    of the last three seasons, about average or better, on the floor in one of the last two. The card says how players like him did."""
    most = np.maximum(np.maximum(b.mp0.values, b.mp1.values), b.mp2.values)
    return (b.gs0 < 0.45).values & (b.age < 28).values & (most >= 25) & (np.asarray(level) > -0.25) & ((b.here0 + b.here1).values > 0)


def minutes_of(b, level, m):
    """Minutes before they are held between zero and the most anyone plays. They may not say that a birthday past 30 got him more of
    them (the lines bend at 30 and 34, so those two ages are all there is to try). Past `top` only part of them count: a straight line had the best
    playing up to 41 a game, and the men it said 37 or more of played two and a half to six fewer."""
    said = np.min([line(minutes_inputs(b.assign(age=age), level), m) for age in (b.age, b.age.clip(upper=34), b.age.clip(upper=30))], axis=0)
    top, part = m.get("top", (1.0, 1.0))
    return np.minimum(said, top) + part * np.maximum(said - top, 0)


def no_later_rise(b, now, before):
    """From 32 on, no season is forecast for more minutes than the one before it: too few men that old play on for a
    regression a season to keep that straight by itself."""
    return now if before is None else np.where(b.age >= 32, np.fmin(now, before), now)


def ahead(b, model, unhurt=None):
    """Level and share of his team's minutes for each of the next five seasons: two arrays, players x seasons. The season after a torn ACL,
    Achilles or knee tendon he is not all the way back to his level (model "tear"); past that no such mark holds up.
    `unhurt`: the same players as if they had not been hurt (settled). It moves their minutes, never down, and not how good they are: men who
    lost a third of a season and then stayed healthy played more than forecast, and no better (forecast_fit.py, if_healthy)."""
    lev, mins = [], []
    for i, h in enumerate(model["ahead"], 1):
        v = line(level_inputs(b, i), h["level"])
        lev.append(v + h.get("tear", 0.0) * b.tear.values)
        said = minutes_of(b, v, h["minutes"]) if unhurt is None else np.maximum(minutes_of(b, v, h["minutes"]), minutes_of(unhurt, v, h["minutes"]))
        mins.append(no_later_rise(b, np.clip(said, 0, h["most"]), mins[-1] if mins else None))
    return np.array(lev).T, np.array(mins).T


def worth(lev, mins, price, floor):
    return np.maximum(mins * (price["a"] + price["point"] * FULL * lev), floor)


def growth_inputs(b, w):
    """What growth is learned on: how young he is (years under 27, six at the most) times his worth, minutes, usage and BPM, times his biggest
    role in the last three seasons and how far he is below it now, and by itself: for everyone, after a first season, after a second."""
    t = np.clip(GROWN - b.age.values.astype(float), 0, 6)
    plays = t * (b.f_mpg + b.mu_mpg).values / 36
    best = np.maximum(np.maximum(b.role0.values, b.role1.values), b.role2.values)
    first, second = (b.exp.values < 1.5), (b.exp.values >= 1.5) & (b.exp.values < 2.5)
    out = [t * w, plays, plays * b.f_usg.values / 10, plays * b.f_bp.values / 5, t * best, t * (best - b.role0.values), t, t * first, t * second]
    return np.array(out).T


def at_thirty(b):
    """The same players with no birthday past 30."""
    return b.assign(age=b.age.clip(upper=AGED))


def aging_inputs(b):
    """What the share of an older player's fade that is given back is read from."""
    return np.c_[np.ones(len(b)), np.maximum(b.f_bp.values.astype(float) - 2, 0) / 3]


def given_back(b, c):
    """That share: 1 is all of what the lines took off for his age, 0 none, -1 as much again."""
    return np.clip(aging_inputs(b) @ np.array(c), -1, 1)


def stays_on(b, mins, at30, shares):
    """His minutes with the same done for them: part of what the lines take off past 30 given back to the best, or taken off again (`shares`, players x
    seasons ahead). Never more than at 30, and from 32 on never more than the season before."""
    out = np.maximum(mins + np.maximum(at30 - mins, 0) * shares, 0)
    for h in range(1, out.shape[1]):
        out[:, h] = no_later_rise(b, out[:, h], out[:, h - 1])
    return out


THIN = 10                  # minutes a game


def points_in(w, mins, price):
    """Points a game over the average at his position in a season worth `w` by wins, everything learned on top of level times minutes included."""
    return (np.asarray(w, float) - price["a"] * np.asarray(mins, float)) / (price["point"] * FULL)


def spread_inputs(mins, age):
    """What how far a forecast can miss is read from, squared: his minutes (up to THIN a game, and up to 24), and both again by how far he is under
    27. A young man's future is wider than a veteran's in the same minutes, and a wider one has more room for a star in it."""
    m, y = 48 * np.asarray(mins, float), np.clip(GROWN - np.asarray(age, float), 0, 6) / 6
    few, some = np.minimum(m / THIN, 1), np.minimum(m / 24, 1)
    return np.array([few, some, y * few, y * some])


def spread(mins, age, by):
    """How many points a game a forecast like his misses by (one standard deviation), for each season ahead. `by`: forecast_model.json price.spread."""
    x = spread_inputs(mins, np.asarray(age, float)[:, None])
    return np.sqrt(np.maximum((x * np.array(by).T[:, None, :]).sum(0), 0.01))


def carried(usage, ts):
    """How much of the offense he carries, as the price counts it: his usage over the average at his position. A man who shoots worse than that average
    (ts, true shooting over it) gets less credit for the extra shots, and none from CLANKS under. Carrying little costs nothing: when such a man
    sat out, his team missed him no less than his level says (star_wins.missed)."""
    usage, ts = np.asarray(usage, float), np.asarray(ts, float)
    return np.maximum(usage, 0) * np.clip(1 + ts / CLANKS, 0, 1)


def crowned(w, mins, age, usage, price, floor, titles=None):
    """The same seasons priced by titles (title_price.py): players x seasons ahead. mins: his share of a game's 48 minutes; usage: carried() of what is
    settled; price: {"a", "point"} as by wins, "free" and "load", what a title chance costs ("titles"), and "spread", how far a forecast like his misses."""
    carry = price["load"] * np.asarray(usage, float)[:, None]
    up = TP.rise(points_in(w, mins, price), 48 * np.asarray(mins, float), price["free"], titles or TP.odds(), spread(mins, age, price["spread"]), carry)
    return np.maximum(price["titles"] * up, floor)


GOOD = 0.25                # of the cap
STILL_YOUNG = 25, 28


def got_further(w, floor, age):
    """What a young man's later season is moved by: what he is said to be worth over the minimum, times how good that is, both up to GOOD. In full up to
    25, none from 28: past that the forecast came out no closer for it."""
    full, gone = STILL_YOUNG
    return np.clip(np.asarray(w, float) - floor, 0, GOOD) * np.minimum(w, GOOD) / GOOD * np.clip((gone - np.asarray(age, float)) / (gone - full), 0, 1)


def turned(w, by, floor, age):
    """The seasons after the next one, moved for good young players to what such men went on to be worth (`by`: forecast_fit.turned, one number a season,
    the first season's zero). They were kept too low there, the more so the further out."""
    return w + np.stack([c * got_further(w[:, h], floor, age) for h, c in enumerate(by)], 1)


def tree_inputs(b):
    """What the trees sort by: everything the lines are given, his level being his settled BPM and Savant value, and his weight."""
    b = b[[k for k in b.columns if not k.startswith(ALL)]].reset_index(drop=True)
    x = level_inputs(b)
    x["now"], x["pounds"] = (b.f_bp + b.f_rt) / 2, b.wt.astype(float)
    for k, v in minutes_inputs(b, x.now).items():
        if k not in x:
            x[k] = v
    return x


def steps(x, cuts):
    """Each input as the number of its cut points at or below it."""
    return np.array([np.searchsorted(c, x[k].values.astype(float), side="right") for k, c in cuts.items()], np.int64).T


_TREES = {}


def trees():
    """trees.json.gz: the cut points of every input ("line" last: what the lines say), and for each season ahead the trees end to end.
    A node is an input, a cut (go left when his step is at or below it), and how far on the right branch starts; the left one is next. Input
    255 is an end, and its answer is in `say`, in ten-thousandths of the cap."""
    if not _TREES:
        with gzip.open(TREES_FILE, "rt", encoding="utf-8") as f:
            t = json.load(f)
        raw = lambda q, kind: np.frombuffer(base64.b64decode(q), kind).astype(np.int64)  # noqa: E731
        _TREES.update(cuts={k: np.array(v) for k, v in t["cuts"].items()},
                      ahead=[{"starts": np.array(h["starts"]), "by": raw(h["by"], "u1"), "cut": raw(h["cut"], "u1"), "right": raw(h["right"], "<u2"), "say": raw(h["say"], "<i2")} for h in t["ahead"]])
    return _TREES


def like_him(b, w, forest):
    """What the trees say each season is worth, given what the lines said: players x seasons. That is read to nine places, so a man right on a
    cut point falls the same way here and in the second calculation (tools/savant-paid/deal.mjs)."""
    x, out = steps(tree_inputs(b), {k: c for k, c in forest["cuts"].items() if k != "line"}), []
    for h, t in enumerate(forest["ahead"]):
        z = np.c_[x, np.searchsorted(forest["cuts"]["line"], np.round(w[:, h], 9), side="right")]
        at_ = np.repeat(t["starts"][None], len(b), 0)
        who = np.arange(len(b))[:, None]
        while True:
            by = t["by"][at_]
            if (by == 255).all():
                break
            left = z[who, np.minimum(by, z.shape[1] - 1)] <= t["cut"][at_]
            at_ = np.where(by == 255, at_, np.where(left, at_ + 1, at_ + t["right"][at_]))
        out.append(t["say"][at_].mean(1) / 1e4)
    return np.array(out).T


def valued(b, lev, mins, model, floor, forest=None, unhurt=None):
    """What each season is worth as a share of the cap: the price, growth and aging, the players most like him, then titles in place of wins. What that
    last step added alone. And his minutes, with what the best keep of them past 30."""
    w, him = worth(lev, mins, model["price"], floor), b if unhurt is None else unhurt
    lev30, mins30 = ahead(at_thirty(b), model, None if unhurt is None else at_thirty(unhurt))
    faded = np.maximum(worth(lev30, mins30, model["price"], floor) - w, 0)
    grown = np.maximum(w + faded * np.array([given_back(b, c) for c in model["aging"]]).T + np.array([growth_inputs(him, w[:, h]) @ np.array(c) for h, c in enumerate(model["growth"])]).T, floor)
    both = np.maximum((1 - TOGETHER) * grown + TOGETHER * like_him(him, grown, forest or trees()), floor)
    on = stays_on(b, mins, mins30, np.array([given_back(b, c) for c in model["aging_minutes"]]).T)
    out = turned(crowned(both, on, b.age, carried(b.f_usg, b.f_ts), model["price"], floor), model["turned"], floor, b.age)
    return out, out - both, on


def pays(s):
    z = load("public", "contracts", "s", s + ".json")
    return sum(v[0] or 0 for v in z["players"].values()) / z["cap"]


def pricing(d, model):
    """a and the price of a point, from the last finished season: its league, forecast from the season before it, is worth
    what it was paid."""
    y = int(model["last_finished"][:4])
    b = whole_record(d[d.y < y], settled(d[d.y < y], only=y - 1), model["every"], season(y - 1))[0]
    lev, mins = ahead(b, model)
    point = PT.by_season()[season(y)][1]["price"]
    a = (pays(season(y)) - point * FULL * float((mins[:, 0] * lev[:, 0]).sum())) / float(mins[:, 0].sum())
    return {"a": a, "point": point, "season": season(y), "free": TP.market()["points"], "load": TP.market()["load"], "titles": TP.market()["price"]}


SHOWN = ("sh3", "sh2", "ft", "a3", "usg", "ast", "tov75", "oreb", "dreb", "stl", "blk", "onoff", "mpg")


def stamp():
    """Which night's stats these are (savant-current.json's own time), so a check knows whether the two files belong together."""
    return load("public", "savant-current.json")["generated"]


def cap_ahead(ids, s):
    """The cap the next season's dollars are shown at: the set figure, or the league's latest projection, as the contract files have it."""
    for i in ids:
        f = os.path.join(ROOT, "public", "contracts", "p", f"{i}.json")
        for q in (load(f).get("years") or []) if os.path.exists(f) else []:
            if q["season"] == s and q.get("cap_set"):
                return {"season": s, "cap": q["cap"], "set": True}
            if q["season"] == s and q.get("share_projected"):
                return {"season": s, "cap": q["share_projected"]["cap"], "set": False}
    raise ValueError(f"no salary cap on file for {s}")


def caps_ahead(cap, s):
    """The cap in each season forecast: the next one as cap_ahead has it, then the same rate of growth every year after it."""
    now = load("public", "contracts", "s", s + ".json")["cap"]
    grow = cap["cap"] / now
    return [round(cap["cap"] * grow ** h) for h in range(AHEAD)], round(grow - 1, 5)


def gone(why):
    """{id: the day he is due back} for men out for the season: due back after the last game on the schedule. Not a forecast of who
    gets hurt (nobody's missed games are forecast): his team has said so. What is left of this season is pay and no play for him."""
    games = load("pipeline", "basketball", "contract_value", "schedule.json").get("games") or []
    last = max((g[1] for g in games), default=None)
    return {i: d for i, d in sorted(why.get("back", {}).items()) if last and d > last}


def absences(f, i, y):
    """What the card says about the games he missed: [[first year of the season, why, games]] for each long absence in the last
    three seasons, and [None, "", games] for the short ones with the knee, back or Achilles when they come to 10 or more."""
    rows = [(q, f["seasons"].get(str(q), {}).get(str(i))) for q in (y, y - 1, y - 2)]
    out = [[q, WORDS[k], n] for q, v in rows if v and len(v) > 4 for k, n in v[4]]
    short = sum(v[2] for _, v in rows if v)
    return out + ([[None, "", short]] if short >= 10 else [])


def this_season(p, k):
    """How much of what this stat knows of him comes from the season under way, in percent. None when nothing does, from any season."""
    if k in TRUST:
        v = getattr(p, "now_" + k)
        return None if np.isnan(v) else round(100 * v)
    return round(100 * getattr(p, "n0_" + k) / getattr(p, "ev_" + k)) if getattr(p, "ev_" + k) > 0 else None


def main():
    model = json.load(open(MODEL, encoding="utf-8"))
    floor = load("public", "contract-value", "model.json")["floor"]
    d = cards()
    y = int(d.y.max())
    live = d[d.y == y]
    part = min(float(live.G.median()) / 82, 1.0)
    price = model["price"]
    if part < 10 / 82:
        out = {"season": season(y), "wait": "fewer than 10 games"}
    else:
        contracts = load("public", "contracts", "s", season(y) + ".json")["players"]
        b = whole_record(d, settled(d, part, only=y), model["every"])[0]
        b = b[(b.ly == y) | b.id.astype(str).isin(contracts)].reset_index(drop=True)
        lev, mins = ahead(b, model)
        w, crown, mins = valued(b, lev, mins, model, floor)
        # what one thing is worth to him: the same forecast with only that thing changed
        same = {}
        same["age"] = b.assign(age=27.0, exp=b.exp - (b.age - 27))
        same["health"] = healthy(b)
        same["height"] = b.assign(ht=b.groupby("pos").ht.transform("mean"))
        same["playoffs"] = b.assign(po=0.0)
        same["draft"] = b.assign(lp=np.log(30) - 3.2)
        usual = {k: at_ + by * b.f_bp for k, (at_, by) in BOX.items()}
        usual |= {f"t{h}_onoff": usual["f_onoff"] for h in range(1, AHEAD + 1)}
        same["floor"] = b.assign(**{k: np.where(b.rapm_own, v, b[k]) for k, v in usual.items()})
        same = {k: valued(v, *ahead(v, model), model, floor)[0] for k, v in same.items()}
        r = lambda v, n=4: [round(float(q), n) for q in v]  # noqa: E731
        # and with injuries off: as if he had not lost a game hurt in the last three seasons, and was not coming back from a tear
        whole = whole_record(d, settled(d, part, only=y, unhurt=True), model["every"])[0].set_index("id").loc[b.id].reset_index()
        lev_, mins_ = ahead(healthy(b), model, whole)
        w_, _, mins_ = valued(healthy(b), lev_, mins_, model, floor, unhurt=whole)
        why = load("pipeline", "basketball", "contract_value", "injuries.json")
        players, lost = {}, lost_one(b, lev[:, 0])
        for i, p in enumerate(b.itertuples()):
            o = {"w": r(w[i]), "l": r(lev[i], 2), "m": r(mins[i] * 48, 1), "age": round(float(p.age), 1), "pick": int(p.pick) if p.pick > 0 else None}
            o["if"] = {**{k: r(w[i] - v[i]) for k, v in same.items()}, "titles": r(crown[i])}
            out_ = absences(why, p.id, y)
            if out_:
                o["out"] = out_
            # how much of him is his own play: the rest is still the average at his position (Savant value's settling point)
            o["own"] = round(100 * float(p.ev_rt / (p.ev_rt + LOOK["rt"][3])))
            # `n`: minutes a game this season with the games he lost hurt played
            o["well"] = {"w": r(w_[i]), "m": r(mins_[i] * 48, 1), "n": round(float(whole.due[i]), 2)}
            if lost[i]:
                o["lost"] = 1
            if p.rep > 0:
                o["rep"] = r([p.hurt0, p.hurt1, p.hurt2], 2)
            if p.torn > 0:
                o["torn"] = [why["torn"][str(y)][str(p.id)], round(float(p.torn), 3)]
            o["s"] = [[round(float(getattr(p, ("t1_" if k in TRUST else "f_") + k) + getattr(p, "mu_" + k)), 3), round(float(getattr(p, "mu_" + k)), 3), this_season(p, k)] for k in SHOWN]
            players[str(p.id)] = o
        cap = cap_ahead(contracts, season(y + 1))
        caps, grow = caps_ahead(cap, season(y))
        out = {"season": season(y), "games": round(part * 82), "from": season(y + 1), "made_from": stamp(), "cap": cap, "caps": caps, "grow": grow, "price": {k: round(v, 7) if isinstance(v, float) else v for k, v in price.items()},
               "stats": SHOWN, "range": model["range"], "each": model["each"], "news": model["news"], "lost": model["lost"], "well": model["well"], "leans": model["leans"], "moves": model["moves"], "terms": TERMS.terms(season(y)), "gone": gone(why), "tested": model["tested"],
               "after": {k: v for k, v in model["recovery"].items() if any(k == a[1] for p in players.values() for a in p.get("out", []))}, "players": players}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(out, separators=(",", ":"), ensure_ascii=False) + "\n")
    return out


if __name__ == "__main__":
    o = main()
    print(f"forecast: {len(o.get('players') or {})} players from {o['season']}, {os.path.getsize(OUT):,} bytes")
