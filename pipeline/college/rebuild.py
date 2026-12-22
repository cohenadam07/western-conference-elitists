"""
rebuild.py — one college game: lineups, stints, possessions, garbage time, zones, transition,
putbacks and assists, from the normalized play-by-play.

    rebuild_game(g) -> {"rows": player-game rows, "team": team-game rows, "stints": [...],
                        "shots": [...], "poss": [...], "gate": {...the game's own checks...}}

The possession log (Nov 2026): one row per possession, how it started (after a made basket, a
defensive rebound, a steal, a dead-ball turnover, a made last free throw, a period start), whether
a timeout came before its first action and which team called it (Nov 6 2026), the points it scored, its length, the margin and clock at
its start (clutch = the last five minutes within five) and the fives on the floor. Each shot also
carries how far into its possession it came, a stand-in for the shot clock, which the feed lacks.
Nothing here changes the counts above: it only records what the possession logic already decides.

Why this is not espn_tables.parse_game. That parser reads the NBA's feed; the college feed differs
in every place it leans on:
  * one free-throw type (540) for every free throw, with no "1 of 2" before 2026-27, so the last shot
    of a trip is found by looking ahead along the clock (and, where the text names the shot, by it: B58)
  * one turnover type (598), and steals (607) and blocks (618) as their own events
  * substitutions are two events, one man each ("X subbing out", "Y subbing in")
  * "Deadball Team Rebound" (449), which means nothing for possession. After a miss it does say who got the
    ball and when, so the shot-clock estimate (each shot's t_in) starts there; nothing else reads it
  * 20-minute halves, 5-minute overtimes, and nobody logged at the start of a half

Possessions. A team's possession runs from when it gets the ball to a made basket, a defensive
rebound, a turnover, the last made free throw of a trip, or the end of the period. Whatever the
feed misses, one rule catches: a shot, free throw or turnover by the OTHER team closes the
possession in progress.

Credit (Dec 2 2026, worded as one rule Dec 3). A possession and its points (and every count inside it)
go to ONE ten: the ten on the floor for the offense's first logged play (its first shot, free throw or
turnover, or the defensive rebound that gave it the ball), with substitutions made in the dead ball
before it applied first; a possession that starts with free throws goes to the ten at the foul (before
the substitutions at the line); free throws inside a possession already under way stay with the ten
that started it. The team, its stints and every player row
take the same credit, so in every lineup game the players' offensive and defensive possessions are
each exactly 5 x the team's, and their on-court points for and against 5 x the team's
(`conservation`, checked per game; a game that fails leaves the lineup tables and is listed in
gates.json). Until Dec 2 a possession counted for every man on the floor at ANY event of it (NBA
Savant's rule) while its points went to the five on the floor when they were scored, so a
substitution inside a possession, mostly at a free-throw trip, gave the possession to both men and
the points to one: player possessions ran ~1% over 5 x the team's (defense more), and on/off was
biased upward for nearly everyone (2026-27 median error 4.4 per 100; pipeline/college/audit_onoff.py).
Seconds still follow the men actually on the floor: a stint's time is its own, its counts are its
possessions'. A count outside any possession (a steal after the turnover that closed one) goes to
the ten on the floor.

Lineups. Two sources, one path. `lineups_from_subs` walks the substitutions (2025-26 on, and
ESPN's games from mid-February 2025). `join.py` writes the five on the floor per play from CBBD
for the two seasons before that, in g["fives"]. Everything below that reads only `on`.

Garbage time is Bill James's safe lead at the start of each possession, in seconds left in the
game: (lead - 3 ± 0.5)² > seconds left, +0.5 if the leader has the ball. Flagged possessions are
tallied separately: they stay in totals and leave the default percentiles.
"""
import math
import re
from collections import defaultdict

SUB, JUMP, OREB, DREB, DEADREB, STEAL, BLOCK, FT = "584", "615", "586", "587", "449", "607", "618", "540"
TOV, PFOUL, TFOUL = "598", "519", "521"
END_IDS = {"412", "402"}
NON_ACTION = {"580", "579", "578", "216", "215"}  # timeouts, challenges
FT_OF = re.compile(r"free throw (\d) of (\d)")
TEAM_TIMEOUTS, TV_TIMEOUTS = {"579", "578"}, {"580"}   # a coach's timeout; the media timeout


def ato_by(cur_p):
    """Who called the team timeout before this possession's first action: 1 the team with the ball, 2 the
    other team, 0 no team timeout (or ESPN did not say whose it was)."""
    if cur_p["ato"] != 2 or cur_p.get("ato_by") is None:
        return 0
    return 1 if cur_p["ato_by"] == cur_p["team"] else 2
CLUTCH_SECONDS, CLUTCH_MARGIN = 300.0, 5    # last five minutes (overtime included), within five
REG_SECONDS, OT_SECONDS = 1200.0, 300.0

# measure.py on 2025-26: the gap from a change of possession to the next shot peaks at 5 seconds and
# is back to the half-court level (about 4% a second) by 9.
TRANSITION_SECONDS = 8.0
PUTBACK_SECONDS = 4.0
# Dec 2 2026, 300 games of 2026-27, 3,311 possessions opened by free throws: the other team's foul is
# found at the trip's own clock for 85.4%, within FOUL_GAP seconds for 96.1% (ESPN's clock often runs
# on a second or two between the whistle and the line, and between two shots of one trip), with no
# limit 96.9%; the 0.8% past five seconds risk a lost foul standing in for an older one. For the 3.9%
# with no foul found the trip keeps the ten at its first shot.
FOUL_GAP = 5.0


def period_length(p):
    return REG_SECONDS if p <= 2 else OT_SECONDS


def since_reset(cur_p, clock):
    """Seconds since the shot clock (as far as the feed shows it) started for the possession being logged, or None."""
    if cur_p is None:
        return None
    t0 = cur_p.get("reset", cur_p["start"])
    return None if t0 is None else round(t0 - clock, 1)


def seconds_left_in_game(period, clock):
    return clock + (REG_SECONDS if period == 1 else 0.0)


def is_garbage(lead, leader_has_ball, secs):
    """Bill James: lead - 3, ±0.5 for the ball, squared, against the seconds left."""
    if lead <= 0:
        return False
    v = lead - 3 + (0.5 if leader_has_ball else -0.5)
    return v > 0 and v * v > secs


# ---------------------------------------------------------------- shot geography
# ESPN: whole feet, x 0-50 across the floor, hoop at (25, 0), y up the floor, folded to one half.
ARC_2019 = 22.1458     # 22 ft 1.75 in, from 2019-20
CORNER_2019 = 21.6458  # 21 ft 7.75 in along the sideline
ARC_OLD = 20.75        # 20 ft 9 in before
CORNER_Y = 8.0         # measure.py: threes hold a median 23 ft across through y = 8, then follow the arc
RIM_FT = 4.0
LANE_HALF = 6.0        # the lane is 12 ft wide
LANE_TOP = 13.75       # free-throw line, from the hoop


def distance(x, y):
    if x is None or y is None:
        return None
    return math.hypot(x - 25.0, y)


# The play text carries the players' names ("Jalik Dunkley made Layup."), so it is read only where it
# describes the shot: the words after made/missed, up to the end of that sentence. Whole words only.
_SHOT_WORDS = re.compile(r"\b(?:made|makes|missed|misses)\b(.*?)(?:\.|$)")
_FAMS = (("dunk", re.compile(r"\bdunk(?:s|ed)?\b")), ("tip", re.compile(r"\btip(?:s|ped|-?ins?|\s?shot)?\b")),
         ("layup", re.compile(r"\blay[\s-]?ups?\b")), ("hook", re.compile(r"\bhook(?:\s?shot)?\b")))


def shot_words(text):
    """The part of the play text that describes the shot, never the names around it."""
    txt = (text or "").lower()
    m = _SHOT_WORDS.search(txt)
    return m.group(1) if m else ""


def shot_family(p):
    t = (p["type"] or "").lower()
    txt = shot_words(p["text"])
    for fam, rx in _FAMS:
        if (fam != "hook" and fam in t) or rx.search(txt):
            return fam
    return "jumper"


def is_three(p):
    """From the play, never from geometry."""
    if p.get("pts_att") in (2, 3):
        return p["pts_att"] == 3
    if p.get("value") in (2, 3):
        return p["value"] == 3
    return "three point" in (p["text"] or "").lower()


def zone(three, fam, x, y):
    """rim / paint / mid / c3 / ab3, or None when a two has no location and no type to place it."""
    d = distance(x, y)
    if three:
        if d is None:
            return "ab3"
        return "c3" if y <= CORNER_Y else "ab3"
    if fam in ("dunk", "tip", "layup"):
        return "rim"
    if d is None:
        return None
    if d <= RIM_FT:
        return "rim"
    if abs(x - 25.0) <= LANE_HALF and y <= LANE_TOP:
        return "paint"
    return "mid"


# ---------------------------------------------------------------- lineups from substitutions
def _team_of(g):
    return {p["eid"]: p["team"] for p in g["players"]}


def _sub_kind(p):
    t = (p["text"] or "").lower()
    return "in" if "subbing in" in t else "out" if "subbing out" in t else None


ON_SURE, ON_LIKELY, UNSURE, OFF = 3, 2, 1, 0


def _status_runs(evs, n, was_on):
    """One man's period: his events [(index, kind)], kind in/out/act, -> [(from, to, level)] covering
    0..n. A man's own events pin down where he was. "in" means he was off before it and on after;
    "out" the reverse; an action means he was on. Two events that disagree ("in", then "in" again)
    mean a line the scorer never logged: the gap between them is UNSURE."""
    if not evs:
        return [(0, n, UNSURE if was_on else OFF)]
    runs = []
    k0, kind0 = evs[0]
    runs.append((0, k0, OFF if kind0 == "in" else ON_SURE if kind0 == "out" else ON_LIKELY))
    for (ka, a), (kb, b) in zip(evs, evs[1:]):
        if a in ("in", "act") and b in ("out", "act"):
            lvl = ON_SURE if (a == "in" or b == "out") else ON_LIKELY
        elif a == "out" and b == "in":
            lvl = OFF
        else:
            lvl = UNSURE
        runs.append((ka, kb, lvl))
        if a == "act":
            runs[-2] = runs[-2]
    kl, kind = evs[-1]
    runs.append((kl, n, OFF if kind == "out" else ON_SURE if kind == "in" else ON_LIKELY))
    return runs


def _sub_blocks(pp, team_of, team):
    """{play position: position its substitution takes effect}. One stoppage's changes count
    together, even with a free throw logged between them: when a block leaves the team a man up
    or down, it runs on to the next block at that clock. ESPN logs a stoppage's subs on either side
    of the play that caused it, so a block takes effect after the last play at its clock by a man it
    takes out, or at the first by a man it brings in; never past the team's next block at that clock,
    nor before where its previous one took effect."""
    place = {}
    i, n = 0, len(pp)
    floor = 0          # where the team's previous block took effect: no block takes effect before it
    while i < n:
        p = pp[i]
        if p["tid"] != SUB or not p["ath"] or team_of.get(p["ath"][0]) != team:
            i += 1
            continue
        clock = p["clock"]
        members, net, j = [], 0, i
        while j < n and pp[j]["clock"] == clock:
            q = pp[j]
            if q["tid"] == SUB and q["ath"] and team_of.get(q["ath"][0]) == team:
                members.append(j)
                net += 1 if _sub_kind(q) == "in" else -1
                if net == 0 and not (j + 1 < n and pp[j + 1]["tid"] == SUB):
                    j += 1
                    break
            elif q["tid"] != SUB and net == 0:
                # a balanced block ends at the first play that isn't a substitution. Until Dec 3 2026 it ran
                # on when the other team's subs followed, so a later block at the same clock (after the
                # second free throw, say) was placed before that free throw: the shooter went out, then
                # "acted", and stayed on the floor for the rest of the period in place of a man who was on
                break
            j += 1
        # A man the block takes out who acts at this clock after it: the feed logged the stoppage's subs
        # before the play that caused it (an offensive foul's turnover, the foul that sends the other side
        # to the line). He cannot act after leaving, so the block takes effect after his last such play,
        # unless a man it brings in acts first (then the feed contradicts itself and the block stays).
        # Dec 3 2026: 69 possessions of 2026-27 had been credited to a ten with the incoming men already on.
        # Tested and not kept: reaching past this clock to the next live play (a man logged out at 3:42 who
        # rebounds at 3:41) took 2026-27's fives holding a man leaving and his replacement from 41 to 17, but
        # changed the ten in 470 possessions and broke the credit rule in 11 more games.
        outs = {pp[m]["ath"][0] for m in members if _sub_kind(pp[m]) == "out"}
        ins = {pp[m]["ath"][0] for m in members if _sub_kind(pp[m]) == "in"}
        at, last_out, first_in, k = i, None, None, i
        mine = set(members)
        while k < n and pp[k]["clock"] == clock:
            q = pp[k]
            if q["tid"] == SUB and k not in mine and q["ath"] and team_of.get(q["ath"][0]) == team:
                # the team's next substitution at this clock: never past it. A man taken out and sent
                # straight back in to shoot a technical's free throws acts after both; moving this block
                # past the one that returns him left the team four men (5 games of three seasons)
                break
            if q["tid"] != SUB and q["ath"]:
                if first_in is None and any(a in ins for a in q["ath"]):
                    first_in = k
                if any(a in outs for a in q["ath"]):
                    last_out = k
            k += 1
        if last_out is not None and (first_in is None or first_in > last_out):
            at = last_out + 1
        else:
            # The mirror: a man the block brings in who acts at this clock before it (the defensive rebound
            # of the last free throw, the foul that stopped play) shows the feed logged the subs after the
            # play. The block takes effect at his first such play, back to the last play at this clock by a
            # man it takes out, and never past an earlier substitution of the team's, nor before where
            # that one took effect (a man sent out, rebounding the free throw, then sent back in: the first
            # block goes after his rebound, so this one cannot go before it: 2 games). Dec 3 2026: 54 possessions of
            # 2026-27 credited a man on his way out alongside his replacement, dropping a third man who
            # was on the floor.
            k = i - 1
            while k >= floor and pp[k]["clock"] == clock:
                q = pp[k]
                if q["tid"] == SUB:
                    if q["ath"] and team_of.get(q["ath"][0]) == team:
                        break
                elif q["ath"]:
                    if any(a in outs for a in q["ath"]):
                        break
                    if any(a in ins for a in q["ath"]):
                        at = k
                k -= 1
        for m in members:
            place[m] = at
        floor = at
        i = max(j, members[-1] + 1)
    return place


FOUL, TECH, TOV = "519", "521", "598"
TIMEOUTS, CHALLENGES = {"580", "579", "578"}, {"215", "216"}
# Plays that only happen with the ball dead, so a substitution can sit right before them: a substitution row,
# a free throw, a dead-ball rebound (between free throws), a timeout, a challenge, a technical, a jump ball.
_DEAD_AT = {SUB, FT, DEADREB, TECH, JUMP} | TIMEOUTS | CHALLENGES
# Plays after which the ball is dead: a foul, a technical, a dead-ball rebound, a timeout, a challenge, a
# substitution row, a jump ball, the end of a period. A turnover is dead only without a steal (a travel, a
# ball out of bounds); a free throw only when made or followed by another; a made basket only in the last
# minute of the second half or an overtime, when the clock stops on it.
_DEAD_AFTER = {FOUL, TECH, DEADREB, SUB, JUMP} | TIMEOUTS | CHALLENGES | END_IDS
# Plays that only continue live play: a live rebound, a steal, a block. Nothing changes just before one,
# whatever ESPN logged between it and the play it continues (A&M-Corpus Christi at Louisiana, Nov 6 2026:
# a bench technical and its turnover sit between a missed last free throw and the rebound of it).
_LIVE_AT = {OREB, DREB, STEAL, BLOCK}


def _dead_ball(pp, k):
    """Can a substitution take effect at play k (between pp[k-1] and pp[k]) of a period? Only at a period's
    edges or with the ball dead (above). Never between a shot and its rebound, a steal and the turnover it
    caused, or a made basket and the inbound with the clock running; never just before a live rebound, a
    steal or a block."""
    n = len(pp)
    if k <= 0 or k >= n:
        return True
    a, b = pp[k - 1], pp[k]
    if b["tid"] in _LIVE_AT:
        return False
    if b["tid"] in _DEAD_AT or a["tid"] in _DEAD_AFTER:
        return True
    if a["tid"] == FT:
        return bool(a["scoring"]) or (b["tid"] == FT and b["clock"] == a["clock"])
    if a["tid"] == TOV:
        near = pp[max(0, k - 3):min(n, k + 2)]
        return not any(q["tid"] == STEAL and q["clock"] == a["clock"] for q in near)
    if a["scoring"] and a["period"] >= 2 and a["clock"] <= 60.0:
        return True
    return False


def _log_states(evs, men, n, carry):
    """ESPN's substitution log, man by man and play by play: {eid: [state]} with "in", "out", or None where
    the log contradicts itself (two "in" rows with no "out" between them, or a period that opens against the
    state the last one ended in). Only a man's own substitution rows count, at the play each takes effect
    (_sub_blocks); his plays do not. `carry` is each man's state at the end of the previous period (before
    the first: the box's starters in, everyone else out). -> (states, carry for the next period)."""
    states, nxt = {}, {}
    for a in sorted(men):
        subs = sorted(((k, kind) for k, kind in evs.get(a, ()) if kind in ("in", "out")), key=lambda x: x[0])
        c0 = carry.get(a, "out")
        if not subs:
            states[a], nxt[a] = [c0] * n, c0
            continue
        arr = [None] * n
        k0, first = subs[0]
        before = "in" if first == "out" else "out"
        for k in range(0, min(k0, n)):
            arr[k] = before if c0 in (None, before) else None
        for (ka, kind_a), (kb, kind_b) in zip(subs, subs[1:]):
            for k in range(ka, min(kb, n)):
                arr[k] = kind_a if kind_a != kind_b else None
        kl, last = subs[-1]
        for k in range(kl, n):
            arr[k] = last
        states[a], nxt[a] = arr, last
    return states, nxt


def _change(seq, k, x=None, y=None, lo=0, hi=0):
    """(men in, men out) between plays k-1 and k of a side's fives, with y in x's place over [lo, hi)."""
    f = lambda j: (seq[j][0] - {x}) | {y} if x is not None and lo <= j < hi else seq[j][0]  # noqa: E731
    a, b = f(k - 1), f(k)
    return frozenset(b - a), frozenset(a - b)


def _allowed(x, y, lo, hi, log, pp, seq):
    """May the repair put y on in x's place over plays [lo, hi)? Only where the play-by-play itself says so:
    at every play ESPN's substitution log has x out or y in, and never x in or y out; and every change of
    personnel the move makes or alters (at lo, at hi) falls with the ball dead (_dead_ball) and puts on
    nobody the log has out there and takes off nobody it has in (where the five goes back to the
    reconstruction's at hi, that change is the move's too). A change the move removes needs nothing:
    moving a man's entry from his first play (often live) back to the dead ball before it is the usual
    correction. A man the log took out who is then credited with a stray play may be taken back off;
    nothing may go against the log."""
    n = len(pp)
    for k in (lo, hi):
        if 0 < k < n:
            new = _change(seq, k, x, y, lo, hi)
            if (new[0] or new[1]) and new != _change(seq, k):
                if not _dead_ball(pp, k):
                    return False
                if any(log.get(m) and log[m][k] == "out" for m in new[0]) or any(log.get(m) and log[m][k] == "in" for m in new[1]):
                    return False
    lx, ly = log.get(x), log.get(y)
    for j in range(lo, hi):
        sx, sy = (lx[j] if lx else None), (ly[j] if ly else None)
        if sx == "in" or sy == "out" or (sx != "out" and sy != "in"):
            return False
    return True


def _durations(pp):
    """Seconds each play's five is on the floor: down to the next play's clock (the last to 0:00),
    as rebuild_game credits them."""
    return [max(0.0, pp[k]["clock"] - (pp[k + 1]["clock"] if k + 1 < len(pp) else 0.0)) for k in range(len(pp))]


def _repair(seq, lv, men, dur, need, log, pp, min_gain=30.0):
    """Correct a side's lineups where the play-by-play itself shows the reconstruction wrong. A move swaps x
    (in the five) for y (out of it) over part of a stretch where the two are equally likely and x is not sure
    of being on: the same as filling in a missing pair of substitution rows, or moving one. Only moves the play-by-play allows are considered (_allowed: ESPN's substitution log
    has x out or y in throughout and never the reverse, and both ends fall with the ball dead). The box
    minutes come from the same feed, so they cannot settle anything on their own: they only choose among
    allowed moves (`need`, box seconds minus reconstructed, for the whole game, updated in place; greedy,
    best gain first). Men in a fixed order (sorted ids): until Dec 3 2026 they were walked in a set's order,
    so a tie between two moves went one way or the other with the process's hash seed.
    Returns seconds moved."""
    moved = 0.0
    n = len(seq)
    order = sorted(men)
    dead = [_dead_ball(pp, k) for k in range(n + 1)]
    for _ in range(40):
        best = None
        for x in order:
            for y in order:
                if x == y or abs(need.get(x, 0.0)) < 60.0 and abs(need.get(y, 0.0)) < 60.0:
                    continue
                k = 0
                while k < n:
                    ok = lambda j: x in seq[j][0] and y not in seq[j][0] and lv[y][j] == lv[x][j] and OFF < lv[x][j] < ON_SURE  # noqa: E731
                    if not ok(k):
                        k += 1
                        continue
                    a = k
                    while k < n and ok(k):
                        k += 1
                    b = k                                    # the stretch is [a, b)
                    # a window [lo, hi) of it, each end at the stretch's edge or a dead ball inside it: at an
                    # edge one boundary moves (a man's entry taken back to the dead ball before his first
                    # play); inside, a pair of unlogged substitutions is filled in. Until Dec 3 2026 only the
                    # edges counted, which put most moves in live play (_allowed now refuses those)
                    cut = [m for m in range(a + 1, b) if dead[m]]
                    cum = [0.0]
                    for m in range(a, b):
                        cum.append(cum[-1] + dur[m])
                    nx, ny = need.get(x, 0.0), need.get(y, 0.0)
                    for lo in [a] + cut:
                        for hi in cut + [b]:
                            if hi <= lo:
                                continue
                            d = cum[hi - a] - cum[lo - a]
                            gain = abs(nx) + abs(ny) - abs(nx + d) - abs(ny - d)
                            if gain > min_gain and (best is None or gain > best[0]) and _allowed(x, y, lo, hi, log, pp, seq):
                                best = (gain, x, y, lo, hi, d)
        if best is None:
            break
        _, x, y, lo, hi, d = best
        for j in range(lo, hi):
            five, firm = seq[j]
            seq[j] = ((five - {x}) | {y}, firm)
        need[x] = need.get(x, 0.0) + d
        need[y] = need.get(y, 0.0) - d
        moved += d
    return moved


def lineups_from_subs(g, plays, need=None, reseed=True):
    """{play index i: {team id: frozenset of five}}. Each man's events bound where he was
    (_status_runs); at each play the five are the men most surely on, sure first, then likely,
    then unsure, and among equals the men already out there. `clean` counts the plays that needed
    no judgment: exactly five men at ON_SURE or ON_LIKELY.

    Each period starts from the five that ended the last one (the box's starters in the first), so a
    tie among men with no event yet goes to the men already out there; it went to the lower player id
    until Nov 2026. With `need` ({team: {eid: box seconds - reconstructed seconds}}), the teams in it are
    repaired (_repair: only where ESPN's substitution log allows it and with the ball dead; the box minutes
    choose among allowed moves) and `repaired` says how many seconds moved."""
    team_of = _team_of(g)
    d1 = [t for t in (g["home"], g["away"]) if t not in g["non_d1"]]
    out = {}
    clean = total = 0
    clean_t, total_t = defaultdict(int), defaultdict(int)
    repaired = defaultdict(float)
    prev = defaultdict(set)
    for p in g["players"]:
        if p["starter"]:
            prev[p["team"]].add(p["eid"])
    # ESPN's substitution log, carried from period to period (_log_states): what the repair may not contradict
    log_carry = {t: {p["eid"]: ("in" if p["starter"] else "out") for p in g["players"] if p["team"] == t} for t in d1}
    for period in sorted({p["period"] for p in plays if p["period"]}):
        pp = [p for p in plays if p["period"] == period]
        n = len(pp)
        dur = _durations(pp)
        cur = {}
        for t in d1:
            place = _sub_blocks(pp, team_of, t)
            evs = defaultdict(list)
            for k, p in enumerate(pp):
                if p["tid"] == SUB:
                    if p["ath"] and k in place:
                        evs[p["ath"][0]].append((place[k], _sub_kind(p) or "act"))
                    continue
                for a in p["ath"]:
                    if team_of.get(a) == t:
                        evs[a].append((k, "act"))
            men = set(evs) | prev[t]
            lv = {}
            for a in men:
                e = sorted(evs.get(a, ()), key=lambda x: x[0])
                arr = [0] * (n + 1)
                for a0, b0, lvl in _status_runs(e, n, a in prev[t]):
                    for k in range(a0, b0):
                        arr[k] = lvl
                for k, kind in e:
                    if kind == "act":
                        arr[k] = ON_SURE
                    elif kind == "in":
                        arr[k] = ON_SURE
                    elif kind == "out":
                        arr[k] = OFF
                lv[a] = arr
            five = set(prev[t]) if reseed else set()   # re-seeded from the five that ended the last period
            seq = []
            for k in range(n):
                ranked = sorted((a for a in men if lv[a][k] > OFF), key=lambda a: (-lv[a][k], a not in five, a))
                pick = ranked[:5]
                firm = sum(1 for a in men if lv[a][k] >= ON_LIKELY)
                seq.append((set(pick), firm == 5))
                five = set(pick)
            log, log_carry[t] = _log_states(evs, men | set(log_carry[t]), n, log_carry[t])
            if need and t in need:
                repaired[t] += _repair(seq, lv, men, dur, need[t], log, pp)
            cur[t] = seq
            prev[t] = set(seq[-1][0]) if seq else prev[t]
        for k, p in enumerate(pp):
            if p["tid"] not in NON_ACTION:
                total += len(d1)
                for t in d1:
                    c = cur[t][k][1]
                    clean += c
                    clean_t[t] += c
                    total_t[t] += 1
            out[p["i"]] = {t: frozenset(cur[t][k][0]) for t in d1}
    return out, {"fixes": total - clean, "seed_over": 0, "clean": clean / total if total else 0.0,
                 "clean_t": {t: clean_t[t] / total_t[t] if total_t[t] else 0.0 for t in d1}, "repaired": dict(repaired)}


# ---------------------------------------------------------------- the game
COUNT = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf",
         "rim_a", "rim_m", "pnt_a", "pnt_m", "mid_a", "mid_m", "c3_a", "c3_m", "ab3_a", "ab3_m",
         "rim_ast", "mid_ast", "three_ast", "ast_rim", "ast_three", "dunk_a", "dunk_m",
         "tr_a", "tr_m", "tr_pts", "pb_a", "pb_m", "uast_m", "dist", "loc_a")
ON = ("poss", "pts", "fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "oreb", "dreb", "tov", "stl", "blk", "ast")
ZKEY = {"rim": "rim", "paint": "pnt", "mid": "mid", "c3": "c3", "ab3": "ab3"}


def _zero(keys):
    return {k: 0.0 for k in keys}


class Row:
    __slots__ = ("sec", "c", "cg", "t", "o", "tg", "og", "poss_o", "poss_d", "poss_og", "poss_dg")

    def __init__(self):
        self.sec = 0.0
        self.c, self.cg = _zero(COUNT), _zero(COUNT)
        self.t, self.o, self.tg, self.og = _zero(ON), _zero(ON), _zero(ON), _zero(ON)
        self.poss_o = self.poss_d = self.poss_og = self.poss_dg = 0.0


def overtimes(players, home, away, periods=None, complete=False):
    """The overtimes a game had, from its play-by-play periods and both teams' box minutes (200, and 25 more an
    overtime).

    B228 (Dec 2026): the count was the last period in the log less two, and ESPN's log can stop before the overtime
    (Towson at UNC Wilmington and Grambling at Southern, 2024-25: 225 minutes a side, 0 overtimes), hold one that was
    never played, or run a half as two quarters (the 2018 NIT). Every man's share of his team's minutes is over
    40 + 5 an overtime, so a missed one read 12% high. Now: where both teams' minutes say the same number, within 3
    minutes, that number stands, but for one case. A complete log (final score, box lines matched) that already
    logs an overtime keeps its count over a larger one from the minutes (Harvard-Columbia, Jan 31 2020: two
    overtimes played, 300 minutes listed). Where the two boxes disagree or fit nothing, the log's count stands;
    with no log, the home team's minutes, as before.

    Five games list every man under both teams (Wisconsin v Tennessee, 2016; Kansas State v Bradley, 2019): 400
    minutes a side, which read as eight overtimes and cut both teams' tempo in half for the night. There the
    minutes are the two teams' together, so each side's are half."""
    ids = [{p.get("eid") for p in players if p["team"] == t and not p["dnp"]} for t in (home, away)]
    sides = 2 if len(ids[0] & ids[1]) >= 5 else 1

    def minutes(t):
        return sum((p["min"] or 0) for p in players if p["team"] == t and not p["dnp"]) / sides
    said = []
    for t in (home, away):
        m = minutes(t)
        k = max(0, round((m - 200) / 25))
        said.append(k if abs(m - 200 - 25 * k) <= 3 else None)
    box = said[0] if said[0] is not None and said[0] == said[1] else None
    if periods is None:
        if box is not None:
            return box
        return max(0, round((minutes(home) - 200) / 25))
    log = max(0, periods - 2)
    if box is None or (box > log > 0 and complete):
        return log
    return box


def box_only(g, team_of):
    """A game with a box score and no play-by-play: it counts for box stats and nothing else."""
    home, away = g["home"], g["away"]
    opp = {home: away, away: home}
    keys = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")
    tb = {t: _zero(keys) for t in (home, away)}
    rows = []
    for b in g["players"]:
        if b["dnp"] or b["team"] not in tb:
            continue
        for k in keys:
            tb[b["team"]][k] += b[k]
        if b["team"] not in g["non_d1"]:
            rows.append({"eid": b["eid"], "team": b["team"], "sec": 0.0, "min": b["min"], "starter": b["starter"], "box": {k: b[k] for k in keys},
                         "c": None, "cg": None, "t": None, "o": None, "tg": None, "og": None, "poss": [0, 0, 0, 0]})
    ot = overtimes(g["players"], home, away)
    team = [{"team": t, "opp": opp[t], "home": t == home, "pts": g["teams"][t]["score"], "opp_pts": g["teams"][opp[t]]["score"], "poss": 0.0, "opp_poss": 0.0, "poss_g": 0.0,
             "box": tb[t], "pbp": _zero(ON), "pbp_g": _zero(ON), "ot": ot} for t in (home, away)]
    return {"rows": rows, "team": team, "stints": [], "shots": [], "poss": [], "gate": {"gid": g["gid"], "plays": 0, "lineups": "none", "five": {}, "ot": ot, "score_ok": False, "box_players": 0, "box_match": 0, "pts_match": 0, "players": 0, "minutes_off": 0, "fga": 0, "loc": 0, "fixes": 0, "audit": None, "ft_open": 0, "ft_nofoul": 0, "mid_trip": 0, "tech_out": 0, "tech_over": 0, "poss_logged": 0, "other_starts": 0, "log_gap": 0}}


AUDIT_TOL = 1e-6


def conservation(rows, team_rows, st_rows, d1):
    """The game's credit check, each D1 side: its players' offensive and defensive possessions are each
    exactly 5 x the team's and the opponent's, their on-court points for and against 5 x each side's
    play-by-play points, and the stints give every player the same four numbers as his row.
    -> {"ok", "dev" (the largest gap), "why" (the first failure, or None)}. audit_onoff.py runs the same
    sums on the season tables before anything is published."""
    T = {t["team"]: t for t in team_rows}
    fails, worst = [], 0.0
    st = {}
    for s in st_rows:
        h5, a5 = s[3], s[4]
        for five, a, b in ((h5, 6, 6 + len(ON)), (a5, 6 + len(ON), 6)):
            for e in five:
                v = st.setdefault(e, [0.0, 0.0, 0.0, 0.0])
                v[0] += s[a + 0]
                v[1] += s[b + 0]
                v[2] += s[a + 1]
                v[3] += s[b + 1]
    for t in d1:
        o = T[t]["opp"]
        mine = [r for r in rows if r["team"] == t]
        got = [0.0, 0.0, 0.0, 0.0]
        for r in mine:
            if r["t"] is None:
                continue
            mine_v = (r["poss"][0] + r["poss"][2], r["poss"][1] + r["poss"][3], r["t"]["pts"] + r["tg"]["pts"], r["o"]["pts"] + r["og"]["pts"])
            for i in range(4):
                got[i] += mine_v[i]
            sv = st.get(r["eid"], [0.0, 0.0, 0.0, 0.0])
            gap = max(abs(a - b) for a, b in zip(mine_v, sv))
            if gap > AUDIT_TOL:
                fails.append(f"{t}: stints give {r['eid']} {sv}, his row {list(mine_v)}")
                worst = max(worst, gap)
        want = (5 * T[t]["poss"], 5 * T[t]["opp_poss"], 5 * T[t]["pbp"]["pts"], 5 * T[o]["pbp"]["pts"])
        for name, a, b in zip(("offensive possessions", "defensive possessions", "points for", "points against"), got, want):
            if abs(a - b) > AUDIT_TOL:
                fails.append(f"{t}: players' {name} {a:g}, 5 x the team's {b:g}")
                worst = max(worst, abs(a - b))
    return {"ok": not fails, "dev": round(worst, 3), "why": fails[0] if fails else None}


# A repaired side may keep one man more than a minute off the box. Measured Nov 2026 on 932 clean
# 2025-26 games with real substitution rows deleted from one side, scored on that side's minute-by-minute
# floor time (what the Rotation Map draws) against the untouched game: allowing one passes 732 sides
# instead of 721 (one pair deleted) and 578 instead of 531 (two), misplacing 0.47% and 0.87% of the
# side's floor time against 0.48% and 0.83%, 95th percentile 1.8% and 2.4% either way. The old gate,
# on the same damaged games, passed 724 and 420 at 0.65% and 0.94%. Its worst case was lower (4.6%,
# 3.8% against 6.0%, 7.2%).
REPAIR_MAX_OFF = 1


def _off(r, d1):
    """{team: players more than a minute off the box}, {team: {eid: box seconds - reconstructed}}."""
    off, need = {t: 0 for t in d1}, {t: {} for t in d1}
    for x in r["rows"]:
        if x["team"] in off and (x["min"] or x["sec"]):
            need[x["team"]][x["eid"]] = x["min"] * 60.0 - x["sec"]
            off[x["team"]] += abs(x["sec"] / 60.0 - x["min"]) > 1.0
    return off, need


def rebuild_game(g):
    """_rebuild_game, then the lineup repair (Nov 2026; limited to the play-by-play's own evidence Dec 3 2026)
    for each side whose substitution log leaves men more than a minute off the box: only corrections ESPN's
    substitution log allows, with the ball dead (_repair, _allowed); kept only for a side it brings to at
    most REPAIR_MAX_OFF men more than a minute off, and recorded in the gate's `sides`. The repair never
    decides whether a game qualifies (Dec 3 2026): the figures the gate reads are kept as the substitution
    log left them, in the gate's `before_repair` and each side's `off_before`, and season.py judges a game on
    those. The repair only refines the lineups of games that qualify without it."""
    r = _rebuild_game(g)
    gate = r["gate"]
    d1 = [t for t in (g["home"], g["away"]) if t not in g["non_d1"]]
    off, need = _off(r, d1)
    off0 = dict(off)
    before = {"minutes_off": gate.get("minutes_off", 0), "five": dict(gate.get("five") or {}), "clean": gate.get("clean"),
              "clean_t": dict(gate.get("clean_t") or {})}
    moved = {}
    if gate["lineups"] == "subs" and any(off.values()):
        trial = _rebuild_game(g, {t: dict(need[t]) for t in d1 if off[t]})          # copies: _repair spends them
        off2, _ = _off(trial, d1)
        good = [t for t in d1 if off[t] and off2[t] <= REPAIR_MAX_OFF and off2[t] < off[t]]
        if good:
            r = trial if len(good) == sum(1 for t in d1 if off[t]) else _rebuild_game(g, {t: dict(need[t]) for t in good})
            gate = r["gate"]
            off, _ = _off(r, d1)
            moved = {t: round(gate["repaired"].get(t, 0.0), 1) for t in good if gate["repaired"].get(t, 0.0) > 0}
            gate["before_repair"] = before
    b5, bc = before["five"], before["clean_t"]
    gate["sides"] = {t: {"five": round(b5.get(t, 0.0), 4), "clean": round(bc.get(t, 0.0), 4) if gate["lineups"] == "subs" else None,
                         "off": off[t], "off_before": off0[t], "repaired": t in moved, "moved_sec": moved.get(t, 0.0)} for t in d1}
    return r


def _between(p):
    """What ESPN can log between a basket and its late rebound at one clock: fouls, substitutions, timeouts."""
    return p["tid"] in (SUB, PFOUL, TFOUL) or p["tid"] in NON_ACTION or "foul" in (p.get("type") or "").lower()


def rebound_first(plays):
    """ESPN sometimes logs an offensive rebound after the basket it led to, at the same clock, at times
    with a foul or a substitution in between. A team cannot rebound its own made basket, so the rebound goes
    back in front of the shot: the putback counts, and the made basket no longer ends a possession the
    rebound then reopens. A free throw in between (an and-one's miss can be rebounded) leaves it alone."""
    out = list(plays)
    for i in range(1, len(out)):
        b = out[i]
        if b["tid"] != OREB:
            continue
        j = i - 1
        while j >= 0 and out[j]["period"] == b["period"] and out[j]["clock"] == b["clock"] and _between(out[j]):
            j -= 1
        if j < 0:
            continue
        a = out[j]
        if (a.get("shooting") and a.get("scoring") and a["tid"] != FT and a["team"] == b["team"]
                and a["period"] == b["period"] and a["clock"] == b["clock"]):
            out[j:i + 1] = [b] + out[j:i]
    return out


def _rebuild_game(g, need=None, reseed=True):
    home, away = g["home"], g["away"]
    teams = (home, away)
    opp = {home: away, away: home}
    d1 = [t for t in teams if t not in g["non_d1"]]
    team_of = _team_of(g)
    # Chronological: period, then clock. The sort is stable, so one clock keeps logged order.
    plays = sorted((p for p in g["plays"] if p["period"]), key=lambda p: (p["period"], -p["clock"]))
    if not plays:
        return box_only(g, team_of)
    plays = rebound_first(plays)

    if g.get("fives"):
        fives, lfix = {}, {"fixes": 0, "seed_over": 0}
        cur = {t: frozenset() for t in d1}
        for p in plays:
            f = g["fives"].get(p["pid"])
            if f:
                cur = {t: frozenset(f[t]) for t in d1 if t in f} or cur
            fives[p["i"]] = cur
        lsource = "cbbd"
    elif any(p["tid"] == SUB for p in plays):
        fives, lfix = lineups_from_subs(g, plays, need, reseed)
        lsource = "subs"
    else:
        fives, lfix, lsource = {}, {"fixes": 0, "seed_over": 0}, "none"
    have_lineups = bool(fives)

    # the last shot of a free-throw trip: no later free throw by that team before the clock moves. Where the feed
    # names the shot ("makes free throw 1 of 2", 2026-27 on), a shot that is not the trip's last is not, though the
    # clock ticks between the shots: the next free throw by that team before any other action is the trip's next.
    # Until Dec 2026 a tick made a made first shot the last, so the possession closed on it and the second shot
    # opened a new one for the same team (B58)
    last_ft = set()
    for i, p in enumerate(plays):
        if p["tid"] != FT:
            continue
        later = False
        for q in plays[i + 1:]:
            if q["period"] != p["period"] or q["clock"] < p["clock"]:
                break
            if q["tid"] == FT and q["team"] == p["team"]:
                later = True
                break
        m = FT_OF.search(p["text"] or "")
        if not later and m and int(m.group(1)) < int(m.group(2)):
            for q in plays[i + 1:]:
                if q["period"] != p["period"]:
                    break
                if q["tid"] == FT and q["team"] == p["team"]:
                    later = True
                    break
                if q["tid"] not in (SUB, PFOUL, TFOUL, DEADREB) and q["tid"] not in NON_ACTION:
                    break
        if not later:
            last_ft.add(p["i"])
    # technical-foul free throws don't change possession: at a clock with a technical on the other side, unless
    # the other side also committed a personal foul there that gave free throws of its own (a flagrant's, a fight's,
    # a foul in the bonus): the team then shoots more than its technicals' two shots each, and a personal foul's
    # free throws go to the team that has or gets the ball, so that trip is an ordinary one, the technical's shots
    # with it. Until Dec 2026 all of them read as a technical's, and the points of those taken by the side without
    # the ball left the possession log (85 clocks in 81 games of 2026-27, 13 points off the log; B58). A personal foul with no free throws of its own (a common foul outside the bonus,
    # an offensive foul) leaves the technical's two shots as they were: the team that had the ball keeps it.
    tech = defaultdict(int)
    for p in plays:
        if p["tid"] == TFOUL and p["team"] in teams:
            tech[(p["period"], p["clock"], opp[p["team"]])] += 1
    pfoul = {(p["period"], p["clock"], opp[p["team"]]) for p in plays if p["tid"] == PFOUL and p["team"] in teams}
    shots_at = defaultdict(int)
    for p in plays:
        if p["tid"] == FT and p["team"] in teams:
            shots_at[(p["period"], p["clock"], p["team"])] += 1
    for key in [k for k in tech if k in pfoul and shots_at[k] > 2 * tech[k]]:
        del tech[key]

    rows = defaultdict(Row)
    stints = []
    shots = []
    plog = []
    team_t = {t: _zero(ON) for t in teams}
    team_tg = {t: _zero(ON) for t in teams}
    team_gar = {t: 0.0 for t in teams}
    team_nongar_sec = 0.0
    gar_sec = 0.0

    five_events = {t: 0 for t in d1}
    events = 0
    act_in, act_all = 0, 0
    ft_open = ft_nofoul = 0                       # possessions opened by free throws; those with no foul found
    mid_trip = 0                                  # possessions opened by a trip's later shot or an and-one (B58)
    tech_out = defaultdict(float)                 # technical free throws' points on no possession of the shooter's
    tech_at = defaultdict(int)                    # the same, by (period, clock, team): never more than 2 a technical

    for period in sorted({p["period"] for p in plays}):
        pp = [p for p in plays if p["period"] == period]
        clock_prev = period_length(period)
        # possession state
        off, open_, garbage, made_pending = None, False, False, None
        last_made = None                         # (team, scorer) of the basket that closed the last possession
        last_change, last_oreb = None, None      # (clock, team) of the last change of possession / offensive rebound
        miss, dead = None, None                  # [team, blocked] of a live miss nobody has rebounded yet; (clock, team)
                                                 # of the dead-ball rebound of one (t_in only: see DEADREB)
        stint = None
        cred = None                              # the stint the open possession's counts go to (its opening ten)
        run_at = {}                              # play index -> the stint on the floor at that play
        cur_p = None                             # the possession being logged
        why, why_at = "period", period_length(period)   # how the last one ended, and when
        to_pending = 0                           # since the last action: 2 a team timeout, 1 a media timeout
        to_by = None                             # the team that called the last team timeout since then

        def ten_key(on, g_flag):
            return (tuple(sorted(on.get(home, ()))), tuple(sorted(on.get(away, ()))), g_flag)

        def stint_for(on, g_flag):
            nonlocal stint
            key = ten_key(on, g_flag)
            if stint is None or stint["key"] != key:
                stint = {"key": key, "period": period, "start": clock_prev, "end": clock_prev, "t": {home: _zero(ON), away: _zero(ON)}, "g": g_flag}
                stints.append(stint)
            return stint

        def score_at(p):
            return (p.get("score_home") or 0), (p.get("score_away") or 0)

        def foul_before(k, team):
            """The other team's personal foul that sent `team` to the line at play k: back past
            substitutions, timeouts, other fouls and the trip's own earlier free throws, within
            FOUL_GAP seconds; None if an action comes first (the feed lost the foul)."""
            c = pp[k]["clock"]
            for j in range(k - 1, -1, -1):
                q = pp[j]
                if q["clock"] - c > FOUL_GAP:
                    return None
                if q["tid"] == PFOUL and q["team"] == opp[team]:
                    return q
                if q["tid"] in (SUB, PFOUL, TFOUL, DEADREB) or q["tid"] in NON_ACTION or (q["tid"] == FT and q["team"] == team):
                    continue
                return None
            return None

        def credit_stint(src, src_run):
            """The stint a new possession's counts go to: its ten (src) and its garbage flag."""
            key = ten_key(src, garbage)
            if src_run is not None and src_run["key"] == key:
                return src_run                   # the run on the floor at the foul (or now)
            on_now = stint["key"][:2] if stint is not None else None
            if on_now == key[:2]:
                return stint_for(src, garbage)   # the ten on the floor now, with this possession's flag
            # the foul's ten under another garbage flag: a stint of no seconds that only carries counts,
            # placed before the run on the floor now so the list stays in time order
            s = {"key": key, "period": period, "start": clock_prev, "end": clock_prev, "t": {home: _zero(ON), away: _zero(ON)}, "g": garbage}
            stints.insert(len(stints) - 1 if stint is not None and stints and stints[-1] is stint else len(stints), s)
            return s

        def start_poss(team, p, k=None):
            nonlocal off, open_, garbage, cur_p, to_pending, to_by, cred, ft_open, ft_nofoul, mid_trip, dead
            off, open_ = team, True
            if p["tid"] == FT:
                m = FT_OF.search(p["text"] or "")
                mid_trip += bool(m and (int(m.group(1)) > 1 or (m.group(0) == "free throw 1 of 1" and why == "made" and last_made == (team, (p["ath"] or [None])[0]))))
            h, a = score_at(p)
            lead = abs(h - a)
            leader = home if h > a else away if a > h else None
            garbage = is_garbage(lead, leader == team, seconds_left_in_game(period, p["clock"]))
            # the margin before this play, for the team with the ball
            pre_h, pre_a = h, a
            if p.get("scoring") and p["team"] in teams:
                v = 1 if p["tid"] == FT else (3 if is_three(p) else 2)
                pre_h, pre_a = (h - v, a) if p["team"] == home else (h, a - v)
            margin = (pre_h - pre_a) if team == home else (pre_a - pre_h)
            t0 = why_at if why_at >= p["clock"] else p["clock"]
            # the ten this possession is credited to: on the floor at its opening event, or at the foul
            src, src_run = fives.get(p["i"]) or {}, run_at.get(p["i"])
            if p["tid"] == FT and k is not None:
                ft_open += 1
                f = foul_before(k, team)
                if f is not None:
                    src, src_run = fives.get(f["i"]) or {}, run_at.get(f["i"])
                else:
                    ft_nofoul += 1
            cred = credit_stint(src, src_run)
            ck = cred["key"]
            cur_p = {"team": team, "period": period, "start": t0, "kind": why, "ato": to_pending, "margin": margin,
                     "secs_left": seconds_left_in_game(period, t0), "g": int(garbage),
                     "pts0": team_t[team]["pts"] + team_tg[team]["pts"], "five": list(ck[0] if team == home else ck[1]), "dfive": list(ck[1] if team == home else ck[0])}
            cur_p["clutch"] = int(cur_p["secs_left"] <= CLUTCH_SECONDS and abs(margin) <= CLUTCH_MARGIN)
            cur_p["ato_by"] = to_by
            to_pending, to_by = 0, None
            if why == "other":
                # The feed never logged how this one began, so its start is only its first play's clock, and a shot
                # there read as 0 seconds in. The dead-ball rebound that gave the team the ball is the real start;
                # without one there is no estimate (None), never a 0.
                cur_p["reset"] = dead[0] if dead is not None and dead[1] == team else None
            dead = None

        def tally(team, key, n=1.0):
            st = cred if cred is not None else stint
            st["t"][team][key] += n
            (team_tg if garbage else team_t)[team][key] += n

        def close(p=None):
            nonlocal off, open_, cur_p, why, why_at, cred
            if off is None:
                return
            team = off
            if cur_p is not None and cur_p["team"] == team:
                end = p["clock"] if p is not None else 0.0
                pts = team_t[team]["pts"] + team_tg[team]["pts"] - cur_p["pts0"]
                end = cur_p.get("made_at", end)
                plog.append([team, period, cur_p["start"], end, cur_p["kind"], cur_p["ato"], int(pts), cur_p["g"], cur_p["clutch"], cur_p["margin"], cur_p["five"], cur_p["dfive"],
                             cur_p.get("first"), cur_p.get("first_kind"), ato_by(cur_p)])
                cur_p = None
            tally(team, "poss")
            ck = cred["key"]
            mine, theirs = (ck[0], ck[1]) if team == home else (ck[1], ck[0])
            for a in mine:
                r = rows[a]
                if garbage:
                    r.poss_og += 1
                else:
                    r.poss_o += 1
            for a in theirs:
                r = rows[a]
                if garbage:
                    r.poss_dg += 1
                else:
                    r.poss_d += 1
            off, open_, cred = None, False, None

        def box(a, key, n=1.0):
            if a is None:
                return
            r = rows[a]
            (r.cg if garbage else r.c)[key] += n

        def onfloor_add(team, key, n=1.0):
            """A team count, to the ten it is credited to (the open possession's, else the ten on the
            floor): each man's on-court line."""
            cur = cred if cred is not None else stint
            f = cur["key"][0] if team == home else cur["key"][1]
            o = cur["key"][1] if team == home else cur["key"][0]
            for a in f:
                r = rows[a]
                (r.tg if garbage else r.t)[key] += n
            for a in o:
                r = rows[a]
                (r.og if garbage else r.o)[key] += n

        def count(team, key, n=1.0):
            tally(team, key, n)
            onfloor_add(team, key, n)

        for k, p in enumerate(pp):
            tid, clock, team = p["tid"], p["clock"], p["team"]
            on = fives.get(p["i"]) or {}
            if clock < clock_prev and stint is not None:
                dt_ = clock_prev - clock
                # time passes in the stint that was on the floor through it
                stint["end"] = clock
                for t in d1:
                    for a in (stint["key"][0] if t == home else stint["key"][1]):
                        rows[a].sec += dt_
                if stint["g"]:
                    gar_sec += dt_
                else:
                    team_nongar_sec += dt_
                clock_prev = clock
            if tid in END_IDS:
                continue

            # a made basket's possession ends at the next thing that isn't its and-one. Where the feed names the shot,
            # the scorer's own "1 of 1" with nothing but fouls, substitutions and timeouts since is the and-one, though
            # the clock ticked between the basket and the foul: until Dec 2026 the tick closed the possession on the
            # basket and the and-one opened a second one for the same team (B58)
            if made_pending is not None and tid not in (SUB, PFOUL, TFOUL) and tid not in NON_ACTION:
                t0, c0, s0 = made_pending
                made_pending = None
                and_one = tid == FT and team == t0 and (clock == c0 or (
                    s0 is not None and p["ath"][:1] == [s0] and (FT_OF.search(p["text"] or "") or [None])[0] == "free throw 1 of 1"))
                if not and_one:
                    close(p)
                    why, why_at = "made", c0
                    last_made = (t0, s0)

            cur = stint_for(on, garbage)
            cur["end"] = clock
            run_at[p["i"]] = cur
            if tid in TEAM_TIMEOUTS or tid in TV_TIMEOUTS:
                lvl = 2 if tid in TEAM_TIMEOUTS else 1
                by = team if lvl == 2 and team in teams else None
                if cur_p is None or made_pending is not None:
                    to_pending = max(to_pending, lvl)        # for the next possession
                    if lvl == 2:
                        to_by = by                           # the last team timeout's caller
                elif "first" not in cur_p:
                    cur_p["ato"] = max(cur_p["ato"], lvl)
                    if lvl == 2:
                        cur_p["ato_by"] = by
            if tid == SUB or tid in NON_ACTION:
                continue
            events += 1
            for t in d1:
                five_events[t] += len(on.get(t, ())) == 5
            act = [a for a in p["ath"] if team_of.get(a) in d1]
            act_all += len(act)
            act_in += sum(1 for a in act if a in on.get(team_of[a], ()))
            if team not in teams:
                continue
            other = opp[team]

            if p["shooting"] and tid != FT:
                if off != team:
                    if off is not None:
                        close(p)
                        why, why_at = "other", clock      # the feed missed how the last one ended
                    start_poss(team, p)
                    cur = stint_for(on, garbage)
                if cur_p is not None and "first" not in cur_p:
                    cur_p["first"], cur_p["first_kind"] = clock, "fga"
                three = is_three(p)
                made = p["scoring"]
                fam = shot_family(p)
                shooter = p["ath"][0] if p["ath"] else None
                ast = p["ath"][1] if made and len(p["ath"]) > 1 else None
                x, y = p["x"], p["y"]
                if x is not None and y is not None and x == 25 and y == 0:
                    x = y = None                     # ESPN's "no location" sits on the hoop: 3 in 4 of the shots
                                                     # there are makes, threes included (2023-24); type still places rim
                z = zone(three, fam, x, y)
                d = distance(x, y)
                since = (last_change[0] - clock) if last_change and last_change[1] == team else None
                tr = since is not None and since <= TRANSITION_SECONDS
                pb = last_oreb is not None and last_oreb[1] == team and (last_oreb[0] - clock) <= PUTBACK_SECONDS
                count(team, "fga")
                count(team, "fg3a", float(three))
                box(shooter, "fga")
                box(shooter, "fg3a", float(three))
                if z:
                    box(shooter, ZKEY[z] + "_a")
                if d is not None:
                    box(shooter, "dist", d)
                    box(shooter, "loc_a")
                if fam == "dunk":
                    box(shooter, "dunk_a")
                if tr:
                    box(shooter, "tr_a")
                if pb:
                    box(shooter, "pb_a")
                if made:
                    v = 3 if three else 2
                    count(team, "fgm")
                    count(team, "fg3m", float(three))
                    count(team, "pts", v)
                    box(shooter, "fgm")
                    box(shooter, "fg3m", float(three))
                    box(shooter, "pts", v)
                    if z:
                        box(shooter, ZKEY[z] + "_m")
                    if fam == "dunk":
                        box(shooter, "dunk_m")
                    if tr:
                        box(shooter, "tr_m")
                        box(shooter, "tr_pts", v)
                    if pb:
                        box(shooter, "pb_m")
                    if ast and team_of.get(ast) == team:
                        count(team, "ast")
                        box(ast, "ast")
                        if z == "rim":
                            box(shooter, "rim_ast")
                            box(ast, "ast_rim")
                        elif z in ("c3", "ab3"):
                            box(shooter, "three_ast")
                            box(ast, "ast_three")
                        else:
                            box(shooter, "mid_ast")
                    else:
                        box(shooter, "uast_m")
                    last_change = None               # the next possession is an inbound: not transition for anyone
                    made_pending = (team, clock, shooter)
                    if cur_p is not None:
                        cur_p["made_at"] = clock
                last_oreb = None
                miss, dead = None if made else [team, False], None
                shots.append({"eid": shooter, "team": team, "opp": other, "period": period, "clock": clock, "made": int(made),
                              "three": int(three), "x": x, "y": y, "dist": None if d is None else round(d, 1), "fam": fam, "zone": z,
                              "pb": int(pb), "tr": int(tr), "ast": ast if made else None, "g": int(garbage),
                              "t_in": since_reset(cur_p, clock), "start": None if cur_p is None else cur_p["kind"],
                              "ato": 0 if cur_p is None else cur_p["ato"], "ato_by": 0 if cur_p is None else ato_by(cur_p),
                              "clutch": 0 if cur_p is None else cur_p["clutch"]})
            elif tid == FT:
                is_tech = tech.get((period, clock, team), 0) > 0
                if off != team and not is_tech:
                    if off is not None:
                        close(p)
                        why, why_at = "other", clock      # the feed missed how the last one ended
                    start_poss(team, p, k)
                    cur = stint_for(on, garbage)
                elif off is None:
                    start_poss(team, p, k)
                    cur = stint_for(on, garbage)
                if cur_p is not None and "first" not in cur_p:
                    cur_p["first"], cur_p["first_kind"] = clock, "ft"
                a = p["ath"][0] if p["ath"] else None
                count(team, "fta")
                box(a, "fta")
                if p["scoring"]:
                    count(team, "ftm")
                    count(team, "pts")
                    box(a, "ftm")
                    box(a, "pts")
                    if is_tech and (cur_p is None or cur_p["team"] != team):
                        tech_out[team] += 1
                        tech_at[(period, clock, team)] += 1
                    if p["i"] in last_ft and not is_tech:
                        close(p)
                        last_change = None               # an inbound after a made free throw is not transition
                        why, why_at = "ft", clock
                miss, dead = [team, False] if p["i"] in last_ft and not p["scoring"] and not is_tech else None, None
            elif tid == OREB:
                count(team, "oreb")
                if p["ath"]:
                    box(p["ath"][0], "oreb")
                last_oreb = (clock, team)
                if off is None:
                    start_poss(team, p)
                if cur_p is not None and cur_p["team"] == team:
                    cur_p["reset"] = clock                # the shot clock resets on an offensive rebound
                miss, dead = None, None
            elif tid == DREB:
                if off == other:
                    close(p)
                count(team, "dreb")
                if p["ath"]:
                    box(p["ath"][0], "dreb")
                if off == team and cur_p is not None:
                    # A defensive rebound by the team that has the ball: the feed's label for a rebound of its own miss,
                    # mostly a missed last free throw (sometimes one the feed never logged), so its possession goes on.
                    # Until Dec 2026 a new one started on top of it and the open one was dropped, uncounted and
                    # unlogged: the count came out the same, but its points (the made free throw before the miss) left
                    # the possession log, in 17 of 2026-27's team-games (B58). Where the feed lost a whole possession of
                    # the other side's in between, the count is one short either way.
                    cur_p["reset"] = clock
                else:
                    why, why_at = "dreb", clock
                    start_poss(team, p)
                    cur = stint_for(on, garbage)
                    last_change = (clock, team)
                last_oreb = None
                miss, dead = None, None
            elif tid == DEADREB:
                # A miss that went out of bounds (or drew a whistle): whose ball it is now, and since when. For the
                # shot-clock estimate only; possessions, on/off and every count are as they were. The offense
                # keeping it is an offensive rebound, except off a block, where the shot clock runs on. Between free
                # throws it means nothing, so only a live miss (a field goal, the last of a trip) counts. Until
                # Dec 21 2026 the other team's next shot read 0 seconds in and the offense's ran on from the start:
                # 7 shots in 1,000 with the starts the feed lost, found reading Purdue v Penn State (401825433) by hand.
                if miss is not None and team in teams:
                    if team != miss[0]:
                        dead = (clock, team)
                    elif not miss[1] and cur_p is not None and cur_p["team"] == team:
                        cur_p["reset"] = clock
                miss = None
            elif tid == TOV:
                if off != team:
                    if off is not None:
                        close(p)
                        why, why_at = "other", clock      # the feed missed how the last one ended
                    start_poss(team, p)
                    cur = stint_for(on, garbage)
                if cur_p is not None and "first" not in cur_p:
                    cur_p["first"], cur_p["first_kind"] = clock, "tov"
                count(team, "tov")
                if p["ath"]:
                    box(p["ath"][0], "tov")
                close(p)
                last_change = None                       # transition only if a steal follows at this clock
                last_oreb = None
                miss, dead = None, None
                why, why_at = "tov", clock
            elif tid == STEAL:
                if why == "tov" and why_at == clock:
                    why = "steal"
                    last_change = (clock, team)          # a live-ball turnover: the stealing team can run
                    if cur_p is not None and cur_p["team"] == team and cur_p["start"] == clock:
                        cur_p["kind"] = "steal"
                count(team, "stl")
                if p["ath"]:
                    box(p["ath"][0], "stl")
            elif tid == BLOCK:
                if miss is not None and team != miss[0]:
                    miss[1] = True
                count(team, "blk")
                if p["ath"]:
                    box(p["ath"][0], "blk")
            elif tid == JUMP:
                pass
            elif "foul" in (p["type"] or "").lower():
                if p["ath"] and tid != TFOUL:
                    box(p["ath"][0], "pf")
        if made_pending is not None:
            close()
            made_pending = None
        if off is not None and open_:
            close()
        off = None
        cur_p = None
        # the end of the period: time left on the last stint
        if stint is not None and clock_prev > 0:
            for t in d1:
                for a in (stint["key"][0] if t == home else stint["key"][1]):
                    rows[a].sec += clock_prev
            stint["end"] = 0.0

    # -------- rows
    box_by = {p["eid"]: p for p in g["players"]}
    out = []
    for eid, b in box_by.items():
        if b["team"] in g["non_d1"]:
            continue
        r = rows.get(eid)
        if b["dnp"] and r is None:
            continue
        out.append({"eid": eid, "team": b["team"], "sec": 0.0 if r is None else round(r.sec, 1), "min": b["min"], "starter": b["starter"],
                    "box": {k: b[k] for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")},
                    "c": None if r is None else r.c, "cg": None if r is None else r.cg, "t": None if r is None else r.t, "o": None if r is None else r.o,
                    "tg": None if r is None else r.tg, "og": None if r is None else r.og,
                    "poss": [0, 0, 0, 0] if r is None else [r.poss_o, r.poss_d, r.poss_og, r.poss_dg]})
    # team rows: the box's counts, the play-by-play's possessions
    tb = {t: _zero(("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "tov", "stl", "blk", "pf")) for t in teams}
    for b in g["players"]:
        if b["dnp"]:
            continue
        for k in tb[b["team"]]:
            tb[b["team"]][k] += b[k]
    team_rows = []
    for t in teams:
        o = opp[t]
        team_rows.append({"team": t, "opp": o, "home": t == home, "pts": g["teams"][t]["score"], "opp_pts": g["teams"][o]["score"],
                          "poss": team_t[t]["poss"] + team_tg[t]["poss"], "opp_poss": team_t[o]["poss"] + team_tg[o]["poss"],
                          "poss_g": team_tg[t]["poss"], "box": tb[t], "pbp": {k: team_t[t][k] + team_tg[t][k] for k in ON},
                          "pbp_g": team_tg[t], "ot": 0})     # the overtimes are set below, once the log is graded

    # stints for lineups and RAPM, one row per (h5, a5, garbage flag) stretch
    st_rows = []
    for s in stints:
        h5, a5, gf = s["key"]
        secs = s["start"] - s["end"]
        # only a stint that carries nothing at all: one of no seconds can still hold a free throw taken
        # with no possession open (a technical's, say), and dropping it lost that point from the stints
        # while the men's rows kept it (7 games in three seasons, found by conservation())
        if secs <= 0 and not any(s["t"][home][k] or s["t"][away][k] for k in ON):
            continue
        ts = s["t"]
        st_rows.append([s["period"], s["start"], s["end"], list(h5), list(a5), int(gf)] + [ts[home][k] for k in ON] + [ts[away][k] for k in ON])

    # -------- the game's own checks
    minutes_off, players_ck = 0, 0
    for r in out:
        if r["min"] or r["sec"]:
            players_ck += 1
            minutes_off += abs(r["sec"] / 60.0 - r["min"]) > 1.0
    five = {t: (five_events[t] / events if events else 0.0) for t in d1}
    box_match = 0
    box_total = 0
    pts_match = 0               # B115: players whose points in the play-by-play equal the box score's
    for r in out:
        if r["c"] is None:
            continue
        box_total += 1
        got = {k: r["c"][k] + r["cg"][k] for k in r["box"]}
        box_match += all(got[k] == r["box"][k] for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta"))
        pts_match += got["pts"] == r["box"]["pts"]
    score_ok = bool(plays and ((plays[-1].get("score_home") == g["teams"][home]["score"]) and (plays[-1].get("score_away") == g["teams"][away]["score"])))
    final = score_ok or all(team_t[t]["pts"] + team_tg[t]["pts"] == g["teams"][t]["score"] for t in teams)
    # a complete log: what season.flags asks of pbp_ok
    whole = bool(final and box_total and box_match >= 0.85 * box_total and len(plays) >= 150)
    ot = overtimes(g["players"], home, away, max(p["period"] for p in plays), complete=whole)
    for r in team_rows:
        r["ot"] = ot
    expect = (2400.0 + 300.0 * ot)
    formula = {}
    for t in teams:
        b = tb[t]
        formula[t] = b["fga"] - b["oreb"] + b["tov"] + 0.475 * b["fta"]
    gate = {"gid": g["gid"], "plays": len(plays), "lineups": lsource if have_lineups else "none", "five": five,
            "act_share": (act_in / act_all) if act_all else 0.0, "players": players_ck, "minutes_off": minutes_off,
            "box_players": box_total, "box_match": box_match, "pts_match": pts_match, "fixes": lfix["fixes"], "clean": lfix.get("clean"), "clean_t": lfix.get("clean_t", {}), "repaired": lfix.get("repaired", {}),
            "ot": ot, "expect_sec": expect, "poss": {t: team_t[t]["poss"] + team_tg[t]["poss"] for t in teams}, "formula": formula,
            "fga": sum(1 for s in shots), "loc": sum(1 for s in shots if s["x"] is not None), "gar_sec": gar_sec,
            "audit": conservation(out, team_rows, st_rows, d1) if have_lineups else None,
            "ft_open": ft_open, "ft_nofoul": ft_nofoul, "mid_trip": mid_trip, "tech_out": int(sum(tech_out.values())),
            "tech_over": int(sum(max(0, v - 2 * tech.get(k, 0)) for k, v in tech_at.items())),
            "poss_logged": len(plog), "other_starts": sum(1 for x in plog if x[4] == "other"),
            # the play-by-play's points that no possession of the scorer's carries, past technical free throws taken
            # without the ball: none, in every game (B58; a possession dropped unlogged left its points out)
            "log_gap": int(sum(abs(team_t[t]["pts"] + team_tg[t]["pts"] - sum(x[6] for x in plog if x[0] == t) - tech_out[t]) for t in teams)),
            "score_ok": score_ok}
    # whether ESPN logged this game's media timeouts on their own: where it did not (0.1-2.6% of games a
    # season), the TV breaks come through as team timeouts, so after-timeout numbers leave the game out
    tv = int(any(p["tid"] in TV_TIMEOUTS for p in plays))
    for row in plog:
        row.append(tv)
    for s_ in shots:
        s_["tv"] = tv
    return {"rows": out, "team": team_rows, "stints": st_rows, "shots": shots, "poss": plog, "gate": gate}
