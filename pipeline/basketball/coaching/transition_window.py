"""
transition_window.py — the regression check for the transition window (B09/B24/B43, decided Dec 8 2026).

The window was moved from the rebound to the opponent's miss and set to 10 seconds so that the seasons the
site has shown, 2017-18 to 2025-26, stay where readers have seen them (about .17). This recounts each of those
seasons with the code as it stands and compares the league's transition share with what was live on Dec 8 2026
(nba.coaching_games, the mean over regular-season team-games of trans_share, read from the Data Room that day).
Each season must sit within .01 of it.

It also recounts with the old rule (7 s from the rebound) as a calibration: that must reproduce the live figure,
or the comparison is not like for like.

Needs the ESPN game cache (the Mac's ~/Basketball-Savant/espn-cache, or BCS_ESPN_CACHE). About a minute a season.

    python3 transition_window.py              # every season 2017-18 to 2025-26; exit 1 if one is off by more than .01
    python3 transition_window.py 2024-25      # one season
"""
import concurrent.futures as cf
import gzip
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

# Live on Dec 8 2026: SELECT season, avg(trans_share) FROM nba.coaching_games WHERE type = 'RS' GROUP BY season
LIVE = {"2017-18": 0.1665, "2018-19": 0.1700, "2019-20": 0.1664, "2020-21": 0.1631, "2021-22": 0.1637,
        "2022-23": 0.1683, "2023-24": 0.1673, "2024-25": 0.1702, "2025-26": 0.1693}
TOLERANCE = 0.01
CACHE = os.environ.get("BCS_ESPN_CACHE") or os.path.expanduser("~/Basketball-Savant/espn-cache")


def shares(path, old_rule):
    """Transition share of each team in one game file: trans FGA / FGA."""
    import gamefile as GF
    if old_rule:
        GF.TRANS_MISS_SEC, GF.MISS_TO_REBOUND_MAX = GF.TRANS_STEAL_SEC, -1.0     # 7 s from the rebound itself
    g = json.load(gzip.open(path, "rt"))
    try:
        x = GF.game(g)
    except Exception:
        return []
    return [t["trans"][0] / t["box"]["fga"] for t in x["team"].values() if t["box"].get("fga")]


def season(s, workers=2):
    d = os.path.join(CACHE, s)
    idx = json.load(open(os.path.join(d, "index.json")))
    files = [os.path.join(d, "games", f"{g}.json.gz") for g, v in idx.items() if v[1] == 2 and os.path.exists(os.path.join(d, "games", f"{g}.json.gz"))]
    out = {}
    for old in (False, True):
        xs = []
        with cf.ProcessPoolExecutor(workers) as ex:
            for r in ex.map(shares, files, [old] * len(files), chunksize=25):
                xs += r
        out["old" if old else "new"] = sum(xs) / len(xs) if xs else None
    return len(files), out


def main(seasons):
    from ext_pbp import TRANSITION_MISS_SECONDS
    bad = 0
    print(f"window: {TRANSITION_MISS_SECONDS:g} s from the miss (7 s from a steal); live = Dec 8 2026")
    print("| season | games | live | old rule, recounted | new rule | new − live |")
    print("|---|---|---|---|---|---|")
    for s in seasons:
        n, r = season(s)
        gap = r["new"] - LIVE[s]
        bad += abs(gap) > TOLERANCE
        print(f"| {s} | {n} | {LIVE[s]:.4f} | {r['old']:.4f} | {r['new']:.4f} | {gap:+.4f}{'  OFF' if abs(gap) > TOLERANCE else ''} |", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or sorted(LIVE)))
