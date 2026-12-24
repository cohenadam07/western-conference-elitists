"""payroll.py: what a front office spent against the rest of the league, in points (Adam, Dec 24, 2026: "Yes, charge payroll").

GM Value Added counted what his teams won, whatever they cost. Each season he ran is now charged for the team's payroll above the
league's average that season, by his share of its games; below the average he is credited. From 2005-06 on: before it no payrolls
are on file, and nothing is charged.

One price for a dollar: the points pay of a fifth of the cap buys on the Value tab's price of a player (pay_buys.py), in proportion.
Over 630 team-seasons, money above the average has brought 0.79 of the wins that price says (95% of the time 0.33 to 1.23), so the
whole price is charged. The league's payrolls add up to nothing above average, every season.

A new GM is charged for deals he was handed, and one who leaves is not charged for deals that outlast him. Pay owed at a handover was tried
(signed deals; and those with what later deals would cost): it foresaw a team's next five seasons, payroll charged, a little better (a
typical miss of 31 to 32 wins against 33), but it paid a GM for holding an empty roster, so it is left out.

    charge(team, y)       a whole season's payroll above the league's average, in points
    ran(team, segs)       {season: points} for a job
    paid(br, y, team)     what this team paid a man, as a share of the cap (pickluck.py: a lucky pick's pay is in his payroll too)
"""
import collections, functools, json, os

import grade as GR
import salary_slots as SAL
import trade_pay as TP

FROM = 2006               # 2005-06, the first season with every team's payroll on file
AT = 0.20                 # the share of the cap whose price every dollar is charged at
_gm5 = None


def bind(module):
    """gm5.py hands itself over (run as a script it is not importable by name without loading everything again)."""
    global _gm5
    _gm5 = module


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
            out[(v['team'], y)] = v['team_salary'] / TP.cap(y)
    now = json.load(open(os.path.join(SAL.DATA, 'team_payroll_2026_27.json')))
    y = int(now['season'][:4]) + 1
    for t, v in now['teams'].items():
        out.setdefault((t, y), v['team_salary'] / TP.cap(y))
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


def ran(team, segs):
    """{season: points} over the share of each season's games he ran the team, as gm5.produced_margin shares the margin."""
    out = {}
    for y in range(max(FROM, GR.season_of(segs[0][0])), min(GR.season_of(segs[-1][1]), GR.NOW_SEASON) + 1):
        dates = _gm5.season_games(team, y)
        if dates and (team, y) in _gm5.ADJ:
            sh = _gm5.played_share(team, y) * sum(_gm5.weight_on(segs, d) for d in dates) / len(dates)
            if sh:
                out[y] = charge(team, y) * sh
    return out


def paid(br, y, team):
    """What this team paid him for a season as a share of the cap: his salary, else what it owed him after letting him go, else his salary where
    another team's row has it (the file keeps a traded man on one team in some seasons). None with nothing on file."""
    here = TP.SALARY.get((br, y), {}).get(SAL._team(team, y))
    return (here / TP.cap(y) if here else None) or TP.owed_after(br, y, team) or TP.pay_share(br, y, team) or None


def rookie(first, slot, rnd):
    """{season: points} the pay of a rookie deal that starts in season `first`."""
    out = {}
    for k in range(1, TP.ROOKIE_YEARS + 1):
        y = first + k - 1
        if y >= FROM:
            s = TP.scale(y, slot, k) if rnd == 1 else TP.minimum(y, k - 1)
            out[y] = (s if s is not None else TP.minimum(y, k - 1)) * price(y)
    return out


def usual(seasons, first, slot, rnd):
    """{season: points} the pay that usually comes with a pick: the rookie deal, then what the man usually taken there is worth."""
    c = rookie(first, slot, rnd)
    return {y: c.get(y, max(0.0, v)) for y, v in seasons.items() if y >= FROM}
