"""
audit_onoff.py — the on/off credit audit (Dec 2 2026), and the publish gate in front of it.

rebuild.py credits each possession, its points and every count inside it to one ten: the men on the
floor at its opening event, or at the foul for a possession that opens with free throws. Until Dec 2
a possession went to everyone on the floor at ANY event of it while its points went to the five on
the floor when they were scored, so a substitution inside a possession (mostly at the line) gave the
possession to two men and the points to one. On/off was biased upward for nearly every player
(players with 150+ possessions, recount against the page: median error 1.9 per 100 in 2024-25, 3.1
in 2025-26, 4.4 in 2026-27). Nothing checked it. This does, from the written tables, with sums of its
own (the tables checks call none of the code that wrote them; the games mode holds a rebuild to
rebuild.conservation, and the gate's published-file check compares against build.onoff_table, so
it catches a stale file, not a bug in onoff_table):

  every lineup game, each D1 side (pg.pkl, tg.pkl):
      players' offensive possessions (pos_o + pos_og)       = 5 x the team's possessions
      players' defensive possessions (pos_d + pos_dg)       = 5 x the opponent's
      players' on-court points for (t_pts + tg_pts)         = 5 x the team's play-by-play points
      players' on-court points against (o_pts + og_pts)    = 5 x the opponent's
  stints.json.gz holds exactly the lineup games, five a side wherever a possession is counted, and
  gives every player the same four numbers as his row, in garbage time and out of it (on/off reads
  only the latter, so a count filed on the wrong side would move it and leave every total alone).
  poss.pkl, the possession log, puts each possession and its points on the same ten as the player
  rows (possession_split). The sums above hold for a rebuild that gives a possession to the ten at
  its opening and its points to the ten on the floor when scored; this does not (the review of Dec 3:
  that variant passed the sums in 40 of 40 games and fails this in 39).
  the credit check alone took at most MAX_DEMOTED of the season's lineup games out (season.py lists
  them in gates.json onoff_audit): a few games with a lost substitution are expected; more means
  something upstream broke.
  gate only: the published s/<season>.json carries the on/off, luck-adjusted on/off and on-court
  possessions these tables give (build.onoff_table), to the published rounding.

    python3 audit_onoff.py                     every season with lineup tables here (npm run check:audit-cbb-onoff)
    python3 audit_onoff.py tables S...         those seasons
    python3 audit_onoff.py gate [S...] [--public DIR]
                                               the season in progress (or those seasons), tables and published
                                               file: cloud_run.sh publish, and full_build.sh for every season
    python3 audit_onoff.py games S [--n N] [--rebuild PATH]
                                               rebuild N raw games of S with that rebuild.py (default this
                                               one) and hold each to the rule: an old rebuild.py fails here

Exit 0 pass, 1 fail. The last line is the verdict, one line, for the Control Room.

The Mac's path is gated too (Dec 3 2026): full_build.sh stops when the tables fail after season.py or the
gate fails after the last build, and `cloud_cbb.py bundle` / `coaching/cloud_cbcs.py bundle` run this
check first and write nothing (exit 3) when it fails, so a rebuild that breaks the rule has no bundle to
push to cbb-bundles or cbcs-bundles.
"""
import argparse
import gzip
import importlib.util
import json
import os
import random
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402
import rebuild as R  # noqa: E402
import season as SZ  # noqa: E402

TOL = 1e-6
# Full rebuild of Dec 3 2026: the credit check alone took out 2 of 5,030 lineup games in 2024-25 (0.04%),
# 15 of 5,881 in 2025-26 (0.26%) and 0 of 1,615 in 2026-27 (through Dec 2), every one a possession that
# opened with four known men on one side. 2% is eight times the worst season: a broken feed, not bad luck.
MAX_DEMOTED = 0.02
PUBLIC = os.path.join(HERE, "..", "..", "public")
LINEUP_SEASONS = ["2024-25", "2025-26", "2026-27"]       # rapm.FIRST on: the seasons whose on/off is shown


def _need(d, names):
    return [n for n in names if not os.path.exists(os.path.join(d, n))]


def stint_lines(gid, home, away, rows, per):
    """One game's stint rows into per[(gid, eid)]: each man's offensive and defensive possessions and
    on-court points for and against, in non-garbage time and then in garbage time (8 numbers; on/off
    reads only the first four, so the split is held too, not just the total).
    -> the teams of the stints that count a possession without five men, one entry per stint side"""
    n_on = len(R.ON)
    short = []
    for s in rows:
        h5, a5, g = s[3], s[4], 4 if s[5] else 0
        hc, ac = s[6:6 + n_on], s[6 + n_on:6 + 2 * n_on]
        if hc[0] or ac[0]:
            short += [t for t, five in ((home, h5), (away, a5)) if len(five) != 5]
        for five, mine, theirs in ((h5, hc, ac), (a5, ac, hc)):
            for e in five:
                v = per[(gid, str(e))]
                v[g] += mine[0]
                v[g + 1] += theirs[0]
                v[g + 2] += mine[1]
                v[g + 3] += theirs[1]
    return short


def possession_split(poss, men, team_pts, opp):
    """Each possession's points on the ten it went to, from the possession log, against the player rows.
    The four sums and the stints cannot see a possession given to the ten at its opening and its points to
    the ten on the floor when they were scored (the bug minus its inflation): both stay 5 x the team's.
    The log can, since each of its rows holds a possession, its points and the ten it went to.

    poss:     [(gid, team, five, dfive, pts)], the offense's points in its own possession
    men:      {(gid, eid): (team, poss_o, poss_d, pts_for, pts_against)}, every D1 man's row
    team_pts: {(gid, team): play-by-play points};  opp: {(gid, team): opponent}

    Possessions match exactly. Points can exceed the log's by a team's free throws on a technical taken
    while the other team had the ball (credited to that possession's ten, but not the offense's points):
    at most that many, never fewer. 1-2% of games have any (Dec 3 2026: 62, 67 and 23 lineup games).
    -> {gid: the first problem}"""
    log = defaultdict(lambda: [0.0, 0.0, 0.0, 0.0])
    side = {}
    own = defaultdict(float)
    for gid, team, five, dfive, pts in poss:
        own[(gid, team)] += pts
        for a in five:
            v = log[(gid, str(a))]
            side[(gid, str(a))] = team
            v[0] += 1
            v[2] += pts
        for a in dfive:
            v = log[(gid, str(a))]
            side[(gid, str(a))] = opp.get((gid, team))
            v[1] += 1
            v[3] += pts
    checked = {(g, t) for (g, _), (t, *_) in men.items()}           # the D1 sides
    bad = {}
    for key in set(men) | {k for k in log if (k[0], side[k]) in checked}:
        gid, eid = key
        if key not in men:
            bad.setdefault(gid, f"game {gid}: the possession log puts {eid} on the floor, and he has no row")
            continue
        team, *row = men[key]
        lg = log.get(key, [0.0] * 4)
        if abs(row[0] - lg[0]) > TOL or abs(row[1] - lg[1]) > TOL:
            bad.setdefault(gid, f"game {gid}, player {eid}: possessions {row[0]:g}/{row[1]:g}, the log's {lg[0]:g}/{lg[1]:g}")
            continue
        for i, side, name in ((2, team, "points for"), (3, opp.get((gid, team)), "points against")):
            room = team_pts.get((gid, side), np.nan) - own.get((gid, side), 0.0)
            gap = row[i] - lg[i]
            if not (-TOL <= gap <= room + TOL):
                bad.setdefault(gid, f"game {gid}, player {eid}: on-court {name} {row[i]:g}, the log gives his tens {lg[i]:g}"
                                    f" (room for technicals {room:g})")
                break
    return bad


def check_tables(season):
    """-> (problems, facts) for one season's rebuilt tables."""
    d = os.path.join(SZ.OUT, season)
    miss = _need(d, ("games.pkl", "pg.pkl", "tg.pkl", "stints.json.gz"))
    if miss:
        return [f"{season}: no {', '.join(miss)} in {d}"], {}
    # season.py's own intermediate tables, written on this machine or earlier in the same cloud run;
    # nothing downloaded is ever unpickled (season.py)
    G = pd.read_pickle(os.path.join(d, "games.pkl"))
    PG = pd.read_pickle(os.path.join(d, "pg.pkl"))
    TG = pd.read_pickle(os.path.join(d, "tg.pkl"))
    with gzip.open(os.path.join(d, "stints.json.gz"), "rt") as fh:
        stints = json.load(fh)
    probs = []
    if "audit_ok" not in G.columns:          # the sums below still run, so old tables fail on the numbers too
        probs.append(f"{season}: the tables predate the credit check (games.pkl has no audit_ok): rerun season.py")
    lo = set(G.loc[G.lineup_ok.astype(bool), "gid"].astype(str))
    facts = dict(season=season, lineup_games=len(lo))
    if not lo:
        return probs, facts

    # 1. the four sums, each D1 side of each lineup game
    nd = {str(g): set(filter(None, str(x or "").split(","))) for g, x in zip(G.gid, G.nd)}
    P = PG[PG.gid.astype(str).isin(lo)].copy()
    for c in ("pos_o", "pos_og", "pos_d", "pos_dg", "t_pts", "tg_pts", "o_pts", "og_pts"):
        P[c] = P[c].fillna(0.0) if c in P else 0.0
    P["po"], P["pd"] = P.pos_o + P.pos_og, P.pos_d + P.pos_dg
    P["pf"], P["pa"] = P.t_pts + P.tg_pts, P.o_pts + P.og_pts
    got = P.groupby([P.gid.astype(str), "team"])[["po", "pd", "pf", "pa"]].sum()
    T = TG[TG.gid.astype(str).isin(lo)].copy()
    T["gid"] = T.gid.astype(str)
    opp = T.set_index(["gid", "team"])["p_pts"]
    sides = 0
    bad_games = set()
    for r in T.itertuples():
        if r.team in nd.get(r.gid, ()):
            continue
        sides += 1
        g = got.loc[(r.gid, r.team)] if (r.gid, r.team) in got.index else pd.Series({"po": 0.0, "pd": 0.0, "pf": 0.0, "pa": 0.0})
        want = {"po": 5 * r.poss, "pd": 5 * r.opp_poss, "pf": 5 * r.p_pts, "pa": 5 * float(opp.get((r.gid, r.opp), np.nan))}
        for k, name in (("po", "offensive possessions"), ("pd", "defensive possessions"), ("pf", "points for"), ("pa", "points against")):
            if not abs(float(g[k]) - want[k]) <= TOL:
                bad_games.add(r.gid)
                if len(probs) < 20:
                    probs.append(f"{season} game {r.gid}, team {r.team}: players' {name} {float(g[k]):g}, 5 x the team's {want[k]:g}")
    facts.update(sides=sides, sum_failures=len(bad_games))
    if len(bad_games) > 20:
        probs.append(f"{season}: {len(bad_games)} of {len(lo)} lineup games fail the four sums")

    # 1b. each possession's points on the ten it went to (the possession log)
    if not os.path.exists(os.path.join(d, "poss.pkl")):
        probs.append(f"{season}: no poss.pkl in {d}, so nothing shows the points went to the possession's ten")
    else:
        PL = pd.read_pickle(os.path.join(d, "poss.pkl"))
        PL = PL[PL.gid.astype(str).isin(lo)]
        poss = zip(PL.gid.astype(str), PL.team.astype(str), PL.five, PL.dfive, PL.pts.astype(float))
        D1 = P[[t not in nd.get(g, ()) for g, t in zip(P.gid.astype(str), P.team.astype(str))]]
        men = {(str(g), str(e)): (str(t), a, b, c, d_) for g, e, t, a, b, c, d_ in zip(D1.gid, D1.eid, D1.team, D1.po, D1.pd, D1.pf, D1.pa)}
        tp = {(g, str(t)): float(x) for g, t, x in zip(T.gid, T.team, T.p_pts)}
        op = {(g, str(t)): str(o) for g, t, o in zip(T.gid, T.team, T.opp)}
        split = possession_split(poss, men, tp, op)
        facts.update(split_failures=len(split))
        for gid in list(split)[:5]:
            probs.append(f"{season} {split[gid]}")
        if len(split) > 5:
            probs.append(f"{season}: {len(split)} of {len(lo)} lineup games credit points to a different ten than the possession")

    # 2. the stints: the same games, five a side where a possession counts, and the same numbers per man
    sg = {str(x[0]) for x in stints}
    if sg != lo:
        probs.append(f"{season}: stints.json.gz has {len(sg)} games, the lineup games are {len(lo)} ({len(sg - lo)} extra, {len(lo - sg)} missing)")
    per = defaultdict(lambda: [0.0] * 8)
    short = 0
    for gid, home, away, rows in stints:
        gid = str(gid)
        short += sum(t not in nd.get(gid, ()) for t in stint_lines(gid, home, away, rows, per))
    if short:
        probs.append(f"{season}: {short} stints count a possession without five men on a D1 side")
    rowv = {(str(g), str(e)): v for g, e, *v in zip(P.gid, P.eid, P.pos_o, P.pos_d, P.t_pts, P.o_pts, P.pos_og, P.pos_dg, P.tg_pts, P.og_pts)}
    mism = 0
    for k in set(per) | {k for k, v in rowv.items() if any(v)}:
        a = per.get(k, [0.0] * 8)
        b = rowv.get(k, [0.0] * 8)
        if max(abs(x - y) for x, y in zip(a, b)) > TOL:
            mism += 1
            if mism <= 3:
                probs.append(f"{season} game {k[0]}, player {k[1]}: stints give {[round(x, 3) for x in a]}, his row {[round(float(x), 3) for x in b]}")
    if mism > 3:
        probs.append(f"{season}: {mism} player-games where the stints and the player rows disagree")
    facts.update(stint_player_games=len(per), stint_mismatches=mism)

    # 3. how many games the credit check alone took out
    only = int(G.audit_only.fillna(False).astype(bool).sum()) if "audit_only" in G else 0
    share = only / max(1, only + len(lo))
    facts.update(demoted=only, demoted_share=round(share, 4))
    if share > MAX_DEMOTED:
        probs.append(f"{season}: the credit check took {only} games out of the lineup tables ({100 * share:.1f}%, the limit is {100 * MAX_DEMOTED:.0f}%)")
    return probs, facts


def check_published(season, public):
    """The published season file against build.onoff_table on these tables."""
    import aggregate as A
    import build as B
    p = os.path.join(public, "cbb", "s", f"{season}.json.gz")
    if not os.path.exists(p):
        return [f"{season}: no published {p}"], {}
    with gzip.open(p, "rt") as fh:
        doc = json.load(fh)
    if not B.tracked(season)["court"]:
        return [], {"published": "court not shown this season"}
    oo, _, _ = B.onoff_table(season, A.frame(season))
    ids = [x[0] for x in doc["players"]]
    pub = {"onoff": doc["values"]["onoff"]["r"], "onoff_luck": doc["values"]["onoff_luck"]["r"], "on_poss": doc["samples"].get("on_poss") or [None] * len(ids)}
    probs, n, off = [], 0, 0
    for i, e in enumerate(ids):
        for k, dec in (("onoff", 1), ("onoff_luck", 1), ("on_poss", 0)):
            want = B.rnd(oo[k].get(e, np.nan), dec) if len(oo) else None
            have = pub[k][i]
            n += 1
            if (want is None) != (have is None) or (want is not None and abs(float(want) - float(have)) > 0.5 * 10 ** -dec + 1e-9):
                off += 1
                if off <= 5:
                    probs.append(f"{season}: published {k} for {e} is {have}, these tables give {want}")
    if off > 5:
        probs.append(f"{season}: {off} published values differ from these tables")
    return probs, {"published_values": n, "published_differ": off}


def check_games(season, n, rebuild_path=None, seed=1):
    """Rebuild n raw games of a season with the given rebuild.py; hold each lineup game to the rule
    (rebuild.conservation from THIS directory, whatever module did the rebuilding), the possession log
    (possession_split) and the stints in and out of garbage time (stint_lines)."""
    import espn_cbb as E
    import join as J
    import normalize as N
    M = R
    if rebuild_path:
        spec = importlib.util.spec_from_file_location("rebuild_under_test", rebuild_path)
        M = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(M)
    seen = json.load(open(os.path.join(E.ROOT, season, "days.json")))
    fin = [e for e in E.finals(seen) if os.path.exists(E.raw_path(season, e["id"]))]
    random.Random(seed).shuffle(fin)
    tried = ok = 0
    probs = []
    for e in fin:
        if tried >= n:
            break
        g = N.load_game(season, e)
        J.apply(g)
        r = M.rebuild_game(g)
        if r["gate"].get("lineups", "none") == "none":
            continue
        tried += 1
        d1 = [t for t in (g["home"], g["away"]) if t not in g["non_d1"]]
        a = R.conservation(r["rows"], r["team"], r["stints"], d1)
        gid = str(g["gid"])
        men = {(gid, str(x["eid"])): (str(x["team"]), x["poss"][0] + x["poss"][2], x["poss"][1] + x["poss"][3],
                                       x["t"]["pts"] + x["tg"]["pts"], x["o"]["pts"] + x["og"]["pts"])
               for x in r["rows"] if x["team"] in d1 and x["t"] is not None}
        split = possession_split([(gid, str(x[0]), x[10], x[11], float(x[6])) for x in r["poss"]], men,
                                 {(gid, str(t["team"])): float(t["pbp"]["pts"]) for t in r["team"]},
                                 {(gid, str(t["team"])): str(t["opp"]) for t in r["team"]})
        per = defaultdict(lambda: [0.0] * 8)
        stint_lines(gid, g["home"], g["away"], r["stints"], per)
        apart = None
        for x in r["rows"]:
            if x["team"] in d1 and x["t"] is not None:
                mine = [x["poss"][0], x["poss"][1], x["t"]["pts"], x["o"]["pts"], x["poss"][2], x["poss"][3], x["tg"]["pts"], x["og"]["pts"]]
                st = per.get((gid, str(x["eid"])), [0.0] * 8)
                if max(abs(p - q) for p, q in zip(mine, st)) > TOL:
                    apart = f"player {x['eid']}: stints give {st} in and out of garbage time, his row {mine}"
                    break
        why = a["why"] or split.get(gid) or apart
        ok += why is None
        if why is not None and len(probs) < 5:
            probs.append(f"{season} game {g['gid']}: {why}")
    facts = dict(season=season, rebuild=rebuild_path or "this rebuild.py", lineup_games=tried, passed=ok)
    # a few games with a lost substitution are expected (the same allowance as the season gate)
    if tried == 0:
        probs.insert(0, f"{season}: no raw lineup games to rebuild")
    elif (tried - ok) / tried > MAX_DEMOTED:
        probs.insert(0, f"{season}: {tried - ok} of {tried} rebuilt lineup games break the credit rule")
    else:
        probs = []
    return probs, facts


def verdict(probs, what):
    if probs:
        print(f"AUDIT FAIL ({what}): {probs[0]}" + (f" (+{len(probs) - 1} more)" if len(probs) > 1 else ""))
        return 1
    print(f"AUDIT PASS ({what})")
    return 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("mode", nargs="?", default="check", choices=("check", "tables", "gate", "games"))
    ap.add_argument("seasons", nargs="*")
    ap.add_argument("--public", default=PUBLIC)
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--rebuild", default=None)
    a = ap.parse_args(argv)
    probs = []
    if a.mode == "games":
        for s in a.seasons or [C.CURRENT]:
            p, f = check_games(s, a.n, a.rebuild)
            print(json.dumps(f))
            probs += p
        for x in probs:
            print("  " + x)
        return verdict(probs, "games")
    if a.mode == "gate":
        seasons = a.seasons or [C.CURRENT]
    elif a.mode == "tables":
        seasons = a.seasons or LINEUP_SEASONS
    else:
        seasons = [s for s in LINEUP_SEASONS if os.path.isdir(os.path.join(SZ.OUT, s))]
        if not seasons:
            print(f"no rebuilt tables under {SZ.OUT} (set COLLEGE_HOME)")
            return verdict([f"no rebuilt tables under {SZ.OUT}"], "check")
    for s in seasons:
        p, f = check_tables(s)
        if a.mode == "gate" and not p:
            q, g = check_published(s, a.public)
            p += q
            f.update(g)
        print(json.dumps(f))
        for x in p:
            print("  " + x)
        probs += p
    return verdict(probs, f"{a.mode} {' '.join(seasons)}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
