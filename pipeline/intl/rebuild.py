"""rebuild.py — one game: lineups, stints, possessions, box from play-by-play, shots, garbage time.

    rebuild_game(g) -> {"rows": player-game rows, "team": team-game rows, "stints": [...],
                        "shots": [...], "gate": {...the game's own checks...}}

Reads only the normalized game's typed `kind` vocabulary, so every adapter (the EuroLeague engine,
FIBA LiveStats) goes through the same code. CBB's rebuild.py reads ESPN's type ids and text; the
rules below are its rules, re-expressed on typed events:

Possessions. A team's possession runs from when it gets the ball to whatever hands it over. One rule
catches everything: a shot, free throw, offensive rebound or turnover by the OTHER team, or a
defensive rebound by the other team, closes the possession in progress and opens theirs. Each
possession counts once for the team and once for every player on the floor at any event of it
(NBA Savant's rule). Team possessions are checked against FGA + 0.44 FTA − OREB + TOV.

Lineups. First five from the box's starters; each later period re-seeded from evidence: a player
whose first substitution in the period is OUT was on at its start, IN means off, and a player with
no substitution but an action in the period was on throughout; otherwise his end-of-last-period
state carries. Then IN/OUT events walk forward.

Garbage time is Bill James's safe lead at the start of each possession, in seconds left in the game:
(lead − 3 ± 0.5)² > seconds left, +0.5 if the leader has the ball (CBB's rule). Flagged possessions
stay in totals and leave the default percentiles.
"""
import math
from collections import Counter, defaultdict

PERIOD_S, OT_S = 600.0, 300.0
SHOTS = {"fg2", "fg3"}
ACTIONS = {"fg2", "fg3", "ft", "oreb", "dreb", "ast", "tov", "stl", "blk", "blkd", "foul", "fdrawn"}
PF_KINDS = {"foul"}            # personal fouls on the box; technicals (foul_t) are not (measured, README)
STUCK = 0.5                   # share of a game's shots with the very clock of another shot: over it, the clock has no seconds
POSS_OFF = 0.10                # both teams' rebuilt possessions this far from the box formula's are not possessions
BOXK = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")


def period_len(p):
    return PERIOD_S if p <= 4 else OT_S


def period_start(p):
    return PERIOD_S * min(p - 1, 4) + OT_S * max(0, p - 5)


def elapsed(p, clock):
    if clock is None:
        return None
    return period_start(p) + period_len(p) - clock


def game_len(nper):
    return PERIOD_S * 4 + OT_S * max(0, nper - 4)


def is_garbage(lead, leader_has_ball, secs_left):
    if secs_left is None:
        return False
    lead = abs(lead)
    safe = lead - 3 + (0.5 if leader_has_ball else -0.5)
    return safe > 0 and safe * safe > secs_left


def _order(plays):
    """Plays in game order: the feed's sequence, with late corrections moved to where they happened.

    The sequence number is the scorer's order and the right one almost everywhere: the clock lags
    (an assist logged three seconds after its basket) and sticks (four shots at 5:53), so sorting by
    clock scrambles possessions. But scorers also append corrections (E2025 game 1 files a block from
    2:39 of the third quarter after "End Period"). A play whose clock is more than 2 seconds above
    anything already played in its period is such a correction: it moves to the last place whose
    clock is at or above its own. Begin Period goes first and End Period last."""
    out = []
    by_p = {}
    for p in plays:
        by_p.setdefault(p["period"], []).append(p)
    for per in sorted(by_p):
        evs = sorted(by_p[per], key=lambda p: p["n"])
        head = [p for p in evs if p["kind"] == "period_start"]
        tail = [p for p in evs if p["kind"] in ("period_end", "game_end")]
        main, late = [], []
        low = period_len(per) + 1
        for p in evs:
            if p["kind"] in ("period_start", "period_end", "game_end"):
                continue
            c = p["clock"]
            if c is not None and c > low + 2:
                late.append(p)
                continue
            main.append(p)
            if c is not None:
                low = min(low, c)
        for p in late:
            at = 0
            for j, q in enumerate(main):
                if q["clock"] is not None and q["clock"] >= p["clock"]:
                    at = j + 1
            main.insert(at, p)
        out.extend(head + main + tail)
    return out


def lineups(g, plays):
    """[(play index, {team: frozenset(on)})] after each play, plus diagnostics."""
    teams = [g["home"], g["away"]]
    team_of = {p["eid"]: p["team"] for p in g["players"]}
    starters = {t: {p["eid"] for p in g["players"] if p["team"] == t and p["starter"]} for t in teams}
    nper = max([p["period"] for p in plays] or [4])
    by_period = defaultdict(list)
    for p in plays:
        by_period[p["period"]].append(p)
    on = {t: set(starters[t]) for t in teams}
    state_after = {}
    seeds = {}
    for per in range(1, nper + 1):
        evs = by_period.get(per, [])
        first_sub, acted = {}, set()
        for e in evs:
            eid = e["eid"]
            if not eid:
                continue
            if e["kind"] in ("in", "out") and eid not in first_sub:
                first_sub[eid] = e["kind"]
            elif e["kind"] in ACTIONS and e["kind"] not in ("foul",):
                acted.add(eid)
        for t in teams:
            seed = set(on[t]) if per > 1 else set(starters[t])
            roster = {eid for eid, tm in team_of.items() if tm == t}
            for eid in roster | {e["eid"] for e in evs if e["team"] == t and e["eid"]}:
                k = first_sub.get(eid)
                if k == "out":
                    seed.add(eid)
                elif k == "in":
                    seed.discard(eid)
                elif eid in acted and team_of.get(eid, t) == t:
                    seed.add(eid)
            on[t] = seed
            seeds[(t, per)] = frozenset(seed)
        for e in evs:
            if e["kind"] in ("in", "out") and e["eid"] and e["team"] in on:
                if e["kind"] == "in":
                    on[e["team"]].add(e["eid"])
                else:
                    on[e["team"]].discard(e["eid"])
            state_after[e["i"]] = {t: frozenset(on[t]) for t in teams}
    return state_after, seeds


def _zero():
    return {k: 0.0 for k in BOXK}


def box_from_pbp(plays):
    c = defaultdict(_zero)
    for p in plays:
        eid, k = p["eid"], p["kind"]
        if not eid:
            continue
        r = c[eid]
        if k in SHOTS:
            three = k == "fg3"
            r["fga"] += 1
            r["fg3a"] += three
            if p["made"]:
                r["fgm"] += 1
                r["fg3m"] += three
                r["pts"] += 3 if three else 2
        elif k == "ft":
            r["fta"] += 1
            if p["made"]:
                r["ftm"] += 1
                r["pts"] += 1
        elif k in ("oreb", "dreb", "ast", "stl", "blk", "tov"):
            r[k] += 1
        elif k in PF_KINDS:
            r["pf"] += 1
    return c


def box_minutes_defect(tmin):
    """True when the official box itself can't be right: no whole number of overtimes puts both teams'
    minutes within 1 of 200 + 25 per OT (seen: 205 and 205, 200 and 185). That is the source's defect,
    not the rebuild's, so season.py leaves such a game out of the team-minutes gate, reports it, and
    keeps it out of on/off, lineups and RAPM."""
    v = list(tmin.values())
    return not any(all(abs(m - 200.0 - 25.0 * k) <= 1.0 for m in v) for k in range(0, 6))


def missing_minutes(on_floor, team_minutes):
    """The minutes of a man the official box has doing something in no time at all. His time on the floor by the
    play-by-play's substitutions, only if it fills the hole his missing line leaves: his team's box minutes plus his
    come to 200 + 25 per overtime, within the minute the gate allows (Rubstavicius, EuroCup 2024-25 game 106:
    173.3 + 26.7). Otherwise None, minutes unknown: a man with one stray event and no substitution would be read as
    on the floor for whole quarters of a game he hardly saw."""
    total = team_minutes + on_floor
    fills = on_floor > 0 and any(abs(total - 200.0 - 25.0 * k) <= 1.0 for k in range(0, 6))
    return on_floor if fills else None


def rebuild_game(g, zone_fn=None):
    """zone_fn(x, y, three, season) -> (zone, metres) once coordinates are fitted (zones.py)."""
    teams = [g["home"], g["away"]]
    other = {teams[0]: teams[1], teams[1]: teams[0]}
    plays = _order(g["plays"])
    team_of = {p["eid"]: p["team"] for p in g["players"]}
    box = {p["eid"]: p for p in g["players"]}
    nper = max([p["period"] for p in plays] or [4])
    ot = max(0, nper - 4)
    gate = {"gid": g["gid"], "plays": len(plays), "ot": ot}

    # ---- team minutes from the box: 200 + 25 per OT
    tmin = {t: sum(p["min"] for p in g["players"] if p["team"] == t) for t in teams}
    want = 200.0 + 25.0 * ot
    gate["team_minutes_ok"] = all(abs(tmin[t] - want) <= 1.0 for t in teams)
    gate["team_minutes"] = {t: round(tmin[t], 2) for t in teams}
    gate["box_minutes_defect"] = box_minutes_defect(tmin)

    if not plays:
        gate.update({"has_pbp": False})
        return {"rows": [], "team": [], "stints": [], "shots": [], "poss": [], "gate": gate}
    gate["has_pbp"] = True

    # ---- box from play-by-play vs the official box (per player-game)
    pb = box_from_pbp(plays)
    match = total = 0
    diffs = defaultdict(int)
    for eid, r in box.items():
        if r["dnp"] and eid not in pb:
            continue
        total += 1
        q = pb.get(eid) or _zero()
        ok = True
        for k in BOXK:
            if abs(q[k] - r[k]) > 0.01:
                ok = False
                diffs[k] += 1
        match += ok
    gate["box_players"], gate["box_match"] = total, match
    gate["box_diffs"] = dict(diffs)

    # ---- shot file vs box FGM
    made_box = sum(r["fgm"] for r in box.values())
    made_file = sum(1 for p in plays if p["kind"] in SHOTS and p["made"] and p.get("in_shotfile"))
    gate["shotfile_fgm"], gate["box_fgm"] = made_file, made_box

    # ---- lineups
    state, seeds = lineups(g, plays)
    gate["seeds"] = {f"{t}:{p}": len(n) for (t, p), n in seeds.items()}
    gate["seeds_ok"] = all(len(n) == 5 for n in seeds.values())
    five = {t: [0, 0] for t in teams}
    in_lineup = [0, 0]
    prev_on = {t: frozenset() for t in teams}
    for p in plays:
        cur = state[p["i"]]
        if p["kind"] in ACTIONS and p["team"] in five:
            for t in teams:
                five[t][0] += 1
                five[t][1] += len(cur[t]) == 5
            if p["eid"] and p["kind"] not in ("foul", "fdrawn"):
                in_lineup[0] += 1
                # an action at the same instant as a substitution may land either side of it
                in_lineup[1] += p["eid"] in cur.get(p["team"], ()) or p["eid"] in prev_on.get(p["team"], ())
        prev_on = cur
    gate["five"] = {t: round(five[t][1] / five[t][0], 4) if five[t][0] else 0.0 for t in teams}
    gate["in_lineup"] = round(in_lineup[1] / in_lineup[0], 4) if in_lineup[0] else 0.0

    # ---- time on floor per player from the rebuilt lineups
    on_secs = defaultdict(float)
    last_t, last_on = 0.0, None
    cur_per = 1
    for p in plays:
        t = elapsed(p["period"], p["clock"])
        if t is None:
            continue
        if p["period"] != cur_per:
            # close the old period at its end
            end = period_start(cur_per) + period_len(cur_per)
            if last_on:
                for tm in teams:
                    for eid in last_on[tm]:
                        on_secs[eid] += max(0.0, end - last_t)
            last_t = period_start(p["period"])
            cur_per = p["period"]
            last_on = {tm: seeds[(tm, cur_per)] for tm in teams}
        if last_on is None:
            last_on = {tm: seeds[(tm, cur_per)] for tm in teams}
        dt = max(0.0, t - last_t)
        for tm in teams:
            for eid in last_on[tm]:
                on_secs[eid] += dt
        last_t = max(last_t, t)
        last_on = state[p["i"]]
    end = period_start(cur_per) + period_len(cur_per)
    if last_on:
        for tm in teams:
            for eid in last_on[tm]:
                on_secs[eid] += max(0.0, end - last_t)
    within = n_m = 0
    for eid, r in box.items():
        if r["dnp"] and eid not in on_secs:
            continue
        n_m += 1
        within += abs(on_secs.get(eid, 0.0) / 60.0 - r["min"]) <= 1.0
    gate["minutes_players"], gate["minutes_within"] = n_m, within

    # ---- possessions, stints, garbage time, shots
    poss = []
    cur = None
    score = {t: 0 for t in teams}

    def open_poss(team, start_kind, p):
        nonlocal cur
        if cur is not None:
            poss.append(cur)
        lead = score[teams[0]] - score[teams[1]]
        leader = teams[0] if lead > 0 else teams[1] if lead < 0 else None
        t0 = elapsed(p["period"], p["clock"])
        left = (game_len(max(4, p["period"])) - t0) if t0 is not None and p["period"] <= 4 else None
        cur = {"team": team, "start": start_kind, "period": p["period"], "t0": t0, "t1": t0,
               "pts": 0, "on": {t: set() for t in teams}, "events": 0,
               "garbage": is_garbage(lead, leader == team, left) if leader else False,
               "margin": score[team] - score[other[team]], "opp_ft": [0, 0], "opp_3": [0, 0], "had_oreb": False,
               "c": {t: defaultdict(int) for t in teams}}

    last_change = {"t": 0.0, "kind": "period_start"}
    handover = 0.0            # when the ball last changed hands: made FG/FT, rebound, steal, turnover
    shots = []
    last_kind = "period_start"
    for p in plays:
        k, tm = p["kind"], p["team"]
        te_now = elapsed(p["period"], p["clock"])
        if k == "period_start":
            if cur is not None:
                poss.append(cur)
                cur = None
            last_kind = "period_start"
            handover = period_start(p["period"])
            continue
        if k in ("dreb", "stl") and te_now is not None:
            handover = te_now
        if tm not in other:
            continue
        starts_new = False
        if k in ("fg2", "fg3", "ft", "tov", "oreb") and (cur is None or cur["team"] != tm):
            starts_new = True
        elif k == "dreb" and (cur is None or cur["team"] != tm):
            starts_new = True
        if starts_new:
            sk = {"dreb": "dreb", "period_start": "period_start"}.get(last_kind, None)
            if k == "dreb":
                sk = "live"
            if sk is None:
                sk = last_kind
            open_poss(tm, sk, p)
            last_change = {"t": handover, "kind": last_kind}
        p["_garbage"] = bool(cur["garbage"]) if cur is not None else False
        if cur is not None:
            cur["events"] += 1
            cur["t1"] = elapsed(p["period"], p["clock"]) or cur["t1"]
            st = state[p["i"]]
            if cur.get("on0") is None:
                cur["on0"] = {t: frozenset(st[t]) for t in teams}
            cc = cur["c"][tm]                    # each team's counts inside the possession (rapm.SIDE)
            if k in SHOTS:
                cc["fga"] += 1
                cc["fg3a"] += k == "fg3"
                if p["made"]:
                    cc["fgm"] += 1
                    cc["fg3m"] += k == "fg3"
            elif k == "ft":
                cc["fta"] += 1
                cc["ftm"] += bool(p["made"])
            elif k in ("oreb", "dreb", "tov"):
                cc[k] += 1
            for t in teams:
                cur["on"][t] |= st[t]
            if k in SHOTS or k == "ft":
                if p["made"]:
                    v = 1 if k == "ft" else (3 if k == "fg3" else 2)
                    score[tm] += v
                    if tm == cur["team"]:
                        cur["pts"] += v
                if tm == cur["team"]:
                    if k == "ft":
                        cur["opp_ft"][0] += 1
                        cur["opp_ft"][1] += bool(p["made"])
                    if k == "fg3":
                        cur["opp_3"][0] += 1
                        cur["opp_3"][1] += bool(p["made"])
        if k == "oreb" and cur is not None and tm == cur["team"]:
            cur["had_oreb"] = True
        if k in SHOTS:
            te = elapsed(p["period"], p["clock"])
            since = (te - last_change["t"]) if te is not None and last_change["t"] is not None else None
            shots.append({"gid": g["gid"], "eid": p["eid"], "team": tm, "opp": other[tm], "period": p["period"],
                          "clock": p["clock"], "n": p["n"], "three": k == "fg3", "made": bool(p["made"]),
                          "x": p["x"], "y": p["y"], "src_zone": p["zone"], "fb": p["fb"], "sc": p["sc"],
                          "pot": p["pot"], "in_file": p.get("in_shotfile", False), "since_change": since,
                          "home": tm == g["home"], "ast": None, "blocked": False,
                          # the shot file's fast-break / second-chance / off-turnover flags are set on
                          # MADE shots only (measured: 0.0% of misses carry any), so they can't feed
                          # xFG; these are the same three tags from our own possession log, on every shot
                          "poss_start": cur["start"] if cur else None,
                          "after_oreb": bool(cur["had_oreb"]) if cur else False,
                          "garbage": cur["garbage"] if cur else False})
        if te_now is not None and (k == "tov" or (k in SHOTS and p["made"]) or (k == "ft" and p["made"])):
            handover = te_now
        # what kind of change of possession the next possession follows
        if k == "stl":
            last_kind = "steal"
        elif k == "dreb":
            last_kind = "dreb"
        elif k in SHOTS and p["made"]:
            last_kind = "made"
        elif k == "ft" and p["made"]:
            last_kind = "made"
        elif k == "tov":
            last_kind = "dead_tov" if last_kind != "steal" else "steal"
    if cur is not None:
        poss.append(cur)

    # ---- assists and blocks attached to shots (same team, same clock, adjacent in the feed)
    by_n = {(s["period"], s["n"]): s for s in shots}
    n_ast = linked = ft_ast = 0
    last_made = None                     # the latest made field goal in feed order
    last_ft = None                       # FIBA also credits an assist on a foul that leads to a made FT
    for p in plays:
        k = p["kind"]
        if k in SHOTS and p["made"]:
            last_made = by_n.get((p["period"], p["n"]))
            last_ft = None
        elif k == "ft" and p["made"]:
            last_ft = p
        elif k == "ast" and p["team"] in other:
            n_ast += 1
            if last_ft is not None and last_ft["team"] == p["team"] and last_ft["period"] == p["period"]:
                ft_ast += 1
                continue
            s = last_made
            if (s and s["team"] == p["team"] and s["ast"] is None and s["eid"] != p["eid"]
                    and s["period"] == p["period"]):
                s["ast"] = p["eid"]
                linked += 1
        elif k in ("fg2", "fg3", "tov", "dreb", "oreb") and p["team"] in other:
            last_made = None
            last_ft = None
        elif p["kind"] == "blkd":
            s = next((s for s in shots if s["period"] == p["period"] and s["clock"] == p["clock"] and s["eid"] == p["eid"] and not s["made"]), None)
            if s:
                s["blocked"] = True
    gate["assists"], gate["assists_linked"], gate["assists_ft"] = n_ast, linked, ft_ast

    # ---- team possessions vs the formula
    tb = {t: {k: sum(r[k] for r in box.values() if r["team"] == t) for k in BOXK} for t in teams}
    team_poss = {t: sum(1 for x in poss if x["team"] == t) for t in teams}
    est = {t: tb[t]["fga"] + 0.44 * tb[t]["fta"] - tb[t]["oreb"] - g.get("team_box", {}).get(t, {}).get("oreb", 0)
           + tb[t]["tov"] + g.get("team_box", {}).get(t, {}).get("tov", 0) for t in teams}
    gate["poss"] = team_poss
    gate["poss_est"] = {t: round(est[t], 1) for t in teams}
    gate["poss_ratio"] = round(sum(team_poss.values()) / max(1.0, sum(est.values())), 4)
    clocks = [p["clock"] for p in plays if p["clock"] is not None and p["kind"] in ACTIONS]
    gate["clocked"], gate["whole_minutes"] = len(clocks), sum(1 for c in clocks if c % 60 == 0)

    # ---- stints: maximal runs of possessions with the same ten on the floor at the possession's FIRST
    # event. (Keyed on everyone who touched it, a substitution mid-possession made six or seven a side,
    # and 21% of possessions, mostly free-throw trips scoring 149 per 100, fell out of the clean stints;
    # found by the RAPM build, Dec 2 2026.) Player possession credit still uses any event (NBA Savant).
    # seconds per possession: to the next possession's start, the last of a period to its end
    # (rapm._dur's rule: a period's first possession counts from the period's start)
    for i, x in enumerate(poss):
        nxt = poss[i + 1] if i + 1 < len(poss) else None
        prv = poss[i - 1] if i > 0 else None
        if x["t0"] is None:
            x["sec"] = 0.0
            continue
        start = x["t0"] if prv is not None and prv["period"] == x["period"] else period_start(x["period"])
        same = nxt is not None and nxt["period"] == x["period"] and nxt["t0"] is not None
        end = nxt["t0"] if same else period_start(x["period"]) + period_len(x["period"])
        x["sec"] = max(0.0, end - start)
    stints = []
    for x in poss:
        if x["events"] == 0:
            continue
        on0 = x.get("on0") or x["on"]
        key = (frozenset(on0[teams[0]]), frozenset(on0[teams[1]]))
        off = x["team"]
        if stints and stints[-1]["key"] == key:
            s = stints[-1]
        else:
            s = {"key": key, "poss": {teams[0]: 0, teams[1]: 0}, "pts": {teams[0]: 0, teams[1]: 0},
                 "garbage": 0, "n": 0, "sec": 0.0, "g": {teams[0]: [0, 0], teams[1]: [0, 0]},
                 "c": {teams[0]: defaultdict(int), teams[1]: defaultdict(int)}}
            stints.append(s)
        s["poss"][off] += 1
        s["pts"][off] += x["pts"]
        s["garbage"] += x["garbage"]
        s["n"] += 1
        s["sec"] += x["sec"]
        if x["garbage"]:
            s["g"][off][0] += 1
            s["g"][off][1] += x["pts"]
        for t in teams:
            for kk, vv in x["c"][t].items():
                s["c"][t][kk] += vv
    st_rows = []
    for s in stints:
        h, a = s["key"]
        st_rows.append({"gid": g["gid"], "home": sorted(h), "away": sorted(a), "hp": s["poss"][teams[0]],
                        "ap": s["poss"][teams[1]], "hpts": s["pts"][teams[0]], "apts": s["pts"][teams[1]],
                        "garbage": s["garbage"], "n": s["n"], "clean": len(h) == 5 and len(a) == 5,
                        "sec": round(s["sec"], 2), "hg": s["g"][teams[0]], "ag": s["g"][teams[1]],
                        "hc": dict(s["c"][teams[0]]), "ac": dict(s["c"][teams[1]])})

    # ---- garbage-time box per player (events inside flagged possessions) and garbage seconds on floor
    gbox = box_from_pbp([p for p in plays if p.get("_garbage")])
    g_secs = defaultdict(float)
    for x in poss:
        if x["garbage"] and x["t0"] is not None and x["t1"] is not None:
            for t in teams:
                for eid in x["on"][t]:
                    g_secs[eid] += max(0.0, x["t1"] - x["t0"])

    # ---- player-game rows: box + possessions on the floor + on-court team context
    rows = []
    agg = defaultdict(lambda: defaultdict(float))
    for x in poss:
        off, de = x["team"], other[x["team"]]
        for eid in x["on"][off]:
            a = agg[eid]
            a["poss"] += 1
            a["on_pts"] += x["pts"]
            a["g_poss"] += x["garbage"]
            a["g_pts"] += x["pts"] * x["garbage"]
        for eid in x["on"][de]:
            a = agg[eid]
            a["dposs"] += 1
            a["on_pts_allowed"] += x["pts"]
            a["g_dposs"] += x["garbage"]
            a["g_pts_allowed"] += x["pts"] * x["garbage"]
            a["opp_fta"] += x["opp_ft"][0]
            a["opp_ftm"] += x["opp_ft"][1]
            a["opp_3a"] += x["opp_3"][0]
            a["opp_3m"] += x["opp_3"][1]
    for eid, r in box.items():
        if r["dnp"] and not r.get("no_minutes"):
            continue
        a = agg.get(eid, {})
        if r["dnp"]:
            r = dict(r, min=missing_minutes(on_secs.get(eid, 0.0) / 60.0, tmin[r["team"]]))
        row = {k: r[k] for k in ("eid", "name", "team", "starter", "min", "pts", "fgm", "fga", "fg3m", "fg3a",
                                 "ftm", "fta", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "blka",
                                 "pf", "fd", "pm", "pir")}
        row["gid"] = g["gid"]
        row["opp"] = other[r["team"]]
        row["home"] = r["team"] == g["home"]
        row["on_secs"] = round(on_secs.get(eid, 0.0), 1)
        for k in ("poss", "dposs", "on_pts", "on_pts_allowed", "g_poss", "g_dposs", "g_pts", "g_pts_allowed",
                  "opp_fta", "opp_ftm", "opp_3a", "opp_3m"):
            row[k] = a.get(k, 0.0)
        if r["min"] is None:
            row["poss"] = row["dposs"] = None
        gb = gbox.get(eid)
        row["gt"] = {k: v for k, v in gb.items() if v} if gb else {}
        row["g_secs"] = round(g_secs.get(eid, 0.0), 1)
        rows.append(row)

    team_rows = []
    for t in teams:
        o = other[t]
        team_rows.append({"gid": g["gid"], "team": t, "opp": o, "home": t == g["home"], "neutral": g["meta"]["neutral"],
                          "pts": g["teams"][t]["score"], "opp_pts": g["teams"][o]["score"],
                          "poss": team_poss[t], "opp_poss": team_poss[o], "poss_est": est[t],
                          "garbage_poss": sum(1 for x in poss if x["team"] == t and x["garbage"]),
                          "gt": {k: sum((gbox.get(e) or {}).get(k, 0) for e in box if box[e]["team"] == t) for k in BOXK},
                          "opp_gt": {k: sum((gbox.get(e) or {}).get(k, 0) for e in box if box[e]["team"] == o) for k in BOXK},
                          "g_pts_for": sum(x["pts"] for x in poss if x["team"] == t and x["garbage"]),
                          "g_pts_against": sum(x["pts"] for x in poss if x["team"] == o and x["garbage"]),
                          "opp_garbage_poss": sum(1 for x in poss if x["team"] == o and x["garbage"]),
                          **{k: tb[t][k] for k in BOXK},
                          **{"opp_" + k: tb[o][k] for k in BOXK},
                          "team_oreb": g.get("team_box", {}).get(t, {}).get("oreb", 0),
                          "team_tov": g.get("team_box", {}).get(t, {}).get("tov", 0)})
    plog = [{"team": x["team"], "start": x["start"], "period": x["period"], "t0": x["t0"], "t1": x["t1"],
             "pts": x["pts"], "garbage": x["garbage"], "margin": x["margin"]} for x in poss]
    stuck_clock(shots, gate)
    out = {"rows": rows, "team": team_rows, "stints": st_rows, "shots": shots, "poss": plog, "gate": gate}
    if abs(gate["poss_ratio"] - 1) > POSS_OFF:
        return poss_from_box(g, out)
    return out


def stuck_clock(shots, gate):
    """Marks the shots of a game whose clock stands still between minutes (JT12_12: 10:59 on every play of a minute), as
    well as the seasons of whole minutes: how long after a change of hands a shot came cannot be told. A sound game has
    2 to 5% of its shots on the clock of another, a stuck one 50 to 100%."""
    at = Counter((s["period"], s["clock"]) for s in shots if s.get("clock") is not None)
    gate["same_clock"] = round(sum(n for n in at.values() if n > 1) / max(1, sum(at.values())), 3)
    if gate["same_clock"] >= STUCK:
        for s in shots:
            s.update(no_seconds=True, since_change=None)


def poss_from_box(g, r):
    """A game whose play-by-play cannot be cut into possessions, with possessions from its box score, as every game
    before play-by-play has them. Seen: the whole game's box lines filed under one minute (U2012_89), another game's
    plays (JTV18_10), events out of order (JT08_2). Nothing that needs the order of plays is taken from it: no
    garbage time, stint, transition or assisted shot. Its shot locations stay when its plays add up to its box."""
    known = {x["eid"]: x["min"] for x in r["rows"]}
    players = [dict(p, min=known[p["eid"]], dnp=False) if p.get("no_minutes") and known.get(p["eid"]) else p for p in g["players"]]
    b = box_only(dict(g, players=players))
    gate = r["gate"]
    gate["poss_from_box"] = True
    keep = gate["box_match"] >= 0.9 * gate["box_players"]
    b.update(gate=gate, shots=[dict(s, no_order=True, garbage=False, since_change=None, after_oreb=False, poss_start=None, ast=None)
                               for s in r["shots"]] if keep else [])
    return b


def box_only(g):
    """Box-tier games: player rows with estimated possessions (team formula × minutes share)."""
    teams = [g["home"], g["away"]]
    other = {teams[0]: teams[1], teams[1]: teams[0]}
    tb = {t: {k: sum(p[k] for p in g["players"] if p["team"] == t) for k in BOXK + ("min",)} for t in teams}
    est = {t: tb[t]["fga"] + 0.44 * tb[t]["fta"] - tb[t]["oreb"] - g.get("team_box", {}).get(t, {}).get("oreb", 0)
           + tb[t]["tov"] + g.get("team_box", {}).get(t, {}).get("tov", 0) for t in teams}
    rows = []
    for r in g["players"]:
        if r["dnp"] and not r.get("no_minutes"):
            continue
        if r["dnp"]:
            r = dict(r, min=None)                    # he played; nothing says for how long
        t = r["team"]
        share = (r["min"] or 0.0) / max(1.0, tb[t]["min"] / 5.0)
        row = {k: r[k] for k in ("eid", "name", "team", "starter", "min", "pts", "fgm", "fga", "fg3m", "fg3a",
                                 "ftm", "fta", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "blka",
                                 "pf", "fd", "pm", "pir")}
        row.update({"gid": g["gid"], "opp": other[t], "home": t == g["home"], "on_secs": (r["min"] or 0.0) * 60,
                    "poss": None if r["min"] is None else est[t] * share,
                    "dposs": None if r["min"] is None else est[other[t]] * share, "on_pts": None, "on_pts_allowed": None,
                    "g_poss": 0.0, "g_dposs": 0.0, "g_pts": 0.0, "g_pts_allowed": 0.0,
                    "opp_fta": 0.0, "opp_ftm": 0.0, "opp_3a": 0.0, "opp_3m": 0.0, "est_poss": True,
                    "gt": {}, "g_secs": 0.0})
        rows.append(row)
    team_rows = []
    for t in teams:
        o = other[t]
        team_rows.append({"gid": g["gid"], "team": t, "opp": o, "home": t == g["home"], "neutral": g["meta"]["neutral"],
                          "pts": g["teams"][t]["score"], "opp_pts": g["teams"][o]["score"],
                          "poss": est[t], "opp_poss": est[o], "poss_est": est[t], "garbage_poss": 0,
                          "gt": {}, "opp_gt": {}, "g_pts_for": 0, "g_pts_against": 0, "opp_garbage_poss": 0,
                          **{k: tb[t][k] for k in BOXK}, **{"opp_" + k: tb[o][k] for k in BOXK},
                          "team_oreb": g.get("team_box", {}).get(t, {}).get("oreb", 0),
                          "team_tov": g.get("team_box", {}).get(t, {}).get("tov", 0)})
    return {"rows": rows, "team": team_rows, "stints": [], "shots": [], "poss": [],
            "gate": {"gid": g["gid"], "has_pbp": False}}
