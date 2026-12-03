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
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import config as C  # noqa: E402
from intl import flags as F  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
XWALK = os.path.join(HERE, "seed", "xwalk.csv")
ID_OUT = os.path.join(SZ.OUT, "identity")
PREFIX = {"euroleague": "el", "fibalivestats": "fl"}   # one namespace per source adapter


def wid_for(league, code):
    """A league's person id: the namespace of the adapter its data comes from (leagues.py)."""
    return wid(L.LEAGUES[league]["adapter"], code)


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


def collect(only_year=None):
    """{wce_intl_id: person} from every league-season's people list and box rows (the cloud passes
    only_year: the seasons in progress)."""
    people = {}
    seen_country = {}
    for lg in L.LEAGUES.values():
        if lg["adapter"] != "euroleague":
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
                    i = wid("euroleague", pc)
                    p = people.setdefault(i, {"id": i, "source": "euroleague", "code": pc, "seasons": {}})
                    yr = L.year_of(lbl)
                    if yr >= p.get("_yr", -1):
                        p["_yr"] = yr
                        p["name"] = per.get("name") or p.get("name")
                        p["passport"] = " ".join(x for x in (per.get("passportName"), per.get("passportSurname")) if x) or None
                        p["abbr"] = per.get("abbreviatedName")
                        if per.get("birthDate"):
                            p["bdate"] = per["birthDate"][:10]
                        if per.get("height"):
                            p["ht"] = int(per["height"])
                        if per.get("weight"):
                            p["wt"] = int(per["weight"])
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
    return people, seen_country


def add_box_only(people):
    """Players in a box score whom the season's people list lacks: name from the box, no bio."""
    added = 0
    for lg in L.published():
        for lbl in L.season_labels(lg["key"]):
            p = os.path.join(SZ.OUT, lg["key"], lbl, "rows.json.gz")
            if not os.path.exists(p):
                continue
            import gzip
            for r in json.load(gzip.open(p)):
                i = wid("euroleague", r["eid"])
                if i not in people:
                    people[i] = {"id": i, "source": "euroleague", "code": r["eid"], "name": r["name"], "seasons": {},
                                 "box_only": True}
                    split = [k for k, (nid, _) in (el.code_reuse().get((lg["key"], lbl)) or {}).items() if nid == r["eid"]]
                    if split:
                        people[i]["split_from"] = split[0]
                    added += 1
                people[i]["seasons"].setdefault(f"{lg['key']}/{lbl}", {}).setdefault("played", True)
    return added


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
            w.writerow([p["source"], p["code"], i, lk.get("nba") or "", lk.get("cbb") or "", lk.get("draft") or ""])


CARRY = os.path.join(ID_OUT, "carry.json")   # in the cloud bundle: verdicts, ages and bio fields; never a birthdate
BIO = ("name", "abbr", "ht", "wt", "nat", "nat_name")   # what build.py reads from a person, birthdate aside
SEASON_FIELDS = ("club", "club_name", "pos", "jersey", "img")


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
    # and this season's club fields (headshot, listed position, jersey) for a man the league has since dropped
    # from its list: a cloud cache refreshed before people.departed.json.gz existed never kept him (Boakye)
    sea = {i: {k: {f: v for f, v in s.items() if f in SEASON_FIELDS and v is not None}
               for k, s in p["seasons"].items() if k.split("/")[1] == cur and s.get("club")}
           for i, p in people.items() if any(k.split("/")[1] == cur for k in p["seasons"])}
    sea = {i: v for i, v in sea.items() if v}
    return {"age_withheld": {i: p["age_withheld"] for i, p in people.items() if p.get("age_withheld")},
            "youth_last": youth, "current": {"season": cur, "ages": ages, "bio": bio, "seasons": sea}}


def apply_carry(people):
    """The cloud (--current): carry the full build's verdicts onto this season's people, so a merge build
    matches the full one and a junior with an untrusted date stays a minor after he joins a pro club."""
    if not os.path.exists(CARRY):
        return
    u = json.load(open(CARRY))
    for i, p in people.items():
        if i in u.get("age_withheld", {}) and not p.get("age_withheld"):
            p["age_withheld"] = u["age_withheld"][i]
        if i in u.get("youth_last", {}):
            p["youth_last"] = max(u["youth_last"][i], p.get("youth_last") or "")
        cur = u.get("current") or {}
        for key, fields in ((cur.get("seasons") or {}).get(i) or {}).items():
            s = p["seasons"].get(key)
            if s is not None and not s.get("club"):      # in the box, gone from the list: the full build's fields
                for f, v in fields.items():
                    s.setdefault(f, v)
        for k, v in ((cur.get("bio") or {}).get(i) or {}).items():
            if p.get(k) is None or (k == "name" and p.get("box_only")):
                p[k] = v
        if not p.get("bdate") and i in (cur.get("ages") or {}):
            a, ok, minor = cur["ages"][i]
            p["age_cur"] = {"season": cur["season"], "age": a, "leagues": ok, "minor": minor}


def _nm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().upper()
    return " ".join(sorted(t for t in "".join(c if c.isalpha() else " " for c in s).split()))


def split_duplicates(people):
    """A split season (manual/code_reuse.csv) that kept its own id while someone on file has the recovered name:
    the decision to keep them apart, or to merge (point split_code at his code), has to be made by hand, with
    nationality, era and club path as evidence (Vorkapic and Tejic were merged Dec 3; Zejak has no namesake)."""
    by = defaultdict(list)
    for i, p in people.items():
        by[_nm(p.get("name"))].append(i)
    out = []
    for i, p in people.items():
        if p.get("split_from"):
            others = [j for j in by[_nm(p.get("name"))] if j != i]
            if others:
                out.append({"id": i, "name": p.get("name"), "same_name": others})
    return out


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
    os.makedirs(ID_OUT, exist_ok=True)
    with open(os.path.join(ID_OUT, "people.json"), "w") as f:      # private: has birthdates
        json.dump(people, f)
    rep = {"people": len(people), "box_only_added": added, "flags_ok": ok, "flag_problems": problems,
           "countries": len(seen), "coverage": cov, "bad_age": bad_age, "split_duplicates": split_duplicates(people)}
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
    return json.load(open(p)) if os.path.exists(p) else {}


if __name__ == "__main__":
    if "--current" in sys.argv:            # the cloud: this season's people only; links come from the bundle
        from intl import config as C
        people, rep = build(only_year=C.CURRENT_YEAR)
        print("people", rep["people"], "flags ok", rep["flags_ok"], rep["flag_problems"])
        sys.exit(0 if rep["flags_ok"] else 1)
    people, rep = build()
    link(people)
    print("people", rep["people"], "box-only added", rep["box_only_added"], "flags ok", rep["flags_ok"], rep["flag_problems"])
    print("bad ages", len(rep["bad_age"]), rep["bad_age"][:10])
    if rep["split_duplicates"]:
        print("SPLIT SEASONS WITH A NAMESAKE ON FILE (decide in manual/code_reuse.csv):", rep["split_duplicates"])
    low = {k: v for k, v in rep["coverage"].items() if v["bdate_share"] < 0.97 or v["ht_share"] < 0.9}
    print("seasons under 97% birthdate or 90% height:", json.dumps(low)[:1500])
