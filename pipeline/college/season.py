"""
season.py — every game of a season through rebuild.py, into the tables everything else reads.

    python3 season.py 2025-26 2024-25 ...

Writes to <COLLEGE_HOME>/rebuilt/<season>/: games, pg (player-game), tg (team-game), shots (pickles)
and stints.json.gz (lineups and RAPM), plus gates.json with every check of §10 steps 3 and 4.

Game-level gates, the spec's rule (§5): a game that fails is excluded from what it can't support
and kept for the rest. Box lines always count.

  pbp_ok      the play-by-play agrees with the record: it adds up to the final score, and at least
              85% of the box's players have the same shooting line (the line that takes 2023-24 on
              over the 99% gate at a cost of about 2% of games; 2022-23 would need 95% and a third
              of its games, so that season fails the gate and keeps its card stats, §3). Before 2025-26 ESPN's two
              records of a low-major game are sometimes written up separately: in about 5% of
              2022-23 games each adds to the final and they disagree man by man, and no parser can
              reconcile that. Fails -> out of everything built from the play-by-play.
  lineup_ok   pbp_ok, has lineups, and either the gate until Nov 2026 (legacy_ok: 90%+ of plays with
              five firm men on each D1 side, at most 2 players more than a minute off the box) or every
              D1 side passing on its own (side_flags, tg.pkl lineup_ok_team and lineup_why) with at most 2
              men in the game off the box; and always the credit check (rebuild.conservation, Dec 2 2026):
              players' possessions and on-court points each exactly 5 x the team's, and the stints agreeing
              with the player rows. Fails -> out of on/off, lineups and RAPM; a game that fails only the
              credit check is listed in gates.json (onoff_audit), never kept quietly. audit_onoff.py
              re-checks the written tables before a publish. The Rotation Map uses each side that passes
              (side-stints.json.gz) in a game that passes the credit check (an audit-demoted game stays out,
              Dec 3 2026). A side whose substitution log leaves men off the box is repaired where the
              play-by-play allows it (rebuild.py _repair; games.pkl lineup_repaired), but every gate here is
              judged on the lineups as the log left them, before the repair: the repair refines the lineups
              of games that qualify on their own and never lets a game in (Dec 3 2026).

The .pkl files are this pipeline's own intermediate tables, written and read on this machine or
in the same cloud run. Nothing downloaded is ever unpickled.
"""
import concurrent.futures as cf
import gzip
import json
import os
import sys
import time
from collections import Counter

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cbbd_client as CC  # noqa: E402
import confrec as CR  # noqa: E402
import espn_cbb as E  # noqa: E402
import join as J  # noqa: E402
import normalize as N  # noqa: E402
import rebuild as R  # noqa: E402
import same_player as SP  # noqa: E402

OUT = os.path.join(CC.HOME, "rebuilt")
POSS_COLS = ["gid", "lineup_ok", "team", "period", "start", "end", "kind", "ato", "pts", "g", "clutch", "margin", "five", "dfive", "first", "first_kind", "ato_by", "tv", "pbp_ok"]
BOX = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")


# Why a side's lineups are left out, in the words the Rotation Map and cbb_rotation use.
WHY = {"pbp": "play-by-play does not add up", "no_lineups": "no substitutions logged", "five": "fewer than five men on the floor",
       "firm": "substitutions missing from ESPN's log", "minutes": "minutes do not match the box score"}


def unrepaired(gate):
    """The gate's figures as the substitution log left them, before rebuild.py's lineup repair: whether a
    game or a side qualifies never rests on the repair, so box minutes cannot let a game in (Dec 3 2026)."""
    b = gate.get("before_repair")
    return {**gate, **b} if b else gate


def legacy_ok(gate, pbp_ok):
    """The gate until Nov 2026, kept as a floor: what it accepted stays accepted. Judged before the repair."""
    gate = unrepaired(gate)
    firm = gate.get("clean")
    five_ok = all(v >= 0.9 for v in gate["five"].values()) if gate["five"] else False
    return bool(pbp_ok and gate["lineups"] != "none" and five_ok and (firm is None or firm >= 0.9) and gate["minutes_off"] <= 2)


def side_flags(gate, pbp_ok):
    """{team: (ok, [reasons])} for each D1 side: the lineup gate one team at a time, which is what a
    team's Rotation Map needs (a side whose own log is clean is not dropped for the other side's).
    A side passes when the game passes the old gate (legacy_ok); or with 90%+ of plays with five on
    the floor, 90%+ of plays needing no judgment, and at most 2 men more than a minute off the box. Every
    side is held to the same test, on its lineups before the repair (off_before): a repaired side is not
    exempt from any of it, and the repair cannot bring a side under the bar (Dec 3 2026)."""
    out = {}
    legacy = legacy_ok(gate, pbp_ok)
    for t, sd in (gate.get("sides") or {}).items():
        why = []
        if not pbp_ok:
            why.append("pbp")
        if gate["lineups"] == "none":
            why.append("no_lineups")
        if sd["five"] < 0.9:
            why.append("five")
        if sd["clean"] is not None and sd["clean"] < 0.9:
            why.append("firm")
        if sd.get("off_before", sd["off"]) > 2:
            why.append("minutes")
        out[t] = (True, []) if legacy else (not why, why)
    return out


def flags(gate, final_pbp):
    """(pbp_ok, lineup_ok). A game's lineups pass the old gate (legacy_ok) or every D1 side passes
    (side_flags) with no more than 2 men in the game more than a minute off the box, all judged before the
    lineup repair; and, either way, the credit check (rebuild.conservation) on the lineups as published.
    The lineups rest on onoff_basis, not pbp_ok (B115)."""
    ok_score = gate["score_ok"] or final_pbp
    ok_box = gate["box_players"] > 0 and gate["box_match"] >= 0.85 * gate["box_players"]
    pbp_ok = bool(ok_score and ok_box and gate["plays"] >= 150)
    basis = onoff_basis(gate, final_pbp)
    lineup_ok = lineup_ok_before_audit(gate, basis) and (gate.get("audit") or {}).get("ok", False)
    return pbp_ok, lineup_ok


def onoff_basis(gate, final_pbp):
    """B115 (Adam, Dec 18 2026): what on/off, lineups and RAPM need from the play-by-play is the points, not
    the shooting lines. A game qualifies for them when the play-by-play reaches the final score and every
    player's points in it equal his box score; the lineup checks and the credit check then apply as before.
    The shooting gate (pbp_ok, 85% of full shooting lines) still decides the shot stats. Ole Miss-BYU
    (401921709) had 16 of 19 shooting lines, three missed shots absent from the log, every point right: out of
    on/off until now. 401925079 (998 plays, 3 of 20 players' points right) stays out."""
    ok_score = gate["score_ok"] or final_pbp
    n = gate.get("box_players", 0)
    shooting = bool(ok_score and n > 0 and gate["box_match"] >= 0.85 * n and gate["plays"] >= 150)
    # what the shooting gate accepted stays accepted: in 2026-27, 32 of its games have one or two men's points
    # swapped between teammates (the team's points right), and they were in on/off before this gate
    return bool(shooting or (ok_score and n > 0 and gate.get("pts_match", 0) == n and gate["plays"] >= 150))


def possession_log(gid, rows, pbp_ok, lineup_ok):
    """The possession log's rows for one game (POSS_COLS): every game whose play-by-play passes either gate, each row
    carrying both flags. A lineup game whose shooting lines fail is in it, because audit_onoff.py holds that game's
    on/off to its possessions; context.pbp_rows() keeps the play-by-play tables on shooting-gate games (B115)."""
    if not (pbp_ok or lineup_ok):
        return []
    return [[gid, int(lineup_ok)] + list(row) + [int(pbp_ok)] for row in rows]


def lineup_ok_before_audit(gate, pbp_ok):
    """lineup_ok without the credit check (which games the check alone took out): the old gate
    (legacy_ok), or every D1 side passing (side_flags) with no more than 2 men in the game more than a
    minute off the box, before the lineup repair."""
    ok = legacy_ok(gate, pbp_ok)
    if not ok and gate.get("sides"):
        off = sum(sd.get("off_before", sd["off"]) for sd in gate["sides"].values())
        ok = bool(pbp_ok and gate["lineups"] != "none" and all(o for o, _ in side_flags(gate, pbp_ok).values()) and off <= 2)
    return ok


def _one(a):
    season, ev = a
    g = N.load_game(season, ev)
    joined = J.apply(g)
    r = R.rebuild_game(g)
    gate = r["gate"]
    final_pbp = bool(r["team"]) and all(t["pbp"]["pts"] == t["pts"] for t in r["team"])
    pbp_ok, lineup_ok = flags(gate, final_pbp) if r["team"] else (False, False)
    basis = onoff_basis(gate, final_pbp) if r["team"] else False
    # The box tier's gate: the player lines add up to the final, both teams, after recovery.
    def adds_up(players):
        return bool(g["players"]) and all(sum(p["pts"] for p in players if p["team"] == t and not p["dnp"]) == g["teams"][t]["score"] for t in (g["home"], g["away"]) if t not in g["non_d1"])
    box_ok = adds_up(g["players"])
    box_raw = adds_up([p for p in g["players"] if not p.get("filled")])
    home, away = g["home"], g["away"]
    m = g["meta"]
    game = dict(gid=g["gid"], date=g["date"], home=home, away=away, hs=g["teams"][home]["score"] if home else 0, as_=g["teams"][away]["score"] if away else 0,
                neutral=m["neutral"], confgame=m["confgame"], stype=m["stype"], note=m["note"], venue=m["venue"], venue_name=m["venue_name"],
                spread=(g["line"] or {}).get("spread"), total=(g["line"] or {}).get("total"), non_d1=len(g["non_d1"]), nd=",".join(g["non_d1"]),
                plays=gate["plays"], pbp_ok=pbp_ok, lineup_ok=lineup_ok, lineups=gate.get("lineups", "none"), ot=gate.get("ot", 0),
                loc=gate.get("loc", 0), fga=gate.get("fga", 0), score_ok=bool(gate.get("score_ok") or final_pbp),
                firm=gate.get("clean"), five=min(gate["five"].values()) if gate.get("five") else None, minutes_off=gate.get("minutes_off", 0),
                box_ok=box_ok, box_raw=box_raw, filled=g.get("filled", 0), box_match=gate.get("box_match", 0), box_players=gate.get("box_players", 0), players=gate.get("players", 0),
                pts_match=gate.get("pts_match", 0), onoff_basis=basis,
                fixes=gate.get("fixes", 0), joined_locs=(joined or {}).get("locs", 0),
                audit_ok=None if gate.get("audit") is None else bool(gate["audit"]["ok"]), audit_dev=(gate.get("audit") or {}).get("dev"),
                audit_why=(gate.get("audit") or {}).get("why"), audit_only=bool(lineup_ok_before_audit(gate, basis) and not lineup_ok) if r["team"] else False,
                ft_open=gate.get("ft_open", 0), ft_nofoul=gate.get("ft_nofoul", 0),
                log_gap=gate.get("log_gap", 0), mid_trip=gate.get("mid_trip", 0), tech_out=gate.get("tech_out", 0),
                tech_over=gate.get("tech_over", 0), poss_logged=gate.get("poss_logged", 0), other_starts=gate.get("other_starts", 0))
    game["lineup_repaired"] = sum(1 for sd in (gate.get("sides") or {}).values() if sd.get("repaired"))   # sides the repair corrected
    names = {p["eid"]: p["name"] for p in g["players"]}
    pos = {p["eid"]: p["pos"] for p in g["players"]}
    tinfo = {k: {x: v.get(x) for x in ("abbr", "name", "loc", "color", "alt", "conf")} for k, v in g["teams"].items()}
    pg = []
    for x in r["rows"]:
        d = dict(gid=g["gid"], eid=x["eid"], team=x["team"], sec=x["sec"], min=x["min"], starter=x["starter"], pos_o=x["poss"][0], pos_d=x["poss"][1], pos_og=x["poss"][2], pos_dg=x["poss"][3])
        for k, v in x["box"].items():
            d["b_" + k] = v
        for pre, src in (("c_", x["c"]), ("g_", x["cg"]), ("t_", x["t"]), ("o_", x["o"]), ("tg_", x["tg"]), ("og_", x["og"])):
            if src:
                for k, v in src.items():
                    d[pre + k] = v
        pg.append(d)
    sides = side_flags(gate, basis) if r["team"] else {}
    tg = []
    for t in r["team"]:
        sd = (gate.get("sides") or {}).get(t["team"]) or {}
        ok_t, why_t = sides.get(t["team"], (False, ["no_lineups"]))
        d = dict(gid=g["gid"], team=t["team"], opp=t["opp"], home=t["home"], pts=t["pts"], opp_pts=t["opp_pts"], poss=t["poss"], opp_poss=t["opp_poss"], poss_g=t["poss_g"], ot=t["ot"],
                 lineup_ok_team=bool(ok_t), lineup_why=",".join(why_t), repaired=bool(sd.get("repaired")), repaired_sec=sd.get("moved_sec", 0.0))
        for k, v in t["box"].items():
            d["b_" + k] = v
        for k, v in t["pbp"].items():
            d["p_" + k] = v
        for k, v in t["pbp_g"].items():
            d["pg_" + k] = v
        tg.append(d)
    shots = [dict(s, gid=g["gid"]) for s in r["shots"]]
    # the possession log: every game whose play-by-play passes either gate (a lineup game's possessions are what
    # audit_onoff.py's possession check holds its on/off to); pbp_ok says which ones the play-by-play stats may use
    plog = possession_log(g["gid"], r.get("poss", []), pbp_ok, lineup_ok)
    # The Rotation Map takes each side that passes, from a game that passes the credit check: a game the audit
    # demotes (rebuild.conservation) stays out of the maps as it stays out of on/off (Dec 3 2026; until then a
    # demoted game's sides went back into the maps)
    credit_ok = bool((gate.get("audit") or {}).get("ok"))
    ok_sides = sorted(t for t, (ok, _) in sides.items() if ok) if credit_ok else []
    side_st = [g["gid"], home, away, r["stints"], ok_sides] if ok_sides else None
    return game, pg, tg, shots, [g["gid"], home, away, r["stints"]] if lineup_ok else None, names, pos, tinfo, plog, side_st


def _ids(x):
    """Every string in a nested stint record (the ids a lineup holds)."""
    if isinstance(x, str):
        yield x
    elif isinstance(x, (list, tuple)):
        for y in x:
            yield from _ids(y)
    elif isinstance(x, dict):
        for y in x.values():
            yield from _ids(y)


def run(season, log=print, workers=8):
    t0 = time.time()
    seen = json.load(open(os.path.join(E.ROOT, season, "days.json")))
    E.add_missed(season, seen, log, ask=False)
    fin = [e for e in E.finals(seen) if os.path.exists(E.raw_path(season, e["id"]))]
    short = E.short_of(season, fin)
    if short:       # B332: ten finals of March 14, 2017 were missing and nothing said so
        raise SystemExit(f"{season}: only {short} on file; nothing written (espn_cbb.py missed {season})")
    games, pg, tg, shots, stints, plog, side_stints = [], [], [], [], [], [], []
    names, poss, teams = {}, {}, {}
    with cf.ProcessPoolExecutor(workers) as ex:
        for g, p, t, s, st, nm, ps, ti, pl, sst in ex.map(_one, [(season, e) for e in fin], chunksize=40):
            games.append(g)
            if sst:
                side_stints.append(sst)
            plog.extend(pl)
            pg.extend(p)
            tg.extend(t)
            shots.extend(s)
            if st:
                stints.append(st)
            names.update(nm)
            for k, v in ps.items():
                if v:
                    poss[k] = v
            teams.update(ti)
    still = SP.left(set(p["eid"] for p in pg) | set(names) | {a for st in stints for a in _ids(st)})
    if still:   # a box line or play read without same_player.py would split the man again (B60)
        raise SystemExit(f"{season}: ESPN ids that same_player.json reads as another are still in the season: {still}; nothing written")
    twice, watched = SP.same_names([(p["gid"], p["team"], p["eid"], [p["min"]] + [p["b_" + k] for k in SP.STAT[1:]])
                                    for p in pg if p["min"] or p["sec"]], names)
    for t in watched:
        print(f"::warning::CBB {season}: one name, one team, two ESPN ids, not proven to be one man: {t}")
    if twice:   # B227: one man as two half seasons, or listed twice in a box
        raise SystemExit(f"{season}: one name on one team under two ESPN ids: {'; '.join(twice[:5])}. Settle each in same_player.json "
                         "(pairs with two facts, or apart with a reason); nothing written")
    d = os.path.join(OUT, season)
    os.makedirs(d, exist_ok=True)
    G = pd.DataFrame(games).fillna({"spread": float("nan")})
    G.to_pickle(os.path.join(d, "games.pkl"))
    PG = pd.DataFrame(pg)
    PG.to_pickle(os.path.join(d, "pg.pkl"))
    TG = pd.DataFrame(tg)
    TG.to_pickle(os.path.join(d, "tg.pkl"))
    S = pd.DataFrame(shots)
    S.to_pickle(os.path.join(d, "shots.pkl"))
    # the possession log, games that pass the play-by-play gate (fives only where lineups pass too)
    pd.DataFrame(plog, columns=POSS_COLS).to_pickle(os.path.join(d, "poss.pkl"))
    with gzip.open(os.path.join(d, "stints.json.gz"), "wt") as fh:
        json.dump(stints, fh, separators=(",", ":"))
    # the Rotation Map's: every game with at least one side whose lineups pass, and which sides (context.py)
    with gzip.open(os.path.join(d, "side-stints.json.gz"), "wt") as fh:
        json.dump(side_stints, fh, separators=(",", ":"))
    CR.leagues(season, teams)                   # the league each team was in then (B675)
    json.dump({"names": names, "pos": poss, "teams": teams}, open(os.path.join(d, "ids.json"), "w"))
    g_ = gates(season, G, PG, TG)
    json.dump(g_, open(os.path.join(d, "gates.json"), "w"), indent=1)
    log(f"{season}: {len(G)} games, {len(PG)} player-games, {len(S)} shots, {len(stints)} lineup games ({time.time() - t0:.0f}s)")
    return g_


def gates(season, G, PG, TG):
    d1 = G[G.non_d1 == 0]
    with_pbp = d1[d1.plays > 0]
    ok = d1[d1.pbp_ok]
    L = d1[d1.lineups != "none"]
    lo = d1[d1.lineup_ok]
    if "c_fga" not in PG:            # a season with no play-by-play at all (2004-05 and earlier)
        for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta"):
            PG["c_" + k] = PG["g_" + k] = float("nan")
    in_ok = PG[PG.gid.isin(set(ok.gid)) & PG.c_fga.notna()]
    same = pd.Series(True, index=in_ok.index)
    for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta"):
        same &= (in_ok["c_" + k] + in_ok["g_" + k]) == in_ok["b_" + k]
    allp = PG[PG.gid.isin(set(with_pbp.gid)) & PG.c_fga.notna()]
    sam2 = pd.Series(True, index=allp.index)
    for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta"):
        sam2 &= (allp["c_" + k] + allp["g_" + k]) == allp["b_" + k]
    pl = PG[PG.gid.isin(set(lo.gid))]
    played = pl[(pl["min"] > 0) | (pl.sec > 0)]
    within = (abs(played.sec / 60 - played["min"]) <= 1).mean() if len(played) else None
    tm = PG[PG.gid.isin(set(lo.gid))].groupby(["gid", "team"]).agg(sec=("sec", "sum"), m=("min", "sum")).reset_index().merge(G[["gid", "ot"]], on="gid")
    tm["want"] = 200 + 25 * tm.ot
    tg_ok = TG[TG.gid.isin(set(ok.gid))]
    ts = tg_ok.groupby("team").agg(p=("poss", "sum"), fga=("b_fga", "sum"), o=("b_oreb", "sum"), t=("b_tov", "sum"), f=("b_fta", "sum"), n=("gid", "count"))
    ts = ts[ts.n >= 10]
    dev = ts.p / (ts.fga - ts.o + ts.t + 0.475 * ts.f) - 1
    # B54 (Dec 2026): box minutes are ESPN's as listed, and a few team-games don't add to 200 (+25 an overtime),
    # almost all by 1 or 2 (ESPN's own box). A team-game off by 4 or more has the shape of a parsing fault (a lost
    # line, an overtime not counted): warned, not blocked (Adam's call, Dec 8 2026).
    bm = PG[PG.gid.isin(set(d1.gid))].groupby(["gid", "team"])["min"].sum().reset_index().merge(d1[["gid", "ot"]], on="gid")
    bm["off"] = (bm["min"].round() - 200 - 25 * bm.ot).astype(int)
    far = sorted(f"{g}:{t}:{o:+d}" for g, t, o in bm.loc[bm.off.abs() >= 4, ["gid", "team", "off"]].itertuples(index=False))
    if far:
        print(f"::warning::CBB box minutes {season}: {len(far)} team-game(s) off by 4+ minutes (a parsing fault?): {', '.join(far[:8])}")
    return dict(season=season, d1_games=len(d1), box_minutes_off=int((bm.off != 0).sum()), box_minutes_sides=len(bm), box_minutes_far=far, box_gate_raw=round(float(d1.box_raw.mean()), 4), box_gate=round(float(d1.box_ok.mean()), 4), filled_lines=int(d1.filled.sum()), pbp_games=len(with_pbp), pbp_rate=round(len(with_pbp) / max(1, len(d1)), 4),
                score_rate=round(float(with_pbp.score_ok.mean()), 4) if len(with_pbp) else None,
                pbp_ok_games=len(ok), pbp_ok_rate=round(len(ok) / max(1, len(with_pbp)), 4),
                coord_rate=round(float(ok["loc"].sum() / max(1, ok.fga.sum())), 4),
                box_rate_raw=round(float(sam2.mean()), 4) if len(sam2) else None, box_rate=round(float(same.mean()), 4) if len(same) else None,
                lineup_games=len(L), lineup_ok_games=len(lo), lineup_ok_rate_of_d1=round(len(lo) / max(1, len(d1)), 4),
                lineup_repaired_games=int((d1.lineup_repaired > 0).sum()) if "lineup_repaired" in d1 else 0,
                side_ok_rate_of_d1=round(float(TG[TG.gid.isin(set(d1.gid))].lineup_ok_team.mean()), 4) if "lineup_ok_team" in TG and len(d1) else None,
                five_rate=round(float((L.five == 1).mean()), 4) if len(L) else None,
                firm_rate=round(float(L.firm.mean()), 4) if len(L) and L.firm.notna().any() else None,
                minutes_within_1=None if within is None else round(float(within), 4),
                team_minutes_ok=round(float((abs(tm.sec / 60 - tm.want) <= 1).mean()), 4) if len(tm) else None,
                team_box_minutes_ok=round(float((abs(tm.m - tm.want) <= 5).mean()), 4) if len(tm) else None,
                poss_team_seasons_within_2pct=round(float((abs(dev) <= 0.02).mean()), 4), poss_bias=round(float(dev.mean()), 4),
                sources=dict(Counter(d1.lineups)), line_games=int(G.spread.notna().sum()), onoff_audit=audit_summary(G))


def audit_summary(G):
    """The credit check over the season's games (rebuild.conservation): how many lineup games it ran on,
    how many failed, and the ones it alone took out of the lineup tables."""
    if "audit_ok" not in G:
        return None
    a = G[G.audit_ok.notna()]
    bad = a[a.audit_ok == False]  # noqa: E712
    only = G[G.audit_only.fillna(False).astype(bool)]
    return dict(checked=int(len(a)), failed=int(len(bad)), demoted=int(len(only)),
                demoted_share=round(len(only) / max(1, len(only) + int(G.lineup_ok.sum())), 4),
                demoted_games=[dict(gid=str(x.gid), why=x.audit_why) for x in only.sort_values("gid").itertuples()][:100],
                ft_open=int(G.ft_open.sum()), ft_nofoul=int(G.ft_nofoul.sum()))


if __name__ == "__main__":
    for s in sys.argv[1:]:
        g = run(s, log=lambda m: print(time.strftime("%H:%M:%S"), m, flush=True))
        print(json.dumps(g))
