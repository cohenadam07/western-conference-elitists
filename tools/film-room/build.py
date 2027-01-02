"""Film Room: one college game's plays, matched to its official full replay on YouTube.

    python3 tools/film-room/build.py            # writes public/film-room/<game>.json

The plays, the ten men on the floor and the box score come from ESPN. The video is never read or downloaded. ESPN logs the
real time of every play, and between breaks the replay runs in real time, so each stretch between two long breaks needs one
number: how far the video sits from real time there. A person gives it on the page by typing one game-clock reading.

The build stops if the plays do not add up to ESPN's own box score, man by man.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.environ.get("FILM_ROOM_CACHE", "/tmp/film-room-cache")
CORE = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball"

GAME = {
    "id": "401920685", "away": "41", "home": "130", "date": "Nov 6, 2026", "event": "Hall of Fame Series",
    "teams": {"41": ["UConn", "UCONN", "#0C2340"], "130": ["Michigan", "MICH", "#00274C"]},
    "video": {"id": "5DNmRF31ywI", "channel": "March Madness", "length": 7231,
              # YouTube's automatic chapters "Halftime transition" and "Second half starts": rough, for a first guess only
              "marks": {"half": 2858, "second": 3410}},
    # [half, seconds left on the game clock, seconds into the video], each read off the broadcast by a person: one per stretch
    "anchors": [],
    # {"half:clock:kind:ESPN player id": seconds into the video}, single plays a person timed on the page (?check=1)
    "pins": {},
}
BREAK = 75        # real seconds with nothing logged and the clock stopped: long enough that the replay may have cut it


def get(url):
    key = re.sub(r"\W+", "_", url.split("mens-college-basketball/")[1])[:180]
    path = os.path.join(CACHE, key + ".json")
    if os.path.exists(path):
        return json.load(open(path))
    for attempt in range(3):
        try:
            d = json.loads(urllib.request.urlopen(url.replace("http://", "https://"), timeout=25).read())
            break
        except OSError:
            if attempt == 2:
                raise
    os.makedirs(CACHE, exist_ok=True)
    json.dump(d, open(path, "w"))
    return d


def aid(ref):
    return ref["athlete"]["$ref"].split("/athletes/")[1].split("?")[0]


def tid(o):
    return o["$ref"].split("?")[0].split("/")[-1]


def pull(g):
    base = f"{CORE}/events/{g['id']}/competitions/{g['id']}"
    plays = get(f"{base}/plays?limit=1000")
    assert plays["count"] == len(plays["items"]), "ESPN sent only part of the plays"
    plays = plays["items"]
    with ThreadPoolExecutor(8) as ex:
        floor = list(ex.map(lambda p: get(p["personnel"]["$ref"]), plays))
        men = {}
        for t in (g["away"], g["home"]):
            entries = [e for e in get(f"{base}/competitors/{t}/roster")["entries"] if not e.get("didNotPlay")]
            for e, a, s in zip(entries, ex.map(lambda e: get(e["athlete"]["$ref"]), entries),
                               ex.map(lambda e: get(e["statistics"]["$ref"]), entries)):
                box = {x["name"]: x["value"] for c in s["splits"]["categories"] for x in c["stats"]}
                men[str(e["playerId"])] = {"team": t, "name": a["displayName"], "short": a["shortName"], "no": a.get("jersey"),
                                           "starter": bool(e.get("starter")), "box": box}
    on = [{tid(c["competitor"]): [aid(e) for e in c["entries"]] for c in f["playPersonnel"]} for f in floor]
    return plays, on, men


def rising(w):
    """Keep the longest run of real times that never goes backwards; a play logged late gets the time between its neighbours."""
    n = len(w)
    best, prev = [1] * n, [-1] * n
    for i in range(n):
        for j in range(i):
            if w[j] <= w[i] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    i, keep = max(range(n), key=lambda k: best[k]), []
    while i >= 0:
        keep.append(i)
        i = prev[i]
    keep.reverse()
    out = [None] * n
    for a, b in zip(keep, keep[1:]):
        for k in range(a, b):
            out[k] = w[a] + (w[b] - w[a]) * (k - a) / (b - a)
    out[keep[-1]:] = [w[keep[-1]]] * (n - keep[-1])
    out[:keep[0]] = [w[keep[0]]] * keep[0]
    return out, n - len(keep)


def times(g, plays):
    """(real seconds since the tip, stretch number) for every play, and a first guess at each stretch's place in the video.

    A stretch ends at the longest gap of any stoppage with a gap of BREAK or more. Inside one, video time is real time plus a
    constant. The guess for that constant takes the TV timeouts as cut out whole and everything else as left in.
    """
    w = [dt.datetime.fromisoformat(p["wallclock"].replace("Z", "+00:00")).timestamp() for p in plays]
    w, late = rising(w)
    w = [x - w[0] for x in w]
    half = [p["period"]["number"] for p in plays]
    clock = [p["clock"]["value"] for p in plays]
    stops = defaultdict(list)                                  # (half, stopped clock) -> [(gap, play after it)]
    for i in range(1, len(plays)):
        if half[i] == half[i - 1]:
            stops[half[i], clock[i - 1]].append((w[i] - w[i - 1] - (clock[i - 1] - clock[i]), i))
    tv = {(h, c) for h, c, p in zip(half, clock, plays) if p["type"]["text"] == "OfficialTVTimeOut"}
    split = {}
    for k, gaps in stops.items():
        gap, i = max(gaps)
        if gap >= BREAK and k[1] < 1200:
            split[i] = gap if k in tv else 0
    split[half.index(2)] = 0
    stretch, s = [], 0
    for i in range(len(plays)):
        s += i in split
        stretch.append(s)
    cuts = [split[i] for i in sorted(split)]
    m, n1 = g["video"]["marks"], stretch[half.index(2)]        # n1 = the second half's first stretch
    off = [0.0] * (s + 1)
    off[n1 - 1] = m["half"] - w[half.index(2) - 1]
    for k in range(n1 - 2, -1, -1):
        off[k] = off[k + 1] + cuts[k]
    live = next(i for i in range(len(plays)) if half[i] == 2 and clock[i] < 1200)
    off[n1] = m["second"] - (w[live] - (1200 - clock[live]))
    for k in range(n1 + 1, s + 1):
        off[k] = off[k - 1] - cuts[k - 1]
    assert 0 < off[0] and w[-1] + off[-1] < g["video"]["length"], "the first guess runs off the video"
    return w, stretch, late, off


def steady(plays, w):
    """How well real time follows the game clock while the ball is live: the share of quick exchanges within 2 seconds."""
    live = {"JumpShot", "LayUpShot", "DunkShot", "TipShot", "Defensive Rebound", "Offensive Rebound", "Steal", "Lost Ball Turnover"}
    d = [abs(w[i] - w[i - 1] - (q["clock"]["value"] - p["clock"]["value"])) for i, (q, p) in enumerate(zip(plays, plays[1:]), 1)
         if q["period"]["number"] == p["period"]["number"] and q["type"]["text"] in live - {"Lost Ball Turnover"}
         and p["type"]["text"] in live and q["clock"]["value"] > p["clock"]["value"]]
    return sum(x <= 2 for x in d), len(d)


ZONE = {"rim": "At the rim", "pnt": "Rest of the paint", "mid": "Mid-range", "lc3": "Left corner three",
        "rc3": "Right corner three", "ab3": "Above-the-break three"}


def zone(x, y, three):
    """CBB Savant's areas (areaOf in its page), with threes taken from the scorer's word, not from the dot."""
    dx = x - 25
    d = (dx * dx + y * y) ** 0.5
    if three:
        return ("lc3" if dx < 0 else "rc3") if y < 8 else "ab3"
    if d <= 4:
        return "rim"
    return "pnt" if abs(dx) < 6 and y < 13.75 else "mid"


KIND = {"Defensive Rebound": "reb", "Offensive Rebound": "reb", "Steal": "stl", "Block Shot": "blk", "Lost Ball Turnover": "tov"}


def events(g, plays, on, men, at, stretch):
    out, ft = [], None
    for i, p in enumerate(plays):
        kind, text = p["type"]["text"], re.sub(r"\s+", " ", p["text"]).strip().rstrip(".")
        who = [(a.get("type"), aid(a)) for a in p.get("participants", [])]
        who = [(k, a) for k, a in who if a in men]
        e = {"h": p["period"]["number"], "c": int(p["clock"]["value"]), "t": round(at[i]), "s": stretch[i], "i": i,
             "sc": [p["awayScore"], p["homeScore"]]}
        if kind == "MadeFreeThrow":                       # ESPN's type for every free throw, made or not
            a = next((x for x, m in men.items() if m["name"] == SHOOTER.get((e["h"], e["c"], men[who[0][1]]["name"]))), who[0][1])
            made = int(p["scoringPlay"])
            if ft and ft["p"] == a and ft["h"] == e["h"] and ft["c"] == e["c"]:
                ft["fta"] += 1
                ft["pts"] += made
                ft["sc"] = e["sc"]
            else:
                ft = {**e, "k": "ft", "p": a, "fta": 1, "pts": made}
                out.append(ft)
            continue
        if p.get("shootingPlay"):
            a = next(x for k, x in who if k == "shooter")
            three = p["pointsAttempted"] == 3
            assert p["pointsAttempted"] in (2, 3), text       # the box score settles any doubt about a man's threes
            x, y = p["coordinate"]["x"], p["coordinate"]["y"]
            how = "dunk" if "dunk" in text else "layup" if "layup" in text else "jumper"
            e.update(k="fg", p=a, m=int(p["scoringPlay"]), v=3 if three else 2, pts=(3 if three else 2) * int(p["scoringPlay"]),
                     x=x, y=y, z=zone(x, y, three), how=how, d=text)
            help_ = [x for k, x in who if k == "assister"]
            if help_ and e["m"]:
                e["a"] = help_[0]
            out.append(e)
        elif kind in KIND and who:
            e.update(k=KIND[kind], p=who[0][1], d=text)
            if kind == "Offensive Rebound":
                e["o"] = 1
            out.append(e)
    for e in out:
        five = on[e["i"]]
        e["on"] = [sorted(five[g["away"]]), sorted(five[g["home"]])]
        if e["k"] == "ft":
            e["d"] = f"{men[e['p']]['name']} at the line: {e['pts']} of {e['fta']}"
    return out


def tally(evs, men):
    n = {a: defaultdict(int) for a in men}
    for e in evs:
        r = n[e["p"]]
        if e["k"] == "fg":
            r["pts"] += e["pts"]; r["fga"] += 1; r["fgm"] += e["m"]
            if e["v"] == 3:
                r["tpa"] += 1; r["tpm"] += e["m"]
            if "a" in e:
                n[e["a"]]["ast"] += 1
        elif e["k"] == "ft":
            r["pts"] += e["pts"]; r["fta"] += e["fta"]; r["ftm"] += e["pts"]
        else:
            r[e["k"]] += 1
    return n


BOX = {"pts": "points", "fgm": "fieldGoalsMade", "fga": "fieldGoalsAttempted", "tpm": "threePointFieldGoalsMade",
       "tpa": "threePointFieldGoalsAttempted", "ftm": "freeThrowsMade", "fta": "freeThrowsAttempted", "reb": "rebounds",
       "ast": "assists", "stl": "steals", "blk": "blocks", "tov": "turnovers"}


# The play-by-play has Quinn Costello missing the two technical free throws at 4:54 of the first half. ESPN's box score and
# Field Level Media's game story both say Trey McKenney missed them.
SHOOTER = {(1, 294, "Quinn Costello"): "Trey McKenney"}

# ESPN's own two records of this game disagree here. Anything new stops the build.
KNOWN = {"Moustapha Thiam: ast is 0 from the plays, 1 in the box score"}


def key(e):
    return f"{e['h']}:{e['c']}:{e['k']}:{e['p']}"


def tour(g, evs, men, n, U):
    """The four things the demo opens with. Every number in the words is counted here from the same clips the row plays."""
    a = {m["name"]: i for i, m in men.items()}
    who, pg = a["Braylon Mullins"], a["Elliot Cadeau"]
    first = tuple(evs[0]["on"][0])                                       # UConn's five at the first basket: the starters
    assert all(men[i]["starter"] for i in first), "the opening five are not the starters"
    s, us, them = U[g["away"]][first]
    rows = [
        ("mullins", f"How Braylon Mullins got his {n[who]['pts']}",
         f"{n[who]['fgm']} of {n[who]['fga']} from the field, {n[who]['ftm']} of {n[who]['fta']} at the line.",
         lambda e: e["p"] == who and e.get("pts")),
        ("cadeau", "Where Elliot Cadeau's possessions went wrong",
         f"{n[pg]['fga'] - n[pg]['fgm']} misses and {n[pg]['tov']} turnovers from Michigan's point guard.",
         lambda e: e["p"] == pg and (e["k"] == "tov" or (e["k"] == "fg" and not e["m"]))),
        ("five", f"UConn's starting five: {us} to {them}",
         f"Every score in their {int(s) // 60}:{int(s) % 60:02d} together, both ends.",
         lambda e: e.get("pts") and tuple(e["on"][0]) == first),
        ("close", "How the last four minutes went", "Every score by either team from 4:00 left.",
         lambda e: e["h"] == 2 and e["c"] <= 240 and e.get("pts")),
    ]
    return [{"id": i, "title": t, "note": d, "plays": [k for k, e in enumerate(evs) if f(e)]} for i, t, d, f in rows]


def against_box(n, men):
    return [f"{men[a]['name']}: {k} is {n[a][k]} from the plays, {int(m['box'][b])} in the box score"
            for a, m in men.items() for k, b in BOX.items() if n[a][k] != int(m["box"][b])]


def units(g, plays, on, men, evs):
    """Seconds and points for every five. Seconds come from the game clock between one play and the next. Points come from the
    clips themselves (a trip to the line belongs to the five on the floor when it began), so a tap plays exactly those points."""
    sides = (g["away"], g["home"])
    U = {t: {} for t in sides}
    sec = defaultdict(int)
    for i in range(1, len(plays)):
        p, q = plays[i], plays[i - 1]
        ran = (q["clock"]["value"] - p["clock"]["value"]) if p["period"]["number"] == q["period"]["number"] else 0
        k = i - 1 if p["type"]["text"] == "Substitution" else i
        for t in sides:
            five = tuple(sorted(on[k].get(t, [])))
            U[t].setdefault(five, [0, 0, 0])[0] += ran
            for a in five:
                sec[a] += ran
    for e in evs:
        for side, t in enumerate(sides):
            r = U[t].setdefault(tuple(e["on"][side]), [0, 0, 0])
            r[1 if men[e["p"]]["team"] == t else 2] += e.get("pts", 0)
    return U, sec


def main():
    g = GAME
    plays, on, men = pull(g)
    at, stretch, late, guess = times(g, plays)
    near, live = steady(plays, at)
    if near < .9 * live:
        sys.exit(f"STOP: ESPN's real times follow the game clock on only {near} of {live} live exchanges")
    evs = events(g, plays, on, men, at, stretch)
    n = tally(evs, men)
    wrong = against_box(n, men)
    U, sec = units(g, plays, on, men, evs)
    final = [plays[-1]["awayScore"], plays[-1]["homeScore"]]
    print(f"{len(plays)} plays, {len(evs)} clips, {stretch[-1] + 1} stretches, {late} real times out of order; "
          f"real time within 2 s of the clock on {near} of {live} live exchanges; first guesses {[round(x) for x in guess]}")
    for t in U:
        print(g["teams"][t][0], "seconds", sum(r[0] for r in U[t].values()), "points", sum(r[1] for r in U[t].values()),
              "| not five men:", sum(r[0] for f, r in U[t].items() if len(f) != 5), "s")
    off = [f"{m['name']}: {sec[a] / 60:.1f} minutes from the plays, {int(m['box']['minutes'])} in the box score"
           for a, m in men.items() if abs(sec[a] / 60 - m["box"]["minutes"]) > 1]
    short = [t for t in U if sum(r[0] for r in U[t].values()) != 2400 or any(len(f) != 5 for f, r in U[t].items() if r[0])]
    pts = [sum(n[a]["pts"] for a, m in men.items() if m["team"] == t) for t in (g["away"], g["home"])]
    wrong = sorted(set(wrong) ^ KNOWN) + off
    if short:
        wrong.append(f"lineups do not cover 40 minutes with five men: {short}")
    if pts != final or [sum(r[1] for r in U[t].values()) for t in (g["away"], g["home"])] != final:
        wrong.append(f"points {pts} against a final of {final}")
    if wrong:
        sys.exit("STOP: the plays and the box score disagree\n  " + "\n  ".join(wrong))

    keys = [key(e) for e in evs]
    assert len(set(keys)) == len(keys), "two clips share a key"
    assert set(g["pins"]) <= set(keys), "a checked time belongs to no clip"

    order = sorted(men, key=lambda a: -n[a]["pts"])
    ix = {a: i for i, a in enumerate(order)}
    side = {g["away"]: 0, g["home"]: 1}
    doc = {
        "id": g["id"], "date": g["date"], "event": g["event"], "final": final,
        "teams": [[*g["teams"][t], int(t)] for t in (g["away"], g["home"])],
        "video": {k: g["video"][k] for k in ("id", "channel", "length")}, "anchors": g["anchors"], "pins": g["pins"],
        "guess": [round(x) for x in guess], "half": [plays[stretch.index(k)]["period"]["number"] for k in range(len(guess))],
        "tour": tour(g, evs, men, n, U),
        "men": [[int(a), side[men[a]["team"]], men[a]["name"], men[a]["short"], men[a]["no"], round(men[a]["box"]["minutes"])] for a in order],
        "box": [[n[a][k] for k in BOX] for a in order], "boxKeys": list(BOX),
        "units": [[side[t], [ix[a] for a in f], int(r[0]), r[1], r[2]] for t in U for f, r in U[t].items() if any(r)],
        # every play's place on the game clock, its real seconds since the tip, and its stretch
        "line": [[p["period"]["number"], int(p["clock"]["value"]), round(at[i]), stretch[i]] for i, p in enumerate(plays)
                 if not i or (p["clock"]["value"], stretch[i]) != (plays[i - 1]["clock"]["value"], stretch[i - 1])],
        "zones": ZONE,
        "plays": [{**{k: v for k, v in e.items() if k != "i"}, "p": ix[e["p"]], **({"a": ix[e["a"]]} if "a" in e else {}),
                   "on": [[ix[a] for a in f] for f in e["on"]]} for e in evs],
    }
    path = os.path.join(ROOT, "public", "film-room", f"{g['id']}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(doc, f, separators=(",", ":"), ensure_ascii=False)
        f.write("\n")
    print(f"wrote {os.path.relpath(path, ROOT)}: {os.path.getsize(path) / 1024:.0f} KB; box score, minutes, lineups and final all agree")


if __name__ == "__main__":
    main()
