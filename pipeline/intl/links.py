"""links.py — who an international player is on WCE's other Savants: NBA, College (CBB) and Draft.

    products = load_products()               # {"nba": [...], "cbb": [...], "draft": [...]}
    links, log = match(intl_people, products)
    links["elABC"] -> {"nba": 1629029, "cbb": None, "draft": "luka-doncic-2018",
                       "rule": {"nba": "name+bdate", "draft": "name+bdate"}}

    python3 pipeline/intl/links.py           # self-test, source coverage, and a run on the
                                             # EuroLeague people file when it is on this Mac

Never a guess. Three rules, tried in this order per product; the first that yields exactly one
person wins, and a rule that yields two or more stops the search for that product (ambiguous: no
link, logged as a near-miss) rather than falling through to a looser rule:

  1. name+bdate        the same normalized name and the same birthdate, both sides dated
  2. name+year+ht      the same normalized name, the same birth year, heights within 3 cm
  3. jw+bdate          Jaro-Winkler >= 0.92 on the normalized names and the same birthdate
                       (blocked by birthdate: only people born that day are ever compared)

Middle names. Each rule tries the whole name first, then a shorter one, labelled "-sub": rule 1
lets either side's name be any subset of the other's of two tokens or more ("ANTETOKOUNMPO, GIANNIS
SINA UGO" <-> "Giannis Antetokounmpo"), because the exact date carries it; rule 2 allows one
dropped token only. Both sides dropping a different token is contradiction (two different middle
names) and never matches.

Rule 2 fires only where both sides carry a full birthdate (no source here has a birth year alone),
so in practice it is the same name, year and height with a date typed differently: Marko Jaric and
Zaza Pachulia day/month swapped, Kristaps Porzingis 122 days off on the EuroLeague's file.

Rule 3 has two guards, because a fuzzy name on an exact date is how twins and birthday-sharing
namesakes get through: the surnames alone must reach JW 0.92 ("Jonathan Klussmann" and "Jonathan
Kuminga" share a birthday and score 0.94 on the whole name), and the given names must be one name
(see given_ok: Ronell and Donell Taylor, Mark and Erik Czumbel are refused). The guard also refuses
real nicknames that are not prefixes (Kenny/Kenneth Anderson, Nate/Nathan Jawai, Gigi/Luigi Datome);
they land in the log as "twin guard" near-misses for a manual row.

pipeline/intl/manual/id_fixes.csv overrides all of it, one row per decision, with its source:
    wce_intl_id,product,product_id,action,source       action: link | block
A link wins outright ("manual"). A block removes that product id from the man's candidates
before any rule runs; product_id "*" (or empty) blocks the product entirely.

Names. namematch.words() (diacritics, ı/đ/ø/ł/ß/æ, Jr./II/III) on the given-name-first form
("JONES, KAI" is turned around at the comma), then every token is canonicalized the same way on
both sides, so that spellings of one name land on one key: đ/dj -> d (Đorđević, Djordjevic,
Dordevic); Greek gi/yi before a vowel and then y -> i (Giannis, Yannis; Papagiannis, Papayiannis;
Sergey, Sergei); ou -> u; ch/kh -> h; mp/mb -> b (Charalampos, Charalambos, Haralabos); ph -> f;
x -> ks; ue/oe/ae -> u/o/a (Mueller, Müller); doubled letters collapsed. Lithuanian, Latvian and
Turkish letters (ū ė š ş ğ ç ö ü ņ) fall out of NFKD. A name is matched as a set of tokens (word
order does not matter) and also as its tokens joined ("de Larrea" <-> "DELARREA"). Every transform
runs on both sides, so it can merge two spellings of one name but never invents a link: every rule
still needs a birthdate, or a year and a height.

The log has a row for every link (rule, and in `note` which source dated the product side) and for
every near-miss, for a product left unlinked: same full name with a different or missing birthdate
(the gap in days, or "day/month swapped"); JW 0.88-0.92 on the same birthdate; JW >= 0.92 refused
by a guard; rule 2's name and year with heights 3-6 cm apart; any rule that found several people
("likely one man under several product ids" when they share name and date: ESPN keeps duplicate
athlete records). A product id linked from two intl ids gets a "note:" row (the EuroLeague file has
duplicate people too). No row ever carries a birthdate, so the log can be written to disk.

Birthdates are private. This module reads them and returns them in memory; it writes nothing but
the empty id_fixes.csv header, and nothing it returns should go under public/ with the dates in it.

SOURCES (read-only, no network; measured Dec 2 2026; `python3 links.py` reprints the counts)
  NBA Savant, 5,201 people (every NBA player, 1946-47 on), id = NBA person id
    name, height, years   PlayerIndex, historical, the newest season cached by savant_engine.call()
                          (~/Basketball-Savant/cache/<md5>.json); "6-10" -> cm. 5,153 heights. These
                          are the NBA's current listings, not heights at the time.
    birthdate             ~/Basketball-Savant/aging_birthdates.json (2,859: every Savant player 1979-80
                          on), then CommonPlayerInfo frames in the same cache (+58, 2026-27 rookies);
                          2,917 dated. public/savant-data.json's own birthdate disagrees for 2 men
                          (Samuel Dalembert, Luke Schenscher, a year apart); both are kept and either
                          matches. 38 players active since 2000 have no date anywhere on this Mac
                          (Tarik Biberovic of Fenerbahce among them): links for them are manual rows.
  CBB Savant, 31,517 people (every D1 player on file: 2009-10, 2010-11, 2013-14 on), id = ESPN id
    name, team, height    ~/Basketball-Savant/out/cbb/identity/<season>.json (ESPN's athlete record,
                          inches; 31,193 heights); the latest season's name wins
    birthdate             identity.py's own order: identity.match_torvik() on T-Rank's file, by name
                          within the team-season (T-Rank dates 2022-23 on only), carried across seasons
                          by id; NBA Savant's date through seed/espn_ids.json; CBBD's roster
                          dateOfBirth inside identity.py's 16-27 age window (_cbbd_dates). 19,674 dated
                          (T-Rank 10,225; CBBD alone 9,259). By a man's last season: 2009-10 to
                          2014-15 59-81% dated (CBBD), 2015-16 to 2021-22 only 11-47%, 2022-23 on 98%.
                          The gap is the 2016-2022 college classes, the Americans now in EuroCup and
                          EuroLeague: an undated man links only by a manual row.
  Draft Savant, 540 prospects (2010-2025 first rounds, 30 a class; 2026 both rounds, 60), id = page id
    everything            public/data.json, the file draft-savant.html loads: name, birthdate (534),
                          height in inches at m.height.v (406), pre-draft team in "college" (an
                          international reads "Valencia Basket (Spain ACB, not NCAA)", or "" for the
                          2010-2020 backfill). 82 came from outside the NCAA (non_ncaa). The 6 undated
                          are all 2025 internationals (Essengue, Yang Hansen, Beringer, Traoré, Saraf,
                          Hugo González) and 68 of the 82 have no height, so those 6 need manual rows.

On the EuroLeague engine's people file (12,673 people, Dec 2 2026), in about 2 s: NBA 1,034 linked
(973 name+bdate), CBB 1,330, Draft 124; Sergio de Larrea, Nikola Topić, Karim López and Jack Kayil
link to their Draft Savant ids by name+bdate.
"""
import csv
import datetime as dt
import glob
import hashlib
import itertools
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "pipeline", "basketball"))
sys.path.insert(0, os.path.join(REPO, "pipeline", "college"))

from namematch import words  # noqa: E402
import identity as CBBID  # noqa: E402  (CBB's own Torvik join and its Jaro-Winkler)

jaro_winkler = CBBID.jaro_winkler          # standard: p = 0.1, common prefix up to 4

BS = os.environ.get("BASKETBALL_SAVANT") or os.path.expanduser("~/Basketball-Savant")
NBA_CACHE = os.path.join(BS, "cache")
NBA_BDATES = os.path.join(BS, "aging_birthdates.json")
CBB_HOME = CBBID.CC.HOME
PUBLIC = os.path.join(REPO, "public")
FIXES = os.path.join(HERE, "manual", "id_fixes.csv")
FIX_HEADER = ["wce_intl_id", "product", "product_id", "action", "source"]
PRODUCTS = ("nba", "cbb", "draft")

JW_LINK, JW_NEAR = 0.92, 0.88
HT_LINK, HT_NEAR = 3, 6                    # cm
_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}
_NOT_NCAA = {"G League Ignite", "Overtime Elite"}         # pre-draft teams with no "(country)"


# ---------------------------------------------------------------- names

def _canon(t):
    t = t.replace("dj", "d")                               # Serbian/Croatian đ (words() made it d)
    t = re.sub(r"[gy]i(?=[aeiou])", "y", t)                # Greek: Giannis / Yiannis / Yannis
    t = t.replace("y", "i")                                # ... and Sergey / Sergei, -iy / -i
    t = t.replace("ou", "u").replace("kh", "h").replace("ch", "h").replace("ph", "f")
    t = t.replace("ue", "u").replace("oe", "o").replace("ae", "a")   # German: Mueller / Müller
    t = t.replace("mp", "b").replace("mb", "b").replace("x", "ks")
    return re.sub(r"(.)\1+", r"\1", t)                     # doubled letters


def tokens(name):
    """Canonical tokens, given name first. "JONES, KAI" and "Kai Jones" both -> ["kai", "jones"]."""
    s = name or ""
    if "," in s:
        sur, given = s.split(",", 1)
        s = f"{given} {sur}"
    w = [x for x in words(s) if x not in _SUFFIXES] or words(s)
    return [c for c in (_canon(x) for x in w) if c]


def given(name):
    """The first canonical token of the given name: after the comma when there is one, else first."""
    s = name or ""
    if "," in s:
        s = s.split(",", 1)[1]
    t = tokens(s)
    return t[0] if t else ""


def surnames(name):
    """The forms a surname can take: before the comma when there is one, else everything after the
    first token; joined, and each token alone (a second surname, a middle name)."""
    s = name or ""
    if "," in s:
        t = tokens(s.split(",", 1)[0])
    else:
        t = tokens(s)[1:]
    return {"".join(t)} | set(t) if t else set()


def surname_ok(a, b):
    """Rule 3's other guard: JW rewards a shared start, so "Jonathan Klussmann" and "Jonathan
    Kuminga", born the same day, score 0.92 on the whole name. The surnames must reach 0.92 too."""
    return any(jaro_winkler(x, y) >= JW_LINK for x in a for y in b)


def given_ok(a, b):
    """Rule 3's twin guard. Twins share a surname and a birthdate, so a fuzzy name on an exact date
    links only when the given names are one name: equal, one a prefix of the other (Chris /
    Christopher, Santi / Santiago), or the same initial and JW >= 0.90 (Victor / Viktor). Ronell /
    Donell Taylor and Mark / Erik Czumbel, twins on the EuroLeague people file, are refused; so are
    true nicknames that are not prefixes (Kenny / Kenneth, Nate / Nathan, Gigi / Luigi), which go to
    the near-miss log for a manual row."""
    if not a or not b:
        return False
    if a == b or (min(len(a), len(b)) >= 2 and (a.startswith(b) or b.startswith(a))):
        return True
    return a[0] == b[0] and jaro_winkler(a, b) >= 0.90


def _forms(tk):
    """(full, drop-one, any-subset) keys. A key is the sorted token tuple or the tokens joined in
    order. Subsets keep two tokens or more; a name of over seven tokens gets drop-one only."""
    def keys(t):
        return {("s",) + tuple(sorted(t)), ("c", "".join(t))}
    full = keys(tk) if tk else set()
    one, every = set(), set()
    if len(tk) >= 3:
        for i in range(len(tk)):
            one |= keys(tk[:i] + tk[i + 1:])
        every = set(one)
        if len(tk) <= 7:
            for r in range(2, len(tk) - 1):
                for c in itertools.combinations(range(len(tk)), r):
                    every |= keys([tk[i] for i in c])
    return full, one - full, every - full


def _strings(tk):
    """The strings Jaro-Winkler compares: given-first order, sorted order, and drop-one forms."""
    out = {" ".join(tk), " ".join(sorted(tk))}
    if len(tk) >= 3:
        for i in range(len(tk)):
            out.add(" ".join(tk[:i] + tk[i + 1:]))
    return out


# ---------------------------------------------------------------- small helpers

def _iso(v):
    """'YYYY-MM-DD' or None, from ISO, ISO-with-time or m/d/Y."""
    if not v:
        return None
    s = str(v).strip()
    try:
        if re.match(r"\d{4}-\d{2}-\d{2}", s):
            d = dt.date.fromisoformat(s[:10])
        else:
            d = dt.datetime.strptime(s, "%m/%d/%Y").date()
    except ValueError:
        return None
    return d.isoformat() if 1900 < d.year < 2020 else None


def _cm_from_ft(h):
    m = re.match(r"^\s*(\d)-(\d{1,2})\s*$", str(h or ""))
    return round((int(m.group(1)) * 12 + int(m.group(2))) * 2.54) if m else None


def _cm_from_in(h):
    try:
        x = float(h)
    except (TypeError, ValueError):
        return None
    return round(x * 2.54) if 60 <= x <= 96 else None


def _md5_path(name, params, frame=0):
    """savant_engine.call()'s cache file for one request (same key scheme, read-only)."""
    raw = name + json.dumps(params, sort_keys=True) + f"#f{frame}"
    return os.path.join(NBA_CACHE, hashlib.md5(raw.encode()).hexdigest() + ".json")


def _frame_rows(path):
    """A pandas to_json(orient='columns') frame as a list of row dicts."""
    d = json.load(open(path))
    cols = list(d)
    keys = list(d[cols[0]]) if cols else []
    return [{c: d[c].get(k) for c in cols} for k in keys]


def _person(pid, name, dates, ht_cm, **extra):
    """dates: [(date | None, source)], best source first. bdate is the first; bdate_alt holds any
    other source's different date; bdate_src names the source(s) of each."""
    src = {}
    for d, s in dates:
        if d:
            src[d] = f"{src[d]}+{s}" if d in src else s
    ds = list(src)
    p = {"id": pid, "name": name, "bdate": ds[0] if ds else None, "bdate_alt": ds[1:], "bdate_src": src, "ht_cm": ht_cm}
    p.update(extra)
    return p


# ---------------------------------------------------------------- loaders

def load_nba(stats=None):
    stats = stats if stats is not None else {}
    index, src = None, None
    for y in range(dt.date.today().year + 1, 2015, -1):
        s = f"{y}-{str(y + 1)[2:]}"
        p = _md5_path("PlayerIndex", dict(season=s, league_id="00", historical_nullable="1"))
        if os.path.exists(p):
            index, src = _frame_rows(p), f"PlayerIndex {s} (historical)"
            break
    if index is None:
        raise FileNotFoundError(f"no historical PlayerIndex frame in {NBA_CACHE}")
    index = [r for r in index if r.get("STATS_TIMEFRAME") in (None, "Career", "Season")] or index
    aging = {int(k): _iso(v) for k, v in json.load(open(NBA_BDATES)).items()}
    sav = {}
    sp = os.path.join(PUBLIC, "savant-data.json")
    if os.path.exists(sp):
        d = json.load(open(sp))
        for s in d.get("seasons", []):
            for x in d["data"][s]["players"]:
                if isinstance(x.get("id"), int) and x.get("birthdate"):
                    sav[x["id"]] = _iso(x["birthdate"])
    out, cpi_n = [], 0
    seen = set()
    for r in index:
        pid = int(r["PERSON_ID"])
        if pid in seen:
            continue
        seen.add(pid)
        dates = [(aging.get(pid), "aging_birthdates")]
        if not dates[0][0]:
            cp = _md5_path("CommonPlayerInfo", dict(player_id=pid))
            if os.path.exists(cp):
                rows = _frame_rows(cp)
                if rows and _iso(rows[0].get("BIRTHDATE")):
                    dates = [(_iso(rows[0]["BIRTHDATE"]), "CommonPlayerInfo")]
                    cpi_n += 1
        dates.append((sav.get(pid), "savant-data"))
        name = f"{r.get('PLAYER_FIRST_NAME') or ''} {r.get('PLAYER_LAST_NAME') or ''}".strip()
        out.append(_person(pid, name, dates, _cm_from_ft(r.get("HEIGHT")),
                           from_year=_int(r.get("FROM_YEAR")), to_year=_int(r.get("TO_YEAR")),
                           country=r.get("COUNTRY"), college=r.get("COLLEGE")))
    stats["nba"] = {"source": src, "people": len(out), "bdate": sum(1 for p in out if p["bdate"]),
                    "bdate_aging": sum(1 for p in out if aging.get(p["id"])), "bdate_cpi": cpi_n,
                    "bdate_alt": sum(1 for p in out if p["bdate_alt"]), "ht": sum(1 for p in out if p["ht_cm"]),
                    "since_2000": sum(1 for p in out if (p["to_year"] or 0) >= 2000),
                    "since_2000_dated": sum(1 for p in out if (p["to_year"] or 0) >= 2000 and p["bdate"])}
    return out


def _int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def load_cbb(stats=None):
    stats = stats if stats is not None else {}
    idir = os.path.join(CBB_HOME, "identity")
    seasons = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.join(idir, "*.json"))
                     if re.match(r"\d{4}-\d{2}\.json$", os.path.basename(f)))
    people, torvik = {}, {}
    how = Counter()
    for s in seasons:
        rows = json.load(open(os.path.join(idir, f"{s}.json")))
        for eid, r in rows.items():
            p = people.setdefault(eid, {"id": eid, "seasons": [], "teams": []})
            p["seasons"].append(s)
            p["name"] = r.get("name") or p.get("name")
            if r.get("team") and r["team"] not in p["teams"]:
                p["teams"].append(r["team"])
            if r.get("ht"):
                p["ht_in"] = r["ht"]
            if r.get("nba"):
                p["nba"] = r["nba"]
        dob, h = CBBID.match_torvik(s, {e: {"name": r.get("name") or "", "team": r.get("team")} for e, r in rows.items()})
        how.update(h)
        for e, v in dob.items():
            v = _iso(v)
            if v:
                torvik.setdefault(e, []).append(v)
    espn_nba = CBBID.nba_ids()
    nba_bd = {int(k): _iso(v) for k, v in json.load(open(NBA_BDATES)).items()} if os.path.exists(NBA_BDATES) else {}
    cbbd, cbbd_bad = _cbbd_dates(people)
    out = []
    n_t = n_n = n_c = n_conflict = 0
    for eid, p in people.items():
        tv = [d for d, _ in Counter(torvik.get(eid, [])).most_common()]
        nid = p.get("nba") or espn_nba.get(eid)
        nb = nba_bd.get(_int(nid)) if nid else None
        cd = cbbd.get(eid)
        n_t += bool(tv)
        n_n += bool(nb) and not tv
        n_c += bool(cd) and not tv and not nb
        dates = [(d, "t-rank") for d in tv] + [(nb, "nba"), (cd, "cbbd")]
        if len({d for d, _ in dates if d}) > 1:
            n_conflict += 1
        out.append(_person(eid, p["name"], dates, _cm_from_in(p.get("ht_in")),
                           seasons=p["seasons"], teams=p["teams"], nba=_int(nid)))
    stats["cbb"] = {"source": f"{idir}/<season>.json, {seasons[0]}..{seasons[-1]} ({len(seasons)} seasons)",
                    "people": len(out), "bdate": sum(1 for p in out if p["bdate"]), "bdate_torvik": n_t,
                    "bdate_nba_only": n_n, "bdate_cbbd_only": n_c, "cbbd_rows_refused": cbbd_bad,
                    "bdate_conflicting_sources": n_conflict,
                    "ht": sum(1 for p in out if p["ht_cm"]), "torvik_join": dict(how)}
    return out


def _cbbd_dates(people):
    """{espn id: birthdate} from CBBD's rosters, identity.py's last-resort source, held to the same
    window identity.py holds every date to: 16 to 27 years old on Feb 1 of that roster's season.
    That window is what removes CBBD's junk: 1900-01-01 placeholders and record-creation stamps
    (Sept 2003, Oct 2004) filed as birthdates on ~14k rows. What survives agrees with T-Rank or NBA
    Savant on 507 of the 525 men both date (96.6%; measured Dec 2 2026)."""
    out, bad = {}, 0
    for f in sorted(glob.glob(os.path.join(CBB_HOME, "ref", "roster-*.json"))):
        y = _int(os.path.basename(f)[7:11])
        if not y:
            continue
        for t in json.load(open(f)):
            for x in t.get("players") or []:
                e, d = str(x.get("sourceId")), _iso(x.get("dateOfBirth"))
                if not d or e not in people:
                    continue
                if 16 <= (dt.date(y, 2, 1) - dt.date.fromisoformat(d)).days / 365.25 <= 27:
                    out.setdefault(e, d)
                else:
                    bad += 1
    return out, bad


def load_draft(stats=None):
    stats = stats if stats is not None else {}
    path = os.path.join(PUBLIC, "data.json")
    rows = json.load(open(path))["players"]
    out = []
    for r in rows:
        h = ((r.get("m") or {}).get("height") or {}).get("v")
        team = r.get("college") or None
        intl = not r.get("conference") and (not team or "(" in team or team in _NOT_NCAA)
        out.append(_person(r["id"], r["name"], [(_iso(r.get("birthdate")), "data.json")], _cm_from_in(h),
                           draft_year=r.get("draft_year"), pick=r.get("draft_pick"), team=team,
                           non_ncaa=bool(intl)))
    stats["draft"] = {"source": path, "people": len(out), "bdate": sum(1 for p in out if p["bdate"]),
                      "ht": sum(1 for p in out if p["ht_cm"]), "non_ncaa": sum(1 for p in out if p["non_ncaa"])}
    return out


def load_public():
    """The products as far as the published files go, for a machine without the Mac's private caches: NBA Savant's
    players with a birthdate and the draft file. No college: its published ages can be stand-ins made from class."""
    men = {}
    for f in ("savant-data.json", "savant-current.json"):
        d = json.load(open(os.path.join(PUBLIC, f)))
        for s in d["seasons"]:
            for x in d["data"][s]["players"]:
                if isinstance(x.get("id"), int) and x.get("birthdate"):
                    men[x["id"]] = (x["name"], _iso(x["birthdate"]))
    return {"nba": [_person(i, n, [(b, "savant-data")], None) for i, (n, b) in sorted(men.items())], "cbb": [], "draft": load_draft()}


def load_products(stats=None):
    """{"nba": [...], "cbb": [...], "draft": [...]}. Each person: id, name, bdate|None, bdate_alt
    (other sources' differing dates), ht_cm|None, plus seasons/teams/years for a reader."""
    return {"nba": load_nba(stats), "cbb": load_cbb(stats), "draft": load_draft(stats)}


# ---------------------------------------------------------------- index

class _Index:
    def __init__(self, people):
        self.by_id = {}
        self.full, self.one, self.every, self.by_date = (defaultdict(set) for _ in range(4))
        self.tk, self.given, self.sur, self.dates, self.years, self.strs = {}, {}, {}, {}, {}, {}
        for p in people:
            pid = p["id"]
            tk = tokens(p.get("name"))
            if not tk:
                continue
            self.by_id[pid] = p
            self.tk[pid] = tk
            self.given[pid] = given(p.get("name"))
            self.sur[pid] = surnames(p.get("name"))
            ds = {d for d in [p.get("bdate")] + list(p.get("bdate_alt") or []) if d}
            self.dates[pid] = ds
            self.years[pid] = {d[:4] for d in ds}
            full, one, every = _forms(tk)
            for k in full:
                self.full[k].add(pid)
            for k in one:
                self.one[k].add(pid)
            for k in every:
                self.every[k].add(pid)
            for d in ds:
                self.by_date[d].add(pid)
            self.strs[pid] = _strings(tk)


def _days(a, b):
    return abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)


def _date_gap(ad, bd):
    """Why two date sets differ, without naming a date."""
    if not ad:
        return "bdate missing (intl)"
    if not bd:
        return "bdate missing (product)"
    best = min(((a, b) for a in ad for b in bd), key=lambda ab: _days(*ab))
    a, b = best
    if a[:4] == b[:4] and a[5:7] == b[8:10] and a[8:10] == b[5:7]:
        return "bdate day/month swapped"
    return f"bdate differs by {_days(a, b)} days"


def _one(ix, intl, product, blocked, log_rows, base):
    """(product id, rule) or (None, None), appending near-misses to log_rows."""
    tk = tokens(intl.get("name"))
    if not tk:
        return None, None
    ds = {intl["bdate"]} if intl.get("bdate") else set()
    yrs = {d[:4] for d in ds}
    ht = intl.get("ht_cm")
    full, one, every = _forms(tk)
    ok = lambda pid: pid not in blocked and "*" not in blocked  # noqa: E731

    def tier_a():
        return {pid for k in full for pid in ix.full.get(k, ()) if ok(pid)}

    def tier_b(mine, theirs):
        c = {pid for k in full for pid in theirs.get(k, ())}
        c |= {pid for k in mine for pid in ix.full.get(k, ())}
        return {pid for pid in c if ok(pid)}

    def near(pid, why):
        log_rows.append(dict(base, product=product, product_id=pid, product_name=ix.by_id[pid]["name"], rule=f"near-miss:{why}"))

    def ambiguous(cands, rule):
        same = len({tuple(ix.tk[pid]) for pid in cands}) == 1 and len({frozenset(ix.dates[pid]) for pid in cands}) == 1
        hint = "; one name and date on every one: likely one man under several product ids" if same and ix.dates[next(iter(cands))] else ""
        for pid in sorted(cands, key=str):
            near(pid, f"ambiguous {rule} ({len(cands)} people{hint})")
        return None, None

    a, b, b1 = tier_a(), tier_b(every, ix.every), tier_b(one, ix.one)
    # rule 1: any subset of two tokens or more, the date is the evidence
    if ds:
        for cands, rule in ((a, "name+bdate"), (b, "name+bdate-sub")):
            hit = {pid for pid in cands if ix.dates[pid] & ds}
            if len(hit) == 1:
                return next(iter(hit)), rule
            if len(hit) > 1:
                return ambiguous(hit, rule)
    # rule 2
    if yrs and ht:
        for cands, rule in ((a, "name+year+ht"), (b1, "name+year+ht-sub")):   # drop one token only
            hit = {pid for pid in cands if ix.years[pid] & yrs and ix.by_id[pid]["ht_cm"] and abs(ix.by_id[pid]["ht_cm"] - ht) <= HT_LINK}
            if len(hit) == 1:
                return next(iter(hit)), rule
            if len(hit) > 1:
                return ambiguous(hit, rule)
    # rule 3
    jw_hit, jw_near, jw_refused = set(), {}, {}
    if ds:
        istr = _strings(tk)
        ig, isur = given(intl.get("name")), surnames(intl.get("name"))
        for d in ds:
            for pid in ix.by_date.get(d, ()):
                if not ok(pid):
                    continue
                s = max(jaro_winkler(x, y) for x in istr for y in ix.strs[pid])
                if s >= JW_LINK and not surname_ok(isur, ix.sur[pid]):
                    jw_refused[pid] = (s, "surnames differ")
                elif s >= JW_LINK and not given_ok(ig, ix.given[pid]):
                    jw_refused[pid] = (s, "given names differ (twin guard)")
                elif s >= JW_LINK:
                    jw_hit.add(pid)
                elif s >= JW_NEAR:
                    jw_near[pid] = s
        if len(jw_hit) == 1:
            return next(iter(jw_hit)), "jw+bdate"
        if len(jw_hit) > 1:
            return ambiguous(jw_hit, "jw+bdate")
    # near-misses, for a product left unlinked
    for pid in sorted(a, key=str):
        why = _date_gap(ds, ix.dates[pid])
        ph = ix.by_id[pid]["ht_cm"]
        if yrs & ix.years[pid] and ht and ph and HT_LINK < abs(ph - ht) <= HT_NEAR:
            why += f"; same year, height {abs(ph - ht)} cm off"
        near(pid, f"same name, {why}")
    for pid in sorted(b - a, key=str):
        if ix.years[pid] & yrs:
            near(pid, f"name with a middle token dropped, {_date_gap(ds, ix.dates[pid])}")
    for pid, s in sorted(jw_near.items(), key=lambda kv: -kv[1]):
        near(pid, f"jw {s:.3f} with the same bdate")
    for pid, (s, why) in sorted(jw_refused.items(), key=lambda kv: -kv[1][0]):
        near(pid, f"jw {s:.3f} with the same bdate, {why}")
    return None, None


def _note(ix, pid, rule, ip):
    """Which source dated the product side of a link, and for rule 2 how far apart the dates are.
    Never the date itself."""
    p = ix.by_id.get(pid)
    if not p or rule == "manual":
        return ""
    src = p.get("bdate_src") or {}
    d = ip.get("bdate")
    if d in src:
        return f"product date from {src[d]}"
    if rule.startswith("name+year+ht"):
        return f"{_date_gap({d} if d else set(), set(src))}; product dates from {'/'.join(sorted(set(src.values())))}"
    return ""


def load_fixes(path=FIXES):
    """{wce_intl_id: {product: {"link": id | None, "block": set(ids)}}}. Creates the file (header
    only) when it is absent."""
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="") as fh:
            csv.writer(fh).writerow(FIX_HEADER)
    out = defaultdict(lambda: defaultdict(lambda: {"link": None, "block": set()}))
    for r in csv.DictReader(open(path, newline="")):
        iid, prod, pid, act = (r.get(k, "").strip() for k in ("wce_intl_id", "product", "product_id", "action"))
        if not iid or prod not in PRODUCTS or act not in ("link", "block"):
            continue
        if act == "link" and pid:
            out[iid][prod]["link"] = int(pid) if prod == "nba" and pid.isdigit() else pid
        elif act == "block":
            out[iid][prod]["block"].add(pid if pid and pid != "*" else "*")
    return out


def match(intl_people, products=None, fixes=None):
    """(links, log). intl_people: [{"wce_intl_id", "name", "bdate", "ht_cm"}].
    links: {wce_intl_id: {"nba", "cbb", "draft": id | None, "rule": {product: rule}}}
    log:   every match and every near-miss: wce_intl_id, intl_name, product, product_id,
           product_name, rule ("near-miss:<why>" for a near-miss). No birthdates in it."""
    products = products if products is not None else load_products()
    fixes = fixes if fixes is not None else load_fixes()
    idx = {k: _Index(products.get(k) or []) for k in PRODUCTS}
    names = {k: {p["id"]: p["name"] for p in products.get(k) or []} for k in PRODUCTS}
    links, log = {}, []
    for ip in intl_people:
        iid = ip["wce_intl_id"]
        base = {"wce_intl_id": iid, "intl_name": ip.get("name")}
        rec = {k: None for k in PRODUCTS}
        rec["rule"] = {}
        fx = fixes.get(iid, {})
        for prod in PRODUCTS:
            f = fx.get(prod) if fx else None
            if f and f["link"] is not None:
                pid, rule = f["link"], "manual"
            else:
                pid, rule = _one(idx[prod], ip, prod, f["block"] if f else set(), log, base)
            if pid is not None:
                rec[prod] = pid
                rec["rule"][prod] = rule
                log.append(dict(base, product=prod, product_id=pid, product_name=names[prod].get(pid), rule=rule,
                                note=_note(idx[prod], pid, rule, ip)))
        links[iid] = rec
    # one product person claimed by several intl ids: kept (the intl source has duplicate
    # people), but said, so a reader can see it
    claims = defaultdict(list)
    for iid, rec in links.items():
        for prod in PRODUCTS:
            if rec[prod] is not None:
                claims[(prod, rec[prod])].append(iid)
    for (prod, pid), iids in claims.items():
        if len(iids) > 1:
            for iid in iids:
                log.append({"wce_intl_id": iid, "intl_name": None, "product": prod, "product_id": pid,
                            "product_name": names[prod].get(pid), "rule": f"note:also linked from {', '.join(x for x in iids if x != iid)}"})
    return links, log


# ---------------------------------------------------------------- self-test

def _selftest():
    prods = {
        "nba": [
            {"id": 1, "name": "Bogdan Bogdanović", "bdate": "1992-08-18", "bdate_alt": [], "ht_cm": 196},
            {"id": 2, "name": "Georgios Papagiannis", "bdate": "1997-07-03", "bdate_alt": [], "ht_cm": 218},
            {"id": 3, "name": "Kai Jones", "bdate": "2001-01-19", "bdate_alt": [], "ht_cm": 211},
            {"id": 4, "name": "Tim Hardaway Jr.", "bdate": "1992-03-16", "bdate_alt": [], "ht_cm": 196},
            {"id": 5, "name": "Nikola Jokić", "bdate": "1995-02-19", "bdate_alt": [], "ht_cm": 211},
            {"id": 6, "name": "Marko Popović", "bdate": "1982-12-12", "bdate_alt": [], "ht_cm": 188},
            {"id": 7, "name": "Marko Popovic", "bdate": "1982-12-12", "bdate_alt": [], "ht_cm": 200},
            {"id": 8, "name": "Giannis Antetokounmpo", "bdate": "1994-12-06", "bdate_alt": [], "ht_cm": 211},
            {"id": 9, "name": "Milos Teodosic", "bdate": "1987-03-19", "bdate_alt": [], "ht_cm": 196},
            {"id": 10, "name": "Nikola Đorđević", "bdate": None, "bdate_alt": [], "ht_cm": None},
            {"id": 11, "name": "Donell Taylor", "bdate": "1982-01-08", "bdate_alt": [], "ht_cm": 196},
            {"id": 12, "name": "Jonathan Kuminga", "bdate": "2002-10-06", "bdate_alt": [], "ht_cm": 203},
        ],
        "cbb": [{"id": "e1", "name": "Kai Jones", "bdate": "2001-01-19", "bdate_alt": [], "ht_cm": 211}],
        "draft": [{"id": "d1", "name": "Sergio de Larrea", "bdate": "2005-12-04", "bdate_alt": [], "ht_cm": 198}],
    }
    intl = [
        ("t1", "BOGDANOVIC, BOGDAN", "1992-08-18", 198, {"nba": (1, "name+bdate")}),                 # đ/ć dropped
        ("t2", "PAPAYIANNIS, GEORGIOS", "1997-07-03", 220, {"nba": (2, "name+bdate")}),             # Greek y/g
        ("t3", "JONES, KAI", "2001-01-19", 211, {"nba": (3, "name+bdate"), "cbb": ("e1", "name+bdate")}),
        ("t4", "HARDAWAY JR., TIM", "1992-03-16", 196, {"nba": (4, "name+bdate")}),                 # Jr.
        ("t5", "JOKIC, NIKOLA", "1995-12-19", 211, {"nba": (5, "name+year+ht")}),                   # typed date
        ("t6", "POPOVIC, MARKO", "1982-12-12", 190, {"nba": (None, None)}),                         # two of him
        ("t7", "ANTETOKOUNMPO, GIANNIS SINA UGO", "1994-12-06", 211, {"nba": (8, "name+bdate-sub")}),
        ("t8", "TEODOSIC, MILOS", "1987-03-19", None, {"nba": (9, "name+bdate")}),
        ("t9", "DJORDJEVIC, NIKOLA", "1973-06-12", 188, {"nba": (None, None)}),                     # no date there
        ("t10", "DE LARREA ASENJO, SERGIO", "2005-12-04", 198, {"draft": ("d1", "name+bdate-sub")}),
        ("t11", "TEODOSICH, MILOSH", "1987-03-19", None, {"nba": (9, "jw+bdate")}),
        ("t12", "Jones, Kai", "2001-01-19", None, {"nba": (None, None), "cbb": ("e1", "name+bdate")}),  # blocked
        ("t13", "TAYLOR, RONELL", "1982-01-08", 194, {"nba": (None, None)}),                       # his twin
        ("t14", "KLUSSMANN, JONATHAN", "2002-10-06", 196, {"nba": (None, None)}),                  # a namesake's birthday
    ]
    people = [{"wce_intl_id": i, "name": n, "bdate": b, "ht_cm": h} for i, n, b, h, _ in intl]
    fixes = defaultdict(dict)
    fixes["t12"]["nba"] = {"link": None, "block": {3}}
    links, log = match(people, prods, fixes)
    bad = 0
    for i, n, b, h, want in intl:
        for prod, (pid, rule) in want.items():
            got = (links[i][prod], links[i]["rule"].get(prod))
            flag = "ok " if got == (pid, rule) else "BAD"
            bad += flag == "BAD"
            print(f"  {flag} {n:34s} {prod:5s} -> {str(got[0]):5s} {got[1] or '-':16s} (want {pid}, {rule})")
    print("  near-misses:")
    for r in log:
        if r["rule"].startswith("near-miss"):
            print(f"    {r['intl_name']:30s} {r['product']:5s} {r['product_name']:24s} {r['rule']}")
    assert tokens("ĐORĐEVIĆ, Nikola") == tokens("Nikola Djordjevic") == tokens("Nikola Dordevic")
    assert tokens("Papagiannis") == tokens("Papayiannis") == tokens("Papayannis")
    assert tokens("Giannis") == tokens("Yannis")
    assert tokens("Valančiūnas, Jonas") == tokens("Jonas Valanciunas")
    assert tokens("ŞENGÜN, ALPEREN") == tokens("Alperen Sengun")
    assert tokens("Sergey Karasev") == tokens("KARASEV, SERGEI")
    assert tokens("MUELLER, JORDAN") == tokens("Jordan Müller") and tokens("Dennis Schroeder") == tokens("Dennis Schröder")
    assert all(not any(re.search(r"\d{4}-\d{2}-\d{2}", str(v)) for v in r.values()) for r in log), "a date leaked into the log"
    print(f"  self-test: {'all passed' if not bad else f'{bad} FAILED'}")
    return bad


def _real_run(products):
    """The EuroLeague engine's people file, when this Mac has it: how many link, by which rule."""
    import time
    p = os.path.join(BS, "out", "intl", "identity", "people.json")
    if not os.path.exists(p):
        print(f"(no {p}; skipped the real run)")
        return
    raw = json.load(open(p))
    people = [{"wce_intl_id": k, "name": v.get("name"), "bdate": _iso(v.get("bdate")), "ht_cm": v.get("ht")} for k, v in raw.items()]
    t = time.time()
    links, log = match(people, products)
    print(f"\nreal run: {len(people)} intl people, {time.time() - t:.1f}s")
    for prod in PRODUCTS:
        rules = Counter(r["rule"][prod] for r in links.values() if r[prod] is not None)
        near = Counter(re.sub(r"\d+(\.\d+)?", "#", x["rule"][10:]) for x in log if x["product"] == prod and x["rule"].startswith("near-miss"))
        dup = sum(1 for x in log if x["product"] == prod and x["rule"].startswith("note:"))
        print(f"  {prod:5s} linked {sum(rules.values()):5d}  {dict(rules)}")
        print(f"        near-miss rows {sum(near.values())}, shared-claim notes {dup}")
        for k, v in near.most_common():
            print(f"          {v:5d}  {k}")
    return links, log


if __name__ == "__main__":
    print("self-test")
    bad = _selftest()
    stats = {}
    products = load_products(stats)
    print("\nsources")
    for k, v in stats.items():
        print(f"  {k}: {json.dumps(v)}")
    _real_run(products)
    sys.exit(1 if bad else 0)
