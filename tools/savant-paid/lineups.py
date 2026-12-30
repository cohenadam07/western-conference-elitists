#!/usr/bin/env python3
"""The second calculation of how good a player is, points per 100 possessions: his box score, and what his lineups did beyond it.

pipeline/basketball/contract_value/mix.py boils each season's lineups down to one table of men by men and solves that. This keeps every
stretch of play as its own two rows, takes what the ten men's box scores said off each row's points, and walks to the answer by
conjugate gradients, so the two share only the published files and the settings written in mix.json, past.json and here. The luck on
twos away from the rim is on file by man (twos.json, counted a second time by twos.mjs): half of it comes out before defense is read. Centers
get what opponents shot at them on top.

    rating(season)    {id: [box score, lineups beyond it, box score this season alone, lineups this season alone]}
"""
import gzip
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, "..", "..", "public")
SET = os.path.join(HERE, "..", "..", "pipeline", "basketball", "contract_value")
HOLD = (10000, 6000)          # possessions of doubt before a man's lineups move him off his box score, with the ball and without
LONG = 6                      # seasons of lineups
BACK = 0.5                    # lineups: each season back counts half
FEW = 400                     # possessions of what his minutes a game say of him, in with his own
NEW = 800                     # possessions of a rookie's own forecast, in place of the 400
POOR = -1.0                   # what a man with nothing on file is taken for, each end
LEAN = 94                     # threes of league shooting in with his own
LUCK = 0.5                    # of opponents' luck on twos away from the rim, out of defense
GUARDED = 300                 # shots at the average center's in with a center's own; this season counts 1, the one before .5, then .25
_ROWS, _CARDS, _MAN = {}, {}, {}        # _MAN: a number for each id, in the order they turn up (a few ids are not numbers)


def name(y):
    return f"{y}-{(y + 1) % 100:02d}"


def cards(y):
    if not _CARDS:
        for f in ("savant-data.json", "savant-current.json"):
            with open(os.path.join(PUB, f), encoding="utf-8") as h:
                for s, x in json.load(h)["data"].items():
                    _CARDS[s] = {str(p["id"]): {k: c["season"] for k, c in p["m"].items() if isinstance(c, dict) and isinstance(c.get("season"), dict)} for p in x["players"]}
    return _CARDS.get(name(y), {})


def val(c, k, q="v"):
    return (c.get(k) or {}).get(q)


def said(y, rows):
    """{id: (possessions, minutes, games, [BPM on offense, BPM on defense, Savant value's rate])}, each less the league's; None where he has none. rows: that season's, from value.py."""
    raw = {}
    for r in rows:
        i = str(r["id"])
        if r.get("rate") is not None and r["poss"] and i in cards(y):
            c = cards(y)[i]
            raw[i] = (r["poss"], val(c, "minshare", "n") or 0, val(c, "avail", "n") or 0, [val(c, "obpm"), val(c, "dbpm"), r["rate"]])
    usual = []
    for k in range(3):
        have = [(x[0], x[3][k]) for x in raw.values() if x[3][k] is not None]
        usual.append(sum(n * v for n, v in have) / sum(n for n, _ in have))
    return {i: (n, m, g, [None if v is None else v - u for v, u in zip(x, usual)]) for i, (n, m, g, x) in raw.items()}


def by_minutes(table):
    """For each of the three, (level, slope): what a man's minutes a game say of him, a straight line through every finished season of 1,500 possessions."""
    lines = []
    with open(os.path.join(PUB, "savant-data.json"), encoding="utf-8") as h:
        last = max(int(s[:4]) for s in json.load(h)["data"])
    seen = [(m / g, x) for y in range(2000, last + 1) if cards(y) for n, m, g, x in table(y).values() if n >= 1500 and None not in x]
    for k in range(3):
        mx, my = (sum(q) / len(seen) for q in ([a for a, _ in seen], [x[k] for _, x in seen]))
        slope = sum((a - mx) * (x[k] - my) for a, x in seen) / sum((a - mx) ** 2 for a, _ in seen)
        lines.append((my - slope * mx, slope))
    return lines


def rookies(y):
    """{id: how good he should be, points per 100}: the season's first-year men, forecast before they played (rookies.json, worked out again by rookies.py here)."""
    with open(os.path.join(SET, "rookies.json"), encoding="utf-8") as h:
        x = json.load(h)["seasons"].get(name(y))
    return {i: v[0] for i, v in x["men"].items()} if x else {}


def box(y, start, looks, table, lines, k=None):
    """{id: (offense, defense)}: his box scores of this season and before, at what a point of each is worth to a lineup, with FEW possessions of what his minutes a game say.
    k: what offense and defense count for, given when a rookie's forecast is to stand in for that (NEW possessions of it)."""
    his, new = {}, rookies(y) if k else {}
    for back, w in enumerate(looks):
        for i, x in table(y - back).items():
            his.setdefault(i, []).append((w, x))
    out = {}
    for i, seasons in his.items():
        a_game = sum(w * m for w, (_, m, _, _) in seasons) / sum(w * g for w, (_, _, g, _) in seasons)
        said_of = []
        for j, (level, slope) in enumerate(lines):
            own = [(w * n, x[j]) for w, (n, _, _, x) in seasons if x[j] is not None]
            said_of.append((FEW * (level + slope * a_game) + sum(n * v for n, v in own)) / (FEW + sum(n for n, _ in own)))
        if i in new:
            # the forecast is one number: what is left of it after his minutes' three, split over offense, defense and (twice) the rate
            u = [level + slope * a_game for level, slope in lines]
            worth = [k[0] * start[0], k[1] * start[1], k[0] * start[2] + k[1] * start[3]]
            step = (new[i] - sum(a * b for a, b in zip(worth, u))) / (worth[0] + worth[1] + 2 * worth[2])
            w, (n, _, _, x) = seasons[0]
            said_of = [(NEW * (q + step * m) + (0 if v is None else w * n * v)) / (NEW + (0 if v is None else w * n)) for q, m, v in zip(u, (1, 1, 2), x)]
        o, d, r = said_of
        out[i] = (start[0] * o + start[2] * r, start[1] * d + start[3] * r)
    return out


def fouled(a):
    """What five men make at the line, counting a man as often as he is the one fouled (B611: not a fifth each)."""
    trips = [q[3] for q in a]
    return sum(t / sum(trips) * q[1] for t, q in zip(trips, a))


def stretches(y):
    """(men with the ball, men without it, possessions, points per 100 less the luck, home), one row a side of each stretch of a regular season."""
    if y in _ROWS:
        return _ROWS[y]
    tables = []
    for kind in ("stints", "games"):
        f = os.path.join(PUB, "bcs", "data", kind, name(y) + ".json.gz")
        if not os.path.exists(f):
            return _ROWS.setdefault(y, None)
        with gzip.open(f, "rt", encoding="utf-8") as h:
            t = json.load(h)
        tables.append([dict(zip(t["columns"], r)) for r in t["rows"]])
    regular = {g["gid"] for g in tables[1] if g["type"] == "RS"}
    use = [s for s in tables[0] if s["gid"] in regular and s["home5"] and s["away5"] and len(s["home5"]) == len(s["away5"]) == 5]
    all_of = lambda k: sum(s[side + k] or 0 for s in use for side in ("h_", "a_"))  # noqa: E731
    three, free = all_of("fg3m") / all_of("fg3a"), all_of("ftm") / all_of("fta")
    hand = {}
    for i, c in cards(y).items():
        tries = val(c, "tp3", "n") or 0
        ft = val(c, "ft")
        poss, line = val(c, "pts", "n") or 0, val(c, "ft", "n") or 0       # how often he is at the line: the man fouled shoots them, not all five in turn
        hand[i] = ((tries * (val(c, "tp3") or 0) / 100 + LEAN * three) / (tries + LEAN), free if ft is None else ft / 100, max(2, val(c, "tp3r") or 0), max(0.5, 100 * line / poss if poss else 0))
    ball, stop, n, pts, home = [], [], [], [], []
    for s in use:
        for side, us, them in (("h_", "home", "away"), ("a_", "away", "home")):
            p = s["poss_" + us] or 0
            if p > 0:
                five = s[us + "5"]
                a = [hand.get(str(i), (three, free, 2, 0.5)) for i in five]
                luck3 = (s[side + "fg3m"] or 0) - (s[side + "fg3a"] or 0) * sum(q[0] * q[2] for q in a) / sum(q[2] for q in a)
                luck1 = (s[side + "ftm"] or 0) - (s[side + "fta"] or 0) * fouled(a)
                ball.append([_MAN.setdefault(str(i), len(_MAN)) for i in five])
                stop.append([_MAN.setdefault(str(i), len(_MAN)) for i in s[them + "5"]])
                n.append(p)
                pts.append(100 * ((s["pts_" + us] or 0) - 3 * luck3 - luck1) / p)
                home.append(1.0 if us == "home" else -1.0)
    return _ROWS.setdefault(y, (np.array(ball, np.int32), np.array(stop, np.int32), np.array(n, float), np.array(pts), np.array(home)))


def luck(y):
    """One season of twos.json: {id: (points past usual with him on the floor, his side's, the other's)}, the home side's less the road's, and all of them."""
    for f in ("twos.json", "twos_now.json"):
        with open(os.path.join(SET, f), encoding="utf-8") as h:
            t = json.load(h)["seasons"].get(name(y))
        if t:
            return t["men"], t["home"], t["all"]
    return {}, 0.0, 0.0


def at_centers(y, rows_of, looks):
    """{id: points of FG% opponents shot under their usual against him, past the average center, held}: the centers of season y."""
    tables = []
    for back, w in enumerate(looks):
        f = os.path.join(PUB, "savant-ext", "s", name(y - back) + ".json")
        x = json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {"keys": []}
        if "dfgall" in x["keys"]:
            tables.append((w, x["keys"].index("dfgall"), x["players"]))
    said_ = {}
    for r in rows_of(name(y)):
        if r["pos"] == "Center" and r["poss"]:
            lines = [(w, p[str(r["id"])]["season"][k]) for w, k, p in tables if len((p.get(str(r["id"])) or {}).get("season") or []) > k]
            lines = [(w * c[1], c[0]) for w, c in lines if c and c[0] is not None and c[1]]
            if lines:
                n = sum(a for a, _ in lines)
                said_[str(r["id"])] = (n, sum(a * v for a, v in lines) / n)
    every = sum(n for n, _ in said_.values())
    mean = sum(n * v for n, v in said_.values()) / every if every else 0.0
    return {i: (mean - v) * n / (n + GUARDED) for i, (n, v) in said_.items()}


def beyond(years, base):
    """{id: (offense, defense)}: what each man's lineups did past what the ten box scores said, held toward nothing. Each season keeps its own level and home edge.
    Solved twice: on the points as scored, for offense, and with the luck on twos out, for defense."""
    got = [(BACK ** k, stretches(y)) for k, y in enumerate(years)]
    got = [(w, x) for w, x in got if x]
    men = np.unique(np.concatenate([np.r_[x[0].ravel(), x[1].ravel()] for _, x in got]))
    names = list(_MAN)
    ids = {names[i]: k for k, i in enumerate(men)}
    m, seasons = len(ids), len(got)
    at = np.concatenate([np.c_[np.searchsorted(men, x[0]), m + np.searchsorted(men, x[1])] for _, x in got])
    which = np.concatenate([np.full(len(x[2]), 2 * m + k) for k, (_, x) in enumerate(got)])
    home = np.concatenate([x[4] for _, x in got])
    w = np.concatenate([k * x[2] for k, x in got])
    sign = np.r_[np.ones(5), -np.ones(5)]
    know = np.array([base.get(i, (POOR * START[0] + 2 * POOR * START[2], POOR * START[1] + 2 * POOR * START[3])) for i in ids])
    left = np.concatenate([x[3] for _, x in got]) - (np.r_[know[:, 0], know[:, 1]][at] * sign).sum(1)
    hold = np.r_[np.full(m, float(HOLD[0])), np.full(m, float(HOLD[1])), np.zeros(2 * seasons)]
    size = 2 * m + 2 * seasons

    def forward(b):
        return (b[at] * sign).sum(1) + b[which] + home * b[which + seasons]

    def back(r):
        out = np.bincount(at.ravel(), (r[:, None] * sign).ravel(), size)
        return out + np.bincount(which, r, size) + np.bincount(which + seasons, r * home, size)

    lucky = np.zeros(size)
    for k, (part, _) in enumerate(got):
        his, at_home, every = luck([y for y in years if stretches(y)][k])
        for i, (own, theirs) in his.items():
            if i in ids:
                lucky[ids[i]] += part * own
                lucky[m + ids[i]] -= part * theirs
        lucky[2 * m + k], lucky[2 * m + seasons + k] = part * every, part * at_home

    scale = 1 / (hold + np.bincount(at.ravel(), np.repeat(w, 10), size) + np.bincount(which, w, size) + np.bincount(which + seasons, w, size))
    def walk(r):
        b, r = np.zeros(size), r.copy()
        z = scale * r
        p, was, stop = z.copy(), r @ z, 1e-22 * (r @ (scale * r))
        for _ in range(3000):
            q = back(w * forward(p)) + hold * p
            step = was / (p @ q)
            b += step * p
            r -= step * q
            z = scale * r
            now = r @ z
            if now < stop:
                return b
            p, was = z + now / was * p, now
        raise SystemExit("lineups.py: the lineups did not settle")

    pull = back(w * left)
    ball, stops = walk(pull), walk(pull - LUCK * 100 * lucky)
    return {i: (ball[k], stops[m + k]) for i, k in ids.items()}


START = None


def rating(season, rows_of):
    """rows_of(season name): value.py's rows with the rate worked out."""
    global START
    load = lambda f: json.load(open(os.path.join(SET, f), encoding="utf-8"))  # noqa: E731
    m, y, kept = load("mix.json"), int(season[:4]), {}
    START, k = m["start"], (m["weights"]["off"], m["weights"]["def"])

    def table(t):
        if t not in kept:
            kept[t] = said(t, rows_of(name(t)))
        return kept[t]

    lines = by_minutes(table)

    def both(years, looks):
        b = box(y, START, looks, table, lines, k if len(years) > 1 else None)       # this season alone has no forecast in it
        more = beyond(years, b)
        guards = at_centers(y, rows_of, (1, 0.5, 0.25) if len(years) > 1 else (1,))
        low = (POOR * (START[0] + 2 * START[2]), POOR * (START[1] + 2 * START[3]))
        return {i: (sum(a * x for a, x in zip(k, b.get(i, low))), sum(a * x for a, x in zip(k, v)) + m["weights"]["saves"] * guards.get(i, 0.0)) for i, v in more.items()}

    whole = both([t for t in range(y, y - LONG, -1) if t >= 2003], [1.0, *load("past.json")["rate"]])
    alone = both([y], [1.0])
    return {i: [*whole.get(i, (None, None)), *alone.get(i, (None, None))] for i in cards(y)}
