"""
nba_assisted.py — nba.shots.assisted for finished seasons (B51, Dec 2026).

The NBA's shot chart does not say whether a made shot was assisted; its play-by-play does, and so does
ESPN's, which the pipeline keeps for every season from 2002-03 (~/Basketball-Savant/espn-cache, or
$ESPN_CACHE). Each made NBA shot is matched to ESPN's record of it by date, team, period and second
(see flags()); a made shot then takes ESPN's word: an assist from a teammate on the play is 1, none is 0.
Missed shots are null (no assist to have), and so are made shots with no one-to-one match.

Flags start in 2003-04. ESPN's 2002-03 play-by-play is missing about half of January 2003's made shots
and a third of February's, so only 79.8% of that season's made shots match, and the flags undercount the
box score's assists by 20%. From 2003-04 on, 98.4% and more match (independent review, Dec 8 2026).
"""
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
BASK = os.path.join(HERE, "..", "basketball")
FIRST = "2003-04"          # see above: 2002-03 matches 79.8%
MIN_MATCH = 0.98          # a season from FIRST that matches fewer of its made shots stops the build
CACHE = os.environ.get("ESPN_CACHE") or os.path.expanduser("~/Basketball-Savant/espn-cache")


def espn_shots(season, log=print):
    """Every regular-season and playoff ESPN shot of a season: date, team, shooter (NBA id or -1), period,
    clock, made, assisted (made shots)."""
    if BASK not in sys.path:
        sys.path.insert(0, BASK)
    import espn_tables as T
    ids = {str(k): int(v) for k, v in json.load(open(os.path.join(BASK, "seed", "espn_ids.json"))).items()}
    d = os.path.join(CACHE, season)
    idx = json.load(open(os.path.join(d, "index.json")))
    rows, bad = [], 0
    for g in idx:
        f = os.path.join(d, "games", f"{g}.json.gz")
        if not os.path.exists(f):
            continue
        gm = json.load(gzip.open(f, "rt"))
        try:
            pg = T.parse_game(gm)
        except Exception:
            bad += 1
            continue
        for sh in pg["shots"]:
            rows.append((gm["date"], sh["team"], ids.get(str(sh["eid"]), -1), sh["period"], sh["clock"], int(sh["made"]),
                         (sh["assisted"] is not None) if sh["made"] else None))
    if bad:
        log(f"  assisted {season}: {bad} ESPN game(s) would not parse, their shots stay null")
    return pd.DataFrame(rows, columns=["date", "team", "player_id", "period", "clock", "made", "ast"])


def _aliases(nb, es):
    """ESPN's code -> the NBA's for teams the two spell differently that season (NJ / NJN, NOP / NOH ...):
    each ESPN-only code takes the NBA-only code it shares the most game dates with."""
    a, b = set(nb.team.dropna()), set(es.team.dropna())
    nd = {t: set(nb.date[nb.team == t]) for t in a - b}
    out = {}
    for t in b - a:
        ed = set(es.date[es.team == t])
        best = max(nd, key=lambda n: len(nd[n] & ed), default=None)
        if best is not None and nd[best] & ed:
            out[t] = best
    return out


def flags(season, shots, es=None, log=print, min_match=MIN_MATCH):
    """`shots`: nba.shots rows (date, team, period, seconds_left, made). Returns a list, one per row: 1 / 0
    for a matched made shot, None otherwise. Seasons before FIRST: all None.

    Only made shots are matched, and by team rather than shooter, because the saved ESPN-to-NBA ids cover
    recent players only. A team can make two field goals within a few seconds (a putback, a tip-in after a
    goaltend: 25 pairs within 3 seconds in 2025-26, one in the same second), so a (date, team, period,
    second) key is not always one shot; pass 1 therefore takes only keys unique on both sides, and pass 2
    the nearest ESPN made shot within 3 seconds that no other shot claims. Over 2025-26, 99.98% of made
    shots match and the flags come within 0.05% of the box score's assists.

    A season from FIRST on with no ESPN copy, or matching under MIN_MATCH of its made shots, raises: the
    build stops rather than publish a season with its flags missing or partial (review, Dec 8 2026)."""
    if season < FIRST:
        return [None] * len(shots)
    if es is None and not os.path.isdir(os.path.join(CACHE, season)):
        raise RuntimeError(f"assisted {season}: no ESPN play-by-play at {CACHE}/{season} (set ESPN_CACHE); not built")
    es = espn_shots(season, log) if es is None else es
    es = es[es.made == 1].copy()
    es["date"] = es.date.astype(str)
    nb = pd.DataFrame({"date": shots.date.astype(str).values, "team": shots.team.values,
                       "period": pd.to_numeric(shots.period).astype("int64").values,
                       "sec": pd.to_numeric(shots.seconds_left).astype("int64").values,
                       "made": pd.to_numeric(shots.made).astype("int64").values, "_i": np.arange(len(shots))})
    alias = _aliases(nb, es)
    es["team"] = es.team.map(lambda t: alias.get(t, t))
    es["sec"] = np.floor(es.clock).astype("int64")
    es["_j"] = np.arange(len(es))
    nm = nb[nb.made == 1]
    k = ["date", "team", "period", "sec"]
    m1 = nm.drop_duplicates(k, keep=False).merge(es.drop_duplicates(k, keep=False)[k + ["_j"]], on=k)
    ln = nm[~nm._i.isin(m1._i)].sort_values("sec")
    le = es[~es._j.isin(m1._j)].sort_values("sec")
    m2 = pd.merge_asof(ln, le[k + ["_j"]], on="sec", by=["date", "team", "period"],
                       direction="nearest", tolerance=3).dropna(subset=["_j"])
    m2 = m2.drop_duplicates("_j", keep=False).astype({"_j": "int64"})
    pairs = pd.concat([m1[["_i", "_j"]], m2[["_i", "_j"]]])
    ast = dict(zip(pairs._i, es.ast.values[pairs._j.values]))
    out = [None] * len(nb)
    for i, v in ast.items():
        if v is not None:
            out[i] = 1 if v else 0
    hit = sum(v is not None for v in out)
    log(f"  assisted {season}: {hit:,} of {len(nm):,} made shots matched to ESPN's play-by-play"
        + (f" (team codes {alias})" if alias else ""))
    if len(nm) and hit < min_match * len(nm):
        raise RuntimeError(f"assisted {season}: only {hit / len(nm):.1%} of made shots matched (needs {min_match:.0%}); not built")
    return out
