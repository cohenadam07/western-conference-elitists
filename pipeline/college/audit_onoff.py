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
  no game's box minutes, both sides, say another number of overtimes than its row (overtime_check, B228).
  gate only: the published s/<season>.json carries the on/off, luck-adjusted on/off and on-court
  possessions these tables give (build.onoff_table), to the published rounding.
  gate only: the published usage, rebound and block denominators follow each man's own possessions in
  the possession log, not his team's garbage time (floor_shares, B225), and his unassisted makes are the
  shot log's over the possessions of the same games (unassisted, B226).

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
# B225, measured Dec 22 2026 on the published 2025-26 and 2026-27 logs (men with 150+ possessions on the floor
# outside garbage time): the slope of FLOOR_SLOPE's fit is -0.94 to -0.99 with the team's garbage share on every
# man and -0.01 to 0.09 with his own; men more than 12% from the floor count, 0.8-3.0% before and 0.00-0.05% after.
FLOOR_MIN, FLOOR_MEN, FLOOR_SLOPE, FLOOR_FAR, FLOOR_SHARE = 150, 200, 0.5, 0.12, 0.005
FLOOR_FAR_ON = ("usg", "blk_pct")     # the two measured from public files, which do not split rebounds: the slope holds all four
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


def check_possession_log(season, G, facts, need=False):
    """B58 (Dec 2026), the possession log of every game in it (pbp_ok or lineup_ok), from each game's own
    checks (rebuild.py). Two rules and two ceilings:
      log_gap    no point the play-by-play scored may be left off it, past technical free throws taken
                 without the ball: none, in every game, whatever the feed (each possession opens only after
                 the last one is closed and logged, so only a code fault leaves one out)
      tech_over  those technical free throws never more than 2 a technical at their clock: none, in every
                 game (a personal foul's trip read as a technical's: 3 games with the Dec 2026 fix undone)
      mid_trip   possessions opened by a trip's later shot or by an and-one stay rare: ESPN sometimes logs a
                 trip's shots apart (a double foul's two trips interleaved, a live-ball sequence logged between
                 the shots), and on 2026-27's 2,393 logged games 91 carry one (3.8%), against 854 (35.7%) with the
                 clock-tick fixes undone; the ceiling, the larger of 20 games and 10%, sits between the two. A
                 season whose feed names no shot ("free throw 1 of 2", 2026-27 on) counts only the shots it can.
      other      possessions that open with no ending logged for the last one ("other"): 0.9% of 2026-27's,
                 against 11.4% when a made last free throw stops closing its possession; ceiling 3%."""
    cols = ("log_gap", "mid_trip", "tech_out", "tech_over", "poss_logged", "other_starts")
    if any(c not in G.columns for c in cols):
        facts["possession_log"] = "not in these tables"
        return [f"{season}: the tables predate the possession-log check (games.pkl has no {', '.join(c for c in cols if c not in G.columns)}): rerun season.py"] if need else []
    L = G[G.pbp_ok.astype(bool) | G.lineup_ok.astype(bool)]
    gap = L[L.log_gap.fillna(0) != 0]
    over = L[L.tech_over.fillna(0) != 0]
    mid = int((L.mid_trip.fillna(0) > 0).sum())
    n, other = int(L.poss_logged.fillna(0).sum()), int(L.other_starts.fillna(0).sum())
    facts.update(log_games=len(L), log_gap_games=len(gap), tech_over_games=len(over), mid_trip_games=mid,
                 tech_out_pts=int(L.tech_out.fillna(0).sum()), other_share=round(other / n, 4) if n else None)
    probs = []
    if len(gap):
        probs.append(f"{season}: {len(gap)} games' possession logs leave out {int(gap.log_gap.sum())} points the play-by-play scored "
                     f"(first {gap.gid.astype(str).iloc[0]}): a possession dropped or never logged")
    if len(over):
        probs.append(f"{season}: {len(over)} games log more than 2 technical free throws a technical on no possession "
                     f"(first {over.gid.astype(str).iloc[0]}): a personal foul's trip read as a technical's")
    if mid > max(20, 0.10 * len(L)):
        probs.append(f"{season}: {mid} of {len(L)} games have a possession opened by a free-throw trip's later shot or an and-one "
                     f"(ceiling {max(20, int(0.10 * len(L)))}): trips are being split")
    if n and other > 0.03 * n:
        probs.append(f"{season}: {other} of {n} possessions ({100 * other / n:.1f}%) open with no ending logged for the last one "
                     f"(ceiling 3%): possessions are not being closed")
    return probs


def check_tables(season, need_log=False):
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
    probs += check_possession_log(season, G, facts, need_log)
    ot = overtime_check(G, PG)
    facts["overtimes_off"] = len(ot)
    if ot:
        txt = f"{season}: {len(ot)} game(s) whose overtimes the box minutes contradict: " + ", ".join(f"{g} has {a}, the minutes say {b}" for g, a, b in ot[:5]) + " (B228)"
        if need_log:
            probs.append(txt)
        else:                                            # tables built before the fix keep theirs until season.py runs again
            print(f"::warning::{txt}")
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


def overtime_check(G, PG):
    """[(gid, overtimes on file, overtimes both sides' box minutes give)] where they disagree (B228). Reads the
    written rows only. A complete log that has an overtime may keep fewer than the minutes give
    (rebuild.overtimes: Harvard-Columbia 2020 lists 300 minutes for two overtimes)."""
    g = G[(G.non_d1 == 0)]
    m = PG[PG.gid.isin(set(g.gid))].groupby(["gid", "team"])["min"].sum()
    sides = defaultdict(list)
    for (gid, _), v in m.items():
        sides[gid].append(float(v))
    out = []
    for r in g.itertuples():
        v = sides.get(r.gid, [])
        fit = {k for k in range(8) if len(v) == 2 and all(abs(x - 200 - 25 * k) <= 3 for x in v)}
        if fit and int(r.ot) not in fit and not (bool(r.pbp_ok) and 0 < int(r.ot) < min(fit)):
            out.append((str(r.gid), int(r.ot), min(fit)))
    return out


def floor_shares(season, d, PL, doc):
    """B225: the published denominators (usage's team plays, both rebound %s' chances, block %'s tries) against
    each man's own possessions. d: aggregate.frame's D1 rows; PL: the possession log. -> (problems, facts).

    What a man's denominator should be is his possessions outside garbage time times the team's chances per
    possession, his possessions counted here from the log's fives and its garbage flag. In games without
    lineups there is no such count and the minutes are the estimate. The two differ by a few percent for
    everyone (minutes are not possessions). What they must not do is differ by who played in garbage time:
    fit log(published / floor) on log(his own share outside garbage time / his team's). Right is a slope near 0;
    the team's share taken off every man is a slope near -1, whoever computes it."""
    P = PL[PL.pbp_ok.astype(bool)]
    n, ng, own, all_ = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
    for gid, team, five, dfive, g in zip(P.gid.astype(str), P.team.astype(str), P.five, P.dfive, P.g):
        n[(gid, team)] += 1
        ng[(gid, team)] += not g
        for side, men in (("o", five), ("d", dfive)):
            for e in men if men is not None and len(men) == 5 else ():
                all_[(gid, str(e), side)] += 1
                own[(gid, str(e), side)] += not g
    want = defaultdict(lambda: [0.0] * 6)       # usg, orb, drb, blk, own possessions, all his x the team's share
    for r in d.itertuples():
        gid, t, o, e = str(r.gid), str(r.team), str(r.tm_opp), str(r.eid)
        plays = r.tm_b_fga + 0.475 * r.tm_b_fta + r.tm_b_tov
        orb, drb, two = r.tm_b_oreb + r.op_b_dreb, r.tm_b_dreb + r.op_b_oreb, r.op_b_fga - r.op_b_fg3a
        w = want[e]
        if r.pbp_ok and r.lineup_ok and n[(gid, t)] and n[(gid, o)] and all_[(gid, e, "o")] and all_[(gid, e, "d")]:
            a, b = own[(gid, e, "o")] / n[(gid, t)], own[(gid, e, "d")] / n[(gid, o)]
            w[4] += own[(gid, e, "o")]
            w[5] += all_[(gid, e, "o")] * ng[(gid, t)] / n[(gid, t)]
        else:
            a = b = r.seat * (ng[(gid, t)] / n[(gid, t)] if r.pbp_ok and n[(gid, t)] else 1.0)
        for i, x in enumerate((a * plays, a * orb, b * drb, b * two)):
            w[i] += x
    V, S, ids = doc["values"], doc["samples"], [str(x[0]) for x in doc["players"]]
    probs, facts = [], {}
    pub = {"usg": [100 * u / x if u and x else None for u, x in zip(S.get("n_u") or [], V["usg"]["r"])],
           "orb_pct": S.get("n_orbd") or [], "drb_pct": S.get("n_drbd") or [], "blk_pct": S.get("n_blkd") or []}
    for i, (k, arr) in enumerate(pub.items()):
        x, y, who = [], [], []
        for e, v in zip(ids, arr):
            w = want.get(e)
            if v and w and w[4] >= FLOOR_MIN and w[5] > 0 and w[i] > 0:
                x.append(np.log(w[4] / w[5]))
                y.append(np.log(v / w[i]))
                who.append(e)
        if len(x) < FLOOR_MEN or np.std(x) < 0.005:
            facts[f"floor_{k}"] = f"{len(x)} men, too few to judge"
            continue
        x, y = np.array(x), np.array(y)
        slope, far = float(np.polyfit(x, y, 1)[0]), np.abs(y) > FLOOR_FAR
        facts[f"floor_{k}"] = dict(men=len(x), slope=round(slope, 3), far=int(far.sum()), median=round(float(np.median(y)), 4))
        j = int(np.argmax(np.abs(y)))
        if abs(slope) > FLOOR_SLOPE:
            probs.append(f"{season}: {k} takes garbage time off by the team's share, not each man's own possessions (slope {slope:.2f}, "
                         f"right is 0; {who[j]} is {100 * (np.exp(y[j]) - 1):+.0f}% from his count on the floor) (B225)")
        if k in FLOOR_FAR_ON and far.mean() > FLOOR_SHARE:
            probs.append(f"{season}: {k}: {int(far.sum())} of {len(x)} men's denominators are over 12% from their count on the floor (B225)")
    return probs, facts


def unassisted(season, d, shots, doc, pg=None):
    """B226: published unassisted makes x the play-by-play games' possessions = the shot log's makes with no
    teammate credited, both sides of the toggle. pg: every row of the season, for the passer's team (a man listed at
    0 minutes is not in d, and his assist still counts). -> (problems, facts)."""
    pb, lo = d.pbp_ok.values.astype(bool), d.lineup_ok.values.astype(bool)
    keep = np.where(d.tm_poss.values > 0, 1 - d.tm_poss_g.values / np.maximum(d.tm_poss.values, 1.0), 1.0)
    e = d.eid.astype(str).values
    est = (d.seat * d.tm_est).values
    on = {"": np.where(lo, d.pos_o.values, est * keep), "_g": np.where(lo, d.pos_o.values + d.pos_og.values, est)}
    poss = {k: pd.Series(np.where(pb, v, 0.0)).groupby(e).sum() for k, v in on.items()}
    mine = {(str(g), str(m)) for g, m in zip(d.gid, d.eid)}
    of = d if pg is None else pg
    team = {(str(g), str(m)): str(t) for g, m, t in zip(of.gid, of.eid, of.team)}
    good = {str(g) for g in d.gid[d.pbp_ok.astype(bool)]}
    made = {"": defaultdict(int), "_g": defaultdict(int)}
    if len(shots):
        for g, m, t, a, gb in zip(shots.gid.astype(str), shots.eid.astype(str), shots.team.astype(str), shots.ast, shots.g):
            if g not in good or (g, m) not in mine:
                continue
            if a is not None and a == a and team.get((g, str(a))) == t:
                continue
            made["_g"][m] += 1
            made[""][m] += not gb
    V, S, ids = doc["values"], doc["samples"], [str(x[0]) for x in doc["players"]]
    probs, n, off = [], 0, 0
    for sfx, side in (("", "r"), ("_g", "rg")):
        arr, smp = (V.get("uast70") or {}).get(side) or [None] * len(ids), S.get("poss_pbp" + sfx)
        if smp is None:
            probs.append(f"{season}: no poss_pbp{sfx} sample, the possessions unassisted makes are counted over (B226)")
            continue
        for m, v, s in zip(ids, arr, smp):
            p = float(poss[sfx].get(m, 0.0))
            n += 1
            bad = (v is None) != (p <= 0) or abs((s or 0) - p) > 0.51
            if not bad and v is not None:
                bad = abs(v * p - made[sfx][m]) > 0.5e-4 * p + 1e-6      # the published rate is to 4 decimals
            if bad:
                off += 1
                if off <= 3:
                    probs.append(f"{season}: {m} has {made[sfx][m]} unassisted makes in {p:.0f} possessions of the play-by-play games; published {v} on {s} (B226)")
    if off > 3:
        probs.append(f"{season}: {off} unassisted-make rates or samples differ from the shot log")
    return probs, {"unassisted": n, "unassisted_differ": off}


def check_shares(season, fr, doc):
    """floor_shares and unassisted on this season's own tables."""
    d = os.path.join(SZ.OUT, season)
    miss = _need(d, ("poss.pkl", "shots.pkl", "pg.pkl"))
    if miss:
        return [f"{season}: no {', '.join(miss)} in {d}, so nothing shows the garbage-time shares are right"], {}
    d1 = fr[fr.non_d1 == 0]
    p, f = floor_shares(season, d1, pd.read_pickle(os.path.join(d, "poss.pkl")), doc)
    S = pd.read_pickle(os.path.join(d, "shots.pkl"))
    q, g = unassisted(season, d1, S[S.made.eq(1)] if len(S) else S, doc, pd.read_pickle(os.path.join(d, "pg.pkl")))
    return p + q, {**f, **g}


def check_published(season, public):
    """The published season file against build.onoff_table on these tables."""
    import aggregate as A
    import build as B
    p = os.path.join(public, "cbb", "s", f"{season}.json.gz")
    if not os.path.exists(p):
        return [f"{season}: no published {p}"], {}
    def _bad_constant(c):
        raise ValueError(f"{c} is not JSON")
    try:
        with gzip.open(p, "rt") as fh:
            # reviewer's plant 9: Python writes NaN and Infinity as bare tokens a browser's JSON.parse refuses,
            # so one of them anywhere makes the whole season unreadable on the page
            doc = json.load(fh, parse_constant=_bad_constant)
    except ValueError as e:
        return [f"{season}: {p} is not valid JSON ({e})"], {}
    if season in C.BOX_TIER:                            # box scores only: no garbage time, lineups or shot log
        return [], {"published": "court not shown this season"}
    fr = A.frame(season)
    shares, share_facts = check_shares(season, fr, doc)
    if not B.tracked(season)["court"]:
        return shares, {"published": "court not shown this season", **share_facts}
    oo, _, _ = B.onoff_table(season, fr)
    oog, _, _ = B.onoff_table(season, fr, gt=True)      # B114: garbage time in, the toggle's other side
    ids = [x[0] for x in doc["players"]]
    none = [None] * len(ids)
    V, S = doc["values"], doc["samples"]
    probs = list(shares)
    # B102/B113/B114: the columns the toggles and the small-sample mark read must all be there. A missing
    # one makes the page fall back to the other side's numbers without a word, which is the bug.
    for k in ("onoff", "onoff_luck", "shotmk"):
        if not (V.get(k) or {}).get("rg"):
            probs.append(f"{season}: {k} has no garbage-time-in column (rg)")
    for k in ("off_poss", "oo_n", "on_poss_g", "off_poss_g", "oo_n_g", "poss_g", "n_fga_g", "n_fg3a_g", "n_fg2a_g", "n_fta_g", "n_tsa_g", "n_loc_g"):
        if k not in S:
            probs.append(f"{season}: no {k} sample")
    # reviewer's plant 11: every value is a number or null, never a string or a boolean
    typed = 0
    for grp, tab in (("values", {f"{k}.{side}": a for k, sv in V.items() for side, a in sv.items()}), ("samples", S)):
        for k, arr in tab.items():
            if not isinstance(arr, list) or len(arr) != len(ids):
                probs.append(f"{season}: {grp} {k} is not one entry per player")
                continue
            bad = [x for x in arr if x is not None and (isinstance(x, bool) or not isinstance(x, (int, float)))]
            if bad:
                typed += len(bad)
                if typed <= len(bad):
                    probs.append(f"{season}: {grp} {k} holds {len(bad)} entries that are not numbers (first: {bad[0]!r})")
    pub = {("onoff", 0): V["onoff"]["r"], ("onoff_luck", 0): V["onoff_luck"]["r"], ("on_poss", 0): S.get("on_poss") or none,
           ("off_poss", 0): S.get("off_poss") or none, ("oo_n", 0): S.get("oo_n") or none,
           ("onoff", 1): V["onoff"].get("rg") or none, ("onoff_luck", 1): V["onoff_luck"].get("rg") or none,
           ("on_poss", 1): S.get("on_poss_g") or none, ("off_poss", 1): S.get("off_poss_g") or none, ("oo_n", 1): S.get("oo_n_g") or none}
    n, off = 0, 0
    for i, e in enumerate(ids):
        for (k, g), arr in pub.items():
            dec = 1 if k.startswith("onoff") else 0
            src = oog if g else oo
            want = B.rnd(src[k].get(e, np.nan), dec) if len(src) else None
            have = arr[i]
            k = k + ("_g" if g else "")
            n += 1
            if (want is None) != (have is None) or (want is not None and not abs(float(want) - float(have)) <= 0.5 * 10 ** -dec + 1e-9):
                off += 1
                if off <= 5:
                    probs.append(f"{season}: published {k} for {e} is {have}, these tables give {want}")
    if off > 5:
        probs.append(f"{season}: {off} published values differ from these tables")
    # B102/B106 (reviewer's plant 8b): the samples, garbage time in and out, against the box score. The
    # box score holds every attempt, so garbage time in must equal it; out is the box less the garbage part,
    # which is known only where the play-by-play passed (elsewhere the whole box line stays in). Possessions:
    # on the floor in clean-lineup games, his seat's share of the team's estimate elsewhere.
    d = fr[fr.non_d1 == 0]
    pb, lo = d.pbp_ok.values.astype(bool), d.lineup_ok.values.astype(bool)
    est_g = (d.seat * d.tm_est).values
    gfrac = np.where(d.tm_poss.values > 0, d.tm_poss_g.values / np.maximum(d.tm_poss.values, 1.0), 0.0)
    est = est_g * (1 - np.where(pb, gfrac, 0.0))        # no lineups: his seat less the team's garbage share
    on_out = np.where(pb, d.pos_o.values, d.pos_o.values + d.pos_og.values)    # garbage time leaves only games with a passing log
    d = d.assign(**{"x" + k: np.maximum(d["b_" + k].values - np.where(pb, d["g_" + k].values, 0.0), 0.0) for k in ("fga", "fg3a", "fta")},
                 xpo=np.where(lo, on_out, est), xpog=np.where(lo, d.pos_o.values + d.pos_og.values, est_g))
    box = d.groupby(d.eid.astype(str).values).agg(fga=("b_fga", "sum"), fg3a=("b_fg3a", "sum"), fta=("b_fta", "sum"),
                                                  ofga=("xfga", "sum"), ofg3a=("xfg3a", "sum"), ofta=("xfta", "sum"),
                                                  po=("xpo", "sum"), pog=("xpog", "sum"))
    want_s = {"n_fga_g": box.fga, "n_fg3a_g": box.fg3a, "n_fta_g": box.fta, "n_fg2a_g": box.fga - box.fg3a,
              "n_fga": box.ofga, "n_fg3a": box.ofg3a, "n_fta": box.ofta, "poss": box.po, "poss_g": box.pog}
    # reviewer's plant 10: every other sample, both sides, recounted from the game rows (aggregate.sumby, the
    # build's own totals) with the formulas build.py publishes them by
    for sfx, gt in (("", False), ("_g", True)):
        tot = A.sumby(d, gt=gt, by=d.eid.astype(str).values)
        tb = A.rates(tot)
        for k in ("n_u", "n_rim", "n_pnt", "n_mid", "n_c3", "n_ab3", "n_fg"):
            want_s[k + sfx] = tb[k]
        want_s["dposs" + sfx] = tot.dposs
        want_s["n_tsa" + sfx] = 2 * (tot.fga + 0.475 * tot.fta)
        want_s["n_fg2a" + sfx] = tot.fga - tot.fg3a
        want_s["n_astd" + sfx] = tot.Tfgm - tot.fgm
        want_s["n_orbd" + sfx] = tot.Toreb + tot.Odreb
        want_s["n_drbd" + sfx] = tot.Tdreb + tot.Ooreb
        want_s["n_blkd" + sfx] = tot.Ofga - tot.Ofg3a
    sn, soff = 0, 0
    for k, w in want_s.items():
        arr = S.get(k) or none
        for i, e in enumerate(ids):
            if str(e) not in w.index:
                continue
            sn += 1
            have, want = arr[i], float(w[str(e)])
            if not np.isfinite(want):
                bad = have is not None
            else:
                bad = not isinstance(have, (int, float)) or isinstance(have, bool) or not abs(float(have) - round(want)) <= 0.5
            if bad:
                soff += 1
                if soff <= 5:
                    probs.append(f"{season}: published {k} for {e} is {have}, the box score gives {round(want)}")
    if soff > 5:
        probs.append(f"{season}: {soff} published samples differ from the box score")
    # B114 (reviewer's plant 8): shot-making, both sides, recounted here from the per-shot table
    sm_n, sm_off = 0, 0
    try:
        import xfg as X
        ok_model = os.path.exists(X.MODEL)
    except Exception:  # noqa: BLE001
        ok_model = False
    if ok_model and V.get("shotmk"):
        _, XS = X.apply(season)
        if len(XS) and "g" in XS:
            XS = XS.assign(e=XS.eid.astype(str), w=1 + 0.5 * XS.three.values)
            XS = XS.assign(xe=XS.xp * XS.w, ae=XS.made * XS.w)
            for side, sub, nk in (("r", XS[XS.g.fillna(0).eq(0)], "n_loc"), ("rg", XS, "n_loc_g")):
                agg = sub.groupby("e").agg(xe=("xe", "mean"), ae=("ae", "mean"), n=("xe", "size"))
                arr, narr = V["shotmk"].get(side) or none, S.get(nk) or none
                for i, e in enumerate(ids):
                    sm_n += 1
                    want = B.rnd(100 * (agg.ae[str(e)] - agg.xe[str(e)]), 1) if str(e) in agg.index else None
                    wn = int(agg.n[str(e)]) if str(e) in agg.index else None
                    bad = (want is None) != (arr[i] is None) or (want is not None and not abs(float(want) - float(arr[i])) <= 0.05 + 1e-9)
                    bad = bad or (wn is None) != (narr[i] is None) or (wn is not None and int(narr[i]) != wn)
                    if bad:
                        sm_off += 1
                        if sm_off <= 5:
                            probs.append(f"{season}: published shotmk.{side} for {e} is {arr[i]} on {narr[i]} shots, the shot table gives {want} on {wn}")
        if sm_off > 5:
            probs.append(f"{season}: {sm_off} published shot-making values differ from the shot table")
    return probs, {**share_facts, "published_values": n, "published_differ": off, "published_samples": sn, "samples_differ": soff,
                   "published_shotmk": sm_n, "shotmk_differ": sm_off}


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
        p, f = check_tables(s, need_log=a.mode == "gate" and s == C.CURRENT)   # past seasons keep their tables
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
