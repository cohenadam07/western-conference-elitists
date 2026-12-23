#!/usr/bin/env python3
"""The second calculation behind NBA Savant's Value tab: every per-$1M number and every worth, worked out again from the
same published files by code that shares nothing with public/savant-paid.js. check.mjs runs both and compares them.

Where the page's script is told what each stat is one by one, this file sorts them by how the source publishes them (a
rate per 75 possessions, a percentage of attempts...). The league's price per minute is solved here in closed form (the
page halves the gap), and Savant value comes from its own fitter in Python (tools/savant-value/value.py), not from
savant-value.js.

  python3 tools/savant-paid/second.py 2026-27 2015-16        one JSON object on stdout, by season
"""
import bisect
import gzip
import importlib.util
import json
import math
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, "..", "..", "public")

PER75 = """pts drv ast75 potast tov75 reb75 stl blk stk75 defl dunk75 pu_fga pu_3pa cs_3pa fbp75 ptov75 scp75 tch75 fct75
top75 elb75 post75 pnt75 pass75 secast75 ftast75 astpts75 ptsc75 pga75 scrast75 scrpts75 bsh75 bss75 pfd75 sfd75 and1_75
tovbp75 tovlb75 offf75 pb75 creb75 rebch75 rebdef75 box75 rimc75 cont75 cont3_75 offd75 chg75 lbr75 pf75 sfc75""".split()
PERCENT = """tp3 tp2 ft p3pt ppaint uast uast3 startp closep boom bust rimfreq rimfg pntfreq pntfg midfreq midfg c3rate
c3pct ab3pct blka pu_3p cs_3p ltc_freq wo3p op3p tg3p nxfg nfgx n3px pmr drvfg drvft drvpass drvast drvtov
astpass bshrej bshrs bssroll bsspop bssslip bssghost boxtm bsdhov bsdhun bsdhsw bsdsdrop bsdssw
bsdsbl""".split()
EACH = "dpt postpts elbpts drvpts".split()                                            # an average over n things
PER100_THINGS = "mtov msfl swr mhunt mhunt_faced mhunt_exp".split()
EFG_PERCENT = "shotmk pu_efg cs_efg ltc_efg".split()                            # eFG% points, 0 to 100: two points a make
UNDER_USUAL = "rim oppfg dfgall dfg3 dfg2 dfg10 dfg15".split()                        # below the usual is a save
PER100_POSS = "bpm obpm dbpm onoff onoffadj onoffo rapm1 orapm1 drapm1".split()
PER48 = "ws48 mi48".split()
PERGAME = "gmsc lev levo levd levob levsh levcr levrb levto".split()
TOTALS = "vorp tech wpa".split()
# play-by-play percentages, taken of what the box score counted: some old seasons are missing games' play-by-play
OF_BOX = {"trfreq": ("sample", "efg"), "ftrbl": ("sample", "avail"), "livetov": ("count", "tov75"), "stlint": ("count", "stl"),
          "blkret": ("count", "blk"), "ast_rim": ("count", "rimfg")}
# tracked in games that may be fewer than he played: whose sample says how many
ALSO = {"pu_efg": "pu_fga", "pu_3p": "pu_3pa", "cs_3p": "cs_3pa", "cs_efg": "cs_3pa", "postpts": "post75", "elbpts": "elb75", "astpass": "pass75",
        "boxtm": "box75", "dpt": "tch75", **{k: "drv" for k in "drvpts drvfg drvft drvpass drvast drvtov".split()}}
WIDTH = ("wo3p", "op3p", "tg3p")                   # threes by the closest defender: one table holds all three
ENDINGS = "drvpts drvfg drvft drvpass drvast drvtov".split()
NOT_NONE = {"postpts": "post75", "elbpts": "elb75", "boxtm": "box75", "stlint": "stl", "blkret": "blk", "ast_rim": "rimfg", "livetov": "tov75", "c3rate": "tp3a",
            **{k: "drv" for k in "drvpts drvft drvpass drvast drvtov".split()}}

# A blank percentage where the same feed did follow him means he had none of them.
FEED = {
    "tp3 tp3a": "tp3a", "p3pt tp2": "pts", "ft fta": "fta", "uast3": "uast", "rimfg pntfg midfg c3rate c3pct ab3pct ast_rim": "rimfreq", "livetov": "tov75",
    "closep": "stint", "trefg": "trfreq", "pu_3pa pu_efg pu_3p cs_3pa cs_3p cs_efg ltc_freq ltc_efg wo3p op3p tg3p": "pu_fga",
    "postpts": "post75", "elbpts": "elb75", "drvpts drvfg drvft drvpass drvast drvtov": "drv", "boxtm": "box75",
    "stlint": "stl", "blkret": "blk", "bsh75 bshrej bshrs": "bss75", "bss75 bssroll bsspop bssslip bssghost": "bsh75",
    "bsdhov bsdhun bsdhsw": "bsdsppp", "bsdsdrop bsdssw bsdsbl": "bsdhppp",
}
FEED = {k: f for ks, f in FEED.items() for k in ks.split()}


def read(*p):
    with open(os.path.join(PUB, *p), encoding="utf-8") as f:
        return json.load(f)


def ok(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


class Man:
    """One player's season line: value and sample of each stat, notes included."""

    def __init__(self, row, ext, keys):
        self.id, self.team, self.name = str(row["id"]), row.get("team"), row["name"]
        self.qualified = bool(row.get("qualified"))
        self.v, self.n, self.note = {}, {}, set()
        for k, w in row["m"].items():
            c = (w or {}).get("season") or {}
            self.put(k, c.get("v"), c.get("n"), c.get("note"))
        for k, c in zip(keys, (ext or {}).get("season") or []):
            if c:
                self.put(k, c[0], c[1], c[2] if len(c) > 2 else None)

    def put(self, k, v, n, note):
        self.v.pop(k, None), self.n.pop(k, None)
        if ok(v):
            self.v[k] = v
        if ok(n):
            self.n[k] = n
        if note:
            self.note.add(k)

    def both(self, k):
        return (self.v[k], self.n[k]) if k in self.v and k in self.n else None


def lower_is_better():
    """{stat: True when less of it is better}, from the pipeline's own lists (the page reads them out of its config)."""
    sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline", "basketball"))
    import ext_config
    import savant_config
    return {m["key"]: bool(m.get("lower")) for m in list(savant_config.METRICS) + list(ext_config.EXT_METRICS)}


def beside(men, dollars, pool, ranks):
    """"His regular stats": {stat: {id: [the middle of the men paid closest to him, his percentile among them, how many,
    his percentile among everybody]}}. Only qualified men on a full salary who have the stat are compared."""
    out = {}
    for k, less in lower_is_better().items():
        field = sorted((math.log(dollars[i]), i) for i in pool if i in men and men[i].qualified and k in men[i].v)
        got = {}
        for i, d in dollars.items():
            if i not in men or k not in men[i].v:
                continue
            if not ranks:
                got[i] = [None, None, 0, None]
                continue
            far = sorted((abs(x - math.log(d)), j) for x, j in field if j != i)
            near = [j for z, j in far if len(far) <= 40 or z <= far[39][0] + 1e-9]
            vals, everyone = sorted(men[j].v[k] for j in near), sorted(men[j].v[k] for _, j in far)
            n = len(vals)
            p, q = place(men[i].v[k], vals), place(men[i].v[k], everyone)
            got[i] = [(vals[(n - 1) // 2] + vals[n // 2]) / 2 if n >= 10 else None, p if p is None or not less else 100 - p, n,
                      q if q is None or not less else 100 - q]
        if got:
            out[k] = got
    return out


def count(q, k, avg):
    """How many of stat k he had, or None. avg carries the league's shooting and which stats anybody had."""
    if k not in avg["seen"] or k in q.note:
        return None
    x = q.both(k)
    if k in PER75:
        t = x and x[0] * x[1] / 75
    elif k in PERCENT:
        t = x and x[0] * x[1] / 100
    elif k in EACH:
        t = x and x[0] * x[1]
    elif k in PER100_THINGS:
        t = x and x[0] * x[1] / 100
    elif k in EFG_PERCENT:
        t = x and x[0] * x[1] / 50
    elif k == "xefg":
        t = x and x[0] * x[1] * 2
    elif k in UNDER_USUAL:
        t = x and -x[0] * x[1] / 100
    elif k in ("ts", "efg"):
        t = x and 2 * x[1] * (x[0] - avg[k])
    elif k in PER100_POSS or k == "onoffd":
        t = q.v[k] * q.n["pts"] / 100 * (-1 if k == "onoffd" else 1) if k in q.v and "pts" in q.n else None
    elif k in PER48:
        t = q.v[k] * q.n["minshare"] / 48 if k in q.v and "minshare" in q.n else None
    elif k == "q4sh":
        t = q.v[k] * q.n["minshare"] / 100 if k in q.v and "minshare" in q.n else None
    elif k in PERGAME:
        t = x and x[0] * x[1]
    elif k in OF_BOX or k == "trefg":
        how, b = OF_BOX.get(k, ("count", "trfreq"))
        whole = q.n.get(b) if how == "sample" else count(q, b, avg)
        t = q.v[k] / (50 if k == "trefg" else 100) * whole if k in q.v and whole is not None else None
    elif k in TOTALS:
        t = q.v.get(k)
    elif k in ("mpg", "avail", "tp3a", "fta", "selfcr"):
        t = q.n.get({"mpg": "minshare", "tp3a": "tp3", "fta": "ft"}.get(k, k))
    elif k == "usg":
        a, b = q.n.get("ts"), count(q, "tov75", avg)
        t = a + b if a is not None and b is not None else None
    elif k == "asttov":
        a, b = count(q, "ast75", avg), count(q, "tov75", avg)
        t = a - b if a is not None and b is not None else None
    else:
        raise KeyError(k)
    if t is not None and t is not False:
        return t
    f = FEED.get(k)
    if not f or f not in q.v:
        return None
    if k in NOT_NONE and (count(q, NOT_NONE[k], avg) or 0) >= 0.5:
        return None
    if k in ("wo3p", "op3p", "tg3p"):
        others = sum(q.n.get(z, 0) for z in ("wo3p", "op3p", "tg3p") if z != k)
        if others < 0.9 * q.n.get("tp3", 0):
            return None
    if k in ("c3pct", "ab3pct"):
        # his makes from the other three-point area must account for the box score's
        made = lambda z: q.v[z] * q.n[z] / 100 if z in q.v and z in q.n and z not in q.note else 0  # noqa: E731
        if made("ab3pct" if k == "c3pct" else "c3pct") < 0.9 * made("tp3"):
            return None
    return 0




def covered(q, k):
    """The share of his season the stat's own table saw."""
    if k in WIDTH:
        seen, tried = sum(q.n.get(z, 0) for z in WIDTH), q.n.get("tp3", 0)
        return min(1, seen / tried) if seen and tried >= 40 else 1
    b = ALSO.get(k, k)
    base = q.n.get("avail") if b in PERGAME else q.n.get("pts") if b in PER75 else None
    return min(1, q.n[b] / base) if base and q.n.get(b) else 1


KEYS = (PER75 + PERCENT + EACH + PER100_THINGS + EFG_PERCENT + UNDER_USUAL + PER100_POSS + PER48 + PERGAME + TOTALS
        + "xefg ts efg onoffd q4sh mpg avail tp3a fta usg asttov selfcr trefg".split() + list(OF_BOX))


def place(x, ordered):
    """Percentile of x in a sorted list, a tie counting half, whole numbers 1 to 99."""
    if x is None or len(ordered) < 10:
        return None
    lo, hi = bisect.bisect_left(ordered, x), bisect.bisect_right(ordered, x)
    return max(1, min(99, math.floor(100 * (lo + (hi - lo) / 2) / len(ordered) + 0.5)))


def solve(pay, mins, pts, floor):
    """The rate per minute at which everyone's worth adds up to everyone's pay, by finding who sits on the floor."""
    ids = [i for i in pay if mins[i] > 0]
    above = set(ids)
    for _ in range(500):
        c = (sum(pay.values()) - floor * (len(ids) - len(above)) - sum(pts[i] for i in above)) / sum(mins[i] for i in above)
        now = {i for i in ids if c * mins[i] + pts[i] > floor}
        if now == above:
            break
        above = now
    return c, {i: (max(floor, c * mins[i] + pts[i]) if mins[i] > 0 else 0.0) for i in pay}


def sd(a):
    m = sum(a) / len(a)
    return math.sqrt(sum((x - m) ** 2 for x in a) / len(a))


_VALUE = None


def fitter():
    """tools/savant-value/value.py, and every player-season in its own form."""
    global _VALUE
    if _VALUE is None:
        spec = importlib.util.spec_from_file_location("value", os.path.join(HERE, "..", "savant-value", "value.py"))
        V = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(V)
        _VALUE = V, V.by_season(V.load())
    return _VALUE


def lineups(season, company=True):
    """{id: (offense, defense, % of games started this season, his teammates)}: the latest 3-year RAPM as of a season, read from the More stats files, not from the page's own."""
    y, out = int(season[:4]), {}
    for back in range(3):
        try:
            x = read("savant-ext", "s", f"{y - back}-{(y - back + 1) % 100:02d}.json")
        except FileNotFoundError:
            continue
        if y - back < 2005 or "orapm3" not in x["keys"]:
            continue
        for i, p in x["players"].items():
            cells = dict(zip(x["keys"], p.get("season") or []))
            if i not in out and cells.get("orapm3") and cells.get("drapm3"):
                out[i] = (cells["orapm3"][0], cells["drapm3"][0])
    try:
        x = read("savant-ext", "s", season + ".json")
    except FileNotFoundError:
        return {}
    begun = {i: dict(zip(x["keys"], p.get("season") or [])).get("startp") for i, p in x["players"].items()}
    near = alongside(season) if company else {}
    return {i: (*out.get(i, (None, None)), (begun.get(i) or [None])[0], near.get(i)) for i in {*out, *begun}}


_FIVE, _FLOOR = {}, {}


def alone(season):
    """{id: his five measures together that season, his teammates left out}, for saying how good the men beside somebody were."""
    if season not in _FIVE:
        V, rows = fitter()
        rs = [dict(r) for r in rows[season]]
        V.season_features(rs)
        V.apply_season(rs, read("savant-value.json"))
        five = json.load(open(os.path.join(HERE, "..", "..", "pipeline", "basketball", "contract_value", "mix.json"), encoding="utf-8"))["five"]
        for r in rs:                                # a few minutes can leave a BPM of -52 or +44: held between -15 and 18
            r["bpm"] = None if r.get("bpm") is None else min(max(r["bpm"], -15), 18)
        _FIVE[season] = {i: v for i, (v, _) in graded(rs, season, five, False).items()}
    return _FIVE[season]


def floor_time(season):
    """{id: [possessions, possessions x the sum of his four teammates' five measures]}, regular season, lineup by lineup."""
    if season not in _FLOOR:
        table = lambda kind: json.load(gzip.open(os.path.join(PUB, "bcs", "data", kind, season + ".json.gz"), "rt", encoding="utf-8"))  # noqa: E731
        try:
            stints, games = table("stints"), table("games")
        except FileNotFoundError:
            return {}
        kinds = {g["gid"]: g["type"] for g in (dict(zip(games["columns"], r)) for r in games["rows"])}
        good, have = alone(season), defaultdict(lambda: [0.0, 0.0])
        for s in (dict(zip(stints["columns"], r)) for r in stints["rows"]):
            half = (s["poss_home"] or 0) / 2 + (s["poss_away"] or 0) / 2
            if kinds.get(s["gid"]) != "RS" or half == 0:
                continue
            for men in (s["home5"] or [], s["away5"] or []):
                if len(men) == 5:
                    for man in men:
                        have[str(man)][0] += half
                        have[str(man)][1] += half * sum(good.get(str(x), 0) for x in men if x != man)
        _FLOOR[season] = have
    return _FLOOR[season]


def alongside(season):
    """How good the average man beside him was, this season and three back at past.json's weights."""
    w = json.load(open(os.path.join(HERE, "..", "..", "pipeline", "basketball", "contract_value", "past.json"), encoding="utf-8"))["rate"]
    now, out = floor_time(season), {}
    old = [(k, floor_time(s)) for k, s in zip(w, earlier(season))]
    for i, (n, total) in now.items():
        for k, t in old:
            if i in t:
                n, total = n + k * t[i][0], total + k * t[i][1]
        out[i] = total / n / 4
    return out


def graded(rs, season, weights, company=True):
    """The six together, or the first five without `company`: {id: (points per 100, the replacement at his position)}. rs have Savant value's rate already."""
    court = lineups(season, company)
    table = {}
    for r in rs:
        if r.get("rate") is not None and r["poss"]:
            o, d, starts, near = court.get(str(r["id"]), (None, None, None, None))
            little = min(max((26 - r["usg"]) / 8, 0), 1) if r.get("usg") is not None else 0
            table[str(r["id"])] = (r["pos"], r["poss"], bool(r["q"]), {"rate": r["rate"], "bpm": r.get("bpm"), "orapm": o, "drapm": d, "starts": starts, "beside": None if near is None else near * little})
    score = dict.fromkeys(table, 0.0)
    for pos in {t[0] for t in table.values()}:
        for k, w in weights.items():
            here = {i: (t[1], t[3][k]) for i, t in table.items() if t[0] == pos and t[3][k] is not None}
            usual = sum(n * x for n, x in here.values()) / sum(n for n, _ in here.values()) if here else 0
            for i, (_, x) in here.items():
                score[i] += w * (x - usual)
    out = {}
    for pos in {t[0] for t in table.values()}:
        q = sorted(score[i] for i, t in table.items() if t[0] == pos and t[2])
        at = (len(q) - 1) / 4
        base = q[int(at)] * (1 - at % 1) + q[min(int(at) + 1, len(q) - 1)] * (at % 1) if q else 0.0
        out.update({i: (score[i], base) for i, t in table.items() if t[0] == pos})
    return out


def crown(T, good, minutes, games):
    """(title odds he adds to a contender, minutes a playoff game): his points per 100 above average, his minutes and games on an 82-game footing."""
    one, by_share, by_minutes, by_good = T["minutes"]
    share = min(games / 82, 1)
    court = one + share * (by_share + by_minutes * minutes / games) + by_good * sorted((-T["hold"], good, T["hold"]))[1]
    court = sorted((0, court, T["most"]))[1]
    edge = T["step"] * (len(T["curve"]) - 1) / 2
    marks = [-edge + T["step"] * j for j in range(len(T["curve"]))]
    at = sorted((-edge, court / 48 * good, edge))[1]
    j = max(bisect.bisect_left(marks, at), 1)
    left, right = T["curve"][j - 1], T["curve"][j]
    return right - (right - left) * (marks[j] - at) / T["step"] - T["curve"][marks.index(0)], court


def values(season, weights):
    V, rows = fitter()
    rs = rows[season]
    V.season_features(rs)
    V.apply_season(rs, read("savant-value.json"))
    G = graded(rs, season, weights)
    return {str(r["id"]): (G[str(r["id"])][0] - G[str(r["id"])][1]) * r["poss"] / 100 for r in rs if str(r["id"]) in G}, {i: x[0] for i, x in G.items()}


def earlier(season, n=3):
    y = int(season[:4])
    return [f"{y - i}-{(y - i + 1) % 100:02d}" for i in range(1, n + 1)]


SHARED = ["ts", "usg", "ast", "tov75", "oreb", "dreb", "stl", "blk", "tp3r", "ftr"]


def sample(V, r, k):
    """(how many of them there are, the number itself) for one stat of one value.py row; shots = attempts per 100 possessions."""
    if k == "shots":
        return (r["poss"], r["pts100"] / (2 * r["ts"])) if r["pts100"] is not None and r["ts"] and r["poss"] else (0, 0)
    if k == "bpm":
        return (r["poss"], r["bpm"]) if r.get("bpm") is not None and r["poss"] else (0, 0)
    if k == "onoff":
        w = V.onoff_w(r)
        return (w, r["onoff"]) if w else (0, 0)
    return (r[k + "_n"], r[k]) if r[k] is not None and r[k + "_n"] else (0, 0)


def together(V, rows, before, weights):
    """This season's rows with past ones counted in at `weights`: each stat's surplus over his position's average, summed
    over the seasons, then put back on this season's average. before = [rows of last season, two ago, three ago]."""
    fields = SHARED + ["shots", "onoff", "bpm"]

    def usual(rs):
        num, den = Counter(), Counter()
        for r in rs:
            for k in fields:
                n, x = sample(V, r, k)
                num[r["pos"], k] += n * x
                den[r["pos"], k] += n
        return {z: num[z] / n for z, n in den.items() if n}

    base, past = usual(rows), [({r["id"]: r for r in rs}, usual(rs), w) for rs, w in zip(before, weights) if w]
    out = []
    for r in rows:
        line = [(r, base, 1.0)] + [(d[r["id"]], u, w) for d, u, w in past if r["id"] in d]
        new = dict(r)
        for k in fields:
            n = over = 0.0
            for q, u, w in line:
                m, x = sample(V, q, k)
                if m and (r["pos"], k) in base and (r["pos"], k) in u:
                    n += w * m
                    over += w * m * (x - u[r["pos"], k])
            new[k] = base[r["pos"], k] + over / n if n else None
            if k in SHARED:
                new[k + "_n"] = n
        new["pts100"] = 2 * new["shots"] * new["ts"] if new["shots"] is not None and new["ts"] is not None else None
        court = [(w * q["min"], w * max(100 * q["min"] / q["minshare"] - q["min"], 1)) for q, _, w in line if q["min"] and q["minshare"]]
        on, off = sum(x for x, _ in court), sum(x for _, x in court)
        new["min"], new["minshare"] = on, 100 * on / (on + off) if on else None
        out.append(new)
    return out


def with_past(season, men, G, model):
    """{id: (minutes, points by the six together, VORP before its scale, how good he was per 100, games)} on 82 games, with his last three seasons counted in."""
    V, rows = fitter()
    W, M = model["past"]["rate"], model["past"]["minutes"]
    old = [rows.get(s, []) for s in earlier(season)]
    per = [82 / model["games"].get(s, 82) for s in earlier(season)]
    rs = together(V, rows[season], old, W)
    V.season_features(rs)
    V.apply_season(rs, read("savant-value.json"))
    rs = [r for r in rs if r["pts100"] is not None]          # not one shot in any of the seasons: a minute or two, left out
    G4 = graded(rs, season, model["mix"]["weights"])
    lines = [{str(r["id"]): r for r in o} for o in old]
    held = archive()["data"]
    mins, came = ([{str(p["id"]): (p["m"].get(k) or {}).get("season", {}).get("n") or 0 for p in held.get(s, {"players": []})["players"]} for s in earlier(season)] for k in ("minshare", "avail"))
    out = {}
    for r in rs:
        i = str(r["id"])
        q = men.get(i)
        now = q.n.get("minshare") if q else None
        if i not in G or i not in G4 or not now or not q.n.get("avail"):
            continue
        his = [j for j in range(3) if i in mins[j]]
        minutes = 82 * (now + sum(M[j] * mins[j][i] * per[j] for j in his)) / (G[i] + 82 * sum(M[j] for j in his))
        points = (G4[i][0] - G4[i][1]) / 100 * r["poss"] / now * minutes
        vorp = None
        if "vorp" in q.v:
            had = [j for j in his if lines[j].get(i) and lines[j][i]["vorp"] is not None]
            vorp = (q.v["vorp"] + sum(W[j] * lines[j][i]["vorp"] for j in had)) / (now + sum(W[j] * mins[j][i] for j in had)) * minutes
        games = 82 * (q.n["avail"] + sum(M[j] * came[j][i] * per[j] for j in his)) / (G[i] + 82 * sum(M[j] for j in his))
        out[i] = (minutes, points, vorp, G4[i][0], games)
    return out


def work(season):
    current = read("savant-current.json")
    live = season in current["data"]
    rows = (current if live else archive())["data"][season]["players"]
    try:
        ext = read("savant-ext", "s", season + ".json")
    except FileNotFoundError:
        ext = {"keys": [], "players": {}}
    men = {}
    for r in rows:
        q = Man(r, ext["players"].get(str(r["id"])), ext["keys"])
        men[q.id] = q
    sal, model = read("contracts", "s", season + ".json"), read("contract-value", "model.json")
    cap, floor = sal["cap"], model["floor"]
    dollars = {i: x[0] for i, x in sal["players"].items() if x[0]}
    full = model["games"].get(season, 82)
    votes = {}
    for q in men.values():
        if q.v.get("avail") and q.n.get("avail") and q.team:
            votes.setdefault(q.team, Counter())[math.floor(100 * q.n["avail"] / q.v["avail"] + 0.5)] += 1
    games = {t: max(c.items(), key=lambda z: (z[1], z[0]))[0] for t, c in votes.items()}
    mid = sorted(games.values())
    mid = (mid[(len(mid) - 1) // 2] + mid[len(mid) // 2]) / 2 if mid else full
    byteam = live or season == "2019-20"             # stopped in March with the teams on 63 to 75 games
    G = {i: ((games.get(men[i].team) if i in men else None) or mid) if byteam else full for i in dollars}
    early = live and (len(games) < 30 or min(games.values()) < 10)
    paid = {i: d * (min(1, G[i] / 82) if live else 1) / 1e6 for i, d in dollars.items()}
    pay = {i: d / cap for i, d in dollars.items()}
    played = {i: i in men and (men[i].n.get("avail") or 0) > 0 for i in dollars}
    pool = [i for i in dollars if pay[i] >= floor]
    out = {"cap": cap, "pool": len(pool), "ranks": len(pool) >= 200, "early": early}

    price = model["seasons"].get(season)
    if price and out["ranks"] and not early:
        val, good = values(season, model["mix"]["weights"])
        mins = {i: (men[i].n.get("minshare") or 0) * 82 / G[i] if i in men else 0 for i in dollars}
        scaled = {i: val.get(i, 0) * price["era"] * 82 / G[i] if i in men else 0 for i in dollars}
        have = [i for i, q in men.items() if "vorp" in q.v and i in val]
        k = sd([val[i] for i in have]) / sd([men[i].v["vorp"] for i in have])
        alt = {i: men[i].v["vorp"] * k * price["era"] * 82 / G[i] if i in men and "vorp" in men[i].v else scaled[i] for i in dollars}

        def four():
            c, W = solve(pay, mins, {i: scaled[i] * price["price"] for i in dollars}, floor)
            ends = [solve(pay, mins, {i: scaled[i] * price[e] for i in dollars}, floor)[1] for e in ("lo", "hi")]
            _, W2 = solve(pay, mins, {i: alt[i] * price["price"] for i in dollars}, floor)
            return c, W, {i: [W[i], W2[i], min(W[i], ends[0][i], ends[1][i]), max(W[i], ends[0][i], ends[1][i])] for i in dollars}

        came = {i: (men[i].n.get("avail") or 0) * 82 / G[i] if i in men else 0 for i in dollars}
        c, W, worth = four()
        if live and min(games.values()) < full:               # under way: past seasons count, and this one alone is kept beside it
            out["alone"] = {i: x[:2] for i, x in worth.items()}
            both = with_past(season, men, G, model)
            k = sd([x[1] for x in both.values() if x[2] is not None]) / sd([x[2] for x in both.values() if x[2] is not None])
            for i, (m, pts, vorp, good[i], came[i]) in both.items():
                mins[i], scaled[i] = m, pts * price["era"]
                alt[i] = vorp * k * price["era"] if vorp is not None else scaled[i]
            c, W, worth = four()
        out["minute"] = c
        up = {i: crown(model["titles"], good[i], mins[i], came[i]) for i in dollars if i in good and came[i] > 0}
        order = sorted(-round(x[0], 9) for x in up.values())
        out["title"] = {i: [*x, bisect.bisect_left(order, -round(x[0], 9)) + 1] for i, x in up.items()}
        out["total"] = [sum(pay.values()), sum(W.values())]
        out["worth"] = worth
        short = {i: round(pay[i] - W[i], 9) for i in pool}
        out["rank"] = {i: 1 + sum(1 for x in short.values() if x < short[i]) for i in pool}

    near = {}
    if out["ranks"]:
        for i in dollars:
            far = sorted((abs(math.log(pay[j] / pay[i])), j) for j in pool if j != i)
            near[i] = [j for d, j in far if d <= far[39][0] + 1e-9]
    out["peers"] = {i: sorted(a) for i, a in near.items()}

    first = {"defl": "2016-17"}
    avg = {"seen": {k for q in men.values() for k in q.v if season >= first.get(k, "")}}
    # how drives ended is left out in a season whose table holds a different number of drives than the card's rate
    a = [(q.v["drv"] * q.n["drv"] / 75, q.n["drvpass"]) for q in men.values() if q.both("drv") and "drvpass" in q.n]
    if not a or not 0.95 < sum(y for _, y in a) / sum(x for x, _ in a) < 1.05:
        avg["seen"] -= set(ENDINGS)
    for k in ("ts", "efg"):
        a = [q.both(k) for q in men.values() if q.both(k) and q.n[k]]
        avg[k] = sum(v * n for v, n in a) / sum(n for _, n in a) if a else None
    out["per"] = {}
    for k in KEYS:
        if k in ("ts", "efg") and avg[k] is None:
            continue
        T = {i: count(men[i], k, avg) if played[i] else 0 for i in dollars}
        C = {i: covered(men[i], k) if played[i] else 1 for i in dollars}
        T = {i: None if C[i] < 0.25 else t for i, t in T.items()}
        if not any(played[i] and T[i] is not None for i in dollars):
            continue
        # the most for the money first; a loss sits behind every gain, the biggest last
        R = {i: None if t is None else round(t / paid[i] / C[i] if t >= 0 else t / C[i], 9) for i, t in T.items()}
        league = sorted(R[i] for i in pool if R[i] is not None)
        got = {}
        for i in dollars:
            if T[i] is None:
                continue
            a = [R[j] for j in near.get(i, ()) if R[j] is not None]
            everyone = league
            if out["ranks"] and i in out["peers"] and pay[i] >= floor:
                everyone = league[:]
                everyone.pop(bisect.bisect_left(everyone, R[i]))
            got[i] = [T[i], T[i] / paid[i] / C[i], place(R[i], sorted(a)) if near else None, place(R[i], everyone) if near else None]
        out["per"][k] = got
    out["beside"] = beside(men, dollars, pool, out["ranks"])
    return out


_ARCHIVE = None


def archive():
    global _ARCHIVE
    if _ARCHIVE is None:
        _ARCHIVE = read("savant-data.json")
    return _ARCHIVE


if __name__ == "__main__":
    json.dump({s: work(s) for s in sys.argv[1:]}, sys.stdout, separators=(",", ":"))
