"""
Before and after the listed-guard rule (pipeline/college/positions.py, Dec 24 2026), without a rebuild.

    git archive origin/cbb-bundles | tar -x -C DIR
    COLLEGE_HOME=DIR python3 research/cbb-positions/compare.py

Reads the published tables as they stood before the rule, works the score out again from the published stats, and takes
ESPN's listing as whichever of G, F and C is left over (the bundle does not hold the listing; against ESPN's own for
2,784 players of 2026-27 this is right 99.9% of the time). Then it relabels, and runs the site's own value and
All-Savant code on the result. The settle points stay as published; a full build measures them again, so its numbers
can differ in the last digit. Run it on tables that already have the rule and it finds nobody to move.
"""
import copy
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline", "college"))
import allsavant as AS  # noqa: E402
import cbbd_client as CC  # noqa: E402
import college_value as CV  # noqa: E402
import config as C  # noqa: E402
import positions as P  # noqa: E402

LEFT = {"G": -0.2, "F": 0.12, "C": 0.3}


def listings(doc, cuts, scores):
    n = len(doc["players"])

    def stat(k):
        c = doc["values"].get(k) or {}
        return CV.nums(c.get("rg") or c.get("r"), n)

    def sample(k):
        return CV.nums(doc["samples"].get(k + "_g") or doc["samples"].get(k), n)
    o, d = sample("n_orbd"), sample("n_drbd")
    with np.errstate(all="ignore"):
        trb = (stat("orb_pct") * o + stat("drb_pct") * d) / (o + d)
    z = np.nan_to_num
    est = np.clip(2.130 + 8.668 * trb / 100 - 2.486 * z(stat("stl_pct")) / 100 + 0.992 * np.nan_to_num(stat("pf"), nan=0.2) - 3.536 * z(stat("ast_pct")) / 100 + 1.667 * z(stat("blk_pct")) / 100, 1, 5)
    zb = (est - cuts["box_mean"]) / cuts["box_sd"]
    zh = z((CV.nums([p[6] for p in doc["players"]], n) - cuts["ht_mean"]) / cuts["ht_sd"])
    w = sample("poss") / (sample("poss") + P.BLEND_K)
    left = CV.nums([(scores.get(p[0]) or [None])[0] for p in doc["players"]], n) - 0.5 * (w * zb + (1 - w) * zh) - 0.3 * zh
    return [None if not np.isfinite(x) else min(LEFT, key=lambda k: abs(LEFT[k] - x)) for x in left]


def main():
    cuts = json.load(open(os.path.join(CC.HOME, "positions", "report.json")))
    for s in C.SEASONS:
        before = CV.read_doc(s)
        listed = listings(before, cuts, json.load(open(os.path.join(CC.HOME, "positions", f"{s}.json"))))
        after, moved = copy.deepcopy(before), 0
        for p, x in zip(after["players"], listed):
            if x == "G" and p[6] and p[6] <= P.GUARD_MAX_HT and p[3] != "Guard":
                p[3] = "Guard"
                moved += p[11]
        CV.apply_doc(after, s)
        a, b = AS.teams(before, True), AS.teams(after, True)
        print(f"{s}: {moved} qualified players move to Guard")
        if a["poy"]["id"] != b["poy"]["id"]:
            print(f"   Player of the Year: {a['poy']['name']} {a['poy']['value']} -> {b['poy']['name']} {b['poy']['value']}")
        for k in "123":
            x, y = ([q["name"] for q in t["national"][k]] for t in (a, b))
            if set(x) != set(y):
                print(f"   team {k}: out {', '.join(q for q in x if q not in y)}; in {', '.join(q for q in y if q not in x)}")


if __name__ == "__main__":
    main()
