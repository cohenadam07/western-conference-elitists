#!/usr/bin/env python3
"""
injuries.py: how many games each player missed each season, sorted by why (writes injuries.json, read by forecast.py).

Not all missed games say the same thing about the next season (measured in forecast_fit.py, "injuries"), so they are kept in
four piles, counted from the box scores against his team's schedule:

  heals    one absence of 20 games or more with an injury players come back from: broken bones, ACL and other ligaments,
           hands and shoulders, hips, feet and ankles, muscles, backs
  lasts    one absence of 20 games or more with a knee operation, a worn or sore knee, a torn Achilles or patellar tendon,
           or an illness
  nags     shorter absences with the knee, the back or the Achilles
  sat      games missed with no injury on file: not picked, rested, suspended, personal, not on the roster yet

Shorter absences with anything else are left out: they say nothing beyond the minutes they cost.

A torn ACL, Achilles or knee tendon costs about a year whenever it happens, so WHEN it happened says how much of the next
season goes too. "torn" keeps, for each season, everyone who had torn one and had not played since when it ended (or tonight),
with the day: his last game before it, or the day it was reported when that was after the season (the playoffs, the summer).

Reasons: through 2024-25, two public copies of the Pro Sports Transactions injury log (only the counts made from them are kept
here). For 2025-26 on, the NBA's official injury reports on the dates in injury_reports.json, and every night from Dec 22 2026
ESPN's list of open injuries.

  injuries.py tonight                         the season being played, run by gate.py; without the box scores (a run by hand)
                                              it leaves the file as it is
  injuries.py build <player_games> <logs>     every season again. <logs> holds irl.csv and missed.csv (github.com/elap733/
                                              NBA-Injuries-Analysis, data/01_raw) and log.csv (github.com/xcrunner011/
                                              NBA_Injury_Scraper-2015-2025-, injuries_2015-2025.csv)
"""
import bisect
import collections
import concurrent.futures
import csv
import datetime as dt
import glob
import gzip
import json
import os
import re
import sys
import unicodedata
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "injuries.json")
REPORTS = os.path.join(HERE, "injury_reports.json")
FIRST = 2010                       # the first season with a log
LONG = 20                          # games in a row that make a long absence
PILES = ("heals", "lasts", "nags", "sat")
ESPN = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/"

# most telling first: a spell with several reasons on file takes the first that fits
KINDS = [
    ("achilles_tear", "torn Achilles", r"achill+es.*(torn|tear|ruptur|repair|surg)|(torn|tear|ruptur|repair).*achill+es"),
    ("acl", "torn ACL", r"\bacl\b|anterior cruciate"),
    ("tendon_tear", "torn knee tendon", r"(torn|ruptur|repair).*(patellar tendon|quadriceps tendon)|patellar tendon.*(surg|repair|ruptur|torn)"),
    ("meniscus", "torn meniscus", r"menisc"),
    ("knee_surgery", "knee surgery", r"(surg|arthros|microfract|cartilage|debrid|scope).*knee|knee.*(surg|arthros|microfract|cartilage|debrid)"),
    ("knee_ligament", "knee sprain", r"\bmcl\b|\bpcl\b|\blcl\b|medial collateral|(sprain|hyperext).*knee|knee.*(sprain|hyperext)"),
    ("clot", "blood clot", r"blood clot|throm|embol"),
    ("leg_break", "broken bone in the leg or foot", r"(fractur|broken|stress (fracture|reaction|injury)|navicular|jones).*(foot|feet|leg|tibia|fibula|ankle|metatars|toe|shin|navicular|heel|femur)|jones fracture|(foot|leg|tibia|fibula|ankle|metatars).*(fractur|stress reac)"),
    ("knee", "sore knee", r"knee|patell"),
    ("achilles", "sore Achilles", r"achill+es"),
    ("ankle", "ankle", r"ankle"),
    ("foot", "foot", r"foot|feet|heel|plantar|toe\b|metatars|lisfranc|midfoot|arch\b"),
    ("hamstring", "hamstring", r"hamstring"),
    ("calf", "calf", r"calf|soleus|shin|lower leg"),
    ("thigh", "thigh", r"quad|thigh"),
    ("hip", "hip or groin", r"groin|hip\b|adductor|pelvi|hernia|abdom|oblique|core|glute"),
    ("back", "back or neck", r"back\b|disc|disk|spin|lumbar|sacro|neck|cervic|sciati|thoracic"),
    ("shoulder", "shoulder", r"shoulder|rotator|labrum|clavicle|collarbone|pector|\bac joint"),
    ("arm", "hand or arm", r"hand\b|wrist|finger|thumb|elbow|forearm|arm\b|scaphoid|triceps|biceps|metacarp|ucl|\barm|radi|ulnar"),
    ("head", "head or face", r"concuss|head|eye|face|facial|nas|nose|jaw|orbit|dental|tooth|mouth|lacerat|migraine|cheek|cornea"),
    ("chest", "ribs or chest", r"rib|chest|stern|lung|heart|cardi|vein|kidney|liver|cancer|append|myocard"),
    ("illness", "illness", r"ill|flu\b|virus|viral|infect|covid|health and safety|protocol|gastro|stomach|pneum|strep|bronch|fever|sick|sinus|mono|conditioning|isolation|quarant"),
    ("rest", "rest", r"\brest\b|load|manage|maintenance|recovery\b"),
    ("away", "away or suspended", r"personal|family|birth|bereave|death|funeral|paternity|team|suspen|excused|trade|coach|not with|legal|disciplin|arrest|court|visa|passport"),
    ("other", "injury", r"sore|strain|sprain|bruis|contus|surg|injur|tend|fractur|inflam"),
]
KINDS = [(k, words, re.compile(p)) for k, words, p in KINDS]
ORDER = {k: i for i, (k, _, _) in enumerate(KINDS)}
WORDS = {k: w for k, w, _ in KINDS}
HEALS = {"acl", "knee_ligament", "leg_break", "ankle", "foot", "achilles", "hamstring", "calf", "thigh", "hip", "back", "shoulder", "arm", "other"}
LASTS = {"achilles_tear", "tendon_tear", "meniscus", "knee_surgery", "knee", "head", "chest", "clot", "illness"}
SERIOUS = {"achilles_tear", "acl", "tendon_tear", "meniscus", "knee_surgery", "leg_break"}      # enough on its own to miss the season after
TEARS = {"acl", "achilles_tear", "tendon_tear"}
NAGS = {"achilles_tear", "achilles", "tendon_tear", "meniscus", "knee_surgery", "knee", "back"}
# names the logs and reports write another way
ALSO = {"wes matthews": "wesley matthews", "james mcadoo": "james michael mcadoo", "moe harkless": "maurice harkless", "maybyner hilario": "nene", "ron artest": "metta world peace",
        "enes kanter": "enes freedom", "juan hernangomez": "juancho hernangomez", "herb jones": "herbert jones", "d j augustin": "dj augustin", "dj augustine": "dj augustin",
        "george papagiannis": "georgios papagiannis", "alex ajinca": "alexis ajinca", "moe wagner": "moritz wagner", "bj boston": "brandon boston", "qi zhou": "zhou qi",
        "milos tedosic": "milos teodosic", "wes johnson": "wesley johnson", "nicolas claxton": "nic claxton", "bub carrington": "carlton carrington"}


def kind(text):
    t = text.lower()
    if not t or "returned to lineup" in t:
        return None
    return next((k for k, _, p in KINDS if p.search(t)), None)


def plain(name):
    s = unicodedata.normalize("NFKD", name.replace("đ", "d")).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z ]", "", re.sub(r"\([^)]*\)", "", s).replace("-", " "))
    s = " ".join(re.sub(r"\b(jr|sr|ii|iii|iv|v)\b", "", s).split())
    return ALSO.get(s, s)


def day(s):
    return dt.date.fromisoformat(s[:10])


def games(path, y):
    """[(player id, name, team, date)] for everyone who played, and each team's dates."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        t = json.load(f)
    c = {k: i for i, k in enumerate(t["columns"])}
    rows = [(r[c["player_id"]], r[c["player"]], r[c["team"]], day(r[c["date"]])) for r in t["rows"] if (r[c["min"]] or 0) > 0]
    teams = collections.defaultdict(set)
    for _, _, team, d in rows:
        teams[team].add(d)
    return rows, {k: sorted(v) for k, v in teams.items()}


class People:
    """Names to NBA ids: only when one player of that name was in the league about then."""
    def __init__(s, seasons):
        s.ids, s.years = collections.defaultdict(set), {}
        for y, rows in seasons.items():
            for i, n, _, _ in rows:
                s.ids[plain(n)].add(i)
                lo, hi = s.years.get(i, (y, y))
                s.years[i] = (min(lo, y), max(hi, y))
        s.missing = collections.Counter()

    def also(s, names, last):
        """Players from earlier seasons, who may be out for all of this one: {id: name} and {id: last game}."""
        for i, n in names.items():
            y = int(last[i][:4]) - (int(last[i][5:7]) < 8)
            s.ids[plain(n)].add(int(i))
            lo, hi = s.years.get(int(i), (y, y))
            s.years[int(i)] = (min(lo, y), max(hi, y))
        return s

    def find(s, text, y):
        for q in re.split(r"/|•", text):
            hit = [i for i in s.ids.get(plain(q), ()) if s.years[i][0] - 1 <= y <= s.years[i][1] + 2]
            if len(hit) == 1:
                return hit[0]
        s.missing[text] += 1
        return None


def log_events(folder, people):
    """{id: {(date, None, kind, or None for a return)}} from the two copies of the log. An entry stands until the next one."""
    rows = []
    for name, keep in (("irl.csv", lambda d: d < "2015-10-01"), ("missed.csv", lambda d: d < "2015-10-01"), ("log.csv", lambda d: d >= "2015-10-01")):
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            rows += [r for r in csv.DictReader(f) if len(r["Date"] or "") >= 10 and keep(r["Date"])]
    out = collections.defaultdict(set)
    for r in rows:
        d = day(r["Date"])
        for col, back in (("Relinquished", False), ("Acquired", True)):
            if (r[col] or "").strip():
                i = people.find(r[col], d.year - (d.month < 8))
                if i is not None:
                    k = None if back else kind(r["Notes"] or "")
                    if back or k:
                        out[i].add((d, None, k))
    return out


def report_events(people):
    """The same from the official reports: (date, the same date, kind). A report says nothing about the days after it."""
    out = collections.defaultdict(set)
    with open(REPORTS, encoding="utf-8") as f:
        for when, listed in json.load(f)["reports"].items():
            d = day(when)
            for name, why in listed.items():
                last, _, first = name.partition(", ")
                i, k = people.find(f"{first} {last}", d.year - (d.month < 8)), kind(why)
                if i is not None and k:
                    out[i].add((d, d, k))
    return out


def why(events, before, first, last):
    """The most telling reason on file from his last game before the absence to its end; failing that, the last one still open."""
    if not events:
        return None
    lo = first - dt.timedelta(3)
    if before and (first - before).days < 420:
        lo = min(lo, before - dt.timedelta(2))
    hi = last + dt.timedelta(1)
    inside = [ORDER[k] for a, b, k in events if k and a <= hi and (b or a) >= lo]
    if inside:
        return KINDS[min(inside)][0]
    for a, _, k in reversed([e for e in events if e[0] < lo and e[1] is None]):
        if k is None or (first - a).days > 400:
            return None
        return k
    return None


def pile(k, n):
    if k is None or k in ("rest", "away"):
        return "sat"
    if n >= LONG:
        return "heals" if k in HEALS else "lasts"
    return "nags" if k in NAGS else None


def season(rows, teams, events, before):
    """{id: {"n": [games in each pile], "long": [[kind, games]]}} for one season. `before`: {id: the last game he played earlier}."""
    mine = collections.defaultdict(list)
    for i, _, team, d in rows:
        mine[i].append((d, team))
    out = {}
    for i, played in mine.items():
        played.sort()
        gaps = [(played[0][1], None, played[0][0])]
        for (d0, t0), (d1, t1) in zip(played, played[1:]):
            if (d1 - d0).days > (1 if t0 == t1 else 8):       # a traded player gets a week to arrive
                gaps.append((t1, d0, d1))
        gaps.append((played[-1][1], played[-1][0], None))
        n, longs = dict.fromkeys(PILES, 0), []
        for team, a, b in gaps:
            missed = [x for x in teams[team] if (a is None or x > a) and (b is None or x < b)]
            if not missed:
                continue
            k = why(events.get(i), a or before.get(i), missed[0], missed[-1])
            p = pile(k, len(missed))
            if p:
                n[p] += len(missed)
            if p in ("heals", "lasts"):
                longs.append([k, len(missed)])
        out[i] = {"n": [n[p] for p in PILES], "long": longs}
    return out


def whole(events, before, first, last, count):
    """A player who has not played this season at all but was hurt: the season so far is one absence. He counts when the injury
    was listed during it, or was serious enough to cost it; otherwise he was simply out of the league."""
    out = {}
    for i, e in events.items():
        if i in before and (first - before[i]).days < 800:
            k = why(e, before[i], first, last)
            p = pile(k, max(count, LONG))
            if k and p != "sat" and (k in SERIOUS or any(q and (b or a) >= first and a <= last for a, b, q in e)):
                out[i] = {"n": [count if p == q else 0 for q in PILES], "long": [[k, count]]}
    return out


def tears(played, events, before, first, last):
    """{id: the day} for everyone with a tear on file since his last game. `played`: {id: his last game this season}."""
    out = {}
    for i, e in events.items():
        was = played.get(i) or before.get(i)
        if was is None:
            continue
        a = next((a for a, _, k in e if k in TEARS and was <= a <= dt.date(first.year + 1, 9, 30)), None)
        if a is None or (first - a).days > 480:
            continue
        # reported in the season: the day is his last game. Not played at all this season: hurt before it began, whenever it was
        # listed. Reported after the season's last game (in April or later; before that `last` is only last night): that day
        over = a > last and last.year > first.year and last.month >= 4
        out[i] = a if over else was if i in played else min(a, first)
    return out


def pack(s):
    """Only players with something on file: {id: [heals, lasts, nags, sat, [[kind, games], ...]]}."""
    return {str(i): v["n"] + ([v["long"]] if v["long"] else []) for i, v in sorted(s.items()) if any(v["n"])}


def add_season(rows, teams, events, before):
    dates = sorted({d for v in teams.values() for d in v})
    s = season(rows, teams, events, before)
    count = sorted(len(v) for v in teams.values())[len(teams) // 2]
    s.update({i: v for i, v in whole(events, before, dates[0], dates[-1], count).items() if i not in s})
    played = {}
    for i, _, _, d in rows:
        played[i] = max(played.get(i, d), d)
    return s, count, dated(tears(played, events, before, dates[0], dates[-1]))


def last_games(seasons, y):
    out = {}
    for x in sorted(seasons):
        if x < y:
            for i, _, _, d in seasons[x]:
                out[i] = max(out.get(i, d), d)
    return out


def save(data):
    parts = ",\n".join(f' "{y}": {json.dumps(v, separators=(",", ":"))}' for y, v in sorted(data["seasons"].items()))
    rest = {k: v for k, v in data.items() if k != "seasons"}
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(json.dumps(rest, indent=1, ensure_ascii=False)[:-2] + ',\n "seasons": {\n' + parts + "\n }\n}\n")


NOTE = ("Built by pipeline/basketball/contract_value/injuries.py; do not edit by hand. seasons: {first year of the season: {NBA id: [games missed in one long absence with an injury that "
        "heals, in one long absence with one that lasts, in short absences with the knee, back or Achilles, with no injury on file, [[kind, games] for each long absence]]}}. "
        "torn: {season: {id: the day}} for players with a torn ACL, Achilles or knee tendon who had not played since. games: his team's games so far. open: ESPN's list of open injuries by night, the last 400 days, {id: [[first night listed, last night, kind]]}. back: the day ESPN expects each of them back, as of tonight. last: each player's last game "
        "before this season; this: in it. names: theirs.")


def build(folder, logs):
    paths = {int(re.search(r"(\d{4})-\d\d\.json", f).group(1)): f for f in glob.glob(os.path.join(folder, "*.json.gz"))}
    read = {y: games(p, y) for y, p in sorted(paths.items()) if y >= FIRST - 2}
    rows = {y: r for y, (r, _) in read.items()}
    people = People(rows)
    events = log_events(logs, people)
    for i, e in report_events(people).items():
        events[i] |= e
    old = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else {}
    for i, e in (old.get("open") or {}).items():
        events[int(i)] |= {(day(a), day(b), k) for a, b, k in e}
    events = {i: in_order(e) for i, e in events.items()}
    top, seasons, torn, count = max(rows), {}, {}, 0
    for y in range(FIRST, top + 1):
        s, count, torn[str(y)] = add_season(*read[y], events, last_games(rows, y))
        seasons[str(y)] = pack(s)
    save({"note": NOTE, "live": top, "games": count, "open": old.get("open", {}), "last": dated(last_games({y: r for y, r in rows.items() if y >= top - 3}, top)),
          "this": dated(last_games({top: rows[top]}, top + 1)), "names": named(r for y in range(top - 3, top + 1) for r in rows.get(y, ())), "torn": torn, "seasons": seasons})
    print("no match for", sum(people.missing.values()), "lines, most often", people.missing.most_common(8))


def in_order(events):
    return sorted(events, key=lambda x: (x[0], x[2] is not None, x[2] or ""))


def dated(d):
    return {str(i): v.isoformat() for i, v in sorted(d.items())}


def named(rows):
    """{id: his latest name}"""
    return {str(i): n for i, n in sorted({r[0]: r[1] for r in rows}.items())}


def fetch(u):
    for tries in range(3):
        try:
            with urllib.request.urlopen(u.replace("http://", "https://"), timeout=20) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001
            if tries == 2:
                raise


def espn_open():
    """[(name, kind, the day it expects him back or None)] ESPN lists as out tonight."""
    with concurrent.futures.ThreadPoolExecutor(8) as p:
        teams = list(p.map(lambda t: fetch(f"{ESPN}teams/{t}/injuries?limit=100"), range(1, 31)))
        items = list(p.map(fetch, [i["$ref"] for t in teams for i in t["items"]]))
        items = [i for i in items if (i.get("status") or "").lower().startswith("out")]
        names = list(p.map(lambda i: fetch(i["athlete"]["$ref"])["displayName"], items))
    out = []
    for n, i in zip(names, items):
        d = i.get("details") or {}
        k = kind(" ".join(str(d.get(x) or "") for x in ("side", "type", "detail")).replace("Not Specified", ""))
        if k:
            out.append((n, k, d.get("returnDate")))
    if len(out) < 5:
        raise ValueError(f"only {len(out)} open injuries: not believed")
    return out


def hosted(folder, table):
    """Tonight's Data Room files of one NBA table, oldest season first, where pipeline/dataroom/nba.py leaves them."""
    folder = folder or os.environ.get("DATAROOM_HOSTED")
    return sorted(glob.glob(os.path.join(folder, "nba", table, "????-??.json.gz"))) if folder else []


def tonight(folder=None, listed=espn_open, today=None):
    """The season being played, from tonight's box scores and ESPN's open injuries. True if the file was brought up to date."""
    data = json.load(open(OUT, encoding="utf-8"))
    paths = hosted(folder, "player_games")
    if not paths:
        return False
    y = int(re.search(r"(\d{4})-\d\d\.json", paths[-1]).group(1))
    rows, teams = games(paths[-1], y)
    if y > data["live"]:                # the first night of a new season: this one's last games become the earlier ones
        data["last"] = {i: max(d, data["this"].get(i, d)) for i, d in {**data["this"], **data["last"]}.items() if int(d[:4]) >= y - 3}
        data["live"] = y
    elif y < data["live"]:
        raise ValueError(f"the box scores are {y}'s and injuries.json is already on {data['live']}")
    now = today or dt.datetime.now(dt.timezone.utc).date()
    here = named(rows)
    if y == data["live"] and len(here) < 0.9 * len(data["this"]):      # a cut or stand-in file would have everyone else hurt all year
        raise ValueError(f"the box scores have {len(here)} players, and {len(data['this'])} have played this season")
    data["names"] = {**{i: n for i, n in data["names"].items() if i in data["last"]}, **here}
    people = People({y: rows}).also({i: n for i, n in data["names"].items() if i in data["last"]}, data["last"])
    try:
        back = {}
        for name, k, *when in listed():
            i = people.find(name, y)
            if i is None:
                continue
            if when and when[0]:
                back[str(i)] = when[0]
            mine = data["open"].setdefault(str(i), [])
            same = next((e for e in mine if e[2] == k and (now - day(e[1])).days <= 10), None)
            if same:
                same[1] = now.isoformat()
            else:
                mine.append([now.isoformat(), now.isoformat(), k])
        data["back"] = back
    except Exception as x:  # noqa: BLE001
        print(f"injuries: ESPN's list could not be read ({repr(x)[:80]}); the reasons already on file stand")
    data["open"] = {i: e for i, e in ((i, [q for q in e if (now - day(q[1])).days <= 400]) for i, e in data["open"].items()) if e}
    events = collections.defaultdict(set)
    for i, e in data["open"].items():
        events[int(i)] |= {(day(a), day(b), k) for a, b, k in e}
    for i, e in report_events(people).items():
        events[i] |= e
    s, data["games"], data.setdefault("torn", {})[str(y)] = add_season(rows, teams, {i: in_order(e) for i, e in events.items()}, {int(i): day(d) for i, d in data["last"].items()})
    data["seasons"][str(y)] = pack(s)
    data["this"] = dated(last_games({y: rows}, y + 1))
    save(data)
    return True


if __name__ == "__main__":
    if sys.argv[1:2] == ["build"] and len(sys.argv) == 4:
        build(*sys.argv[2:])
    elif sys.argv[1:] == ["tonight"]:
        print("injuries:", "brought up to date" if tonight() else "no box scores here; left as they are")
    else:
        sys.exit(__doc__)
