#!/usr/bin/env python3
"""
past.py: how much a player's past seasons should count while a season is under way (writes contract_value/past.json).

A shooting slump in December says little about April, so the Value tab prices the season under way on this season and the
last three together. This measures how much each should count, on every season since 2005-06. The box scores (the Data
Room's player_games table) are stopped after 10, 20, 28, 41 and 55 games, and each blend is asked for the rest:

  rate      his Savant value per 100 possessions, the part a box score holds, over the games still to come
  minutes   his minutes per team game over the games still to come (none, if he never came back)

A blend is one number: what a possession last season counts, against 1 for a possession now. Two and three seasons ago
count 0.4 and 0.16 of that. The smallest weight within half a percent of the best one's miss is taken, so this season
counts for as much as the evidence allows. The weights are picked on the first ten seasons and then scored on the rest.

A last test uses none of the above: at 28 games, does the blended worth come closer to the next contract each player
signed than this season alone? "misses" (the usual miss at each level of worth, by the same deals) goes to the page
through build.py. Two things the box scores can't give: on/off with the shooting luck taken out (plain on/off stands in
for it) and VORP at the time (it is blended at the same weights, untested).

  python3 pipeline/basketball/contract_value/past.py [folder]    about a minute once the tables are in the folder; the first
                                                                 run downloads them (20 MB). Run it when the math changes.
"""
import collections
import gzip
import hashlib
import importlib.util
import json
import math
import os
import statistics as st
import sys
import tempfile
import urllib.request
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
FOLDER = next((a for a in sys.argv[1:] if not a.startswith("-")), os.path.join(tempfile.gettempdir(), "wce-player-games"))
CUTS = (10, 20, 28, 41, 55)
DEALS_AT = 28
FADE = (1, 0.4, 0.16)                 # last season, two ago, three ago
TRY = (0, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.75, 1.0)
CLOSE = 1.005
LEARN = 10                            # seasons the weights are picked on
BINS = [0.0, 0.02, 0.04, 0.07, 0.10, 0.15, 1.0]


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def second():
    spec = importlib.util.spec_from_file_location("second", os.path.join(ROOT, "tools", "savant-paid", "second.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    return S


S = second()
V, CARDS = S.fitter()
VALUE = load("public", "savant-value.json")
SETTLE = dict(V.SETTLE)


def weights(a):
    return [round(a * f, 2) for f in FADE]


def fetch(seasons):
    with gzip.open(os.path.join(ROOT, "public", "dataroom", "catalog.json.gz")) as f:
        cat = json.load(f)
    base = cat["assets"].rsplit("/", 1)[0]
    held = cat["sports"]["nba"].get("tables", cat["sports"]["nba"])["player_games"]["seasons"]
    os.makedirs(FOLDER, exist_ok=True)
    for s in seasons:
        out, e = os.path.join(FOLDER, s + ".json.gz"), held[s]
        if not os.path.exists(out):
            url = f"{base}/{e.get('release', 'dataroom')}/{e.get('asset', f'nba-player_games-{s}.json.gz')}"
            with urllib.request.urlopen(url, timeout=120) as r, open(out + ".part", "wb") as f:
                f.write(r.read())
            os.replace(out + ".part", out)
        with open(out, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != e["sha256"]:
                raise SystemExit(f"{out} is not the file the catalog names")


class Box:
    """One season's box scores, and value.py rows built from any stretch of it."""

    def __init__(self, season):
        with gzip.open(os.path.join(FOLDER, season + ".json.gz")) as f:
            d = json.load(f)
        self.season, self.col = season, {k: i for i, k in enumerate(d["columns"])}
        self.rows = d["rows"]
        self.who = {r["id"]: r for r in CARDS[season]}
        self.days = collections.defaultdict(set)
        for r in self.rows:
            self.days[r[self.col["date"]]].add((r[self.col["game_id"]], r[self.col["team"]]))

    def day(self, games):
        """The first date by which the middle team has played this many games."""
        n = collections.Counter()
        for d in sorted(self.days):
            n.update(t for _, t in self.days[d])
            if len(n) == 30 and st.median(n.values()) >= games:
                return d

    def lines(self, keep):
        c, g = self.col, lambda r, k: r[self.col[k]] or 0
        rows = [r for r in self.rows if keep(r[c["date"]])]
        team, sides = collections.defaultdict(collections.Counter), collections.defaultdict(set)
        for r in rows:
            for k in ("min", "fgm", "fga", "fta", "oreb", "dreb", "pts", "tov"):
                team[r[c["game_id"]], r[c["team"]]][k] += g(r, k)
            sides[r[c["game_id"]]].add(r[c["team"]])
        played = collections.Counter(t for _, t in team)
        man, of = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
        for r in rows:
            game, mine, i = r[c["game_id"]], r[c["team"]], r[c["player_id"]]
            if not g(r, "min") or i not in self.who or len(sides[game]) != 2:
                continue
            t, o = team[game, mine], team[game, next(x for x in sides[game] if x != mine)]
            a, on = man[i], g(r, "min") / (t["min"] / 5)
            for k in ("min", "poss", "pts", "fga", "fta", "fg3a", "ast", "tov", "oreb", "dreb", "stl", "blk", "plus_minus"):
                a[k] += g(r, k)
            a["games"] += 1
            of[i][mine] += 1
            a["of_ast"] += max(on * t["fgm"] - g(r, "fgm"), 0)
            a["of_oreb"] += on * (t["oreb"] + o["dreb"])
            a["of_dreb"] += on * (t["dreb"] + o["oreb"])
            a["of_plays"] += on * (t["fga"] + 0.44 * t["fta"] + t["tov"])
            a["without"] += t["pts"] - o["pts"] - g(r, "plus_minus")
            a["off"] += max(t["min"] / 5 - g(r, "min"), 0)
        out = []
        for i, a in man.items():
            n, shots, g_ = a["poss"], a["fga"] + 0.44 * a["fta"], played[of[i].most_common(1)[0][0]]
            if not n or not a["min"]:
                continue
            r = {"id": i, "season": self.season, "name": self.who[i]["name"], "team": None, "pos": self.who[i]["pos"], "poss": n, "min": a["min"], "games": a["games"], "of": g_,
                 "minshare": 100 * a["min"] / (48 * g_), "pts100": 100 * a["pts"] / n, "ts": a["pts"] / (2 * shots) if shots else None, "ts_n": shots,
                 "onoff": 100 * a["plus_minus"] / n - 100 * a["without"] / max(a["off"] * n / a["min"], 1), "q": a["min"] >= 10 * g_}
            for k, x in (("usg", 100 * (shots + a["tov"]) / a["of_plays"] if a["of_plays"] else None), ("ast", 100 * a["ast"] / a["of_ast"] if a["of_ast"] else None),
                         ("oreb", 100 * a["oreb"] / a["of_oreb"] if a["of_oreb"] else None), ("dreb", 100 * a["dreb"] / a["of_dreb"] if a["of_dreb"] else None),
                         ("tov75", 75 * a["tov"] / n), ("stl", 75 * a["stl"] / n), ("blk", 75 * a["blk"] / n)):
                r[k], r[k + "_n"] = x, n
            for k, x in (("tp3r", "fg3a"), ("ftr", "fta")):
                r[k], r[k + "_n"] = 100 * a[x] / a["fga"] if a["fga"] else None, a["fga"]
            out.append(r)
        return out


def rated(rows, settle=True):
    """value.py on these rows; settle=False leaves out its pull toward the average (what happened, not a guess)."""
    V.SETTLE.update(SETTLE if settle else dict.fromkeys(SETTLE, 0))
    try:
        V.season_features(rows)
        V.apply_season(rows, VALUE)
    finally:
        V.SETTLE.update(SETTLE)
    return {r["id"]: r for r in rows if r.get("rate") is not None}


def box_part(r):
    return sum(v for k, v in r["parts"].items() if k != "floor")


def one(season):
    """What each weight gets wrong in one season: {(kind, cut, weight): [weight of the evidence, squared miss]}, and worth at 28 games."""
    B, before = Box(season), [CARDS[s] for s in S.earlier(season)]
    model = load("public", "contract-value", "model.json")
    per = [82 / model["games"].get(s, 82) for s in S.earlier(season)]
    held = [{r["id"]: r for r in rs} for rs in before]
    miss, worth = collections.defaultdict(lambda: [0.0, 0.0]), {}

    def minutes(r, w):       # minutes per team game, his past seasons counted in
        his = [j for j in range(3) if r["id"] in held[j] and w[j]]
        return (r["min"] + sum(w[j] * held[j][r["id"]]["min"] * per[j] for j in his)) / (r["of"] + 82 * sum(w[j] for j in his))
    for cut in CUTS:
        day = B.day(cut)
        now = B.lines(lambda d: d <= day)
        rest = rated(B.lines(lambda d: d > day), settle=False)
        for a in TRY:
            w = weights(a)
            got = rated(S.together(V, now, before, w))
            for i, r in got.items():
                if i in rest and rest[i]["poss"] >= 300:
                    e = miss["rate", cut, a]
                    e[0] += rest[i]["poss"]
                    e[1] += rest[i]["poss"] * (box_part(r) - box_part(rest[i])) ** 2
            for r in now:
                e = miss["minutes", cut, a]
                e[0] += 1
                later = rest[r["id"]]["min"] / rest[r["id"]]["of"] if r["id"] in rest else 0
                e[1] += (minutes(r, w) - later) ** 2
            if cut == DEALS_AT:
                worth[a] = {i: (r["rate"], r["repl"]) for i, r in got.items()}
        if cut == DEALS_AT:
            mins = {a: {r["id"]: 82 * minutes(r, weights(a)) for r in now} for a in TRY}
            speed = {r["id"]: r["poss"] / r["min"] for r in now}
    return season, dict(miss), worth, mins, speed


def score(runs, kind, seasons):
    """{weight: root mean squared miss, averaged over the cuts}, and the same by cut."""
    by = {}
    for a in TRY:
        by[a] = {}
        for cut in CUTS:
            e = [m[kind, cut, a] for s, m, *_ in runs if s in seasons]
            by[a][cut] = math.sqrt(sum(x[1] for x in e) / sum(x[0] for x in e))
    return {a: sum(d.values()) / len(d) for a, d in by.items()}, by


def pick(runs, kind, seasons):
    mean, _ = score(runs, kind, seasons)
    return next(a for a in TRY if mean[a] <= CLOSE * min(mean.values()))


def deals(runs, rate, mins):
    """Worth at 28 games against the first year of the next negotiated contract: [(worth, pay)], shares of the cap."""
    model = load("public", "contract-value", "model.json")
    ids = {}
    folder = os.path.join(ROOT, "public", "contracts", "p")
    for f in os.listdir(folder):
        d = load("public", "contracts", "p", f)
        if d.get("br_id"):
            ids[d["br_id"]] = d["id"]
    W = {}
    for season, _, worth, minutes, speed in runs:
        sal, P = load("public", "contracts", "s", season + ".json"), model["seasons"][season]
        pay = {int(i): x[0] / sal["cap"] for i, x in sal["players"].items() if x[0]}
        m = {i: minutes[mins].get(i, 0) if i in worth[rate] else 0 for i in pay}
        pts = {i: (worth[rate][i][0] - worth[rate][i][1]) / 100 * m[i] * speed[i] * P["era"] * P["price"] if m[i] else 0 for i in pay}
        W[season] = S.solve(pay, m, pts, model["floor"])[1]
    out = []
    for c in load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]:
        a = c["seasons"][0]
        w = W.get(S.earlier(a["season"], 1)[0], {}).get(ids.get(c["br_id"]))
        if a["type"] == "negotiated" and not c["max_deal"] and w:
            out.append((w, a["pay"] / load("public", "contracts", "s", a["season"] + ".json")["cap"]))
    return out


def told(pairs):
    miss = [abs(a - b) for a, b in pairs]
    return {"deals": len(pairs), "r": round(st.correlation(*zip(*pairs)), 3), "within_2_5": round(sum(x <= 0.025 for x in miss) / len(miss), 3), "median_miss": round(st.median(miss), 4)}


def main():
    seasons = [s for s, p in load("public", "contract-value", "model.json")["seasons"].items() if not p.get("borrowed")]
    fetch(seasons)
    with Pool(min(4, os.cpu_count() or 1)) as pool:
        runs = pool.map(one, seasons, chunksize=1)
    learn, check = seasons[:LEARN], seasons[LEARN:]
    a, b = pick(runs, "rate", learn), pick(runs, "minutes", learn)
    out = {"note": "Built by pipeline/basketball/contract_value/past.py; do not edit by hand.", "rate": weights(a), "minutes": weights(b),
           "picked_on": [learn[0], learn[-1]], "checked_on": [check[0], check[-1]], "check": {}}
    for kind, w in (("rate", a), ("minutes", b)):
        _, by = score(runs, kind, check)
        best = min(TRY, key=lambda x: score(runs, kind, check)[0][x])
        out["check"][kind] = {"best": best, "games": {str(c): {"alone": round(by[0][c], 3), "with_past": round(by[w][c], 3), "best": round(by[best][c], 3)} for c in CUTS}}
    alone, both = deals(runs, 0, 0), deals(runs, a, b)
    out["deals"] = {"at_games": DEALS_AT, "alone": told(alone), "with_past": told(both)}
    out["misses"] = []
    for lo, hi in zip(BINS, BINS[1:]):
        m = [(x, abs(x - y)) for x, y in both if lo <= x < hi]
        out["misses"].append([round(st.median(x for x, _ in m), 4), round(st.median(y for _, y in m), 4), len(m)])
    if "--dry" not in sys.argv:
        with open(os.path.join(HERE, "past.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
