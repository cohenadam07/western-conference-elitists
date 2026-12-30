"""identity.py — who everyone is, across every league. Step 5.

Spine: the EuroLeague engine's person code -> wce_intl_id "el<code>" (one id per person across the
EuroLeague, EuroCup, Next Gen and SuperCup: the engine shares person codes between competitions,
measured: 2,0xx Next Gen players reappear in the EuroLeague or EuroCup under the same code).
Other sources get their own namespace ("fl..." for FIBA LiveStats' name-only players, see
fibalivestats.py), so ids can never collide; the crosswalk pipeline/intl/seed/xwalk.csv maps
(source, source_person_id) -> wce_intl_id plus nba_person_id, espn_cbb_id and draft_id (links.py).

Bio fields, one source each, latest season wins: name, birthdate (PRIVATE: used for age and
matching only, never written to public/), height (cm), weight, nationality (the engine's
"country"), birth country, listed position per season (Guard/Forward/Center), club per season,
headshot URL per season (the engine's images.headshot).

Age is a decimal on Feb 1 of the season ("age on Feb 1, 2027" for 2026-27). Sanity: 15-45 overall,
15-18.99 in Next Gen. Players in a box score but missing from the season's people list keep the
box's name and no bio.

    python3 pipeline/intl/identity.py        -> OUT/identity/{people.json (private), report.json}
                                                pipeline/intl/seed/xwalk.csv
"""
import csv
import datetime as dt
import functools
import gzip
import json
import os
import re
import sys
import unicodedata
from collections import defaultdict
from itertools import combinations

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import config as C  # noqa: E402
from intl import flags as F  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl.sources import aba  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
XWALK = os.path.join(HERE, "seed", "xwalk.csv")
ID_OUT = os.path.join(SZ.OUT, "identity")
PREFIX = {"euroleague": "el", "fibalivestats": "fl", "aba": "ab"}   # one namespace per source adapter


@functools.lru_cache(maxsize=None)
def crosswalk(source):
    """{a source's person code: the id he already has} from seed/xwalk_<source>.csv (crosswalk.py)."""
    p = os.path.join(HERE, "seed", f"xwalk_{source}.csv")
    if not os.path.exists(p):
        return {}
    with open(p, newline="") as f:
        return {r["source_person_id"]: r["wce_intl_id"] for r in csv.DictReader(f)}


def wid_for(league, code):
    """A league's person id: the one he already has if crosswalk.py found him, else his own in the namespace
    of the adapter the league's data comes from (leagues.py)."""
    source = L.LEAGUES[league]["adapter"]
    return crosswalk(source).get(str(code).strip()) or wid(source, code)


def wid(source, code):
    return f"{PREFIX[source]}{str(code).strip()}"


def age_on(bdate, lbl):
    """Decimal age on Feb 1 of the season's second calendar year."""
    if not bdate:
        return None
    b = dt.date.fromisoformat(bdate[:10])
    ref = dt.date(L.year_of(lbl) + 1, 2, 1)
    return round((ref - b).days / 365.2425, 2)


def age_today(bdate, today=None):
    if not bdate:
        return None
    b = dt.date.fromisoformat(bdate[:10])
    t = today or dt.date.today()
    return (t - b).days / 365.2425


# What a person can measure. The feed has typing slips (heights of 2, 19 and 77 cm, weights of 10 and 206 kg):
# a value outside the range is not listed, never a guess at the one meant. Real players on file run from 160 to
# 229 cm and from 50 to 143 kg, so the range drops none of them.
HT_CM = (150, 240)
WT_KG = (45, 180)


def possible(v, band):
    """The feed's height or weight as a whole number, or None when it is missing or no person measures that."""
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if band[0] <= n <= band[1] else None


def drop_impossible(people):
    """Take impossible heights and weights off, wherever they came from (an older cloud bundle carries some)."""
    for p in people.values():
        for k, band in (("ht", HT_CM), ("wt", WT_KG)):
            if p.get(k) is not None and possible(p[k], band) is None:
                del p[k]


def collect_aba(people, seen_country, only_year=None):
    """The ABA League's rosters, onto the same people: a man already on file keeps the bio he has and gains the
    seasons; anyone new gets his from the league's roster page. No photos: the league's are not ours to show."""
    with open(os.path.join(HERE, "manual", "aba_names.csv"), newline="") as f:      # passport names, for men known by another
        known_as = {r["code"]: r["name"] for r in csv.DictReader(f)}
    for lg in L.published():
        if lg["adapter"] != "aba":
            continue
        for lbl in L.season_labels(lg["key"]):
            if only_year is not None and L.year_of(lbl) != only_year:
                continue
            for code in aba.season_codes(lg["competition"], L.year_of(lbl)):
                for r in aba.people(lg["competition"], code):
                    i = wid_for(lg["key"], r["code"])
                    p = people.setdefault(i, {"id": i, "source": "aba", "code": r["code"], "seasons": {}})
                    own = p["source"] == "aba"               # his newest ABA season wins, but only over the ABA's own
                    ht = possible(r["ht"], HT_CM)
                    # DD.MM.YYYY typed into the wrong decade happens; age_check withholds an age outside the band
                    for k, v in (("name", r["name"]), ("bdate", r["bdate"]), ("ht", ht)):
                        if v and (own or not p.get(k)):
                            p[k] = v
                    nat = F.from_iso3(r["nat"])
                    if r["nat"] and not nat:
                        print(f"::warning::ABA {code}: country code {r['nat']!r} ({r['name']}) has no flag in flags.py")
                    if nat and (own or not p.get("nat")):
                        p["nat"], p["nat_name"] = nat, F.name(nat)
                    if own and r["code"] in known_as:
                        p["name"] = known_as[r["code"]]
                    p["seasons"][f"{lg['key']}/{lbl}"] = {"club": r["team"], "pos": r["pos"]}


def as_published(people, root=None):
    """A man known here only from the ABA League's roster who already has a card: his name, flag and size stay as the
    published card has them, so one man is not spelled two ways. (A full build reads his EuroLeague record itself.)"""
    want = {i: p for i, p in people.items() if p["source"] == "aba" and not i.startswith(PREFIX["aba"])}
    root = root or os.path.join(HERE, "..", "..", "public", "intl")
    # oldest season first, whatever the league, so his newest card wins (a man's EuroCup height over his Next Gen one)
    cards = sorted((L.year_of(lbl), n, lg["key"], lbl) for n, lg in enumerate(L.LEAGUES.values()) if lg["key"] != "aba"
                   for lbl in L.season_labels(lg["key"])) if want else []
    for _, _, key, lbl in cards:
        f = os.path.join(root, key, lbl, "players.json.gz")
        if not os.path.exists(f):
            continue
        with gzip.open(f) as fh:
            for q in json.load(fh)["players"]:
                if q["id"] in want:
                    want[q["id"]].update({k: q[k] for k in ("name", "nat", "nat_name", "ht", "wt") if q.get(k) is not None})


def collect(only_year=None, league=None):
    """{wce_intl_id: person} from every league-season's people list and box rows (the cloud passes
    only_year: the seasons in progress)."""
    people = {}
    seen_country = {}
    for lg in L.LEAGUES.values():
        if lg["adapter"] != "euroleague" or league:
            continue
        for lbl in L.season_labels(lg["key"]):
            if only_year is not None and L.year_of(lbl) != only_year:
                continue
            for code in el.season_codes(lg["competition"], L.year_of(lbl)):
                for row in el.people(lg["competition"], code):
                    per = row.get("person") or {}
                    pc = str(per.get("code") or "").strip()
                    if not pc:
                        continue
                    if pc in (el.code_reuse().get((lg["key"], lbl)) or {}):
                        continue                 # that season's man under this code is someone else: split
                    retired = pc in el.same_player()     # one man under two codes: filed under the kept one
                    pc = el.same_player().get(pc, pc)
                    i = wid("euroleague", pc)
                    p = people.setdefault(i, {"id": i, "source": "euroleague", "code": pc, "seasons": {}})
                    yr = L.year_of(lbl)
                    if yr > p.get("_yr", -1) or (yr == p["_yr"] and not retired):
                        p["_yr"] = yr
                        p["name"] = per.get("name") or p.get("name")
                        p["passport"] = " ".join(x for x in (per.get("passportName"), per.get("passportSurname")) if x) or None
                        p["abbr"] = per.get("abbreviatedName")
                        if per.get("birthDate"):
                            p["bdate"] = per["birthDate"][:10]
                        for f, k, band in (("height", "ht", HT_CM), ("weight", "wt", WT_KG)):
                            if possible(per.get(f), band) is not None:
                                p[k] = possible(per[f], band)
                        for f, k in (("country", "nat"), ("birthCountry", "born")):
                            c = per.get(f) or {}
                            if c.get("code"):
                                p[k] = F.key(c["code"])
                                p[k + "_name"] = c.get("name")
                                seen_country[F.key(c["code"])] = c.get("name")
                    p.setdefault("bdate", (per.get("birthDate") or "")[:10] or None)
                    s = p["seasons"].setdefault(f"{lg['key']}/{lbl}", {})
                    s["club"] = ((row.get("club") or {}).get("code"))
                    s["club_name"] = (row.get("club") or {}).get("name")
                    s["pos"] = row.get("positionName")
                    s["jersey"] = row.get("dorsal")
                    img = (row.get("images") or {}).get("headshot")
                    if img:
                        s["img"] = img
    for p in people.values():
        p.pop("_yr", None)
    collect_aba(people, seen_country, only_year)
    as_published(people)
    return people, seen_country


def add_box_only(people, league=None):
    """Players in a box score whom the season's people list lacks: name from the box, no bio."""
    added = 0
    for lg in L.published():
        if league and lg["key"] != league:
            continue
        for lbl in L.season_labels(lg["key"]):
            p = os.path.join(SZ.OUT, lg["key"], lbl, "rows.json.gz")
            if not os.path.exists(p):
                continue
            for r in json.load(gzip.open(p)):
                i = wid_for(lg["key"], r["eid"])
                if i not in people:
                    people[i] = {"id": i, "source": lg["adapter"], "code": r["eid"], "name": r["name"], "seasons": {},
                                 "box_only": True}
                    split = [k for k, (nid, _) in (el.code_reuse().get((lg["key"], lbl)) or {}).items() if nid == r["eid"]]
                    if split:
                        people[i]["split_from"] = split[0]
                    added += 1
                people[i]["seasons"].setdefault(f"{lg['key']}/{lbl}", {}).setdefault("played", True)
    return added


# ------------------------------------------------------------------ one man, one id

def by_kept_id(d, pick=None):
    """{id: value} with every retired id (manual/same_player.csv) filed under the id he keeps. Where both ids
    have a value the kept id's wins, or pick(both)."""
    out = dict(d)
    for old, new in el.same_player().items():
        o, n = wid("euroleague", old), wid("euroleague", new)
        if o in out:
            v = out.pop(o)
            out[n] = v if n not in out else pick(out[n], v) if pick else out[n]
    return out


def name_key(name):
    """'LUO, HANCHEN' and 'Hanchen Luo' alike: accents, case, punctuation and word order aside."""
    s = "".join(ch for ch in unicodedata.normalize("NFD", name or "") if not unicodedata.combining(ch))
    return " ".join(sorted(re.sub(r"[^a-z0-9]+", " ", s.lower()).split()))


def reviewed_pairs():
    """Pairs of ids a person has already ruled on in manual/same_player.csv, either way."""
    if not os.path.exists(el.SAME_PLAYER):
        return set()
    with open(el.SAME_PLAYER, newline="") as f:
        out = {frozenset((wid("euroleague", r["code"]), wid("euroleague", r["kept_code"]))) for r in csv.DictReader(f)}
    p = os.path.join(HERE, "manual", "aba_same.csv")            # crosswalk.py's rulings
    if os.path.exists(p):
        with open(p, newline="") as f:
            out |= {frozenset((wid("aba", r["code"]), r["wce_intl_id"])) for r in csv.DictReader(f)}
    return out


def same_man(rows, reviewed=None):
    """The gate: [(id, id, name)] for every two ids with one name whose birthdates can be the same day and that
    nobody has ruled on. rows: {id: (name, earliest, latest)}, the birth date's bounds as day numbers (equal when
    the date itself is known)."""
    reviewed = reviewed_pairs() if reviewed is None else reviewed
    by = defaultdict(list)
    for i, (name, lo, hi) in rows.items():
        if name_key(name) and lo is not None:
            by[name_key(name)].append((i, name, lo, hi))
    out = []
    for g in by.values():
        g.sort()
        out += [(a[0], b[0], a[1]) for a, b in combinations(g, 2)
                if max(a[2], b[2]) <= min(a[3], b[3]) and frozenset((a[0], b[0])) not in reviewed]
    return sorted(out)


def same_man_private(people):
    """The full build: exact birthdates."""
    day = lambda p: dt.date.fromisoformat(p["bdate"][:10]).toordinal() if p.get("bdate") else None  # noqa: E731
    return same_man({i: (p.get("name"), day(p), day(p)) for i, p in people.items()})


def same_man_public(root):
    """The published files (the cloud has no old birthdates): the bounds each published age puts on his birth
    date, narrowed by every season he has. An age to 0.1 leaves 37 days a season, so a new pair can also be two
    namesakes: rule on it in manual/same_player.csv, "same" or "apart"."""
    rows = {}
    for lg in L.published():
        for lbl in L.season_labels(lg["key"]):
            f = os.path.join(root, lg["key"], lbl, "players.json.gz")
            if not os.path.exists(f):
                continue
            ref = dt.date(L.year_of(lbl) + 1, 2, 1).toordinal()
            with gzip.open(f) as fh:
                for p in json.load(fh)["players"]:
                    if p.get("age") is None:
                        continue
                    lo, hi = ref - (p["age"] + 0.055) * 365.2425, ref - (p["age"] - 0.055) * 365.2425
                    n, a, b = rows.get(p["id"], (p["name"], lo, hi))
                    rows[p["id"]] = (n, max(a, lo), min(b, hi))
    return same_man(rows)


def report(people):
    """Coverage by competition-season and age sanity."""
    cov = defaultdict(lambda: {"n": 0, "bdate": 0, "ht": 0, "img": 0, "nat": 0})
    for p in people.values():
        for key, s in p["seasons"].items():
            c = cov[key]
            c["n"] += 1
            c["bdate"] += bool(p.get("bdate"))
            c["ht"] += bool(p.get("ht"))
            c["img"] += bool(s.get("img"))
            c["nat"] += bool(p.get("nat"))
    bad_age = age_check(people)
    return {k: dict(v, bdate_share=round(v["bdate"] / v["n"], 4), ht_share=round(v["ht"] / v["n"], 4))
            for k, v in sorted(cov.items())}, bad_age


PLACEHOLDER_MIN = 9      # people sharing one birthdate before it is the source's filler. By chance the densest
                         # birth years put at most 8 on a day; the 2005-12 U18 tournaments put 10-90 on 24 dates.


def age_check(people):
    """Mark the birthdates an age must not be shown from (`age_withheld`, private), and return the played
    player-seasons whose age is withheld. A birthdate is withheld when it is a placeholder (PLACEHOLDER_MIN
    or more people share it) or when it gives an age outside the competition's plausible band in any season
    the man played (leagues.py `age_plausible`): a date that is impossible once is not trusted anywhere.
    Roster listings without a game do not count (Vitali was on Virtus Bologna's 2000-01 roster at 14.7)."""
    share = defaultdict(int)
    for p in people.values():
        if p.get("bdate"):
            share[p["bdate"][:10]] += 1
    out = []
    for p in people.values():
        p.pop("age_withheld", None)
        b = p.get("bdate")
        if not b:
            continue
        why = None
        if share[b[:10]] >= PLACEHOLDER_MIN:
            why = f"placeholder birthdate (shared by {share[b[:10]]} people)"
        else:
            for key, s in sorted(p["seasons"].items()):
                lg, lbl = key.split("/")
                lo, hi = L.LEAGUES[lg].get("age_plausible") or (14.5, 46.0)
                a = age_on(b, lbl)
                if s.get("played") and a is not None and not (lo <= a <= hi):
                    why = f"age {a:.1f} in {key}, outside {lo}-{hi}"
                    break
        if why:
            p["age_withheld"] = why
            out += [{"id": p["id"], "season": key, "age": age_on(b, key.split("/")[1]), "why": why}
                    for key, s in sorted(p["seasons"].items()) if s.get("played")]
    return out


def write_xwalk(people, links=None):
    os.makedirs(os.path.dirname(XWALK), exist_ok=True)
    links = links or {}
    with open(XWALK, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["source", "source_person_id", "wce_intl_id", "nba_person_id", "espn_cbb_id", "draft_id"])
        for i in sorted(people):
            p = people[i]
            lk = links.get(i) or {}
            for code in [p["code"]] + sorted(c for c, k in el.same_player().items() if p["source"] == "euroleague" and k == p["code"]):
                w.writerow([p["source"], code, i, lk.get("nba") or "", lk.get("cbb") or "", lk.get("draft") or ""])
            for code in sorted(c for c, k in crosswalk("aba").items() if k == i and p["source"] != "aba"):
                w.writerow(["aba", code, i, lk.get("nba") or "", lk.get("cbb") or "", lk.get("draft") or ""])


CARRY = os.path.join(ID_OUT, "carry.json")   # in the cloud bundle: verdicts, ages and bio fields; never a birthdate
BIO = ("name", "abbr", "ht", "wt", "nat", "nat_name")   # what build.py reads from a person, birthdate aside


def carry(people):
    """What the cloud cannot recompute from one season's people: whose birthdate age_check rejected (it
    reads every season and every person) and each man's latest youth-competition season (minor_of)."""
    youth = {}
    for i, p in people.items():
        ys = [k.split("/")[1] for k in p["seasons"] if L.LEAGUES.get(k.split("/")[0], {}).get("minors")]
        if ys:
            youth[i] = max(ys)
    # The current season's people list can lack a birthdate that an older season's list had (EuroCup 2026-27:
    # Tessitori, De Nicolao, Candi, Maretto, Bowman), and the cloud reads only the current list. It gets what
    # the page shows instead: the age on Feb 1 to 0.1, the leagues whose plausible band it passes, and whether
    # he is under 18 today. Never the date.
    cur = L.label(C.CURRENT_YEAR)
    ages = {}
    for i, p in people.items():
        lgs = [k.split("/")[0] for k in p["seasons"] if k.split("/")[1] == cur]
        if not lgs or not p.get("bdate") or p.get("age_withheld"):
            continue
        a = age_on(p["bdate"], cur)
        ok = sorted(lg for lg in lgs if (L.LEAGUES[lg].get("age_plausible") or (14.5, 46.0))[0] <= a <= (L.LEAGUES[lg].get("age_plausible") or (14.5, 46.0))[1])
        ages[i] = [round(a, 1), ok, age_today(p["bdate"]) < 18.0]
    # a man missing from the current list entirely (all five above) also loses height, weight and flag,
    # and with the height his position bucket: the cloud gets the full build's bio fields for this season's men
    bio = {i: {k: p[k] for k in BIO if p.get(k) is not None} for i, p in people.items()
           if any(k.split("/")[1] == cur for k in p["seasons"])}
    return {"age_withheld": {i: p["age_withheld"] for i, p in people.items() if p.get("age_withheld")},
            "youth_last": youth, "current": {"season": cur, "ages": ages, "bio": bio}}


def apply_carry(people):
    """The cloud (--current): carry the full build's verdicts onto this season's people, so a merge build
    matches the full one and a junior with an untrusted date stays a minor after he joins a pro club."""
    if not os.path.exists(CARRY):
        return
    u = json.load(open(CARRY))
    # a bundle from before a merge still files him under the retired id
    u["age_withheld"] = by_kept_id(u.get("age_withheld") or {})
    u["youth_last"] = by_kept_id(u.get("youth_last") or {}, max)
    for k in ("ages", "bio"):
        if (u.get("current") or {}).get(k):
            u["current"][k] = by_kept_id(u["current"][k])
    for i, p in people.items():
        if i in u.get("age_withheld", {}) and not p.get("age_withheld"):
            p["age_withheld"] = u["age_withheld"][i]
        if i in u.get("youth_last", {}):
            p["youth_last"] = max(u["youth_last"][i], p.get("youth_last") or "")
        cur = u.get("current") or {}
        for k, v in ((cur.get("bio") or {}).get(i) or {}).items():
            if p.get(k) is None or (k == "name" and p.get("box_only")):
                p[k] = v
        if not p.get("bdate") and i in (cur.get("ages") or {}):
            a, ok, minor = cur["ages"][i]
            p["age_cur"] = {"season": cur["season"], "age": a, "leagues": ok, "minor": minor}


def build(links=None, only_year=None):
    people, seen = collect(only_year)
    added = add_box_only(people)
    ok, problems = F.check(seen)
    cov, bad_age = report(people)
    if only_year is None:
        os.makedirs(ID_OUT, exist_ok=True)
        u = carry(people)
        with open(CARRY, "w") as f:
            json.dump(u, f, sort_keys=True)
        for i, y in u["youth_last"].items():
            people[i]["youth_last"] = y
    else:
        apply_carry(people)
        drop_impossible(people)
    os.makedirs(ID_OUT, exist_ok=True)
    with open(os.path.join(ID_OUT, "people.json"), "w") as f:      # private: has birthdates
        json.dump(people, f)
    rep = {"people": len(people), "box_only_added": added, "flags_ok": ok, "flag_problems": problems,
           "countries": len(seen), "coverage": cov, "bad_age": bad_age}
    with open(os.path.join(ID_OUT, "report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    if only_year is None:
        write_xwalk(people, links)          # the cloud never rewrites the crosswalk
    return people, rep


def load():
    with open(os.path.join(ID_OUT, "people.json")) as f:
        return json.load(f)


def link(people=None, log=print):
    """links.py over every person: OUT/identity/links.json (ids only), the match log (no birthdates)
    and the crosswalk with nba/cbb/draft ids filled."""
    from intl import links as LK
    people = people or load()
    intl = [{"wce_intl_id": i, "name": p.get("name"), "bdate": p.get("bdate"), "ht_cm": p.get("ht")} for i, p in people.items()]
    links, mlog = LK.match(intl)
    out = {i: {k: v for k, v in l.items() if k in ("nba", "cbb", "draft") and v} for i, l in links.items()}
    out = {i: v for i, v in out.items() if v}
    with open(os.path.join(ID_OUT, "links.json"), "w") as f:
        json.dump(out, f)
    with open(os.path.join(ID_OUT, "match_log.json"), "w") as f:
        json.dump(mlog, f)
    write_xwalk(people, out)
    counts = {k: sum(1 for v in out.values() if v.get(k)) for k in ("nba", "cbb", "draft")}
    near = {}
    for r in mlog:
        if str(r.get("rule", "")).startswith("near-miss"):
            near[r.get("product")] = near.get(r.get("product"), 0) + 1
    log(f"links {counts}; near-misses {near}")
    return out, counts, near


def load_links():
    p = os.path.join(ID_OUT, "links.json")
    return by_kept_id(json.load(open(p))) if os.path.exists(p) else {}


def build_league(league):
    """One new league's people, for its first build where the other leagues' raw files are not (`--league aba`). The
    crosswalk and the bundle's carry.json stay as they are: only a full build may write those."""
    people, _ = collect(league=league)
    added = add_box_only(people, league)
    drop_impossible(people)
    cov, bad_age = report(people)
    os.makedirs(ID_OUT, exist_ok=True)
    from intl import links as LK                                    # who the new men are on NBA and Draft Savant
    mine = PREFIX[L.LEAGUES[league]["adapter"]]
    found, log = LK.match([{"wce_intl_id": i, "name": p.get("name"), "bdate": p.get("bdate"), "ht_cm": p.get("ht")}
                           for i, p in people.items() if i.startswith(mine)], LK.load_public())
    links = {i: v for i, v in load_links().items() if not i.startswith(mine)}
    links.update({i: {k: v[k] for k in ("nba", "cbb", "draft") if v[k] is not None} for i, v in found.items()
                  if any(v[k] is not None for k in ("nba", "cbb", "draft"))})
    with open(os.path.join(ID_OUT, "links.json"), "w") as f:
        json.dump(links, f)
    with open(os.path.join(ID_OUT, f"links_{league}_log.json"), "w") as f:
        json.dump(log, f, indent=1)
    with open(os.path.join(ID_OUT, "people.json"), "w") as f:      # private: has birthdates
        json.dump(people, f)
    return people, {"people": len(people), "box_only_added": added, "coverage": cov, "bad_age": bad_age,
                    "linked": sum(i.startswith(mine) for i in links)}


if __name__ == "__main__":
    if "--league" in sys.argv:
        people, rep = build_league(sys.argv[sys.argv.index("--league") + 1])
        print("people", rep["people"], "linked to NBA or Draft Savant", rep["linked"], "box-only", rep["box_only_added"], "ages withheld", len(rep["bad_age"]),
              json.dumps({k: [v["n"], v["bdate_share"], v["ht_share"]] for k, v in rep["coverage"].items()}))
        sys.exit(0)
    if "--current" in sys.argv:            # the cloud: this season's people only; links come from the bundle
        from intl import config as C
        people, rep = build(only_year=C.CURRENT_YEAR)
        print("people", rep["people"], "flags ok", rep["flags_ok"], rep["flag_problems"])
        sys.exit(0 if rep["flags_ok"] else 1)
    people, rep = build()
    link(people)
    print("people", rep["people"], "box-only added", rep["box_only_added"], "flags ok", rep["flags_ok"], rep["flag_problems"])
    print("bad ages", len(rep["bad_age"]), rep["bad_age"][:10])
    twins = same_man_private(people)
    low = {k: v for k, v in rep["coverage"].items() if v["bdate_share"] < 0.97 or v["ht_share"] < 0.9}
    print("seasons under 97% birthdate or 90% height:", json.dumps(low)[:1500])
    if twins:
        print(f"one name and one birthdate under two ids, not ruled on in manual/same_player.csv: {twins}")
        sys.exit(1)
