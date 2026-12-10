"""
salary_slots.py — the one place NBA GM Savant reads salaries from (SALARY_SLOTS.md lists every slot and what it will move).

Salaries are in from 1.1.0 (ENABLED): the page's files, the Data Room tables (gm_decisions, gm_seasons) and the connector
carry the fields below; null means not on file, or a season before 2005-06 ("judged without salaries").

The Contract tab's files (pipeline/basketball/contracts), read only from CONTRACTS_DATA (default
<repo>/pipeline/basketball/contracts/data):
    salaries_history.json, team_payroll_history.json      cap hits, Team Salary, tax, dead money
    gm_feed/control.json.gz                               contracts: seasons left, through trades
    gm_feed/contract_grades.json                          the market model's grade of each contract
    gm_feed/apron_status, coverage, cap_outlook           cap line, complete team-seasons, the next three seasons
AVAILABLE needs the files and ENABLED; without them every function returns its fields as None.
Nothing here reads Front Office (cap_engine, contracts_2026_27.json and the rest are never touched).

Units: dollars as whole US dollars; value_per_dollar in Savant points per $1 million of cost; years in seasons.
"""
import gzip, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get('CONTRACTS_DATA', os.path.join(HERE, '..', 'contracts', 'data'))
FILES = {'salaries': 'salaries_history.json', 'payroll': 'team_payroll_history.json', 'control': 'years_of_control.json.gz',
         'feed_control': 'gm_feed/control.json.gz', 'grades': 'gm_feed/contract_grades.json', 'apron': 'gm_feed/apron_status.json',
         'outlook': 'gm_feed/cap_outlook.json', 'coverage': 'gm_feed/coverage.json'}
ARRIVES = '1.1.0'
PRICED_FROM = 2006                 # salary-based numbers from 2005-06 (the season's end year); before: judged without salaries
JUDGED_WITHOUT = 'judged without salaries'

# the fields, in the order the Data Room columns carry them (the last two arrive with 1.1.0: the cost-adjusted grade
# beside the value grade, and what the market would have paid, for context)
DECISION_FIELDS = ('salary_cost', 'cap_hit', 'value_per_dollar', 'dead_money', 'years_of_control', 'cost_grade', 'cost_grade_turned_out', 'market_would_pay',
                   'contract_last_season', 'in_progress', 'cost_grade_1_1_0', 'cost_grade_turned_out_1_1_0', 'salary_cost_1_1_0', 'market_would_pay_1_1_0',
                   'grade_runs_low', 'owed_after_waiver')
SEASON_FIELDS = ('payroll', 'tax_paid', 'apron_status', 'dead_money', 'value_per_dollar')
SPELL_FIELDS = ('payroll_per_season', 'tax_paid', 'dead_money', 'value_per_dollar', 'cap_outlook', 'cap_management')
APRON_STATUS = ('under the cap', 'over the cap', 'over the tax', 'over the first apron', 'over the second apron')

# what salaries will change, in the page banner's order; each badge on the page links to its key
CHANGES = [
    ('fa', 'Free agency', 'each signing graded against what it cost: value projected at signing minus the points his pay bought at that summer\'s market price'),
    ('resign', 'Re-signing and extensions', 'the value kept against what it cost (it does not repeat, so it has no percentile)'),
    ('trades', 'Trades', 'salary taken on and sent out, dead money and tax, beside the value'),
    ('lists', 'Inherited and left behind', 'each later season counts by the chance the team still controls the player (expected control), so GM Value Added and expected titles added move'),
    ('cap', 'Cap outlook', "payroll, cap space, tax and apron status for every active GM's books"),
]

FILES_PRESENT = all(os.path.exists(os.path.join(DATA, f)) for f in FILES.values())
# Switched on by hand for 1.1.0 (Adam's go, Nov 29 2026); off, every field is null and the page says salaries are coming.
ENABLED = True
# GM_SALARIES=1 switches the readers on for a test or a dry run (Module 6 Phase B) without telling the page
TESTING = os.environ.get('GM_SALARIES') == '1'
AVAILABLE = (ENABLED or TESTING) and FILES_PRESENT


def _load(key):
    p = os.path.join(DATA, FILES[key])
    return json.load(gzip.open(p) if p.endswith('.gz') else open(p))


def meta():
    """The page's and the connector's salary block: whether salaries are in, and what they will change."""
    return {'available': AVAILABLE, 'arrives': ARRIVES, 'changes': [{'key': k, 'what': w, 'change': c} for k, w, c in CHANGES],
            'priced_from': f'{PRICED_FROM - 1}-{str(PRICED_FROM)[2:]}',
            'note': ('Salaries are in, from 2005-06; earlier seasons are judged without salaries.' if AVAILABLE else
                     f'Salaries arrive in NBA GM Savant {ARRIVES}. Until then value is counted without what it cost.')}


# ------------------------------------------------------------------ the Contract tab's files, read once
_C = {}


def _team(code, y):
    """GM Savant's franchise codes -> the Contract tab's (NBA) codes, for the season ending in year y."""
    c = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}.get(code, code)
    return 'CHA' if c == 'NOP' and y <= 2002 else c


def _label(y):
    return f'{y - 1}-{str(y)[2:]}'


def _data():
    if _C:
        return _C
    _C['pay'] = _load('payroll')['teams']
    _C['apron'] = _load('apron')['teams']
    _C['cov'] = set(_load('coverage')['complete'])
    sal = {}
    dead = {}
    for r in _load('salaries')['rows']:
        if r['cap_hit']:
            sal[(r['br_id'], r['season'], r['team'])] = r['cap_hit']
        dm = (r.get('detail') or {}).get('dead_money')
        if dm and r['cap_hit']:
            dead.setdefault((r['br_id'], r['team']), []).append((r['season'], dm.get('waived'), r['cap_hit']))
    _C['sal'], _C['dead'] = sal, dead
    dts = {}
    for (b, t), v in dead.items():
        for s, _, amt in v:
            dts[(s, t)] = dts.get((s, t), 0) + amt
    _C['dead_ts'] = dts
    g = {}
    for x in _load('grades')['contracts']:
        g.setdefault(x['br_id'], []).append(x)
    _C['grades'] = g
    _C['old'] = {}
    p = os.path.join(DATA, 'gm_feed', 'contract_grades_1_1_0.json.gz')
    for x in (json.load(gzip.open(p))['contracts'] if os.path.exists(p) else []):
        _C['old'].setdefault(x['br_id'], []).append(x)
    ctl = {}
    for r in _load('feed_control')['rows']:
        ctl.setdefault(r['br_id'], []).append(r)
    for v in ctl.values():
        v.sort(key=lambda r: r['date'])
    _C['control'] = ctl
    _C['control_all'] = {b: [v] for b, v in ctl.items()}
    _C['outlook'] = _load('outlook')['teams']
    th = json.load(open(os.path.join(DATA, '..', 'cba_thresholds.json')))['seasons']
    _C['th'] = {k: (v.get('salary_cap') or {}).get('value') for k, v in th.items()}
    return _C


def _pid(aid):
    return aid[7:] if isinstance(aid, str) and aid.startswith('player:') else None


def unsigned_rights(asset_id, day, team):
    """True if what the team held on that day was his draft rights, not yet signed: no contract to be on file, so the
    ten-season rule applies to him whatever the rest of the spell uses (Adam, Nov 29)."""
    br = _pid(asset_id)
    if not AVAILABLE or not br:
        return False
    t = _team(team, _y(day))
    rows = [r for r in _data()['control'].get(br, []) if r['team'] == t and r['date'] <= day]
    return bool(rows and rows[-1].get('unsigned_rights'))


def _y(date):
    return int(date[:4]) + 1 if date[5:7] >= '07' else int(date[:4])


def _control_on(br, team, day):
    """His control row with that team on or before the day: (seasons left, the row), or (None, row) if unknown."""
    rows = [r for r in _data()['control'].get(br, []) if r['team'] == team and r['date'] <= day]
    if not rows:
        return None, None
    r = rows[-1]
    if r['status'] != 'available':
        return None, r
    start, y = int(r['season'][:4]) + 1, _y(day)
    if y < start and r['seasons_under_contract']:
        # an extension that has not started: the seasons until it does are under the contract before it, if that covers
        # every one of them (Shai Gilgeous-Alexander, Nov 2026: 2026-27, then four more)
        have = {int(x['season'][:4]) + 1 + k for x in rows[:-1] if x['status'] == 'available' for k in range(x['seasons_under_contract'])}
        if all(z in have for z in range(y, start)):
            return r['seasons_under_contract'] + start - y, r
    used = max(0, y - start)
    return max(0, r['seasons_under_contract'] - used), r


def contract_grade(d):
    """The market model's grade of the contract a signing, re-signing or extension made (contract_grades.json), or None."""
    br = _pid(d.get('asset'))
    if not AVAILABLE or not br or d['type'] not in COSTED or _y(d['agreed']) < PRICED_FROM:
        return None
    import datetime as dt
    day, team = dt.date.fromisoformat(d['agreed']), _team(d['team'], _y(d['agreed']))
    near = [(abs((dt.date.fromisoformat(x['signed']) - day).days), x) for x in _data()['grades'].get(br, []) if x['team'] == team]
    near = [x for x in near if x[0] <= 7]
    return min(near, key=lambda x: x[0])[1] if near else None


COSTED = ('signing', 're-signing', 'extension')


def headline(d):
    """The grades a decision is shown by (page, connector, Data Room). A signing, re-signing or extension with its contract on
    file (2005-06 on): value over what he was paid, over the contract (the cost grades); the value itself stays beside it, as
    value, not a grade. Every other decision: its own grades; one of those three without a contract on file is 'judged
    without salaries'. -> {at_time, turned_out, basis, note, value_at_time, value_turned_out, in_progress, last_season}"""
    out = {'at_time': d.get('at_time'), 'turned_out': d.get('turned_out'), 'basis': d.get('grade_basis') or 'value', 'cost_note': None, 'ranked': True, 'runs_low': False,
           'value_at_time': None, 'value_turned_out': None, 'in_progress': None, 'last_season': None}
    if d['type'] not in COSTED:
        return out
    out.update(value_at_time=d.get('at_time'), value_turned_out=d.get('turned_out'))
    g = contract_grade(d)
    if not g:
        # not ranked beside the grades against pay (Adam, Dec 1 2026): its number is value, not value over pay
        out.update(basis='judged without salaries', cost_note=JUDGED_WITHOUT if AVAILABLE else None, ranked=not AVAILABLE or _y(d['agreed']) < PRICED_FROM)
        return out
    out.update(at_time=g['grade'], turned_out=g['grade_turned_out'], basis='value over what he was paid', in_progress=g['in_progress'], last_season=g['last_season'],
               cost_note=f"in progress: seasons not played yet count today's projection (the contract runs through {g['last_season']})" if g['in_progress'] else None,
               runs_low=bool(g.get('young_max_extension')))
    return out


def costs(decisions):
    """Free-agency and re-signing grades against cost, as skill credits (gm5.COSTS): one per graded contract. At the
    time: the points the market would have had to be paid for, less those his pay bought (gm_model.grades). As it turned
    out: the same with what he produced over the contract in place of the projection (a contract still running counts
    today's projection of what is left). One credit a contract (a signing two records describe counts once)."""
    out, seen = [], set()
    for d in sorted(decisions, key=lambda d: (d['agreed'], d['type'] != 'signing')):
        g = contract_grade(d)
        if not g or id(g) in seen:
            continue
        seen.add(id(g))
        out.append({'type': 'cost fa' if d['type'] == 'signing' else 'cost resign', 'team': d['team'], 'agreed': d['agreed'], 'asset': d['asset'],
                    'credit': d['credit'], 'at_time': g['grade'], 'turned_out': g['grade_turned_out'], 'pay': g.get('cost', g['pay']), 'max_deal': g['max_deal'],
                    'player': g['player'], 'in_progress': g['in_progress']})
    return out


def cap_management(team, seasons, decs):
    """Per spell, over its complete-coverage seasons from 2005-06 (seasons: [(end year, his share of its games, his
    production)]): dead money his waivers and buyouts created, luxury tax paid per point his teams were above average,
    seasons over the tax and each apron, and cap space left unused at season end. Each by his share; None without one."""
    if not AVAILABLE:
        return None
    C = _data()
    rows = []
    for y, w, prod in seasons:
        k = f'{_label(y)}|{_team(team, y)}'
        p = C['pay'].get(k)
        if y >= PRICED_FROM and k in C['cov'] and p:
            rows.append((y, w, prod, p, (C['apron'].get(k) or {}).get('apron_status')))
    if not rows:
        return None
    tax = sum(w * (p['tax_bill'] if p.get('tax_bill') is not None else (p.get('tax_owed') or 0)) for _, w, _, p, _ in rows)     # B40: the published bill where there is one
    prod = sum(x for _, _, x, _, _ in rows)
    over = lambda sts: round(sum(w for _, w, _, _, s in rows if s in sts), 2)
    unused = [(w, max(0, (C['th'].get(_label(y)) or 0) - (p.get('team_salary') or 0))) for y, w, _, p, _ in rows]
    n = sum(w for _, w, _, _, _ in rows)
    dead = sum((decision(d).get('dead_money') or 0) * w for d, w in decs if d['type'] in ('waiver', 'release') and _y(d['agreed']) >= PRICED_FROM)
    return {'seasons': [_label(y) for y, *_ in rows], 'share_seasons': round(n, 2), 'dead_money_created': int(round(dead)),
            'tax_paid': int(round(tax)), 'tax_per_point': int(round(tax / prod)) if prod >= 31.7 and tax > 0 else None, 'points': round(prod, 1),
            'seasons_over_tax': over(APRON_STATUS[2:]), 'seasons_over_first_apron': over(APRON_STATUS[3:]), 'seasons_over_second_apron': over(APRON_STATUS[4:]),
            'unused_cap_space_per_season': int(round(sum(w * u for w, u in unused) / n)) if n else None,
            'note': 'team salary on file at the last regular-season game; the first apron before 2023-24 is the one apron the CBA then had'}


def _old_grade(d, br, team):
    import datetime as dt
    day = dt.date.fromisoformat(d['agreed'])
    near = [(abs((dt.date.fromisoformat(x['signed']) - day).days), x) for x in _data()['old'].get(br, []) if x['team'] == team]
    near = [x for x in near if x[0] <= 7]
    return min(near, key=lambda x: x[0])[1] if near else None


def decision(d):
    """Salary fields for one graded decision (grade.py's row). Before 2005-06, or for a decision the files cannot
    speak to, the fields stay null and salary_note says why."""
    out = dict.fromkeys(DECISION_FIELDS)
    if not AVAILABLE:
        return out
    if _y(d['agreed']) < PRICED_FROM:
        out['salary_note'] = JUDGED_WITHOUT
        return out
    C = _data()
    y = _y(d['agreed'])
    t = d['type']
    br = _pid(d.get('asset'))
    team = _team(d['team'], y)
    if t in COSTED and br:
        old = _old_grade(d, br, team)
        if old:                                  # this release only: 1.1.0's numbers beside the new ones
            out.update(cost_grade_1_1_0=old['grade'], cost_grade_turned_out_1_1_0=old['grade_turned_out'], salary_cost_1_1_0=old['pay'], market_would_pay_1_1_0=old['market'])
        g = contract_grade(d)
        if g:
            cost = g.get('cost', g['pay'])          # what it cost: the seasons he played, plus what was still owed after a waiver
            out.update(salary_cost=cost, cap_hit=g['seasons'][0]['pay'], cost_grade=g['grade'], cost_grade_turned_out=g['grade_turned_out'], market_would_pay=g['market_would_pay'],
                       contract_last_season=g['last_season'], in_progress=g['in_progress'], grade_runs_low=bool(g.get('young_max_extension')),
                       owed_after_waiver=g.get('owed_after_waiver'),
                       value_per_dollar=round(sum(x['value'] for x in g['seasons']) / (cost / 1e6), 2) if cost else None,
                       salary_seasons=[x['season'] for x in g['seasons']], comps=g.get('comps'))
        else:
            out['salary_note'] = 'no verified salaries for this signing, or no projection on its date'
    elif t in ('trade', 'sign-and-trade') and d.get('in') is not None:
        s = _label(y)
        frm = {_pid(a) for a in d.get('out', [])} - {None}
        got = {_pid(a) for a in d.get('in', [])} - {None}
        cin = sum(C['sal'].get((b, s, team), 0) for b in got)
        cout = sum(sum(v for (bb, ss, tt), v in C['sal'].items() if bb == b and ss == s and tt != team) for b in frm)
        committed = 0
        for b in got:
            left, r = _control_on(b, team, d['agreed'])
            for k in range(left or 1):                 # the whole contract, on through any later trade of it
                x = _label(y + k)
                i = y + k - (int(r['season'][:4]) + 1) if r and r.get('teams') else -1
                committed += C['sal'].get((b, x, r['teams'][i] if 0 <= i < len(r['teams']) else team), 0)
        out.update(cap_hit=cin - cout, salary_cost=committed or None,
                   value_per_dollar=round(d['turned_out'] / (committed / 1e6), 2) if committed and d.get('turned_out') is not None else None)
    elif t in ('waiver', 'release') and br:
        dm = [v for s, w, v in C['dead'].get((br, team), []) if w == d['agreed']]
        out['dead_money'] = sum(dm) if dm else 0
    if br:
        left, _ = _control_on(br, team, d['agreed'])
        out['years_of_control'] = left
    return out


def season(team, y, produced=None):
    """Salary fields for one team-season (gm_seasons; a GM's share is applied by the caller where a field adds up).
    Null for a season without complete salary coverage, or before 2005-06."""
    out = dict.fromkeys(SEASON_FIELDS)
    if not AVAILABLE or y < PRICED_FROM:
        return out
    C = _data()
    k = f'{_label(y)}|{_team(team, y)}'
    if k not in C['cov'] or k not in C['pay']:
        return out
    p = C['pay'][k]
    out.update(payroll=p.get('team_salary'), tax_paid=(p['tax_bill'] if p.get('tax_bill') is not None else (p.get('tax_owed') or 0)), apron_status=(C['apron'].get(k) or {}).get('apron_status'),
               dead_money=C['dead_ts'].get((_label(y), _team(team, y)), 0))
    if produced is not None and out['payroll']:
        out['value_per_dollar'] = round(produced / (out['payroll'] / 1e6), 2)
    return out


def spell(spell_row, shares=None, seasons=None, decs=()):
    """Salary fields for one GM spell (the card and the connector's profile): season() over the spell, by the GM's
    share of each season (shares: {season end year: share}); cap outlook for an active spell."""
    out = dict.fromkeys(SPELL_FIELDS)
    if not AVAILABLE:
        return out
    C = _data()
    team = spell_row['team']
    if shares:
        rows = [(y, w, season(team, y)) for y, w in shares.items() if w > 0]
        rows = [(y, w, s) for y, w, s in rows if s['payroll'] is not None]
        if rows:
            n = sum(w for _, w, _ in rows)
            out['payroll_per_season'] = int(round(sum(w * s['payroll'] for _, w, s in rows) / n))
            out['tax_paid'] = int(round(sum(w * s['tax_paid'] for _, w, s in rows)))
            out['dead_money'] = int(round(sum(w * s['dead_money'] for _, w, s in rows)))
            out['salary_seasons'] = [_label(y) for y, _, _ in sorted(rows)]
        else:
            out['salary_note'] = JUDGED_WITHOUT
    if seasons:
        out['cap_management'] = cap_management(team, seasons, decs)
    if out['payroll_per_season'] and out['cap_management']:
        tot = sum(w * season(team, y)['payroll'] for y, w, _ in seasons if season(team, y)['payroll'])
        out['value_per_dollar'] = round(out['cap_management']['points'] / (tot / 1e6), 2) if tot else None
    if spell_row.get('active'):
        out['cap_outlook'] = C['outlook'].get(_team(team, 2027))
    return out


def asset(asset_id, day, team=None, outcome=False):
    """Years of control left on one asset on one day (the Inherited and Left behind lists, and the value behind
    them): seasons under contract with the team holding him then, counting the season in progress. A two-way
    contract controls its season. Restricted free agency (eligible at the contract's end): the team held the right
    to match, so in the projected (at-the-time) values control runs on through his next contract whether or not he
    re-signed (signed elsewhere: the offer it could have matched); with outcome=True (as it turned out) only if he
    re-signed with the same team (Adam, Nov 25). None where it is
    not known (no salaries on file, or the season after the contract showing him on the team with no salary): there
    the ten-season rule stays."""
    if not AVAILABLE:
        return None
    br = _pid(asset_id)
    if not br:                         # wherever it is on file, any era (the control rows carry their own status)
        return None
    t = _team(team, _y(day)) if team else None
    rows = [r for r in _data()['control'].get(br, []) if r['date'] <= day and (t is None or r['team'] == t)]
    if not rows:
        return None
    r = rows[-1]
    left, _ = _control_on(br, r['team'], day)
    if left is None:
        return None
    if left == 0 and r.get('two_way_from') and r['date'] <= day:
        left = 1 if _y(day) == int(r['season'][:4]) + 1 else 0
    # restricted free agency kept him: his next contract with the same team, signed by the next season's start
    allr = _data()['control'].get(br, [])
    while r.get('rights_after') and r.get('through'):
        nxt_y = int(r['through'][:4]) + 1
        n = next((x for x in sorted((x for v in ([allr] if outcome else _data()['control_all'].get(br, [])) for x in v),
                                    key=lambda x: x['date'])
                  if (not outcome or x['team'] == r['team']) and x['date'] > r['date']
                  and x['date'] <= f'{nxt_y}-10-31' and x['season'] == f'{nxt_y}-{str(nxt_y + 1)[2:]}'), None)
        if not n or n['status'] != 'available':
            break
        left += n['seasons_under_contract']
        r = n
    return left


if __name__ == '__main__':
    print(json.dumps({'data': DATA, 'available': AVAILABLE, 'enabled': ENABLED, **{k: os.path.exists(os.path.join(DATA, f)) for k, f in FILES.items()}}, indent=1))
