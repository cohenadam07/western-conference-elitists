#!/usr/bin/env python3
"""
validate.py: how well a season's worth guesses the next contract (writes contract_value/validation.json).

Every negotiated deal since 2006 that was not a maximum (gm_feed/contract_grades.json), against what the player was worth
the season before by the Value tab's math (tools/savant-paid/second.py, the second calculation). Reported beside two
guesses that need no model: the same share of the cap as last year, and the median deal for everybody.

What it can't say: the point price is fitted on some of the same deals; players who got no deal are not counted; and
minimum deals are left out because the league sets them. build.py takes "misses" (the median miss by how much the player
was worth) into model.json: the page calls a gap even when it is inside the usual miss.

  python3 pipeline/basketball/contract_value/validate.py             about 90 seconds; run it when the math or the prices change
"""
import importlib.util
import json
import os
import statistics as st

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
BINS = [0.0, 0.02, 0.04, 0.07, 0.10, 0.15, 0.20, 1.0]


def load(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return json.load(f)


def corr(a, b):
    return st.correlation(a, b)


def main():
    spec = importlib.util.spec_from_file_location("second", os.path.join(ROOT, "tools", "savant-paid", "second.py"))
    S = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(S)
    ids = {}
    folder = os.path.join(ROOT, "public", "contracts", "p")
    for f in os.listdir(folder):
        d = load("public", "contracts", "p", f)
        if d.get("br_id"):
            ids[d["br_id"]] = str(d["id"])
    deals = load("pipeline", "basketball", "contracts", "data", "gm_feed", "contract_grades.json")["contracts"]
    caps = lambda s: load("public", "contracts", "s", s + ".json")["cap"]  # noqa: E731
    S.KEYS, S.beside = [], lambda *_: {}            # worth only: no need to count or rank every stat here
    done, rows = {}, []
    for c in deals:
        a = c["seasons"][0]
        y = int(a["season"][:4])
        prev = f"{y - 1}-{y % 100:02d}"
        if a.get("to_come") or a["type"] != "negotiated" or c["max_deal"] or prev < "2005-06" or c["br_id"] not in ids:
            continue
        if prev not in done:
            done[prev] = S.work(prev)
        w = done[prev]["worth"].get(ids[c["br_id"]])
        if w is None:
            continue
        old = load("public", "contracts", "s", prev + ".json")
        rows.append({"next": a["pay"] / caps(a["season"]), "worth": w[0], "vorp": w[1], "old": old["players"][ids[c["br_id"]]][0] / old["cap"]})
    nxt = [r["next"] for r in rows]
    mid = st.median(nxt)
    miss = {k: [abs((mid if k == "median" else r[k]) - r["next"]) for r in rows] for k in ("worth", "vorp", "old", "median")}
    bins, mid_of = [], lambda m, i: round(st.median(x[i] for x in m), 4)
    for lo, hi in zip(BINS, BINS[1:]):
        bins.append([(r["worth"], abs(r["worth"] - r["next"])) for r in rows if lo <= r["worth"] < hi])
        while len(bins) > 1 and mid_of(bins[-1], 1) <= mid_of(bins[-2], 1):      # the more he is worth the wider the miss: where a small group says otherwise it joins the one under it
            bins[-2:] = [bins[-2] + bins[-1]]
    bins = [[mid_of(m, 0), mid_of(m, 1), len(m)] for m in bins]
    out = {
        "note": "Built by pipeline/basketball/contract_value/validate.py; do not edit by hand.",
        "deals": len(rows), "median_miss": round(st.median(miss["worth"]), 4),
        "within_2_5": {k: round(sum(x <= 0.025 for x in v) / len(v), 3) for k, v in miss.items()},
        "r": {k: round(corr([r[k] for r in rows], nxt), 3) for k in ("worth", "vorp", "old")},
        "over_10": {"deals": sum(r["worth"] >= 0.1 for r in rows),
                    "median_miss": round(st.median(abs(r["worth"] - r["next"]) for r in rows if r["worth"] >= 0.1), 4)},
        "misses": bins,
    }
    text = json.dumps(out, indent=1, default=lambda v: v.item()) + "\n"      # numpy's numbers as plain ones
    with open(os.path.join(HERE, "validation.json"), "w", encoding="utf-8") as f:
        f.write(text)
    print(text)


if __name__ == "__main__":
    main()
