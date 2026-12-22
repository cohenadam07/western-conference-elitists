"""netrank.py — the NCAA's NET, for Quad splits and a reference column. Through ncaa-api, one call.
NET only exists as the current table: from early December of a season it is captured each night
into ref/net-<season>.json; seasons before this build have only their final table where one could
still be read, and the rest say "not tracked". Written {ESPN team id: rank}, by school name.

A school is matched by its exact name or by SCHOOL, and by nothing else (B342, Dec 22 2026). It used to be
matched by a like name with the same record, so "Western Ky." took Eastern Kentucky, 11 teams wore another
school's rank, 8 had none, and which ones changed with the night's records. A school that matches neither way
has no rank and a warning names it."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "basketball"))
import cbbd_client as CC  # noqa: E402
import fallback as F  # noqa: E402
import season as SZ  # noqa: E402
from namematch import words  # noqa: E402

# The NCAA's short names -> ESPN team id. All 365 schools of the Dec 20 2026 table checked: the 301 others match
# ESPN's name exactly, and each school's record in the table is its record in our games.
SCHOOL = {
    "Southern California": "30", "Miami (FL)": "2390", "St. John's (NY)": "2599", "Saint Mary's (CA)": "2608", "Western Ky.": "98", "UNCW": "350",
    "Central Ark.": "2110", "South Fla.": "58", "NIU": "2459", "Boston U.": "104", "Western Mich.": "2711", "SFA": "2617", "Penn": "219",
    "CSU Bakersfield": "2934", "St. Thomas (MN)": "2900", "Queens (NC)": "2511", "Eastern Mich.": "2199", "Southern Ill.": "79",
    "Middle Tenn.": "2393", "ETSU": "2193", "Northern Ariz.": "2464", "American": "44", "Lamar University": "2320", "Fla. Atlantic": "2226",
    "A&M-Corpus Christi": "357", "FIU": "2229", "CSUN": "2463", "Col. of Charleston": "232", "FGCU": "526", "UTRGV": "292", "LMU (CA)": "2351",
    "FDU": "161", "Southeastern La.": "2545", "Charleston So.": "2127", "Western Caro.": "2717", "Eastern Wash.": "331", "N.C. A&T": "2448",
    "Central Mich.": "2117", "IU Indy": "85", "UNI": "2460", "SIUE": "2565", "Ga. Southern": "290", "North Ala.": "2453", "Eastern Ky.": "2198",
    "Northern Colo.": "2458", "Northern Ky.": "94", "LIU": "112358", "Southern Ind.": "88", "Prairie View": "2504", "Southeast Mo. St.": "2546",
    "West Ga.": "2698", "Army West Point": "349", "Southern U.": "2582", "ULM": "2433", "Central Conn. St.": "2115", "Western Ill.": "2710",
    "Mississippi Val.": "2400", "UIW": "2916", "USC Upstate": "2908", "Eastern Ill.": "2197", "N.C. Central": "2428", "UMES": "2379",
    "Alcorn": "2016", "Ark.-Pine Bluff": "2029",
}
MIN_MATCHED = 0.95        # of the D1 teams; under it the file is not replaced


def key(s):
    return "".join(words(s.replace("St.", "State").replace("(", " ").replace(")", " ")))


def match(rows, teams):
    """({ESPN team id: rank}, [schools with no certain match]). teams: {ESPN id: name} of the season's D1 teams."""
    by = {}
    for t, name in teams.items():
        by.setdefault(key(name or ""), []).append(t)
    got, miss = {}, []
    for r in rows:
        t = SCHOOL.get(r["School"])
        if t is None:
            same = by.get(key(r["School"])) or []
            t = same[0] if len(same) == 1 else None
        if t in teams:
            got.setdefault(t, []).append(r)
        else:
            miss.append(r["School"])
    for t, rs in got.items():
        if len(rs) > 1:                      # two schools on one team: neither is certain
            miss += [r["School"] for r in rs]
    return {t: int(rs[0]["Rank"]) for t, rs in got.items() if len(rs) == 1}, miss


def fetch(season):
    d = F.nget("/rankings/basketball-men/d1/ncaa-mens-basketball-net-rankings")
    ids = json.load(open(os.path.join(SZ.OUT, season, "ids.json")))["teams"]
    teams = {t: v.get("loc") for t, v in ids.items() if v.get("conf")}
    out, miss = match(d.get("data", []), teams)
    none = sorted(teams[t] or t for t in teams if t not in out)
    if miss or none:
        print(f"::warning::CBB {season} NET: no certain match for the NCAA's {miss[:20]}; no rank for {none[:20]}")
    if len(out) < MIN_MATCHED * len(teams):
        raise SystemExit(f"{season}: only {len(out)} of {len(teams)} teams matched the NET table; the last copy stands")
    p = os.path.join(CC.HOME, "ref", f"net-{season}.json")
    json.dump(out, open(p + ".tmp", "w"))
    os.replace(p + ".tmp", p)
    print(season, d.get("updated"), len(out), "matched; unmatched:", miss[:20])


if __name__ == "__main__":
    fetch(sys.argv[1])
