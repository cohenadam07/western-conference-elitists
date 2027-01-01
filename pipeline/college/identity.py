"""
identity.py — who everyone is. §4 of the spec, and step 5's checks.

    python3 identity.py 2025-26 2024-25 ...
    python3 identity.py --report

The spine is the ESPN athlete id. One source per field:
    height, weight, class, jersey, birthplace   ESPN's season-scoped athlete record (core v2)
    team, games                                 our own game tables: he played for them
    birthdate (internal only, never written     T-Rank's public file, by name within team-season,
      to public/; only age leaves here)         carried forward by id; then CBBD's
    recruit rank, stars, high school            CBBD recruiting rows (joined on CBBD's id)
    NBA person id                               NBA Savant's seed/espn_ids.json

Name matching (T-Rank rows have no ESPN id): exact normalized name within the team-season, then
Jaro-Winkler >= 0.92 within the team, Jr./III and initials handled by namematch.words. T-Rank's
school spellings are learned, not typed: each of its teams maps to the ESPN team most of its
players match exactly. pipeline/college/manual/id_fixes.csv overrides any of it, with a source.

Age is a decimal on Feb 1 of the season, labelled that way everywhere.
"""
import concurrent.futures as cf
import csv
import datetime as dt
import gzip
import json
import os
import sys
import time
from collections import Counter, defaultdict

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "basketball"))

import cbbd_client as CC  # noqa: E402
import config as CF  # noqa: E402
import espn_cbb as E  # noqa: E402
import ncaa_class as NCL  # noqa: E402
import season as SZ  # noqa: E402
from namematch import words  # noqa: E402
import same_player as SP  # noqa: E402

OUT = os.path.join(CC.HOME, "identity")
BIO = os.path.join(CC.HOME, "bio")
REF = os.path.join(CC.HOME, "ref")
CLASS = {1: "Fr", 2: "So", 3: "Jr", 4: "Sr", 5: "Gr", 6: "Gr"}
C_CURRENT_YEAR = 2027
BIO_DAYS = 7            # how old an athlete's record may get in the season in progress


def jaro_winkler(a, b):
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if not la or not lb:
        return 0.0
    w = max(la, lb) // 2 - 1
    ma, mb = [False] * la, [False] * lb
    m = 0
    for i, c in enumerate(a):
        for j in range(max(0, i - w), min(lb, i + w + 1)):
            if not mb[j] and b[j] == c:
                ma[i] = mb[j] = True
                m += 1
                break
    if not m:
        return 0.0
    t, k = 0, 0
    for i in range(la):
        if ma[i]:
            while not mb[k]:
                k += 1
            t += a[i] != b[k]
            k += 1
    jaro = (m / la + m / lb + (m - t / 2) / m) / 3
    p = 0
    for x, y in zip(a[:4], b[:4]):
        if x != y:
            break
        p += 1
    return jaro + p * 0.1 * (1 - jaro)


def bio_due(season, path, now):
    """Is this athlete's record to be asked for? Yes with none on file, and in the season in progress once it is a week
    old. Until Dec 25 2026 a record was read once and kept for good, so the cloud went on with November's heights: LSU's
    7'0" Brice Dessert, read as 5'11" the first time, came out a Guard every night although ESPN now has him right."""
    if not os.path.exists(path):
        return True
    return season == CF.CURRENT and now - os.path.getmtime(path) >= BIO_DAYS * 86400


def fetch_bio(season, eids, log=print):
    """ESPN's season-scoped athlete records, kept small and cached (bio_due says which are asked for). One asked for again
    never loses anything: a failure or a missing record leaves the copy on file, and a field ESPN has since blanked
    keeps its last value."""
    d = os.path.join(BIO, season)
    os.makedirs(d, exist_ok=True)
    year = E.season_year(season)
    now = time.time()
    todo = [e for e in eids if bio_due(season, os.path.join(d, f"{e}.json"), now)]

    def one(eid):
        try:
            a = E.get(f"{E.CORE}/seasons/{year}/athletes/{eid}")
            for other in SP.also(eid):   # one man under two ESPN ids: that season's record may be under the other (B60)
                if a is not None:
                    break
                a = E.get(f"{E.CORE}/seasons/{year}/athletes/{other}")
        except Exception:  # noqa
            return 0
        old = load_bio(season, eid)
        if a is None:
            if not old:
                json.dump({}, open(os.path.join(d, f"{eid}.json"), "w"))
            return 0
        bp = a.get("birthPlace") or {}
        rec = {"name": a.get("displayName"), "first": a.get("firstName"), "last": a.get("lastName"), "ht": a.get("height"), "wt": a.get("weight"), "jersey": a.get("jersey"),
               "city": bp.get("city"), "state": bp.get("state"), "country": bp.get("country"),
               "exp": (a.get("experience") or {}).get("years"), "exp_text": (a.get("experience") or {}).get("displayValue"),
               "headshot": bool((a.get("headshot") or {}).get("href"))}
        rec = {k: old.get(k) if v is None else v for k, v in rec.items()}
        json.dump(rec, open(os.path.join(d, f"{eid}.json"), "w"))
        return 1

    n = 0
    with cf.ThreadPoolExecutor(E.WORKERS) as ex:
        for ok in ex.map(one, todo):
            n += ok
    log(f"{season}: {n}/{len(todo)} athlete records fetched ({len(eids)} players)")


def load_bio(season, eid):
    try:
        return json.load(open(os.path.join(BIO, season, f"{eid}.json")))
    except (OSError, ValueError):
        return {}


def cbbd_refs(seasons, log=print):
    """Rosters per season and recruits per class, once each, cached in ref/."""
    os.makedirs(REF, exist_ok=True)
    for s in seasons:
        y = E.season_year(s)
        p = os.path.join(REF, f"roster-{y}.json")
        if not os.path.exists(p):
            r, _ = CC.get("/teams/roster", season=y)
            json.dump(r, open(p, "w"))
    for y in range(2010, max(E.season_year(s) for s in seasons) + 1):
        p = os.path.join(REF, f"recruits-{y}.json")
        if not os.path.exists(p):
            r, _ = CC.get("/recruiting/players", year=y)
            json.dump(r, open(p, "w"))
    # B343: the class now in its first season is asked for again each week until CBBD has linked it to its players
    y = E.season_year(max(seasons)) - 1
    p = os.path.join(REF, f"recruits-{y}.json")
    if os.path.exists(p) and not linked(json.load(open(p))) and time.time() - os.path.getmtime(p) > RECRUITS_EVERY_H * 3600:
        try:
            r, _ = CC.get("/recruiting/players", year=y)
            if len(r) >= 0.9 * len(json.load(open(p))):
                json.dump(r, open(p + ".tmp", "w"))
                os.replace(p + ".tmp", p)
        except Exception as ex:  # noqa
            log(f"::warning::CBBD's {y} recruiting class was not refreshed ({type(ex).__name__}); the last copy stands")
    log(f"CBBD refs in place; ledger {CC.calls_this_month()}")


def team_map(rows, players):
    """T-Rank's team spelling -> ESPN team id, by which roster its names fall on."""
    by_name = defaultdict(Counter)
    for eid, p in players.items():
        by_name["".join(words(p["name"]))][p["team"]] += 1
    votes = defaultdict(Counter)
    for name, team, dob in rows:
        for t, n in by_name.get("".join(words(name)), {}).items():
            votes[team][t] += 1
    return {k: v.most_common(1)[0][0] for k, v in votes.items() if v.most_common(1)[0][1] >= 3}


def match_torvik(season, players, log=print):
    """{eid: birthdate}. Returns the matches and the log of how each was made."""
    p = os.path.join(CC.HOME, "torvik", f"{season}.json")
    if not os.path.exists(p):
        return {}, Counter()
    rows = json.load(open(p))
    tm = team_map(rows, players)
    by_team = defaultdict(dict)
    for eid, x in players.items():
        by_team[x["team"]]["".join(words(x["name"]))] = eid
    out, how = {}, Counter()
    for name, team, dob in rows:
        if not dob:
            continue
        t = tm.get(team)
        if t is None:
            how["team unknown"] += 1
            continue
        n = "".join(words(name))
        roster = by_team.get(t, {})
        if n in roster:
            out[roster[n]] = dob
            how["exact"] += 1
            continue
        best, bs = None, 0.0
        for cand, eid in roster.items():
            s = jaro_winkler(n, cand)
            if s > bs:
                best, bs = eid, s
        if bs >= 0.92:
            out.setdefault(best, dob)
            how["jaro-winkler"] += 1
        else:
            how["no match"] += 1
    return out, how


def age_on_feb1(dob, season):
    try:
        d = dt.date.fromisoformat(dob) if "-" in dob else dt.datetime.strptime(dob, "%m/%d/%Y").date()
    except ValueError:
        return None
    feb1 = dt.date(int(season[:4]) + 1, 2, 1)
    return round((feb1 - d).days / 365.25, 2)


def current_exp(log=print):
    """Every D1 player's class right now, from today's rosters. One request per team."""
    p = os.path.join(REF, "current-exp.json")
    if os.path.exists(p) and time.time() - os.path.getmtime(p) < 86400 * 6:
        return json.load(open(p))
    teams = E.get(f"{E.SITE}/teams?groups=50&limit=500")["sports"][0]["leagues"][0]["teams"]

    def one(t):
        d = E.get(f"{E.SITE}/teams/{t['team']['id']}/roster") or {}
        return [(a["id"], (a.get("experience") or {}).get("years")) for a in d.get("athletes", [])]

    out = {}
    with cf.ThreadPoolExecutor(E.WORKERS) as ex:
        for rows in ex.map(one, teams):
            out.update({k: v for k, v in rows if v})
    os.makedirs(REF, exist_ok=True)
    json.dump(out, open(p, "w"))
    log(f"current classes for {len(out)} players")
    return out


# seasons in which only another man's games sit under a player's ESPN id (aggregate.SHARED_ID_TEAMS)
OTHER_MAN = {"4067017": {2017, 2018},                   # A.J. Lawson of North Texas; South Carolina's was a freshman in 2018-19
             "66768": {2014, 2015, 2016}}               # Tulane's number 5; Omer Yurtseven came to NC State in 2016-17


def career_span():
    """{eid: (first season year, last season year)} across every season on file. Off the Mac a finished season's own tables
    may not be here; the players it was published with stand in."""
    out = {}
    for s in sorted(set(os.listdir(SZ.OUT)) | set(CF.SEASONS)):
        p = os.path.join(SZ.OUT, s, "ids.json")
        if os.path.exists(p):
            d = json.load(open(p))
            men = d["pos"].keys() | d["names"].keys()
        else:
            men = published_ids(s)
        y = int(s[:4]) + 1
        for e in sorted(men):
            if y in OTHER_MAN.get(e, ()):
                continue
            a = out.get(e)
            out[e] = (a[0] if a else y, y)
    return out


def published_ids(season, public=None):
    """Every player a season was published with."""
    p = os.path.join(public or os.path.join(HERE, "..", "..", "public"), "cbb", "s", f"{season}.json.gz")
    if not os.path.exists(p):
        return set()
    d = json.loads(gzip.decompress(open(p, "rb").read()))
    i = d["cols"].index("id")
    return {str(r[i]) for r in d["players"]}


def published_class(season, public=None):
    """{eid: class} of a finished season as the site shows it. It stands: ESPN keeps only a man's latest class and
    stops at Senior, so a 2025-26 senior who plays on in 2026-27 is a Senior in both, and counting back from today
    would call him a junior in 2025-26 and shift every season before it (138 player seasons, Dec 21 2026)."""
    p = os.path.join(public or os.path.join(HERE, "..", "..", "public"), "cbb", "s", f"{season}.json.gz")
    if season > CF.LAST_FINAL or not os.path.exists(p):
        return {}
    d = json.loads(gzip.decompress(open(p, "rb").read()))
    i, c = d["cols"].index("id"), d["cols"].index("cls")
    ours = {str(r[i]): NCL.counted(season, r[i], r[c]) for r in d["players"]}          # the count is ours; build.py lays the NCAA's over it
    return {e: k for e, k in ours.items() if k and e not in OTHER_MAN}


def listed_class(season):
    """{eid: class} from published lists, for men whose ESPN record has none (seed/classes_listed.json)."""
    with open(os.path.join(HERE, "seed", "classes_listed.json"), encoding="utf8") as fh:
        return {e: v[0] for e, v in json.load(fh)["seasons"].get(season, {}).items()}


def class_in(exp_any, cur, span, eid, year):
    """ESPN's "season-scoped" record returns a player's LATEST class, for every season: Braden Smith
    reads Senior in all four of his years. So class is counted back from an anchor: today's roster for
    a current player, else his last season on file (for a finished season, his last finished one). A fifth-year man, whom ESPN caps at Senior, would
    count back to zero; he counts forward from his first season instead."""
    first, last = span.get(eid, (year, year))
    final = int(CF.LAST_FINAL[:4]) + 1
    if year <= final:                       # a finished season's record was read before the season in progress
        last = min(last, final)
    anchor_year, exp = (C_CURRENT_YEAR, cur[eid]) if eid in cur else (last, exp_any)
    if not exp:
        return None
    n = exp - (anchor_year - year)
    if exp - (anchor_year - first) < 1:
        n = 1 + (year - first)
    return CLASS.get(max(1, min(n, 5)))


def load_ages(season):
    p = os.path.join(OUT, f"ages-{season}.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def fixes():
    p = os.path.join(HERE, "manual", "id_fixes.csv")
    if not os.path.exists(p):
        return {}
    return {r["eid"]: r for r in csv.DictReader(open(p))}


def recruits(seasons):
    """{CBBD athlete id: recruit row}, the most recent class a man appears in."""
    out = {}
    for y in range(2010, max(E.season_year(s) for s in seasons) + 1):
        p = os.path.join(REF, f"recruits-{y}.json")
        if os.path.exists(p):
            for r in json.load(open(p)):
                if r.get("athleteId"):
                    out[r["athleteId"]] = r
    return out


RECRUITS_EVERY_H = 7 * 24
MIN_FRESHMEN_RANKED = 0.15      # 332 of 932 freshmen in 2025-26; under it the class did not join and nothing is written


def linked(rows):
    """Has CBBD tied a recruiting class to its players? It had for 77 to 89% of each class of 2020 to 2025, and for none
    of 2026's on Dec 22 2026, when every 2026 recruit read "Not ranked", No. 1 Tyran Stokes included (B343)."""
    return sum(1 for r in rows if r.get("athleteId")) >= 0.5 * max(1, len(rows))


def recruits_by_name(season):
    """{(ESPN team id, name): recruit row} of the class that enters in `season`, while CBBD has not linked it: his exact
    name and the school he committed to, one recruit only. build() gives it to a freshman, one man only."""
    y = int(season[:4])
    try:
        rows = json.load(open(os.path.join(REF, f"recruits-{y}.json")))
        ros = json.load(open(os.path.join(REF, f"roster-{y + 1}.json")))
    except (OSError, ValueError):
        return {}
    if linked(rows):
        return {}
    espn = {t["teamId"]: str(t["teamSourceId"]) for t in ros if t.get("teamSourceId")}
    out = defaultdict(list)
    for r in rows:
        t = espn.get((r.get("committedTo") or {}).get("id"))
        if t and r.get("name"):
            out[(t, "".join(words(r["name"])))].append(r)
    return {k: v[0] for k, v in out.items() if len(v) == 1}


def roster_keys(season):
    """{eid: (ESPN team id, name)} of every man who played in `season`, by the team he played most for; {} where its tables are not on file."""
    d = os.path.join(SZ.OUT, season)
    try:
        pg = pd.read_pickle(os.path.join(d, "pg.pkl"))
        names = json.load(open(os.path.join(d, "ids.json")))["names"]
    except OSError:
        return {}
    pg = pg[(pg["min"] > 0) | (pg.sec > 0)]
    m = pg.groupby(["eid", "team"])["min"].sum().reset_index().sort_values("min", ascending=False).drop_duplicates("eid")
    return {e: (t, "".join(words(names.get(e, "")))) for e, t in zip(m.eid, m.team)}


def near_recruits(season, span, rosters=roster_keys):
    """{eid: recruit row} of the men whose first season is `season` and whose class CBBD never linked, where that class's
    season is over: the class that entered that fall, the fall before (a redshirt: Jaron Blossomgame) or the fall after
    (an early arrival: Jarnell Stokes). His exact name and the school he committed to. Every man of that name who played
    for that school in the three seasons is a candidate, and two candidates mean none. Of the classes of 2010 to 2025
    only 2012 is unlinked (0 of 347 rows), so no other class changes; a class still in its first season is left to build()."""
    y, out = int(season[:4]), {}
    for c in (y - 1, y, y + 1):
        near = [f"{k}-{str(k + 1)[2:]}" for k in (c - 1, c, c + 1)]
        named = recruits_by_name(near[1]) if near[1] <= CF.LAST_FINAL else {}
        if not named:
            continue
        men, first = defaultdict(set), {}
        for s in near:
            for e, k in rosters(s).items():
                first.setdefault(e, s)               # the first he played in: a redshirt can be listed the year before (Charles Buggs)
                if k in named:
                    men[k].add(e)
        for k, es in men.items():
            e = min(es)
            if len(es) == 1 and first[e] == season and span.get(e, (0, 0))[0] >= c and rosters(season).get(e) == k:
                out[e] = named[k]
    return out


def nba_ids():
    p = os.path.join(HERE, "..", "basketball", "seed", "espn_ids.json")
    try:
        d = json.load(open(p))
    except (OSError, ValueError):
        return {}
    return {str(k): v for k, v in (d.get("ids") or d).items()} if isinstance(d, dict) else {}


def last_ages(season):
    """{eid: his age a year before `season`}, from the latest earlier season on file that has one. Until Dec
    2026 only the season just before counted, so a player who sat a year (a redshirt, a year out of D1) lost
    his age: 106 qualified players in 2026-27 (B53). Ages are on Feb 1, so k seasons back is k - 1 years older
    than the season before."""
    y0, out = int(season[:4]), {}
    for k in range(1, 7):
        p = os.path.join(OUT, f"{y0 - k}-{str(y0 - k + 1)[2:]}.json")
        if os.path.exists(p):
            for e, v in json.load(open(p)).items():
                if v.get("age") is not None:
                    out.setdefault(e, v["age"] + (k - 1))
    return out


def later_ages(season):
    """{eid: his age on Feb 1 of `season`}, counted back from the first later season on file that has one. Where the
    birthdates are (the Mac), they decide and this adds nothing."""
    y0, out = int(season[:4]), {}
    for k in range(1, 7):
        p = os.path.join(OUT, f"{y0 + k}-{str(y0 + k + 1)[2:]}.json")
        if os.path.exists(p):
            for e, v in json.load(open(p)).items():
                if v.get("age") is not None:
                    out.setdefault(e, round(v["age"] - k, 2))
    return out


def published_recs(season, public=None):
    """{eid: his recruiting row} as the nearest other season of his was published with: where the recruiting classes are not
    on file (off the Mac). Where he ranked in high school never changes."""
    out = {}
    for s in sorted((x for x in CF.SEASONS if x != season), key=lambda x: (abs(int(x[:4]) - int(season[:4])), x)):
        p = os.path.join(public or os.path.join(HERE, "..", "..", "public"), "cbb", "s", f"{s}.json.gz")
        if abs(int(s[:4]) - int(season[:4])) > 5 or not os.path.exists(p):
            continue
        d = json.loads(gzip.decompress(open(p, "rb").read()))
        c = {k: i for i, k in enumerate(d["cols"])}
        for r in d["players"]:
            if r[c["stars"]] or r[c["recruit_rank"]]:
                out.setdefault(str(r[c["id"]]), {"stars": r[c["stars"]], "rank": r[c["recruit_rank"]], "hs": r[c["high_school"]]})
    return out


def last_recs(season):
    """{eid: his recruiting row}, from the latest earlier season on file that has one. In 2026-27 CBBD had given 21 men a new id with no recruit tied to
    it, so Tre White (No. 50 of 2022) and Mark Mitchell (No. 20) lost a ranking they had the year before (B627). Where he ranked in high school never changes."""
    y0, out = int(season[:4]), {}
    for k in range(1, 7):
        p = os.path.join(OUT, f"{y0 - k}-{str(y0 - k + 1)[2:]}.json")
        if os.path.exists(p):
            for e, v in json.load(open(p)).items():
                if v.get("rec"):
                    out.setdefault(e, v["rec"])
    return out


def build(seasons, log=print):
    os.makedirs(OUT, exist_ok=True)
    known_dob = {}                      # carried forward by id, oldest season first
    report = {}
    rec = recruits(seasons)
    nba = nba_ids()
    fx = fixes()
    # CBBD rosters: ESPN id -> CBBD id and any birthdate
    cb_id, cb_dob, cb_home = {}, {}, {}
    for s in seasons:
        p = os.path.join(REF, f"roster-{E.season_year(s)}.json")
        if os.path.exists(p):
            for t in json.load(open(p)):
                for x in t["players"]:
                    sid = str(x.get("sourceId"))
                    cb_id[sid] = x["id"]
                    cb_home.setdefault(sid, x.get("hometown") or {})
                    if x.get("dateOfBirth"):
                        cb_dob[sid] = str(x["dateOfBirth"])[:10]
    cur = current_exp(log)
    span = career_span()
    # T-Rank's files before 2022-23 have no birthdate column at all (78 columns, the last a single digit;
    # checked for 2007-08 to 2021-22, Nov 2, 2026), so refetching them will not help. Those
    # seasons take a date from any later season's match, or from NBA Savant for NBA players.
    nba_dob = {}
    bd = os.path.expanduser("~/Basketball-Savant/aging_birthdates.json")
    if os.path.exists(bd):
        raw = json.load(open(bd))
        rev = {str(v): k for k, v in nba.items()}
        for pid, v in raw.items():
            if str(pid) in rev and v:
                nba_dob[rev[str(pid)]] = str(v)[:10]
    for s in sorted(seasons, reverse=True):              # a first pass, newest first, so dates carry back
        p = os.path.join(SZ.OUT, s, "ids.json")
        if not os.path.exists(os.path.join(CC.HOME, "torvik", f"{s}.json")):
            continue
        ids0 = json.load(open(p))
        pg0 = pd.read_pickle(os.path.join(SZ.OUT, s, "pg.pkl"))[["eid", "team", "min"]]
        m0 = pg0.groupby(["eid", "team"])["min"].sum().reset_index().sort_values("min", ascending=False).drop_duplicates("eid").set_index("eid")["team"].to_dict()
        d0, _ = match_torvik(s, {e: {"name": ids0["names"].get(e, ""), "team": t} for e, t in m0.items()})
        for e, v in d0.items():
            known_dob.setdefault(e, v)
    for e, v in nba_dob.items():
        known_dob.setdefault(e, v)
    for s in sorted(seasons):
        d = os.path.join(SZ.OUT, s)
        pg = pd.read_pickle(os.path.join(d, "pg.pkl"))
        prev_age, prev_rec = last_ages(s), last_recs(s)
        next_age = later_ages(s)
        if not rec:                          # no recruiting classes here (off the Mac)
            prev_rec = {**published_recs(s), **prev_rec}
        shown, listed = published_class(s), listed_class(s)
        ids = json.load(open(os.path.join(d, "ids.json")))
        played = pg[(pg["min"] > 0) | (pg.sec > 0)]
        mins = played.groupby(["eid", "team"])["min"].sum().reset_index().sort_values("min", ascending=False)
        main = mins.drop_duplicates("eid").set_index("eid")["team"].to_dict()
        fetch_bio(s, sorted(main), log=log)
        players = {e: {"name": ids["names"].get(e, ""), "team": t} for e, t in main.items()}
        dob, how = match_torvik(s, players, log=log)
        # T-Rank refuses GitHub's runners, so the Mac sends ages for the season in progress (ages only:
        # this branch is public). cloud_cbb.py ages writes them.
        sent = load_ages(s)
        for e, v in dob.items():
            known_dob.setdefault(e, v)
        rows = {}
        src = Counter()
        ages_bad = []
        named = recruits_by_name(s)
        near = near_recruits(s, span)
        same = Counter((t, "".join(words(players[e]["name"]))) for e, t in main.items())
        for e, t in main.items():
            b = load_bio(s, e)
            age, used = None, None
            v = dob.get(e) or known_dob.get(e)
            if v:
                used = "t-rank" if e in dob else "t-rank (other season)"
            elif cb_dob.get(e):
                v, used = cb_dob[e], "cbbd"
            if v is None and prev_age.get(e) and prev_age[e] + 1.0 <= 27:   # the cloud carries ages, never birthdates
                age_c = prev_age[e] + 1.0
                src["last season's age"] += 1
            else:
                age_c = None
            if e in fx and fx[e].get("birthdate"):
                v, used = fx[e]["birthdate"], "manual"
            if v:
                age = age_on_feb1(v, s)
                if age is not None and not 16 <= age <= 27:
                    ages_bad.append([e, players[e]["name"], age])
                    age = None
            if age is None and sent.get(e) is not None:
                age = sent[e]
                src["ages from the Mac"] += 1
            if age is None and age_c is None and next_age.get(e) is not None and 16 <= next_age[e] <= 27:
                age_c = next_age[e]
                src["a later season's age"] += 1
            if age is None and age_c is not None:
                age = round(age_c, 2)
            elif age_c is None:
                src[used or "none"] += 1
            r = rec.get(cb_id.get(e))
            exp = shown.get(e) or class_in(b.get("exp"), cur, span, e, int(s[:4]) + 1) or listed.get(e)
            k = (t, "".join(words(players[e]["name"])))
            if not r and exp == "Fr" and same[k] == 1:
                r = named.get(k)
            if not r and not prev_rec.get(e):
                r = near.get(e)
            rows[e] = {"name": b.get("name") or players[e]["name"], "team": t, "ht": b.get("ht"), "wt": b.get("wt"), "jersey": b.get("jersey"),
                       "cls": exp, "city": b.get("city"), "state": b.get("state"), "country": b.get("country"), "age": age,
                       "headshot": bool(b.get("headshot")), "listed": ids["pos"].get(e),
                       "rec": prev_rec.get(e) if not r else {"stars": r.get("stars"), "rating": r.get("rating"), "rank": r.get("ranking"), "hs": r.get("school"), "year": r.get("year"), "pos": r.get("position")},
                       "nba": nba.get(e)}
        fresh = [r for r in rows.values() if r["cls"] == "Fr"]
        if named and len(fresh) >= 300 and sum(1 for r in fresh if r["rec"]) < MIN_FRESHMEN_RANKED * len(fresh):
            raise SystemExit(f"{s}: {sum(1 for r in fresh if r['rec'])} of {len(fresh)} freshmen have a recruiting rank: the class did not join; nothing written")
        json.dump(rows, open(os.path.join(OUT, f"{s}.json"), "w"), separators=(",", ":"))
        have = sum(1 for r in rows.values() if r["age"] is not None)
        report[s] = dict(players=len(rows), age=have, age_rate=round(have / max(1, len(rows)), 4), sources=dict(src), match=dict(how), ages_out_of_range=ages_bad[:40], n_out=len(ages_bad),
                         cls=sum(1 for r in rows.values() if r["cls"]), ht=sum(1 for r in rows.values() if r["ht"]), recruits=sum(1 for r in rows.values() if r["rec"]), nba=sum(1 for r in rows.values() if r["nba"]))
        log(f"{s}: {report[s]}")
    json.dump(report, open(os.path.join(OUT, "report.json"), "w"), indent=1)
    return report


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    logf = lambda m: print(time.strftime("%H:%M:%S"), str(m)[:900], flush=True)  # noqa: E731
    try:
        cbbd_refs(a, log=logf)
    except CC.BudgetExhausted as e:            # bios still build; recruits wait for next month
        logf(f"CBBD refs skipped: {e}")
    build(a, log=logf)
