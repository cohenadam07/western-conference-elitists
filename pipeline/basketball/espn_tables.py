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
from espn_source import box_repeats, without_repeats  # noqa: F401  (B148; box_repeats for gamefile)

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
TIMEOUT_IDS = {16, 17, 581}     # full, short, official: dead balls at which a change can go unlogged (B158)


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


def half_sub(p):
    """B155 (Dec 2026): a substitution ESPN logged with one man's name blank and only the other man's id:
    ("out", id) for "enters the game for Marcus Smart" (Smart went out; the man who came in is blank), ("in", id)
    for "Rashad Vaughn enters the game for" (Vaughn came in; the man who went out is blank). None for any other
    play. Counted Dec 2026 over the Mac's ESPN cache: 2,680 in 2012-13 to 2025-26, 2,490 of them in 2017-18 to
    2019-20, none in 2026-27; most come in pairs at one clock, the two halves of one substitution. Read as a
    whole substitution with the lone id coming in, a half "out" kept its man on the floor and the man who came in
    off it (Aron Baynes, BOS-CLE, Oct 17 2017: 16.9 minutes against the box's 19, Marcus Smart 37.2 against 35)."""
    if int(p.get("tid") or 0) != SUB_ID:
        return None
    ids = [a for a in (p.get("ath") or []) if a]
    if len(ids) != 1:
        return None
    if p.get("half") and p["half"][1] == ids[0]:
        return tuple(p["half"])     # B159: a man the box has not playing, read as blank (sat_out_blanked)
    t = (p.get("text") or "").strip().rstrip(".")
    if t.startswith("enters the game for "):
        return ("out", ids[0])
    if t.endswith(" enters the game for"):
        return ("in", ids[0])
    return None


def sat_out_blanked(plays, box, teams=()):
    """B159 (Dec 2026): `plays` with each substitution that names a man ESPN's box marks as not playing (dnp), and
    whom no other play names, read as a half (half_sub): the other man came in or went out, his partner blank, as
    ESPN logs a half. Such a substitution is ESPN's mistake about who it was: ORL-MEM, Mar 22 2019, at 2:10 of the
    3rd, "Khem Birch enters the game for Jerian Grant", after " enters the game for Wesley Iwundu" at 4:02, with
    Grant not playing in the box; read whole, Grant came in at 4:02 and played 1.9 minutes, a game the NBA does not
    give him. A man the plays name on anything else (a shot, a rebound, a foul) played, whatever the box says: his
    substitutions stand. Counted Dec 2026 over the Mac's ESPN cache (complete play-by-play, 2002-03 to 2026-27): 13
    such men put on the floor, 2004-05 to 2022-23; parse_game takes this reading for 10 of them. Made only for the
    `teams` given: parse_game reads each team both ways and keeps this reading where ESPN's
    box minutes are no further off for it. -> (a new list, in which a play that changes is a copy with `half` set;
    the teams with such a substitution, whether or not in `teams`)."""
    acts = {a for p in plays if int(p.get("tid") or 0) not in BENCH_IDS | {SUB_ID} for a in (p.get("ath") or ())}
    sat = {b["eid"] for b in box if b.get("dnp") and b.get("eid") not in acts}
    if not sat:
        return plays, set()
    out, found = [], set()
    for p in plays:
        ids = [a for a in (p.get("ath") or []) if a]
        if int(p.get("tid") or 0) == SUB_ID and len(ids) >= 2 and (ids[0] in sat) != (ids[1] in sat):
            found.add(p.get("team"))
            if p.get("team") in teams:
                keep = ids[1] if ids[0] in sat else ids[0]
                p = dict(p, ath=[keep], half=("out" if ids[0] in sat else "in", keep))
        out.append(p)
    return out, found


def sub_pair(p, ids):
    """(in, out) of a substitution play from its athletes `ids` (ESPN's order: in, then out), with None for the
    man ESPN left blank (B155, half_sub). None when the play is neither whole nor a half."""
    if len(ids) >= 2:
        return ids[0], ids[1]
    h = half_sub(p) if len(ids) == 1 else None
    if h is None or h[1] != ids[0]:
        return None
    return (ids[0], None) if h[0] == "in" else (None, ids[0])


def _starters_for_period(plays, period, team_of, prev_end, box_starters):
    """The five each team started the period with."""
    first = {}  # espn id -> "in" | "other"
    for p in plays:
        if p["period"] != period or int(p["tid"] or 0) in BENCH_IDS:
            continue
        ids = [a for a in p["ath"] if a in team_of]
        pair = sub_pair(p, ids) if int(p["tid"] or 0) == SUB_ID else None
        if pair is not None:
            # B155: a half sub's man went the way its text says ("Vaughn enters the game for": in)
            if pair[0]:
                first.setdefault(pair[0], "in")
            if pair[1]:
                first.setdefault(pair[1], "other")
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


def _who_came_in(rest, team, on, tout, team_of, entering=()):
    """For a substitution whose incoming man is already on: what the period's later plays (`rest`) say
    happened. ("in", a): a teammate acts while not on, before a substitution brings him in, so he is the
    one who came in. ("phantom", None): the man said to go out acts or is taken out again first, so he
    never left. None: the plays don't say. `entering`: the men the same batch of substitutions brings in,
    who are not candidates (found by the wave 2 review: BOS, Apr 10 2011, "Pierce for Davis / Garnett for
    Krstic / Rondo for West" with Pierce already on credited Rondo for Davis). A later substitution that
    brings the man said to go out back in proves he left, and his plays after it say nothing (the same
    game: West, re-entering at 2:38, made "Rondo for West" a phantom and West 25 minutes against a box of
    19); the search for who came in goes on past it (CHA at LAL, Nov 2026, overtime: "Cooper enters for
    LaRavia" with Cooper on, LaRavia back at 3:45, Thybulle the man who came in)."""
    seen_in = set(entering)
    left = False
    for p in rest:
        if int(p.get("tid") or 0) in BENCH_IDS:
            continue
        ids = [a for a in (p.get("ath") or []) if team_of.get(a) == team]
        if int(p.get("tid") or 0) == SUB_ID:
            # B155: a half sub ("enters the game for X") takes its man out; the old reading put him in
            pair = sub_pair(p, ids) or ((ids[0], None) if ids else (None, None))
            if not left and pair[1] == tout:
                return ("phantom", None)
            if pair[0] == tout:
                left = True
            if pair[0]:
                seen_in.add(pair[0])
            continue
        for a in ids:
            if a == tout:
                if left:
                    continue
                return ("phantom", None)
            if a not in on and a not in seen_in:
                return ("in", a)
    return None


_FEET = re.compile(r"(\d+)(?:-foot| ft)")


def shot_kind(text):
    """The kind of shot a play's text names, without the player, distance, "three point" or assist: "jumper",
    "step back jumpshot", "running pullup jump shot"."""
    t = re.sub(r".*?\b(makes|misses|made|missed)\b", "", (text or "").lower(), count=1)
    t = re.sub(r"\(.*?\)|\d+(-foot| ft)|three point|assisted by.*|\.", " ", t)
    return " ".join(t.split())


def text_names_threes(g):
    """Does this game's play text name its threes? Judged on its made threes, whose value the score gives: all
    of them say "three point". Measured Dec 2026, games where every made three is named: 2002-03 1,066 of
    1,066, 2004-05 1,312 of 1,314, 2010-11 1,312 of 1,312; 2016-17 686 of 1,310, 2021-22 183 of 1,324."""
    made3 = [p for p in g["plays"] if p.get("scoring") and p.get("value") == 3 and is_fg(p)]
    return bool(made3) and all("three point" in (p.get("text") or "").lower() for p in made3)


def named_kinds(g):
    """{shot kind: whether every made three of that kind in this game says "three point"}."""
    out = {}
    for p in g["plays"]:
        if p.get("scoring") and p.get("value") == 3 and is_fg(p):
            k = shot_kind(p.get("text"))
            out[k] = out.get(k, True) and "three point" in (p.get("text") or "").lower()
    return out


def _shot_value(p, named=False, kinds=None):
    """2 or 3 for a field goal the feed gives no value (pointsAttempted = 0: every shot of 2002-03's file, 610
    games of 2021-22, about a quarter of shots in 2004-05 and 2010-11).
      1. The text says "three point": 3. A made shot: its points.
      2. The distance in the text: 21 ft or less a two, 25 or more a three.
      3. 22 to 24 ft, or no distance: a miss of a kind whose made threes in this game are named ("jumper") is a
         two; so is a "jumper" of a kind with no made three in the game, where the game names its threes.
         ESPN names every "jumper" three in every season measured, and leaves the newer descriptions unnamed
         ("step back jumpshot", "running pullup jump shot", "jump bank shot": 2016-17 on).
      4. Otherwise where it was taken, from the coordinates (beyond 23.75 ft, or 22 ft in a corner).
    Until Dec 2026 only the text was read, and a three it didn't name ("27-foot running pullup jump shot")
    counted as a two: 2021-22's threes were 9% short of ESPN's own box (B17). The coordinates alone then made
    missed long twos threes in the older seasons (ESPN gives whole feet: a "22-foot jumper" on the sideline):
    114 in 2010-11, found by the wave 2 review. Team-games whose threes equal ESPN's box, this rule (text
    only; coordinates only): 2002-03 1,909 (1,910; 1,876), 2004-05 2,483 (2,483; 2,392), 2010-11 2,597
    (2,597; 2,495), 2016-17 2,209 (2,205; 2,209), 2021-22 2,597 (260; 2,570), 2025-26 2,602 (2,602)."""
    text = (p.get("text") or "").lower()
    if "three point" in text:
        return 3
    if p.get("scoring") and p.get("value") in (2, 3):
        return int(p["value"])
    m = _FEET.search(text)
    if m:
        ft = int(m.group(1))
        if ft <= 21:
            return 2
        if ft >= 25:
            return 3
    k = shot_kind(text)
    kinds = kinds or {}
    if kinds.get(k) is True or (k not in kinds and named and "jumper" in k):
        return 2
    xy = shot_xy(p)
    if xy:
        lx, ly = xy
        if (abs(lx) >= 220 and ly <= 92.5) or (lx * lx + ly * ly) ** 0.5 >= 237.5:
            return 3
    return 2


def sub_owner(ids, tag, team_of, teams):
    """B145 (Dec 2026): the team that makes a substitution is the team its two men are on. ids: the play's
    athletes that team_of knows, in ESPN's order (in, out); tag: the team ESPN tagged the play with.

    ESPN's 2012-13 feed has substitutions tagged with the other team and another play's text (LAL at home
    to DAL, Oct 30 2012, 7:38 of the 2nd: "Rodrigue Beaubois makes three point jumper", tagged DAL, its
    athletes Metta World Peace and Antawn Jamison). Applied to Dallas it seated World Peace in Dallas's five
    and kept Jamison on for the Lakers; applied to the Lakers both men's minutes come out at the box score's
    (World Peace 36.2 of 36, Jamison 15.3 of 15). The same rule takes the substitutions ESPN tags with no team
    ("Harrison Barnes enters the game for Dewayne Dedmon", Golden State, Apr 2014), which were dropped. One
    that names a man from each side is no team's change (None): the one in 25 seasons (BOS, Apr 27 2003, "Al
    Harrington enters the game for Eric Williams") had seated Harrington, a Pacer, in Boston's five; without
    it Williams plays 30.9 of his 31. With fewer than two known men, the tag stands."""
    if len(ids) >= 2 and team_of[ids[0]] == team_of[ids[1]] and team_of[ids[0]] in teams:
        return team_of[ids[0]]
    if len(ids) >= 2 and team_of[ids[0]] != team_of[ids[1]]:
        return None
    return tag


def _legal_order(on_t, subs, limit=7):
    """B154 (Dec 2026): the five a team's batch of substitutions at one clock reaches when the batch is taken in
    an order in which every one of them can happen (the man going out is on, the man coming in is off). ESPN
    lists a dead ball's substitutions out of order: CHA at home to WAS, Jan 17 2018, 4:00 of the 4th, "Bacon
    for Lamb", "Monk for Howard", "Howard for Carter-Williams", Howard having come in first to shoot free
    throws. Taken as listed, "Monk for Howard" sent off a man who was not on, the five went to six and the
    drop by id took off Bacon, who had just come in: his 4 minutes (two shots in the plays) were 0. Taken in
    the one possible order the five is Bacon, Kaminsky, O'Bryant, Monk, Graham, the men the plays show.

    Not every such order happened: ESPN also lists substitutions that did not (DEN at home to NYK, Nov 18 2005,
    2:46 of the 1st: "Elson for Anthony", "Najera for Elson", "Boykins for Johnson", Elson already on and
    Anthony shooting the free throws that follow), so parse_game takes this five only when the plays after
    the batch show it better (_off_actors) than the five taken as listed with _one_sub's repairs.

    Every such order ends at the same five (each mention of a man flips him on or off), so the first one found
    is the answer. None when no order works, when the team is not five to begin with, or when the batch is
    longer than `limit`."""
    if len(on_t) != 5 or len(subs) > limit:
        return None

    def walk(cur, left):
        if not left:
            return cur
        for i, (tin, tout) in enumerate(left):
            if tout in cur and tin not in cur:
                got = walk((cur - {tout}) | {tin}, left[:i] + left[i + 1:])
                if got is not None:
                    return got
        return None

    got = walk(frozenset(on_t), list(subs))
    return set(got) if got is not None else None


def _off_actors(five, rest, team, team_of):
    """B154: the men of `team` who act in the plays `rest` (a shot, rebound, foul, turnover, assist, block or
    steal; a bench technical does not count) before the team's next substitution, and are not in `five`."""
    out = set()
    for p in rest:
        tid = int(p.get("tid") or 0)
        if tid in BENCH_IDS:
            continue
        ids = [a for a in (p.get("ath") or []) if team_of.get(a) == team]
        if tid == SUB_ID:
            if ids:
                break
            continue
        if tid in END_PERIOD_IDS:
            break
        out |= {a for a in ids if a not in five}
    return out


def _batch_five(on_t, subs, rest, team, team_of):
    """A team's five after a batch of substitutions at one clock that does not net to five by each man's last
    mention: taken one at a time as listed, with _one_sub's repairs (B13), or, when the plays that follow
    (`rest`) show it better, in an order in which every substitution can happen (B154, _legal_order)."""
    cur_t = set(on_t)
    entering = {tin for tin, _ in subs}
    for tin, tout in subs:
        cur_t = _one_sub(cur_t, tin, tout, rest, team, team_of, entering)
    legal = _legal_order(on_t, subs)
    if legal is not None and legal != cur_t and \
            len(_off_actors(legal, rest, team, team_of)) < len(_off_actors(cur_t, rest, team, team_of)):
        return legal
    return cur_t


def _first_word(rest, team, team_of, to_next_sub=False):
    """Each man of `team` whom the plays `rest` name, and what his first mention there says he was when they begin:
    "on" (he acts, or a substitution takes him out) or "off" (a substitution brings him in). A bench technical is
    not a mention; a substitution neither whole nor a half (sub_pair) is skipped. `to_next_sub`: read only up to
    and including the next substitution by either team, the next dead ball at which a change could have gone
    unlogged."""
    first = {}
    for p in rest:
        tid = int(p.get("tid") or 0)
        if tid in BENCH_IDS:
            continue
        ids = [a for a in (p.get("ath") or []) if team_of.get(a) == team]
        if tid == SUB_ID:
            pair = sub_pair(p, ids)
            if pair is not None:
                if pair[0]:
                    first.setdefault(pair[0], "off")
                if pair[1]:
                    first.setdefault(pair[1], "on")
            if to_next_sub:
                break
            continue
        for a in ids:
            first.setdefault(a, "on")
    return first


def _undo_contradicted(five, last, rest, team, team_of, tight=True):
    """B156 (Dec 2026): a team's five after a batch of substitutions at one clock, with the moves the period's later
    plays contradict on both sides undone: a man the batch put on (his last word in it is "in") whose next mention
    is being brought in, so he was off, and a man the batch took off whose next mention has him on the floor (he
    acts, or is taken out). Undone only when there are as many of one as of the other. MIL at DET, Nov 27 2026,
    12:00 of the 3rd: "AJ Green enters the game for Tyler Herro", then Herro plays the whole quarter and Green is
    brought in again at 0:24.8 (Herro had 23.1 stint minutes against the box's 35, Green 16.7 against 5);
    Detroit's halftime batch at the same clock nets Paul Reed on, whose next mention brings him in at 4:07, and
    Javonte Green off, who is taken out at 10:32. The man taken off must be seen on the floor before the next
    substitution by either team: at that dead ball a change could have gone unlogged (IND, Mar 26 2004: "Anthony
    Johnson enters the game for Al Harrington" at 4:22 of the 4th, Harrington next seen at 1:58, after an
    Orlando substitution at 2:35, and the box gives him 37 minutes, not the 40.5 undoing it would). Counted over the Mac's ESPN cache: 422 whole substitutions
    contradicted on both sides in 1.43 million (2002-03 to 2026-27), 13 in 2026-27's first 342 games.

    `tight=False` (B158): the man taken off may be seen on the floor any time before he is brought in again. That
    reading is right more often than not, but not always (the Harrington case above), so parse_game takes it for a
    batch only when ESPN's box minutes say so (see there)."""
    first = _first_word(rest, team, team_of)
    soon = _first_word(rest, team, team_of, to_next_sub=True) if tight else first
    cin = [a for a in sorted(five) if last.get(a) == "in" and first.get(a) == "off"]
    cout = [a for a in sorted(last) if last[a] == "out" and a not in five and soon.get(a) == "on"]
    if cin and len(cin) == len(cout):
        return (set(five) - set(cin)) | set(cout)
    return set(five)


def _loose_five(five, last, rest, team, team_of):
    """B158: the five the loose reading of _undo_contradicted (tight=False) gives, where the tight reading leaves the
    batch's `five` as it is and the loose one does not; otherwise None (a tight undo stands as B156 made it)."""
    if _undo_contradicted(five, last, rest, team, team_of) != set(five):
        return None
    loose = _undo_contradicted(five, last, rest, team, team_of, tight=False)
    return loose if loose != set(five) else None


def _complete_halves(net, last, whole, rest, team, team_of):
    """B155: a team's five after a batch at one clock with half substitutions (half_sub) that does not net to five:
    a man came in or went out whom ESPN left blank. Who he was, from the period's later plays (`rest`): each
    teammate's first mention there says whether he was on at this clock (he acts, or a substitution takes him
    out) or off (a substitution brings him in). Short of five: the men who were on and are not, in the order the
    plays first name them (as _who_came_in takes the first). Over five: the men whom a later substitution brings
    in. A man a whole substitution of the batch (`whole`, the men named in one; `last`, each man's last word in
    the batch) moves stays where it put him; a man only a half moves is judged like the rest, so a half the plays
    contradict is undone (LAL, Oct 20 2017, 7:31 of the 4th: "enters the game for Jordan Clarkson", and Clarkson
    is taken out again at 1:35 without coming back in). None when the plays don't settle it (the batch then
    reads as before)."""
    first = _first_word(rest, team, team_of)
    if len(net) < 5:
        cand = [a for a, v in first.items() if v == "on" and a not in net and not (a in whole and last.get(a) == "out")]
        return set(net) | set(cand[:5 - len(net)]) if len(cand) >= 5 - len(net) else None
    cand = [a for a in sorted(net) if not (a in whole and last.get(a) == "in") and first.get(a) == "off"]
    return set(net) - set(cand) if len(cand) == len(net) - 5 else None


def _entry_candidate(pplays, pi, x, team, five, team_of, orig):
    """B158 (Dec 2026): a substitution ESPN did not log, from a man of `team` who acts (pplays[pi]) while the stints
    have him off the floor (LAC at MIA, Dec 18 2026: Myron Gardner plays from 8:28 of the 2nd, rebounds, a three, a
    goaltend, two steals and a block, and "Bam Adebayo enters the game for Myron Gardner" at 2:36, with no
    substitution bringing him in; Bobby Portis, last seen at 9:51, was 24.1 stint minutes against the box's 14,
    Gardner 5.8 against 13). Who went out: the one man of the five whom the period's later plays do not show on
    the floor (he neither acts nor is taken out before he is brought in again). When: at the last dead ball (a
    substitution by either team, or a timeout) since either man was last named, or, with none, at this play.
    The man must be taken out later without being brought in, or act again before the period ends; a lone play
    can be ESPN's mistake about who made it. -> ("entry", index in time order to insert before, period, clock,
    team, in, out), or None when the plays do not settle it."""
    rest = pplays[pi:]
    acts, nxt = 0, None
    for q in rest:
        tid = int(q.get("tid") or 0)
        if tid in BENCH_IDS:
            continue
        if tid == SUB_ID:
            pair = sub_pair(q, [a for a in (q.get("ath") or []) if team_of.get(a) == team])
            if pair is not None and x in pair:
                nxt = "out" if pair[1] == x else "in"
                break
            continue
        if x in (q.get("ath") or ()):
            acts += 1
    if nxt == "in" or (nxt is None and acts < 2):
        return None
    first = _first_word(rest, team, team_of)
    gone = [m for m in sorted(five) if first.get(m) != "on"]
    if len(gone) != 1:
        return None
    y = gone[0]
    j0 = -1
    for j in range(pi - 1, -1, -1):
        q = pplays[j]
        if int(q.get("tid") or 0) not in BENCH_IDS and (x in (q.get("ath") or ()) or y in (q.get("ath") or ())):
            j0 = j
            break
    for j in range(pi - 1, j0, -1):
        q = pplays[j]
        if id(q) in orig and int(q.get("tid") or 0) in TIMEOUT_IDS | {SUB_ID}:
            return ("entry", orig[id(q)] + 1, q["period"], q["clock"], team, x, y)
    q = pplays[pi]
    return ("entry", orig[id(q)], q["period"], q["clock"], team, x, y) if id(q) in orig else None


def unsettled_halves(pg, tol=1.0):
    """B155's nightly check: the batches with half substitutions (half_sub) that the plays did not settle, in a team
    whose stint minutes then miss ESPN's box by more than `tol` minutes for some man: the five after them may be
    wrong. A parse_game result `pg`, with its game under "g" as SeasonTables keeps it. Measured Dec 2026 over the
    Mac's ESPN cache: 0 or 1 unsettled a season from 2020-21 on (none in 2026-27's first 342 games), 67 to 84 a
    season in 2017-18 to 2019-20. -> [(gid, date, team, period, clock, [(name, box minutes, stint minutes)])]."""
    g = pg["g"]
    out = []
    for period, clock, team in pg.get("unsettled") or ():
        off = [(b.get("name"), b.get("min") or 0, round((pg["seconds"].get(b["eid"], 0) or 0) / 60, 1))
               for b in g.get("players") or () if b.get("team") == team
               and abs((pg["seconds"].get(b["eid"], 0) or 0) / 60 - (b.get("min") or 0)) > tol]
        if off:
            out.append((str(g.get("gid")), g.get("date"), team, period, clock, off))
    return out


def minutes_gaps(pg, tol=3.0):
    """B156's nightly check: every man with box minutes whose stint minutes miss ESPN's box by more than `tol`
    minutes (the box rounds to whole minutes). A parse_game result `pg`, with its game under "g" as SeasonTables
    keeps it. Measured Dec 2026 on 2026-27's first 342 games, before B156: Tyler Herro (35 in the box, 23.1 in
    the stints), AJ Green (5, 16.7), Paul Reed (23, 30.9), Javonte Green (28, 19.6), Ronald Holland II (20,
    25.9), Brayden Burries, Ryan Rollins and Daniss Jenkins, all MIL at DET Nov 27 2026, and Ryan Kalkbrenner
    (19, 22.1), CHA at BKN Nov 4 2026; after it, none. -> [(gid, date, name, team, box minutes, stint minutes)]."""
    g = pg["g"]
    out = []
    for b in g.get("players") or ():
        box = b.get("min") or 0
        if box <= 0:
            continue
        stint = round((pg["seconds"].get(b["eid"], 0) or 0) / 60, 1)
        if abs(stint - box) > tol:
            out.append((str(g.get("gid")), g.get("date"), b.get("name"), b.get("team"), box, stint))
    return out


def floor_gaps(pg, min_box=2.0, max_sec=30.0):
    """B154's nightly check: the men ESPN's box gives `min_box` minutes or more whom a parse_game result `pg` (with
    its game under "g", as SeasonTables keeps it) puts on the floor for under `max_sec` seconds, though the plays
    name them on a shot, rebound, foul, turnover, assist, block or steal: a man the stints dropped. Dwayne Bacon,
    Jan 17 2018 (4 minutes, 0 seconds, two shots) before B154. Measured Dec 2026 over the Mac's ESPN cache: 78
    such player-games in 31,271 games of 2002-03 to 2026-27, one from 2020-21 on (Patrick Baldwin Jr., Jan 20
    2026), none in 2026-27's first 342 games. -> [(gid, date, name, team, box minutes, seconds, plays)]."""
    g = pg["g"]
    named = defaultdict(int)
    for p in g.get("plays") or ():
        tid = int(p.get("tid") or 0)
        if tid == SUB_ID or tid in BENCH_IDS:
            continue
        for a in p.get("ath") or ():
            named[a] += 1
    out = []
    for b in g.get("players") or ():
        m = b.get("min") or 0
        sec = pg["seconds"].get(b["eid"], 0) or 0
        if m >= min_box and sec < max_sec and named[b["eid"]]:
            out.append((str(g.get("gid")), g.get("date"), b.get("name"), b.get("team"), m, round(sec), named[b["eid"]]))
    return out


def sat_gaps(pg):
    """B159's nightly check: the men ESPN's box marks as not playing (dnp) whom a parse_game result `pg` (with its
    game under "g", as SeasonTables keeps it) puts on the floor, though no play but a substitution names them: a
    substitution named the wrong man, and parse_game kept that reading because the other one (sat_out_blanked)
    put the team's men further from the box. Jerian Grant, Mar 22 2019 (112 s) before B159. Measured Dec 2026
    over the Mac's ESPN cache, 2002-03 to 2026-27: 16 such player-games before B159, 6 after it (three the box keeps,
    three men ESPN's box also lists as starters), none in 2026-27. -> [(gid, date, name, team, seconds)]."""
    g = pg["g"]
    named = set()
    for p in g.get("plays") or ():
        tid = int(p.get("tid") or 0)
        if tid == SUB_ID or tid in BENCH_IDS:
            continue
        named.update(p.get("ath") or ())
    out = []
    for b in without_repeats(g).get("players") or ():
        sec = pg["seconds"].get(b["eid"], 0) or 0
        if b.get("dnp") and sec > 0 and b["eid"] not in named:
            out.append((str(g.get("gid")), g.get("date"), b.get("name"), b.get("team"), round(sec)))
    return out


def _one_sub(on_t, tin, tout, rest, team, team_of, entering=()):
    """One substitution applied to a team's five (a set), as the feed says it, with one repair (B13, Dec
    2026): when the man said to come in is already on (DAL at SAS, Oct 24 2026: "Daniel Gafford enters
    the game for Naji Marshall", Gafford having jumped the tip), the period's later plays decide, by
    _who_came_in: the teammate who then acts while not on came in instead, or the substitution never
    happened (Marshall played on until he was taken out at 3:09)."""
    if tin in on_t and tout in on_t:
        said = _who_came_in(rest, team, on_t, tout, team_of, entering)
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


_SUFFIXES = {"jr", "sr", "ii", "iii", "iv"}


def _name_tokens(name):
    return [t for t in re.sub(r"[^a-z ]", " ", (name or "").lower()).split() if t not in _SUFFIXES]


def _roster(g):
    roster = defaultdict(list)
    for b in g.get("players") or ():
        t = _name_tokens(b.get("name"))
        if t:
            roster[b["team"]].append((b["eid"], t))
    return roster


def _fit(name, team, roster):
    """The box id of the one man on `team` with this surname (suffixes dropped) and first initial, else None."""
    t = _name_tokens(name)
    fit = [e for e, bt in roster.get(team, ()) if t and bt[-1] == t[-1] and bt[0][0] == t[0][0]]
    return fit[0] if len(fit) == 1 else None


def aliases(g):
    """{athlete id: box id} for a man ESPN's old play-by-play names under a second id in its substitution lines,
    while the box score has him under his own: the same team, the same surname (suffixes dropped) and the same
    first initial, and no other teammate in the box who fits. Found by the wave 2 review (Dec 2026): 2002-03
    Matt Maloney 1956 for 503, "Michael Wilks" 1958 for Mike Wilks 1913, Mengke Bateer; 2004-05 "Bernard
    Robinson Jr." 2405; 2007-08 "Jose Barea" 3291 for J.J. Barea, Jeremy Richardson. Without it, the second id
    became a second man (a six-man lineup cut back by id, a ghost starting a period, and in process.py two
    ESPN ids on one NBA id, the ghost's row overwriting the real one). A man missing from the box altogether
    (Lachlan Olbrich, CHI, 2025-26) fits nobody and stays himself."""
    box = {b["eid"] for b in g.get("players") or ()}
    roster = _roster(g)
    out = {}
    for p in g["plays"]:
        txt = p.get("text") or ""
        if int(p.get("tid") or 0) != SUB_ID or " enters the game for " not in txt:
            continue
        for e, nm in zip((p.get("ath") or [])[:2], txt.rstrip(".").split(" enters the game for ", 1)):
            if e and e not in box and e not in out:
                f = _fit(nm, p.get("team"), roster)
                if f:
                    out[e] = f
    return out


def _sub_ids(p, roster, alias):
    """A substitution logged with fewer than two athlete ids ("Matt Maloney enters the game for Jason Terry."
    with Terry's id only: 93 in 51 games of 2002-03, 101 of 2004-05, 11 of 2025-26), its ids from the names in
    its text, when both fit one man each on the team and the id it has is one of them. Skipped, it left the man
    going out on the floor in a five that looked whole (Maloney, Dec 17 2002: 0 seconds against 23 box
    minutes, Terry's minutes too many). None when the text doesn't settle it."""
    txt = p.get("text") or ""
    if " enters the game for " not in txt:
        return None
    ids = [_fit(nm, p.get("team"), roster) for nm in txt.rstrip(".").split(" enters the game for ", 1)]
    have = [alias.get(a, a) for a in (p.get("ath") or []) if a]
    if all(ids) and ids[0] != ids[1] and all(a in ids for a in have):
        return ids
    return None


def chronological(g):
    """The game's plays in time order, without the scoring plays ESPN logged twice, with each man under one id
    (`aliases`), and with both ids on a substitution ESPN logged with one (`_sub_ids`).

    Time order: ESPN's sequence numbers are mostly in order, but late corrections (often
    substitutions) are appended with a higher sequence number and an earlier clock. Sort by period
    and clock; the sort is stable, so events at the same clock keep their logged order (a
    substitution between two free throws stays between them).

    Logged twice (B48, Dec 2026): a scoring play repeating an earlier one by the same team in the
    same period at the same running score, and either
      * a field goal by the same shooter within 5 seconds (ESPN re-logs a basket with a corrected
        distance: Edwards' "10-foot" then "8-foot" floater, MIN-DEN Nov 15 2025, 401810087), or
      * a numbered free throw ("1 of 2") with the same text, play type and clock,
    and only while the shooter's makes in the plays are more than his box score's, and his team's points in
    the plays more than its box score's. The running score alone
    is not enough: old feeds update it after a pair of free throws, so "1 of 2" and "2 of 2" share it, and
    two technical free throws can too; looser keys (text alone, or shooter and score without the clock)
    dropped real free throws in 2016-17 and 2021-22. The box limit was added after the wave 2 review found
    two real "Damion Lee makes free throw 1 of 1" at one clock and one score (HOU at PHX, Oct 30 2022,
    401468249: ESPN moved the score on the technical foul line), where the key alone dropped a real point.
    Where the shooter has no box line the key decides. 401810087's stints had given both teams four points
    over the final.
    """
    alias = aliases(g)
    box = {b["eid"]: b for b in g.get("players") or ()}
    roster = _roster(g)
    plays = []
    for p in g["plays"]:
        if not p["period"]:
            continue
        if int(p.get("tid") or 0) == SUB_ID and len([a for a in (p.get("ath") or []) if a]) < 2:
            ids = _sub_ids(p, roster, alias)
            if ids:
                p = dict(p, ath=ids)
        if alias and any(a in alias for a in (p.get("ath") or [])):
            p = dict(p, ath=[alias.get(a, a) for a in p["ath"]])
        plays.append(p)
    seen_ft, seen_fg, repeats = set(), [], []
    made = defaultdict(int)                       # (shooter, "ftm" | "fgm") -> makes in the plays
    team_pts = defaultdict(int)                   # team -> points in the plays
    for i, p in enumerate(plays):
        if p.get("scoring") and p.get("value") in (1, 2, 3):
            team_pts[p.get("team")] += p["value"]
        if not (p.get("scoring") and p.get("score_home") is not None and p.get("score_away") is not None):
            continue
        score = (p["score_home"], p["score_away"])
        shooter = (p.get("ath") or [None])[0]
        if is_ft(p):
            made[(shooter, "ftm")] += 1
            text = (p.get("text") or "").strip().lower()
            if " of " in text:
                k = (p.get("team"), p["period"], score, p["clock"], p.get("tid"), text)
                if k in seen_ft:
                    repeats.append((i, shooter, "ftm"))
                seen_ft.add(k)
        elif is_fg(p):
            made[(shooter, "fgm")] += 1
            k = (p.get("team"), p["period"], score, shooter)
            if any(k == q[0] and abs(p["clock"] - q[1]) <= 5 for q in seen_fg):
                repeats.append((i, shooter, "fgm"))
            else:
                seen_fg.append((k, p["clock"]))
    # the team's points against its box: a repeat is only dropped while the team's plays also run over (DET,
    # Jan 2017, 400899831: Jon Leuer credited with two baskets at 3:03 and 3:01 at one stale score, his box one
    # short, but DET's plays equal to its final: ESPN had the wrong shooter on one, and both baskets were real)
    tbox = defaultdict(int)
    for b in box.values():
        if b.get("pts") is None:
            tbox = None
            break
        tbox[b.get("team")] += b["pts"]
    troom = {t: team_pts[t] - tbox[t] for t in team_pts} if tbox else None
    drop, room = set(), {}
    for i, shooter, kind in repeats:
        team, val = plays[i].get("team"), plays[i].get("value") or 0
        if troom is not None and troom.get(team, 0) < val:
            continue
        lim = (box.get(shooter) or {}).get(kind)
        if lim is not None:
            key = (shooter, kind)
            room.setdefault(key, made[key] - lim)
            if room[key] <= 0:
                continue
            room[key] -= 1
        drop.add(i)
        if troom is not None:
            troom[team] -= val
    return sorted((p for i, p in enumerate(plays) if i not in drop), key=lambda p: (p["period"], -p["clock"]))


def _parse(g, fixes=frozenset(), sat=frozenset()):
    """Stints, per-player seconds and possessions, and shots for one normalized ESPN game, with the repairs
    `fixes` (B158) and, for the teams `sat`, substitutions naming a man the box has not playing read as halves
    (B159, sat_out_blanked); parse_game chooses both.

    Possessions are counted twice over, the way the NBA does:
      * once per team (`Tally["poss"]`, credited to the stint the possession ends in), which
        adds up to the team's possessions;
      * once per player and per unit: a possession counts for every player, and every lineup,
        that was on the floor for any part of it (`pcred`, `Tally["poss_any"]`). A substitution
        in the middle of a possession credits both sides of it, which is why the NBA's player
        possessions add up to a little more than five times the team's.
      * `crossed` (B204): the possessions that ran over a substitution, as (offense, stints). `poss_any`
        is right for one stint; a pair or a five that stayed on through the change is in each of those
        stints, so adding its stints up counts that possession again (unit_repeats takes it back).
    """
    g = without_repeats(g)                  # B148: a man ESPN's box lists twice is one man
    home, away = g["home"], g["away"]
    teams = (home, away)
    opp = {home: away, away: home}
    # ESPN's 2021-22 feed has pointsAttempted = 0 on every shot, which reads every three as a two.
    # The text still says what it was.
    named, kinds = text_names_threes(g), named_kinds(g)
    for p in g["plays"]:
        if not p["pts_att"] and is_fg(p):
            p["pts_att"] = _shot_value(p, named, kinds)
    team_of = {p["eid"]: p["team"] for p in g["players"]}
    # B13 (Dec 2026): ESPN's box score sometimes leaves out a man who played (22 games of 2025-26: Lachlan
    # Olbrich, CHI, Jan 7 2026, 16 minutes). His substitutions were then dropped as incomplete, the man he
    # replaced stayed "on", and when that man really came back the lineup fell to four. A substitution
    # names the team making it, so both of its players are that team's. (Over the plays with each man under
    # one id: a second id for a man in the box is not a second man; see aliases.)
    plays, sat_teams = sat_out_blanked(chronological(g), g["players"], sat)     # B159: a man the box has not playing
    orig = {id(p): i for i, p in enumerate(plays)}      # B158: a play's place in time order, the same in every parse
    for k in sorted((k for k in fixes if k[0] == "entry"), reverse=True):
        _, at, period_, clock_, team_, tin, tout = k    # B158: a substitution ESPN did not log, before plays[at]
        plays.insert(at, {"tid": str(SUB_ID), "period": period_, "clock": clock_, "team": team_, "ath": [tin, tout],
                          "text": "", "type": "Substitution", "shooting": False, "scoring": False, "pts_att": 0,
                          "value": 0, "seq": None, "x": None, "y": None, "unlogged": True})
    for p in plays:
        if int(p.get("tid") or 0) == SUB_ID and p.get("team") in (g["home"], g["away"]):
            for a in (p.get("ath") or [])[:2]:
                if a and a not in team_of:
                    team_of[a] = p["team"]
    box_starters = defaultdict(list)
    for p in g["players"]:
        if p["starter"]:
            box_starters[p["team"]].append(p["eid"])
    periods = sorted({p["period"] for p in plays})

    stints, shots = [], []
    unsettled = []                  # B155: (period, clock, team) of batches whose halves the plays don't settle
    cands = []                      # B158: repairs the plays allow (parse_game asks the box which to make)
    offacts = defaultdict(int)      # B158: team -> plays by its men while the stints have them off the floor

    def bump(eid, key, n=1):
        """His own count in the stint in progress: With/Without splits a player's box by stint."""
        if eid is not None:
            box = stints[-1].box.setdefault(eid, {})
            box[key] = box.get(key, 0) + n

    pcred = defaultdict(lambda: [0.0, 0.0])      # espn id -> [offensive poss, defensive poss]
    ptal = defaultdict(lambda: {"team": Tally(), "opp": Tally()})   # by possession (see _flush)
    pall = defaultdict(lambda: [0.0, 0.0])       # possessions he was on the floor for throughout
    crossed = []                                 # B204: (offense, stints) of a possession over a substitution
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
            if len(rec["stints"]) > 1:
                crossed.append((team, rec["stints"]))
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
            if len(rec["stints"]) > 1:
                crossed.remove((team, rec["stints"]))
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
        flagged = set()                 # B158: men already offered as come in unlogged this period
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
                    subs, halves, last, whole = [], 0, {}, set()
                    for q in pplays[pi:k]:
                        ids = [a for a in q["ath"] if a in team_of]
                        owner = sub_owner(ids, q["team"], team_of, on)      # B145
                        if owner != t:
                            continue
                        if len(ids) >= 2:
                            subs.append((ids[0], ids[1]))
                            last[ids[1]] = "out"
                            last[ids[0]] = "in"
                            whole |= {ids[0], ids[1]}
                            continue
                        pair = sub_pair(q, ids)       # B155: half a substitution, one name blank
                        if pair is not None and team_of[ids[0]] == t:
                            halves += 1
                            last[ids[0]] = "in" if pair[0] else "out"
                    if not last:
                        continue
                    net = (on[t] - {a for a, v in last.items() if v == "out"}) | {a for a, v in last.items() if v == "in"}
                    five = net if len(net) == 5 else None
                    if five is None and halves:
                        five = _complete_halves(net, last, whole, pplays[k:], t, team_of)
                        if five is None:
                            unsettled.append((period, clock, t))
                    if five is None and subs:
                        five = _batch_five(on[t], subs, pplays[k:], t, team_of)
                    if five is not None:
                        new[t] = _undo_contradicted(five, last, pplays[k:], t, team_of)     # B156
                        at = next((orig[id(q)] for q in pplays[pi:k] if id(q) in orig), None)
                        loose = _loose_five(five, last, pplays[k:], t, team_of) if at is not None else None
                        if loose is not None:                                            # B158
                            cands.append(("loose", at, t))
                            if ("loose", at, t) in fixes:
                                new[t] = loose
                if any(new[t] != on[t] for t in on):
                    on = new
                    cur.end = clock
                    cur = Stint(period, clock, on)
                    stints.append(cur)
                continue
            cur.end = clock
            if tid not in BENCH_IDS and tid not in END_PERIOD_IDS:
                for a in p.get("ath") or ():
                    ta = team_of.get(a)
                    if ta in on and a not in on[ta]:        # B158: he acts, and the stints have him off
                        offacts[ta] += 1
                        if a not in flagged:
                            flagged.add(a)
                            c = _entry_candidate(pplays, pi, a, ta, on[ta], team_of, orig)
                            if c is not None:
                                cands.append(c)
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
            "pall": {k: tuple(v) for k, v in pall.items()}, "unsettled": unsettled,
            "cands": cands, "offacts": dict(offacts), "sat_teams": sat_teams, "crossed": crossed}


REPAIR_MARGIN = 1.0     # B158: box minutes a repair must bring a team's men closer by, in all
REPAIR_TRIES = 12       # B158: repairs tried in one game, at most


def parse_game(g):
    """Stints, per-player seconds and possessions, and shots for one normalized ESPN game (_parse), with the repairs
    the plays allow and ESPN's box minutes confirm (B158, Dec 2026).

    The plays allow two readings of some changes, and one reading of some changes ESPN never logged:
      * ("loose", ...): a batch of substitutions that the later plays contradict on both sides, read as not having
        happened even when a man it took off is next seen only after a later dead ball (_undo_contradicted with
        tight=False). IND at WAS, Dec 10 2026, 12:00 of the 4th: "Anthony Davis enters the game for Kyshawn
        George" and "Tre Johnson enters the game for Khris Middleton", then George plays on, Middleton is taken
        out at 8:39, and Davis and Johnson are brought in at 8:06 and 6:59 (Davis 36.5 stint minutes against the
        box's 33, George 30 against 36). PHX at DET, Dec 16 2026, 9:59 of the 1st: three Phoenix substitutions
        that happen again later, the men they took off playing on (Dejounte Murray 20.2 against 25).
      * ("entry", ...): a man who acts while the stints have him off came in for the one man of the five the
        later plays do not show on (_entry_candidate; Myron Gardner, LAC at MIA, Dec 18 2026).
    And (B159, sat_out_blanked) a substitution naming a man ESPN's box has not playing, whom no other play names,
    is read as a half, team by team, where that leaves the team's men no further from the box minutes.
    Each repair is made, one at a time in game order, only when it brings the team's men closer to ESPN's box minutes
    by REPAIR_MARGIN minutes in all (the box rounds each man to the minute) and leaves no more of the team's
    plays by men off the floor. "repairs": the ones made; "offacts": plays by men the stints have off, by team.

    Measured Dec 2026 over the Mac's ESPN cache (31,244 games, 2002-03 to 2026-27, against #223's parser): 811
    repairs in 720 games (787 men who came in unlogged, 24 loose readings; 616 of the games in 2002-03 to 2005-06,
    75 in 2012-13). 1,734 player-games move: 1,703 closer to the box, 27 further (10 by more than a minute; Jarron
    Collins, UTA, Dec 21 2003, from 7 under to 8.7 over while Greg Ostertag goes from 15.9 over to 0.2), no game
    further in all. Minutes off the box in those games, 9,448 to 1,721; plays by men off the floor, 7,046 to 2,662;
    player-games more than 3 minutes off, 7,769 to 6,576 (most of the rest are 2002-03 games whose plays ESPN has
    only in part). Parsing takes 7% longer."""
    pg = _parse(g)
    box = [(b["eid"], b.get("team"), b.get("min")) for b in without_repeats(g).get("players") or ()]

    def err(x, team):
        mins = [(e, m) for e, t, m in box if t == team]
        if not any(m for _, m in mins):
            return None             # no box minutes to ask
        return sum(abs((x["seconds"].get(e, 0) or 0) / 60 - (m or 0)) for e, m in mins)

    sat = frozenset()
    for team in sorted(t for t in pg["sat_teams"] if t):    # B159: a substitution naming a man who did not play
        before = err(pg, team)
        if before is None:
            continue
        trial = _parse(g, sat=sat | {team})
        if err(trial, team) <= before and trial["offacts"].get(team, 0) <= pg["offacts"].get(team, 0):
            sat, pg = sat | {team}, trial
    if pg["cands"]:
        fixes, tried = frozenset(), set()
        while len(tried) < REPAIR_TRIES:
            todo = [c for c in pg["cands"] if c not in tried and c not in fixes]
            if not todo:
                break
            c = todo[0]
            tried.add(c)
            team = c[2] if c[0] == "loose" else c[4]
            before = err(pg, team)
            if before is None:
                continue
            trial = _parse(g, fixes | {c}, sat)
            if err(trial, team) <= before - REPAIR_MARGIN and \
                    trial["offacts"].get(team, 0) <= pg["offacts"].get(team, 0):
                fixes, pg = fixes | {c}, trial
        pg["repairs"] = sorted(fixes)
    else:
        pg["repairs"] = []
    pg["sat_out"] = sorted(sat)     # B159: the teams whose substitutions naming a man who did not play read as halves
    del pg["cands"], pg["sat_teams"]
    return pg


def unit_repeats(pg, team, combos):
    """B204 (Dec 2026): the possessions each of a team's units is counted for more than once when its stints'
    `poss_any` are added up: {unit: [its own offense, the opponent's]}. A possession that runs over a
    substitution credits every stint it touched; a unit on the floor in k of those stints was on for one
    possession, not k. `combos(stint)` gives the units on the floor in a stint.

    Found Dec 21 2026: pairs of 2026-27 ran at a pace near 107 where the league's was 98 (Castle and Wembanyama
    1,331 possessions in 599 minutes, 1,221 by the possessions that ended with them on), so every offensive and
    defensive rating on the Lineups tab read about 8% low."""
    out = {}
    for offense, stints in pg["crossed"]:
        seen = defaultdict(int)
        for s in stints:
            for c in combos(s):
                seen[c] += 1
        for c, k in seen.items():
            if k > 1:
                out.setdefault(c, [0, 0])[0 if offense == team else 1] += k - 1
    return out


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
            g = without_repeats(g)              # B148 (fetch_season has done it; a caller's own games may not)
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
