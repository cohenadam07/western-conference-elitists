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
                    added += 1
                people[i]["seasons"].setdefault(f"{lg['key']}/{lbl}", {}).setdefault("played", True)
    return added


def report(people):
    """Coverage by competition-season and age sanity."""
    cov = defaultdict(lambda: {"n": 0, "bdate": 0, "ht": 0, "img": 0, "nat": 0})
    bad_age = []
    for p in people.values():
        for key, s in p["seasons"].items():
            lg, lbl = key.split("/")
            c = cov[key]
            c["n"] += 1
            c["bdate"] += bool(p.get("bdate"))
            c["ht"] += bool(p.get("ht"))
            c["img"] += bool(s.get("img"))
            c["nat"] += bool(p.get("nat"))
            a = age_on(p.get("bdate"), lbl)
            band = L.LEAGUES[lg].get("age_band") or [15, 45]
            if a is not None and not (band[0] <= a <= max(band[1], 45 if not L.LEAGUES[lg].get("age_band") else band[1])):
                bad_age.append({"id": p["id"], "season": key, "age": a})
    return {k: dict(v, bdate_share=round(v["bdate"] / v["n"], 4), ht_share=round(v["ht"] / v["n"], 4))
            for k, v in sorted(cov.items())}, bad_age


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


def build(links=None, only_year=None):
    people, seen = collect(only_year)
    added = add_box_only(people)
    ok, problems = F.check(seen)
    cov, bad_age = report(people)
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
    low = {k: v for k, v in rep["coverage"].items() if v["bdate_share"] < 0.97 or v["ht_share"] < 0.9}
    print("seasons under 97% birthdate or 90% height:", json.dumps(low)[:1500])
