"""
next_ranks.py: where a man ranked out of high school when the season file has no ranking for him (public/cbb/next/ranks.json.gz). Two sources, in this order:

  1. an earlier season's file on this site that did have it (B627)
  2. ESPN's own list of recruits, from its public API: about 400 a class, the first 300 or so ranked, most of the rest graded only

A man is matched by ESPN's id for him, or by name plus the school he signed with being the first he played for. Never by name alone. ESPN gives junior
college men a rank of 1 or 2, most with a grade of 0: those aren't high school rankings and are left out. It changes no rating: those use the first list alone.

    python3 next_ranks.py --work DIR      once a year, in December, when the freshmen have played. It asks ESPN for a recruit at a time, about 2,500 pages,
                                          and keeps what it has in DIR
"""
import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import next_data as D

API = "https://sports.core.api.espn.com/v2/sports/basketball/leagues/mens-college-basketball/seasons/{}/recruits?limit=1000"
FIRST = 2021                                                                   # the oldest class with men still playing
KEYS = ["rank", "stars", "grade", "class", "from"]


def get(url):
    for k in range(4):
        try:
            with urllib.request.urlopen(url.replace("http://", "https://"), timeout=30) as r:
                return json.load(r)
        except OSError:
            time.sleep(2 ** k)
    raise SystemExit(f"ranks: ESPN did not answer: {url}")


def recruits(y, work):
    p = os.path.join(work, f"{y}.json")
    if not os.path.exists(p):
        d = get(API.format(y))
        if d["count"] != len(d["items"]):
            raise SystemExit(f"ranks: {y} has {d['count']} recruits and one page held {len(d['items'])}")
        with ThreadPoolExecutor(6) as e:
            rows = list(e.map(lambda i: get(i["$ref"]), d["items"]))
        with open(p, "w") as f:
            json.dump(rows, f)
    with open(p) as f:
        return json.load(f)


def plain(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub("[^a-z]", "", re.sub(r"[ .]+(jr|sr|ii|iii|iv)\.?$", "", s.strip()))


def family(s):
    w = [x for x in re.split(r"[ ]+", s.strip()) if plain(x) and x.lower().strip(".") not in ("jr", "sr", "ii", "iii", "iv")]
    return plain(w[-1]) if w else ""


def signed(r):
    return {re.search(r"/teams/(\d+)", s["team"]["$ref"]).group(1) for s in r.get("schools") or [] if s.get("status", {}).get("description") in ("Signed", "Committed", "Enrolled") and s.get("team", {}).get("$ref")}


def match(classes, first):
    """{man: [rank or 0, grade, class]}. first: {man: (his first season's year, his first school, name)}"""
    full, sur = defaultdict(list), defaultdict(list)
    for i, (y, t, n) in first.items():
        full[plain(n), t].append((i, y))
        sur[family(n), t].append((i, y))
    out, taken = {}, defaultdict(int)
    for y, rows in classes.items():
        for r in rows:
            a, g = r["athlete"], int(r.get("grade") or 0)
            rank = next((int(x["value"]) for x in r.get("attributes") or [] if x["name"] == "rank" and x.get("value")), 0)
            if not g or not a.get("highSchool") or 0 < rank <= 25 and g < 87:             # junior college men, and two No. 1s in 2024
                continue
            i = str(a.get("alternateId") or "")
            if i not in first:
                to = signed(r)
                hit = {m for t in to for m, fy in full[plain(a["fullName"]), t] if fy >= y} or {m for t in to for m, fy in sur[family(a["fullName"]), t] if fy == y}
                hit = hit if len(hit) == 1 else set()                              # his full name, or a nickname with the family name, at that school that fall
                if not hit:
                    continue
                i = hit.pop()
            taken[i] += 1
            out[i] = [rank, g, y]
    return {i: v for i, v in out.items() if taken[i] == 1}


def build(work, now=D.NOW):
    y0, first, ours, last = D.year(now), {}, {}, {}
    for s in [s for s in D.SEASONS if D.year(s) >= FIRST - 1]:
        d = D.rd("cbb", "s", s)
        c = {k: j for j, k in enumerate(d["cols"])}
        for p in d["players"]:
            i = str(p[c["id"]])
            first.setdefault(i, (D.year(s), str(p[c["team"]]), p[c["name"]]))
            last[i] = p[c["recruit_rank"]]
            if p[c["recruit_rank"]]:
                ours[i] = [p[c["recruit_rank"]], p[c["stars"]]]
    espn = match({y: recruits(y, work) for y in range(FIRST, y0 + 1)}, {i: v for i, v in first.items()})
    men = {i: [*ours[i], 0, 0, "file"] for i in ours if not last[i]}
    men |= {i: [r, 0, g, y, "espn"] for i, (r, g, y) in espn.items() if i not in ours}
    both = [(ours[i][0], espn[i][0]) for i in ours if i in espn and espn[i][0]]
    return dict(season=now, first=FIRST, keys=KEYS, men=dict(sorted(men.items()))), both


def gate(d, both):
    bad, gap = [], sorted(abs(a - b) for a, b in both)
    if len(both) < 500 or gap[len(gap) // 2] > 25:
        bad.append(f"the two lists agree on {len(both)} men, {gap[len(gap) // 2] if gap else '-'} places apart in the middle")
    if any(not (0 <= v[0] <= 600 and (v[4] == "file" and v[0] or v[4] == "espn" and 60 <= v[2] <= 100 and FIRST <= v[3] <= D.year(d["season"]))) for v in d["men"].values()):
        bad.append("a rank, grade or class out of range")
    return bad


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    doc, both = build(a.work)
    if gate(doc, both):
        sys.exit("ranks: nothing written. " + "; ".join(gate(doc, both)))
    with open(os.path.join(D.OUT, "ranks.json.gz"), "wb") as f:
        f.write(D.pack(doc))
    n = doc["men"].values()
    print(f"{len(n)} men: {sum(v[4] == 'file' for v in n)} from our own earlier files, {sum(v[4] == 'espn' and v[0] > 0 for v in n)} ranked by ESPN, {sum(v[4] == 'espn' and not v[0] for v in n)} graded only. On {len(both)} men both rank they are {sorted(abs(x - y) for x, y in both)[len(both) // 2]} places apart in the middle")
