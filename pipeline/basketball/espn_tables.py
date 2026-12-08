"""
espn_tables.py — rebuild the NBA's own stat tables from ESPN box scores and play-by-play.

The engine asks for tables by nba_api endpoint name and parameters (savant_engine.call). For
the season in progress the cloud refresh answers those requests from here instead of
stats.nba.com, with the same column names, so nothing downstream changes.

What can be rebuilt (everything that is counted from a box score or the play-by-play):
    LeagueDashPlayerStats   Base / Advanced / Scoring, Totals, any LastNGames
    LeagueDashTeamStats     Base / Advanced / Opponent / Four Factors, Totals
    LeagueGameLog (teams), PlayerGameLogs
    TeamPlayerOnOffSummary, TeamPlayerOnOffDetails (Advanced / Opponent)
    LeagueDashLineups       5- and 2-man units, Advanced / Opponent, per team
    ShotChartDetail         per team, with the NBA's LOC_X / LOC_Y units
    LeagueDashTeamShotLocations  By Zone, Base / Opponent
What can't (the NBA's camera tracking, Synergy and hustle charting have no public twin):
    LeagueDashPtStats, LeagueDashPlayerPtShot, LeagueDashPtDefend, LeagueHustleStatsPlayer,
    GravityLeaders, SynergyPlayTypes, LeagueSeasonMatchups — see espn_shim.UNAVAILABLE.

Lineups are reconstructed from substitutions: the five who start each period are the players
whose first appearance in that period is anything but entering the game, topped up from the
five who ended the previous period. Every possession, stat and second is credited to the units
on the floor when it happened.
"""
import math
import re
from collections import defaultdict

import pandas as pd

from espn_source import nba_abbr  # noqa: F401  (re-exported for the shim)

# End of a period: does a possession that hadn't produced a shot, free throw or turnover yet
# count? The NBA counts it (checked against its own team possessions, 2026-27).
END_PERIOD_COUNTS_IDLE = True
IDLE_MIN_SECONDS = 4.0

PERIOD_SECONDS = lambda p: 720.0 if p <= 4 else 300.0  # noqa: E731

# ESPN play type ids
FT_IDS = {97, 98, 99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 157, 165, 166}
FT_TECH_IDS = {103}
# The free throws after which the ball changes hands if the last one is made.
FT_LAST = {97: True, 99: True, 102: True}
# Flagrant and clear-path free throws: the shooting team keeps the ball afterwards.
FT_KEEP_BALL = {104, 105, 106, 107, 108, 157, 165, 166}
OREB_ID, DREB_ID = 156, 155
OFFENSIVE_FOUL_IDS = {42, 24}   # "Offensive Foul", "Offensive Charge" (the turnover is logged separately)
SUB_ID = 584
JUMPBALL_ID = 615
# Plays that can name a man on the bench: a technical foul, a double technical, an ejection. They do not put him
# on the floor (B15, Dec 2026: Robert Williams III's technical from POR's bench at 11:04 of the 4th, Mar 23 2026,
# 401810900, made him a starter of the quarter, 12 minutes he never played, and kept out Yang Hansen's 9).
BENCH_IDS = {35, 30, 517}
END_PERIOD_IDS = {412, 402}


def is_turnover(tid):
    return tid is not None and 62 <= int(tid) <= 90


# End-of-quarter heaves: logged by ESPN, but not field-goal attempts in the NBA's books
# (they don't count against a shooter since 2025-26), so they are left out entirely.
HEAVE_IDS = {282}


def is_heave(p):
    return int(p["tid"] or 0) in HEAVE_IDS and not p["scoring"]


def is_fg(p):
    return p["shooting"] and int(p["tid"] or 0) not in FT_IDS and not is_heave(p)


def is_ft(p):
    return int(p["tid"] or 0) in FT_IDS


def shot_distance(text):
    m = re.search(r"(\d+)-foot", text or "")
    return int(m.group(1)) if m else None


# --------------------------------------------------------------------------------------
# One game: lineups, stints, possessions, shots
# --------------------------------------------------------------------------------------
class Tally(dict):
    """Counting stats for one side over a stretch of play."""
    KEYS = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov",
            "stl", "blk", "pf", "poss", "poss_any", "fga_paint", "fgm_paint", "ofoul", "heave")

    def __init__(self):
        super().__init__({k: 0.0 for k in self.KEYS})

    def add(self, other, sign=1.0):
        for k in self.KEYS:
            self[k] += sign * other[k]


class Stint:
    __slots__ = ("period", "start", "end", "on", "t", "box", "shots")

    def __init__(self, period, start, on):
        self.period, self.start, self.end = period, start, start
        self.on = {t: frozenset(s) for t, s in on.items()}   # team -> five espn ids
        self.t = {t: Tally() for t in on}                     # team -> tally (that team's offense/stats)
        self.box = {}                                         # espn id -> his own counts in this stint
        self.shots = []                                       # indexes into parse_game's shots

    @property
    def seconds(self):
        return max(0.0, self.start - self.end)


def _starters_for_period(plays, period, team_of, prev_end, box_starters):
    """The five each team started the period with."""
    first = {}  # espn id -> "in" | "other"
    for p in plays:
        if p["period"] != period or int(p["tid"] or 0) in BENCH_IDS:
            continue
        ids = [a for a in p["ath"] if a in team_of]
        if int(p["tid"] or 0) == SUB_ID and len(ids) >= 2:
            first.setdefault(ids[0], "in")
            first.setdefault(ids[1], "other")
        elif int(p["tid"] or 0) == JUMPBALL_ID:
            for a in ids[:2]:   # the two jumpers are on the floor; the tip-receiver is too
                first.setdefault(a, "other")
            for a in ids[2:]:
                first.setdefault(a, "other")
        else:
            for a in ids:
                first.setdefault(a, "other")
    out = {}
    for team in prev_end:
        if period == 1 and len(box_starters.get(team, ())) == 5:
            out[team] = set(box_starters[team])
            continue
        cand = [a for a, k in first.items() if k == "other" and team_of[a] == team]
        five = list(dict.fromkeys(cand))[:5]
        if len(five) < 5:
            # sorted: prev_end holds sets, and a set's order changes with each process's hash seed, so
            # an ambiguous top-up picked a different man run to run and a refresh's minutes moved with
            # nothing new in the data (found by the Data Room's byte-identity check, Nov 2026)
            for a in sorted(prev_end[team]):
                if a not in five and first.get(a) != "in":
                    five.append(a)
                if len(five) == 5:
                    break
        out[team] = set(five[:5])
    return out


def _who_came_in(rest, team, on, tout, team_of):
    """For a substitution whose incoming man is already on: what the period's later plays (`rest`) say
    happened. ("in", a): a teammate acts while not on, before a substitution brings him in, so he is the
    one who came in. ("phantom", None): the man said to go out acts or is taken out again first, so he
    never left. None: the plays don't say."""
    seen_in = set()
    for p in rest:
        if int(p.get("tid") or 0) in BENCH_IDS:
            continue
        ids = [a for a in (p.get("ath") or []) if team_of.get(a) == team]
        if int(p.get("tid") or 0) == SUB_ID:
            if len(ids) >= 2 and ids[1] == tout:
                return ("phantom", None)
            if ids:
                seen_in.add(ids[0])
            continue
        for a in ids:
            if a == tout:
                return ("phantom", None)
            if a not in on and a not in seen_in:
                return ("in", a)
    return None


def _shot_value(p):
    """2 or 3 for a field goal the feed gives no value (ESPN's 2021-22 season: pointsAttempted = 0 on every
    shot). The text first ("three point"); a made shot's points; for a miss, where it was taken, from the
    coordinates (beyond 23.75 ft, or 22 ft in a corner). Until Dec 2026 only the text was read, and a
    three it didn't name ("27-foot running pullup jump shot") counted as a two: 2021-22's threes were 9%
    short of ESPN's own box (B17). Over 60 games of 2021-22: 4,365 threes against the box's 4,359; the
    text alone gave 3,974."""
    if "three point" in (p.get("text") or "").lower():
        return 3
    if p.get("scoring") and p.get("value") in (2, 3):
        return int(p["value"])
    xy = shot_xy(p)
    if xy:
        lx, ly = xy
        if (abs(lx) >= 220 and ly <= 92.5) or (lx * lx + ly * ly) ** 0.5 >= 237.5:
            return 3
    return 2


def _one_sub(on_t, tin, tout, rest, team, team_of):
    """One substitution applied to a team's five (a set), as the feed says it, with one repair (B13, Dec
    2026): when the man said to come in is already on (DAL at SAS, Oct 24 2026: "Daniel Gafford enters
    the game for Naji Marshall", Gafford having jumped the tip), the period's later plays decide, by
    _who_came_in: the teammate who then acts while not on came in instead, or the substitution never
    happened (Marshall played on until he was taken out at 3:09)."""
    if tin in on_t and tout in on_t:
        said = _who_came_in(rest, team, on_t, tout, team_of)
        if said and said[0] == "phantom":
            return on_t
        if said:
            tin = said[1]
    if tout in on_t or tin not in on_t:
        on_t = (on_t - {tout}) | {tin}
        if len(on_t) > 5:
            # keep the man coming in and drop by id, not by the set's hash order (which changes run to run:
            # see _starters_for_period)
            on_t = {tin} | set(sorted(on_t - {tin})[:4])
    return on_t


def chronological(g):
    """The game's plays in time order, without the scoring plays ESPN logged twice.

    Time order: ESPN's sequence numbers are mostly in order, but late corrections (often
    substitutions) are appended with a higher sequence number and an earlier clock. Sort by period
    and clock; the sort is stable, so events at the same clock keep their logged order (a
    substitution between two free throws stays between them).

    Logged twice (B48, Dec 2026): a scoring play repeating an earlier one by the same team in the
    same period at the same running score, and either
      * a field goal by the same shooter within 5 seconds (ESPN re-logs a basket with a corrected
        distance: Edwards' "10-foot" then "8-foot" floater, MIN-DEN Nov 15 2025, 401810087), or
      * a numbered free throw ("1 of 2") with the same text, play type and clock.
    The running score alone is not enough: old feeds update it after a pair of free throws, so
    "1 of 2" and "2 of 2" share it, and two technical free throws can too. Measured over eight
    seasons (2002-03 to 2026-27) against each game's final score: the rule fires in 13 games, and
    every game it changes whose play-by-play is otherwise whole then adds up to the final; looser
    keys (text alone, or shooter and score without the clock) dropped real free throws in 2016-17
    and 2021-22. 401810087's stints had given both teams four points over the final.
    """
    seen_ft, seen_fg, keep = set(), [], []
    for p in g["plays"]:
        if not p["period"]:
            continue
        if p.get("scoring") and p.get("score_home") is not None and p.get("score_away") is not None:
            score = (p["score_home"], p["score_away"])
            if is_ft(p):
                text = (p.get("text") or "").strip().lower()
                if " of " in text:
                    k = (p.get("team"), p["period"], score, p["clock"], p.get("tid"), text)
                    if k in seen_ft:
                        continue
                    seen_ft.add(k)
            elif is_fg(p):
                shooter = (p.get("ath") or [None])[0]
                k = (p.get("team"), p["period"], score, shooter)
                if any(k == q[0] and abs(p["clock"] - q[1]) <= 5 for q in seen_fg):
                    continue
                seen_fg.append((k, p["clock"]))
        keep.append(p)
    return sorted(keep, key=lambda p: (p["period"], -p["clock"]))


def parse_game(g):
    """Stints, per-player seconds and possessions, and shots for one normalized ESPN game.

    Possessions are counted twice over, the way the NBA does:
      * once per team (`Tally["poss"]`, credited to the stint the possession ends in), which
        adds up to the team's possessions;
      * once per player and per unit: a possession counts for every player, and every lineup,
        that was on the floor for any part of it (`pcred`, `Tally["poss_any"]`). A substitution
        in the middle of a possession credits both sides of it, which is why the NBA's player
        possessions add up to a little more than five times the team's.
    """
    home, away = g["home"], g["away"]
    teams = (home, away)
    opp = {home: away, away: home}
    # ESPN's 2021-22 feed has pointsAttempted = 0 on every shot, which reads every three as a two.
    # The text still says what it was.
    for p in g["plays"]:
        if not p["pts_att"] and is_fg(p):
            p["pts_att"] = _shot_value(p)
    team_of = {p["eid"]: p["team"] for p in g["players"]}
    # B13 (Dec 2026): ESPN's box score sometimes leaves out a man who played (22 games of 2025-26: Lachlan
    # Olbrich, CHI, Jan 7 2026, 16 minutes). His substitutions were then dropped as incomplete, the man he
    # replaced stayed "on", and when that man really came back the lineup fell to four. A substitution
    # names the team making it, so both of its players are that team's.
    for p in g["plays"]:
        if int(p.get("tid") or 0) == SUB_ID and p.get("team") in (g["home"], g["away"]):
            for a in (p.get("ath") or [])[:2]:
                if a and a not in team_of:
                    team_of[a] = p["team"]
    box_starters = defaultdict(list)
    for p in g["players"]:
        if p["starter"]:
            box_starters[p["team"]].append(p["eid"])
    plays = chronological(g)
    periods = sorted({p["period"] for p in plays})

    stints, shots = [], []

    def bump(eid, key, n=1):
        """His own count in the stint in progress: With/Without splits a player's box by stint."""
        if eid is not None:
            box = stints[-1].box.setdefault(eid, {})
            box[key] = box.get(key, 0) + n

    pcred = defaultdict(lambda: [0.0, 0.0])      # espn id -> [offensive poss, defensive poss]
    ptal = defaultdict(lambda: {"team": Tally(), "opp": Tally()})   # by possession (see _flush)
    pall = defaultdict(lambda: [0.0, 0.0])       # possessions he was on the floor for throughout
    prev_end = {t: set(box_starters.get(t, [])) for t in teams}
    for period in periods:
        on = {t: set(v) for t, v in _starters_for_period(plays, period, team_of, prev_end, box_starters).items()}
        cur = Stint(period, PERIOD_SECONDS(period), on)
        stints.append(cur)
        # in_poss / stints: who (and which units) were on the floor at some event of the
        # possession in progress. Filled at events, not at substitutions, so a player subbed
        # out at a dead ball before anything happened gets no credit for it.
        st = {"offense": None, "open": False, "last_end": PERIOD_SECONDS(period),
              "in_poss": {t: set() for t in teams}, "stints": [], "undo": None,
              "buf": {t: Tally() for t in teams}, "in_all": {t: None for t in teams}}

        def touch(st=st):
            c = stints[-1]
            for t in teams:
                st["in_poss"][t] |= c.on[t]
                st["in_all"][t] = set(c.on[t]) if st["in_all"][t] is None else (st["in_all"][t] & c.on[t])
            if not st["stints"] or st["stints"][-1] is not c:
                st["stints"].append(c)

        def end_possession(team, clock, st=st):
            """`team`'s possession ends now."""
            other = opp[team]
            touch()
            nonlocal_cur = st["stints"][-1]
            nonlocal_cur.t[team]["poss"] += 1
            rec = {"team": team, "stint": nonlocal_cur, "players": {t: set(v) for t, v in st["in_poss"].items()},
                   "stints": list(dict.fromkeys(st["stints"]))}
            for a in rec["players"][team]:
                pcred[a][0] += 1
            for a in rec["players"][other]:
                pcred[a][1] += 1
            rec["all"] = {t: set(st["in_all"][t] or ()) for t in teams}
            for a in rec["all"][team]:
                pall[a][0] += 1
            for a in rec["all"][other]:
                pall[a][1] += 1
            for s_ in rec["stints"]:
                s_.t[team]["poss_any"] += 1
            _flush(st, rec["players"])
            st["undo"] = rec
            st["last_end"] = clock
            st["offense"] = other
            st["open"] = False
            st["in_poss"] = {t: set() for t in teams}
            st["in_all"] = {t: None for t in teams}
            st["stints"] = []

        def undo_end(st=st):
            """An and-one: the make didn't end the possession after all."""
            rec = st["undo"]
            if not rec:
                return
            team = rec["team"]
            rec["stint"].t[team]["poss"] -= 1
            for a in rec["players"][team]:
                pcred[a][0] -= 1
            for a in rec["players"][opp[team]]:
                pcred[a][1] -= 1
            for a in rec["all"][team]:
                pall[a][0] -= 1
            for a in rec["all"][opp[team]]:
                pall[a][1] -= 1
            for s_ in rec["stints"]:
                s_.t[team]["poss_any"] -= 1
            for t in teams:
                st["in_poss"][t] |= rec["players"][t]
                st["in_all"][t] = rec["all"][t] if st["in_all"][t] is None else (st["in_all"][t] & rec["all"][t])
            st["stints"] = list(dict.fromkeys(rec["stints"] + st["stints"]))
            st["offense"] = team
            st["open"] = True
            st["undo"] = None

        pending_and1 = None
        ft_nonfinal_miss = False
        # Running position of the last flush: everything in stints[k:] beyond `base` (the
        # k-th stint's tallies at that moment) has not been credited to anyone yet.
        snap = {"k": len(stints) - 1, "base": {t: Tally() for t in teams}}

        def _flush(st, players, snap=snap):
            """Credit everything since the last flush to every player on the floor for it."""
            k = snap["k"]
            for t in teams:
                delta = Tally()
                for s_ in stints[k:]:
                    delta.add(s_.t[t])
                delta.add(snap["base"][t], -1)
                for a in players[t]:
                    ptal[a]["team"].add(delta)
                for a in players[opp[t]]:
                    ptal[a]["opp"].add(delta)
            snap["k"] = len(stints) - 1
            snap["base"] = {t: _copy(stints[-1].t[t]) for t in teams}

        pplays = [x for x in plays if x["period"] == period]
        batched = set()                 # substitution plays already applied as part of a batch
        for pi, p in enumerate(pplays):
            tid = int(p["tid"] or 0)
            clock = p["clock"]
            team = p["team"]
            if tid == SUB_ID:
                if pi in batched:
                    continue
                # B13 (Dec 2026): substitutions back to back at one clock are one change. Each player's last
                # mention decides (in or out), so a run ESPN corrects as it goes ("Tate for Durant", "Durant
                # for Sengun", "Durant for Tate": HOU, Jan 26 2026, 0:15 of the 4th) nets to what happened.
                # Only a team whose batch doesn't come out at five is taken one substitution at a time,
                # with the repair in _one_sub.
                k = pi
                while k < len(pplays) and int(pplays[k]["tid"] or 0) == SUB_ID and pplays[k]["clock"] == clock:
                    batched.add(k)
                    k += 1
                new = {t: set(v) for t, v in on.items()}
                for t in sorted(on):
                    subs = []
                    for q in pplays[pi:k]:
                        ids = [a for a in q["ath"] if a in team_of]
                        if q["team"] == t and len(ids) >= 2:
                            subs.append((ids[0], ids[1]))
                    if not subs:
                        continue
                    last = {}
                    for tin, tout in subs:
                        last[tout] = "out"
                        last[tin] = "in"
                    net = (on[t] - {a for a, v in last.items() if v == "out"}) | {a for a, v in last.items() if v == "in"}
                    if len(net) == 5:
                        new[t] = net
                        continue
                    cur_t = set(on[t])
                    for tin, tout in subs:
                        cur_t = _one_sub(cur_t, tin, tout, pplays[k:], t, team_of)
                    new[t] = cur_t
                if any(new[t] != on[t] for t in on):
                    on = new
                    cur.end = clock
                    cur = Stint(period, clock, on)
                    stints.append(cur)
                continue
            cur.end = clock
            if tid not in END_PERIOD_IDS and team in teams:
                touch()
            if is_heave(p):
                if team in teams:
                    cur.t[team]["heave"] += 1
                    # out of the team's shooting tallies, but it is on his box line
                    shooter, three = (p["ath"] or [None])[0], (p["pts_att"] or 0) == 3
                    bump(shooter, "fga")
                    bump(shooter, "fg3a", int(three))
                    if p["scoring"]:
                        bump(shooter, "fgm")
                        bump(shooter, "fg3m", int(three))
                        bump(shooter, "pts", p["value"] or (3 if three else 2))
                continue
            if tid in END_PERIOD_IDS:
                off = st["offense"]
                if off and (st["open"] or (END_PERIOD_COUNTS_IDLE and st["last_end"] > IDLE_MIN_SECONDS)):
                    end_possession(off, clock)
                continue
            if team not in teams:
                continue
            t = cur.t[team]
            other = opp[team]
            ath = p["ath"]
            if is_fg(p):
                three = (p["pts_att"] or 0) == 3
                made = p["scoring"]
                paint = _in_paint(p)
                t["fga"] += 1
                t["fg3a"] += three
                t["fga_paint"] += paint
                assisted = None
                shooter = ath[0] if ath else None
                bump(shooter, "fga")
                bump(shooter, "fg3a", int(three))
                if made:
                    t["fgm"] += 1
                    t["fg3m"] += three
                    t["pts"] += p["value"] or (3 if three else 2)
                    t["fgm_paint"] += paint
                    bump(shooter, "fgm")
                    bump(shooter, "fg3m", int(three))
                    bump(shooter, "pts", p["value"] or (3 if three else 2))
                    if len(ath) > 1 and team_of.get(ath[1]) == team:
                        t["ast"] += 1
                        assisted = ath[1]
                        bump(assisted, "ast")
                    st["offense"] = team
                    end_possession(team, clock)
                    pending_and1 = (team, clock)
                else:
                    blocker = next((a for a in ath[1:] if team_of.get(a) == other), None)
                    if blocker:
                        cur.t[other]["blk"] += 1
                        bump(blocker, "blk")
                    st["offense"] = team
                    st["open"] = True
                    pending_and1 = None
                ft_nonfinal_miss = False
                cur.shots.append(len(shots))
                shots.append({"eid": ath[0] if ath else None, "team": team, "period": period, "clock": clock,
                              "made": bool(made), "three": three, "dist": shot_distance(p["text"]),
                              "x": p["x"], "y": p["y"], "action": p["type"], "seq": p["seq"],
                              "assisted": assisted, "paint": paint,
                              "blocked": (not made) and any(team_of.get(a) == other for a in ath[1:])})
            elif is_ft(p):
                made = p["scoring"]
                t["fta"] += 1
                bump(ath[0] if ath else None, "fta")
                if made:
                    t["ftm"] += 1
                    t["pts"] += 1
                    bump(ath[0] if ath else None, "ftm")
                    bump(ath[0] if ath else None, "pts")
                if tid in FT_TECH_IDS:
                    continue
                if tid == 97 and pending_and1 and pending_and1[0] == team and abs(pending_and1[1] - clock) < 0.01:
                    undo_end()
                pending_and1 = None
                if tid in FT_KEEP_BALL:
                    st["offense"], st["open"] = team, True
                    ft_nonfinal_miss = False
                elif FT_LAST.get(tid, False):
                    ft_nonfinal_miss = False
                    st["offense"] = team
                    if made:
                        end_possession(team, clock)
                    else:
                        st["open"] = True
                else:
                    st["offense"], st["open"] = team, True
                    ft_nonfinal_miss = not made
            elif tid == OREB_ID:
                if ft_nonfinal_miss:          # dead-ball team rebound between free throws
                    ft_nonfinal_miss = False
                    continue
                t["oreb"] += 1
                bump(ath[0] if ath else None, "oreb")
                st["offense"], st["open"] = team, True
            elif tid == DREB_ID:
                if ft_nonfinal_miss:
                    ft_nonfinal_miss = False
                    continue
                t["dreb"] += 1
                bump(ath[0] if ath else None, "dreb")
                pending_and1 = None
                if st["offense"] == other:
                    end_possession(other, clock)
                st["offense"] = team
            elif is_turnover(tid):
                t["tov"] += 1
                if ath and team_of.get(ath[0]) == team:
                    bump(ath[0], "tov")
                stealer = next((a for a in ath[1:] if team_of.get(a) == other), None)
                if stealer:
                    cur.t[other]["stl"] += 1
                    bump(stealer, "stl")
                pending_and1 = None
                st["offense"] = team
                end_possession(team, clock)
            elif tid == JUMPBALL_ID:
                st["offense"], st["open"] = team, False
            else:
                if "foul" in (p["type"] or "").lower() and ath and team_of.get(ath[0]) == team:
                    t["pf"] += 1
                    if "technical" not in p["type"].lower():
                        bump(ath[0], "pf")
                if tid in OFFENSIVE_FOUL_IDS:
                    t["ofoul"] += 1
        cur.end = 0.0
        # whatever is left at the end of the period goes to whoever was on the floor for it
        touch()
        _flush(st, st["in_poss"])
        prev_end = {k: set(v) for k, v in on.items()}

    sec = defaultdict(float)
    for s in stints:
        for team, five in s.on.items():
            for a in five:
                sec[a] += s.seconds
    return {"stints": stints, "shots": shots, "seconds": dict(sec), "team_of": team_of,
            "pcred": {k: tuple(v) for k, v in pcred.items()}, "ptal": dict(ptal),
            "pall": {k: tuple(v) for k, v in pall.items()}}


def _copy(t):
    c = Tally()
    c.add(t)
    return c


def _sum_tallies(stints, team):
    out = Tally()
    for s_ in stints:
        if team in s_.t:
            out.add(s_.t[team])
    return out


def _in_paint(p):
    """The NBA paint: 16 ft wide, 19 ft from the baseline. ESPN gives feet, x across the court
    (0-50, hoop at 25), y up the court from the baseline end of the hoop (see shot_xy)."""
    xy = shot_xy(p)
    if xy is None:
        d = shot_distance(p["text"])
        return 1 if (d is not None and d <= 8 and (p["pts_att"] or 0) == 2) else 0
    lx, ly = xy
    return 1 if (abs(lx) <= 80 and ly <= 142.5 and (p["pts_att"] or 0) == 2) else 0


# ESPN shot coordinates: feet, x 0-50 across the floor, y measured from the hoop end.
# Converted to the NBA's shot-chart units (tenths of a foot, hoop at 0,0, y up the floor).
ESPN_Y_OFFSET = 0.3   # ESPN rounds the depth up to a whole foot; 0.3 ft centres it on the NBA's LOC_Y (2026-27 check)


def shot_xy(p):
    x, y = p.get("x"), p.get("y")
    if x is None or y is None:
        return None
    return (x - 25.0) * 10.0, (y - ESPN_Y_OFFSET) * 10.0


# --------------------------------------------------------------------------------------
# The season: everything the shim needs, indexed by NBA ids
# --------------------------------------------------------------------------------------
class SeasonTables:
    def __init__(self, season, games, idmap, team_ids, names=None, log=print):
        """games: normalized ESPN games (espn_source). idmap: espn athlete id -> NBA person id.
        team_ids: NBA abbreviation -> NBA team id. names: NBA id -> display name."""
        self.season = season
        self.games = games
        self.idmap = idmap
        self.team_ids = team_ids
        self.names = names or {}
        self.log = log
        self.parsed = []
        self.unmapped = set()
        for g in games:
            pg = parse_game(g)
            pg["g"] = g
            self.parsed.append(pg)
        self._player_games = None

    # ---- ids ----
    def nid(self, eid):
        n = self.idmap.get(str(eid))
        if n is None:
            self.unmapped.add(str(eid))
        return n

    # ---- per player-game box ----
    def player_games(self):
        """One row per player per game played (seconds > 0 or any box stat)."""
        if self._player_games is not None:
            return self._player_games
        rows = []
        for pg in self.parsed:
            g = pg["g"]
            res = _result(g)
            # his shots blocked: the shooter of a missed shot with a blocker from the other team on the play
            # (the NBA's BLKA). Fouls drawn (PFD) are not here: ESPN's feed names only the player who fouled.
            blka = defaultdict(int)
            for sh in pg["shots"]:
                if sh.get("blocked") and sh["eid"] is not None:
                    blka[sh["eid"]] += 1
            for b in g["players"]:
                if b["dnp"]:
                    continue
                pid = self.nid(b["eid"])
                if pid is None:
                    continue
                secs = pg["seconds"].get(b["eid"], 0.0)
                mins = secs / 60.0 if secs > 0 else b["min"]
                if mins <= 0 and not any(b[k] for k in ("pts", "fga", "fta", "reb", "ast", "tov", "pf")):
                    continue
                team = b["team"]
                oppt = g["away"] if team == g["home"] else g["home"]
                rows.append(dict(
                    PLAYER_ID=pid, PLAYER_NAME=self.names.get(pid, b["name"]), ESPN_ID=b["eid"],
                    TEAM_ABBREVIATION=team, TEAM_ID=self.team_ids.get(team, 0), OPP=oppt,
                    GAME_ID=str(g["gid"]), GAME_DATE=g["date"], WL=res.get(team, ""),
                    HOME=team == g["home"], MIN=mins, FGM=b["fgm"], FGA=b["fga"], FG3M=b["fg3m"],
                    FG3A=b["fg3a"], FTM=b["ftm"], FTA=b["fta"], OREB=b["oreb"], DREB=b["dreb"],
                    REB=b["reb"], AST=b["ast"], TOV=b["tov"], STL=b["stl"], BLK=b["blk"],
                    PF=b["pf"], PTS=b["pts"], PLUS_MINUS=b["pm"], BLKA=blka.get(b["eid"], 0)))
        df = pd.DataFrame(rows)
        if len(df):
            dd = (df[["PTS", "REB", "AST", "STL", "BLK"]] >= 10).sum(axis=1)
            df["DD2"] = (dd >= 2).astype(int)
            df["TD3"] = (dd >= 3).astype(int)
        self._player_games = df
        return df

    def team_games(self):
        """One row per team per game, with the team's and the opponent's tallies and seconds."""
        rows = []
        for pg in self.parsed:
            g = pg["g"]
            res = _result(g)
            tot = {t: Tally() for t in (g["home"], g["away"])}
            secs = 0.0
            for s in pg["stints"]:
                secs += s.seconds
                for t, tl in s.t.items():
                    tot[t].add(tl)
            # Box totals are authoritative for counting stats; the play-by-play supplies
            # possessions and the paint.
            box = defaultdict(lambda: defaultdict(float))
            for b in g["players"]:
                if b["dnp"]:
                    continue
                for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast",
                          "tov", "stl", "blk", "pf"):
                    box[b["team"]][k] += b[k]
            for t in (g["home"], g["away"]):
                o = g["away"] if t == g["home"] else g["home"]
                row = dict(TEAM=t, OPP=o, GAME_ID=str(g["gid"]), GAME_DATE=g["date"], WL=res.get(t, ""),
                           SECONDS=secs, POSS=tot[t]["poss"], OPP_POSS=tot[o]["poss"],
                           FGA_PAINT=tot[t]["fga_paint"], FGM_PAINT=tot[t]["fgm_paint"])
                for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast",
                          "tov", "stl", "blk", "pf"):
                    row[k.upper()] = box[t][k] if box[t] else tot[t][k]
                    row["OPP_" + k.upper()] = box[o][k] if box[o] else tot[o][k]
                # team turnovers (shot clock etc.) aren't in a player's box line
                row["TOV"] = max(row["TOV"], tot[t]["tov"])
                row["OPP_TOV"] = max(row["OPP_TOV"], tot[o]["tov"])
                rows.append(row)
        return pd.DataFrame(rows)

    # ---- window helpers ----
    def _window_games(self, last_n):
        """{team: set(game ids)} — the team's last N games (None = all)."""
        tg = self.team_games()
        out = {}
        for t, df in tg.groupby("TEAM"):
            ids = list(df.sort_values(["GAME_DATE", "GAME_ID"])["GAME_ID"])
            out[t] = set(ids if not last_n else ids[-int(last_n):])
        return out

    def _player_window(self, last_n):
        pgm = self.player_games()
        if not last_n or not len(pgm):
            return pgm
        # The player's own last N games.
        pgm = pgm.sort_values(["GAME_DATE", "GAME_ID"])
        return pgm.groupby("PLAYER_ID", group_keys=False).tail(int(last_n))

    # ---- on-court sums per player ----
    def oncourt(self, games_filter=None):
        """{(pid, team): {"sec", "team": Tally, "opp": Tally}} summed over stints."""
        acc = {}
        for pg in self.parsed:
            g = pg["g"]
            gid = str(g["gid"])
            for s in pg["stints"]:
                for team, five in s.on.items():
                    if games_filter is not None and gid not in games_filter.get(("*", None), set()) \
                            and gid not in games_filter.get(team, set()):
                        continue
                    o = g["away"] if team == g["home"] else g["home"]
                    for a in five:
                        pid = self.idmap.get(str(a))
                        if pid is None:
                            continue
                        k = (pid, team)
                        if k not in acc:
                            acc[k] = {"sec": 0.0, "team": Tally(), "opp": Tally(), "games": set()}
                        acc[k]["sec"] += s.seconds
                        acc[k]["team"].add(s.t[team])
                        acc[k]["opp"].add(s.t[o])
                        acc[k]["games"].add(gid)
        return acc

    def team_totals(self):
        tg = self.team_games()
        return tg


def _result(g):
    """{team: "W"/"L"} from the box totals."""
    pts = defaultdict(float)
    for b in g["players"]:
        if not b["dnp"]:
            pts[b["team"]] += b["pts"]
    h, a = g["home"], g["away"]
    if pts[h] == pts[a]:
        return {}
    return {h: "W" if pts[h] > pts[a] else "L", a: "W" if pts[a] > pts[h] else "L"}


def safe_div(a, b):
    return a / b if b else 0.0


def isnan(x):
    return x is None or (isinstance(x, float) and math.isnan(x))
