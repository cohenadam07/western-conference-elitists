"""lineups.py — lineups, pairs and With/Without per team-season. Spec §7H.

    build(league, lbl) -> {team: doc}; writes OUT/lineups/<league>/<season>/<TEAM>.json
    python3 pipeline/intl/lineups.py euroleague 2026-27 [more labels]
    python3 pipeline/intl/lineups.py fit-k euroleague 2026-27 [...]     measure k (below)

THE STINTS are rapm.stints(): the clean games' possessions keyed on the ten on the floor at each
possession's opening event (rapm.py says why stints.json.gz's own 5-on-5 rows can't be used: they drop
the free-throw possessions, 21% of possessions scoring 149 per 100, and every lineup's offense and
defense would read ~8 points low). Every possession counts, garbage time included, as NBA Savant's
Lineups tab and the NBA's own lineup numbers do: a lineup's line is what happened while it played.

THE NUMBERS are NBA Savant's, by its own code. pipeline/basketball/coaching/units.py (`Acc`) is the
accumulator behind NBA Coaching Savant's lineups, and it carries the NBA Savant Lineups tab's two
adjustments (pipeline/basketball/teams_engine.py, module docstring and `fit_k`):
  luck    opponents' 3P% and FT% set to the competition-season's averages (`adj`)
  sample  the luck-adjusted net pulled toward the team's own luck-adjusted net by k possessions
          (`est`): est = (poss × adj + k × team adj) / (poss + k)
k is measured the NBA way (teams_engine.fit_k: split-season covariance of a unit's net, centred on its
team, between the two halves of a season by date; k = noise per possession / true spread). NBA values
(~/Basketball-Savant/out/lineup_k.json, 2022-23 to 2024-25): 843 possessions for fives, 1,221 for
pairs. 3- and 4-man units have no NBA measurement: they get the straight line between (1,095, 969).
  Measured here (`fit-k`, Dec 2 2026, 2026-27 EuroLeague, units with 25+ possessions in both halves):
    pairs   837 units, true spread² 19.1 ± 12.6 -> k 1,361
    threes  690 units, 47.5 ± 22.8 -> k 594
    fours   113 units, 109 ± 83 -> k 262
    fives   3 units: nothing to measure
  Unusable: the true spread is within two standard errors of zero, so k swings with any choice
  (pairs: 891 at a 50-possession floor, 6,909 with EuroCup added). The noise side agrees with the
  NBA's (158-169 per 100 at one possession, NBA 166-170). NBA Savant's k stays until a full season or
  two exist; rerun fit-k and fill K_MEASURED when the spread's SE is under a third of it.

With/Without. Each player's on/off and the pair matrix come from units.build itself, fed by a thin
adapter (`_as_units`: our stints in its row layout, one "coach" per team-season, RAPM as its impact).
Pairs get the four cells (both on, only A, only B, neither) with the same Acc. withwithout.py is not
used: it is ESPN-only end to end (it parses ESPN game files with espn_tables.parse_game, reads the
ESPN cache by season and writes public/bcs/ww), and its sums are done in the browser
(public/savant-ww.js) over every unit and game — here the files are precomputed and small instead.

Sizes (Dec 2 2026, uncompressed): EuroLeague 2026-27 17-22 KB a team (398 KB for 20), EuroCup 1-11 KB
(226 KB for 32). Lists: possession floors FLOOR, at most CAP per size, by possessions.

Output per team-season, ids are EuroLeague person codes, numbers per 100 possessions:
  {"schema", "league", "season", "team", "games", "k", "lg", "cols", "team_line",
   "lineups": {"5": [row], "4": [...], "3": [...], "2": [...]},       row = cols
   "onoff": [[eid, on_poss, on_net, on_adj, off_poss, off_net, off_adj, diff]],
   "ww_cols", "ww": [[a, b, both..., a_only..., b_only..., neither...]] (poss, net, adj each),
   "matrix": [[a, b, minutes together, est, adj, poss]], "men": [...], "stagger": {...}}
"""
import json
import os
import sys
import time
from collections import defaultdict
from itertools import combinations

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(HERE, "..", "basketball", "coaching"))

from intl import aggregate as A  # noqa: E402
from intl import rapm as RP  # noqa: E402
from intl import season as SZ  # noqa: E402
import units as U  # noqa: E402

OUT_DIR = os.path.join(SZ.OUT, "lineups")
SCHEMA = 1
FLOOR = {5: 20, 4: 30, 3: 40, 2: 50}      # own possessions to be listed
CAP = {5: 40, 4: 40, 3: 40, 2: 60}        # most listed per size, by possessions
WW_MIN = 100                               # possessions on the floor to enter the pair With/Without
K_NBA = U.load_k()                         # {"5": 843, "2": 1221}
K_MEASURED = {}                            # {"2": k, ...} from fit-k once usable (docstring)
COLS = ["ids", "poss", "oposs", "min", "gp", "ortg", "drtg", "net", "adj", "est"]
WW_COLS = ["a", "b", "both_poss", "both_net", "both_adj", "a_poss", "a_net", "a_adj",
           "b_poss", "b_net", "b_adj", "none_poss", "none_net", "none_adj"]


def k_for(n):
    """k possessions for an n-man unit: measured if usable, else NBA Savant's (3 and 4 between its 2 and 5)."""
    if str(n) in K_MEASURED:
        return float(K_MEASURED[str(n)])
    k2, k5 = float(K_NBA.get("2", 1221)), float(K_NBA.get("5", 843))
    return k2 + (k5 - k2) * (n - 2) / 3.0


def _sides(s, home):
    keys = ("poss", "pts", "fg3m", "fg3a", "ftm", "fta", "fga", "fgm", "oreb", "dreb", "tov")
    h = {k: s["h"][k] for k in keys}
    a = {k: s["a"][k] for k in keys}
    return (h, a) if home else (a, h)


def league_avgs(league, lbl):
    team = A.load(league, lbl, "team") or []
    m3 = sum(t["fg3m"] for t in team)
    a3 = sum(t["fg3a"] for t in team)
    mf = sum(t["ftm"] for t in team)
    af = sum(t["fta"] for t in team)
    return {"fg3": m3 / a3 if a3 else 0.35, "ft": mf / af if af else 0.75}


def _team_stints(st):
    by = defaultdict(list)
    for s in st:
        by[s["home"]].append((s, True))
        by[s["away"]].append((s, False))
    return by


def _accumulate(items, sizes=(2, 3, 4, 5), split=None):
    """{n: {ids: Acc}}, on {eid: Acc}, total Acc for one team's stints. split(date) -> bool filters."""
    units = {n: defaultdict(U.Acc) for n in sizes}
    on = defaultdict(U.Acc)
    total = U.Acc()
    for s, home in items:
        if split is not None and not split(s["date"]):
            continue
        mine = s["h5"] if home else s["a5"]
        own, opp = _sides(s, home)
        key = tuple(sorted(mine))
        for n in sizes:
            for c in combinations(key, n):
                units[n][c].add(s["sec"], own, opp, s["gid"])
        for p in key:
            on[p].add(s["sec"], own, opp, s["gid"])
        total.add(s["sec"], own, opp, s["gid"])
    return units, on, total


def _row(ids, acc, lg, team_adj, k):
    r = acc.rates(lg["fg3"], lg["ft"], team_adj, k)
    if not r:
        return None
    return [list(ids), int(acc.poss), int(acc.oposs), r["min"], r["gp"], r["ortg"], r["drtg"], r["net"], r["adj"], r["est"]]


def _cell(acc, lg):
    r = acc.rates(lg["fg3"], lg["ft"], 0.0, 0.0) if acc.poss > 0 and acc.oposs > 0 else None
    return [int(acc.poss), r["net"] if r else None, r["adj"] if r else None]


def _pair_ww(items, men, lg):
    """Four cells per pair of `men`: both on, only a, only b, neither."""
    cells = {pair: [U.Acc() for _ in range(4)] for pair in combinations(men, 2)}
    for s, home in items:
        mine = set(s["h5"] if home else s["a5"])
        own, opp = _sides(s, home)
        for (a, b), acc in cells.items():
            i = 0 if (a in mine and b in mine) else 1 if a in mine else 2 if b in mine else 3
            acc[i].add(s["sec"], own, opp, s["gid"])
    return [[a, b] + sum((_cell(x, lg) for x in acc), []) for (a, b), acc in cells.items()]


def _as_units(team, items):
    """Our stints in units.build's game layout: one game per gid, its stint rows
    [per, start, end, h5, a5, poss_h, poss_a, pts_h, pts_a, margin, h fg3m, h fg3a, h ftm, h fta,
     a fg3m, a fg3a, a ftm, a fta, h fga, h fgm, a fga, a fgm, h oreb, a oreb, h dreb, a dreb, h tov, a tov].
    units.build skips a stint of zero seconds; a possession at a frozen clock (free throws) has none, so
    every stint gets a millisecond."""
    games = {}
    for s, home in items:
        g = games.setdefault(s["gid"], {"gid": s["gid"], "stype": 2,
                                        "team": {s["home"]: {"home": True}, s["away"]: {"home": False}}, "stints": []})
        h, a = s["h"], s["a"]
        g["stints"].append([0, s["sec"] + 0.001, 0.0, list(s["h5"]), list(s["a5"]), h["poss"], a["poss"], h["pts"], a["pts"],
                            h["pts"] - a["pts"], h["fg3m"], h["fg3a"], h["ftm"], h["fta"], a["fg3m"], a["fg3a"], a["ftm"], a["fta"],
                            h["fga"], h["fgm"], a["fga"], a["fgm"], h["oreb"], a["oreb"], h["dreb"], a["dreb"], h["tov"], a["tov"]])
    return list(games.values())


def team_doc(league, lbl, team, items, lg, impact=None):
    units, on, total = _accumulate(items)
    tr = total.rates(lg["fg3"], lg["ft"], 0.0, 0.0)
    team_adj = tr["adj"] if tr else 0.0
    doc = {"schema": SCHEMA, "league": league, "season": lbl, "team": team, "games": len(total.games),
           "k": {str(n): round(k_for(n)) for n in (2, 3, 4, 5)}, "lg": {k: round(v, 4) for k, v in lg.items()},
           "cols": COLS, "team_line": [int(total.poss), int(total.oposs), tr["min"], tr["gp"], tr["ortg"], tr["drtg"], tr["net"], tr["adj"]] if tr else None,
           "lineups": {}}
    for n in (5, 4, 3, 2):
        rows = [r for ids, acc in units[n].items() if acc.poss >= FLOOR[n] for r in [_row(ids, acc, lg, team_adj, k_for(n))] if r]
        rows.sort(key=lambda r: (-r[1], r[0]))
        doc["lineups"][str(n)] = rows[:CAP[n]]
    # units.build: each player's on/off (luck-adjusted), the pair matrix, the stagger of the top three
    built = U.build(lbl, _as_units(team, items), lambda g, t: "all" if t == team else None, impact or {}, lg)
    u = built.get((team, "all")) or {}
    doc["onoff"] = sorted(([p, v["on"]["poss"], v["on"]["net"], v["on"]["adj"], v["off"]["poss"] if v["off"] else 0,
                            v["off"]["net"] if v["off"] else None, v["off"]["adj"] if v["off"] else None, v["diff"]]
                           for p, v in (u.get("onoff") or {}).items()), key=lambda r: -r[1])
    doc["matrix"] = u.get("matrix") or []
    doc["men"] = u.get("men") or []
    doc["stagger"] = u.get("stagger") or {}
    men = [p for p, acc in sorted(on.items(), key=lambda kv: -kv[1].poss) if acc.poss >= WW_MIN]
    doc["ww_cols"] = WW_COLS
    doc["ww"] = _pair_ww(items, men, lg)
    return doc


def build(league, lbl, log=print):
    t0 = time.time()
    st, info = RP.stints(league, lbl)
    if not st:
        log(f"lineups {league} {lbl}: no clean stints")
        return {}
    lg = league_avgs(league, lbl)
    rp = RP.load(league, lbl) or {}
    impact = {e: v["rapm"] for e, v in rp.items() if v.get("rapm") is not None}
    d = os.path.join(OUT_DIR, league, lbl)
    os.makedirs(d, exist_ok=True)
    out, sizes = {}, {}
    for team, items in sorted(_team_stints(st).items()):
        doc = team_doc(league, lbl, team, items, lg, impact)
        raw = json.dumps(doc, separators=(",", ":"))
        with open(os.path.join(d, f"{team}.json"), "w") as fh:
            fh.write(raw)
        out[team] = doc
        sizes[team] = len(raw)
    log(f"lineups {league} {lbl}: {len(out)} teams, {info}; files {min(sizes.values()) / 1e3:.1f}-{max(sizes.values()) / 1e3:.1f} KB "
        f"({sum(sizes.values()) / 1e3:.0f} KB), k {[round(k_for(n)) for n in (2, 3, 4, 5)]} ({time.time() - t0:.0f}s)")
    return out


def fit_k(pairs, min_poss=25, log=print):
    """teams_engine.fit_k's method on our stints: halves of each league-season by date, units with
    min_poss+ possessions in both, nets centred on the team's possession-weighted net in each half."""
    res = {}
    for n in (2, 3, 4, 5):
        xa, xb, ia, ib = [], [], [], []
        for league, lbl in pairs:
            st, _ = RP.stints(league, lbl)
            dates = sorted({s["date"] for s in st})
            if len(dates) < 4:
                continue
            cut = dates[len(dates) // 2]
            for team, items in _team_stints(st).items():
                halves = []
                for f in (lambda d: d < cut, lambda d: d >= cut):
                    u, _, tot = _accumulate(items, sizes=(n,), split=f)
                    halves.append(u[n])
                A_, B_ = halves

                def ctr(H):
                    nets = [(100 * a.pts / a.poss - 100 * a.opts / a.oposs, a.poss) for a in H.values() if a.poss > 0 and a.oposs > 0]
                    return np.average([x for x, _ in nets], weights=[w for _, w in nets]) if nets else 0.0
                ca, cb = ctr(A_), ctr(B_)
                for key in set(A_) & set(B_):
                    a, b = A_[key], B_[key]
                    if a.poss < min_poss or b.poss < min_poss or a.oposs <= 0 or b.oposs <= 0:
                        continue
                    xa.append(100 * a.pts / a.poss - 100 * a.opts / a.oposs - ca)
                    xb.append(100 * b.pts / b.poss - 100 * b.opts / b.oposs - cb)
                    ia.append(1 / a.poss)
                    ib.append(1 / b.poss)
        xa, xb, ia, ib = map(np.array, (xa, xb, ia, ib))
        if len(xa) < 30:
            res[str(n)] = {"units": int(len(xa)), "k": None}
            continue
        tau2 = float(np.mean(xa * xb))
        noise = float((np.mean(xa * xa) + np.mean(xb * xb) - 2 * tau2) / (np.mean(ia) + np.mean(ib)))
        # bootstrap the units for the spread of tau2 (is the true spread distinguishable from zero?)
        rng = np.random.default_rng(5)
        bt = [float(np.mean((xa * xb)[rng.integers(0, len(xa), len(xa))])) for _ in range(500)]
        res[str(n)] = {"units": int(len(xa)), "tau_sd": round(float(np.sqrt(max(tau2, 0))), 2),
                       "tau2": round(tau2, 1), "tau2_se": round(float(np.std(bt)), 1),
                       "noise_sd": round(float(np.sqrt(max(noise, 0))), 0),
                       "k": round(noise / tau2) if tau2 > 0 else None}
        log(f"{n}-man: {res[str(n)]}")
    return res


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "fit-k":
        print(json.dumps(fit_k([(a[1], x) for x in a[2:]])))
    elif a:
        for x in a[1:]:
            build(a[0], x)
    else:
        print(__doc__)
