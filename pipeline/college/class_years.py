"""
class_years.py: which year of college a man is in, where our source can't say (public/cbb/years/<season>.json.gz).

ESPN's class stops at Senior, so a man in his fifth year reads "Sr" all season (B619), and once a season is over ours reads "Gr" for everybody past
his fourth year. Adam, Dec 30 2026: "5th year", then "Sure if we're 100% certain on the grades". So a man is on the list only when his own record
proves the season he started college, and he keeps the label he has when it does not.

His first season F is proven by one of these, best first:
  class    he was in F's class on ESPN's list of recruits, out of a high school (by ESPN's id for him, or as `classes` below finds him), and
           on a D1 roster or playing that season
  age      F is the first season ESPN has him on any D1 roster, he played in it, and his birthday on file makes him under 19 and a quarter on February 1.
           On men whose class is known that is the right season 99% of the time; from there up it falls (97.5% to 19 and a half, 92% to 20)
And nothing on file may speak against it: one name for his id, no other man of that name just before him, no junior college list, on a roster in every
season since (one missing season between two at the same school is a hole in ESPN's lists), T-Rank's class in later seasons at most a year behind the count
(a redshirt), and an age that fits a freshman. A man first seen on a roster without playing needs his recruiting class: ESPN puts next year's recruits on it.
T-Rank's "freshman" was tried as a third proof and left out: on 700 men whose class is known it was the right season 96.6% of the time, short of the 98.5%
asked for here (Dec 30 2026). Most misses were a year at a prep school, but one was at Yale the year the Ivy League did not play. It is only used against a man.
The number is seasons since F, that one counted, so a redshirt year counts. It is a word on the page and a choice in the class menu: no rating,
percentile or forecast reads it.

    python3 class_years.py --work DIR     once a year, in December, with next_ranks.py. About 8,500 roster pages and 25,000 recruits the first time (40
                                          minutes), then only the season's own: a file in DIR is not asked for again, but the current season's rosters are
"""
import argparse
import collections
import glob
import json
import os
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import ncaa_class as L
import next_data as D
import next_ranks as N

ROSTER = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons/{}/teams/{}/athletes?limit=1000"
FIRST, CLASSES = 2004, 2007                 # the first fall with rosters read, and the first recruiting class ESPN has
STANDIN = 2017                              # from that fall T-Rank's age is a stand-in where it has no birthday: 19.3 for a freshman, 20.3, ...
YOUNG = 19.25                               # on February 1 of his first season: too young to have been in college before
CROWD = 50                                  # some of ESPN's old lists hold 60 to 290 names for one team: not a roster
PAST = {"Sr", "Gr"}                         # only a label that stops short is replaced


def roster(y, t):
    try:
        with urllib.request.urlopen(ROSTER.format(y + 1, t), timeout=30) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return t, []
        d = N.get(ROSTER.format(y + 1, t))
    except OSError:
        d = N.get(ROSTER.format(y + 1, t))
    if d["count"] != len(d["items"]):
        raise SystemExit(f"years: team {t} has {d['count']} men in {y} and one page held {len(d['items'])}")
    return t, [re.search(r"/athletes/(-?\d+)", i["$ref"]).group(1) for i in d["items"]]


def rosters(work, teams, now):
    """{fall: {man: {teams}}}"""
    out = {}
    for y in range(FIRST, now + 1):
        p = os.path.join(work, f"roster-{y}.json")
        if y == now or not os.path.exists(p):
            with ThreadPoolExecutor(6) as e:
                rows = dict(e.map(lambda t: roster(y, t), sorted(teams)))
            with open(p, "w") as f:
                json.dump(rows, f)
        with open(p) as f:
            by = collections.defaultdict(set)
            for t, men in json.load(f).items():
                for i in men if len(men) <= CROWD else ():
                    by[i].add(t)
            out[y] = dict(by)
    return out


def recruits(work, y):
    p = os.path.join(work, f"{y}.json")
    if not os.path.exists(p):
        a = N.get(N.API.format(y))
        refs = a["items"] + [i for k in range(2, a["pageCount"] + 1) for i in N.get(N.API.format(y) + f"&page={k}")["items"]]
        if len(refs) != a["count"]:
            raise SystemExit(f"years: {y} has {a['count']} recruits, {len(refs)} read")
        with ThreadPoolExecutor(6) as e:
            rows = list(e.map(lambda i: N.get(i["$ref"]), refs))
        with open(p, "w") as f:
            json.dump(rows, f)
    with open(p) as f:
        return json.load(f)


def high(s):
    """A high school by name, without the words lists leave out: "Silver Creek High School" is Silver Creek."""
    k = re.sub(r"\b(senior|high|school|hs|prep|preparatory|academy)\b", "", (s or "").lower())
    return "at " + N.plain(k) if N.plain(k) else ""


def classes(lists, S, R):
    """{man: ({the falls of his recruiting classes, out of high school}, is he on the list as anything else)}. lists: {fall: ESPN's recruits}. By ESPN's id for
    him. A recruit without one is the only man who fits two of these: his full name, his home town or high school, on a D1 roster that fall at the school he signed with. With
    another first name ("Trey Kaufman", now Kaufman-Renn) he has to fit both the others."""
    out, full, kin, home = {}, collections.defaultdict(set), collections.defaultdict(set), collections.defaultdict(set)
    for rows in S.values():
        for i, p in rows.items():
            full[N.plain(p["name"])].add(i)
            home[i] |= {N.plain((p["home"] or "").split(",")[0]), high(p["high"])}
            for w in {N.family(p["name"]), N.family(p["name"].replace("-", " ")), N.plain(re.split(r"-", p["name"].split()[-1])[0])} - {""}:
                kin[w].add(i)
    known = {i for rows in S.values() for i in rows}
    for y, rows in lists.items():
        for r in rows:
            a, to = r["athlete"], N.signed(r)
            i, town = str(a.get("alternateId") or ""), {N.plain((a.get("hometown") or {}).get("city")), high((a.get("highSchool") or {}).get("name"))} - {""}
            if i not in known:
                there = lambda j: bool(to & (R.get(y, {}).get(j, set()) | ({S[y][j]["team"]} if j in S.get(y, {}) else set())))          # noqa: B023,E731
                from_ = lambda j: bool(town & home[j])                                                                         # noqa: B023,E731
                hit = {j for j in full[N.plain(a["fullName"])] if there(j) or from_(j)} or {j for j in kin[N.family(a["fullName"])] if there(j) and from_(j)}
                i = hit.pop() if len(hit) == 1 else ""
            if i:
                was = out.setdefault(i, (set(), []))
                was[0].add(y) if a.get("highSchool") else was[1].append(y)
    return {i: (a, bool(b)) for i, (a, b) in out.items()}


def seasons():
    """{fall: {man: dict(name, team, cls, age, home, high)}} from the site's own files"""
    out = {}
    for s in D.SEASONS:
        d = D.rd("cbb", "s", s)
        c = [d["cols"].index(k) for k in ("id", "name", "team", "cls", "age", "hometown", "high_school")]
        out[D.year(s)] = {str(p[c[0]]): dict(name=p[c[1]], team=str(p[c[2]]), cls=L.counted(s, p[c[0]], p[c[3]]), age=p[c[4]], home=p[c[5]], high=p[c[6]]) for p in d["players"]}
    return out


def trank(p, y):
    """T-Rank's class that season, 1 for a freshman, where its age is the stand-in made from it. savant-cbb.js ageOf has the story."""
    return round(p["age"] - 19.3) + 1 if y >= STANDIN and p["age"] is not None and round(100 * p["age"]) % 100 == 30 else None


def start(i, y, P, R, rec, names):
    """-> (the fall he started, what proves it) or (None, why not), from what is on file through season y. P: his seasons here, {fall: row}"""
    on = sorted({k for k in R if k <= y and i in R[k]} | {k for k in P if k <= y})
    s0, real = min(P), {k: p["age"] for k, p in P.items() if p["age"] is not None and trank(p, k) is None}
    cl, other = rec.get(i, (set(), False))
    if len({N.plain(p["name"]) for p in P.values()}) > 1:
        return None, "two names under one id"
    if other or len(cl) > 1:
        return None, "on two recruiting lists, or the junior college one"
    if cl:
        F, why = min(cl), "class"
        if F > s0 or F not in on:
            return None, "his recruiting class is not the season he came in"
    else:
        F = on[0]
        if F == FIRST or F != s0:
            return None, "on a roster before he played, and no recruiting class"
        why = "age"
        if real.get(F, 99) >= YOUNG:
            return None, "nothing says he was a freshman"
    at = lambda k: R.get(k, {}).get(i, set()) | ({P[k]["team"]} if k in P else set())                # noqa: E731
    if any(k not in on and not at(k - 1) & at(k + 1) for k in range(F, y + 1)):
        return None, "a season on no roster"
    if any(trank(p, k) is not None and not k - F <= trank(p, k) <= k - F + 1 for k, p in P.items() if k <= y):
        return None, "T-Rank says another year"
    if real and not 16.5 <= F + max(a - k for k, a in real.items()) < 21:
        return None, "his age does not fit a freshman"
    if any(j != i and lo < s0 and hi >= F - 4 for j, lo, hi in names[N.plain(P[s0]["name"])]):
        return None, "another man of that name just before him"
    return F, why


def build(S, R, rec):
    men, names = collections.defaultdict(dict), collections.defaultdict(list)
    for y, rows in S.items():
        for i, p in rows.items():
            men[i][y] = p
    for i, P in men.items():
        for n in {N.plain(p["name"]) for p in P.values()}:
            names[n].append((i, min(P), max(P)))
    docs, why = {}, collections.Counter()
    for y, rows in S.items():
        out = {}
        for i, p in rows.items():
            if p["cls"] in PAST:
                F, w = start(i, y, men[i], R, rec, names)
                n = y - F + 1 if F else None
                if n and n >= 5:
                    out[i] = n
                why[y, w if F is None or n >= 5 else "in his first four years"] += 1
        docs[y] = dict(season=f"{y}-{(y + 1) % 100:02d}", of=sum(p["cls"] in PAST for p in rows.values()), men=dict(sorted(out.items())))
    return docs, why


def agree(S, R, rec):
    """The weaker proof on the men whose recruiting class is known: {proof: (men, share whose first season is their class)}. T-Rank's beside it, not used."""
    hit = collections.defaultdict(list)
    first = {}
    for y in sorted(S):
        for i, p in S[y].items():
            first.setdefault(i, (y, p))
    for i, (y, p) in first.items():
        cl, other = rec.get(i, (set(), False))
        if len(cl) == 1 and not other and not any(i in R[k] for k in R if k < y):
            if trank(p, y) == 1:
                hit["T-Rank"].append(y == min(cl))
            elif p["age"] is not None and trank(p, y) is None and p["age"] < YOUNG:
                hit["age"].append(y == min(cl))
    return {k: (len(v), sum(v) / len(v)) for k, v in hit.items()}


def inputs(S, R, lists, rec):
    """{fall: (D1 teams ESPN has a roster for, recruits on its list, share of the men in their first season it can prove)}, for the falls since T-Rank's stand-in ages"""
    first, on = {}, {}
    for y in sorted(S):
        for i in S[y]:
            first.setdefault(i, y)
    for y in sorted(R):
        for i in R[y]:
            on.setdefault(i, y)
    out = {}
    for y in range(STANDIN + 1, max(S) + 1):
        new = [i for i in S[y] if first[i] == y and on.get(i, y) >= y]
        can = [i for i in new if rec.get(i, (set(), 0))[0] == {y} or S[y][i]["age"] is not None and trank(S[y][i], y) is None and S[y][i]["age"] < YOUNG]
        out[y] = len({t for x in R.get(y, {}).values() for t in x}), len(lists.get(y, [])), len(can) / max(1, len(new))
    return out


def gate(docs, seen, old, had):
    """What stops the file. had: `inputs`. The last season's share was held to .1 until Dec 30 2026. 2025-26 has .091 with nothing missing: rosters for 370 teams,
    a full list of recruits, and as many provable freshmen as the falls around it. There were fewer men to prove (424 seem to be in a fifth year or later, 746 the
    year before, the last big group with the Covid year), so the floor is .08 and what goes in is checked by itself, which a share can't do."""
    bad = [f"{k} was right on {100 * s:.1f}% of {n} men whose class is known" for k, (n, s) in seen.items() if k == "age" and (n < 300 or s < .985)]
    if "age" not in seen:
        bad.append("the proof by age could not be tested")
    for y, (teams, listed, can) in had.items():
        if teams < 340 or listed < 350 or can < (.15 if y == max(had) else .18):           # the newest fall has no birthdays yet
            bad.append(f"fall {y}: rosters for {teams} teams, {listed} recruits, {100 * can:.1f}% of the new men provable")
    at = {}
    for y, d in sorted(docs.items()):
        if any(not 5 <= n <= 9 for n in d["men"].values()):
            bad.append(f"{d['season']}: a year under 5 or over 9")
        if any(at.setdefault(i, y - n) != y - n for i, n in d["men"].items()):
            bad.append(f"{d['season']}: a man who started in another season than the year before")
        if y >= STANDIN + 5 and not .08 <= len(d["men"]) / d["of"] <= .5:
            bad.append(f"{d['season']}: {len(d['men'])} of {d['of']} men")
        if y in old and len(d["men"]) < .9 * len(old[y]["men"]):
            bad.append(f"{d['season']}: {len(d['men'])} men, down from {len(old[y]['men'])}")
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True, help="a folder for ESPN's pages")
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    out, S = os.path.join(D.F.PUBLIC, "cbb", "years"), seasons()
    now = max(S)
    R = rosters(a.work, {p["team"] for rows in S.values() for p in rows.values()}, now)
    lists = {y: recruits(a.work, y) for y in range(CLASSES, now + 1)}
    rec = classes(lists, S, R)
    docs, why = build(S, R, rec)
    seen, old = agree(S, R, rec), {D.year(d["season"]): d for d in map(D.load, glob.glob(os.path.join(out, "*.json.gz")))}
    bad = gate(docs, seen, old, inputs(S, R, lists, rec))
    if bad:
        sys.exit("years: nothing written. " + "; ".join(bad))
    os.makedirs(out, exist_ok=True)
    for d in docs.values():
        with open(os.path.join(out, d["season"] + ".json.gz"), "wb") as f:
            f.write(D.pack(d))
    print("checked on men whose class is known:", {k: (n, round(100 * s, 1)) for k, (n, s) in seen.items()})
    for y, d in sorted(docs.items()):
        print(d["season"], len(d["men"]), "of", d["of"], sorted(collections.Counter(d["men"].values()).items()), {w: n for (k, w), n in why.most_common() if k == y} if y >= now - 1 else "")


if __name__ == "__main__":
    main()
