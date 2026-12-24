"""
Before and after the four positions (pipeline/college/positions.py, Dec 2026), without a rebuild.

    git archive origin/cbb-bundles | tar -x -C DIR
    COLLEGE_HOME=DIR python3 research/cbb-positions/compare.py [--out PUBLIC] [--guard 77]

Reads the published tables as they stood under the old three labels, takes ESPN's listing as whichever of G, F and C is
left over once the old score's box and height parts are worked out again (the bundle does not hold the listing; against
ESPN's own it is right for 99.9% of 2026-27 and 98.8% of a sample of 895 players of finished seasons), labels everybody
by the new rule (careers from the published tables, all minutes, as positions.py's gate reads them), holds every label to
final_rule.py, and runs the site's own value, All-Savant, career and comp code on the result.

--out copies public/ there with the new labels in every CBB file, so the page and the checks can be run on it. It is a
preview, not a build: the settle points stay as published, and a full build measures them again, so its numbers can
differ in the last digit. --guard tries another height limit for guards (77 is 6'5"). OUT/home
holds the listings as worked out here, so positions.py's gate can be run on the preview:
    COLLEGE_HOME=OUT/home python3 pipeline/college/positions.py gate SEASONS --public OUT Tables that already have four
labels stop it.
"""
import argparse
import copy
import gzip
import json
import os
import shutil
import sys
from collections import Counter, defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline", "college"))
import allsavant as AS  # noqa: E402
import build as B  # noqa: E402
import cbbd_client as CC  # noqa: E402
import college_value as CV  # noqa: E402
import config as C  # noqa: E402
import final_rule  # noqa: E402
import positions as P  # noqa: E402

LEFT = {"G": -0.2, "F": 0.12, "C": 0.3}          # the old blend's weight for a listing (0.2) times its place on the scale
OLD_SHAPE = [(("Guard",), 2), (("Wing",), 2), (("Big",), 1)]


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
    w = sample("poss") / (sample("poss") + 300.0)
    left = CV.nums([(scores.get(p[0]) or [None])[0] for p in doc["players"]], n) - 0.5 * (w * zb + (1 - w) * zh) - 0.3 * zh
    return [None if not np.isfinite(x) else min(LEFT, key=lambda k: abs(LEFT[k] - x)) for x in left]


def old_teams(doc, final):
    now, AS.SHAPE = AS.SHAPE, OLD_SHAPE
    try:
        return AS.teams(doc, final)
    finally:
        AS.SHAPE = now


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--guard", type=int, default=P.GUARD_MAX_HT)
    a = ap.parse_args()
    P.GUARD_MAX_HT = a.guard
    cuts = json.load(open(os.path.join(CC.HOME, "positions", "report.json")))
    if a.out:
        shutil.copytree(os.path.join(CV.PUBLIC, "cbb"), os.path.join(a.out, "cbb"), dirs_exist_ok=True)
    docs, poys, left, hon, seen = {}, 0, 0, defaultdict(list), defaultdict(list)
    for s in C.SEASONS:
        before = CV.read_doc(s)
        if "Big" not in {p[3] for p in before["players"]}:
            raise SystemExit(f"{s}: these tables do not have the old three labels; nothing to compare")
        listed = listings(before, cuts, json.load(open(os.path.join(CC.HOME, "positions", f"{s}.json"))))
        after = copy.deepcopy(before)
        own = [zip(before["samples"]["poss_g"], *((before["values"][k].get("rg") or before["values"][k]["r"]) for k in ("ast_pct", "tpar")))]
        for p, x, (n, ast, threes) in zip(after["players"], listed, *own):
            seen[p[0]].append((n or 0, ast or 0, threes or 0))
            rates, fix = P.career(seen[p[0]]), P.FIXES.get(p[0])
            p[3] = fix["label"] if fix else P.label(x, p[6], p[7], *rates)
            want = final_rule.HAND[fix["name"]] if fix else final_rule.label(x, p[6], p[7], *rates)
            if p[3] != want and a.guard == 78:
                raise SystemExit(f"{s}: {p[1]} is a {p[3]} in positions.py and a {want} in final_rule.py")
        if a.out:
            os.makedirs(os.path.join(a.out, "home", "identity"), exist_ok=True)
            with open(os.path.join(a.out, "home", "identity", f"{s}.json"), "w") as fh:
                json.dump({p[0]: {"listed": x} for p, x in zip(after["players"], listed)}, fh)
        CV.apply_doc(after, s)
        final = s < C.CURRENT
        x, y = old_teams(before, final), AS.teams(after, final)
        q = [i for i, p in enumerate(before["players"]) if p[11]]
        kinds = Counter((before["players"][i][3], after["players"][i][3]) for i in q)
        now = Counter(after["players"][i][3] for i in q)
        v0, v1 = (np.array([d["values"]["value"]["r"][i] for i in q], float) for d in (before, after))
        r0, r1 = ((-v).argsort(kind="stable").argsort(kind="stable") for v in (v0, v1))
        top = r0 < 100
        print(f"{s}: " + ", ".join(f"{now[k]} {k}s" for k in P.POSITIONS) + "; from " + ", ".join(f"{k[0]} to {k[1]} {n}" for k, n in sorted(kinds.items()) if k[0] != k[1])
              + f". Value: rank correlation {np.corrcoef(r0, r1)[0, 1]:.3f}, {int((r1[top] < 100).sum())} of the top 100 stay")
        if x["poy"]["id"] != y["poy"]["id"]:
            poys += 1
            print(f"   Player of the Year: {x['poy']['name']} {x['poy']['value']} -> {y['poy']['name']} {y['poy']['value']}")
        was, now_in = ({m["id"]: m["name"] for k in "123" for m in t["national"][k]} for t in (x, y))
        left += len(set(was) - set(now_in))
        print(f"   three national teams: out {', '.join(n for i, n in was.items() if i not in now_in) or 'nobody'}; in {', '.join(n for i, n in now_in.items() if i not in was) or 'nobody'}")
        docs[s] = {"P": after["players"], "V": after["values"], "rapm_n": after["samples"].get("rapm_n"), "through": after["through"]}
        if a.out:
            at = {p[0]: p[3] for p in after["players"]}
            B.jdump(os.path.join(a.out, "cbb", "s", f"{s}.json"), after)
            was_t = json.loads(gzip.decompress(open(os.path.join(CV.PUBLIC, "cbb", "allsavant", f"{s}.json.gz"), "rb").read()))
            t = AS.teams(after, was_t["final"], note=was_t.get("note"))
            B.jdump(os.path.join(a.out, "cbb", "allsavant", f"{s}.json"), t)
            for e, key, name in AS.honours(t):
                hon[e].append([s, key, name])
            folder = os.path.join(a.out, "cbb", "t", s)
            for f in os.listdir(folder):
                t = json.loads(gzip.decompress(open(os.path.join(folder, f), "rb").read()))
                for r in t["roster"]:
                    r[2] = at.get(r[0], r[2] if r[2] in P.POSITIONS else None)
                B.jdump(os.path.join(folder, f[:-3]), t)
    print(f"{poys} of {len(docs)} Players of the Year change; {left / len(docs):.1f} of 15 national places a season go to somebody else")
    if a.out:
        B.careers(docs, a.out, print)
        B.jdump(os.path.join(a.out, "cbb", "honours.json"), hon)
        last = {p[0]: p[3] for d in docs.values() for p in d["P"]}
        search = json.loads(gzip.decompress(open(os.path.join(CV.PUBLIC, "cbb", "search.json.gz"), "rb").read()))
        for r in search["players"]:
            r[4] = last.get(r[0], r[4])
        B.jdump(os.path.join(a.out, "cbb", "search.json"), search)


if __name__ == "__main__":
    main()
