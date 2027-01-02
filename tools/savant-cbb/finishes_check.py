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
# Where CBB Coaching Savant is known to be the one that is wrong: {(season, team, event)}. The 27 found Jan 1 2027 are put
# right (pipeline/college/coaching/events.py).
KNOWN = set()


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
