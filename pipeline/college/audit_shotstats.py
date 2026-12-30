"""
audit_shotstats.py — the 1.7.0 shot and assist counts, checked by a second calculation, and the gate.

1.7.0 put seven play-by-play counts on the card that rebuild.py had always kept on each player row
but the page never showed: dunks, putbacks, transition points and FG%, assists at the rim, assists on
threes, and points created by assists. rebuild.py counts them as it walks a game (box() into each
player's row); it also writes every shot, one row each, to shots.pkl. This holds the first to the
second with sums of its own, calling none of the code that wrote either:

  tables  every player-game (pg.pkl against shots.pkl, garbage time in and out):
              dunk_m      made shots whose family is dunk
              pb_m        made shots flagged putback (within 4 s of a team offensive rebound)
              tr_a, tr_m, tr_pts   shots flagged transition, made, and their points
              ast_rim     made rim shots he assisted, for his own team
              ast_three   made threes he assisted, for his own team
          must match exactly. Range checks on the season's D1 totals, and every player's assists at
          the rim plus on threes can't exceed his play-by-play assists.
  cases   the hand-checked player-games in tools/savant-cbb/shotstats-cases.json, counted by reading
          ESPN's play text, against pg.pkl.
  gate    tables, then the published s/<season>.json: each per-70 value times its published sample
          gives back the count from shots.pkl (D1 games with play-by-play, garbage time out), and
          transition FG% is the shots' own. The on-court four factors (on minus off, both ends) are
          recomputed from stints.json.gz alone and must match the published file to rounding.
  published   the hand-counted lines that live only in the published files: games against the AP Top 25,
          one passer's assists by scorer, listed height and weight. Part of the gate; on its own it
          needs no rebuilt tables.

    python3 audit_shotstats.py                 tables and cases for every season here with play-by-play
    python3 audit_shotstats.py tables S...     those seasons
    python3 audit_shotstats.py gate [S...] [--public DIR]
                                               the season in progress (or those seasons): cloud_run.sh
    python3 audit_shotstats.py published [S...]   the saved cases against public/ alone
"""
import argparse
import collections
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import config as C  # noqa: E402
import season as SZ  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PUBLIC = os.path.join(ROOT, "public")
CASES = os.path.join(ROOT, "tools", "savant-cbb", "shotstats-cases.json")
PBP_SEASONS = [s for s in C.SEASONS if s >= C.FIRST_PBP]
KEYS = ("dunk_m", "pb_m", "tr_a", "tr_m", "tr_pts", "ast_rim", "ast_three")
# D1 totals per team-game with play-by-play, garbage time out: a broken flag lands far outside these
RANGES = {"dunk_m": (0.8, 8.0), "pb_m": (1.0, 8.0), "tr_a": (4.0, 25.0), "ast_rim": (2.0, 10.0), "ast_three": (2.0, 9.0)}
TR_FG = (45.0, 70.0)
# Games where ESPN's play-by-play names a man its box score doesn't, so his shots are on no player row
# (found Dec 17 2026 by this audit; the same shots are already missing from those men's points and FG).
# Listed by name so any new one fails; fixing them is a rebuild.py id-mapping change, not 1.7.0's.
KNOWN_ID_GAPS = {
    "401602350": "2023-24: play-by-play ids differ from the box for 19 of 20 shooters",
    "401575427": "one man in the play-by-play, not in the box", "401589475": "one man in the play-by-play, not in the box",
    "401726392": "one man in the play-by-play, not in the box", "401811102": "one man in the play-by-play, not in the box",
    "401819860": "one man in the play-by-play, not in the box", "401823555": "one man in the play-by-play, not in the box",
    "401919780": "2026-27, Nov 2: ESPN id 4075245 (team 2330) takes 2 shots in the play-by-play and has no box row all season",
}
# A man the plays name and the box doesn't is ESPN's gap: he has no row, so no published number is wrong. A few
# in a season warn; more is a broken feed or a broken join and stops the publish (as sanity.py's EMPTY_BOX_MAX).
UNBOXED_MAX = 3


# B530: baskets by man, the plays against ESPN's box score. In every season since 2022-23 no man with 20 or more is
# outside these; when a deleted man's shots went to the passer, 2022-23 had 32 men under and 24 over.
CREDIT = dict(min_fgm=20, low=0.70, high=1.15, most=3)


def credit(P, ok):
    """[(eid, baskets in the box, in the plays)] for men far apart, over the games whose plays are used (`ok`, pbp_ok: a
    game ESPN lists twice, 401925079, is already left out). Three such men can be ESPN's own slip and are named in a
    warning; more is shots landing on the wrong man."""
    P = P[P.gid.astype(str).isin(ok)]
    P = P.assign(c=P.c_fgm.fillna(0) + P.g_fgm.fillna(0))
    t = P.groupby("eid")[["b_fgm", "c"]].sum()
    t = t[(t.b_fgm >= CREDIT["min_fgm"]) & ((t.c < CREDIT["low"] * t.b_fgm) | (t.c > CREDIT["high"] * t.b_fgm))]
    return [(str(e), int(b), int(n)) for e, b, n in t.itertuples()]


def verdict(probs, what):
    if probs:
        print(f"FAIL {what}: {len(probs)} problem(s)")
        for p in probs[:40]:
            print("  " + p)
        return 1
    print(f"OK {what}")
    return 0


def shot_counts(season):
    """Per (gid, eid, garbage): the seven counts, from shots.pkl alone."""
    d = os.path.join(SZ.OUT, season)
    S = pd.read_pickle(os.path.join(d, "shots.pkl"))
    P = pd.read_pickle(os.path.join(d, "pg.pkl"))[["gid", "eid", "team"]]
    # B530: a shot whose shooter ESPN deleted has no shooter, and its assist is still the passer's. Only the shooter's
    # own counts leave it out; dropping it before the assists were counted read as an assist too many on his row
    S = S.assign(named=S.eid.notna())
    S["gid"], S["eid"] = S.gid.astype(str), S.eid.astype(str)
    P = P.assign(gid=P.gid.astype(str), eid=P.eid.astype(str)).drop_duplicates(["gid", "eid"])
    made = S.made.astype(int).values
    S["dunk_m"] = ((S.fam == "dunk") & (made == 1)).astype(int)
    S["pb_m"] = (S.pb.astype(int) * made)
    S["tr_a"] = S.tr.astype(int)
    S["tr_m"] = S.tr_a * made
    S["tr_pts"] = S.tr_m * np.where(S.three.astype(int) == 1, 3, 2)
    # pg.pkl holds the D1 sides' men only; a non-D1 opponent's shots are in shots.pkl and on no row
    sides = set(zip(P.gid, P.team.astype(str)))
    S = S[[(g, str(t)) in sides for g, t in zip(S.gid, S.team)]]
    made = S.made.astype(int).values
    shooter = S[S.named].groupby(["gid", "eid", "g"])[["dunk_m", "pb_m", "tr_a", "tr_m", "tr_pts"]].sum()
    # assists: to the assister, and only for his own team (rebuild.py's rule; shots.pkl keeps any name)
    A = S[(made == 1) & S.ast.notna()].copy()
    A["ast"] = A.ast.astype(str)
    team = P.set_index(["gid", "eid"]).team
    A["ateam"] = [team.get((g, a)) for g, a in zip(A.gid, A.ast)]
    A = A[A.ateam.astype(str) == A.team.astype(str)]
    A["ast_rim"] = (A.zone == "rim").astype(int)
    A["ast_three"] = A.three.astype(int)
    A["ast_all"] = 1
    by_ast = A.groupby(["gid", "ast", "g"])[["ast_rim", "ast_three", "ast_all"]].sum()
    by_ast.index = by_ast.index.set_names(["gid", "eid", "g"])
    out = shooter.join(by_ast, how="outer").fillna(0)
    return out


def check_tables(season):
    probs, facts = [], {}
    d = os.path.join(SZ.OUT, season)
    if not os.path.exists(os.path.join(d, "shots.pkl")):
        return [f"{season}: no shots.pkl under {d}"], facts
    sc = shot_counts(season)
    P = pd.read_pickle(os.path.join(d, "pg.pkl"))
    P = P.assign(gid=P.gid.astype(str), eid=P.eid.astype(str)).set_index(["gid", "eid"])
    G = pd.read_pickle(os.path.join(d, "games.pkl"))
    d1 = set(G[G.non_d1 == 0].gid.astype(str))
    off, unboxed = 0, set()
    for k in KEYS:
        facts[f"known_id_gap_{k}"] = 0
    for g, pre in ((0, "c_"), (1, "g_")):
        s = sc.xs(g, level="g") if g in sc.index.get_level_values("g") else sc.iloc[0:0].droplevel("g")
        for k in KEYS:
            col = pre + k
            if col not in P:
                probs.append(f"{season}: pg.pkl has no {col}")
                continue
            have = P[col].fillna(0.0)
            want = s[k].reindex(have.index).fillna(0.0)
            extra = s[k][~s.index.isin(have.index)]
            # the card counts D1-vs-D1 games only: a man missing from the box of a game against a non-D1
            # team changes no published number (3 such player-games, all garbage time, 2023-24 and 2024-25)
            extra = extra[extra.index.get_level_values("gid").isin(d1)]
            known = extra.index.get_level_values("gid").isin(list(KNOWN_ID_GAPS))
            facts[f"known_id_gap_{k}"] += int(extra[known].sum())
            extra = extra[~known]
            bad = (have - want).abs() > 1e-9
            off += int(bad.sum())
            unboxed |= {(gid, eid) for (gid, eid), v in extra.items() if v}
            for (gid, eid), v in have[bad].head(3).items():
                probs.append(f"{season} game {gid}, player {eid}: {col} is {v:g} on his row, the shots give {want[(gid, eid)]:g}")
    if len(unboxed) > UNBOXED_MAX:
        off += len(unboxed)
        probs.append(f"{season}: {len(unboxed)} player-games have shots in the plays and no row (at most {UNBOXED_MAX}), e.g. {sorted(unboxed)[:3]}")
    elif unboxed:
        facts["unboxed_player_games"] = len(unboxed)
        print(f"::warning::{season}: shots in the plays by men with no box row: " + ", ".join(f"player {e} in game {g}" for g, e in sorted(unboxed)))
    facts["player_game_mismatches"] = off
    far = credit(P.reset_index(), set(G[G.pbp_ok.astype(bool)].gid.astype(str)))
    facts["men_far_from_box"] = len(far)
    if far:
        line = f"{season}: {len(far)} men whose baskets in the plays are far from the box score (id, box, plays), e.g. {far[:3]}"
        if len(far) > CREDIT["most"]:
            probs.append(line)
        else:
            print("::warning::" + line)
    # shot types and locations that cannot be: a three called a dunk, tip or layup is the play text's names
    # leaking into the type (a "Dunkley" made every shot a dunk until 1.7.0); a shot on the hoop is ESPN's
    # no-location placeholder, which rebuild.py clears
    S = pd.read_pickle(os.path.join(d, "shots.pkl"))
    rimthree = int(((S.three.astype(int) == 1) & S.fam.isin(["dunk", "tip", "layup"])).sum())
    hoop = int(((S.x == 25) & (S.y == 0)).sum())
    facts["threes_typed_rim"], facts["shots_on_hoop"] = rimthree, hoop
    if rimthree:
        probs.append(f"{season}: {rimthree} threes typed dunk, tip or layup")
    if hoop:
        probs.append(f"{season}: {hoop} shots still sit on the hoop (25, 0)")
    # assists at the rim and on threes are parts of his assists
    if "c_ast" in P:
        parts = P.c_ast.fillna(0) + P.g_ast.fillna(0) - (P.c_ast_rim.fillna(0) + P.g_ast_rim.fillna(0) + P.c_ast_three.fillna(0) + P.g_ast_three.fillna(0))
        if (parts < -1e-9).any():
            probs.append(f"{season}: {int((parts < -1e-9).sum())} player-games with more rim and three assists than assists")
    # ranges, D1 games with play-by-play, garbage time out, per team-game
    ok = set(G[(G.non_d1 == 0) & G.pbp_ok].gid.astype(str))
    s0 = sc.xs(0, level="g") if 0 in sc.index.get_level_values("g") else sc.iloc[0:0].droplevel("g")
    s0 = s0[s0.index.get_level_values("gid").isin(ok)]
    tg = 2 * max(1, len(ok))
    for k, (lo, hi) in RANGES.items():
        v = float(s0[k].sum()) / tg
        facts[f"{k}_per_team_game"] = round(v, 2)
        if not lo <= v <= hi:
            probs.append(f"{season}: {k} {v:.2f} per D1 team-game, outside {lo}-{hi}")
    trfg = 100 * float(s0.tr_m.sum()) / max(1.0, float(s0.tr_a.sum()))
    facts["transition_fg"] = round(trfg, 1)
    if not TR_FG[0] <= trfg <= TR_FG[1]:
        probs.append(f"{season}: D1 transition FG% {trfg:.1f}, outside {TR_FG}")
    return probs, facts


def check_cases(seasons):
    """The hand-checked games, read off ESPN's play text, against the rebuilt rows: shot and assist counts, the
    team's and opponents' counts with a man on the floor (on/off's four factors), opponents' rim tries with him
    off it (rim protection), and each shot's seconds into the shot clock (the late-clock stats)."""
    if not os.path.exists(CASES):
        return [f"no {CASES}"], {}
    doc = json.load(open(CASES))
    probs, n = [], collections.Counter()
    tables = {}

    def table(season, name):
        if (season, name) not in tables:
            t = pd.read_pickle(os.path.join(SZ.OUT, season, name + ".pkl"))
            tables[(season, name)] = t.assign(gid=t.gid.astype(str))
        return tables[(season, name)]

    def row(c, kind):
        P = table(c["season"], "pg")
        r = P[(P.gid == str(c["gid"])) & (P.eid.astype(str) == str(c["eid"]))]
        if len(r) != 1:
            probs.append(f"{kind} case {c['name']} {c['gid']}: {len(r)} rows")
            return None
        return r.iloc[0]

    def hold(kind, c, k, have, want):
        n[kind] += 1
        if have is None or abs(float(have) - want) > 1e-9:
            probs.append(f"{kind} case {c['name']} game {c['gid']}: {k} is {have}, counted by hand {want}")

    for c in (x for x in doc["cases"] if x["season"] in seasons):
        r = row(c, "shot")
        for k, want in (c["counts"].items() if r is not None else ()):
            hold("case_values", c, k, float(r.get("c_" + k, 0) or 0) + float(r.get("g_" + k, 0) or 0), want)
    for c in (x for x in doc["on_court"] if x["season"] in seasons):
        r = row(c, "on-court")
        for k, want in (c["counts"].items() if r is not None else ()):          # t_fga in and out of garbage time
            hold("court_values", c, k, float(r[k]) + float(r[k[0] + "g" + k[1:]]), want)
    for c in (x for x in doc["rim_off"] if x["season"] in seasons):
        S, Q = table(c["season"], "shots"), table(c["season"], "poss")
        Q = Q[(Q.gid == str(c["gid"])) & (Q.team.astype(str) == str(c["opp"]))]
        fga = tries = makes = 0
        for sh in S[(S.gid == str(c["gid"])) & (S.team.astype(str) == str(c["opp"]))].itertuples():
            held = [q for q in Q[Q.period == sh.period].itertuples() if q.start >= sh.clock and q.end <= sh.clock]
            if held and str(c["eid"]) not in [str(e) for e in [q for q in held if q.start == min(h.start for h in held)][-1].dfive]:
                fga, tries, makes = fga + 1, tries + (sh.zone == "rim"), makes + (sh.zone == "rim" and sh.made)
        for k, have in (("fga", fga), ("rim_a", tries), ("rim_m", makes)):
            hold("rim_values", c, k, have, c["off"][k])
    for c in (x for x in doc["shot_clock"] if x["season"] in seasons):
        S = table(c["season"], "shots")
        S = S[(S.gid == str(c["gid"])) & (S.period == c["period"])]
        for at, want in c["seconds"].items():
            m, sec = at.split(":")
            q = S[(S.clock - (60 * int(m) + float(sec))).abs() < 0.05]
            hold("clock_values", c, at, q.iloc[0].t_in if len(q) == 1 else None, want)
    return probs, dict(n)


PER70 = {"dunk70": "dunk_m", "pbm70": "pb_m", "trpts70": "tr_pts", "astrim70": "ast_rim", "ast3_70": "ast_three"}


def check_published(season, public):
    """The published season file against shots.pkl: values x samples give back the counts."""
    p = os.path.join(public, "cbb", "s", f"{season}.json.gz")
    if not os.path.exists(p):
        return [f"{season}: no published {p}"], {}
    with gzip.open(p, "rt") as fh:
        doc = json.load(fh)
    d = os.path.join(SZ.OUT, season)
    G = pd.read_pickle(os.path.join(d, "games.pkl"))
    ok = set(G[(G.non_d1 == 0) & G.pbp_ok].gid.astype(str))
    sc = shot_counts(season)
    s0 = sc.xs(0, level="g") if 0 in sc.index.get_level_values("g") else sc.iloc[0:0].droplevel("g")
    s0 = s0[s0.index.get_level_values("gid").isin(ok)]
    # the card leaves out a player-game whose box shows no minutes and no seconds (aggregate.frame), even when
    # the play-by-play has him: ESPN's 0:00 for a man who played. So does this.
    PG = pd.read_pickle(os.path.join(d, "pg.pkl"))
    played = {(g, e) for g, e, m, sc in zip(PG.gid.astype(str), PG.eid.astype(str), PG["min"], PG.sec) if (m or 0) > 0 or (sc or 0) > 0}
    s0 = s0[[(g, e) in played for g, e in s0.index]]
    tot = s0.groupby(level="eid").sum()
    ids = [str(x[0]) for x in doc["players"]]
    V, N = doc["values"], doc["samples"]
    probs, n, off = [], 0, 0

    def miss(msg):
        nonlocal off
        off += 1
        if off <= 6:
            probs.append(msg)

    for k, src in PER70.items():
        if k not in V:
            probs.append(f"{season}: published file has no {k}")
            continue
        vals, pp = V[k]["r"], N.get("poss_pbp") or [None] * len(ids)
        for i, e in enumerate(ids):
            v, pn = vals[i], pp[i]
            want = float(tot[src].get(e, 0.0)) if e in tot.index else 0.0
            if v is None or not pn:
                if want and pn:
                    miss(f"{season}: {k} for {e} is not published, the shots give {want:g}")
                continue
            n += 1
            if abs(v * pn - want) > 0.5 * abs(v) + 5e-5 * pn + 0.01:
                miss(f"{season}: published {k} for {e} is {v} on {pn} possessions = {v * pn:.2f}, the shots give {want:g}")
    if "astpts70" in V and "poss_pbp" in N:
        for i, e in enumerate(ids):
            v, pn = V["astpts70"]["r"][i], N["poss_pbp"][i]
            if v is None or not pn or e not in tot.index:
                continue
            want = 2 * float(tot.ast_all.get(e, 0)) + float(tot.ast_three.get(e, 0))
            n += 1
            if abs(v * pn - want) > 0.5 * abs(v) + 5e-5 * pn + 0.01:
                miss(f"{season}: published astpts70 for {e} is {v} on {pn} possessions, the shots give {want:g}")
    if "tr_fg" in V:
        for i, e in enumerate(ids):
            v = V["tr_fg"]["r"][i]
            a = float(tot.tr_a.get(e, 0)) if e in tot.index else 0.0
            if v is None:
                if a:
                    miss(f"{season}: tr_fg for {e} not published, the shots give {a:g} attempts")
                continue
            n += 1
            want = 100 * float(tot.tr_m.get(e, 0)) / a if a else None
            if want is None or abs(v - want) > 0.006:
                miss(f"{season}: published tr_fg for {e} is {v}, the shots give {want}")
    if off > 6:
        probs.append(f"{season}: {off} published values differ from the shots")
    return probs, {"published_values": n, "published_differ": off}


RIM_OFF_FLOOR = 100      # build.rim_protection: no value when opponents tried fewer rim shots than this with him off
OFF_FLOOR = 150          # build.court_factors: no value when he sat for fewer possessions than this
COURT = ("oc_efg", "oc_tov", "oc_orb", "oc_ftr", "oc_oefg", "oc_otov", "oc_drb", "oc_oftr")
from rebuild import ON  # noqa: E402  (the stint count columns, in order)


def _ff(c):
    """{efg, tov, orb, ftr} of one side from summed counts c (dict), with the other side's dreb as c['od']."""
    def q(a, b):
        return 100.0 * a / b if b > 0 else None
    return dict(efg=q(c["fgm"] + 0.5 * c["fg3m"], c["fga"]), tov=q(c["tov"], c["fga"] + 0.475 * c["fta"] + c["tov"]),
                orb=q(c["oreb"], c["oreb"] + c["od"]), ftr=q(c["fta"], c["fga"]))


def check_court_published(season, public):
    """The on-court four factors, from stints.json.gz alone (each stint's counts, side by side), against
    the published s/<season>.json. build.court_factors reads the player rows' t_ and o_ counts instead."""
    p = os.path.join(public, "cbb", "s", f"{season}.json.gz")
    st = os.path.join(SZ.OUT, season, "stints.json.gz")
    if not os.path.exists(p) or not os.path.exists(st):
        return [], {"court": "no stints or no published file"}
    with gzip.open(p, "rt") as fh:
        doc = json.load(fh)
    if "oc_efg" not in doc["values"]:
        return [f"{season}: published file has no on-court factors"], {}
    if season < C.BY_KEY["oc_efg"].start and all(v is None for v in doc["values"]["oc_efg"]["r"]):
        return [], {"court": "not shown this season"}
    with gzip.open(st, "rt") as fh:
        stints = json.load(fh)
    G = pd.read_pickle(os.path.join(SZ.OUT, season, "games.pkl"))
    keep = set(G[(G.non_d1 == 0) & G.lineup_ok].gid.astype(str))      # the build's games: D1, clean lineups
    stints = [x for x in stints if str(x[0]) in keep]
    n_on = len(ON)
    ix = {k: i for i, k in enumerate(ON)}
    team, onm = {}, {}           # team -> [mine counts, theirs counts]; (eid, team) -> same, on the floor
    for gid, home, away, rows in stints:
        for s in rows:
            if s[5]:
                continue                       # garbage time
            h5, a5 = s[3], s[4]
            hc, ac = s[6:6 + n_on], s[6 + n_on:6 + 2 * n_on]
            for t, five, mine, theirs in ((home, h5, hc, ac), (away, a5, ac, hc)):
                tt = team.setdefault(t, [np.zeros(n_on), np.zeros(n_on)])
                tt[0] += mine
                tt[1] += theirs
                for e in five:
                    v = onm.setdefault((str(e), t), [np.zeros(n_on), np.zeros(n_on)])
                    v[0] += mine
                    v[1] += theirs
    best = {}
    for (e, t), v in onm.items():
        if e not in best or v[0][ix["poss"]] > onm[(e, best[e])][0][ix["poss"]]:
            best[e] = t
    probs, n, off = [], 0, 0
    ids = [str(x[0]) for x in doc["players"]]
    for i, e in enumerate(ids):
        if e not in best:
            continue
        t = best[e]
        mine_on, them_on = onm[(e, t)]
        mine_all, them_all = team[t]
        cnt = lambda a, b: {k: float(a[ix[k]]) for k in ("fga", "fgm", "fg3m", "fta", "tov", "oreb")} | {"od": float(b[ix["dreb"]])}  # noqa: E731
        if mine_all[ix["poss"]] - mine_on[ix["poss"]] < OFF_FLOOR:
            for k in COURT:
                if doc["values"][k]["r"][i] is not None:
                    off += 1
                    if off <= 6:
                        probs.append(f"{season}: {k} for {e} is published with under {OFF_FLOOR} possessions off the floor")
            continue
        a_on, a_off = _ff(cnt(mine_on, them_on)), _ff(cnt(mine_all - mine_on, them_all - them_on))
        b_on, b_off = _ff(cnt(them_on, mine_on)), _ff(cnt(them_all - them_on, mine_all - mine_on))
        d = lambda x, y: None if x is None or y is None else x - y  # noqa: E731
        want = {"oc_efg": d(a_on["efg"], a_off["efg"]), "oc_tov": d(a_on["tov"], a_off["tov"]), "oc_orb": d(a_on["orb"], a_off["orb"]),
                "oc_ftr": d(a_on["ftr"], a_off["ftr"]), "oc_oefg": d(b_on["efg"], b_off["efg"]), "oc_otov": d(b_on["tov"], b_off["tov"]),
                "oc_drb": d(b_off["orb"], b_on["orb"]), "oc_oftr": d(b_on["ftr"], b_off["ftr"])}
        for k in COURT:
            have, w = doc["values"][k]["r"][i], want[k]
            n += 1
            if (have is None) != (w is None) or (w is not None and abs(have - w) > 0.051):
                off += 1
                if off <= 6:
                    probs.append(f"{season}: published {k} for {e} is {have}, the stints give {None if w is None else round(w, 2)}")
            elif w is not None and mine_on[ix["poss"]] >= C.COURT_FLOOR and not -60 <= w <= 60:
                probs.append(f"{season}: {k} for {e} is {w:.1f} on {mine_on[ix['poss']]:.0f} possessions, outside +-60")
    if off > 6:
        probs.append(f"{season}: {off} published on-court factors differ from the stints")
    return probs, {"court_values": n, "court_differ": off}


def check_rimp_published(season, public):
    """Rim protection, by plain loops: each shot to its possession by walking that game's possessions,
    against the published file (build.rim_protection joins with merge_asof)."""
    base = os.path.join(SZ.OUT, season)
    p = os.path.join(public, "cbb", "s", f"{season}.json.gz")
    if not all(os.path.exists(x) for x in (p, os.path.join(base, "poss.pkl"), os.path.join(base, "shots.pkl"))):
        return [], {"rimp": "no possession log"}
    with gzip.open(p, "rt") as fh:
        doc = json.load(fh)
    if "rimp_fg" not in doc["values"]:
        return [f"{season}: published file has no rim protection"], {}
    # only a season before the stat starts may be blank throughout; later, the loop below says who should have a value
    if season < C.BY_KEY["rimp_fg"].start and all(v is None for v in doc["values"]["rimp_fg"]["r"]):
        return [], {"rimp": "not shown this season"}
    PG = pd.read_pickle(os.path.join(base, "pg.pkl"))
    G = pd.read_pickle(os.path.join(base, "games.pkl"))
    ok = set(G[(G.non_d1 == 0) & G.lineup_ok & G.pbp_ok].gid)
    poss = {}
    for r in pd.read_pickle(os.path.join(base, "poss.pkl")).itertuples(index=False):
        if r.gid in ok and r.g == 0:
            poss.setdefault((r.gid, r.team, r.period), []).append((float(r.start), float(r.end), r.dfive))
    for v in poss.values():
        v.sort(key=lambda x: x[0])          # smallest start first
    team_of, side = {}, {}
    for g, e, t, o in PG[PG.gid.isin(ok)][["gid", "eid", "team"]].assign(o=None).itertuples(index=False):
        team_of[(g, str(e))] = t
    for r in pd.read_pickle(os.path.join(base, "tg.pkl")).itertuples(index=False):
        side[(r.gid, str(r.opp))] = r.team    # the defending team against this offense
    on, tot = {}, {}
    for sh in pd.read_pickle(os.path.join(base, "shots.pkl")).itertuples(index=False):
        if sh.gid not in ok or sh.g != 0:
            continue
        five, first = None, None
        for start, end, f in poss.get((sh.gid, sh.team, sh.period), []):
            if start >= sh.clock:
                if first is None:
                    first = start
                elif start != first:
                    break
                # possessions sharing that start (one can be zero-length): the last that holds the shot
                five = f if sh.clock >= end - 1e-9 else None
        if five is None or len(five) != 5:
            continue
        dt = side.get((sh.gid, str(sh.team)))
        if dt is None:
            continue
        rim = 1.0 if sh.zone == "rim" else 0.0
        x = tot.setdefault(dt, [0.0, 0.0, 0.0])
        x[0] += 1; x[1] += rim; x[2] += rim * float(sh.made)  # noqa: E702
        for e in five:
            t = team_of.get((sh.gid, str(e)))
            if t is None:
                continue
            y = on.setdefault((str(e), t), [0.0, 0.0, 0.0])
            y[0] += 1; y[1] += rim; y[2] += rim * float(sh.made)  # noqa: E702
    best = {}
    for (e, t), y in on.items():
        if e not in best or y[0] > on[(e, best[e])][0]:
            best[e] = t
    probs, n, off = [], 0, 0
    for i, row in enumerate(doc["players"]):
        e = str(row[0])
        if e not in best:
            continue
        a, b = on[(e, best[e])], tot[best[e]]
        fo, ro = (b[2] - a[2], b[1] - a[1]), (b[1] - a[1], b[0] - a[0])
        if fo[1] < RIM_OFF_FLOOR:
            fo = (0.0, 0.0)
            ro = (0.0, 0.0)
        want_fg = None if not a[1] or not fo[1] else 100 * a[2] / a[1] - 100 * fo[0] / fo[1]
        want_rt = None if not a[0] or not ro[1] else 100 * a[1] / a[0] - 100 * ro[0] / ro[1]
        for k, w in (("rimp_fg", want_fg), ("rimp_rate", want_rt)):
            have = doc["values"][k]["r"][i]
            n += 1
            if (have is None) != (w is None) or (w is not None and abs(have - w) > 0.051):
                off += 1
                if off <= 6:
                    probs.append(f"{season}: published {k} for {e} is {have}, the loop gives {None if w is None else round(w, 2)}")
    if off > 6:
        probs.append(f"{season}: {off} published rim protection values differ")
    return probs, {"rimp_values": n, "rimp_differ": off}


def check_pairs_published(season, public):
    """Who assists whom, every team file: its pairs recounted from shots.pkl by plain loops (build.assist_pairs
    builds them), each passer's pairs never more than his assists in those games."""
    base, folder = os.path.join(SZ.OUT, season), os.path.join(public, "cbb", "t", season)
    if not os.path.isdir(folder):
        return [f"{season}: no published team files"], {}
    G = pd.read_pickle(os.path.join(base, "games.pkl"))
    ok = set(G[(G.non_d1 == 0) & G.pbp_ok].gid.astype(str))
    PG = pd.read_pickle(os.path.join(base, "pg.pkl"))
    PG = PG[(PG["min"] > 0) | (PG.sec > 0)]           # the men who played, as every rate counts them
    team_of = {(str(g), str(e)): str(t) for g, e, t in zip(PG.gid, PG.eid, PG.team)}
    pairs = {}
    for sh in pd.read_pickle(os.path.join(base, "shots.pkl")).itertuples(index=False):
        g, t = str(sh.gid), str(sh.team)
        if g not in ok or sh.g or not sh.made or sh.ast is None or sh.eid is None or sh.ast != sh.ast:
            continue
        a, e = str(sh.ast), str(sh.eid)
        if team_of.get((g, a)) == t and team_of.get((g, e)) == t:
            n, pts = pairs.setdefault(t, {}).get((a, e), (0, 0))
            pairs[t][(a, e)] = (n + 1, pts + (3 if sh.three else 2))
    probs, teams, n = [], 0, 0
    for f in sorted(os.listdir(folder)):
        with gzip.open(os.path.join(folder, f), "rt") as fh:
            doc = json.load(fh)
        t, ros = str(doc["team"]), [str(r[0]) for r in doc["roster"]]
        want = {k: v for k, v in pairs.get(t, {}).items() if k[0] in ros and k[1] in ros}
        if doc.get("assists") is None:
            probs.append(f"{season}: team {t} has no assist pairs")
            continue
        teams += 1
        got = {(ros[a], ros[b]): (c, pts) for a, b, c, pts in doc["assists"]}
        n += len(got)
        top = sorted((v for v in want.values()), reverse=True)[:15]
        if any(want.get(k) != v for k, v in got.items()) or sorted(got.values(), reverse=True) != top:
            probs.append(f"{season}: team {t}'s assist pairs differ from its shots")
    return probs, {"pair_teams": teams, "pairs": n}


def check_cases_published(seasons, public):
    """The hand-counted lines of the stats that live only in the published files: the row against the AP Top 25,
    who assists whom, and listed height and weight."""
    doc = json.load(open(CASES))
    probs, n = [], collections.Counter()

    def read(*parts):
        f = os.path.join(public, "cbb", *parts) + ".json.gz"
        if not os.path.exists(f):
            probs.append(f"no {f}")
            return None
        with gzip.open(f, "rt") as fh:
            return json.load(fh)

    def hold(kind, c, k, have, want):
        n[kind] += 1
        if have is None or abs(have - want) > 1e-9:
            probs.append(f"{kind} case {c['name']} {c['season']}: {k} is published as {have}, counted by hand {want}")

    for c in (x for x in doc["ap_top25"] if x["season"] in seasons):
        T = read("t", c["season"], c["team"])
        if T is None:
            continue
        i = next((str(k) for k, r in enumerate(T["roster"]) if str(r[0]) == c["eid"]), None)
        r = next((q for q in T["splits"].get(i, {}).get("quality", []) if q[0] == "vs AP top 25"), None)
        gp, mins, poss, pts, ast, reb = (r[1], r[2], r[3], r[4], r[8], r[9]) if r else (None,) * 6      # build.SPLIT_STATS
        hold("ap_values", c, "gp", gp, c["row"]["gp"])
        hold("ap_values", c, "mins", mins, c["row"]["mins"])
        for k, rate in (("pts", pts), ("ast", ast), ("reb", reb)):      # published per possession, back to a count
            hold("ap_values", c, k, None if r is None else round(rate * poss), c["row"][k])
    for c in (x for x in doc["pairs"] if x["season"] in seasons):
        T = read("t", c["season"], c["team"])
        if T is None:
            continue
        ros = [(str(r[0]), r[1]) for r in T["roster"]]
        got = {ros[b][1]: k for a, b, k, _ in T.get("assists") or [] if ros[a][0] == c["passer"]}
        for who, want in c["pairs"].items():
            hold("pair_values", c, who, got.get(who), want)
    for c in (x for x in doc["listed"] if x["season"] in seasons):
        S = read("s", c["season"])
        i = None if S is None else next((k for k, p in enumerate(S["players"]) if str(p[0]) == c["eid"]), None)
        for k in ("height", "weight"):
            hold("listed_values", c, k, None if i is None else S["values"][k]["r"][i], c[k])
    return probs, dict(n)


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("mode", nargs="?", default="check", choices=("check", "tables", "gate", "cases", "published"))
    ap.add_argument("seasons", nargs="*")
    ap.add_argument("--public", default=PUBLIC)
    a = ap.parse_args(argv)
    if a.mode == "gate":
        seasons = a.seasons or [C.CURRENT]
    elif a.mode == "published":                 # reads only public/: no rebuilt tables needed
        seasons = a.seasons or list(C.SEASONS)
    elif a.seasons:
        seasons = a.seasons
    else:
        seasons = [s for s in PBP_SEASONS if os.path.exists(os.path.join(SZ.OUT, s, "shots.pkl"))]
        if not seasons:
            return verdict([f"no rebuilt tables under {SZ.OUT} (set COLLEGE_HOME)"], a.mode)
    probs = []
    if a.mode not in ("cases", "published"):
        for s in seasons:
            p, f = check_tables(s)
            if a.mode == "gate" and not p:
                q, g = check_published(s, a.public)
                p += q
                f.update(g)
                q, g = check_court_published(s, a.public)
                p += q
                f.update(g)
                q, g = check_rimp_published(s, a.public)
                p += q
                f.update(g)
                q, g = check_pairs_published(s, a.public)
                p += q
                f.update(g)
            print(s, json.dumps(f))
            probs += p
    if a.mode in ("check", "cases"):
        p, f = check_cases(seasons)
        print("cases", json.dumps(f))
        probs += p
    if a.mode in ("check", "gate", "published"):
        p, f = check_cases_published(seasons, a.public)
        print("published cases", json.dumps(f))
        probs += p
    return verdict(probs, a.mode)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
