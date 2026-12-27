"""
The labels and the lineup spots against the Naismith Hall of Fame's award watch lists (watchlists.json).

    python3 research/cbb-positions/watchlists.py [PUBLIC]        (default: this repo's public/)

The Hall names twenty players a position before each season, for the Cousy (point guard), West (shooting guard), Erving
(small forward), Malone (power forward) and Abdul-Jabbar (center) awards. Names are matched inside a season and only
when one player has the name. The spots are counted here from the lineups, not with savant-cbb.js, whose answer is the
same.
"""
import glob
import gzip
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline", "dataroom"))
from pro_links import norm  # noqa: E402

SPOTS = ["PG", "SG", "SF", "PF", "C"]
WANT = {"PG": "Guard", "SG": "Guard", "SF": "Wing", "PF": "Forward", "C": "Center"}
DEPTH = {"Guard": 0, "Wing": 1, "Forward": 2, "Center": 3, "Big": 3}


def read(path):
    with gzip.open(path) as fh:
        return json.load(fh)


def main(public):
    rows = json.load(open(os.path.join(HERE, "watchlists.json")))["rows"]
    label, spot, seen, missing = Counter(), Counter(), Counter(), []
    for season in sorted({r[0] for r in rows}):
        d = read(os.path.join(public, "cbb", "s", f"{season}.json.gz"))
        ast = d["values"]["ast_pct"]["r"]
        key = {p[0]: (DEPTH.get(p[3], 1), p[6] or 77, p[7] or 200, -(ast[i] or 0), int(p[0])) for i, p in enumerate(d["players"])}
        pos, names = {p[0]: p[3] for p in d["players"]}, defaultdict(list)
        for p in d["players"]:
            names[norm(p[1])].append(p[0])
        sec = defaultdict(lambda: [0.0] * 5)
        for f in glob.glob(os.path.join(public, "cbb", "t", season, "*.json.gz")):
            t = read(f)
            for five in t.get("fives") or []:
                ids = [t["roster"][i][0] for i in five[0] if i >= 0]
                if len(ids) == 5 and all(i in key for i in ids):
                    for i in ids:
                        sec[i][sum(key[j] < key[i] for j in ids)] += five[1]
        for s, want, name, _school in rows:
            if s != season:
                continue
            ids = names[norm(name)]
            if len(ids) != 1:
                missing.append(f"{name} {season}")
                continue
            label["n"] += 1
            label["four groups"] += pos[ids[0]] == WANT[want]
            label["guard or not"] += (pos[ids[0]] == "Guard") == (WANT[want] == "Guard")
            if sum(sec[ids[0]]):
                off = abs(sec[ids[0]].index(max(sec[ids[0]])) - SPOTS.index(want))
                spot["n"] += 1
                spot["exact"] += off == 0
                spot["within one"] += off <= 1
            seen[(want, pos[ids[0]])] += 1
    for name, c in (("label", label), ("lineup spot", spot)):
        print(f"{name}: {c['n']} players; " + ", ".join(f"{k} {100 * v / c['n']:.1f}%" for k, v in c.items() if k != "n"))
    for want in SPOTS:
        print(f"  {want}: " + ", ".join(f"{k[1]} {v}" for k, v in sorted(seen.items(), key=lambda x: -x[1]) if k[0] == want))
    print("not matched:", ", ".join(missing) or "nobody")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "public"))
