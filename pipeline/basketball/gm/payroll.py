"""payroll.py: what a front office spent against the rest of the league, in points (Adam, Dec 24, 2026: "Yes, charge payroll"; then
"A new GM should obviously not be charged for the contracts he's handed").

GM Value Added counted what his teams won, whatever they cost. Each season's payroll above the league's average is now charged, and below
it credited, to whoever signed for it. From 2005-06 on: before it no payrolls are on file, and nothing is charged.

  the seasons he ran   the team's payroll by his share of its games, less what the team already owed for that season on the day he took
                       over: contracts signed before him and men already waived. Trading a handed contract away earns him the money it
                       saved, and what comes back is on him: a trade that matches salaries changes nothing
  after he left        what he left owed, or owes today for the seasons to come, less what he had been handed himself; 5% less a year, like
                       the points of the players he left

Both against the league: a payroll against the average of the 30, and what a team owed on a day against the average owed that day, so a new
GM is measured on what he added next to what the others added since. A season's whole charge is shared among the people who signed for it
and the league's payrolls add up to nothing above average, every season.

One price for a dollar: the points pay of a fifth of the cap buys on the Value tab's price of a player (pay_buys.py), in proportion.
That is a contender's price since Dec 27, 2026: a salary has to bring about a fifth more than on the market's. Over 630 team-seasons, money above the
average has brought 0.63 of the wins it says (95% of the time 0.25 to 1.00), and all of them since 2017-18 (1.06, then 1.30 from 2023-24), so the whole
price is charged. Fitted again whenever the price moves (move-weights/).

Pay still to come counts from the day it is signed, as the points of the man it buys do: a long deal for a fair price moves nothing, a bad one costs at
once. (Until the evening of Dec 24, 2026 it waited for the season to be played, so every extension raised a score first and was paid for later.)

    charge(team, y)               a whole season's payroll above the league's average, in points
    billed(team, segs, inh, left) {season: points} for a job (inh, left: gm5.handovers)
    owed(team, d)                 {season: share of the cap} on contracts and to waived men as the day begins
    through(aid, d)               the last season of the contract a man was on that day
    beyond(v, full)               what a man gives beyond his next pay, past the deal he is on
    paid(br, y, team)             what this team paid a man, as a share of the cap (pickluck.py: a lucky pick's pay is in his payroll too)
"""
import collections, datetime as dt, functools, json, os

import grade as GR
import salary_slots as SAL
import trade_pay as TP

FROM = 2006               # 2005-06, the first season with every team's payroll on file
LATER = 1.05              # a later season's pay counts 5% less a year, like a later season's points
YEARS = 8                 # seasons ahead a contract can run
AT = 0.20                 # the share of the cap whose price every dollar is charged at
_gm5 = None


def bind(module):
    """gm5.py hands itself over (run as a script it is not importable by name without loading everything again)."""
    global _gm5
    _gm5 = module


PROJECTED = {int(k[:4]) + 1: v['salary_cap'] for k, v in json.load(open(os.path.join(SAL.DATA, 'cap_projections.json')))['seasons'].items()}


@functools.lru_cache(None)
def cap(y):
    """A season's cap: set, else the league's projection, else the one before grown at the yearly rate of the last ten set (contracts/gm_model.py cap_ahead)."""
    there = max(k for k, v in TP.TH.items() if (v.get('salary_cap') or {}).get('value'))
    return TP.TH[y]['salary_cap']['value'] if y <= there else PROJECTED.get(y) or cap(y - 1) * (cap(there) / cap(there - 10)) ** 0.1


@functools.lru_cache(None)
def price(y):
    """Points for a whole cap of pay that season."""
    return TP.bought(max(FROM, y), AT) / AT


def _payrolls():
    """{(team as the payroll file has it, season): share of the cap}"""
    out = {}
    for v in json.load(open(os.path.join(SAL.DATA, 'team_payroll_history.json')))['teams'].values():
        y = int(v['season'][:4]) + 1
        if y >= FROM and v['team_salary']:
            out[(v['team'], y)] = v['team_salary'] / cap(y)
    now = json.load(open(os.path.join(SAL.DATA, 'team_payroll_2026_27.json')))
    y = int(now['season'][:4]) + 1
    for t, v in now['teams'].items():             # a man just signed whose pay nobody has reported: what is on file, the least the payroll can be
        spent = v['team_salary'] if v['team_salary'] is not None else v['known_salary']
        out.setdefault((t, y), spent / cap(y))
    return out


PAY = _payrolls()
_BY = collections.defaultdict(list)
for (_t, _y), _v in PAY.items():
    _BY[_y].append(_v)
AVERAGE = {y: sum(v) / len(v) for y, v in _BY.items()}


def charge(team, y):
    """A whole season's payroll above the league's average, in points; 0 before 2005-06. A team missing from the file stops the build."""
    if y < FROM:
        return 0.0
    k = (SAL._team(team, y), y)
    if k not in PAY:
        raise SystemExit(f'payroll: no payroll on file for {team} in {y}')
    return (PAY[k] - AVERAGE[y]) * price(y)


# ---------------------------------------------------------------- whose contract it is
# When a contract was signed: free-agent deals and extensions as recorded. Where the record is silent the salaries say it: a jump or a drop
# no raise allows starts a new one, and a run longer than any contract may be is split where its yearly step changes.
JUMP, DROP = 1.25, 0.75
STEP = 0.01               # of the salary: two raises of one contract differ by less
SIGNED_EARLY = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'extensions_signed.json')))['extensions']


def longest(y):
    """The most seasons one contract could run from season y: seven from 1999, six from 2005 (and an extension's one more since)."""
    return 7 if y < 2006 else 6


# salaries as signed (the largest on file, where a team's list repeats a traded man's) apart from money owed to men let go. Pay the league took
# off a team's books (an amnesty, a career-ending injury) is in no payroll
def _rows():
    live, gone, off = collections.defaultdict(dict), collections.defaultdict(list), set()
    for r in SAL._load('salaries')['rows']:
        b, y, t, x = r['br_id'], int(r['season'][:4]) + 1, r['team'], r.get('detail') or {}
        if x.get('amnesty') or x.get('career_ending'):
            off.add((b, y, t))
        if x.get('dead_money') and r['cap_hit']:
            gone[b].append((x['dead_money'].get('waived') or f'{y - 1}-07-01', y, t, r['cap_hit'] / cap(y)))
    for (b, y, t), v in TP.DEAD.items():
        if not any(x[1:3] == (y, t) for x in gone[b]):
            day = max((d for d, _, e in GR.EV.get(f'player:{b}', ()) if e['kind'] in ('waive', 'release') and SAL._team(e['from'], y) == t), default=f'{y - 1}-07-01')
            gone[b].append((day, y, t, v / cap(y)))
    for (b, y), v in TP.SALARY.items():
        for t, amount in v.items():
            if not any(x[1:3] == (y, t) for x in gone.get(b, ())):
                live[b][y] = max(amount, live[b].get(y, 0))
    return live, gone, off


LIVE, GONE, OFF_BOOKS = _rows()


@functools.lru_cache(None)
def deals(br):
    """({first season: the day it was signed}, the first seasons read off the salaries alone) of a man's contracts."""
    aid, pay = 'player:' + br, LIVE.get(br, {})
    known, loose = {}, []
    note = lambda y, d: known.__setitem__(y, min(d, known.get(y, '9999')))
    day = dt.date.fromisoformat
    for d in TP.EXTENDED.get(aid, ()):
        team = next((e['to'] for x, _, e in reversed(GR.EV[aid]) if x <= d), None)
        y = team and SAL.extension_start(aid, team, d)
        if y and y > GR.season_of(d):
            note(y, d)
        else:
            loose.append(d)
    for (b, lab), (y, n) in SAL._data()['terms'].items():
        if b == br and y not in known:
            known[y] = f'{lab[:4]}-10-31'
    told_by = {d for d, _ in TP.SIGNED.get(br, ())}
    extended = lambda d: any(abs((day(d) - day(x)).days) <= 7 for x in TP.EXTENDED.get(aid, ()))
    for d, y in TP.SIGNED.get(br, ()):
        if not extended(d):
            note(y, d)
    for k, (d, _, e) in enumerate(GR.EV.get(aid, ())):
        if e['kind'] == 'sign' or e['kind'] == 'trade' and GR.signed_and_traded(aid, k):
            note(GR.season_of(d), d)
        elif e['kind'] == 're-sign' and not extended(d) and d not in told_by:     # since 2005 a free agent's new deal is among the signings: one that is not there extends
            loose.append(d) if GR.SN.in_season(d) or d >= '2005-07-01' else note(GR.season_of(d), d)
    first = max((y for _, y, ov in GR.drafts_of(aid) if ov and ov <= 30), default=None)
    kept = {d for d, _, e in GR.EV.get(aid, ()) if e['kind'] == 're-sign'}
    for y in [y for y, d in known.items() if first and first + 1 < y <= first + 4 and d in kept]:       # signed in October of his last rookie season: it
        loose.append(known.pop(y))                                                                     # starts the season after (Pascal Siakam, 2019)
    for (b, lab), (y, n) in SAL._data()['terms'].items():
        if b == br and known.get(y) == f'{lab[:4]}-10-31':
            known[y] = max((d for d in loose if GR.season_of(d) == int(lab[:4]) + 1), default=known[y])
    known.update({x['first_season']: x['signed'] for x in SIGNED_EARLY if x['br_id'] == br})
    out, read, last = {}, set(), ''
    for y in sorted(pay):
        if y in known:
            out[y] = known[y]
        elif y - 1 not in pay or not DROP <= pay[y] / pay[y - 1] <= JUMP:
            if first and y - 1 in pay and y <= first + 4:       # a first-rounder's four seasons are one deal, whatever its fourth pays
                continue
            told = [d for d in loose if last < d < f'{y - 1}-11-01']
            out[y] = max(told) if told else f'{y - 1}-07-01'
            read |= set() if told else {y}
        last = out.get(y, last)
    for a in sorted(out):
        run = [a]
        while run[-1] + 1 in pay and run[-1] + 1 not in out:
            run.append(run[-1] + 1)
        if len(run) > longest(a):
            fresh = a
            for y in run[2:]:
                was, now = pay[y - 1] - pay[y - 2], pay[y] - pay[y - 1]
                if y > fresh + 1 and abs(now - was) > STEP * pay[y - 1]:
                    out[y], fresh = f'{y - 1}-07-01', y
                    read.add(y)
    return out, read


def through(aid, team, d):
    """The last season of the contracts a man had signed before day d, counting the season under way; 0 with none. A man drafted that summer is
    on the rookie deal that comes with his slot. Where only the salaries tell of a new deal, the contract feed's word on the old one goes first."""
    pay, (D, read) = LIVE.get(aid[7:], {}), deals(aid[7:])
    y, rw, before = GR.season_of(d), GR.rights_window(aid, d), (dt.date.fromisoformat(d) - dt.timedelta(1)).isoformat()
    told = GR.season_of(before) + (TP.contract(aid, team, before) or 0) - 1
    # signed after that day, or by then on a deal the salaries alone would end; a man let go in mid-season and signed again had a contract till then
    fresh = lambda z: z in D and D[z] >= d and not (z in read and z <= told)
    let_go = lambda z: z <= told and GR.SN.in_season(D[z]) and GR.season_of(D[z]) == z
    if rw:
        y = rw[0] + 1
        if y not in pay:
            return 0
    elif y not in pay:
        return 0
    else:
        on = max((k for k in D if k <= y), default=y)
        if fresh(on):
            return y if on == y and let_go(y) else 0
    while y + 1 in pay:
        if fresh(y + 1):
            return y + 1 if let_go(y + 1) else y
        y += 1
    return y


_HELD, _OWED = {}, {}


def owed(team, d):
    """{season: share of the cap} the team owed as day d began, the season under way in full: the men it held, on the contracts they had signed
    (at what they were paid, wherever they went), and men waived, before that day or later off one of those contracts."""
    if (team, d) not in _OWED:
        by, y0 = {}, max(FROM, GR.season_of(d))
        if (d, team) not in _HELD:
            _HELD.update(_gm5.holdings([(d, team)]))
        held = {a[7:] for a in _HELD[(d, team)] if a.startswith('player:')}
        for br in held:
            for y in range(y0, through('player:' + br, team, d) + 1):
                t = SAL._team(team, y)
                if y in LIVE[br] and (br, y, t) not in OFF_BOOKS:           # a pick still overseas is paid nothing until he comes
                    here = TP.SALARY.get((br, y), {}).get(t)
                    by[(br, y)] = (here or LIVE[br][y]) / cap(y)
        for br in held | LET_GO.get(SAL._team(team, y0), set()):
            for day, y, t, p in GONE.get(br, ()):
                ours = t == SAL._team(team, y)
                if y < y0 or (br, y, t) in OFF_BOOKS and ours:
                    continue
                if ours and day < d or br in held and day >= d and not any(d <= s <= day for s in deals(br)[0].values()):
                    by[(br, y)] = max(p, by.get((br, y), 0))
        out = collections.Counter()
        for (_, y), p in by.items():
            out[y] += p
        _OWED[(team, d)] = out
    return _OWED[(team, d)]


LET_GO = collections.defaultdict(set)
for _b, _v in GONE.items():
    for _, _y, _t, _ in _v:
        LET_GO[_t].add(_b)


@functools.lru_cache(None)
def owed_above(team, d):
    """{season: points} what a team owed that day above the average of the 30 whose payrolls that season is measured against. Nothing for a team
    that had not played yet (Charlotte's first front office): nobody handed it anything."""
    s = GR.season_of(d)
    y0, teams = max(FROM, s), sorted({t for t, y in _gm5.ADJ if y == s} or {t for t, y in _gm5.ADJ if y == s - 1})       # in the summer the season has no games yet
    if team not in teams:
        return {}
    need = [(d, t) for t in teams if (d, t) not in _HELD]
    if need:
        _HELD.update(_gm5.holdings(need))
    own = {t: owed(t, d) for t in teams}
    return {y: (own[team][y] - sum(o[y] for o in own.values()) / len(_BY.get(y) or teams)) * price(y) for y in range(y0, max(y0, GR.NOW_SEASON) + YEARS)}


def billed(team, segs, inh, left):
    """{season: points} a job answers for: the payroll of the games it ran, less what was owed when it began, and what it left owed (or owes today).
    inh, left: [(valued on, share, day)] as gm5.handovers has them, so what one man leaves another is handed, on the same day. Seasons after his
    last count at 5% a year less, like the players he left."""
    out = collections.Counter()
    last = min(GR.season_of(segs[-1][1]), GR.NOW_SEASON)
    for y in range(max(FROM, GR.season_of(segs[0][0])), last + 1):
        dates = _gm5.season_games(team, y)
        if dates and (team, y) in _gm5.ADJ:
            sh = _gm5.played_share(team, y) * sum(_gm5.weight_on(segs, d) for d in dates) / len(dates)
            if sh:
                out[y] += charge(team, y) * sh
    for ev, sign in ((inh, -1), (left, 1)):
        for _, w, d in ev:
            for y, v in to_come(team, d).items():
                out[y] += sign * w * v
    return {y: v / LATER ** max(0, y - last) for y, v in sorted(out.items()) if abs(v) > 1e-9}


@functools.lru_cache(None)
def to_come(team, d):
    """owed_above for what is still to be played on that day: a season under way by the part left."""
    return {y: v * (1 - _gm5.played_share(team, y, d)) for y, v in owed_above(team, d).items()}


def books(team, d):
    """What a team owed that day above the league's average, all its seasons in one sum, as the players it holds are summed (season_ranks.py)."""
    return sum(v / LATER ** (y - GR.season_of(d)) for y, v in to_come(team, d).items())


def paid(br, y, team):
    """What this team paid him for a season as a share of the cap: his salary, else what it owed him after letting him go, else his salary where
    another team's row has it (the file keeps a traded man on one team in some seasons). None with nothing on file."""
    here = TP.SALARY.get((br, y), {}).get(SAL._team(team, y))
    return (here / cap(y) if here else None) or TP.owed_after(br, y, team) or TP.pay_share(br, y, team) or None


def rookie(first, slot, rnd):
    """{season: points} the pay of a rookie deal that starts in season `first`."""
    out = {}
    for k in range(1, TP.ROOKIE_YEARS + 1):
        y = first + k - 1
        if y >= FROM:
            s = TP.scale(y, slot, k) if rnd == 1 else TP.minimum(y, k - 1)
            out[y] = (s if s is not None else TP.minimum(y, k - 1)) * price(y)
    return out


# Past the deal a man was handed over on, what he gives beyond his next pay. 0.25 of his points up to 200 a season, and 0.55 of those above it, because a
# maximum salary caps what a star can cost (the maximum of a man in his first six years buys about 235). Measured on every July 1 from 2005 to 2023 (28,474 seasons, 969 above 200),
# by what he was projected to give that season; a flat 27% misses the men above 200 by 20%, this by 3%, fitted on one half of the years and read on
# the other. tests_payroll.py measures it again.
BEYOND, STAR, CAPPED = 0.25, 0.55, 200.0


def beyond(v, full=None):
    """What is left of v points a season after the next pay of a man projected to give full of them (v, where that is all that is known)."""
    p = max(v, full or 0.0)
    return v if v <= 0 else v * (BEYOND if p <= CAPPED else (BEYOND * CAPPED + STAR * (p - CAPPED)) / p)


def usual(seasons, first, slot, rnd):
    """{season: points} the pay that usually comes with a pick: the rookie deal, then what the man usually taken there is worth."""
    c = rookie(first, slot, rnd)
    return {y: c.get(y, max(0.0, v)) for y, v in seasons.items() if y >= FROM}
