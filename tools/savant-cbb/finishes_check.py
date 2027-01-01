"""
The second look at how every season ended: our files (pipeline/college/finishes.py, from ESPN's games) against CBB Coaching Savant's coach
files, whose tournament results were read from Wikipedia's brackets (pipeline/college/coaching/tourney.py). Different code, different source.

    python3 tools/savant-cbb/finishes_check.py      counts, and every team-season where the two differ that KNOWN does not explain
"""
import glob
import gzip
import json
import os
import sys
from collections import Counter

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
ROUND = {0: "CH", 1: "NC", 2: "F4", 3: "E8", 4: "S16", 5: "R32", 6: "R64", 7: "FF", None: "NOGAME"}
# Where CBB Coaching Savant is the one that is wrong (found Jan 1 2027, on the bug list). A tournament called off over
# COVID in March 2020 has no champion; the rest mark the wrong finalist, or a third-place game's winner. Each final was
# read from ESPN's page of the game: the score is in the row.
CT = "Conference tournament"
KNOWN = {("2019-20", t, CT) for t in "183 290 195 2504 261 304 8 305 2320 2448 2230 265 2306 276 84 2612".split()} | {
    ("2009-10", "2737", CT), ("2009-10", "2413", CT), ("2009-10", "2473", CT), ("2009-10", "93", CT), ("2009-10", "2277", CT),
    ("2010-11", "2473", CT), ("2010-11", "2427", CT), ("2010-11", "2636", CT), ("2017-18", "2681", CT),
    ("2020-21", "2348", "NIT"), ("2020-21", "235", "NIT")}


def rd(p):
    with gzip.open(p, "rb") as fh:
        return json.loads(fh.read())


def compare(docs):
    n, bad = Counter(), []
    for p in glob.glob(os.path.join(REPO, "public", "cbcs", "c", "*.json.gz")):
        for s in rd(p).get("seasons") or []:
            k, t = (s.get("season"), str(s.get("team"))), s.get("tournament")
            o = docs.get(k[0], {}).get(k[1])
            if o is None or not t:
                continue
            if t.get("result"):
                x = o.get("n")
                ok = bool(x) and (ROUND[x[1]], x[0]) == (t["result"], t["seed"])
                n["ncaa", ok] += 1
                if not ok:
                    bad.append((k, "ncaa", x, t["seed"], t["result"]))
            for e in t.get("other") or []:
                x = [o["t"]] if e["event"] == "Conference tournament" and "t" in o else [q[1:] for q in o.get("p", []) if q[0] == e["event"]]
                ok = bool(x) and (x[0][0] == 0) == e["champion"]
                n[e["event"], ok] += 1
                if not ok:
                    bad.append((k, e["event"], x, e))
    fixed = KNOWN - {(b[0][0], b[0][1], b[1]) for b in bad}      # Coaching Savant put right: take it off the list
    return n, [b for b in bad if (b[0][0], b[0][1], b[1]) not in KNOWN] + sorted((k, "no longer differs") for k in fixed)


if __name__ == "__main__":
    F = os.path.join(REPO, "public", "cbb", "finish")
    docs = {os.path.basename(p)[:7]: rd(p)["teams"] for p in glob.glob(os.path.join(F, "*.json.gz"))}
    n, bad = compare(docs)
    print({" ".join(map(str, k)): v for k, v in sorted(n.items(), key=str)})
    for b in bad:
        print(b)
    sys.exit(bool(bad))
