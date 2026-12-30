"""build_tab.py — Module 5: one small file per player for the Contract tab, plus the league-wide pieces it needs.

    python3 build_tab.py   -> public/contracts/p/<nba_id>.json  (every player with a salary on file)
                              public/contracts/meta.json         (season, cap lines, sources and dates, credits)
                              public/contracts/thresholds.json   (every season's thresholds with their sources)

Built only from verified data (data/*.json), the CBA rules (cba_rules.py, each with its section and page) and the rules
engine (cba_engine.py). Nothing is estimated: a number not on file is null and the tab says "not available".
The tab fetches a player's file when it is opened, so the card stays as light as it is.
"""

import datetime as dt
import gzip
import json
import os
import re
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cba_engine import Engine  # noqa: E402
from cba_rules import RULES  # noqa: E402
import deals  # noqa: E402
import extension_starts  # noqa: E402

REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(REPO, 'public', 'contracts')
D = lambda f: json.load(open(os.path.join(HERE, 'data', f)))
E = Engine()
TH = E.T
SEASON = '2026-27'
import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM = gm_path.out()
nxt = lambda s, k=1: f'{int(s[:4]) + k}-{str(int(s[:4]) + k + 1)[2:]}'
TAGS = {'cba': 'set by the CBA', 'rule_confirmed': 'one source, equal to a CBA amount', 'two_source': 'two independent sources agree',
        'rule_supported': 'no two sources agree; the CBA rules support this figure', 'hand_checked': 'checked by hand',
        'auto_switched': 'ESPN predates his move; Basketball-Reference fits it', 'reported': 'one source',
        'disputed': 'the sources disagree', 'not_available': 'not available'}


def cite(rules):
    return [{'rule': r, 'cba': RULES[r]['cba'], 'section': RULES[r]['section'], 'page': RULES[r]['page'], 'plain': RULES[r]['plain']}
            for r in rules if r in RULES]


def cap(s):
    return (TH.get(s, {}).get('salary_cap') or {}).get('value')


def share(v, s):
    c = cap(s)
    return round(v / c, 4) if (v is not None and c) else None


def cap_view(season):
    """A season's cap: set (CBA or NBA release), or a reported league projection labelled projected, with the 10%-a-year
    ceiling (cap_growth_limit) from the last cap set as the top of the range; None when neither exists."""
    if cap(season):
        return {'status': 'set', 'cap': cap(season)}
    p = PROJ.get(season)
    if not p:
        return None
    last = max(s for s in TH if cap(s))
    k = int(season[:4]) - int(last[:4])
    return {'status': 'projected', 'cap': p['salary_cap'], 'reported': p['reported'], 'source': p['source'], 'basis': p['basis'],
            'ceiling': int(round(cap(last) * 1.1 ** k)), 'floor': cap(last), 'from': last, 'rules': cite(['cap_growth_limit'])}


def money(v):
    return f'${v:,.0f}'


# ------------------------------------------------------------------ inputs
CUR = D('contracts_current.json')
PROJ = D('cap_projections.json')['seasons']
REPORTED = D('signings_reported.json')['signings']
CAL27 = D('calendar_2026_27.json')
ASSETS = json.load(open(os.path.join(GM, 'ledger_assets.json')))
FIRST_PICK = {a['became']: (a['year'], a['overall']) for a in ASSETS.values()
              if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became')}
AS_OF = CUR['as_of']
EXTENSIONS = extension_starts.terms(CUR.get('reported_terms'))      # when each extension since 2019 starts (B499, B502)
for _c in CUR['contracts']:
    if deals.is_extension(_c, EXTENSIONS.get(_c.get('br_id'), {})):
        _c['type'] = 'extension'
CAL = CUR.get('calendar') or {}
TEAMS27 = D('team_payroll_2026_27.json')['teams']
try:
    INCOMPLETE = D('incomplete.json')['teams']
except FileNotFoundError:            # before complete.py's first run
    INCOMPLETE = {}
STATUS = D('reported_status_2026_27.json')
HIST = D('salaries_history.json')['rows']
TEAM_AT = D('team_names_by_season.json')['teams']
LATEST_NAME = {}
for k, v in sorted(TEAM_AT.items()):
    LATEST_NAME[k.split('|')[1]] = v['name']
SAV = {p['id']: p for p in json.load(open(os.path.join(REPO, 'public', 'savant-current.json')))['data'][SEASON]['players']} \
    if os.path.exists(os.path.join(REPO, 'public', 'savant-current.json')) else {}


def awards():
    """The honours an extension's higher maximum rests on: the Mac's file, else the copy built into the NBA Savant page, so a
    cloud run (follow_trades.py) says the same. Neither: stop, since the tab would quietly drop players' higher maximums."""
    f = os.path.expanduser('~/Basketball-Savant/out/awards.json')
    if os.path.exists(f):
        return json.load(open(f)).get('players', {})
    page = open(os.path.join(REPO, 'public', 'basketball-savant.html'), encoding='utf8').read()
    m = re.search(r'\bconst AWARDS = (?=\{)', page)
    got = json.JSONDecoder().raw_decode(page, m.end())[0].get('players') if m else None
    if not got:
        raise SystemExit('no awards: neither ~/Basketball-Savant/out/awards.json nor the NBA Savant page has them')
    return got


AW = awards()
LEDGER = defaultdict(list)
for e in json.load(open(os.path.join(GM, 'ledger_events.json'))):
    if e['asset'].startswith('player:'):
        LEDGER[e['asset'][7:]].append(e)
SEASONS_PLAYED = Counter()
PLAYED = defaultdict(list)          # br_id -> [(season, team code)] from Basketball-Reference season totals
for y in range(1980, 2027):
    p = os.path.join(GM, 'facts', f'totals_{y}.json.gz')
    if os.path.exists(p):
        rows = json.load(gzip.open(p))
        for b in {r[0] for r in rows}:
            SEASONS_PLAYED[b] += 1
        for r in rows:
            if r[1] not in ('TOT', '2TM', '3TM', '4TM', '5TM'):
                PLAYED[r[0]].append((f'{y - 1}-{str(y)[2:]}', r[1]))


_G = json.load(open(os.path.join(GM, 'games.json')))
SEASON_DAYS = {s: (min(d for ds in t.values() for d in ds), max(d for ds in t.values() for d in ds))
               for s, t in _G.items() if any(t.values())}       # first and last regular-season game, league-wide
del _G
JOIN = ('sign', 're-sign', 'trade', 'claim')
LEAVE = ('waive', 'release', 'lapsed (inferred)', 'retired')


def _tm(code):
    return {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}.get(code, code)


def stints(br_id):
    """His time under contract with each team from GM Savant's ledger: [(team, from, to, contract, how it ended)]. A signing or
    claim starts one; a waiver, release, retirement or lapse ends it (pay after it is dead money); a trade moves it
    to the new team, but only if he was under contract: a trade of draft rights is not a roster spot (Vit Krejci,
    traded to OKC as a draft pick in Nov 2020, signed Sept 2021)."""
    out, cur = [], None
    for e in sorted((e for e in LEDGER.get(br_id, []) if e['kind'] in JOIN + LEAVE), key=lambda e: e['date']):
        if e['kind'] == 'trade' and not cur:
            continue
        if cur:
            out.append((cur[0], cur[1], e['date'], cur[2], e['kind']))
            new = (_tm(e['to']), e['date'], cur[2]) if e['kind'] == 'trade' else None
            cur = new
        if e['kind'] in ('sign', 're-sign', 'claim') and e['to'] not in ('POOL', 'DRAFT'):
            cur = (_tm(e['to']), e['date'], e.get('contract') or 'contract')
    if cur:
        out.append((cur[0], cur[1], '9999-12-31', cur[2], None))
    return out


_YOS = {}
HIST_BY = defaultdict(list)
for _r in HIST:
    HIST_BY[_r['br_id']].append(_r)


def yos_seasons(br_id):
    """Years of Service (Art. I s.1(iiii), p.37: one year for each season he is on an Active or Inactive List for a
    day or more of the regular season), as far as the data shows it, season by season before 2026-27:
      - he played in a regular-season game (Basketball-Reference season totals); or
      - a salary for that season and team is on file that is neither dead money nor two-way pay, and GM Savant's
        ledger does not show him off that team for the whole regular season (signed after its last game, or let go
        before its first: a camp cut, a buyout, a retirement).
    A two-way contract counts only through games: a two-way player is on the Active or Inactive List only while he
    provides services to the NBA team, and on the Two-Way List at all other times (Art. XXIX s.3(a), p.454).
    -> {season: reason}"""
    if br_id in _YOS:
        return _YOS[br_id]
    out = {s: 'played' for s, _ in PLAYED.get(br_id, []) if s < SEASON}
    st = stints(br_id)
    for r in HIST_BY.get(br_id, []):
        s, t = r['season'], r['team']
        if s >= SEASON or s in out or not r['cap_hit'] or s not in SEASON_DAYS:
            continue
        det = r.get('detail') or {}
        d0, d1 = SEASON_DAYS[s]
        if det.get('dead_money'):
            # pay after he was let go never counts; but let go after opening night, he was on the roster before it
            # (Ricky Rubio 2023-24: on CLE's roster until he retired Jan 4, 2024)
            w = (det['dead_money'] or {}).get('waived') or ''
            if d0 <= w <= d1 and any(x[0] == t and x[1] <= d0 < x[2] and x[3] != 'two-way' for x in st):
                out[s] = f'on {t}\'s roster from opening night until {w} (then waived, released or retired), no games'
            continue
        if det.get('two_way') or det.get('br_lists_zero'):
            continue
        mine = [x for x in st if x[0] == t and x[1] <= d1]                     # his time with the team up to that season
        over = [x for x in mine if x[2] > d0]
        if over and all(x[3] == 'two-way' for x in over):
            continue                            # only a two-way contract that season: counts only through games
        if over:
            x = next(x for x in over if x[3] != 'two-way')
            out[s] = f"under contract with {t} ({x[3]}, from {x[1]}{', to ' + x[2] if x[2] < '9999' else ''}; salary on file), no games"
        elif mine and max(mine, key=lambda x: x[1])[4] != 'lapsed (inferred)':
            continue                            # his last stint there ended before opening night (a camp cut, a buyout,
            #                                     a retirement): the pay is not service
        else:
            # no dates on the ledger, or only GM Savant's inferred lapse, which it infers from his having no games
            # (Zach Collins, POR 2020-21: injured all season on his rookie deal)
            out[s] = f'under contract with {t} (salary on file; the ledger has no dates for it), no games'
    _YOS[br_id] = dict(sorted(out.items()))
    return _YOS[br_id]


def yos(br_id):
    """Years of Service before 2026-27 (yos_seasons), said on the tab to be read from games, rosters and salaries."""
    return len(yos_seasons(br_id))


def yos_played(br_id):
    """The earlier estimate: seasons with a box-score line."""
    return SEASONS_PLAYED.get(br_id, 0)


# ------------------------------------------------------------------ league ranks (2026-27)
def ranks():
    rows = []
    for c in CUR['contracts']:
        for s in c['seasons']:
            if s['season'] == SEASON and s['cap_hit'] and not s['dead_money'] and not s['two_way'] and not c.get('ended'):
                rows.append((c['nba_id'], s['cap_hit']))
    tot = defaultdict(int)
    for i, v in rows:
        tot[i] += v
    order = sorted(tot.items(), key=lambda x: -x[1])
    league = deals.ranks(order)                 # equal salaries share the best rank (B378)
    pos = defaultdict(list)
    for i, v in order:
        pos[(SAV.get(i) or {}).get('pos')].append((i, v))
    at_pos = {i: (k, len(lst), p) for p, lst in pos.items() if p for i, k in deals.ranks(lst).items()}
    return tot, league, len(order), at_pos


TOT, LEAGUE, N_LEAGUE, AT_POS = ranks()


# ------------------------------------------------------------------ sections
def carried_note(s):
    """A figure carried forward says so first, whatever else is known about it."""
    cf = s['detail'].get('carried_forward')
    return cf and f"carried forward: last listed by {cf['source']} on {cf['last_seen']}; {cf['why']}"


def year_rows(c):
    out = []
    ext_start = (c.get('contract_check') or {}).get('starts')
    had_rookie = any(e['kind'] == 'rookie_scale' for e in c.get('events') or [])
    for s in c['seasons']:
        kind = s.get('option')
        # a rookie-scale season: his contract is the rookie deal, or a record that carries the rookie deal and an
        # extension that starts later (Wembanyama 2026-27)
        rookie = c['type'] == 'rookie_scale' or (had_rookie and ext_start and s['season'] < ext_start)
        dl = None
        if kind in ('player', 'team'):
            try:
                r = E.option_deadline(s['season'], 'rookie_team_option' if (rookie and kind == 'team') else f'{kind}_option')
                dl = {'date': r.value, 'rules': cite(r.rules), **(r.detail or {})}
            except Exception:  # noqa: BLE001 - a season with no calendar yet
                dl = None
        status = None
        if kind in ('player', 'team', 'mutual'):
            passed = (dl and dl['date'] < AS_OF) or s['season'] <= SEASON
            status = 'exercised (its deadline has passed and the season is still on his contract)' if passed else 'pending'
            hc = (s.get('detail') or {}).get('hand_checked') or {}
            if hc.get('option_exercised'):              # a reported decision, with its date and reference
                status = f"exercised {hc['option_exercised']} ({hc['reference']})"
        cv = cap_view(s['season'])
        proj = None
        if cv and cv['status'] == 'projected' and s['cap_hit'] and not s['two_way']:
            proj = {'cap': cv['cap'], 'share': round(s['cap_hit'] / cv['cap'], 4), 'ceiling': cv['ceiling'],
                    'share_at_ceiling': round(s['cap_hit'] / cv['ceiling'], 4), 'reported': cv['reported'], 'source': cv['source'],
                    'basis': cv['basis'], 'rules': cv['rules']}
        out.append({'season': s['season'], 'team': s['team'], 'salary': None if s['two_way'] else s['cap_hit'], 'cash': s.get('cash'),
                    'share_projected': proj,
                    'option_status': status, 'two_way_pay': s['detail'].get('two_way_pay') if s['two_way'] else None,
                    'share_of_cap': share(s['cap_hit'], s['season']),
                    'cap': cap(s['season']), 'cap_set': bool(cap(s['season'])),
                    'option': kind, 'option_deadline': dl, 'guarantee': s.get('guarantee'),
                    'dead_money': s['dead_money'], 'two_way': s['two_way'], 'tag': s['verification'], 'marker': s.get('marker'),
                    'figure_basis': s.get('figure_basis'), 'sources': s['sources'], 'checked': s.get('as_of') or AS_OF,
                    'note': carried_note(s) or (s['detail'].get('rule_supported') or {}).get('evidence') or (s['detail'].get('hand_checked') or {}).get('fact')
                    or (s['detail']['note'] if s['detail'].get('espn_dead_money') or s['detail'].get('ruling') else None),
                    **({'last_seen': s['detail']['carried_forward']['last_seen']} if s['detail'].get('carried_forward') else {})})
    return out


def free_agent(c, br_id):
    last = c['seasons'][-1]['season']
    fa_summer = int(last[:4]) + 1
    y = yos(br_id) + (int(last[:4]) - int(SEASON[:4]) + 1)
    end = deals.rookie_end(c, AS_OF)
    r = E.free_agent_type(y, end == 'fourth', c['type'] == 'two-way', qo_made=True, option_declined=end == 'declined')
    kind = r.value if not r.detail.get('rfa_eligible') else 'restricted, if his team makes a qualifying offer (otherwise unrestricted)'
    def pending(x):
        try:
            k = 'rookie_team_option' if (c['type'] == 'rookie_scale' and x['option'] == 'team') else f"{x['option']}_option"
            return E.option_deadline(x['season'], k).value >= AS_OF
        except Exception:  # noqa: BLE001 - mutual options have no CBA deadline
            return x['season'] > nxt(SEASON)
    opt = [x for x in c['seasons'] if x.get('option') in ('player', 'team', 'mutual') and x['season'] > SEASON and pending(x)]
    early = ({'summer': int(opt[0]['season'][:4]), 'if': f"{'he declines his' if opt[0]['option'] == 'player' else 'his team declines its' if opt[0]['option'] == 'team' else 'either side declines the'} {opt[0]['season']} option"}
             if opt else None)
    return {'summer': fa_summer, 'after_season': last, 'type': kind, 'rules': cite(r.rules), 'earlier': early,
            'basis': f"years of service counted from seasons he played or was under contract on a roster (waived pay and two-way contracts without games don't count) ({y} at that summer)"}


def season_fraction(date):
    """Days left in the 2026-27 regular season on a signing date over its total days (data/calendar_2026_27.json:
    Oct 20, 2026 to Apr 11, 2027, 174 days), or None when signed before it started."""
    a, b = (dt.date.fromisoformat(x) for x in CAL27['regular_season'])
    d = dt.date.fromisoformat(date)
    if d <= a or d > b:
        return None
    return ((b - d).days + 1) / ((b - a).days + 1)


def first_season(date):
    y = int(date[:4]) if date[5:7] >= '07' else int(date[:4]) - 1
    return f'{y}-{str(y + 1)[2:]}'


def minimum_fit(figure, first, k, yos_now, one_year=False, fraction=None):
    """A minimum deal's figure against the scale (minimum_salary, Art. II s.6(a), p.57): the scale of the contract's
    first season applies to every season of it; its rows are years of service in that season (10 = 10 or more), its
    columns the contract year. A one-year minimum for 3+ years of service counts the 2-year amount (minimum_cap_hit).
    A deal signed after the season starts is prorated in its first season (minimum_prorated): `fraction` = days left
    over the regular season's days.
    -> {expected, implied (the rows the figure matches), fits} or None when the scale is not on file."""
    m = (TH.get(first) or {}).get('minimum_scale') or {}
    cy = m.get('contract_years') or {}
    if not cy:
        return None
    row = cy.get(str(min(yos_now, 10))) or []
    expected = row[k - 1] if len(row) >= k else None
    ok = {expected} - {None}
    if one_year and k == 1 and yos_now >= 3:
        ok.add((cy.get('2') or [None])[0])
    ok.discard(None)
    pr = fraction if (fraction is not None and k == 1) else 1
    ok = {int(round(x * pr)) for x in ok}
    expected = int(round(expected * pr)) if expected else expected
    implied = sorted(int(r) for r, v in cy.items() if len(v) >= k and abs(v[k - 1] * pr - figure) <= 1000)
    return {'expected': expected, 'also_accepted': sorted(ok - {expected}) or None, 'implied': implied,
            'fits': any(abs(figure - x) <= 1000 for x in ok)}


def yos_check(c, br_id):
    """Our years of service (seasons with a box-score line before 2026-27) against his 2026-27 minimum salary, on a
    minimum deal only: one Basketball-Reference's note calls a minimum, or one reported as signed with the minimum
    exception. A salary that only equals a minimum amount can be a coincidence (Sion James, Ryan Kalkbrenner: second-
    round exception deals)."""
    rep = REPORTED.get(br_id) or {}
    note_minimum = any(e['kind'] == 'minimum' for e in c.get('events') or [])
    if rep.get('minimum_deal') is False:
        return None                     # reported as not a minimum deal, whatever the note says (Dominick Barlow)
    if c['type'] != 'minimum' or not (note_minimum or rep.get('minimum_deal')) or not c.get('date_signed'):
        return None
    if rep.get('yos_check_held'):
        return {'held': rep['yos_check_held']}
    s27 = next((s for s in c['seasons'] if s['season'] == SEASON and s['cap_hit']), None)
    if not s27:
        return None
    first = first_season(c['date_signed'])
    k = int(SEASON[:4]) - int(first[:4]) + 1
    est = yos(br_id)
    f = minimum_fit(s27['cap_hit'], first, k, est, one_year=(c.get('years') == 1), fraction=season_fraction(c['date_signed']))
    if not f:
        return None
    return {'estimated': est, 'minimum_says': f['implied'], 'agrees': f['fits'], 'expected': f['expected'],
            'rules': cite(['minimum_salary', 'years_of_service', 'two_way_roster'] + (['minimum_prorated'] if season_fraction(c['date_signed']) else [])),
            'note': None if f['fits'] else 'his minimum salary implies a different count than ours: the minimum is the better guide'}


def bird(br_id, team):
    """Seasons since his last free-agent signing (trades and waiver claims don't reset it), from GM Savant's ledger."""
    ev = [e for e in LEDGER.get(br_id, []) if e['kind'] in ('sign', 'drafted', 'claim', 'trade', 're-sign')]
    start = None
    for e in ev:
        if e['kind'] in ('sign', 're-sign') and e['from'] == 'POOL':      # a free-agent signing (after a waiver too) resets it
            start = e['date']
        if e['kind'] == 'drafted' and start is None:
            start = e['date']
    if not start:
        return None
    y = int(start[:4]) if start[5:7] >= '07' else int(start[:4]) - 1
    n = int(SEASON[:4]) - y + 1
    r = E.bird_type(n)
    return {'rights': r.value, 'seasons': n, 'since': start, 'rules': cite(r.rules),
            'basis': "seasons since his last signing as a free agent, from GM Savant's transaction ledger"}


def team_line(team):
    t = TEAMS27.get(team)
    if not t:
        return None
    hc = 'first apron' if team in STATUS['hard_capped_first_apron'] else 'second apron' if team in STATUS['hard_capped_second_apron'] else None
    inc = not t.get('complete', True)
    trig = STATUS.get('hard_cap_triggers', {}).get(team)
    hcr = E.hard_cap_from(SEASON, trig['transaction']) if trig and trig.get('transaction') else None
    return {'team': team, 'team_name': LATEST_NAME.get(team), **({'incomplete': True, 'at_least': t['known_salary'], 'at_least_line': t['floor_line'],
            'missing': [{k: x.get(k) for k in ('player', 'short', 'reason', 'since')} for x in t['missing']]} if inc else {}), 'team_salary': t['team_salary'], 'line': t['line'],
            'vs': t['vs'], 'rules': cite(t['rules']),
            'hard_cap': hc and {'line': hc, 'amount': TH[SEASON]['first_apron' if hc == 'first apron' else 'second_apron']['value'],
                                'trigger': trig, 'source': STATUS['source'], 'rules': cite(hcr.rules) if hcr else []},
            'note': t.get('note')}


def apron_sentences(c, salary, line):
    if not line or not line.get('incomplete'):
        return apron_rules(c, salary, line)
    # a salary is still to come, so the team's total is at least what is on file: a sentence stands if it holds at that floor
    # and at any figure above it; the rest wait, in one line that names what they wait for
    floor, a1, a2 = line['at_least'], TH[SEASON]['first_apron']['value'], TH[SEASON]['second_apron']['value']
    out, waits = [], []
    for x in apron_rules(c, salary, {**line, 'team_salary': floor}):
        rests = x.pop('rests_on_total', None)
        if rests == 'combine' and floor <= a2:
            waits.append('whether his salary can be combined with others in a trade')
        elif rests == 'incoming' and 'no more than he earns' not in x['text']:
            waits.append('how much salary his team can take back for him')
        else:
            out.append(x)
    if salary and line['at_least_line'] == 'under the cap':
        waits.append('where his team stands against the cap')
    if salary and waits:
        out.append({'text': 'Not settled yet: ' + (', '.join(waits[:-1]) + ' and ' + waits[-1] if len(waits) > 1 else waits[0]) + '.', 'rules': [], 'pending': True})
    return out


def apron_rules(c, salary, line):
    out = []
    if not line or not salary:
        return out
    ts = line['team_salary']
    a1, a2 = TH[SEASON]['first_apron']['value'], TH[SEASON]['second_apron']['value']
    tl = TH[SEASON]['tax_level']['value']
    # combining salaries
    if ts > a2:
        out.append({'text': f"His salary can't be combined with other players' salaries in a trade: his team is over the "
                            f"second apron ({money(a2)}).", 'rules': cite(['transaction_restrictions', 'tpe_aggregated']), 'rests_on_total': 'combine'})
    else:
        ev = [e for e in c.get('events') or [] if e['kind'] == 'traded' and (e.get('date') or '') >= f'{SEASON[:4]}-07-01']
        if ev:
            dl = CAL27['trade_deadline']
            r = E.can_aggregate(ev[-1]['date'], AS_OF, dl['date'])
            lifts = r.detail['lifts']
            out.append({'text': (f"Acquired by trade on {ev[-1]['date']}: his salary can be combined with others in a trade from "
                                 f"{lifts}." if lifts > AS_OF else "His salary can be combined with others' in a trade."),
                        'rules': cite(r.rules), 'note': f"trade deadline {dl['date']}, {dl['time']} ({dl['source']})", 'rests_on_total': 'combine'})
        else:
            out.append({'text': "His salary can be combined with other players' salaries in a trade.", 'rules': cite(['tpe_aggregated']), 'rests_on_total': 'combine'})
    # what can come back
    # The first-apron test is on Team Salary AFTER the trade (tpe_250k_first_apron, tpe_expanded): the expanded exception
    # and the $250,000 cushion are usable only while the team stays at or under the first apron afterwards.
    rest = ts - salary
    r = E.max_incoming(SEASON, [salary], min(ts, a1))
    ex, st = r.detail.get('expanded'), r.detail.get('standard')
    opts = [(salary, 'the same as he earns')]
    if st and rest + st <= a1:
        opts.append((st, 'the standard exception'))
    if ex and a1 - rest > (st or 0):
        opts.append((min(ex, a1 - rest), 'the expanded exception' + (', up to the first apron' if a1 - rest < ex else '')))
    shown, how = max(opts)
    hc = line.get('hard_cap')
    if hc and rest + shown > hc['amount']:
        shown, how = hc['amount'] - rest, f"its hard cap at the {hc['line']} ({money(hc['amount'])})"
    txt = f"Traded on his own, his team can take back up to {money(shown)} in salary ({how})."
    if shown == salary and rest + salary > a1:
        txt = (f"Traded on his own, his team can take back no more than he earns ({money(salary)}): it is over the first apron "
               f"({money(a1)}).")
    out.append({'text': txt, 'rules': cite(r.rules), 'rests_on_total': 'incoming'})
    # hard cap
    hc = line.get('hard_cap')
    if hc:
        tr = hc.get('trigger') or {}
        what = {'mle_non_taxpayer': 'used the non-taxpayer mid-level exception', 'mle_taxpayer': 'used the taxpayer mid-level exception',
                'expanded_tpe': 'used the expanded traded player exception', 'standard_tpe_late': "used a trade exception from last season",
                'receive_sign_and_trade': 'acquired a player in a sign-and-trade', 'bae': 'used the bi-annual exception',
                'aggregate_salaries': 'combined salaries in a trade', 'send_cash': 'sent out cash in a trade'}.get(tr.get('transaction'), 'made a hard-capping move')
        who = f" ({', '.join(tr['players'])})" if tr.get('players') else ''
        out.append({'text': f"His team is hard-capped at the {hc['line']} ({money(hc['amount'])}) for the season: it {what}{who}.",
                    'rules': hc['rules'], 'source': hc['source']})
    elif ts > tl:
        out.append({'text': f"His team is over the tax line ({money(tl)}).", 'rules': cite(['cap_tax_levels'])})
    # trade restriction now
    how = {'veteran': 'free_agent', 'minimum': 'free_agent', 'not stated': 'free_agent', 'rest_of_season': 'free_agent',
           'rookie_scale': 'draft_rookie', 'two-way': 'two_way', 'two-way converted to standard': 'two_way'}.get(c['type'])
    # (after an extension the six-month wait applies only to one longer or richer than an extend-and-trade allows, which
    # is not on file, so no wait is stated; an unstarted rookie-scale extension gets the poison-pill sentence below)
    if how and c.get('date_signed') and c['date_signed'] >= f'{SEASON[:4]}-06-01':
        r = E.trade_restriction(c['date_signed'], how)
        if r.value > AS_OF:
            out.append({'text': f"He can't be traded until {r.value} (signed {c['date_signed']}).", 'rules': cite(r.rules),
                        'note': 'the later January 15 date for a re-signing over the cap with a raise of more than 20% is not checked (prior salary terms not on file)' if how == 'free_agent' else None})
    ext = c.get('contract_check') or {}
    if ext.get('starts') and ext['starts'] > SEASON and any(e['kind'] == 'rookie_scale' for e in c.get('events') or []):
        later = [x['cap_hit'] for x in c['seasons'] if x['season'] >= ext['starts'] and x['cap_hit']]
        if later:
            r = E.poison_pill(salary, later)
            out.append({'text': f"His rookie-scale extension starts in {ext['starts']}. Until then a team trading for him counts "
                                f"{money(r.value['incoming_for_receiver'])} (the average of this season and the extension years); "
                                f"his team sends out {money(r.value['outgoing_for_sender'])}.", 'rules': cite(r.rules)})
    return out


def honors(nba_id):
    a = AW.get(str(nba_id)) or {}
    out = {}
    for s, labels in a.items():
        h = set()
        if any(x.startswith('allnba') for x in labels):
            h.add('all_nba')
        if 'dpoy' in labels:
            h.add('dpoy')
        if 'mvp' in labels:
            h.add('mvp')
        out[s] = h
    return out


def first_year(v, last):
    """The first-year limit of a veteran extension, in words and in its parts: the new season's cap is not set yet, so the
    percentage part is shown on the reported projection where there is one, else left as a percentage."""
    if not v.get('limit_140') or not v.get('tier'):
        return None
    ns, pr = v['new_season'], PROJ.get(v['new_season'])
    out = {'season': ns, 'final_season': last['season'], 'final_salary': last['cap_hit'], 'option': last.get('option'), 'limit_140': v['limit_140'],
           'tier': v['tier'], 'yos_then': v['yos_then'], 'max_105': v['max_105']}
    if pr:
        out['projected'] = {'cap': pr['salary_cap'], 'tier_amount': int(round(pr['salary_cap'] * int(v['tier'][:-1]) / 100)), 'reported': pr['reported'], 'source': pr['source']}
    cap_txt = f"{v['tier']} of the {ns} cap ({'projected $%s, so $%s' % (format(pr['salary_cap'], ','), format(out['projected']['tier_amount'], ',')) if pr else 'not set yet'})"
    out['text'] = (f"Its first season ({ns}) could pay up to 140% of his {last['season']} salary (${v['limit_140']:,}), but no more than his maximum then: {cap_txt}, "
                   f"or 105% of his {last['season']} salary (${v['max_105']:,}) if that is higher")
    if last.get('option') in ('player', 'team'):
        out['text'] += f". His {last['season']} season is a {last['option']} option: declined, the new term starts a season earlier"
    return out


def extension_signed(events, ext):
    """The date the extension Hoops Rumors' tracker lists (ext: its years, first season and link) was signed. A note is
    that extension only if it is dated in the tracker's own year (its link names it: July 1 to June 30) and, where the note
    gives a length, that is the tracker's. Basketball-Reference's notes also keep the contract he is playing on, which can
    be an earlier extension (Shai Gilgeous-Alexander: Aug 6, 2021) and can call an extension a contract (Herbert Jones,
    July 14, 2025, three years). None when no note is that extension."""
    m = re.search(r'(\d{4})-\d{2}-nba-contract-extension-tracker', ext.get('url') or '')
    if not m:
        return None
    y = int(m.group(1))
    for e in events or []:
        d = e.get('date') or ''
        if not f'{y}-07-01' <= d <= f'{y + 1}-06-30' or (e.get('years') and ext.get('years') and e['years'] != ext['years']):
            continue
        if e['kind'] == 'extension' or (e['kind'] == 'contract' and e.get('years') and e['years'] == ext.get('years')):
            return d
    return None


def extension(c, br_id, nba_id, salary):
    last_contract_season = c['seasons'][-1]['season']
    out = {'rules': []}
    ext = c.get('contract_check') or {}
    signed = extension_signed(c.get('events'), ext)
    if ext.get('starts') and ext['starts'] > SEASON:
        return {'status': 'already extended', 'reason': f"signed {signed or 'an extension (its date is not on file)'}{', ' + str(ext['years']) + ' seasons' if ext.get('years') else ''}, starting {ext['starts']}",
                'source': ext.get('url'), 'rules': cite(['extension_length'])}
    if c['type'] == 'rookie_scale':
        drafted = next((e for e in LEDGER.get(br_id, []) if e['kind'] == 'drafted'), None)
        if not drafted:
            return {'status': 'not available', 'reason': 'draft year not on file'}
        fourth = f"{int(drafted['date'][:4]) + 3}-{str(int(drafted['date'][:4]) + 4)[2:]}"
        # the first day of the regular season from the sourced calendar (Oct 20, 2026): ESPN's season-type dates start
        # a day before the first game, which would close the window a day early
        start = (CAL27.get('regular_season') or CAL.get('regular_season') or [None])[0] if fourth == SEASON else None
        if fourth == SEASON and start:
            w = E.rookie_extension_window(start).value
            closed = w['closes'][:10] < AS_OF
            out.update({'status': 'not eligible' if closed else 'eligible now', 'window': w,
                        'reason': f"his rookie-scale extension window closed {w['closes'][:10]}" if closed else 'rookie-scale extension window open'})
        elif fourth > SEASON:
            out.update({'status': f'eligible from {int(fourth[:4])}-07-06', 'reason': f'a rookie-scale extension can be signed the summer before his fourth season ({fourth})',
                        'window': {'opens': f'{int(fourth[:4])}-07-06T12:00', 'closes': f'the day before the {fourth} season starts (date not set yet)'}})
        else:
            out.update({'status': 'not eligible', 'reason': 'past his rookie-scale window'})
        if deals.rookie_end(c, AS_OF) == 'declined':     # B380: Art. VII s.7(b)(1), p.278, needs the second option exercised
            return {'status': 'not eligible', 'reason': f"his team did not pick up its option for {nxt(last_contract_season)}, and a rookie-scale deal can be extended only when both options are picked up",
                    'rules': cite(['rookie_extension'])}
        out['rules'] = cite(['rookie_extension', 'extension_length'])
        out['max_seasons_from_signing'] = 6
    else:
        if not c.get('date_signed') or not c.get('years'):
            return {'status': 'not available', 'reason': 'signing date or length not on file'}
        last = c['seasons'][-1]
        new_season = nxt(last_contract_season)
        # signed on a contract still running (its first season starts after the season it was signed in): an extension
        first = f"{int(last_contract_season[:4]) - c['years'] + 1}"
        sd = c['date_signed']
        sy = int(sd[:4]) if sd[5:7] >= '07' else int(sd[:4]) - 1
        op = (SEASON_DAYS.get(f'{sy}-{str(sy + 1)[2:]}') or ['9999'])[0]
        deemed = f'{sd[:4]}-10-01' if int(first) > sy and f'{sd[:4]}-10-02' <= sd < op else None
        yos_then = yos(br_id) + (int(new_season[:4]) - int(SEASON[:4])) if yos(br_id) is not None else None
        r = E.veteran_extension(sd, c['years'], last['cap_hit'] if not last['dead_money'] else None, new_season, None, yos_then, last_contract_season, AS_OF, deemed)
        v = r.value
        if v.get('eligible') is False:
            out.update({'status': 'not eligible', 'reason': v['reason']})
        else:
            opens = v['eligible_from']
            now = opens <= AS_OF
            off = v.get('offseason_only_now')
            out.update({'status': ('eligible now' if not off else 'eligible, in the off-season only') if now else f'eligible from {opens}',
                        'window': {'opens': opens, 'closes': v.get('closes'),
                                   'offseason_only_before': v.get('offseason_only_before') if off else None},
                        'max_seasons_from_signing': v['max_seasons_from_signing'],
                        'first_year_max': v['first_year_max'], 'first_year': first_year(v, last), 'signed_deemed': deemed, 'reason': None,
                        'note': (r.detail or {}).get('note')})
        out['rules'] = cite(r.rules)
    hm = E.meets_higher_max(honors(nba_id), nxt(SEASON, -1))
    out['higher_max'] = {'meets': hm.value, 'through': nxt(SEASON, -1), 'rules': cite(hm.rules),
                         'basis': 'All-NBA, Defensive Player of the Year and MVP awards from the card'}
    return out


def rookie_deal(br_id, hist):
    """A first-round pick's rookie deal from his salaries (Adam, Nov 25 2026): his first seasons up to the CBA's term for
    his draft year (rookie_term_1995: 3; rookie_term_1999: 3 plus a team option; rookie_term_2005: 2 plus two team options),
    each salary fitting that scale (80-120% of the amount for his pick, or the minimum it is raised to from 2017-18).
    -> {start, seasons, total, term, rule, team} | {'not_available': why} | None (not a first-round pick from 1995)."""
    if br_id not in FIRST_PICK:
        return None
    dy, pick = FIRST_PICK[br_id]
    if dy < 1995:
        return None
    term, rule = (3, 'rookie_term_1995') if dy <= 1997 else (4, 'rookie_term_1999') if dy <= 2004 else (4, 'rookie_term_2005')
    by = {}
    for r in hist:
        by.setdefault(r['season'], []).append(r)
    if not by:
        return None
    first = min(by)
    tab = ((TH.get(first, {}).get('rookie_scale') or {}).get('picks') or {}).get(str(pick))
    if not tab:
        return {'not_available': f'no rookie scale on file for {first}'}
    amounts = tab[:3] + ([int(round(tab[2] * (1 + tab[3] / 100)))] if len(tab) > 3 and tab[3] else [])
    seasons, s = [], first
    for k in range(term):
        rows = by.get(s)
        if not rows or k >= len(amounts):
            break
        v = sum(r['cap_hit'] for r in rows)
        mins = set(((TH.get(s, {}).get('minimum_scale') or {}).get('yos') or {}).values())
        if not (0.8 * amounts[k] - 1000 <= v <= 1.2 * amounts[k] + 1000 or (s >= '2017-18' and v in mins)):
            break
        seasons.append((s, v, rows[-1]['team']))
        s = f'{int(s[:4]) + 1}-{str(int(s[:4]) + 2)[2:]}'
    if not seasons:
        return {'not_available': f"his {first} salary does not fit the rookie scale for pick {pick} of {dy}"}
    return {'start': first, 'seasons': seasons, 'total': sum(v for _, v, _ in seasons), 'term': term, 'rule': rule,
            'team': seasons[0][2], 'draft': dy, 'pick': pick}


def two_way_full(season):
    """A full season's two-way pay: 50% of the 0-years minimum (Art. II s.11(a)(ii), p.74)."""
    v = (((TH.get(season) or {}).get('minimum_scale') or {}).get('yos') or {}).get('0')
    return int(round(v * 0.5)) if v else 10 ** 9


def contracts_list(nba_id, br_id, cur):
    """Every contract: the current ones from Module 2 (with Basketball-Reference's length and total), earlier ones from
    GM Savant's ledger signings, each with the seasons on file after it and their total. A first-round pick's rookie deal
    is split from what follows it by the CBA's rookie-scale term (rookie_deal), since the ledger has no extensions."""
    out, said = [], EXTENSIONS.get(br_id, {})
    cur = [c for c in cur if c['type'] != 'dead money']
    earlier = [(r['season'], r['cap_hit']) for r in HIST if r['br_id'] == br_id and r['cap_hit'] and not r.get('dead_money')]
    for c in cur:
        ev = next((e for e in c.get('events') or [] if e['kind'] in ('contract', 'extension', 'minimum', 'rest_of_season')), None)
        s0 = first_season(c['date_signed']) if c.get('date_signed') else c['seasons'][0]['season'] if c['seasons'] else None
        by = deals.signing_team(c, LEDGER.get(br_id, []), stints(br_id), PLAYED.get(br_id, []))      # who signed him (B377)
        name = lambda t: t and ((TEAM_AT.get(f'{s0}|{t}') or {}).get('name') or LATEST_NAME.get(t)) or 'not on file'
        for x in deals.extensions_of(c, said, earlier):                  # an extension starts when it starts, not when he signed it (B502)
            t = (said.get(x['signed_in']) or (None,) * 3)[2] or by
            out.append({'start': x['start'], 'team': t, 'team_name': name(t), 'signed': x['signed'], 'signed_in': x['signed_in'], 'type': 'extension',
                        'years': x['years'], 'total': x['total'], 'total_basis': 'as reported' if x['reported'] else 'its seasons on file, added up', 'current': True})
        if c['type'] == 'extension':
            continue
        out.append({'start': s0, 'team': by, 'team_name': by and ((TEAM_AT.get(f'{s0}|{by}') or {}).get('name') or LATEST_NAME.get(by)) or 'not on file', 'signed': c.get('date_signed') or (c.get('signed_on') or {}).get('date'),
                    'type': ((c.get('signed_on') or {}).get('contract') or c['type']).replace('-', ' ') if c['type'] == 'not stated' else c['type'],
                    'years': c.get('years'), 'total': (ev or {}).get('total_reported') or c.get('total_value_reported'),
                    'total_basis': 'as reported (Basketball-Reference notes)', 'current': True})
    hist = sorted({(r['season'], r['team']): r for r in HIST if r['br_id'] == br_id and r['cap_hit'] and not r.get('dead_money')}.values(),
                  key=lambda r: r['season'])
    # a season already under his current extension is that extension's, not an earlier deal's (B376: Alperen Sengun 2025-26)
    under = min((x['start'] for c in cur for x in deals.extensions_of(c, said)), default='9999')
    # and the seasons before an extension starts are the deal's before it, this season's included (B502)
    hist = [r for r in hist if r['season'] < under] + [
        {'season': x['season'], 'team': c['team'], 'cap_hit': x['cap_hit']} for c in cur if c['type'] == 'extension'
        for x in c['seasons'] if x['season'] < under and x['cap_hit'] and not x['dead_money']]
    rk = rookie_deal(br_id, hist)
    rk_seasons = {x[0] for x in rk['seasons']} if rk and 'seasons' in rk else set()
    current_rookie = any(c['type'] == 'rookie_scale' for c in cur)
    signs = [e for e in LEDGER.get(br_id, []) if e['kind'] in ('sign', 're-sign') and e['date'] < '2026-07-01']
    placed_rookie = False
    called = lambda x: {**x, 'team_name': (TEAM_AT.get(f"{x['start']}|{x['team']}") or {}).get('name') or LATEST_NAME.get(x['team'])}
    split = lambda row, rows: [called(x) for x in deals.cut_at_extensions(row, [(r['season'], r['cap_hit']) for r in rows], said)]
    code = lambda t: t.replace('BRK', 'BKN').replace('CHO', 'CHA').replace('PHO', 'PHX')
    for k, e in enumerate(signs):
        y = int(e['date'][:4]) if e['date'][5:7] >= '07' else int(e['date'][:4]) - 1
        s0 = f'{y}-{str(y + 1)[2:]}'
        nxt_sign = signs[k + 1]['date'] if k + 1 < len(signs) else '9999'
        to = code(e['to'])
        if any(c.get('date_signed') and (c['team'] == to and abs((dt.date.fromisoformat(c['date_signed']) - dt.date.fromisoformat(e['date'])).days) <= 30
                                         or c['date_signed'] == e['date']) for c in cur):
            continue                                  # the same signing as a current contract (Paul George: signed with PHI
            #                                           July 6, 2024, now with BOS by trade)
        # a trade moves the contract, so its seasons follow him to the next team, until he signs again (B506)
        seasons = [{'season': s, 'cap_hit': v} for s, v in deals.follow(hist, LEDGER.get(br_id, []), to, s0, nxt_sign, code)]
        if (e.get('contract') or '') == 'two-way':
            # a two-way record holds only two-way pay: a standard salary that season is the deal he converted to
            # (Dominick Barlow 2025-26: $3,415,000 is year 1 of his Feb 5, 2026 contract)
            seasons = [r for r in seasons if r['cap_hit'] <= two_way_full(r['season']) + 1000]
        base = {'start': s0, 'team': to, 'team_name': (TEAM_AT.get(f'{s0}|{to}') or {}).get('name'), 'source': e.get('source'), 'current': False}
        if rk_seasons and seasons and seasons[0]['season'] in rk_seasons and s0 != rk['start']:
            # signed while his rookie deal ran (Joel Embiid, Oct 10, 2017): an extension, from the season after it
            rest = [r for r in seasons if r['season'] > max(rk_seasons)]
            if rest:
                out += split({**base, 'start': rest[0]['season'], 'signed': e['date'], 'type': 'extension', 'years': len(rest),
                              'total': sum(r['cap_hit'] for r in rest),
                              'total_basis': 'the seasons after his rookie deal until his next signing on the ledger', 'rules': cite([rk['rule']])}, rest)
            continue
        if rk_seasons and seasons and seasons[0]['season'] in rk_seasons:
            # the ledger's record of his rookie deal: split it at the CBA's term; the rest of its seasons are the extension
            rest = [r for r in seasons if r['season'] not in rk_seasons and r['season'] > max(rk_seasons)]
            out.append({**base, 'signed': e['date'], 'type': 'rookie_scale', 'years': len(rk['seasons']), 'total': rk['total'],
                        'total_basis': f"his first {len(rk['seasons'])} seasons, the rookie scale's term for a {rk['draft']} pick fitting its amounts", 'rules': cite([rk['rule']])})
            if rest:
                out += split({**base, 'start': rest[0]['season'], 'signed': None, 'type': 'extension', 'years': len(rest), 'total': sum(r['cap_hit'] for r in rest),
                              'total_basis': 'the seasons after his rookie deal on the same contract record (extension dates are not on file)', 'rules': cite([rk['rule']])}, rest)
            placed_rookie = True
            continue
        out += split({**base, 'signed': e['date'], 'type': e.get('contract') or e['kind'], 'years': len(seasons) or None,
                      'total': sum(r['cap_hit'] for r in seasons) or None,
                      'total_basis': 'sum of the seasons on file after this signing, until his next signing on the ledger'}, seasons)
    if rk and not placed_rookie and not current_rookie:
        if 'seasons' in rk:                           # the ledger has no record of his rookie signing (most players before 2015)
            out.append({'start': rk['start'], 'team': rk['team'], 'team_name': (TEAM_AT.get(f"{rk['start']}|{rk['team']}") or {}).get('name'), 'signed': None,
                        'type': 'rookie_scale', 'years': len(rk['seasons']), 'total': rk['total'], 'current': False,
                        'total_basis': f"his first {len(rk['seasons'])} seasons, the rookie scale's term for a {rk['draft']} pick fitting its amounts (signing date not on file)",
                        'rules': cite([rk['rule']])})
        else:
            out.append({'start': None, 'team': None, 'team_name': None, 'signed': None, 'type': 'rookie_scale', 'years': None, 'total': None,
                        'current': False, 'total_basis': f"not available: {rk['not_available']}"})
    # an extension the ledger's signings don't reach (Stephen Curry: no signing on the ledger since his draft)
    for when, (s0, n, by) in sorted(said.items()):
        if any(x['type'] == 'extension' and x.get('start') == s0 for x in out):
            continue
        ends = min((e['date'] for e in signs if e['date'] >= f'{int(when[:4]) + 1}-07-01'), default='9999')
        paid = [{'season': s, 'cap_hit': v} for s, v in deals.follow(hist, LEDGER.get(br_id, []), by, when, ends, code) if s0 <= s][:n]
        if paid:
            out += split({'start': s0, 'team': by, 'current': False, 'signed': None, 'type': 'extension', 'years': len(paid), 'total': sum(r['cap_hit'] for r in paid)}, paid)
        else:                                         # Damian Lillard's of 2022, Lonzo Ball's of 2025: waived before or during its first season
            out.append(called({'start': s0, 'team': by, 'current': False, 'signed': None, 'signed_in': when, 'type': 'extension', 'years': None, 'total': None,
                               'total_basis': f"signed for {n} season{'s' if n > 1 else ''}; no season of it is on file as a salary, only as waived pay or not at all"}))
    return sorted(out, key=lambda x: (x.get('start') or '', x['signed'] or ''), reverse=True)


def history(br_id):
    rows = sorted([r for r in HIST if r['br_id'] == br_id], key=lambda r: (r['season'], r['team']))
    return [{'season': r['season'], 'team': r['team'], 'team_code': r.get('team_code'), 'team_name': r.get('team_name'),
             'salary': r['cap_hit'], 'cash': r.get('cash'), 'share_of_cap': share(r['cap_hit'], r['season']),
             'tag': r['verification'], 'marker': r.get('marker'), 'figure_basis': r.get('figure_basis'), 'reason': r.get('reason'),
             'dead_money': bool(r.get('dead_money')), 'partial': (r.get('partial') or {}).get('fact'), 'amnesty': bool(r.get('amnesty')),
             'excluded': bool(r.get('excluded')), 'partial_list': r.get('partial_list'), 'sources': r['sources']} for r in rows]


def player(nba_id, br_id, name, cur):
    live = [c for c in cur if not c.get('ended') and not c.get('left') and not all(s['dead_money'] for s in c['seasons'])]
    dead = [c for c in cur if all(s['dead_money'] for s in c['seasons'])]
    main = max(live, key=lambda c: sum(s['cap_hit'] or 0 for s in c['seasons'] if s['season'] == SEASON), default=None)
    h = history(br_id) if br_id else []
    first = next((r['season'] for r in h if r['salary'] and r['tag'] not in ('not_available',)), None)
    doc = {'id': nba_id, 'br_id': br_id, 'name': name, 'season': SEASON, 'as_of': AS_OF, 'current': None,
           'years': [], 'team_line': None, 'apron': [], 'extension': None, 'free_agency': None,
           'dead_money_elsewhere': [{'team': c['team'], 'team_name': LATEST_NAME.get(c['team']), 'years': year_rows(c),
                                    **({'why': c['seasons'][0]['detail']['note']} if c['seasons'][0]['detail'].get('ruling') else {})} for c in dead],
           'contracts': contracts_list(nba_id, br_id, cur), 'history': h, 'first_verified_season': first,
           'played': PLAYED.get(br_id, []),
           'dead_money_pending': [{'team': t, 'team_name': LATEST_NAME.get(t), 'short': e['short'], 'reason': e['reason'], 'since': e['since']}
                                  for t, v in INCOMPLETE.items() for e in v if e['kind'] == 'left' and e.get('nba_id') == nba_id],
           'yos_basis': "years of service counted from seasons he played or was under contract on a roster (waived pay and two-way contracts without games don't count), before 2026-27 (Art. I s.1(iiii), p.37; Art. XXIX s.3(a), p.454)"}
    if main:
        s27 = next((s for s in main['seasons'] if s['season'] == SEASON), None)
        sal = TOT.get(nba_id) or (s27 or {}).get('cap_hit')
        rem = [s for s in main['seasons'] if s['season'] >= SEASON and (s['cap_hit'] or s['two_way'])]
        # no figure for any season left: how much is left, and for how long, is not available (never $0)
        known = any(s['cap_hit'] or s['two_way'] for s in main['seasons'] if s['season'] >= SEASON)
        pos = AT_POS.get(nba_id)
        doc['current'] = {'team': main['team'], 'team_name': LATEST_NAME.get(main['team']), 'type': main['type'],
                          'salary': None if main['type'] == 'two-way' else sal, 'share_of_cap': None if main['type'] == 'two-way' else share(sal, SEASON), 'cap': cap(SEASON),
                          'two_way_pay': (s27 or {}).get('detail', {}).get('two_way_pay') if main['type'] == 'two-way' else None,
                          'rank_league': [LEAGUE.get(nba_id), N_LEAGUE] if LEAGUE.get(nba_id) else None,
                          'rank_position': list(pos) if pos else None,
                          'years_left': len(rem) if known else None, 'dollars_left': None if main['type'] == 'two-way' or not known else sum(s['cap_hit'] or 0 for s in rem),
                          'years_left_basis': 'seasons from this one on, options included', 'signed': main.get('date_signed'),
                          'free_agent': free_agent(main, br_id), 'two_way': main['type'] == 'two-way',
                          'yos_check': yos_check(main, br_id)}
        doc['years'] = year_rows(main)
        doc['team_line'] = team_line(main['team'])
        doc['apron'] = [{k: v for k, v in x.items() if k != 'rests_on_total'} for x in apron_sentences(main, sal, doc['team_line'])] if main['type'] not in ('two-way', '10-day') else [] if main['type'] == '10-day' else [
            {'text': 'A two-way contract does not count in Team Salary and is not part of trade salary matching.',
             'rules': cite(['two_way_excluded'])}]
        doc['extension'] = None if main['type'] == '10-day' else extension(main, br_id, nba_id, sal) if main['type'] not in ('two-way',) else {
            'status': 'not eligible', 'reason': 'a two-way contract cannot be extended'}
        rl = main.get('ruling')
        if rl:                                        # B243: a league ruling's own terms, over what the CBA alone would allow
            doc['ruling'] = {k: rl[k] for k in ('ruled', 'short', 'url', 'sources')}
            if rl.get('no_trade'):
                doc['apron'] = [{'text': "He can't be traded, by the NBA's ruling on his contract.", 'rules': [], 'source': rl['url']}] + \
                    [x for x in doc['apron'] if x['text'].startswith('His team is')]
            if rl.get('no_return'):
                doc['extension'] = {'status': 'not eligible', 'reason': "his team can't bring him back, by the NBA's ruling on his contract", 'rules': []}
        if main['seasons'][-1]['season'] == SEASON:
            # the ledger's last signing can be older than this deal (Porter signed with ORL two days after it ends): no rights
            # are stated for a deal whose signing it does not have
            doc['free_agency'] = {**free_agent(main, br_id), 'team_rights': bird(br_id, main['team']) if known and main['type'] != '10-day' and not (rl or {}).get('no_return') else None}
    return doc


def dataroom():
    """The Data Room's three tables (nba.salaries, nba.team_payroll, nba.cap_thresholds), in GM Savant's format:
    public/contracts/data/<table>/<season>.json {table, season, columns, rows, through} and data/dictionary.json."""
    base = os.path.join(OUT, 'data')
    T27 = TEAMS27
    hist_teams = D('team_payroll_history.json')['teams']

    def write(table, season, columns, rows):
        os.makedirs(os.path.join(base, table), exist_ok=True)
        json.dump({'table': table, 'season': season, 'columns': columns, 'rows': rows, 'through': AS_OF},
                  open(os.path.join(base, table, f'{season}.json'), 'w'), separators=(',', ':'))

    src = lambda r, n: next((x['value'] for x in r['sources'] if x['source'] == n), None)
    sal_cols = ['season', 'player_id', 'br_id', 'player', 'team', 'team_code', 'team_name', 'salary', 'cash', 'share_of_cap', 'tag', 'marker',
                'figure_basis', 'reason', 'dead_money', 'two_way', 'option', 'espn', 'bender', 'basketball_reference', 'partial_list']
    by = defaultdict(list)
    for r in HIST:
        by[r['season']].append([r['season'], r.get('nba_id'), r['br_id'] if not str(r['br_id']).startswith('name:') else None, r['player'], r['team'],
                                r.get('team_code'), r.get('team_name'), r['cap_hit'], r.get('cash'), share(r['cap_hit'], r['season']), r['verification'],
                                r.get('marker'), r.get('figure_basis'), r.get('reason'), bool(r.get('dead_money')), False, None,
                                src(r, 'ESPN'), src(r, 'Patricia Bender'), src(r, 'Basketball-Reference'), bool(r.get('partial_list'))])
    for c in CUR['contracts']:
        for x in c['seasons']:
            by[x['season']].append([x['season'], c.get('nba_id'), c.get('br_id'), c['player'], x['team'], x['team'], LATEST_NAME.get(x['team']),
                                    None if x['two_way'] else x['cap_hit'], x.get('cash'), None if x['two_way'] else share(x['cap_hit'], x['season']),
                                    x['verification'], x.get('marker'), x.get('figure_basis'), None, x['dead_money'], x['two_way'], x.get('option'),
                                    src(x, 'ESPN'), None, src(x, 'Basketball-Reference'), False])
    for s_, rows in by.items():
        write('salaries', s_, sal_cols, sorted(rows, key=lambda r: (r[4] or '', -(r[7] or 0))))
    pay_cols = ['season', 'team', 'team_code', 'team_name', 'team_salary', 'tax_team_salary', 'line', 'tax_level', 'tax_owed', 'repeater',
                'repeater_basis', 'reported_taxpayer', 'reported_bill', 'reported_source', 'hard_cap', 'coverage', 'roster_share_with_salary',
                'players_with_salary', 'dead_money_rows', 'last_game', 'tax_bill', 'tax_bill_basis']
    pby = defaultdict(list)
    for k, v in hist_teams.items():
        pby[v['season']].append([v['season'], v['team'], v.get('team_code'), v.get('team_name'), v['team_salary'], v['tax_team_salary'], v['line'],
                                 (TH.get(v['season'], {}).get('tax_level') or {}).get('value'), v['tax_owed'], v.get('repeater'), v.get('repeater_basis'),
                                 v.get('reported_taxpayer'), v.get('reported_bill'), v.get('reported_source'), None, v['coverage'],
                                 v['roster_share_with_salary'], v['players_with_salary'], v['dead_money_rows'], v['last_game'], v.get('tax_bill'), v.get('tax_bill_basis')])
    for t, v in T27.items():
        hc = 'first apron' if t in STATUS['hard_capped_first_apron'] else 'second apron' if t in STATUS['hard_capped_second_apron'] else None
        cov = 'season in progress' if v.get('complete', True) else 'incomplete: ' + '; '.join(f"{x['player']}, {x.get('short') or 'salary not yet reported'}" for x in v['missing'])
        pby[SEASON].append([SEASON, t, t, LATEST_NAME.get(t), v['team_salary'], None, v['line'], TH[SEASON]['tax_level']['value'], None, None, None,
                            None, None, None, hc, cov, None, v['players'], None, None, None, None])
    for s_, rows in pby.items():
        write('team_payroll', s_, pay_cols, sorted(rows, key=lambda r: r[1]))
    th_cols = ['season', 'salary_cap', 'tax_level', 'first_apron', 'second_apron', 'minimum_team_salary', 'mle_non_taxpayer', 'mle_taxpayer',
               'mle_room', 'bae', 'max_0_6', 'max_7_9', 'max_10_plus', 'cba', 'sources']
    rows = []
    for s_, row in sorted(TH.items()):
        g = lambda k: (row.get(k) or {}).get('value')
        mx = g('max_salary') if isinstance(g('max_salary'), dict) else {}
        srcs = {k: (row.get(k) or {}).get('source') for k in ('salary_cap', 'tax_level', 'first_apron', 'second_apron')}
        rows.append([s_, g('salary_cap'), g('tax_level'), g('first_apron'), g('second_apron'), g('minimum_team_salary'), g('mle_non_taxpayer'),
                     g('mle_taxpayer'), g('mle_room'), g('bae'), mx.get('0-6'), mx.get('7-9'), mx.get('10+'), (row.get('cba_in_force') if isinstance(row.get('cba_in_force'), str) else (row.get('cba_in_force') or {}).get('value')),
                     json.dumps({k: v for k, v in srcs.items() if v}, separators=(',', ':'))])
    write('cap_thresholds', 'all', th_cols, rows)
    C = lambda unit, what, source='', first='': {'unit': unit, 'what': what, 'source': source, **({'first': first} if first else {})}
    tags = '; '.join(f'{k} = {v}' for k, v in TAGS.items())
    dict_ = {'version': 1, 'notes': [['salaries', 'Nothing is estimated: a salary not on file is null and its season says not available.'],
                                     ['tags', tags], ['years of service', "counted from seasons he played or was under contract on a roster (waived pay and two-way contracts without games don't count)"]],
             'tables': {
                 'salaries': {'row': "player-season-team salary: one row for most players, traded ones included, on the team whose list the source had him on (in some seasons, 2005-06 and 2011-12 most of all, the team that traded him away); a row per team only where a source splits his salary; dead money is its own row. For what a team paid, use team_payroll, which moves each contract with its trades", 'columns': {
                     'season': C('season', 'season', '', '1984-85'), 'player_id': C('id', 'NBA person id (null where not matched)', 'NBA.com'),
                     'br_id': C('id', 'Basketball-Reference player id', 'Basketball-Reference'), 'player': C('text', 'name as listed'),
                     'team': C('code', 'franchise code (today\'s, for joins)'), 'team_code': C('code', 'the team\'s code that season (NJN, SEA ...): Basketball-Reference\'s through 2025-26 (BRK, CHO, PHO), the same as team in 2026-27; join on team', 'Basketball-Reference'),
                     'team_name': C('text', 'the team\'s name that season'), 'salary': C('$', 'the cap hit that counts in Team Salary (the figure the Contract tab shows)', 'see figure_basis'),
                     'cash': C('$', 'what he was paid, where it differs (one-year minimums, lockout pay, amnesty)'), 'share_of_cap': C('share', 'salary / that season\'s salary cap', 'cap_thresholds'),
                     'tag': C('code', 'how the salary was verified: ' + tags), 'marker': C('code', 'for disputed: quiet (gap under 15%) or flag (15% or more)'),
                     'figure_basis': C('text', 'which figure the salary is'), 'reason': C('text', 'why the salary differs from a listed figure (a rule), when it does'),
                     'dead_money': C('bool', 'waived and still paid (no games for the team that season)', "GM Savant's transaction ledger"),
                     'two_way': C('bool', 'two-way contract (2017-18 on; not in Team Salary)'), 'option': C('code', 'player, team or mutual option in that season (current contracts only)', 'Basketball-Reference', '2026-27'),
                     'espn': C('$', "ESPN's figure (its cap hit)", 'ESPN', '1999-00'), 'bender': C('$', "Patricia Bender's team-list figure", 'Patricia Bender', '1988-89'),
                     'basketball_reference': C('$', "Basketball-Reference's team-list figure (independent from 2016-17; Bender's figures before)", 'Basketball-Reference', '1984-85'),
                     'partial_list': C('bool', 'the only source is a partial list for that season')}},
                 'team_payroll': {'row': 'team-season', 'columns': {
                     'season': C('season', 'season'), 'team': C('code', 'franchise code'), 'team_code': C('code', 'code that season'), 'team_name': C('text', 'name that season'),
                     'team_salary': C('$', "Team Salary at the start of the team's last regular-season game (2026-27: now, on ESPN cap hits)", 'salaries; CBA'),
                     'tax_team_salary': C('$', 'Team Salary for the tax (0-1 year minimums at the 2-year amount)', 'CBA'), 'line': C('text', 'under the cap, over the cap, taxpayer, apron(s)', 'CBA thresholds'),
                     'tax_level': C('$', 'the tax line that season', 'CBA / NBA release'), 'tax_owed': C('$', 'tax computed from the CBA (not the league\'s bill)', 'CBA', '2001-02'),
                     'repeater': C('bool', 'charged the repeater rate'), 'repeater_basis': C('text', 'reported (with source) or computed'),
                     'reported_taxpayer': C('bool', 'on the reported taxpayer list', 'Hoops Rumors and the sources it cites', '2011-12'),
                     'reported_bill': C('$', 'the reported tax bill, where published', 'Hoops Rumors and the sources it cites', '2011-12'), 'reported_source': C('url', 'where the list or bill is from'),
                     'tax_bill': C('$', 'the bill GM Savant shows as tax_paid: reported_bill where there is one; 0 where the season\'s complete list of taxpayers leaves the team out (tax_owed keeps the computation); else tax_owed at the share the league charged (2019-20: 85.4%)', 'build_history.tax_bill (B40, Dec 2026)', '2001-02'),
                     'tax_bill_basis': C('text', 'reported, reported (estimate), reported list: no tax (B66), or computed', 'build_history.tax_bill'),
                     'hard_cap': C('text', 'hard-capped at the first or second apron (2026-27)', 'Hoops Rumors', '2026-27'), 'coverage': C('text', 'complete: every player who played has a salary on file; partial otherwise'),
                     'roster_share_with_salary': C('share', 'share of players who played with a salary on file (two-way players with no figure left out)'),
                     'players_with_salary': C('count', 'players with a salary on the team list'), 'dead_money_rows': C('count', 'salaries for players who did not play for the team'),
                     'last_game': C('date', "the team's last regular-season game", "GM Savant's game log")}},
                 'cap_thresholds': {'row': 'season (every season in one table)', 'columns': {
                     'season': C('season', 'season'), 'salary_cap': C('$', 'salary cap'), 'tax_level': C('$', 'luxury tax line', '', '2001-02'), 'first_apron': C('$', 'first apron (the apron 2011-12 to 2022-23)', '', '2011-12'),
                     'second_apron': C('$', 'second apron', '', '2023-24'), 'minimum_team_salary': C('$', 'minimum team salary'), 'mle_non_taxpayer': C('$', 'non-taxpayer mid-level exception'),
                     'mle_taxpayer': C('$', 'taxpayer mid-level exception'), 'mle_room': C('$', 'room mid-level exception'), 'bae': C('$', 'bi-annual exception'),
                     'max_0_6': C('$', 'maximum salary, 0-6 years of service'), 'max_7_9': C('$', 'maximum salary, 7-9 years'), 'max_10_plus': C('$', 'maximum salary, 10+ years'),
                     'cba': C('text', 'the CBA in force'), 'sources': C('json', 'where each line comes from: CBA section and page, or NBA release URL')}}}}
    json.dump(dict_, open(os.path.join(base, 'dictionary.json'), 'w'), indent=1)


def cba_links():
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if o.get('cba') and o.get('url'):
                out.setdefault(o['cba'], o['url'])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(TH)
    return out


def main():
    # B104 gate, again on the contracts as complete.py left them (it can carry a contract forward): one contract
    # counted on two teams stops the refresh before a file is written
    import trades
    twice = trades.counted_twice(CUR['contracts'], CUR['season'], CUR.get('last_trades'))
    if twice:
        sys.exit('STOPPED: a contract counted on two teams (B104): ' + '; '.join(twice))
    os.makedirs(os.path.join(OUT, 'p'), exist_ok=True)
    by_id = defaultdict(list)
    for c in CUR['contracts']:
        if c.get('nba_id'):
            by_id[c['nba_id']].append(c)
    names, brids = {}, {}
    for r in HIST:
        if r.get('nba_id'):
            names.setdefault(r['nba_id'], r['player'])
            brids.setdefault(r['nba_id'], r['br_id'])
    for c in CUR['contracts']:
        if c.get('nba_id'):
            names[c['nba_id']] = c['player']
            brids[c['nba_id']] = c.get('br_id') or brids.get(c['nba_id'])
    n, size = 0, 0
    for i in set(names):
        doc = player(i, brids.get(i), names[i], by_id.get(i, []))
        b = json.dumps(doc, separators=(',', ':'), ensure_ascii=False)
        open(os.path.join(OUT, 'p', f'{i}.json'), 'w').write(b)
        n += 1
        size += len(b)
    for f in os.listdir(os.path.join(OUT, 'p')):      # an id no salary holds any more keeps no page (B375: 78299)
        if f.endswith('.json') and f[:-5].isdigit() and int(f[:-5]) not in names:
            os.remove(os.path.join(OUT, 'p', f))
    # Leaderboard Builder: each season's salary and share of the cap by player (his cap hits that season, dead money
    # left out), one small file per season, fetched when the builder ranks or filters by salary
    os.makedirs(os.path.join(OUT, 's'), exist_ok=True)
    by_season = defaultdict(lambda: defaultdict(int))
    for r in HIST:
        if r.get('nba_id') and r['cap_hit'] and not r.get('dead_money') and not r.get('amnesty') and not r.get('excluded'):
            by_season[r['season']][r['nba_id']] += r['cap_hit']
    for i, v in TOT.items():
        if i:
            by_season[SEASON][i] = v
    for s_, d_ in by_season.items():
        json.dump({'season': s_, 'cap': cap(s_), 'players': {str(i): [v, share(v, s_)] for i, v in d_.items()}},
                  open(os.path.join(OUT, 's', f'{s_}.json'), 'w'), separators=(',', ':'))
    dataroom()
    inc = D('incomplete.json')
    json.dump({k: inc[k] for k in ('season', 'as_of', 'moves_through', 'red_after_days', 'status', 'teams', 'filled', 'carried')},
              open(os.path.join(OUT, 'incomplete.json'), 'w'), indent=1)
    meta = {'season': SEASON, 'as_of': AS_OF, 'cap': {k: (TH[SEASON].get(k) or {}).get('value') for k in
                                                       ('salary_cap', 'tax_level', 'first_apron', 'second_apron', 'minimum_team_salary')},
            'tags': TAGS,
            'sources': [{'name': 'ESPN', 'what': 'cap hits, current and by season since 1999-00', 'checked': '2026-11-25'},
                        {'name': 'Basketball-Reference', 'what': 'team salary tables 2016-17 to 2025-26 and current contracts', 'checked': '2026-11-24',
                         'url': 'https://www.basketball-reference.com/contracts/'},
                        {'name': 'Patricia Bender', 'what': 'team salary lists 1988-89 to 2015-16', 'url': 'https://www.eskimo.com/~pbender/'},
                        {'name': 'GM Savant transaction ledger', 'what': 'signings, trades and waivers (Basketball-Reference, ESPN and NBA.com transactions)'},
                        {'name': 'The NBA-NBPA Collective Bargaining Agreements (1999, 2005, 2011, 2017, 2023) and NBA releases', 'what': 'every rule and threshold'}],
            'cba_links': cba_links(),                 # each agreement's PDF: a rule's page opens there
            'thresholds': '/contracts/thresholds.json', 'players': n}
    json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w'), indent=1)
    th = {s: {k: {'value': v.get('value'), 'status': v.get('status'), 'source': v.get('source')} for k, v in row.items()
              if isinstance(v, dict) and k in ('salary_cap', 'tax_level', 'first_apron', 'second_apron', 'minimum_team_salary', 'max_salary',
                                               'mle_non_taxpayer', 'mle_taxpayer', 'mle_room', 'bae')} for s, row in TH.items()}
    json.dump({'note': 'Every season\'s cap lines and exceptions, with where each comes from (CBA text or NBA release).', 'seasons': th},
              open(os.path.join(OUT, 'thresholds.json'), 'w'), separators=(',', ':'))
    print(f'{n} player files, {size / 1e6:.1f} MB in all, {size / max(n, 1) / 1e3:.1f} KB average')


if __name__ == '__main__':
    main()
