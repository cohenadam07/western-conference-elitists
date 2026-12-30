#!/usr/bin/env python3
"""
mix.py: how good a player is, in points per 100 possessions (writes contract_value/mix.json and
public/contract-value/court/<season>.json).

One number, in two steps, and two small ones (Adam, Dec 23, 2026: "lineup results over their baseline", so that nothing is counted twice):

  1. His box score. What BPM and Savant value say of him, offense and defense apart: this season and the three before it, an
     earlier possession counting less (past.json). A man with few possessions is held toward what men who play his minutes a game
     usually are, not toward a deep reserve: games missed say nothing of how good he is (Adam, Dec 23, 2026). Forecasts the same. A rookie is held toward
     what men with his college or overseas record, slot and age turned out to be, from the class of 2026-27 on (rookies.py).
  2. What his lineups did beyond it. Every stretch of play of this season and the five before is asked how far its score ran past
     what the box scores of its ten men said it would, and each man gets his share: a ridge regression on what is left over, held
     toward nothing (harder on offense, which is noisier), so a man moves off his box score only as far as his lineups can show. The
     shooting luck is taken out: threes and free throws count as what the men shooting them usually make (each of the five by how often he takes one:
     until Dec 30, 2026 free throws were shared evenly, so Giannis's own misses were read as his lineups' bad luck, B611), and on defense so does half of what
     opponents hit or missed on twos away from the rim (twos.py). Three seasons and one pull for both ends forecast no better on
     any of the tests below; the gain from six is small.
  3. For centers, how opponents shoot when he is the man defending the shot (the league's tracking, 2013-14 on, this season and the two before it).
     Neither a box score nor five men's results give one man all the credit for a rim nobody scores at.
  4. The share of his games he started: what his coach sees that the rest doesn't. Small.

Each is read as a distance from the average at his position that season. Until Dec 23, 2026 worth added six ratings up (Savant value,
BPM, RAPM on offense and on defense, starts, good teammates), which counted a box score three times and lineups twice, and let
a role player keep credit for his teammates. The one number forecasts teams and lineups better with half the parts.

What offense, defense, shots defended and starts count is learned on what came NEXT, never on pay: every team's net rating given its players' season
before, every player's on/off the season after (less what playing a lot flatters it), and every stretch of play the season
after, lineup against lineup, where a man can't hide behind his team's total. Each counts for as much as it is precise. Age,
position, how much he played and newcomers are held level, so a young player's growth is not credited to his stats. Then the whole
is set on Savant value's own spread, because the price of a point is a price of Savant value.

Tried and left out, each scored on seasons it had not seen. Dec 22, 2026: all 196 stats on file one at a time, closing minutes,
matchup difficulty, tracking defense, curves, pairs of stats, weights by position and by usage, a mark against men who live on
steals, boosted trees and a random-feature network. Dec 24 (Adam: "High end players need to be modeled separately. And different position
skillsets need to be weighted separately"): 18 versions of a rating of their own for the best players, and offense, defense, lineups and ten skills
weighted by position at five strengths. None forecast teams better on seasons it had not seen (a miss of 2.742 to 2.773 per 100 for the first, 2.78 to
2.84 for skills by position, against 2.740). What a star is worth beyond his points is in the price: title_price.py. Dec 23: a bonus for stars, passers or defensive anchors, a charge for being hunted
on defense, each stat of the box score fading at its own pace, and lineups counted less for men whose own number is shaky, who changed teams or who came back from a lost season. Dec 24 again (Adam: "keep looping until you figure out how to make it as accurate as possible"): credit moved away from men on good teams or beside a star (their
ratings hold up as well as anyone's when they leave), how much worse a team does without a man than his rating says, matchup difficulty, shots defended for forwards or for everyone.

  python3 pipeline/basketball/contract_value/mix.py FOLDER    FOLDER holds the Data Room's player_games files, 2003-04 on. Ten
                                                              minutes. Then: title_value.py, validate.py, build.py
  write(season)                                               the night's numbers for the page (gate.py), a few seconds
"""
import functools
import gzip
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402
import rookies  # noqa: E402
import twos  # noqa: E402

RATINGS = ("off", "def", "saves", "starts")
OTHERS = ("rate", "bpm", "orapm", "drapm")      # what it is scored against
ALL = RATINGS + OTHERS
MANY = len(ALL)
PULL = (10000, 6000)       # possessions a man's lineups are held toward his box score by, offense and defense (DARKO's published figures, tested here: main)
DECAY = 0.5                # a season back, in the lineups
SEASONS = 6
THIN = 400                 # possessions of what his minutes a game say of him, in with his own box scores
TWOS = 0.5                 # how much of opponents' luck on twos away from the rim comes out of a man's defense (twos.py)
SAVED, SAVES = 300, (1.0, 0.5, 0.25)      # shots defended a center is held toward the average center by, and what this season and the two before count
LOW = -1.0                 # each way, for a man with nothing on file
FEED = 2003                # the first season of lineups used
FIRST = 2005               # the first season with a price
ROLE = 0.0991              # what a point of minutes share flatters on/off by (Savant value's own gamma)
TEAM = 3.0                 # a team's season against one player's on/off, as in forecast_fit.py
LINEUPS = 1 / 1100         # a possession of a lineup against one player's on/off: how noisy each is (30,000 against 27)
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


@functools.lru_cache(None)
def shots_at(season):
    """{player id: (what opponents shot against their usual with him defending, in points of FG%, below it a minus; how many shots)}."""
    f = os.path.join(F.ROOT, "public", "savant-ext", "s", season + ".json")
    x = F.load("public", "savant-ext", "s", season + ".json") if os.path.exists(f) else {"keys": [], "players": {}}
    if "dfgall" not in x["keys"]:
        return {}
    k = x["keys"].index("dfgall")
    got = {int(i): p["season"][k][:2] for i, p in x["players"].items() if i.isdigit() and len(p.get("season") or []) > k and p["season"][k]}
    return {i: (float(v), float(n)) for i, (v, n) in got.items() if v is not None and n}


def saved(y, weights=SAVES):
    """{id: points of FG% opponents shoot under their usual with him defending, past the average center}: centers only, held toward that average by SAVED shots."""
    d = everyone()
    men, top, n = [int(i) for i in d.id[(d.y == y) & (d.pos == "Center")]], {}, {}
    for h, w in enumerate(weights):
        at = shots_at(F.season(y - h))
        for i in men:
            if i in at:
                top[i], n[i] = top.get(i, 0) + w * at[i][1] * at[i][0], n.get(i, 0) + w * at[i][1]
    if not n:
        return {}
    usual = sum(top.values()) / sum(n.values())
    return {i: -(top[i] - usual * n[i]) / (n[i] + SAVED) for i in n}


@functools.lru_cache(None)
def everyone():
    d = F.cards()
    return d.assign(bpm=d.bp)[d.poss > 0].reset_index(drop=True)


@functools.lru_cache(4)
def lineups(y):
    """[(game, "RS" or "PO", possessions, points per 100 the home five won by, home five, away five)]"""
    folder = os.path.join(F.ROOT, "public", "bcs", "data")
    with gzip.open(os.path.join(folder, "stints", F.season(y) + ".json.gz"), "rt", encoding="utf-8") as h:
        t = json.load(h)
    with gzip.open(os.path.join(folder, "games", F.season(y) + ".json.gz"), "rt", encoding="utf-8") as h:
        g = json.load(h)
    c, k = {q: i for i, q in enumerate(t["columns"])}, {q: i for i, q in enumerate(g["columns"])}
    kind, out = {r[k["gid"]]: r[k["type"]] for r in g["rows"]}, []
    for r in t["rows"]:
        ph, pa, h5, a5 = r[c["poss_home"]] or 0, r[c["poss_away"]] or 0, r[c["home5"]] or [], r[c["away5"]] or []
        if ph and pa and len(h5) == len(a5) == 5 and kind.get(r[c["gid"]]) in ("RS", "PO"):
            out.append((r[c["gid"]], kind[r[c["gid"]]], (ph + pa) / 2, 100 * (r[c["pts_home"]] / ph - r[c["pts_away"]] / pa), h5, a5))
    return out


@functools.lru_cache(None)
def book():
    """{season: {id: (BPM on offense, on defense, 3P%, threes tried, FT%, threes as % of his shots, minutes, games, free throws tried)}}, off the cards."""
    out = {}
    for file in ("savant-data.json", "savant-current.json"):
        for s, x in F.load("public", file)["data"].items():
            if int(s[:4]) >= FEED - 3:
                get = lambda p, k, q="v": ((p["m"].get(k) or {}).get("season") or {}).get(q)  # noqa: E731
                out[int(s[:4])] = {int(p["id"]): (get(p, "obpm"), get(p, "dbpm"), get(p, "tp3"), get(p, "tp3", "n") or 0, get(p, "ft"), get(p, "tp3r"),
                                                    get(p, "minshare", "n") or 0, get(p, "avail", "n") or 0, get(p, "ft", "n") or 0)
                                   for p in x["players"] if str(p["id"]).isdigit()}
    return out


@functools.lru_cache(None)
def seen():
    """{(id, season): (possessions, Savant value's rate)}"""
    d = everyone()
    return {(int(i), int(y)): (float(n), float(r)) for i, y, n, r in zip(d.id, d.y, d.poss, d.rate)}


@functools.lru_cache(None)
def raw(y):
    """{id: [possessions, minutes, games, BPM on offense, on defense, Savant value's rate]}: each rating against the league that season; None where it has none."""
    ids = [i for i in book().get(y, {}) if (i, y) in seen()]
    n = np.array([seen()[i, y][0] for i in ids])
    x = np.array([[book()[y][i][0], book()[y][i][1], seen()[i, y][1]] for i in ids], float)
    have = np.where(np.isnan(x), 0, n[:, None])
    x = x - (np.nan_to_num(x) * have).sum(0) / have.sum(0)
    return {i: np.r_[m, book()[y][i][6:8], v] for i, m, v in zip(ids, n, x)}


@functools.lru_cache(None)
def usual():
    """What a man's minutes a game say of him before his box score does: [[level, for each minute a game], ...] for the three ratings, from
    every finished season of 1,500 possessions or more (the one under way would move every past season's rating a hair each night).
    How many games he played says nothing here."""
    done = [int(s[:4]) for s in F.load("public", "savant-data.json")["data"]]
    v = np.array([r for y in book() if y in done for r in raw(y).values() if r[0] >= 1500 and not np.isnan(r).any()])
    x = np.c_[np.ones(len(v)), v[:, 1] / v[:, 2]]
    return np.linalg.solve(x.T @ x, x.T @ v[:, 3:]).T


def parts_worth():
    """What a point of each of the three raw ratings (BPM on offense, on defense, Savant value's rate) adds to his box score."""
    m = F.load("pipeline", "basketball", "contract_value", "mix.json")
    (oo, dd, os_, ds), w = m["start"], m["weights"]
    return np.array([w["off"] * oo, w["def"] * dd, w["off"] * os_ + w["def"] * ds])


def baseline(y, weights, ahead=False):
    """{id: [BPM on offense, on defense, Savant value's rate]} over this season and the ones before it, `weights` a possession, with THIN possessions
    of what men who play his minutes a game usually are. ahead: a rookie gets rookies.HOLD possessions of his own forecast instead (rookies.py), spread over the
    three as evenly as they count."""
    out = {}
    for h, w in enumerate(weights):
        for i, v in raw(y - h).items() if y - h in book() else ():
            a = out.setdefault(i, np.zeros(8))
            has = ~np.isnan(v[3:])
            a[:2] += w * v[1:3]
            a[2:5] += w * v[0] * np.nan_to_num(v[3:])
            a[5:] += w * v[0] * has
    first = rookies.men(F.season(y)) if ahead and y >= rookies.SINCE else {}
    k = parts_worth() if first else None

    def own(i, a):
        his = usual() @ [1, a[0] / a[1]]
        n = THIN
        if i in first:
            n, his = rookies.HOLD, his + (first[i] - his @ k) / (k @ [1, 1, 2]) * np.array([1, 1, 2])
        return (a[2:5] + n * his) / (a[5:] + n)
    return {i: own(i, a) for i, a in out.items() if a[1] > 0}


def line(on):
    """What a five makes at the line: each man's FT% (the second number) by how often he is there (the fourth). The man fouled shoots them; a fifth each is wrong (B611)."""
    return sum(m[1] * m[3] for m in on) / sum(m[3] for m in on)


@functools.lru_cache(8)
def five(y):
    """One regular season's lineups as normal equations over its men (offense first, then defense), the home edge and the league's own
    level taken out: (ids, matrix, right side, the right side for defense). Threes and free throws are counted at what the five on the floor
    usually make, each by how often he shoots one; the second right side has TWOS of the luck on twos away from the rim out as well."""
    f = os.path.join(F.ROOT, "public", "bcs", "data", "stints", F.season(y) + ".json.gz")
    if not os.path.exists(f):
        return None
    with gzip.open(f, "rt", encoding="utf-8") as h:
        t = json.load(h)
    with gzip.open(f.replace("stints", "games"), "rt", encoding="utf-8") as h:
        g = json.load(h)
    c, k = {q: i for i, q in enumerate(t["columns"])}, {q: i for i, q in enumerate(g["columns"])}
    regular = {r[k["gid"]] for r in g["rows"] if r[k["type"]] == "RS"}
    rows = [r for r in t["rows"] if r[c["gid"]] in regular and len(r[c["home5"]] or []) == 5 and len(r[c["away5"]] or []) == 5]
    add = lambda q: sum((r[c["h_" + q]] or 0) + (r[c["a_" + q]] or 0) for r in rows)  # noqa: E731
    three, free = add("fg3m") / add("fg3a"), add("ftm") / add("fta")
    men = {i: (((v[2] or 0) / 100 * v[3] + 94 * three) / (v[3] + 94), free if v[4] is None else v[4] / 100, max(v[5] or 0, 2),
               max(100 * v[8] / seen()[i, y][0] if (i, y) in seen() else 0, 0.5)) for i, v in book()[y].items()}
    spot = {}
    for r in rows:
        for i in (*r[c["home5"]], *r[c["away5"]]):
            spot.setdefault(i, len(spot))
    n, size, at, home, many, scored = len(spot), 2 * len(spot) + 2, [], [], [], []
    for r in rows:
        for side, us, them, here in (("h", "home", "away", 1), ("a", "away", "home", -1)):
            p = r[c["poss_" + us]] or 0
            if p <= 0:
                continue
            on = [men.get(i, (three, free, 2, 0.5)) for i in r[c[us + "5"]]]
            usual = sum(m[0] * m[2] for m in on) / sum(m[2] for m in on)
            pts = (r[c["pts_" + us]] or 0) - 3 * ((r[c[side + "_fg3m"]] or 0) - usual * (r[c[side + "_fg3a"]] or 0)) \
                - ((r[c[side + "_ftm"]] or 0) - line(on) * (r[c[side + "_fta"]] or 0))
            at.append([spot[i] for i in r[c[us + "5"]]] + [n + spot[i] for i in r[c[them + "5"]]] + [2 * n, 2 * n + 1])
            home.append(here)
            many.append(p)
            scored.append(100 * pts)
    at, sign = np.array(at), np.tile(np.r_[np.ones(5), -np.ones(5), 0, 1], (len(at), 1))
    sign[:, 10] = home
    a = np.bincount((at[:, :, None] * size + at[:, None, :]).ravel(), (np.array(many)[:, None, None] * sign[:, :, None] * sign[:, None, :]).ravel(), size * size).reshape(size, size)
    b = np.bincount(at.ravel(), (np.array(scored)[:, None] * sign).ravel(), size)
    z, w = a[:2 * n, 2 * n:], np.linalg.inv(a[2 * n:, 2 * n:])
    t = twos.load().get(F.season(y)) or {"men": {}, "home": 0, "all": 0}
    his = np.array([t["men"].get(str(i), (0, 0)) for i in spot], float).reshape(-1, 2)
    c = b - TWOS * 100 * np.r_[his[:, 0], -his[:, 1], t["home"], t["all"]]
    return list(spot), a[:2 * n, :2 * n] - z @ w @ z.T, *(q[:2 * n] - z @ w @ q[2 * n:] for q in (b, c))


@functools.lru_cache(None)
def fives():
    """Every season's five(), three at a time."""
    years = range(FEED, max(book()) + 1)
    with ProcessPoolExecutor(3) as pool:
        return dict(zip(years, pool.map(five, years)))


def looks():
    return (1.0, *F.load("pipeline", "basketball", "contract_value", "past.json")["rate"])


def starts_from():
    """What a point of each box score is worth to a lineup: [BPM on offense, on defense, Savant value on offense, on defense]."""
    a, b = np.zeros((4, 4)), np.zeros(4)
    for y, s in fives().items():
        if s and y < max(book()):
            b1 = baseline(y, (1.0,))
            v = np.array([b1.get(i, (LOW, LOW, 2 * LOW)) for i in s[0]])
            o = np.zeros(len(v))
            f = np.c_[np.r_[v[:, 0], o], np.r_[o, v[:, 1]], np.r_[v[:, 2], o], np.r_[o, v[:, 2]]]
            a, b = a + f.T @ s[1] @ f, b + f.T @ s[2]
    return np.linalg.solve(a, b)


def lifted(y, start, seasons=SEASONS, weights=None, pull=PULL, got=None):
    """{id: [box score on offense, on defense, what his lineups did beyond it on offense, on defense]}, points per 100, as of season y.
    Offense is read off the points as scored, defense off the points less some of the opponents' luck (five)."""
    use = [(DECAY ** h, (got or fives())[y - h]) for h in range(seasons) if y - h >= FEED]
    use = [(w, s) for w, s in use if s]
    if not use:
        return {}
    ids = sorted({i for _, s in use for i in s[0]}, key=str)
    spot, n = {i: k for k, i in enumerate(ids)}, len(ids)
    a, b = np.zeros((2 * n, 2 * n)), np.zeros((2 * n, 2))
    for w, (men, m, *r) in use:
        k = np.array([spot[i] for i in men])
        k = np.r_[k, n + k]
        a[np.ix_(k, k)] += w * m
        b[k] += w * np.column_stack(r)
    v = baseline(y, weights or looks(), weights is None)       # this season alone is what he did: no forecast in it
    v = np.array([v.get(i, (LOW, LOW, 2 * LOW)) for i in ids])
    box = np.r_[start[0] * v[:, 0] + start[2] * v[:, 2], start[1] * v[:, 1] + start[3] * v[:, 2]]
    more = np.linalg.solve(a + np.diag(np.repeat(np.array(pull, float), n)), b - (a @ box)[:, None])
    return {i: np.r_[box[[k, n + k]], more[k, 0], more[n + k, 1]] for i, k in spot.items() if i in book().get(y, {})}


def court(season):
    """{player id: [box score, what his lineups did beyond it (for a center, and what shots he defended add), % of games started, the first two
    again from this season alone, and how much of the offense he carries (carries)]}. Ratings are points per 100 at what offense, defense and shots
    defended count for. None where there is none.
    Nine decimals: at seven, the rounding alone moved a star's worth by up to $2 (Jokic, Dec 26, 2026)."""
    y, m = int(season[:4]), F.load("pipeline", "basketball", "contract_value", "mix.json")
    ids = players("savant-current.json").get(season) or players("savant-data.json")[season]
    got = {q: five(q) for q in range(max(y - SEASONS + 1, FEED), y + 1)}
    k, st = np.array([m["weights"]["off"], m["weights"]["def"]]), started(season)
    say = lambda v, s: [None, None] if v is None else [round(float(v[:2] @ k), 9), round(float(v[2:] @ k + m["weights"]["saves"] * s), 9)]  # noqa: E731
    whole, alone = lifted(y, m["start"], got=got), lifted(y, m["start"], 1, (1.0,), got=got)
    s, now, use = saved(y), saved(y, (1.0,)), carries(y)
    return {str(i): [*say(whole.get(i), s.get(i, 0)), None if st.get(i) is None else round(float(st[i]), 2), *say(alone.get(i), now.get(i, 0)), use.get(int(i), 0.0)] for i in ids}


def carries(y):
    """{player id: how much more of his team's offense he uses than the average at his position, in points of usage, as far as his shooting earns it
    (forecast.carried)}. Both are settled the way the forecast settles them: a season back counts a quarter of the one after it for usage and half for true
    shooting, and 219 possessions and 266 attempts at the average are mixed in. Not in his rating: title_price.py uses it."""
    d = everyone()
    last = y == int(d.y.max())
    part = min(float(d[d.y == y].G.median()) / 82, 1.0) if last else 1.0
    b = F.settled(d[d.y <= y], part, only=y)
    return {int(i): round(float(u), 6) for i, u in zip(b.id, F.carried(b.f_usg, b.f_ts))}


def write(season):
    folder = os.path.join(F.ROOT, "public", "contract-value", "court")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, season + ".json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(court(season), separators=(",", ":")) + "\n")


def centred(d, x):
    """Each column as a distance from the average at his position that season, every possession counted; 0 where there is none."""
    for k in x.columns:
        g = pd.DataFrame({"y": d.y, "pos": d.pos, "v": x[k] * d.poss, "n": d.poss.where(x[k].notna())}).groupby(["y", "pos"])[["v", "n"]].transform("sum")
        x[k] = (x[k] - g.v / g.n.where(g.n > 0)).fillna(0)
    return x


def ratings(d, start, got=None):
    """What worth reads, then what it is scored against. Each as a distance from the average at his position that season (possessions count); 0 when he has none."""
    d = d.reset_index(drop=True)
    now = {int(y): lifted(int(y), start, got=got) for y in d.y.unique()}
    v = np.array([now[y].get(i, np.full(4, np.nan)) for i, y in zip(d.id.astype(int), d.y.astype(int))])
    x = pd.DataFrame({"off": v[:, 0] + v[:, 2], "def": v[:, 1] + v[:, 3]})
    guards = {int(y): saved(int(y)) for y in d.y.unique()}
    x["saves"] = [guards[y].get(i, 0.0) for i, y in zip(d.id.astype(int), d.y.astype(int))]
    x["starts"] = [started(F.season(int(y))).get(int(i), np.nan) for i, y in zip(d.id, d.y)]
    x["rate"], x["bpm"] = d.rate, pd.to_numeric(d.bpm)
    x["orapm"], x["drapm"] = F.rapm(d.id.values, d.y.values)[:, :2].T
    return centred(d, x)


def spread(v, w):
    return float(np.sqrt(np.average((v - np.average(v, weights=w)) ** 2, weights=w)))


def level(d):
    """What is held level while the ratings are learned."""
    a, p = d.age.fillna(27).values, d.poss.values
    x = [(a - 27) / 4, np.maximum(23 - a, 0) / 2, np.maximum(a - 30, 0) / 3, np.maximum(a - 34, 0) / 3]
    x += [(d.pos == q).values.astype(float) for q in F.POSITIONS] + [np.minimum(p / 1000, 1), np.minimum(p / 3000, 1), np.log(p + 200) - 8]
    return np.column_stack(x)


def stints(job):
    """One season's lineups as normal equations: points per 100 one five beat the other by, on what the ten men's season before
    said of them, the home edge taken out."""
    y, men = job
    rows, blank = [r for r in lineups(y) if r[1] == "RS"], men[None]
    a = np.array([np.r_[sum(men.get(i, blank) for i in h) - sum(men.get(i, blank) for i in w), m, 1] for _, _, _, m, h, w in rows])
    a = (a * np.array([r[2] for r in rows])[:, None]).T @ a
    return y, (a - np.outer(a[-1], a[-1]) / a[-1, -1])[:-1, :-1]


class Mix:
    def __init__(s, d, net, mins, start):
        d = d[d.poss > 0].reset_index(drop=True)
        x = ratings(d, start)
        use = (d.poss > 1000).values
        s.sd = x[use].std().where(lambda q: q > 0, 1.0).values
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
        z, new = np.c_[x, np.zeros(len(x))], np.eye(x.shape[1] + 1)[-1]
        men = {y: {None: new, **{int(i): z[k] for i, k in zip(d.id[g], g)}} for y, g in d.groupby("y").groups.items()}
        with ProcessPoolExecutor(3) as pool:
            s.lines = dict(pool.map(stints, [(t, men[t - 1]) for t in s.seasons if t >= FIRST]))

    def fit(s, seasons, only=RATINGS):
        p, t = np.isin(s.year, seasons), np.isin(s.ty, seasons)
        j = [i for i in range(s.x.shape[1]) if i >= MANY or ALL[i] in only]
        x, a = s.x[p][:, j], s.a[t][:, j]
        c, r = np.zeros(s.x.shape[1]), LINEUPS * sum(s.lines[q] for q in seasons if q in s.lines)
        c[j] = np.linalg.solve((x * s.w[p, None]).T @ x + TEAM * a.T @ a + r[np.ix_(j, j)] + np.diag(s.hold[j]),
                               (x * s.w[p, None]).T @ s.y[p] + TEAM * a.T @ s.net[t] + r[j, -1])
        return c

    def test(s, only=RATINGS):
        """Every season from the ones before it: {season: (team miss squared, teams, on/off miss squared, weight, lineup miss squared)}."""
        out = {}
        for t in s.seasons[LEARN:]:
            c, p, m = s.fit([q for q in s.seasons if q < t], only), s.year == t, s.ty == t
            r, b = s.lines[t], np.r_[c, -1]
            out[t] = (((s.net[m] - s.a[m] @ c) ** 2).sum(), m.sum(), (s.w[p] * (s.y[p] - s.x[p] @ c) ** 2).sum(), s.w[p].sum(), b @ r @ b)
        return out

    def weights(s, c):
        """On the ratings' own units, the whole set on the spread Savant value has."""
        k = c[:MANY] / s.sd
        big = ((s.d.poss > 1000) & (s.d.y >= FIRST)).values
        v, w = s.raw[big] @ c[:MANY], s.d.poss.values[big]
        k = k * spread(s.d.rate.values[big], w) / spread(v, w)
        return {n: round(float(q), 4) for n, q in zip(ALL, k) if q}


def main(folder):
    import company_check
    import forecast_fit as T
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    d = F.cards(until=F.season(last))
    d["bpm"] = d.bp
    start = [round(float(v), 4) for v in starts_from()]
    q = Mix(d, *T.teams(folder, last), start)
    miss = lambda r, i: round(float(np.sqrt(sum(v[i] for v in r.values()) / sum(v[i + 1] for v in r.values()))), 3)  # noqa: E731
    full = q.test()
    tests = {"seasons": len(full), "from": F.season(min(full)), "to": F.season(max(full)), "mix": {"team": miss(full, 0), "on_off": miss(full, 2)}}
    for name, only in (("rate", ("rate",)), ("bpm", ("bpm",)), ("rapm", ("orapm", "drapm")), ("before", OTHERS + ("starts",)),
                       *(("without_" + k, tuple(q for q in RATINGS if q != k)) for k in RATINGS)):
        r = q.test(only)
        tests[name] = {"team": miss(r, 0), "on_off": miss(r, 2), "mix_better": sum(bool(full[t][0] < r[t][0]) for t in full),
                       "lineups_better": sum(bool(full[t][4] < r[t][4]) for t in full)}
    drop = np.array([q.fit([u for u in q.seasons if u != t])[:len(RATINGS)] for t in q.seasons])      # each season left out in turn
    c, n = q.fit(q.seasons), len(q.seasons)
    err = np.sqrt((n - 1) / n * ((drop - drop.mean(0)) ** 2).sum(0))
    out = {"note": "Built by pipeline/basketball/contract_value/mix.py; do not edit by hand.", "learned": [F.season(q.seasons[0]), F.season(last)],
           "player_seasons": int(len(q.y)), "team_seasons": int(len(q.net)), "start": start, "weights": q.weights(c),
           "sure": {k: round(float(a / b), 1) for k, a, b in zip(RATINGS, c, err)}, "tests": tests}
    out["off"] = company_check.off(out["weights"], start)
    with open(os.path.join(HERE, "mix.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(out, indent=1) + "\n")
    for y in range(FIRST, last + 2):
        write(F.season(y))
    print(json.dumps(out))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
