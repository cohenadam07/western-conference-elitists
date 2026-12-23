"""
gamefile.py — one ESPN game, read for a coach: who was on the floor every second, every
possession and what started it, every timeout, challenge, foul in trouble and late-game call,
each team's box line and shot diet by zone, and the game's own context (officials, venue,
betting line, win probability, garbage time).

    game(g) -> dict (see KEYS at the bottom), from a game normalized by espn_source and
               cached by espn_games (the `extra` block is this build's own)

Lineups and stints come from espn_tables.parse_game, the same parser the NBA Savant
cloud refresh uses, so the seconds and possessions here reconcile with the player cards.
Possessions are counted again here on the same rules (a made shot, a defensive rebound, a
turnover or a made final free throw ends one), because this file needs to know what STARTED
each possession (a timeout, a steal, a defensive rebound, a made basket, a dead ball) and
what happened inside it, which parse_game has no reason to keep.

Definitions used by the modules (all configurable in CFG):
  timeout              type 16 (full), 17 (20-second), 581 (official, not charged to a coach)
  challenge            type 213 announces one; 214 (upheld), 215 (overturned), 216 (stands),
                       277 (sent to the replay centre) give the result. 2019-20 on.
  opponent run         unanswered opponent points since the team last scored, at the moment
                       of the timeout
  after-timeout        the first possession after a team's timeout, whoever has the ball
  foul trouble         2 fouls in the 1st quarter, 3 in the 1st half, 4 in the 3rd, 5 any time
  clutch               last five minutes of the 4th or overtime, margin within five
  garbage time         the rule in CFG["garbage"]: the first moment the lead is at least
                       20 with 6:00 left, 25 with 9:00 left, 30 any time in the 4th, or 15
                       with 2:00 left; it stays garbage time afterwards
  fouling up three     the defence leads by exactly three with 24 seconds or less in the 4th
                       or overtime and the offence has the ball: did it foul before a shot?
  two-for-one          a possession ended by a shot with 28 to 40 seconds left in a period
                       after which the same team had another possession in that period
"""
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

import espn_tables as T  # noqa: E402
import misnamed as MN  # noqa: E402
import teams as TM  # noqa: E402

NICKNAMES = {"Hawks": "ATL", "Celtics": "BOS", "Nets": "BKN", "Hornets": "CHA", "Bulls": "CHI", "Cavaliers": "CLE", "Mavericks": "DAL",
             "Nuggets": "DEN", "Pistons": "DET", "Warriors": "GSW", "Rockets": "HOU", "Pacers": "IND", "Clippers": "LAC", "Lakers": "LAL",
             "Grizzlies": "MEM", "Heat": "MIA", "Bucks": "MIL", "Timberwolves": "MIN", "Pelicans": "NOP", "Knicks": "NYK", "Thunder": "OKC",
             "Magic": "ORL", "76ers": "PHI", "Suns": "PHX", "Trail Blazers": "POR", "Kings": "SAC", "Spurs": "SAS", "Raptors": "TOR",
             "Jazz": "UTA", "Wizards": "WAS"}

CFG = {
    "garbage": [(20, 360), (25, 540), (30, 720), (15, 120)],   # (lead, seconds left in the 4th)
    "garbage_exit": 10,              # once in garbage time, a lead under this ends it
    "clutch_sec": 300, "clutch_margin": 5,
    "run_min": 6,                    # an opponent run worth a timeout decision starts here
    "ato_next": 5,                   # possessions counted after a timeout (each side)
    "two_for_one": (28.0, 40.0),
    "foul_up3_sec": 24.0,
    "late_sec": 120.0,               # "late game" for timeouts to advance the ball and chase fouls
}

TIMEOUT_FULL, TIMEOUT_SHORT, TIMEOUT_OFFICIAL = 16, 17, 581
CHALLENGE_CALL = 213
CHALLENGE_RESULT = {214: "supported", 215: "overturned", 216: "stands"}
# 277 "COACH'S CHALLENGE (CALL REPLAYCENTER)" (from 2022-23) is not a coach's challenge: it never carries a
# result or a timeout, and counted as one it gives 20-25 team-games a season three challenges, or a second
# after a failed first, which the rules haven't allowed since 2023-24 (B14, Dec 2026). It is left out.
REPLAYCENTER = 277
REVIEW_IDS = {278, 279, 280}
SUB_ID, OREB_ID, DREB_ID, JUMP_ID, JUMP_OLD = 584, 156, 155, 615, 11
END_PERIOD = {412, 402}
# Transition: a field-goal attempt within TRANS_STEAL_SEC of a steal, or within TRANS_MISS_SEC of the
# opponent's missed shot that this team rebounded. The window for a rebound runs from the miss, not from
# the rebound, because the rebound's timestamp is not the same thing in every season: the NBA's feed (and
# ESPN's, which copies it) put it about 1 s after the miss through 2016-17, about 3 s after from 2017-18,
# and at the miss itself in 2026-27 (2,721 of 2,722 misses-then-rebounds in 40 games share one clock).
# Counted from the rebound, the league's transition share stepped 0.12 -> 0.166 in 2017-18 and 0.169 ->
# 0.096 in 2026-27 with nothing changing on the floor (B09, B24). The miss is stamped the same way in
# every season.
# The three settings are NBA Savant's (ext_pbp.py), so the two Savants count the same shots.
from ext_pbp import TRANSITION_SECONDS as TRANS_STEAL_SEC, TRANSITION_MISS_SECONDS as TRANS_MISS_SEC, MISS_TO_REBOUND_MAX  # noqa: E402

FT_IDS = T.FT_IDS
FT_LAST = {97: True, 99: True, 102: True}
FT_KEEP = T.FT_KEEP_BALL
FT_TECH = {103}
SHOOTING_FOULS = {44, 21}
# Charged to a man as a personal foul, by what his box score counts (ESPN boxes, 2002-03 to 2026-27, B418, Dec 2026: men with one
# such play and nothing else in doubt). Flagrant 2 (31) 306 of 323, inbound (41) 647 of 687, punching (38) and elbow (39)
# 9 of 12; away from the play (40) and clear path (37) as before. Hanging on the rim (33) is a technical: 0 of 333.
PERSONAL_FOULS = {21, 22, 23, 24, 31, 32, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 257}
DOUBLE_FOUL = {36}                         # one play for two men, a personal on each (734 of 774 second men)
TECHNICALS = {35}
DOUBLE_TECH = {30}                         # one play for two men, a technical on each (NBA Savant's rule, B402)
FLAGRANT2 = {31}
TAKE_FOULS = {22, 257}
HEAVE = {282}


def period_len(p):
    return 720.0 if p <= 4 else 300.0


def abs_sec(period, clock):
    """Seconds elapsed since tip-off."""
    before = sum(period_len(q) for q in range(1, period))
    return before + (period_len(period) - clock)


def _turnover(tid):
    return 62 <= tid <= 90


def _fg(p, tid):
    return p["shooting"] and tid not in FT_IDS and tid not in HEAVE


ZONE_RA, ZONE_PAINT, ZONE_MID, ZONE_C3, ZONE_AB3 = "ra", "paint", "mid", "c3", "ab3"


def zone(p):
    """The NBA's five shot zones from ESPN's coordinates (T.shot_xy: tenths of a foot, hoop at 0,0)."""
    three = (p["pts_att"] or 0) == 3
    xy = T.shot_xy(p)
    if xy is None:
        d = T.shot_distance(p["text"])
        if three:
            return ZONE_C3 if (d is not None and d <= 22) else ZONE_AB3
        if d is None:
            return None
        return ZONE_RA if d <= 4 else ZONE_PAINT if d <= 10 else ZONE_MID
    x, y = xy
    if three:
        return ZONE_C3 if y <= 87.5 else ZONE_AB3
    dist = (x * x + y * y) ** 0.5
    if dist <= 40:
        return ZONE_RA
    if abs(x) <= 80 and y <= 142.5:
        return ZONE_PAINT
    return ZONE_MID


def pick_odds(odds):
    """The line a game is read against: the first of ESPN's providers, in ESPN's order, that has a spread
    (ESPN's spread is the home side's). Used for the game page's lines and for the core odds feed's (B22)."""
    for o in odds or []:
        if o.get("spread") is not None:
            return {"provider": o.get("provider"), "home_spread": o["spread"], "ou": o.get("ou")}
    return None


def pick_core_odds(odds):
    """The line from ESPN's core odds feed (B22): the median of its books' spreads and totals. The game page
    reads ESPN's consensus 2015-16 to 2022-23; on 200 games of 2022-23 that have both, the median of the core
    feed's books equals the consensus spread in 90% and is within half a point in 99% (mean gap 0.05), where
    ESPN BET alone matches 44% and the first book listed 67%; signs agree in all 200 (Dec 8 2026). 2024-25 and
    2025-26 list ESPN BET alone, so the median is ESPN BET."""
    import statistics
    books = [o for o in odds or [] if o.get("spread") is not None]
    if not books:
        return None
    if len(books) == 1:
        return pick_odds(books)
    ous = [o["ou"] for o in books if o.get("ou") is not None]
    return {"provider": f"median of {len(books)} books", "home_spread": statistics.median(o["spread"] for o in books),
            "ou": statistics.median(ous) if ous else None}


def own_points(p):
    """The points a play says it scored: 1 for a free throw, else the basket's value."""
    if not p["scoring"]:
        return 0
    return 1 if int(p["tid"] or 0) in FT_IDS else int(p["value"] or (3 if (p["pts_att"] or 0) == 3 else 2))


def running_score(plays, home, away, box=None):
    """[(home, away)] after each play, and [(home, away)] of it that no play accounts for (B279).

    ESPN stamps every play with a running score, and in time order the stamps do not always run: a timeout carries the
    score from before the basket at its clock, a basket logged late leaves the plays after it on the old score, and some
    plays sit under the wrong period altogether ("Orlando full timeout", 291210026: 10:02 of the 1st at 75-69). Read as
    they came, the score jumped up and back and both jumps landed on whoever had the ball: possessions worth -71 to +70.

    So the score is the points of the plays themselves plus what the stamps say beyond them, the gap. A gap that opens and
    stays is a basket ESPN left out of the plays; one that comes and goes is a stamp out of place (gap_path tells them
    apart), and the last play's score is the stamp's own.

    Unless the plays add up to the team's box score (`box`: {team: points}): then nothing is missing and the score is the
    plays' own to the end. Some logs end on stamps from long before (MIA at UTA, Jan 15 2004: 64-64 in a 97-85 game,
    B408). In 55,736 covered team-games of 2002-03 to 2025-26 the plays add up to the box, and in every one the box is the
    NBA's final score; the last stamp is not in 266."""
    own, after, gaps = [0, 0], [], ([], [])
    for p in plays:
        stamped = p.get("score_home") is not None and p.get("score_away") is not None
        for k, (t, key) in enumerate(((home, "score_home"), (away, "score_away"))):
            if p["team"] == t:
                own[k] += own_points(p)
            gaps[k].append(int(p[key]) - own[k] if stamped else None)
        after.append(tuple(own))
    paths = [gap_path(g, whole=bool(box) and box.get(t) == n) for t, n, g in zip((home, away), own, gaps)]
    out, unlogged, now = [], [], (0, 0)
    for o, gap in zip(after, zip(*paths)):
        out.append((o[0] + gap[0], o[1] + gap[1]))
        unlogged.append((gap[0] - now[0], gap[1] - now[1]))
        now = gap
    return out, unlogged


GAP_BACK = 60       # what it costs, in stamps left off the path, to take a gap back or to open one of more than a basket


def gap_step(u, v):
    """A gap grows by 1 to 3 points whenever ESPN leaves a basket out, and some games leave out ten, so that costs next to
    nothing. It has no reason to shrink, or to grow by more at once, unless a stamp is out of place."""
    return 0 if u == v else 1 if 0 < v - u <= 3 else GAP_BACK


def gap_path(gaps, whole=False):
    """The gap that holds at each play: gaps[i] is the one its stamp shows (None: no stamp). It starts from 0 and ends on
    the last stamp's; in between, the path with the lowest sum of stamps off it and steps (gap_step). `whole`: the plays add
    up to the box, so it ends on 0 and is never below it (a basket filed late can open one, a stale stamp cannot)."""
    shown = [i for i, d in enumerate(gaps) if d is not None]
    values = sorted({0, *(gaps[i] for i in shown if not whole or gaps[i] > 0)})
    if len(values) == 1:
        return [0] * len(gaps)
    cost, came_from = {v: GAP_BACK * 99 * (v != 0) for v in values}, []
    for i, d in enumerate(gaps):
        step = {v: min(values, key=lambda u: (cost[u] + gap_step(u, v), u != v, abs(u))) for v in values}
        cost = {v: cost[u] + gap_step(u, v) + (d is not None and d != v) * (len(gaps) * 99 if i == shown[-1] and not whole else 1) for v, u in step.items()}
        came_from.append(step)
    v, path = 0 if whole else min(values, key=lambda v: (cost[v], abs(v))), []
    for step in reversed(came_from):
        path.append(v)
        v = step[v]
    return path[::-1]


def game(g, cfg=CFG):
    repeats = T.box_repeats(g)             # B148: a man ESPN's box lists twice, once (espn_source.box_repeats)
    g = MN.renamed(T.without_repeats(g))   # B471: a man whose plays carry another man's name
    home_e, away_e = g["home"], g["away"]
    home, away = TM.franchise(home_e), TM.franchise(away_e)
    side = {home_e: "h", away_e: "a"}
    opp_e = {home_e: away_e, away_e: home_e}
    team_of = {p["eid"]: p["team"] for p in g["players"]}
    parsed = T.parse_game(g)
    plays = T.chronological(g)     # time order, twice-logged baskets dropped (B48)
    periods = max(p["period"] for p in plays) if plays else 4
    end_abs = abs_sec(periods, 0.0)

    # ---------------------------------------------------------------- who was on the floor when
    intervals = defaultdict(list)          # eid -> [[start_abs, end_abs], ...] merged
    stints_out = []
    for s in parsed["stints"]:
        if s.seconds <= 0:
            continue
        a0, a1 = abs_sec(s.period, s.start), abs_sec(s.period, s.end)
        for t, five in s.on.items():
            for e in five:
                iv = intervals[e]
                if iv and abs(iv[-1][1] - a0) < 1e-6:
                    iv[-1][1] = a1
                else:
                    iv.append([a0, a1])
        stints_out.append(s)

    def on_at(sec):
        """{side: set(eids)} on the floor at an absolute second (the stint covering it)."""
        for s in stints_out:
            a0, a1 = abs_sec(s.period, s.start), abs_sec(s.period, s.end)
            if a0 <= sec <= a1:
                return {side[t]: set(v) for t, v in s.on.items() if t in side}
        return {}

    # ---------------------------------------------------------------- the running game
    score = {home_e: 0, away_e: 0}
    margin_at = []                          # (abs_sec, home margin) after each scoring play, for garbage time and wp
    q_pts = {home_e: defaultdict(int), away_e: defaultdict(int)}
    q_poss = {home_e: defaultdict(int), away_e: defaultdict(int)}
    possessions = []                        # dicts: team, per, start(abs), end(abs), pts, start_kind, end_kind, ato(team that called)
    cur = None                              # the possession in progress
    offense = None
    pending_and1 = None
    ft_nonfinal_miss = False
    last_change = None                      # how the current possession started
    timeouts, challenges, reviews = [], [], 0
    runs = []                               # opponent runs at run_min: timeout or not, and what followed
    fouls = defaultdict(list)               # eid -> [(per, clock, abs, tid)]
    techs = defaultdict(int)
    last_score_by = {home_e: None, away_e: None}   # abs second of each team's last score
    unanswered = {home_e: 0, away_e: 0}     # points scored against each team since it last scored
    run_open = {home_e: None, away_e: None} # a run already recorded for this team at this size (avoid double counts)
    pending_to = []                         # timeouts waiting for their next possessions
    calls = []                              # bare "Coach's Challenge" announcements (213), matched at the end
    team_box = {t: defaultdict(float) for t in (home_e, away_e)}
    diet = {t: {z: [0, 0] for z in (ZONE_RA, ZONE_PAINT, ZONE_MID, ZONE_C3, ZONE_AB3)} for t in (home_e, away_e)}
    trans = {t: [0, 0] for t in (home_e, away_e)}     # transition FGA/FGM: see TRANS_STEAL_SEC, TRANS_MISS_SEC
    last_gain = {home_e: None, away_e: None}
    trans_from = {home_e: None, away_e: None}       # (kind, abs second the window opens, period)
    last_miss = {home_e: None, away_e: None}        # (abs second, period) of each team's last missed shot
    lead = {t: [0, 0, 0.0] for t in (home_e, away_e)}  # max lead, max deficit, seconds leading
    last_margin_abs = 0.0
    wp = dict(g.get("wp") or [])
    wp_line = []
    pq = defaultdict(lambda: defaultdict(int))     # eid -> period -> points
    first_sub = {home_e: None, away_e: None}
    starters = {t: set() for t in (home_e, away_e)}
    for p in g["players"]:
        if p.get("starter"):
            starters[p["team"]].add(p["eid"])
    # B281 (Dec 2026): ESPN's box flags no starters in hundreds of team-games of 2004-05 and 2005-06 (Miami's and
    # Indiana's most of all), and every second of those games read as all bench. The five on the floor at the tip started.
    tip = next((s for s in stints_out if s.period == 1 and s.start == 720.0), None)
    for t, flagged in starters.items():
        five = {e for e in tip.on.get(t, ()) if e is not None} if tip else set()
        if len(flagged) < 5 and len(five) == 5:
            starters[t] = five

    def margin_view(team):
        return score[team] - score[opp_e[team]]

    def start_poss(team, per, sec, kind):
        nonlocal cur
        cur = {"team": team, "per": per, "start": sec, "end": None, "pts": 0, "kind": kind, "end_kind": None,
               "ato": None, "margin": margin_view(team), "fga": 0}
        for to in pending_to:
            if to["ato"] is None:
                to["ato"] = team
                cur["ato"] = to["team"]
        pending_to.clear()
        return cur

    def end_poss(sec, kind):
        nonlocal cur
        if cur is None:
            return None
        cur["end"], cur["end_kind"] = sec, kind
        possessions.append(cur)
        q_poss[cur["team"]][cur["per"]] += 1
        done, cur = cur, None
        return done

    def change(team, per, sec, end_kind, start_kind):
        """The ball changes hands: the possession in progress ends, `team`'s begins."""
        nonlocal offense
        end_poss(sec, end_kind)
        start_poss(team, per, sec, start_kind)
        offense = team

    def note_points(team, pts, sec, per):
        if pts <= 0:
            return
        other = opp_e[team]
        unanswered[other] += pts
        unanswered[team] = 0
        last_score_by[team] = sec
        if run_open[team] is not None:                 # the team scored: its run-against is over
            run_open[team]["final"] = run_open[team]["final_size"]
            run_open[team] = None
        if run_open[other] is not None:
            run_open[other]["final_size"] = unanswered[other]
        elif unanswered[other] >= cfg["run_min"]:
            run_open[other] = {"team": other, "per": per, "sec": sec, "size": unanswered[other], "final_size": unanswered[other], "margin": margin_view(other),
                               "timeout": False, "to_size": None, "to_sec": None, "poss_i": len(possessions)}
            runs.append(run_open[other])

    last_ended = None
    flips = 0
    box_pts = defaultdict(float)
    for b in g["players"]:
        box_pts[b["team"]] += b.get("pts") or 0
    stamped, unlogged = running_score(plays, home_e, away_e, box_pts)
    for i, p in enumerate(plays):
        tid = int(p["tid"] or 0)
        per, clock, team = p["period"], p["clock"], p["team"]
        sec = abs_sec(per, clock)
        if i == 0 or plays[i - 1]["period"] != per:
            if cur is not None:
                end_poss(abs_sec(per, period_len(per)), "period")
            cur, offense = None, None
            pending_and1, ft_nonfinal_miss, last_ended = None, False, None
        # an and-one: the make did not end the possession after all
        if tid == 97 and pending_and1 and pending_and1[0] == team and abs(pending_and1[1] - clock) < 0.01 and last_ended is not None \
                and possessions and possessions[-1] is last_ended:
            possessions.pop()
            q_poss[last_ended["team"]][last_ended["per"]] -= 1
            last_ended["end"] = None
            cur, offense = last_ended, last_ended["team"]
            last_ended = None
        # score bookkeeping from the running score (running_score). A scoring play by a side that does not
        # hold the possession in progress (a stray sequence) hands it the ball first.
        sh, sa = stamped[i]
        dh, da = sh - score[home_e], sa - score[away_e]
        if (dh or da) and team in side and tid not in FT_TECH and (_fg(p, tid) or tid in FT_IDS) and (cur is None or cur["team"] != team):
            flips += cur is not None
            change(team, per, sec, "flip", last_change or "dead")
        if dh or da:
            m0 = score[home_e] - score[away_e]
            if m0 > 0:
                lead[home_e][2] += sec - last_margin_abs
            elif m0 < 0:
                lead[away_e][2] += sec - last_margin_abs
            last_margin_abs = sec
            score[home_e], score[away_e] = sh, sa
            m = sh - sa
            margin_at.append((sec, m))
            lead[home_e][0] = max(lead[home_e][0], m); lead[home_e][1] = min(lead[home_e][1], m)
            lead[away_e][0] = max(lead[away_e][0], -m); lead[away_e][1] = min(lead[away_e][1], -m)
            for t, d, x in ((home_e, dh, unlogged[i][0]), (away_e, da, unlogged[i][1])):
                if d:
                    q_pts[t][per] += d
                    if not 0 <= x <= 3:     # taken back, or more than one basket nobody logged: whose ball it was is not known
                        d -= x
                    if cur is not None and cur["team"] == t:
                        cur["pts"] += d
                    note_points(t, d, sec, per)
        w = wp.get(p.get("pid"))
        if w is not None:
            wp_line.append((sec, w))

        if tid == SUB_ID:
            # whose substitution: the team its men are on, not ESPN's tag (B145; espn_tables.sub_owner). The
            # tag put POR's first change of 400278184 at 630 seconds; Portland's men first changed at 275.
            owner = T.sub_owner([a for a in (p.get("ath") or []) if a in team_of], team, team_of, first_sub)
            if owner in first_sub and first_sub[owner] is None:
                first_sub[owner] = sec
            continue
        if tid in END_PERIOD:
            end_poss(sec, "period")
            offense = None
            continue
        if tid in (TIMEOUT_FULL, TIMEOUT_SHORT):
            if team in side:
                other = opp_e[team]
                has_ball = offense if offense in (home_e, away_e) else None
                late = per >= 4 and clock <= cfg["late_sec"]
                to = {"team": team, "per": per, "clock": clock, "sec": sec, "kind": "full" if tid == TIMEOUT_FULL else "short",
                      "margin": margin_view(team), "run": unanswered[team], "ball": ("own" if has_ball == team else "opp" if has_ball == other else None),
                      "late": late, "advance": bool(late and margin_view(team) <= 0 and has_ball == team and last_gain.get(team) and sec - last_gain[team][1] <= 3.0),
                      "ato": None, "poss_i": len(possessions), "pts_at": cur["pts"] if cur is not None else 0}
                timeouts.append(to)
                if cur is None:
                    pending_to.append(to)
                else:
                    to["ato"] = cur["team"]
                    cur["ato"] = team
                r = run_open.get(team)
                if r is not None and not r["timeout"]:
                    # the first timeout during a run against this team: the decision point moves here
                    r["timeout"], r["to_size"], r["to_sec"], r["poss_i"] = True, unanswered[team], sec, len(possessions)
            continue
        if tid == TIMEOUT_OFFICIAL:
            continue
        if tid == CHALLENGE_CALL or tid in CHALLENGE_RESULT or tid in REVIEW_IDS or tid == REPLAYCENTER:
            # B14 (Dec 2026): every result line (214/215/216) is one challenge, at its own time, for the team its
            # [bracket] names. ESPN sometimes logs the bare announcement (213) after its result, or not at all,
            # and the old state machine, which waited for a 213 and gave it the next result in the game, put
            # results on the wrong team (59 in 2025-26) and left 113 challenges without one.
            txt = p["text"] or ""
            low = txt.lower()
            who = None
            for nick, key in NICKNAMES.items():
                if f"[{nick}]" in txt or txt.startswith(nick + " "):
                    who = next((t for t in (home_e, away_e) if TM.franchise(t) == key), None)
                    break
            if who is None and team in side:
                who = team
            if tid in REVIEW_IDS:
                reviews += 1
                continue
            if tid == REPLAYCENTER:
                continue
            rec = {"team": who, "per": per, "clock": clock, "sec": sec, "margin": margin_view(who) if who else None,
                   "result": None, "text": txt[:120], "timeout_lost": None, "seq": p.get("seq")}
            if tid == CHALLENGE_CALL:
                if "challenge" in low:              # one 213 is really a missed shot
                    calls.append(rec)
                continue
            # the text first (a 216 whose text says CALL OVERTURNED, "retain their timeout", was overturned)
            rec["result"] = ("overturned" if "overturn" in low else "supported" if ("support" in low or "upheld" in low)
                             else "stands" if ("stands" in low or "unsuccessful" in low) else CHALLENGE_RESULT[tid])
            rec["timeout_lost"] = True if "charged" in low else False if "retain" in low else None
            challenges.append(rec)
            continue
        if team not in side:
            continue
        other = opp_e[team]
        ath = p["ath"]
        actor = ath[0] if ath else None

        if _fg(p, tid):
            if cur is None or cur["team"] != team:
                flips += cur is not None
                change(team, per, sec, "flip", last_change or "dead")
            cur["fga"] += 1
            made = bool(p["scoring"])
            three = (p["pts_att"] or 0) == 3
            z = zone(p)
            b = team_box[team]
            b["fga"] += 1; b["fgm"] += made; b["fg3a"] += three; b["fg3m"] += made and three
            if z:
                diet[team][z][0] += 1
                diet[team][z][1] += made
            tf = trans_from.get(team)
            if tf and tf[2] == per and (sec - tf[1]) <= (TRANS_STEAL_SEC if tf[0] == "stl" else TRANS_MISS_SEC):
                trans[team][0] += 1
                trans[team][1] += made
            if not made:
                last_miss[team] = (sec, per)
            if made:
                if actor:
                    pq[actor][per] += int(p["value"] or (3 if three else 2))
                if len(ath) > 1 and team_of.get(ath[1]) == team:
                    b["ast"] += 1
                last_ended = end_poss(sec, "make")
                start_poss(other, per, sec, "make")
                offense = other
                last_change = "make"
                last_gain[other] = ("make", sec, per)
                trans_from[other] = None
                pending_and1 = (team, clock)
            else:
                blocker = next((a for a in ath[1:] if team_of.get(a) == other), None)
                if blocker:
                    team_box[other]["blk"] += 1
                pending_and1 = None
            ft_nonfinal_miss = False
        elif tid in FT_IDS:
            made = bool(p["scoring"])
            b = team_box[team]
            b["fta"] += 1; b["ftm"] += made
            if made and actor:
                pq[actor][per] += 1
            if tid in FT_TECH:
                continue
            if cur is None or cur["team"] != team:
                flips += cur is not None
                change(team, per, sec, "flip", last_change or "foul")
            pending_and1 = None
            if tid in FT_KEEP:
                ft_nonfinal_miss = False
            elif FT_LAST.get(tid, False):
                ft_nonfinal_miss = False
                if not made:
                    last_miss[team] = (sec, per)
                if made:
                    last_ended = end_poss(sec, "ft")
                    start_poss(other, per, sec, "make")
                    offense = other
                    last_change = "make"
                    last_gain[other] = ("make", sec, per)
                    trans_from[other] = None
            else:
                ft_nonfinal_miss = not made
        elif tid == OREB_ID:
            if ft_nonfinal_miss:
                ft_nonfinal_miss = False
                continue
            team_box[team]["oreb"] += 1
            if cur is None or cur["team"] != team:
                flips += cur is not None
                change(team, per, sec, "flip", "oreb")
        elif tid == DREB_ID:
            if ft_nonfinal_miss:
                ft_nonfinal_miss = False
                continue
            team_box[team]["dreb"] += 1
            if cur is None or cur["team"] != team:
                change(team, per, sec, "miss", "dreb")
            last_change = "dreb"
            last_gain[team] = ("dreb", sec, per)
            lm = last_miss.get(other)
            trans_from[team] = ("dreb", lm[0] if lm and lm[1] == per and 0 <= sec - lm[0] <= MISS_TO_REBOUND_MAX else sec, per)
            pending_and1 = None
        elif _turnover(tid):
            team_box[team]["tov"] += 1
            if cur is None or cur["team"] != team:
                flips += cur is not None
                change(team, per, sec, "flip", last_change or "dead")
            stealer = next((a for a in ath[1:] if team_of.get(a) == other), None)
            if stealer:
                team_box[other]["stl"] += 1
            last_change = "stl" if stealer else "dead"
            last_ended = end_poss(sec, "tov")
            start_poss(other, per, sec, last_change)
            offense = other
            last_gain[other] = (last_change, sec, per)
            trans_from[other] = (last_change, sec, per) if stealer else None
            pending_and1 = None
        elif tid in (JUMP_ID, JUMP_OLD):
            if cur is None:
                start_poss(team, per, sec, "jump")
                offense = team
        else:
            if actor and team_of.get(actor) == team and tid in PERSONAL_FOULS:
                fouls[actor].append((per, clock, sec, tid))
                team_box[team]["pf"] += 1
                if tid in TAKE_FOULS:
                    team_box[team]["take"] += 1
                if cur is None:
                    start_poss(other, per, sec, last_change or "dead")
                    offense = other
                if cur is not None and cur["team"] == other and tid not in SHOOTING_FOULS:
                    cur["fouled"] = cur.get("fouled", 0) + 1
                if tid in DOUBLE_FOUL and len(ath) > 1 and ath[1] != actor and ath[1] in team_of:
                    fouls[ath[1]].append((per, clock, sec, tid))
                    team_box[team_of[ath[1]]]["pf"] += 1
            if actor and tid in TECHNICALS:
                techs[actor] += 1
            if tid in DOUBLE_TECH:
                for a in dict.fromkeys(ath):
                    techs[a] += 1
            if actor and tid in FLAGRANT2:
                techs[actor] += 2
    if cur is not None:
        end_poss(end_abs, "period")

    # ---------------------------------------------------------------- what followed each timeout
    n_next = cfg["ato_next"]
    for to in timeouts:
        i0 = to.get("poss_i")
        nxt = possessions[i0:i0 + 2 * n_next + 2] if i0 is not None else []
        own = [q for q in nxt if q["team"] == to["team"]][:n_next]
        opp = [q for q in nxt if q["team"] != to["team"]][:n_next]
        to["next_own"] = [sum(q["pts"] for q in own), len(own)]
        to["next_opp"] = [sum(q["pts"] for q in opp), len(opp)]
        first = possessions[i0] if i0 is not None and i0 < len(possessions) else None
        to["ato_pts"] = (first["pts"] - to.pop("pts_at", 0)) if first else None
        to["ato_side"] = ("own" if first and first["team"] == to["team"] else "opp" if first else None)
        to.pop("poss_i", None)
        to.pop("pts_at", None)
    for r in runs:
        i0 = r.pop("poss_i")
        r.setdefault("final", r.pop("final_size", r["size"]))
        r.pop("final_size", None)
        nxt = [q for q in possessions[i0:i0 + 2 * n_next + 2] if q["team"] != r["team"]][:n_next]
        r["next_opp"] = [sum(q["pts"] for q in nxt), len(nxt)]

    # ---------------------------------------------------------------- garbage time
    garbage_from = None
    for sec, m in margin_at:
        per_now = 4 if sec >= 2160 else None
        if sec < 2160:
            continue
        left = 2880 - sec if sec <= 2880 else 0
        lead_now = abs(m)
        if garbage_from is None:
            if sec <= 2880 and any(lead_now >= L and left <= s for L, s in cfg["garbage"]):
                garbage_from = sec
        elif lead_now < cfg["garbage_exit"]:
            garbage_from = None
    # ---------------------------------------------------------------- late-game situations
    foul_up3, late_poss, two41 = [], [], []
    for i, q in enumerate(possessions):
        pl = period_len(q["per"])
        start_clock = pl - (q["start"] - abs_sec(q["per"], pl))
        end_clock = pl - (q["end"] - abs_sec(q["per"], pl)) if q["end"] is not None else 0.0
        if start_clock <= 45.0:
            later = any(x["team"] == q["team"] and x["per"] == q["per"] for x in possessions[i + 1:i + 4])
            late_poss.append({"team": q["team"], "per": q["per"], "start": round(start_clock, 1), "pts": q["pts"],
                              "kind": q["end_kind"], "another": later})
        lo, hi = cfg["two_for_one"]
        if q["end_kind"] in ("make", "miss", "tov", "ft") and lo <= end_clock <= hi and q["fga"] > 0:
            later = any(x["team"] == q["team"] and x["per"] == q["per"] for x in possessions[i + 1:i + 4])
            two41.append({"team": q["team"], "per": q["per"], "clock": round(end_clock, 1), "another": later})
        if q["per"] >= 4 and start_clock <= cfg["foul_up3_sec"] and q["margin"] == -3:
            d = opp_e[q["team"]]
            foul_up3.append({"team": d, "per": q["per"], "clock": round(start_clock, 1), "fouled": bool(q.get("fouled")) and q["fga"] == 0,
                             "pts_allowed": q["pts"]})
    # chase fouls: the trailing side's fouls in the last two minutes while down 2-10
    chase = {t: [0, 0] for t in (home_e, away_e)}
    for q in possessions:
        if q["per"] < 4:
            continue
        pl = period_len(q["per"])
        start_clock = pl - (q["start"] - abs_sec(q["per"], pl))
        if start_clock <= cfg["late_sec"] and 2 <= q["margin"] <= 10:
            d = opp_e[q["team"]]
            chase[d][1] += 1
            chase[d][0] += 1 if q.get("fouled") and q["fga"] == 0 else 0

    # ---------------------------------------------------------------- clutch, halves, quarters
    clutch = {t: {"pts": 0, "poss": 0, "opp_pts": 0, "opp_poss": 0} for t in (home_e, away_e)}
    for q in possessions:
        if q["per"] < 4:
            continue
        pl = period_len(q["per"])
        start_clock = pl - (q["start"] - abs_sec(q["per"], pl))
        if start_clock <= cfg["clutch_sec"] and abs(q["margin"]) <= cfg["clutch_margin"]:
            t, o = q["team"], opp_e[q["team"]]
            clutch[t]["pts"] += q["pts"]; clutch[t]["poss"] += 1
            clutch[o]["opp_pts"] += q["pts"]; clutch[o]["opp_poss"] += 1

    # ---------------------------------------------------------------- players
    pf_thresholds = [(1, 2), (2, 3), (3, 4), (99, 5)]      # (through period, fouls) = foul trouble

    def in_trouble(per, n):
        return (per <= 1 and n >= 2) or (per <= 2 and n >= 3) or (per <= 3 and n >= 4) or n >= 5

    # B15 (Dec 2026): a man who played but is missing from ESPN's box score (Olbrich, CHI, 22 games of 2025-26)
    # gets a row from the stints (his team, his points from the plays; the name comes from the archive by id
    # later, as everyone's does), so the rotation and every game's minutes add up to five men a side.
    in_box = {b["eid"] for b in g["players"]}
    unboxed = {}
    for s in parsed["stints"]:
        for t, five in s.on.items():
            for e in five:
                if e is not None and e not in in_box and t in (home_e, away_e):
                    unboxed.setdefault(e, {"eid": e, "team": t, "name": None, "dnp": False, "pts": 0})
        for e, bx in s.box.items():
            if e in unboxed:
                unboxed[e]["pts"] += bx.get("pts", 0)
    for p in plays:              # his name, from a substitution line: "A enters the game for B"
        txt, ath = p.get("text") or "", p.get("ath") or []
        if " enters the game for " in txt and len(ath) >= 2:
            a, b = txt.split(" enters the game for ", 1)
            for e, nm in ((ath[0], a), (ath[1], b)):
                if e in unboxed and not unboxed[e]["name"]:
                    unboxed[e]["name"] = nm.strip() or None
    players = {}
    for b in list(g["players"]) + list(unboxed.values()):
        e = b["eid"]
        iv = intervals.get(e, [])
        secs = sum(a1 - a0 for a0, a1 in iv)
        fl = fouls.get(e, [])
        trouble = []
        n = 0
        for per, clock, fsec, tid in fl:
            n += 1
            if in_trouble(per, n):
                # how long he sat after it: the first off-floor gap starting within 90 s. A flagrant 2 sends him off,
                # so what follows is nobody's choice and is left empty
                sat = None
                for k, (a0, a1) in enumerate(iv if tid not in FLAGRANT2 else ()):
                    if a0 <= fsec <= a1 + 1e-6:
                        if a1 - fsec <= 90:
                            nxt = iv[k + 1][0] if k + 1 < len(iv) else end_abs
                            sat = round(nxt - a1, 1)
                        else:
                            sat = 0.0
                        break
                trouble.append([per, round(clock, 1), n, sat])
        exit_kind = None
        if iv and secs > 0:
            last_end = iv[-1][1]
            if n >= 6:
                exit_kind = "fouled_out"
            elif techs.get(e, 0) >= 2:
                exit_kind = "ejected"
            elif last_end < end_abs - 720 and secs >= 600 and (garbage_from is None or last_end < garbage_from):
                exit_kind = "left"
        players[e] = {"team": b["team"], "name": b["name"], "starter": e in starters[b["team"]], "dnp": bool(b["dnp"]),
                      "sec": round(secs, 1), "pts": b["pts"], "pf": len(fl), "iv": [[round(a, 1), round(c, 1)] for a, c in iv],
                      "trouble": trouble, "exit": exit_kind, "exit_sec": round(iv[-1][1], 1) if iv and exit_kind else None,
                      "pq": [pq[e][k] for k in range(1, periods + 1)] if e in pq else None}

    # ---------------------------------------------------------------- challenges: announcements with no result
    # A result line ESPN logged twice (same team, period, clock and result: BKN, 401810458, 2:46 of the 4th) is one
    # challenge. Each announcement (213) then takes the nearest result of the same team in the same period within
    # 30 seconds, each result once; one left over is a challenge whose result ESPN never logged. 365 of 368
    # announcements in 2025-26 sit on their result's clock; until the wave 2 review the match was 2 seconds, and an
    # announcement logged after its result 7 seconds away (OKC, 401909320, 1:41 and 1:34 of the 1st) made a third.
    seen, uniq = set(), []
    for r in challenges:
        k = (r["team"], r["per"], r["clock"], r["result"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    challenges = uniq
    # B120 (Dec 2026): a result ESPN logged again out of place. "(02:28) [Rockets] COACH'S CHALLENGE (CALL OVERTURNED)"
    # is on file in the 3rd (seq 508, beside its "Rockets Coach's Challenge" and at the 62-93 score of that moment) and
    # again as seq 538, after "End of the 3rd Quarter", stamped period 1 with the score of the 1st (HOU-MIL, Dec 16
    # 2026, 401910128). The time order put the copy at 2:28 of the 1st, a third Rockets challenge in a game the rules
    # allow two, and the standing check (B14) stopped every coaching refresh from Dec 17. A result whose period is
    # below one already logged before it, in ESPN's own order, and whose text another result of the team's repeats, is
    # that one's copy. A stray with no twin is kept: nothing says which half of a pair is real.
    top, late = 0, set()
    for q in sorted(g.get("plays") or (), key=lambda q: q.get("seq") or 0):
        if q["period"] < top:
            late.add(q.get("seq"))
        top = max(top, q["period"])
    challenges = [r for r in challenges
                  if not (r["seq"] in late and any(o is not r and o["seq"] not in late and (o["team"], o["text"]) == (r["team"], r["text"])
                                                   for o in challenges))]
    for r in challenges + calls:
        r.pop("seq", None)
    # B92 (Dec 2026): an announcement ESPN logged twice is one too. "Warriors Coach's Challenge" is on file twice at
    # 2:29 of the 4th (401307471, Mar 25 2021, seq 576 and 580) beside its one result: the first copy took the result
    # and the second stood as a challenge with none, so GSW had two that night. Found by the standing check on the
    # published challenges (refresh_live.standing_check); the only one in 2019-20 to 2026-27.
    seen_calls, once = set(), []
    for c in calls:
        if (c["team"], c["per"], c["clock"]) not in seen_calls:
            seen_calls.add((c["team"], c["per"], c["clock"]))
            once.append(c)
    used, unmatched = set(), []
    for c in sorted(once, key=lambda c: (c["per"], -c["clock"])):
        near = [(abs(r["clock"] - c["clock"]), i) for i, r in enumerate(challenges)
                if i not in used and r["team"] == c["team"] and r["per"] == c["per"] and r["result"] is not None]
        best = min(near) if near else None
        if best is not None and best[0] <= 30.0:
            used.add(best[1])
        else:
            unmatched.append(c)
    # B94 (Dec 2026): an announcement under the wrong team's name. At 0:28.2 of the 4th (401267697, Mar 2 2021) ESPN
    # logged "Clippers Coach's Challenge" beside "[Celtics] COACH'S CHALLENGE (REPLAY SUPPORTS CALL)": it was the
    # Celtics' challenge, and the stray announcement stood as a second Clippers challenge with no result, in a season
    # that allowed one. An announcement left unmatched on the very instant of the other team's result is that
    # result's. Eight in 2019-20 to 2025-26 (refresh_live.standing_check found them); 2-second-apart or later ones
    # are left alone. One of the eight is the other way round: "Lakers Coach's Challenge (Blocking Foul Overturned)"
    # beside a result whose text names no team, "Russell Westbrook loose ball foul" (401242802, Sep 6 2020, 0:53.9 of
    # the 3rd), which the play's team had made Houston's. A result that names no team, and that no announcement of its
    # own team claimed, is the announcer's.
    def names_a_team(txt):
        return any(f"[{nick}]" in txt or txt.startswith(nick + " ") for nick in NICKNAMES)
    for c in unmatched:
        other = [i for i, r in enumerate(challenges) if r["team"] not in (None, c["team"]) and r["per"] == c["per"]
                 and r["result"] is not None and abs(r["clock"] - c["clock"]) <= 0.5]
        if not other:
            challenges.append(c)
            continue
        r = challenges[other[0]]
        if other[0] not in used and not names_a_team(r["text"] or ""):
            r["team"], r["margin"] = c["team"], c["margin"]
    challenges.sort(key=lambda c: (c["per"], -c["clock"]))

    # ---------------------------------------------------------------- stints and units
    st_rows = []
    short_five = 0          # stints with time on them and fewer than five named men a side (B48)
    # B12 (Dec 2026): every stint that holds anything, including the zero-second ones a substitution between
    # two free throws makes (the free throw before the change scores inside one). Until then only stints with
    # seconds were written, and their points fell 1-2 short of the final in 430 team-games of 2025-26.
    for s in parsed["stints"]:
        if s.seconds <= 0 and not any(v for tl in s.t.values() for v in tl.values()):
            continue
        th, ta = s.t.get(home_e), s.t.get(away_e)
        if th is None or ta is None:
            continue
        if s.seconds > 0 and any(len([x for x in s.on.get(t, ()) if x is not None]) != 5 for t in (home_e, away_e)):
            short_five += 1
        a0 = abs_sec(s.period, s.start)
        m = next((mm for ss, mm in reversed(margin_at) if ss <= a0), 0)
        st_rows.append([s.period, round(s.start, 1), round(s.end, 1), sorted(s.on.get(home_e, ())), sorted(s.on.get(away_e, ())),
                        th["poss"], ta["poss"], th["pts"], ta["pts"], m,
                        th["fg3m"], th["fg3a"], th["ftm"], th["fta"], ta["fg3m"], ta["fg3a"], ta["ftm"], ta["fta"],
                        th["fga"], th["fgm"], ta["fga"], ta["fgm"], th["oreb"], ta["oreb"], th["dreb"], ta["dreb"], th["tov"], ta["tov"]])

    # ---------------------------------------------------------------- team lines
    tot_poss = {t: sum(q_poss[t].values()) for t in (home_e, away_e)}
    team_out = {}
    for t in (home_e, away_e):
        o = opp_e[t]
        b = team_box[t]
        team_out[TM.franchise(t) if TM.franchise(t) else t] = {
            "espn": t, "home": t == home_e, "pts": score[t], "opp_pts": score[o], "stint_pts": None, "poss": tot_poss[t], "opp_poss": tot_poss[o],
            "q_pts": [q_pts[t][k] for k in range(1, periods + 1)], "q_poss": [q_poss[t][k] for k in range(1, periods + 1)],
            "box": {k: int(b[k]) for k in ("fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "oreb", "dreb", "tov", "ast", "stl", "blk", "pf", "take")},
            "diet": diet[t], "trans": trans[t], "lead_max": lead[t][0], "deficit_max": -lead[t][1], "sec_leading": round(lead[t][2], 1),
            "clutch": clutch[t], "chase": chase[t], "first_sub": round(first_sub[t], 1) if first_sub[t] is not None else None,
            "starters": sorted(starters[t]),
        }
    ext = g.get("extra") or {}
    odds = pick_odds(ext.get("odds"))
    wp_home = [w for _, w in wp_line]
    # B17 (Dec 2026): does the play-by-play cover the game? ESPN's is missing whole periods, shots or the end of
    # the game in some (287 of 2002-03's 1,278; 27 games of all seasons have none). pbp_ok: the stints cover
    # regulation and every overtime, and each team's plays (its stints) have no fewer points and made shots than
    # ESPN's box (within 2: more is fine, the box sometimes leaves a man out, Olbrich in eight CHI games of 2025-26).
    # context.py nulls the possessions and play-counted columns of a game that does not.
    #
    # B48 (Dec 2026): stints_ok, stricter, finished in context.py against the NBA's final score: the game is
    # covered, every stint with time on it has five named men a side, and (there) each side's stint points
    # are exactly its final score, so a team's on-court plus-minus is five times its margin. Not ESPN's
    # running score: it ends 2-3 points off the plays, the box and the NBA in 5 of 2026-27's first 88 games
    # (LAL-GSW, Oct 21 2026: 130 against 127). When ESPN drops a basket the stints come up short: 35
    # team-games of 2016-17 and 244 of 2004-05 are covered without adding up (measured Dec 2026); none of
    # 2025-26 or 2026-27 after B12, B13 and the twice-logged plays. The refresh and the Data Room's health
    # check hold every stints_ok game to its final score. ESPN's box is empty in about 1,000 games, and holds nothing:
    # process.hold_to_final then asks the NBA's final score (B408).
    box_fgm = defaultdict(float)
    for b in g["players"]:
        box_fgm[b["team"]] += b.get("fgm") or 0
    covered = sum(s.seconds for s in stints_out)
    # the plays' own points (the stints'), not ESPN's running score, which ends a basket off the plays, the box
    # and the NBA both ways (LAL-GSW Oct 21 2026: 130 for 127; CLE-MIN Oct 26 2026: 124 for 127)
    st_pts = {home_e: sum(r[7] for r in st_rows), away_e: sum(r[8] for r in st_rows)}
    pbp_ok = bool(plays) and abs(covered - (2880.0 + 300.0 * max(0, periods - 4))) <= 1.0 and all(
        st_pts[t] >= box_pts[t] - 2 and team_box[t]["fgm"] >= box_fgm[t] - 2 for t in (home_e, away_e))
    stints_ok = pbp_ok and not short_five
    for tl in team_out.values():
        tl["stint_pts"] = st_pts[tl["espn"]]
    out_repeats = {"box_repeats": {"dropped": sorted(repeats[0]), "undecided": repeats[1]}} if repeats[0] or repeats[1] else {}
    return {
        **out_repeats,
        "pbp_ok": pbp_ok, "stints_ok": stints_ok,
        "gid": g["gid"], "date": g["date"], "home": home, "away": away, "periods": periods,
        "venue": ext.get("venue"), "city": ext.get("city"), "neutral": bool(ext.get("neutral")), "attendance": ext.get("attendance"),
        "start": ext.get("start"), "odds": odds, "officials": g.get("officials") or [],
        "wp": {"n": len(wp_home), "home_min": round(min(wp_home), 3) if wp_home else None, "home_max": round(max(wp_home), 3) if wp_home else None,
               "home_q4": round(next((w for s, w in wp_line if s >= 2160), wp_home[-1]), 3) if wp_home else None},
        "garbage_from": round(garbage_from, 1) if garbage_from is not None else None,
        "team": team_out, "players": players, "stints": st_rows,
        "poss": [[q["team"], q["per"], round(q["start"], 1), round(q["end"] if q["end"] is not None else q["start"], 1), q["pts"], q["kind"], q["end_kind"], q["ato"], q["margin"]] for q in possessions],
        "timeouts": timeouts, "runs": runs, "challenges": challenges, "reviews": reviews,
        "foul_up3": foul_up3, "late_poss": late_poss, "two_for_one": two41, "flips": flips,
    }


KEYS = ("gid pbp_ok stints_ok date home away periods venue city neutral attendance start odds officials wp garbage_from team players "
        "stints poss timeouts runs challenges reviews foul_up3 late_poss two_for_one").split()
