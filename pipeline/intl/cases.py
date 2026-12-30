"""
cases.py: hold a league's build to totals its own site prints. manual/<league>_cases.json has the men, read by hand.

    INTL_OUT=... python3 pipeline/intl/cases.py aba        # exits 1 on any difference, which stops the build
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))


def wrong(cases, cols, rows_of):
    """rows_of(season) -> the season's player-games, or None when it is not built here. -> (checked, differences)"""
    checked, bad = 0, []
    for season, code, name, want in cases:
        rows = rows_of(season)
        if rows is None:
            continue
        mine = [r for r in rows if r["eid"] == code and r["min"]]
        got = [len(mine)] + [round(sum(r[k] or 0 for r in mine)) for k in cols[1:]]
        checked += 1
        bad += [f"{season} {name}: {k} is {g}, the league says {w}" for k, g, w in zip(cols, got, want) if g != w]
    return checked, bad


def load(league):
    with open(os.path.join(HERE, "manual", f"{league}_cases.json")) as f:
        d = json.load(f)
    return d["cases"], d["cols"]


if __name__ == "__main__":
    from intl import aggregate as A
    lg = sys.argv[1]
    n, bad = wrong(*load(lg), lambda s: A.load(lg, s, "rows"))
    for b in bad:
        print(f"::error::{lg} {b}")
    print(f"{lg}: {n} men held to the league's own season totals, {len(bad)} differences")
    sys.exit(1 if bad else 0)
