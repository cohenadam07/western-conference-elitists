#!/usr/bin/env python3
"""
twos.py: luck on twos away from the rim, for and against every man on the floor (writes contract_value/twos.json, finished seasons,
and twos_now.json, the one being played).

A lineup whose opponents miss their open 14-footers for a month looks like a great defense, and next month they go in. mix.py already
counts threes and free throws at what the shooters usually make. This does it for twos in the paint outside the restricted area and
from mid-range: points scored on them past what the five men shooting usually make there, added up for each man, with the ball and
without it, over every stretch he was on the floor.

    luck of a stretch = 2 x (makes - tries x what the five usually make), paint and mid-range apart
    usually           = each man's own % there that season, with 60 tries at the league's %, weighted by how often he shoots them

mix.py takes HALF of it back out of DEFENSE only (Dec 24, 2026). Tested on seasons it had not seen, against taking out none, a quarter,
three quarters or all, twos at the rim too, and the same on offense: a lineup's own shooting there is mostly skill, and so is what
opponents make at the rim. Half was closest: next season's lineups forecast better in 15 of 17 seasons.

The sums are all mix.py needs, because its lineups are one set of linear equations: a stretch's luck only ever enters them added up by man.
A shot is joined to its stretch by game, period and clock; one on the very second of a substitution belongs to the five who were on
before it. Shots: the Data Room's table (NBA's shot chart). Stretches: public/bcs/data/stints.

  python3 pipeline/basketball/contract_value/twos.py FOLDER    every season, off the Data Room's shots files, 2003-04 on, which it
                                                               downloads into FOLDER if they aren't there. Then mix.py FOLDER2
  tonight()                                                    the season being played, off tonight's tables (gate.py), a few seconds
"""
import bisect
import collections
import gzip
import hashlib
import json
import os
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import injuries as J  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
DONE, NOW = os.path.join(HERE, "twos.json"), os.path.join(HERE, "twos_now.json")
FROM = 2003
ZONES = {"In The Paint (Non-RA)": 0, "Mid-Range": 1}
OWN = 60            # tries at the league's % in with a man's own
FLOOR = 200         # possessions a man's shot rate is read over, at the least
RATE, LEAST = 0.005, 0.002      # tries a possession for a man with none on file, and what is added to everyone's
PLACED = 0.98       # of the season's shots in games on file have to find their stretch, or the count is refused


def name(y):
    return f"{y}-{(y + 1) % 100:02d}"


def read(f):
    with gzip.open(f, "rt", encoding="utf-8") as h:
        t = json.load(h)
    return t["rows"], {k: i for i, k in enumerate(t["columns"])}


def tables(y):
    folder = os.path.join(ROOT, "public", "bcs", "data")
    return [os.path.join(folder, k, name(y) + ".json.gz") for k in ("stints", "games")]


def count(stints, games, shots):
    """{"men": {id: [with the ball, without it]}, "home": , "all": , "shots": , "placed": , "games": }: points past what was usual. Each of the three: (rows, {column: place})."""
    (rows, c), (g, k), (tries, s) = stints, games, shots
    regular = {r[k["gid"]] for r in g if r[k["type"]] == "RS"}
    rows = [r for r in rows if r[c["gid"]] in regular and len(r[c["home5"]] or []) == 5 and len(r[c["away5"]] or []) == 5]
    # a season's shots go by the NBA's game ids or, for the one being played, by ESPN's, as its stretches do
    ids = {t[s["game_id"]] for t in tries}
    key = max(("nba_gid", "gid"), key=lambda q: len(ids & {r[c[q]] for r in rows}))
    at, on = collections.defaultdict(list), collections.Counter()
    for n, r in enumerate(rows):
        at[r[c[key]], r[c["period"]]].append((-r[c["start"]], -r[c["end"]], n))
        for i in (*r[c["home5"]], *r[c["away5"]]):
            on[i] += ((r[c["poss_home"]] or 0) + (r[c["poss_away"]] or 0)) / 2
    for v in at.values():
        v.sort()
    begins = {q: [a for a, _, _ in v] for q, v in at.items()}
    whole = {q for q, _ in at}
    seen, his = collections.defaultdict(lambda: [0] * 4), collections.defaultdict(lambda: [0] * 4)      # tries by zone, then makes
    of, placed, met = 0, 0, set()
    for t in tries:
        z = ZONES.get(t[s["zone"]])
        if z is None:
            continue
        made, i = 1 if t[s["made"]] else 0, t[s["player_id"]]
        his[i][z] += 1
        his[i][2 + z] += made
        if t[s["game_id"]] not in whole:
            continue
        of += 1
        q, x = (t[s["game_id"]], t[s["period"]]), -t[s["seconds_left"]]
        if q not in at:
            continue
        j = max(bisect.bisect_left(begins[q], x) - 1, 0)
        if x > at[q][j][1] + 1:
            continue
        placed += 1
        met.add(t[s["game_id"]])
        v = seen[at[q][j][2], "home" if t[s["home"]] else "away"]
        v[z] += 1
        v[2 + z] += made
    league = [sum(v[2 + z] for v in his.values()) / max(sum(v[z] for v in his.values()), 1) for z in (0, 1)]
    pct = {i: [(v[2 + z] + OWN * league[z]) / (v[z] + OWN) for z in (0, 1)] for i, v in his.items()}
    rate = {i: [v[z] / max(on[i], FLOOR) for z in (0, 1)] for i, v in his.items()}
    men, home, both = collections.defaultdict(lambda: [0.0, 0.0]), 0.0, 0.0
    for (n, us), v in seen.items():
        r = rows[n]
        if (r[c["poss_" + us]] or 0) <= 0:
            continue
        five, luck = r[c[us + "5"]], 0.0
        for z in (0, 1):
            w = [rate.get(i, (RATE, RATE))[z] + LEAST for i in five]
            luck += 2 * (v[2 + z] - v[z] * sum(a * pct.get(i, league)[z] for a, i in zip(w, five)) / sum(w))
        for i in five:
            men[i][0] += luck
        for i in r[c[("away" if us == "home" else "home") + "5"]]:
            men[i][1] += luck
        home += luck if us == "home" else -luck
        both += luck
    return {"men": {str(i): [round(a, 2), round(b, 2)] for i, (a, b) in sorted(men.items(), key=lambda q: str(q[0]))},
            "home": round(home, 2), "all": round(both, 2), "shots": of, "placed": placed, "games": len(met)}


def season(y, f):
    got = count(*(read(q) for q in tables(y)), read(f))
    if got["shots"] < 1 or got["placed"] < PLACED * got["shots"]:
        raise ValueError(f"{name(y)}: {got['placed']} of {got['shots']} shots found their stretch of play")
    with open(f, "rb") as h:
        return {**got, "from": hashlib.sha256(h.read()).hexdigest()[:12]}


def load():
    """{season: its count}, finished ones and the one being played."""
    out = {}
    for f in (DONE, NOW):
        if os.path.exists(f):
            with open(f, encoding="utf-8") as h:
                out.update(json.load(h)["seasons"])
    return out


def save(f, seasons):
    note = "Built by pipeline/basketball/contract_value/twos.py; do not edit by hand. Points on twos away from the rim past what the shooters usually make, with each man on the floor: [with the ball, without it]."
    with open(f + ".part", "w", encoding="utf-8") as h:
        h.write(json.dumps({"note": note, "seasons": {k: seasons[k] for k in sorted(seasons)}}, separators=(",", ":")).replace('},"20', '},\n"20') + "\n")
    os.replace(f + ".part", f)


def tonight(folder=None):
    """The season being played, off tonight's shots. True if the file was brought up to date."""
    paths = J.hosted(folder, "shots")
    if not paths:
        return False
    s = os.path.basename(paths[-1])[:7]
    old = json.load(open(NOW, encoding="utf-8"))["seasons"] if os.path.exists(NOW) else {}
    got = season(int(s[:4]), paths[-1])
    if s in old and got["shots"] < 0.9 * old[s]["shots"]:
        raise ValueError(f"{got['shots']} shots tonight, {old[s]['shots']} last time")
    gone = {k: v for k, v in old.items() if k < s}
    if any(k > s for k in old):
        raise ValueError(f"the shots are {s}'s and twos_now.json is already on {max(old)}")
    if gone:                                    # the first night of a new season: the one before it is finished
        save(DONE, {**json.load(open(DONE, encoding="utf-8"))["seasons"], **gone})
    save(NOW, {s: got})
    return True


def fetch(folder, seasons):
    """The Data Room's shots files, as its catalog names them."""
    with gzip.open(os.path.join(ROOT, "public", "dataroom", "catalog.json.gz")) as f:
        cat = json.load(f)
    held, base = cat["sports"]["nba"]["shots"]["seasons"], cat["assets"].rsplit("/", 1)[0]
    os.makedirs(folder, exist_ok=True)
    for s in seasons:
        out, e = os.path.join(folder, s + ".json.gz"), held[s]
        if not os.path.exists(out):
            url = f"{base}/{e.get('release', 'dataroom')}/{e.get('asset', f'nba-shots-{s}.json.gz')}"
            with urllib.request.urlopen(url, timeout=120) as r, open(out + ".part", "wb") as f:
                f.write(r.read())
            os.replace(out + ".part", out)
        with open(out, "rb") as f:
            if hashlib.sha256(f.read()).hexdigest() != e["sha256"]:
                raise SystemExit(f"{out} is not the file the catalog names")


def main(folder):
    from concurrent.futures import ProcessPoolExecutor
    with open(os.path.join(ROOT, "public", "savant-current.json"), encoding="utf-8") as h:
        now = int(json.load(h)["seasons"][0][:4])
    years = range(FROM, now + 1)
    fetch(folder, [name(y) for y in years])
    with ProcessPoolExecutor(3) as pool:
        got = dict(zip(map(name, years), pool.map(season, years, [os.path.join(folder, name(y) + ".json.gz") for y in years])))
    save(NOW, {name(now): got.pop(name(now))})
    save(DONE, got)
    for f in (DONE, NOW):
        for s, v in json.load(open(f, encoding="utf-8"))["seasons"].items():
            print(s, f"{v['placed']} of {v['shots']} shots placed, {v['all']:+.0f} points past usual in all")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
