"""
gm5.py — Module 5: the GM numbers.

A spell is one person credited at one team, start to end. For each:
  GM Value Added = value produced while he ran the team (the team's season value times his credit weight on each
                   game date) + the value of what he left (every player and pick held on his last day, the team's own
                   future picks included (ownpicks.py), projected as of that day) - the value of what
                   he inherited (the same on his first day) - pick luck (pickluck.py: the lottery, and what a pick any GM would
                   have made brought) - payroll (payroll.py: what the contracts signed while he
                   ran it cost above the league's average). What he left and inherited counts half as it looked that day and half as it turned out
                   (THEN), and past the deal a man was on only beyond his next pay (beyond). Ten seasons, at 5% a year, with 0% and 10% shown. A player
                   who never played and was drafted more than a season earlier is worth nothing (a stash).
Skills are cuts of the graded decisions (each grade times his credit weight). Repeatability: each person's
decisions split by date into halves; the halves' per-decision rates correlated across people, with a 95%
interval. A skill whose interval includes zero is labeled "describes what happened" and gets no percentile.
Shrinkage toward the average per decision uses k = half size x (1 - r) / r (the split-half reliability);
below k decisions, the low-sample hatch.

    python3 gm5.py      # -> out/gm_spells.json, out/gm_skills.json, out/gm_repeatability.txt
"""
import bisect, collections, datetime as dt, json, math, os, sys
from functools import lru_cache
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
import facts
import grade as GR
import ownpicks
import salary_slots as SAL  # noqa: E402  (years of control, cost: Module 6)
from tenures import franchise, shift  # noqa: E402

RATES = (0.0, 0.05, 0.10, 0.20)
# Everyone who ran a front office for a game or made a move is ranked, on what he has done so far (Adam, Dec 22 2026: the
# number is a total of what happened, not a rate that a short stretch makes noisy). MIN_SEASONS finished seasons (B38: each at
# least half his) is only the line under which a job is labelled short, and left out of the per-season comparison lines.
MIN_SEASONS = 2
FULL_SEASON = 82         # the season in progress counts its games so far against a full schedule, not against itself
G = json.load(open(os.path.join(OUT, 'games.json')))
T = json.load(open(os.path.join(OUT, 'gm_tenures.json')))
C = GR.C
D = json.load(open(os.path.join(OUT, 'gm_decisions.json')))
# Two comparisons that feed skills only (never GM Value Added, never the conservation check): how each board pick sits
# against the consensus (draftstyle.py), and the holding credit for young players kept (holding.py).
_STYLE = json.load(open(os.path.join(OUT, 'gm_draft_style.json'))) if os.path.exists(os.path.join(OUT, 'gm_draft_style.json')) else {}
for _d in D:
    if _d['type'] == 'draft' and _d.get('decision_id') in _STYLE:
        _d['style'] = _STYLE[_d['decision_id']]
HOLDS = json.load(open(os.path.join(OUT, 'gm_holds.json')))['holds'] if os.path.exists(os.path.join(OUT, 'gm_holds.json')) else []
# How a roster handed over is counted (Adam, Dec 23 2026: "it's not good enough yet"): THEN of it as it looked the day it changed
# hands, the rest as it turned out. Until then it was all as it turned out, so Larry Riley was 9th ever on what Stephen Curry did
# after he had left. The half is a choice: tested on GMs' later moves, no weight from 0 to 1 predicted them better than another.
THEN = 0.5
# Titles won count beside the chance of them, WON of the season's titles as won and the rest as expected. Until then only the
# chance counted, and Mitch Kupchak was 280th of 285 with four titles. A choice too: a champion does win again a little more often than
# its chances say (12 against 8.0 in the 46 seasons after a title), which backs some weight on the winning and does not fix how much.
WON = 0.5
NO_DAY = 0.25                   # at the time, a GM is ranked with a projection for all but this share of his moves
NAME = {t['person_id']: t['person'] for t in T}
TID = {t['tenure_id']: t for t in T}


# Read when first asked for, not when this module is imported: holding.py, draftstyle.py and titles_ref.py import it before
# pickluck.py and day_grades.py have made these two (B634).
@lru_cache(maxsize=None)
def pick_luck():
    """pickluck.py's {decision: what the lottery and an obvious pick gave}."""
    return json.load(open(os.path.join(OUT, 'gm_pick_luck.json')))


@lru_cache(maxsize=None)
def day_grades():
    """day_grades.py's {decision: the move as our models had it on the day}."""
    return json.load(open(os.path.join(OUT, 'day_grades.json')))['grades']


def season_games(team, y):
    s = f'{y - 1}-{str(y)[2:]}'
    for ab, dates in G.get(s, {}).items():
        f = 'CHO' if ab == 'CHA' and y >= 2005 else franchise(ab)
        if f == team:
            return dates
    return []


# ---------------------------------------------------------------- spells from the credit table
def spells():
    out = collections.defaultdict(lambda: {'segs': []})
    for team, segs in C.items():
        for s in segs:
            for p in s['people']:
                pid = TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id'])
                out[(pid, team)]['segs'].append((s['from'], s['to'], p['weight'], s.get('split')))
    res = []
    for (pid, team), v in out.items():
        segs = sorted(v['segs'])
        # spells: runs of segments with no gap longer than a day
        cur = [segs[0]]
        for sg in segs[1:]:
            if sg[0] <= shift(cur[-1][1], 1):
                cur.append(sg)
            else:
                res.append((pid, team, cur)); cur = [sg]
        res.append((pid, team, cur))
    return res


def finished(y):
    """A season (by its end year) is finished once its year's July has come: the Finals are over."""
    return y < GR.NOW_SEASON or GR.TODAY >= f'{y}-07-01'


@lru_cache(maxsize=None)
def played_share(team, y, day=None):
    """How much of a season's schedule a team has played (before `day`, or so far): 1 for a finished season."""
    dates = season_games(team, y)
    full = len(dates) if finished(y) or y < GR.NOW_SEASON else max(FULL_SEASON, len(dates))
    return sum(1 for d in dates if day is None or d < day) / full if full else 0.0


def weight_on(segs, d):
    i = bisect.bisect_right([s[0] for s in segs], d) - 1
    if i >= 0 and segs[i][0] <= d <= segs[i][1]:
        return segs[i][2]
    return 0.0


TEAMVAL = collections.defaultdict(float)
for (pid, y), v in GR.VAL.items():
    for team, sh in GR.SHARE.get((pid, y), {}).items():
        TEAMVAL[(team, y)] += v * sh


LEAGUE_AVG = {}
for (team, y), v in TEAMVAL.items():
    LEAGUE_AVG.setdefault(y, []).append(v)
LEAGUE_AVG = {y: float(np.mean(v)) for y, v in LEAGUE_AVG.items()}


# Team results: mean game margin by team-season. Player value above the league average tracks margin at about 73
# value points per point of margin (1980s 74, 1990s 72, 2000-07 79, 2008-15 75, 2016-26 67; correlation 0.97 to 0.98 in each;
# with Savant value alone 56, and 0.80), so margin x 73 is the same scale. It counts what player value misses: fit, coaching.
MARGIN_TO_VALUE = 73.0
_R = json.load(open(os.path.join(OUT, 'results.json')))
MARGIN = {}
for _k, _teams in _R.items():
    _y = int(_k[:4]) + 1
    for _ab, _g in _teams.items():
        _f = 'CHO' if _ab == 'CHA' and _y >= 2005 else franchise(_ab)
        if _g:
            MARGIN[(_f, _y)] = float(np.mean([x[2] for x in _g]))


# Luck-adjusted (luck.py): opponent 3PM -> opp 3PA x league 3P%, opp FTM -> opp FTA x league FT% (the Nov 19 defense test).
_L = json.load(open(os.path.join(OUT, 'luck_margins.json')))
LUCK = {(f, int(k[:4]) + 1): v['luck'] for k, s in _L.items() for f, v in s['teams'].items()}
from luck import LUCK_SHARE  # noqa: E402  (0.3: the share of the luck term counted, measured in luck_study.py)
ADJ = {k: m + LUCK_SHARE * LUCK.get(k, 0.0) for k, m in MARGIN.items()}
_pts = [(ADJ[k], TEAMVAL[k] - LEAGUE_AVG[k[1]]) for k in ADJ if k in TEAMVAL and k[1] < 2026]
ADJ_TO_VALUE = float(np.polyfit([a for a, b in _pts], [b for a, b in _pts], 1)[0])   # value points per adjusted margin point
if os.environ.get('GM_ADJ_TO_VALUE'):              # diagnostics only: hold the scale (to separate its effect from the ledger's)
    ADJ_TO_VALUE = float(os.environ['GM_ADJ_TO_VALUE'])
LUCK_MISSING = sorted(k for k in MARGIN if k not in LUCK)


def produced_margin(team, segs, adjusted=True):
    """The headline's production: (luck-adjusted) margin per game x value points per margin point x his share of the
    season's games. Margin includes coaching (noted on the page). The season in progress counts for the games it has played
    (B476: until Dec 23 2026 a quarter of a season was credited as a whole one, on top of the games to come in what he would leave)."""
    tot = 0.0
    for y in range(GR.season_of(segs[0][0]), min(GR.season_of(segs[-1][1]), GR.NOW_SEASON) + 1):
        dates = season_games(team, y)
        src = ADJ if adjusted else MARGIN
        if dates and (team, y) in src:
            tot += src[(team, y)] * (ADJ_TO_VALUE if adjusted else MARGIN_TO_VALUE) * played_share(team, y) * sum(weight_on(segs, d) for d in dates) / len(dates)
    return tot


def produced(team, segs):
    """Season value times his weight on each game date (games of a season he was credited for); also the same with the
    league's average team value that season taken off (what an average GM would have produced in his seat)."""
    tot, by, above = 0.0, {}, 0.0
    y0, y1 = GR.season_of(segs[0][0]), GR.season_of(segs[-1][1])
    for y in range(y0, min(y1, GR.NOW_SEASON) + 1):
        dates = season_games(team, y)
        if not dates:
            continue
        wts = [weight_on(segs, d) for d in dates]
        share = sum(wts) / len(dates)
        if share:
            v = TEAMVAL.get((team, y), 0.0) * share
            by[y] = v
            tot += v
            above += (TEAMVAL.get((team, y), 0.0) - LEAGUE_AVG.get(y, 0.0)) * share
    return tot, by, above


# ---------------------------------------------------------------- holdings on a date
EVS = sorted([(e['date'], i, e) for i, e in enumerate(GR.E)], key=lambda x: (x[0], x[1]))
# each team's own picks, before the ledger's first move of them (ownpicks.py): seven drafts ahead
_DRAFTED_ON = dict(GR.DRAFT_DATE)
NEXT_DRAFT = max(_DRAFTED_ON) + 1
TEAMS_NOW = sorted({'CHO' if ab == 'CHA' else franchise(ab) for ab in G[max(G)]})
OWN, _new = ownpicks.build(GR.A, GR.E, GR.SN.WD, _DRAFTED_ON, TEAMS_NOW, NEXT_DRAFT)
GR.A.update(_new)
OWN_OF = {r['asset']: r for r in OWN}
_OWN_BY = collections.defaultdict(list)
for _r in OWN:
    _OWN_BY[_r['team']].append(_r)


# the swap rights each team owes, from the trade that gave one to the day it is used, lapses or comes back: 'owe:' + the
# right, worth to the team what it is worth to its holder, below zero (swaps.py)
OWED = [('owe:' + a, ev[0][2]['from'], ev[0][0], ev[-1][0] if ev[-1][2]['to'] == 'RETIRED' else None) for a, ev in GR.EV.items() if a.startswith('swap:')]


def holdings(queries):
    """queries: [(date, team)] -> {(date, team): [asset ids held at the start of that day]}: what the ledger's moves say,
    and the team's own picks not yet moved (ownpicks.py)"""
    qs = sorted(set(queries))
    holder, out, j = {}, {}, 0
    for d, team in qs:
        while j < len(EVS) and (EVS[j][0] < d or (EVS[j][2]['kind'] == 'opening' and EVS[j][0] <= d)):
            e = EVS[j][2]
            holder[e['asset']] = e['to']
            j += 1
        mine = [a for a, h in holder.items() if h == team]
        have = set(mine)
        out[(d, team)] = mine + [a for a in ownpicks.held_on(_OWN_BY[team], d, team) if a not in have] \
            + [a for a, t, d0, d1 in OWED if t == team and d0 < d and (d1 is None or d <= d1)]
    return out


@lru_cache(maxsize=None)
def own_pick_seasons(aid, d):
    """({season: value}, early era) of a team's own pick on a day before its first move: the slots that team's pick could
    land in as of the day (whose it is was never in doubt, whatever the ledger's notes said later)."""
    r = OWN_OF[aid]
    s = GR.SN.pick_value(r['year'], r['round'], r['team'], d)
    return {r['year'] + k: v for k, v in enumerate(s['by_season'], 1)}, bool(s['early_era'])


def own_unmoved(aid, d):
    """Whether, on day d, this is a team's own pick that no move has touched yet (or a swap right it owes: how high either
    team then finishes is the next man's doing in both)."""
    if aid.startswith('owe:'):
        return True
    own = OWN_OF.get(aid)
    return bool(own) and own['from'] < d and (own['to'] is None or d <= own['to'])


def asset_seasons(aid, d):
    a = GR.A.get(aid, {})
    if aid.startswith('player:'):
        pid = GR.pid_of(aid)
        bp = GR.SN.BY.get(pid, {})
        dr = a.get('drafted')
        if not any(y <= GR.season_of(d) for y in bp) and dr and dr[0] < GR.season_of(d) - 1 and dr[1] > 30:
            return {}, False                     # a second-round stash: drafted more than a season ago, never played
        # a first-rounder who has not played yet (injured, or not yet over) is valued from his draft slot
    if aid.startswith('owe:'):
        s, early, _ = GR.pv(aid[4:], d)
        return {y: -v for y, v in s.items()}, early
    if not aid.startswith(('player:', 'pick:', 'swap:')):
        return {}, False
    if own_unmoved(aid, d):
        return own_pick_seasons(aid, d)
    s, early, _ = GR.pv(aid, d)
    return s, early


NEXT = collections.defaultdict(list)
for _e in GR.E:
    NEXT[_e['asset']].append((_e['date'], _e['kind'], _e['from']))
for _v in NEXT.values():
    _v.sort()
TEAM_GAMES = collections.defaultdict(list)
for _s, _teams in G.items():
    _y = int(_s[:4]) + 1
    for _ab, _dates in _teams.items():
        TEAM_GAMES['CHO' if _ab == 'CHA' and _y >= 2005 else franchise(_ab)] += _dates
for _v in TEAM_GAMES.values():
    _v.sort()


def weighted(a, d, team):
    """[(season, projected value x the chance the team still controls him)] for the ten seasons from d's (expected
    control: control_model.py), and whether the projection is early-era."""
    s, e = asset_seasons(a, d)
    w = CM.weights_of(a, team, d) if s else {}
    return [(y, v * w[y]) for y, v in s.items() if y in w], e


def paid_through(a, d, team):
    """The last season whose pay was settled the day an asset changed hands: a man's deal (payroll.py), a pick's rookie deal. What it gives after
    that costs whoever holds it then a new deal. Every season before 2005-06, the first with pay on file."""
    if a.startswith('player:'):
        rw = GR.rights_window(a, d)
        end = rw[0] + ROOKIE if rw and rw[1] <= 30 else PR.through(a, team, d)
    else:
        a = a[4:] if a.startswith('owe:') else a
        Y = (GR.A.get(a) or {}).get('year')
        end = Y + ROOKIE if Y else 9999
    return max(PR.FROM - 1, end)


ROOKIE = 4


def held(assets, d, team):
    """What a team held for valuing: its assets, and in July and August the free agents it could still keep."""
    have = set(assets)
    return list(assets) + [a for a in CM.pending(team, d) if a not in have]


def pv_rates(assets, d, team, by=None):
    """The projected value of what a team held on d, weighted by expected control. by: a Counter to collect the
    undiscounted value by season (for the titles version)."""
    y0 = GR.season_of(d)
    tot = {r: 0.0 for r in RATES}
    early = False
    for a in held(assets, d, team):
        s, e = weighted(a, d, team)
        early = early or e
        for y, v in s:
            if by is not None:
                by[y] += v
        for y, v in beyond(s, a, d, team):
            for r in RATES:
                tot[r] += v / (1 + r) ** (y - y0)
    return tot, early


def beyond(s, a, d, team):
    """Projected seasons as a handover counts them: past the deal he is on, only what he is likely to give beyond his next pay."""
    end, full = (paid_through(a, d, team), asset_seasons(a, d)[0]) if s else (0, {})
    return [(y, v if y <= end else PR.beyond(v, full.get(y))) for y, v in s]


BR_OF = {}               # the id a man's seasons are kept under -> his Basketball-Reference id


class beyond_pay:
    """Inside it, grade.rv reads each season played as what the man gave beyond what he was paid for it."""
    mem = None

    def __enter__(self):
        if beyond_pay.mem is None:
            beyond_pay.mem = (type(GR._RV)(), type(GR._LIVE)(), {k: beyond_pay.net(*k, v) for k, v in GR.VAL.items()})
        self.keep = (GR._RV, GR._LIVE, GR.VAL, GR.CTL)
        GR._RV, GR._LIVE, GR.VAL = beyond_pay.mem
        self.slot = GR._slot
        GR._slot = lambda Y, ov, day: tuple((y, v if y <= Y + ROOKIE or y < PR.FROM else PR.beyond(v)) for y, v in self.slot(Y, ov, day))
        GR.CTL = CM

    def __exit__(self, *x):
        GR._RV, GR._LIVE, GR.VAL, GR.CTL = self.keep
        GR._slot = self.slot

    @staticmethod
    def net(vid, y, v):
        if not BR_OF:
            BR_OF.update({GR.vid_of(a): a[7:] for a in GR.A if a.startswith('player:')})
        p = PR.LIVE.get(BR_OF.get(vid), {}).get(y) if y >= PR.FROM else None
        return v if v <= 0 or not p else max(0.0, v - p / PR.cap(y) * PR.price(y))


class controlled:
    """Inside it, grade.rv weights what has not been played yet (and a used pick's slot) by expected control. Its own
    memory, so no decision's grade reads a weighted value."""
    _mem = None

    def __enter__(self):
        if controlled._mem is None:
            controlled._mem = (type(GR._RV)(), type(GR._LIVE)())
        self.keep = (GR._RV, GR._LIVE, GR.CTL)
        GR._RV, GR._LIVE = controlled._mem
        GR.CTL = CM

    def __exit__(self, *x):
        GR._RV, GR._LIVE, GR.CTL = self.keep


def realized_seasons(a, d, team):
    """[(season, what the team got)] over ten seasons: his production for it while it held him, then whatever he was
    traded for, followed through the asset tree; a pick at its slot's expectation once it conveys (the player chosen is
    the grade of whoever made the pick), draft rights at the slot. Never production for another team. Seasons not played
    yet, and slots, by expected control. The first season counts from day d on (its share of games left).
    The team's own picks not yet moved stay at what they were expected to bring that day: how high the team then finishes
    and what it does with the pick are the next man's doing, not what he was handed."""
    y0 = GR.season_of(d)
    if own_unmoved(a, d):
        return weighted(a, d, team)[0]
    after = 1 - played_share(team, y0, d) if season_games(team, y0) else 1.0
    with controlled():
        vals = GR.rv(a, team, d)
    return [(y, v * after if y == y0 and a.startswith('player:') and not GR.rights_window(a, d) else v)
            for y, v in vals if y0 <= y < y0 + GR.HORIZON]


OWN_SEASONS = 10000


def realized_rates(assets, d, team, by=None):
    """As pv_rates, valued at what the team actually got from the assets. In by, the team's own unmoved picks are kept
    apart (OWN_SEASONS + season): they stay at their expected value, so their titles do too."""
    y0 = GR.season_of(d)
    tot = {r: 0.0 for r in RATES}
    for a in assets:
        apart = OWN_SEASONS if by is not None and own_unmoved(a, d) else 0
        for y, v in realized_seasons(a, d, team):
            if by is not None:
                by[apart + y] += v
        for y, v in realized_beyond(a, d, team):
            for r in RATES:
                tot[r] += v / (1 + r) ** (y - y0)
    return tot


def realized_beyond(a, d, team):
    """realized_seasons as a handover counts them: past the deal he was on that day, only what he (or whoever he was traded for) gave beyond
    his pay, as the next deal is charged to the man who signed it (payroll.py)."""
    s, end = realized_seasons(a, d, team), paid_through(a, d, team)
    if own_unmoved(a, d):
        return beyond(s, a, d, team)
    if not any(y > end for y, _ in s):
        return s
    with beyond_pay():
        net = dict(GR.rv(a, team, d))
    full = asset_seasons(a, GR.TODAY)[0] if a.startswith('player:') else {}
    return [(y, v if y <= end else net.get(y, 0.0) if y < GR.NOW_SEASON else PR.beyond(v, full.get(y))) for y, v in s]


COSTS = SAL.costs(D)

# a handover's uncertain days (no source dates it, or both men's names are on one day): the decisions in it are split
# between the people it names, and so is the roster: each share changes hands when the credit does (Adam, Nov 29), half at
# the window's start and half at its end for two people.
WINDOW = ('undated handover', 'same-day handover', 'hierarchy not sourced')
EDGE = 15           # days after a season's first game: a window over the opener that ends by then is valued the day before it


def handovers(SP):
    """([(day, share, day as it turned out)] inherited, the same left) for every spell, by its index in SP. On each day a team's shares of
    charge change, whoever's rises inherits the rise and whoever's falls leaves the fall, both valued the same day: what
    is left always equals what is inherited. A vacancy changes hands when it ends, except where a source says the job stood empty
    (facts.VACANT): the last man leaves what there was that day, and his successor inherits what there is when he comes. A window that runs over a season's
    first game and ends within EDGE days is valued the day before that game at the time (the projection turns in-season,
    with no games played, on opening day), and as it turned out on its own last day: from opening day a man drafted in the
    window counts for what he became, so that is shared half and half, as his draft is (Adam, Nov 29). The shares held
    today are left today."""
    inh, left = collections.defaultdict(list), collections.defaultdict(list)
    by_team = collections.defaultdict(list)
    for i, (pid, team, segs) in enumerate(SP):
        for s in segs:
            by_team[team].append((s[0], s[1], s[2], s[3], i))
    for team, L in by_team.items():
        cur, win = {}, None                               # win: the day the window now open began
        for a in sorted({s[0] for s in L} | {shift(s[1], 1) for s in L}):
            on = [s for s in L if s[0] <= a <= s[1]]
            if not on:
                # nobody in the job. Where a source says it stood empty (facts.VACANT) the last man's books close there: what the club did
                # until his successor came is neither's (Phoenix, July 1 to 19, 2010). Otherwise whoever held it still does
                if any(v['team'] == team and v['from'] <= a <= v['to'] for v in facts.VACANT):
                    for k, v in cur.items():
                        left[k].append((a, v, a))
                    cur, win = {}, None
                continue
            new = {s[4]: s[2] for s in on}
            tot = sum(new.values())
            new = {k: v / tot for k, v in new.items()}
            day = a
            op = CM.OPENER.get(GR.season_of(a))
            if win and op and win < op <= a <= shift(op, EDGE):
                day = shift(op, -1)
            for k in set(cur) | set(new):
                dv = new.get(k, 0.0) - cur.get(k, 0.0)
                if abs(dv) > 1e-4:
                    (inh if dv > 0 else left)[k].append((day, abs(dv), a))
            w_ = any(s[3] in WINDOW for s in on)
            win = (win or a) if w_ else None
            cur = new
        for k, v in cur.items():
            left[k].append((GR.TODAY, v, GR.TODAY))
    return inh, left


import control_model as CM  # noqa: E402  (it reads this module's holdings and projections)
CM.bind(sys.modules[__name__])
import payroll as PR  # noqa: E402  (the payroll he signed for, against the league's average)
PR.bind(sys.modules[__name__])


# ---------------------------------------------------------------- skills from decisions
SKILLS = ['drafting', 'second-round finds', 'deviation success', 'fit picks', 'holding', 'trades', 'free agency', 'role players',
          're-signing and extensions', 'coach hiring', 'free agency against cost', 're-signing against cost']

ROLE_CONTRACTS = ('two-way', '10-day', 'exhibit 10')


def skill_of(d):
    """Which skill a decision feeds, and its per-decision value under each grade."""
    t = d['type']
    if d.get('first_deal'):                           # a drafted man's first contract is the pick's, not a re-signing (B481)
        return []
    if t == 'draft':
        st = d.get('style') or {}
        return ['drafting'] + (['second-round finds'] if d.get('round') == 2 else []) + \
            (['deviation success'] if st.get('deviation') else []) + (['fit picks'] if st.get('fit_class') == 'fit' else [])
    if t == 'hold':
        return ['holding']
    if t in ('cost fa', 'cost resign'):               # the same deals against what they cost (salary_slots.costs)
        return ['free agency against cost' if t == 'cost fa' else 're-signing against cost']
    if t in ('trade',):
        return ['trades']
    if t == 'signing':
        k = ['free agency']
        if d.get('contract') in ROLE_CONTRACTS:
            k.append('role players')
        return k
    if t in ('re-signing', 'extension'):
        return ['re-signing and extensions']
    if t in ('coach hire', 'coach firing'):
        return ['coach hiring']
    return []


HALF = 'half as it looked at the time, half as it turned out'
HALF_SO_FAR = HALF + ' so far (still in office)'


# ---------------------------------------------------------------- titles (titlecurve.py; titles.py has the model)
def titles_counted(team, y):
    """(titles a played season counts for: WON as won, the rest as expected; that over the expected, for a player's share of
    them), or None for a season not played."""
    import titlecurve as TC
    r = TC.realized(team, y)
    if not r:
        return None
    c = counted_at(r, r['E'])
    return c, c / r['E'] if r['E'] > 0 else 0.0


def league_value(day):
    """An average team's player value in the last season played before that day."""
    import titlecurve as TC
    played = [y for y in LEAGUE_AVG if y < GR.season_of(day) and y <= TC.LAST_PLAYED]
    return LEAGUE_AVG[max(played)] if played else LEAGUE_AVG[min(LEAGUE_AVG)]


def title_rate(team, y):
    """The titles a season counts for, for each point of player value on the team: played, or as projected today."""
    import titlecurve as TC
    if y <= TC.LAST_PLAYED:
        return TC.rate_level_played(team, y, TEAMVAL.get((team, y), 0.0)) * (titles_counted(team, y) or (0, 0))[1]
    return TC.rate_level_projected(team, y, league_value(GR.TODAY), today=True)


def counted_at(r, e):
    """The titles a played season r (titlecurve.realized) would have counted for had its chance been e instead. A title won is kept
    in the same measure as its chance (half the chance, half the title) and nothing is left to add to it: a move that left the team
    weaker in a season it won cost it no title (Norris Cole, Miami's pick before both of its titles). A stronger
    team that did not win would have in (e - E) / (1 - E) of the times it lost, and a weaker one still would not."""
    E = r['E']
    if r['won']:
        e = min(e, E)
    won = (e / E if E > 0 else 1.0) if r['won'] else (max(0.0, e - E) / (1 - E) if E < 1 else 0.0)
    return (1 - WON) * e + WON * won


def titles_moved(team, y, d):
    """What d of expected titles, taken out of a played season, takes out of the titles it counts for (d < 0: puts in)."""
    import titlecurve as TC
    r = TC.realized(team, y)
    return counted_at(r, r['E']) - counted_at(r, r['E'] - d)


def pick_luck(team, segs, decs, left=None):
    """What the lottery and the obvious picks in his decisions [(decision, his weight)] brought him, out of his score: {'points': {rate:},
    'lottery': {rate:}, 'titles':, 'most': the player behind at least half of it, or None}. A season he ran the team counts whole, like its margin; one after he left is discounted from the
    day he left, like what he left. The pay that came with it is off it, as his payroll is charged for that man too, or, on a deal
    signed after he left (left: the day, None in office), as what he left counts only beyond it: one anyone would have taken, on the most a team may pay, was lucky only for what he gave beyond it. Titles: its share of the team's value times the titles that season counts for, the split what he left and
    took over are counted by (with it less without it would hand Tim Duncan all of five titles, and Parker, Ginobili and the coach none)."""
    last = min(GR.season_of(segs[-1][1]), GR.NOW_SEASON)
    pts, lot, by, whose = {r: 0.0 for r in RATES}, {r: 0.0 for r in RATES}, collections.Counter(), collections.Counter()
    for d, wt in decs:
        L = pick_luck().get(d.get('decision_id'))
        for k in ('pick', 'lottery') if L else ():
            cost, net = dict(map(tuple, L[k + '_pay'])), dict(map(tuple, L[k + '_beyond']))
            end = max(int(d['date'][:4]) + ROOKIE, PR.through('player:' + d['player_br'], team, left or GR.TODAY) if k == 'pick' else 0)
            for y, v in L[k]:
                by[y] += wt * v
                for r in RATES:
                    x = wt * (net[y] if y > max(end, GR.NOW_SEASON) else v - cost.get(y, 0.0)) / (1 + r) ** max(0, y - last)
                    pts[r] += x
                    whose[d.get('player')] += x if r == 0.05 else 0.0
                    if k == 'lottery':
                        lot[r] += x
    tit = sum(v * GR.w(max(y, last), last) * title_rate(team, y) for y, v in by.items())
    top = max(whose, key=lambda p: whose[p] * pts[0.05], default=None)
    return {'points': pts, 'lottery': lot, 'titles': tit, 'most': {'player': top, 'points': round(whose[top], 1)} if top and whose[top] * pts[0.05] >= pts[0.05] ** 2 / 2 and abs(pts[0.05]) >= 100 else None}


def spell_titles(team, segs, active, inh, left, inh_to, left_to, luck=0.0):
    """Expected titles added, the same formula as the points: expected titles above an average team's while he ran it
    (each played season's title chance less 1/N, times his share of its games; the season in progress at today's
    projected chance, for the games played so far) + the titles of what he left - the titles of what he inherited: the roster's share of the team's
    expected titles by its share of the team's player value, season by season (titlecurve.rate_level_*: projected as of
    the day for "at the time"; the played seasons, then today's projection, for "as it turned out", but the team's
    own unmoved picks as projected that day, like their points). Titles won, expected titles and their gap (playoff luck)
    count played seasons only. A played season counts titles_counted (half won, half expected); what he left and inherited is half
    as it looked, half as it turned out (THEN); luck, the titles of his pick luck, comes off. inh, left, inh_to, left_to: [(value by season, day, share)], one for each day he took
    charge or gave it up (handovers)."""
    import titlecurve as TC
    above = expected = won = 0.0
    team_won = 0
    above_by = {}
    for y in range(GR.season_of(segs[0][0]), min(GR.season_of(segs[-1][1]), GR.NOW_SEASON) + 1):
        dates = season_games(team, y)
        if not dates:
            continue
        share = sum(weight_on(segs, d) for d in dates) / len(dates)
        if not share:
            continue
        r = TC.realized(team, y)
        if r:
            above_by[y] = (titles_counted(team, y)[0] - 1 / r['n']) * share
            expected += r['E'] * share
            won += r['won'] * share
            team_won += r['won']                       # B37: the team's titles in his spell, whole, beside his credited share
        elif y > TC.LAST_PLAYED:
            p = TC.projected(team, y, today=True)
            if p:
                above_by[y] = (p['chance'] - 1 / TC.n_teams(y)) * share * played_share(team, y)      # B476
    above = sum(above_by.values())

    def proj(by, day, today):
        y0, lv = GR.season_of(day), league_value(day)
        # a season under way is his to hand on only for the games left: the projection counts no more than those (B476, B482)
        return sum(v * GR.w(y, y0) * TC.rate_level_projected(team, y, lv, as_of=day, today=today) for y, v in by.items())

    def real(by, day):
        y0 = GR.season_of(day)
        own = {y - OWN_SEASONS: v for y, v in by.items() if y > OWN_SEASONS}      # the team's own picks: as projected that day
        by = {y: v for y, v in by.items() if y < OWN_SEASONS}
        return proj(own, day, False) + sum(v * GR.w(y, y0) * title_rate(team, y) for y, v in by.items())
    inh_at = sum(w * proj(by, d, False) for by, d, w in inh)
    left_at = sum(w * proj(by, d, d == GR.TODAY) for by, d, w in left)
    res = {'titles_produced_above_average': round(above, 4), 'titles_expected': round(expected, 4), 'titles_won': round(won, 4), 'titles_team_won': round(team_won),
           'playoff_luck': round(won - expected, 4), 'titles_inherited_at_time': round(inh_at, 4), 'titles_left_at_time': round(left_at, 4),
           'titles_added_at_time': round(above + left_at - inh_at - luck, 4)}
    inh_to = sum(w * real(by, d) for by, d, w in inh_to)
    left_to = left_at if active else sum(w * real(by, d) for by, d, w in left_to)      # still in office: today's roster, on projection
    res.update({'titles_inherited_turned_out': round(inh_to, 4), 'titles_left_turned_out': round(left_to, 4),
                'titles_added_turned_out': round(above + left_to - inh_to - luck, 4)})
    half = lambda at, to: round(THEN * at + (1 - THEN) * to, 4)
    res['titles_inherited'], res['titles_left'] = half(inh_at, inh_to), half(left_at, left_to)
    res['titles_pick_luck'] = round(luck, 4)
    res['titles_added'] = round(above + res['titles_left'] - res['titles_inherited'] - luck, 4)
    res['titles_by_season'] = {str(y): round(v, 4) for y, v in above_by.items()}
    return res


def on_the_day(decs):
    """His moves as our models had them on the day each was made (Adam, Dec 29 2026): the sum of day_grades.py's grades by his share of
    the credit, by kind, in points and titles. None of it is a result. Jobs from before the late 1980s have trades no model can
    see on the day; past NO_DAY of his moves he is not ranked on this."""
    by, titles, n, blind = collections.Counter({'draft': 0.0, 'trades': 0.0, 'signings': 0.0, 'kept': 0.0}), 0.0, 0.0, 0.0
    for d, wt in decs:
        g = day_grades().get(d['decision_id'])
        if not g:
            continue
        n += wt
        if g[0] is None:
            blind += wt
            continue
        by[{'draft': 'draft', 'trade': 'trades', 'sign-and-trade': 'trades', 'signing': 'signings'}.get(d['type'], 'kept')] += wt * g[0]
        titles += wt * g[1]
    return {'points': round(sum(by.values()), 1), 'titles': round(titles, 4), 'by': {k: round(v, 1) for k, v in by.items()},
            'moves': round(n, 2), 'not_projected': round(blind, 2), 'ranked': n > 0 and blind <= NO_DAY * n}


def blend(rows):
    """The default exchange rate: lambda points per expected title, so that points and lambda x titles each account
    for half of the variation across every GM spell (equal spread: lambda = sd(points) / sd(titles)). Blended =
    points + lambda x expected titles added."""
    pts = np.array([r['gm_value_added']['0.05'] for r in rows])
    tit = np.array([r['titles_added'] for r in rows])
    lam = float(pts.std() / tit.std())
    ranked = [r for r in rows if r['ranked']]
    lam_ranked = float(np.std([r['gm_value_added']['0.05'] for r in ranked]) / np.std([r['titles_added'] for r in ranked]))
    for r in rows:
        r['blended'] = round(r['gm_value_added']['0.05'] + lam * r['titles_added'], 1)
    meta = {'lambda': round(lam, 1), 'spells': len(rows), 'sd_points': round(float(pts.std()), 1), 'sd_titles': round(float(tit.std()), 4),
            'corr_points_titles': round(float(np.corrcoef(pts, tit)[0, 1]), 3), 'lambda_ranked_spells_only': round(lam_ranked, 1),
            'rule': 'lambda = sd(points) / sd(expected titles added) across all GM spells: each accounts for half of the blend\'s spread',
            'points_per_win': GR.POINTS_PER_WIN}
    json.dump(meta, open(os.path.join(OUT, 'gm_titles_meta.json'), 'w'), indent=1)
    return meta


def picks_gate():
    """Stops the build if a pick in the seven drafts ahead has no holder or two (ownpicks.off_books): blocks publishing."""
    H = holdings([(GR.TODAY, t) for t in TEAMS_NOW])
    off = ownpicks.off_books(GR.A, {t: H[(GR.TODAY, t)] for t in TEAMS_NOW}, TEAMS_NOW, NEXT_DRAFT)
    n = 2 * ownpicks.YEARS * len(TEAMS_NOW)
    if off:
        raise SystemExit(f'FAIL: {len(off)} of {n} future picks are not held by exactly one team: {off[:8]}')
    lost = sum(1 for a in GR.A.values() if a.get('resolved') == 'forfeited')
    print(f'PASS: each of the {n} first- and second-round picks in the next {ownpicks.YEARS} drafts is held by exactly one team ({lost} forfeited, held by none)', flush=True)


def main():
    picks_gate()
    SP = spells()
    print('spells', len(SP), flush=True)
    INH, LEFT = handovers(SP)
    q = sorted({(d, SP[i][1]) for m in (INH, LEFT) for i, ev in m.items() for x in ev for d in (x[0], x[2])})
    H = holdings(q)
    print('holdings', len(H), flush=True)
    by_person_dec = collections.defaultdict(list)
    rows, books = [], []
    for n_, (pid, team, segs) in enumerate(SP):
        start, end = segs[0][0], segs[-1][1]
        active = end >= shift(GR.TODAY, -1)
        endq = GR.TODAY if active else shift(end, 1)
        prod, prod_by, prod_above = produced(team, segs)
        # inherited and left: valued the day charge changed hands (handovers), the same day for both sides
        pm = produced_margin(team, segs)

        def total(events, fn, real=False):
            tot, bys, early = {r: 0.0 for r in RATES}, [], False
            for d, w, d_real in events:
                d = d_real if real else d
                by = collections.Counter()
                v = fn(H[(d, team)], d, team, by=by)
                if isinstance(v, tuple):
                    v, e = v
                    early = early or e
                for r in RATES:
                    tot[r] += w * v[r]
                bys.append((by, d, w))
            return tot, bys, early
        inh, b_inh, e0 = total(INH[n_], pv_rates)
        left, b_left, e1 = total(LEFT[n_], pv_rates)
        # as it turned out: what he inherited and left, at what it went on to produce. A GM still in office too (B458): the
        # seasons played since he took over have turned out, the rest is today's projection; what he would leave is today's
        # roster, on today's projection either way.
        inh_to, b_inh_to, _ = total(INH[n_], realized_rates, True)
        if active:
            left_to, b_left_to = left, b_left
        else:
            left_to, b_left_to, _ = total(LEFT[n_], realized_rates, True)
        seasons = max(1e-9, sum(len([x for x in season_games(team, y) if weight_on(segs, x) > 0]) / (max(1, len(season_games(team, y))) if finished(y) else FULL_SEASON)
                                for y in range(GR.season_of(start), min(GR.season_of(end), GR.NOW_SEASON) + 1)))
        # B38 (Dec 2026): Austin Ainge, in charge from June 2025, counted 2025-26 and the first 20 games of 2026-27 as two
        # full seasons and was ranked. Ranking counts a season only once it is finished and only if he ran half its games.
        counted = sum(1 for y in range(GR.season_of(start), min(GR.season_of(end), GR.NOW_SEASON) + 1)
                      if finished(y) and season_games(team, y)
                      and sum(1 for x in season_games(team, y) if weight_on(segs, x) > 0) >= len(season_games(team, y)) / 2)
        gmva = {r: prod + left[r] - inh[r] for r in RATES}
        # decisions credited to him at this team in this spell
        decs = []
        for d in D:
            if d['team'] != team or not (start <= d['agreed'] <= end):
                continue
            wt = sum(p['weight'] for p in d['credit']['people'] if TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == pid)
            if wt:
                decs.append((d, wt))
                by_person_dec[pid].append((d, wt))
        luck = pick_luck(team, segs, decs, None if active else shift(end, 1))
        tt = spell_titles(team, segs, active, b_inh, b_left, b_inh_to, b_left_to, luck['titles'])
        for d in HOLDS + COSTS:               # holding, and deals against cost: skills only, not his decisions
            if d['team'] != team or not (start <= d['agreed'] <= end):
                continue
            wt = sum(p['weight'] for p in d['credit']['people'] if TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == pid)
            if wt:
                by_person_dec[pid].append((d, wt))
        # The headline: every tenure as it turned out (what he inherited and left at what it went on to produce), one still
        # running as it has so far. The version on projection is kept beside it. Until B458 (Dec 22 2026) a GM in office was
        # charged for what he inherited as it looked the day he took over, so what a player he was handed became counted as
        # his own work: Jon Horst was 6th with Giannis Antetokounmpo's prime charged at a 22-year-old's projection.
        # Since Dec 23 2026 half of each is as it looked that day (THEN), and his pick luck comes off.
        hi, hl = ({r: THEN * a[r] + (1 - THEN) * b[r] for r in RATES} for a, b in ((inh, inh_to), (left, left_to)))
        lk = luck['points']
        ran = PR.billed(team, segs, INH[n_], LEFT[n_])         # what he spent against the league (payroll.py)
        spent = sum(ran.values())
        rate = lambda x: {str(r): round(x(r), 1) for r in RATES}
        rows.append({'person_id': pid, 'person': NAME.get(pid, pid), 'team': team, 'start': start, 'end': None if active else end, 'active': active,
                     'seasons': round(seasons, 2), 'produced': round(prod, 1),
                     'headline_basis': HALF_SO_FAR if active else HALF,
                     'inherited': rate(lambda r: hi[r]), 'left': rate(lambda r: hl[r]),
                     'gmva_original': {str(r): round(gmva[r], 1) for r in RATES},          # the spec's formula: Data Room only
                     'gm_value_added': rate(lambda r: pm + hl[r] - hi[r] - lk[r] - spent),     # the headline: luck-adjusted margin
                     'pick_luck_most': luck['most'], 'pick_luck': rate(lambda r: lk[r]), 'lottery_luck': rate(lambda r: luck['lottery'][r]),
                     'gm_value_added_player': rate(lambda r: prod_above + hl[r] - hi[r] - lk[r] - spent),   # second line: player value
                     'produced_margin_adj': round(pm, 1),
                     'payroll': round(spent, 1), 'payroll_by_season': {str(y): round(v, 1) for y, v in ran.items()},
                     # ranked "at the time": his moves as projected on the day, and nothing that came after (day_grades.py)
                     'on_the_day': on_the_day(decs),
                     # the two halves of the headline, each with his pick luck off, so the headline is their average. The second is the page's "turned out".
                     'gm_value_added_at_time': rate(lambda r: pm + left[r] - inh[r] - lk[r] - spent),   # on projection, every tenure
                     'inherited_at_time': rate(lambda r: inh[r]), 'left_at_time': rate(lambda r: left[r]),
                     'gm_value_added_turned_out': rate(lambda r: pm + left_to[r] - inh_to[r] - lk[r] - spent),
                     'inherited_turned_out': rate(lambda r: inh_to[r]),
                     'left_turned_out': rate(lambda r: left_to[r]),
                     # the days behind the headline, and behind the at-the-time version
                     'valued_on': {'inherited': [[t, round(w, 4)] for d, w, t in INH[n_]], 'left': [[d if active else t, round(w, 4)] for d, w, t in LEFT[n_]]},
                     'valued_on_at_time': {'inherited': [[d, round(w, 4)] for d, w, t in INH[n_]], 'left': [[d, round(w, 4)] for d, w, t in LEFT[n_]]},
                     'ranked': (rk := seasons > 0.001 or bool(decs)), 'seasons_counted': counted, 'short': counted < MIN_SEASONS,
                     'rank_note': None if rk else 'no games or moves while in charge',
                     'gm_value_added_per_season': round((pm + hl[0.05] - hi[0.05] - lk[0.05] - spent) / max(seasons, 0.25), 1),
                     'produced_above_average': round(prod_above, 1),
                     'produced_from_margin_raw': round(produced_margin(team, segs, adjusted=False), 1), 'early_era': e0 or e1 or start < '1985-07-01',
                     'n_decisions': len(decs), 'shared': any(s[3] in ('co-leads',) for s in segs),
                     'luck_gap': round(sum((d['turned_out'] - d['at_time']) * wt for d, wt in decs if d.get('turned_out') is not None and d.get('at_time') is not None), 1),
                     **tt})
        # what the headline counts as left, season by season, for whatif.py (own unmoved picks apart, at OWN_SEASONS + season)
        books.append({'person_id': pid, 'team': team, 'start': start, 'segs': [list(x) for x in segs], 'left': [[{str(y): round(v, 3) for y, v in by.items()}, d, w] for by, d, w in b_left_to],
                      'counts': [round(hl[0.05] / left_to[0.05], 4) if left_to[0.05] > 1 else 1.0, round(tt['titles_left'] / tt['titles_left_turned_out'], 4) if tt['titles_left_turned_out'] > 1e-4 else 1.0]})
    json.dump(books, open(os.path.join(OUT, 'gm_left.json'), 'w'))
    lam = blend(rows)
    json.dump(rows, open(os.path.join(OUT, 'gm_spells.json'), 'w'), indent=0)
    print('GM Value Added for', len(rows), 'spells', flush=True)
    print(f"expected titles added: one title = {lam['lambda']:,.0f} points (each half of the variation across {lam['spells']} spells)", flush=True)
    return rows, by_person_dec


def kind_of(d):
    """What counts as the same kind of decision: its type and season, and for a draft pick also its pick range (a No. 1
    pick and a No. 45 are not alike, and bad teams keep picking high, so the range must not pass for skill), for a
    two-way, 10-day or Exhibit 10 signing its contract (each brings far less than a standard deal, so against the average
    signing whoever worked in the years of one kind looked alike in every half: role players passed for a skill, B241)."""
    if d['type'] == 'draft':
        import consensus
        return ('draft', GR.season_of(d['agreed']), consensus.bucket(d['slot']))
    if d['type'] == 'signing' and d.get('contract') in ROLE_CONTRACTS:
        return ('signing', GR.season_of(d['agreed']), d['contract'])
    return (d['type'], GR.season_of(d['agreed']))


def demean(by_person_dec):
    """Each grade against the league's average for that kind of decision (kind_of), so an era, a decision type or a
    draft position cannot pass for a person's skill."""
    acc = collections.defaultdict(list)
    for decs in by_person_dec.values():
        for d, wt in decs:
            for g in ('turned_out', 'at_time'):
                if d.get(g) is not None:
                    acc[(kind_of(d), g)].append(d[g])
    m = {k: float(np.mean(v)) for k, v in acc.items()}
    out = collections.defaultdict(list)
    for pid, decs in by_person_dec.items():
        for d, wt in decs:
            dd = dict(d)
            for g in ('turned_out', 'at_time'):
                if d.get(g) is not None:
                    dd[g] = d[g] - m[(kind_of(d), g)]
            out[pid].append((dd, wt))
    return out


def repeatability(by_person_dec):
    by_person_dec = demean(by_person_dec)
    rep = ['Is it skill? Each grade taken against the league average for that kind of decision that season; each person\'s decisions split by date into halves; '
           'the per-decision rate in each half, correlated across people.', '']
    results = {}
    skills = SKILLS
    for sk in skills:
        for grade in ('turned_out', 'at_time'):
            pairs = []
            halves = []
            for pid, decs in by_person_dec.items():
                xs = sorted([(d['agreed'], d[grade] * wt) for d, wt in decs if sk in skill_of(d) and d.get(grade) is not None])
                if len(xs) < 8:
                    continue
                h = len(xs) // 2
                a, b = [v for _, v in xs[:h]], [v for _, v in xs[h:]]
                pairs.append((np.mean(a), np.mean(b)))
                halves.append(h)
            if len(pairs) < 12:
                results[(sk, grade)] = None
                rep.append(f'{sk:28} {grade:11}: too few people with 8+ graded decisions ({len(pairs)})')
                continue
            x, y = np.array(pairs).T
            r = float(np.corrcoef(x, y)[0, 1])
            z, se = math.atanh(max(min(r, 0.999), -0.999)), 1 / math.sqrt(len(pairs) - 3)
            lo, hi = math.tanh(z - 1.96 * se), math.tanh(z + 1.96 * se)
            nh = float(np.mean(halves))
            k = nh * (1 - r) / r if r > 0 else None
            verdict = 'skill (repeats)' if lo > 0 else 'describes what happened'
            results[(sk, grade)] = {'r': r, 'lo': lo, 'hi': hi, 'people': len(pairs), 'half_size': nh, 'k': k, 'verdict': verdict}
            rep.append(f'{sk:28} {grade:11}: r {r:+.2f} [{lo:+.2f}, {hi:+.2f}]  people {len(pairs):3}  half size {nh:5.1f}  '
                       + (f'shrinkage k {k:6.1f}' if k else 'no shrinkage (does not repeat)') + f'  -> {verdict}')
    open(os.path.join(OUT, 'gm_repeatability.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))
    return results


def skills_table(by_person_dec, rel):
    """Per person: each skill's raw total, per decision, shrunk rate, percentile (skills that repeat only), low-sample hatch."""
    out = {}
    skills = sorted({s for (s, g) in rel})
    mean = {}
    for sk in skills:
        for grade in ('turned_out', 'at_time'):
            vals = [d[grade] for decs in by_person_dec.values() for d, wt in decs if sk in skill_of(d) and d.get(grade) is not None]
            mean[(sk, grade)] = float(np.mean(vals)) if vals else 0.0
    for pid, decs in by_person_dec.items():
        row = {'person': NAME.get(pid, pid), 'skills': {}}
        for sk in skills:
            for grade in ('turned_out', 'at_time'):
                xs = [d[grade] * wt for d, wt in decs if sk in skill_of(d) and d.get(grade) is not None]
                n = len(xs)
                if not n:
                    continue
                raw = float(np.mean(xs))
                R = rel.get((sk, grade))
                k = R['k'] if R and R.get('k') else None
                shr = mean[(sk, grade)] + (n / (n + k)) * (raw - mean[(sk, grade)]) if k else None
                row['skills'][f'{sk}|{grade}'] = {'n': n, 'total': round(sum(xs), 1), 'per_decision': round(raw, 1),
                                                  'shrunk': None if shr is None else round(shr, 2), 'low_sample': bool(k and n < k),
                                                  'repeats': bool(R and R['verdict'].startswith('skill')) and sk != 're-signing and extensions',
                                                  'note': 'may reflect the stars he had to re-sign; a percentile waits until salaries let us test value against cost' if sk == 're-signing and extensions' else None}
        out[pid] = row
    # percentiles among people with the skill graded, repeating skills only
    for key in {k for r in out.values() for k in r['skills']}:
        vals = sorted(r['skills'][key]['shrunk'] for r in out.values() if key in r['skills'] and r['skills'][key]['shrunk'] is not None)
        for r in out.values():
            s = r['skills'].get(key)
            if s and s['shrunk'] is not None and s['repeats']:
                s['pct'] = round(100 * bisect.bisect_left(vals, s['shrunk']) / max(1, len(vals) - 1))
    json.dump(out, open(os.path.join(OUT, 'gm_skills.json'), 'w'), indent=0)
    return out


if __name__ == '__main__':
    rows, byp = main()
    rel = repeatability(byp)
    sk = skills_table(demean(byp), {k: v for k, v in rel.items() if v})
    print('value points per luck-adjusted margin point', round(ADJ_TO_VALUE, 1), '| team-seasons without a luck row', len(LUCK_MISSING), LUCK_MISSING[:5])
    act = [r for r in rows if r['active']]
    print('active spells', len(act), '| shared spells', sum(1 for r in rows if r['shared']), '| early-era', sum(1 for r in rows if r['early_era']))
