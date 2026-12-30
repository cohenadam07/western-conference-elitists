"""
build.py: the small file behind NBA Savant's Value tab (public/contract-value/model.json).

The tab works everything out in the browser from files the page already has (stats, salaries, the Savant value
model). This file carries the few things that are not on the site: what a point of Savant value costs each season
(point.json, one price for the whole tab, set beside real contracts by point.py), each season's Savant value
total per team (gm/out/era_scale.json, so a point means the same in every season), how many games a team played in
the short seasons, which finished seasons a player spent on a rookie-scale or minimum salary, how far worth usually lands
from the next contract (validate.py), how much past seasons count while a season is under way (past.py),
what games started count in his rating and how far a man lands from it (mix.py), and how points become title odds (title_value.py).

  python3 pipeline/basketball/contract_value/build.py            writes the file
  python3 pipeline/basketball/contract_value/build.py --check    exits 1 when the committed file is not what this builds

Run it when point.json, era_scale.json or a finished season's salaries change. tools/savant-paid/check.mjs runs
--check, so a stale file fails the suite. No network, no keys.
"""
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import point  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
CT = os.path.join(ROOT, "pipeline", "basketball", "contracts")
OUT = os.path.join(ROOT, "public", "contract-value", "model.json")

# games a team played, where it was not 82: the 1998-99 and 2011-12 lockouts, 2019-20 and 2020-21. In 2019-20 (stopped in
# March 2020, then a bubble for 22 teams) they finished anywhere from 63 to 75, so UNEVEN counts each team's own
GAMES = {"1998-99": 50, "2011-12": 66, "2019-20": 71, "2020-21": 72}
FLOOR = 0.0077      # of the cap: about the smallest full-season minimum salary (0.77% in 2025-26). Less is a partial season
UNEVEN = ["2019-20"]


def load(*p):
    with open(os.path.join(*p), encoding="utf-8") as f:
        return json.load(f)


def kinds(history, players, season_now, last, first):
    """{season: {"r": [ids on a rookie-scale salary], "m": [ids on a minimum]}}, finished seasons from `first` on."""
    rule = defaultdict(set)
    ids = {p["br_id"]: i for i, p in players.items() if p.get("br_id")}      # some rows carry only the Basketball Reference id
    for r in history:
        who = r.get("nba_id") or ids.get(r.get("br_id"))
        if who:
            for m in (r.get("detail") or {}).get("rule_match") or []:
                k = "r" if m.startswith("rookie") else "m" if m.startswith("minimum") else None
                if k:
                    rule[(r["season"], str(who))].add(k)
    # the season just finished has no rule matches yet: the second to fourth year of a rookie deal is a small raise on
    # the year before, after one to three seasons already on one (a new contract is not)
    if not any(s == last for s, _ in rule):
        pay = lambda s: {i: v[0] for i, v in load(ROOT, "public", "contracts", "s", s + ".json")["players"].items()}  # noqa: E731
        prev = f"{int(last[:4]) - 1}-{last[2:4]}"
        a, b, now = pay(last), pay(prev), pay(season_now)
        for i, v in a.items():
            n = sum(1 for (s, j), ks in rule.items() if j == i and "r" in ks and s < last)
            cur = (players.get(i) or {}).get("current") or {}
            if (1 <= n <= 3 and "r" in rule.get((prev, i), ()) and 1.02 * b.get(i, 0) < v < 1.9 * b.get(i, 0)) \
                    or (cur.get("type") == "rookie_scale" and v < now.get(i, 0)):
                rule[(last, i)].add("r")
    out = defaultdict(lambda: {"r": [], "m": []})
    for (s, i), ks in rule.items():
        if first <= s < season_now:
            out[s]["r" if "r" in ks else "m"].append(int(i))
    return {s: {k: sorted(v) for k, v in out[s].items()} for s in sorted(out)}


def free(q):
    """The number, its range, and what the page says of the test: the deals, the average miss, and the smallest miss by wins at any price; and the playoff games it was picked on (contender.py)."""
    T = q["free"]["tested"]["all"]
    return {**{k: q["free"][k] for k in ("points", "lo", "hi", "load", "under", "titles", "price")}, "deals": T["deals"], "miss": T["miss"][str(q["free"]["points"])], "by_wins": min(q["tested"]["all"]["miss"].values()), "games": load(HERE, "contender.json")["games"]}


def build():
    era = load(ROOT, "pipeline", "basketball", "gm", "out", "era_scale.json")
    price = point.by_season()
    priced = sorted(price)
    last = priced[-1]
    now = f"{int(last[:4]) + 1}-{(int(last[2:4]) + 2) % 100:02d}"
    seasons = {}
    for s in priced + [now]:
        src = s if s in price else last                 # the season under way borrows the last three seasons' price
        seasons[s] = {
            **{k: price[src][1][k] for k in ("price", "lo", "hi")},
            "era": round(era["reference_total_per_team_season"] / era["per_team_season"][src], 6),
        }
        if src != s:
            seasons[s]["borrowed"] = src
    v = load(HERE, "validation.json")
    q, mix, odds = load(HERE, "past.json"), load(HERE, "mix.json"), load(HERE, "titles.json")
    players = {}
    d = os.path.join(ROOT, "public", "contracts", "p")
    for f in os.listdir(d):
        x = load(d, f)
        players[str(x["id"])] = x
    return {
        "note": "Built by pipeline/basketball/contract_value/build.py; do not edit by hand.",
        "priced_from": priced[0], "last_finished": last, "floor": FLOOR, "games": GAMES, "uneven": UNEVEN,
        # validate.py: the usual miss by worth, and the three figures the page quotes
        "misses": [x[:2] for x in v["misses"]],
        "tested": {"deals": v["deals"], "within": v["within_2_5"]["worth"], "old": v["within_2_5"]["old"], "big": v["over_10"]["median_miss"]},
        # mix.py: what a % of games started counts, how far men land from their rating a season on, and what the page says of the test
        "mix": {"weights": {"starts": mix["weights"]["starts"]}, "off": mix["off"][0], "learned": mix["learned"],
                "tested": {"seasons": mix["tests"]["seasons"], "teams": mix["tests"]["mix"]["team"], "alone": mix["tests"]["rate"]["team"],
                           "better": mix["tests"]["rate"]["mix_better"]}},
        # title_value.py: his playoff minutes, and what points do to a contender's title odds
        "titles": {k: odds[k] for k in ("minutes", "hold", "most", "curve", "step", "teams", "seasons")},
        # title_price.py: points a game an average starter is above a man any team can have, and the range winning leaves open
        "free": free(load(HERE, "point.json")),
        # past.py: what a possession one, two and three seasons ago counts while a season is under way (rate), and what the games left are read from (rest, hold)
        "past": {"rate": q["rate"], "rest": q["rest"], "hold": q["hold"], "misses": [x[:2] for x in q["misses"]],
                 "tested": {"games": q["deals"]["at_games"], "deals": q["deals"]["with_past"]["deals"], "alone": q["check"]["rate"]["games"][str(q["deals"]["at_games"])]["alone"],
                            "with_past": q["check"]["rate"]["games"][str(q["deals"]["at_games"])]["with_past"], "from": q["checked_on"][0], "to": q["checked_on"][1]}},
        "seasons": seasons,
        "kinds": kinds(load(CT, "data", "salaries_history.json")["rows"], players, now, last, priced[0]),
    }


def text():
    return json.dumps(build(), separators=(",", ":"), ensure_ascii=False, sort_keys=False) + "\n"


if __name__ == "__main__":
    t = text()
    if "--check" in sys.argv:
        have = load(OUT) if os.path.exists(OUT) else {}
        have.pop("hold", None)          # gate.py's note that a check failed; not part of what this builds
        if have != json.loads(t):
            print("public/contract-value/model.json is out of date: run pipeline/basketball/contract_value/build.py")
            sys.exit(1)
        print("model.json is current")
    else:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(OUT, "w", encoding="utf-8") as f:
            f.write(t)
        print(f"wrote {os.path.relpath(OUT, ROOT)}, {len(t):,} bytes")
