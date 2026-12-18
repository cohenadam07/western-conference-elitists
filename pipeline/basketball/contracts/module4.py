"""module4.py — Module 4 verification: tags, CBA rule checks, team reconciliation, hard cases, the hand-audit list.

Reads only built data (data/*.json), the thresholds, the CBA rules and GM Savant's ledger. No requests.

    python3 module4.py      -> out/module4.json (every finding), ~/Basketball-Savant/contracts_work/hand_audit_40.html,
                               prints the summary the report is written from
"""

import html
import json
import os
import random
import sys
import urllib.parse
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cba_engine import Engine  # noqa: E402
import taxcheck  # noqa: E402
import fill_tax_bills  # noqa: E402
import fill_season_end  # noqa: E402
import fill_coverage  # noqa: E402

E = Engine()
D = lambda f: json.load(open(os.path.join(HERE, 'data', f)))
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM = gm_path.out()
HIST = D('salaries_history.json')['rows']
CUR = D('contracts_current.json')['contracts']
TEAMS = D('team_payroll_history.json')['teams']
TEAMS27 = D('team_payroll_2026_27.json')['teams']
STATUS27 = D('reported_status_2026_27.json')
WORK = os.path.expanduser('~/Basketball-Savant/contracts_work')
nxt = lambda s, k=1: f'{int(s[:4]) + k}-{str(int(s[:4]) + k + 1)[2:]}'
season_of = lambda d: (f'{d[:4]}-{str(int(d[:4]) + 1)[2:]}' if d[5:7] >= '07' else f'{int(d[:4]) - 1}-{d[2:4]}')


def current_rows():
    """2026-27 and later seasons from Module 2, in the history rows' shape."""
    out = []
    for c in CUR:
        for s in c['seasons']:
            out.append({'player': c['player'], 'br_id': c['br_id'], 'season': s['season'], 'team': s['team'],
                        'cap_hit': s['cap_hit'], 'verification': s['verification'], 'marker': s['marker'],
                        'sources': s['sources'], 'detail': s['detail'], 'two_way': s['two_way'],
                        'dead_money': s['dead_money'], 'type': c['type'], 'figure_basis': s.get('figure_basis')})
    return out


ROWS = HIST + current_rows()
MIN_AMOUNTS = set(TH['2026-27']['minimum_scale']['yos'].values()) | {
    v for cols in TH['2026-27']['minimum_scale'].get('contract_years', {}).values() for v in cols}
FA_SIGNS = defaultdict(list)       # br_id -> free-agent signings on GM Savant's ledger (from the pool)
for _e in json.load(open(os.path.join(GM, 'ledger_events.json'))):
    if _e['asset'].startswith('player:') and _e['kind'] == 'sign' and _e['from'] == 'POOL':
        FA_SIGNS[_e['asset'][7:]].append(_e)
FIRST_ROUND = {a['became']: a['year'] for a in json.load(open(os.path.join(GM, 'ledger_assets.json'))).values()
               if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became')}


# ---------------------------------------------------------------- 1. tags
def tag_table():
    c = Counter((r['season'], r['verification'], r.get('marker')) for r in ROWS)
    seasons = sorted({r['season'] for r in ROWS})
    cols = ['cba', 'rule_confirmed', 'two_source', 'rule_supported', 'hand_checked', 'reported', 'disputed quiet', 'disputed flag', 'not_available']
    out = []
    for s in seasons:
        row = {'season': s}
        for k in cols:
            v, m = (k.split() + [None])[:2]
            row[k] = sum(n for (ss, t, mm), n in c.items() if ss == s and t == v and (m is None or mm == m))
        row['total'] = sum(n for (ss, *_), n in c.items() if ss == s)
        out.append(row)
    return cols, out


# ---------------------------------------------------------------- 2. rule checks
def salary_by_season():
    """(br_id, season) -> total cap hit across teams (history), for 105%-of-prior and raise checks."""
    out = defaultdict(int)
    for r in ROWS:
        if r['cap_hit'] and not r.get('two_way') and not r.get('amnesty'):
            out[(r['br_id'], r['season'])] += r['cap_hit']
    return out


def contract_first_seasons():
    """{(br_id, team, season)} that are the first season of a contract: for history, a signing or re-signing with
    that team on GM Savant's ledger between July 1 and the team's last game (extensions signed earlier are not seen);
    for current contracts, the last season less the length."""
    import season_end
    moves, _ = season_end.player_moves({r['season'] for r in HIST})
    out = set()
    for (b, s), evs in moves.items():
        for e in evs:
            if e['kind'] in ('sign', 're-sign') and e.get('contract') not in ('10-day', 'two-way', 'exhibit 10'):
                out.add((b, season_end._team(e['to'], s), s))
    for c in CUR:
        if c.get('years') and c['seasons']:
            out.add((c['br_id'], c['team'], nxt(c['seasons'][-1]['season'], -(c['years'] - 1))))
    return out


def max_check(by):
    """The maximum limits a contract's FIRST season (the greater of the tier amount and 105% of his prior salary);
    later seasons rise by the raise rule, so they are not checked here."""
    found = []
    starts = contract_first_seasons()
    for r in ROWS:
        s, v = r['season'], r['cap_hit']
        ms = (TH.get(s, {}).get('max_salary') or {})
        if not v or not ms.get('value') or r.get('dead_money') or (r['br_id'], r['team'], s) not in starts:
            continue
        top = max(ms['value'].values())
        prior = by.get((r['br_id'], nxt(s, -1)), 0)
        limit = max(top, int(round(1.05 * prior)))
        if v > limit + 1000:
            found.append({'player': r['player'], 'br_id': r['br_id'], 'season': s, 'team': r['team'], 'cap_hit': v,
                          'max_top_tier': top, 'prior_season_salary': prior or None, 'limit': limit,
                          'over_by': v - limit, 'tag': r['verification'], 'sources': [(x['source'], x['value']) for x in r['sources']],
                          'rule': 'maximum_salary'})
    return found


def rookie_scale_check():
    """First-round picks from 1995 in contract years 1-3: the cap hit must sit within 80-120% of the scale amount for
    his pick in the season he was drafted (rookie_scale). Rows on more than one team that season are skipped."""
    picks = {}
    for a in json.load(open(os.path.join(GM, 'ledger_assets.json'))).values():
        if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became') and a['year'] >= 1995:
            picks[a['became']] = (a['year'], a['overall'])
    teams_in = Counter((r['br_id'], r['season']) for r in ROWS if r['cap_hit'])
    first_row = {}
    for r in ROWS:
        if r['cap_hit'] and r['br_id'] in picks:
            k = (r['br_id'])
            first_row[k] = min(first_row.get(k, '9999'), r['season'])
    out, checked = [], 0
    for r in ROWS:
        b, s, v = r['br_id'], r['season'], r['cap_hit']
        if b not in picks or not v or teams_in[(b, s)] > 1 or r.get('two_way') or r.get('dead_money'):
            continue
        dy, pick = picks[b]
        first = f'{dy}-{str(dy + 1)[2:]}'
        if first_row.get(b, first) > first:          # a stash: his scale is the one for the season he signed
            first = first_row[b]
        k = int(s[:4]) - int(first[:4])
        scale = ((TH.get(first, {}).get('rookie_scale') or {}).get('picks') or {}).get(str(pick))
        if not scale or not 0 <= k <= 2:
            continue
        checked += 1
        lo, hi = 0.8 * scale[k], 1.2 * scale[k]
        if lo - 1000 <= v <= hi + 1000:
            continue
        why = []
        mins = set(((TH.get(s, {}).get('minimum_scale') or {}).get('yos') or {}).values())
        for j in range(5):                            # later years of multi-year minimums (the contract-year columns)
            cy = (TH.get(nxt(s, -j), {}).get('minimum_scale') or {}).get('contract_years') or {}
            mins |= {cols[j] for cols in cy.values() if j < len(cols)}
        fa = [e for e in FA_SIGNS.get(b, []) if e['date'][:4] >= str(dy) and e['date'] <= f'{int(s[:4]) + 1}-06-30']
        if fa:
            why.append(f"signed as a free agent ({fa[0]['date']}, {fa[0]['to']}): not on his rookie-scale deal")
        if v in mins and v > hi:
            why.append('paid that season\'s minimum: the scale amount is below it, so it is raised to the minimum'
                       + (' (rookie_minimum_floor_2017)' if '2017-18' <= s <= '2022-23' else
                          ' (the 2023 CBA\'s version of this rule not yet located in the text)'))
        if v < lo and mins and v < min(mins):
            why.append('a partial-season amount (waived, traded or signed during the season)')
        if first != f'{dy}-{str(dy + 1)[2:]}':
            why.append(f'signed in {first}, after his draft season (a stash): checked against that season\'s scale')
        if r['detail'].get('one_year_minimum') or r['detail'].get('minimum_not_adjusted'):
            why.append('on a minimum contract (not a scale deal)')
        out.append({'player': r['player'], 'br_id': b, 'season': s, 'team': r['team'], 'cap_hit': v, 'pick': pick,
                    'draft': dy, 'contract_year': k + 1, 'scale': scale[k], 'range': [int(lo), int(hi)],
                    'tag': r['verification'], 'explained': '; '.join(why) or None, 'rule': 'rookie_scale'})
    return out, checked


TH_SEASONS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cba_thresholds.json')))['seasons']


def raise_and_length_check(by):
    """Current contracts signed under the 2017 or 2023 CBA (from July 1, 2017), excluding rookie-scale, minimum,
    two-way and dead-money deals: each season's change against the first season's salary (5%, or 8% with Bird or
    Early Bird rights: raises_2017 / raises), and the number of seasons (extension_length)."""
    out, checked, length, unknown = [], 0, [], 0
    by_team = {}
    for r in HIST:                                    # the player's own row with that team, never another team's dead money
        if r['cap_hit'] and not r.get('amnesty'):
            by_team[(r['br_id'], r['team'], r['season'])] = r['cap_hit']
    for c in CUR:
        if c['type'] not in ('veteran', 'extension', 'not stated') or not c.get('date_signed') or c['date_signed'] < '2017-07-01':
            continue
        cur = [(s['season'], s['cap_hit']) for s in c['seasons'] if s['cap_hit'] and not s['dead_money'] and not s['two_way']]
        if not cur:
            continue
        if c['br_id'] in FIRST_ROUND and FIRST_ROUND[c['br_id']] == int(c['date_signed'][:4]):
            continue                                  # a first-round pick signing in his draft summer: the rookie scale
        if not c.get('years'):
            continue
        # the contract's first season: the signing season, or later when the length requires it (a deal signed in
        # October is an extension that starts the next season); an extension recorded beside it (contract_check)
        # starts a new contract, so the check stops there
        ext = (c.get('contract_check') or {}).get('starts')
        last = nxt(ext, -1) if ext and ext <= cur[-1][0] else cur[-1][0]
        start = max(season_of(c['date_signed']), nxt(last, -(c['years'] - 1)))
        seq, s = [], start
        while s <= last:
            v = dict(cur).get(s) if s >= '2026-27' else by_team.get((c['br_id'], c['team'], s))
            seq.append((s, v))
            s = nxt(s)
        if len(seq) < 2:
            continue
        if any(v is None for _, v in seq):
            unknown += 1                              # his first-year salary with this team is not on file
            continue
        checked += 1
        first = seq[0][1]
        rule = 'raises' if c['date_signed'] >= '2023-07-01' else 'raises_2017'
        s27 = next((ss for ss in c['seasons'] if ss['season'] == '2026-27'), None)
        br27 = next((x['value'] for x in (s27 or {}).get('sources', []) if x['source'] == 'Basketball-Reference'), None)
        alt = [(ss, br27 if ss == '2026-27' and s27 and s27['verification'] == 'disputed' and br27 else v) for ss, v in seq]
        alt_ok = alt != seq and all(abs((b - a) / alt[0][1]) <= 0.085 for (_, a), (_, b) in zip(alt, alt[1:]))
        for (s0, a), (s1, b) in zip(seq, seq[1:]):
            step = (b - a) / first
            if abs(step) > 0.08 + 0.005:
                why = []
                if s0 == seq[0][0] and step > 0.25 and not c.get('contract_check'):
                    why.append('a 25%+ jump in the first step: a new contract (an extension) appears to start here, so this record\'s first season is ambiguous')
                if b in MIN_AMOUNTS:
                    why.append('the later season is a minimum-scale amount (a deal stepping onto the minimum scale)')
                if alt_ok:
                    why.append(f"Basketball-Reference's 2026-27 figure ({br27:,}) fits the raise rule in every season; ESPN's does not")
                if (c.get('how_signed') or {}).get('value') == 'second-round exception':
                    cy = ((TH_SEASONS.get(season_of(c['date_signed'])) or {}).get('minimum_scale') or {}).get('contract_years') or {}
                    k = int(s1[:4]) - int(season_of(c['date_signed'])[:4])          # 0-based contract year of the later season
                    if k >= 2 and any(len(v) > k and abs(v[k] - b) <= 1000 for v in cy.values()):
                        why.append('a second-round exception contract: from year 3 it pays his own minimum on the scale of '
                                   'the season he signed, not a raise on year 1 (second_round_exception, Art. VII s.6(k)(3), p.270)')
                out.append({'explained': '; '.join(why) or None,'player': c['player'], 'team': c['team'], 'signed': c['date_signed'], 'type': c['type'],
                            'from': s0, 'to': s1, 'salaries': [a, b], 'first_year': first, 'step_of_first_year': round(step, 4),
                            'limit': '8% (5% without Bird rights)', 'rule': rule,
                            'sources_2026_27': [(x['source'], x['value']) for x in next(ss['sources'] for ss in c['seasons'] if ss['season'] == cur[0][0])]})
        if c.get('years') and (c['years'] > 6 or (c['years'] == 6 and c['type'] != 'extension')):
            length.append({'player': c['player'], 'team': c['team'], 'years': c['years'], 'type': c['type'], 'rule': 'extension_length'})
    return out, checked, length, unknown


# ---------------------------------------------------------------- 3. team reconciliation
def reconcile_2026_27():
    tl, a1, a2 = (TH['2026-27'][k]['value'] for k in ('tax_level', 'first_apron', 'second_apron'))
    hc1, hc2 = set(STATUS27['hard_capped_first_apron']), set(STATUS27['hard_capped_second_apron'])
    rows, mism = [], []
    for t, v in sorted(TEAMS27.items()):
        if not v.get('complete', True):
            rows.append({'team': t, 'team_salary': None, 'team_level': None, 'status': 'incomplete: ' + ', '.join(v['missing_cap_hit']),
                         'reported_hard_cap': 'first apron' if t in hc1 else 'second apron' if t in hc2 else 'none', 'unverified_rows': v['unverified']})
            continue
        ts = v['team_salary']
        status = ('over the second apron' if ts > a2 else 'over the first apron' if ts > a1 else 'over the tax' if ts > tl else v['line'])
        hard = 'first apron' if t in hc1 else 'second apron' if t in hc2 else 'none'
        row = {'team': t, 'team_salary': ts, 'team_level': v.get('team_salary_team_level'), 'status': status,
               'reported_hard_cap': hard, 'unverified_rows': v['unverified']}
        if (t in hc1 and ts > a1) or (t in hc2 and ts > a2):
            mism.append(dict(row, problem=f'reported hard-capped at the {hard} but our Team Salary is above it'))
        if t in STATUS27['projected_substantial_tax'] and ts <= tl:
            mism.append(dict(row, problem='reported to project a substantial tax bill but our Team Salary is under the tax line'))
        rows.append(row)
    return rows, mism


# ---------------------------------------------------------------- 4. hard cases
def hard_cases():
    by_name = {(c['player'], c['team']): c for c in CUR}
    pick = lambda pred: next((c for c in CUR if pred(c)), None)
    h = {}
    for label, c in (('stretched contract', by_name.get(('JaVale McGee', 'DAL'))),
                     ('buyout', by_name.get(('Klay Thompson', 'DAL'))),
                     ('sign-and-trade', pick(lambda c: c['sign_and_trade'])),
                     ('two-way converted to a standard deal', pick(lambda c: c['type'] == 'two-way converted to standard')),
                     ('extension that has not started', by_name.get(('Shai Gilgeous-Alexander', 'OKC')))):
        h[label] = c
    hist = {(r['player'], r['season'], r['team']): r for r in HIST}
    mv = next(x for x in TEAMS['2003-04|NYK']['moved_in'] if 'Marbury' in x['player'])
    h['mid-season trade (history)'] = {'row': next(r for r in HIST if r['br_id'] == mv['br_id'] and r['season'] == '2003-04'),
                                       'moved_by_ledger': mv,
                                       'note': "Bender's 2003-04 file is dated 1/1/04, before the Jan 5 trade; the row is listed under PHX and counted with NYK at NYK's last game"}
    h['minimum deal where pay and cap hit differ'] = hist.get(('Nazr Mohammed', '2012-13', 'CHI'))
    h['trade bonus'] = {'status': 'not available', 'why': "neither Basketball-Reference's contract pages nor ESPN's records "
                        "carry trade bonuses (searched all 30 cached BR team pages); the tab will say so rather than guess"}
    return h


# ---------------------------------------------------------------- 5. hand-audit list
def audit_list(n=40, seed=2026):
    """The 40 Adam audited, frozen (data/hand_audit_40.json), so the numbers keep pointing at the same rows; drawn
    afresh (fixed seed) only when there is no frozen list."""
    fz = os.path.join(HERE, 'data', 'hand_audit_40.json')
    if os.path.exists(fz):
        idx = {(r['player'], r['season'], r['team']): r for r in ROWS if r['cap_hit']}
        out = []
        for k in json.load(open(fz))['rows']:
            r = idx.get((k['player'], k['season'], k['team']))
            if not r:
                out.append({'player': k['player'], 'season': k['season'], 'team': k['team'], 'cap_hit': None, 'tag': 'row not found',
                            'notes': [], 'sources': [], 'links': [], 'was': k})
                continue
            out.append(_audit_item(r, was=k))
        return out
    return _draw(n, seed)


def _audit_item(r, was=None):
    b = r['br_id']
    links = [(x['source'], x.get('url')) for x in r['sources'] if x.get('url')]
    links.append(('Basketball-Reference player page', f'https://www.basketball-reference.com/players/{b[0]}/{b}.html'))
    dm = r.get('detail', {}).get('dead_money')
    notes = [x for x in (r.get('reason'), ('dead money: ' + dm['note']) if isinstance(dm, dict) else ('dead money' if r.get('dead_money') else None),
                         ('partial: ' + r['partial']['fact']) if r.get('partial') else None) if x]
    return {'player': r['player'], 'season': r['season'], 'team': r.get('team_code') or r['team'], 'team_name': r.get('team_name'),
            'cap_hit': r['cap_hit'], 'notes': notes, 'tag': r['verification'] + (f" ({r['marker']})" if r.get('marker') else ''),
            'figure_basis': r.get('figure_basis'), 'sources': [(x['source'], x['value']) for x in r['sources']], 'links': links,
            **({'was': was} if was else {})}


def _draw(n=40, seed=2026):
    strata = [('1984-85', '1994-95', 5), ('1995-96', '2004-05', 8), ('2005-06', '2015-16', 9), ('2016-17', '2025-26', 10), ('2026-27', '2031-32', 8)]
    rnd = random.Random(seed)
    out = []
    for lo, hi, k in strata:
        pool = [r for r in ROWS if lo <= r['season'] <= hi and r['cap_hit'] and r['br_id'] and not r['br_id'].startswith('name:')]
        for r in rnd.sample(pool, k):
            b = r['br_id']
            links = [(x['source'], x.get('url')) for x in r['sources'] if x.get('url')]
            links.append(('Basketball-Reference player page', f'https://www.basketball-reference.com/players/{b[0]}/{b}.html'))
            notes = [x for x in (r.get('reason'), 'dead money: ' + r['detail']['dead_money']['note'] if r.get('dead_money') and isinstance(r.get('detail', {}).get('dead_money'), dict) else ('dead money' if r.get('dead_money') else None),
                                 'partial: ' + r['partial']['fact'] if r.get('partial') else None) if x]
            out.append({'player': r['player'], 'season': r['season'], 'team': r.get('team_code') or r['team'], 'cap_hit': r['cap_hit'], 'notes': notes,
                        'tag': r['verification'] + (f" ({r['marker']})" if r.get('marker') else ''), 'figure_basis': r.get('figure_basis'),
                        'sources': [(x['source'], x['value']) for x in r['sources']], 'links': links})
    return out


def audit_html(items):
    m = lambda v: f'${v:,}' if isinstance(v, int) else '—'
    tr = ''.join(
        f"<tr><td>{i}</td><td><b>{html.escape(a['player'])}</b></td><td>{a['season']}</td><td>{a['team']}</td><td class=n>{m(a['cap_hit'])}</td>"
        f"<td>{a['tag']}{''.join('<br><small>' + html.escape(n) + '</small>' for n in a.get('notes', []))}</td><td>{'<br>'.join(html.escape(f'{s}: ' + m(v)) for s, v in a['sources'])}</td>"
        f"<td>{' · '.join(f'<a href={html.escape(u)!s} target=_blank>{html.escape(s)}</a>' for s, u in a['links'])} · "
        f"<a href='https://www.spotrac.com/search/?q={urllib.parse.quote(a['player'])}' target=_blank>Spotrac</a></td>"
        f"<td><label><input type=radio name=a{i}> right</label> <label><input type=radio name=a{i}> wrong</label></td></tr>"
        for i, a in enumerate(items, 1))
    page = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Contract tab: 40-contract hand audit</title>
<style>body{{font:14px/1.45 -apple-system,system-ui,sans-serif;margin:24px;color:#222}}table{{border-collapse:collapse;width:100%}}
td,th{{border-bottom:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}}th{{background:#f4f1ea}}.n{{text-align:right;font-variant-numeric:tabular-nums}}</style>
<h1>Hand audit: 40 salaries picked at random across eras</h1>
<p>Seeded (2026) random picks: 5 from 1984-85 to 1994-95, 8 from 1995-96 to 2004-05, 9 from 2005-06 to 2015-16, 10 from 2016-17
to 2025-26, 8 from 2026-27 on. "Number" is the figure the tab will show. Reply with the numbers that are wrong.
The buttons are only for your tracking.</p>
<table><tr><th>#</th><th>Player</th><th>Season</th><th>Team</th><th class=n>Number</th><th>Tag</th><th>Sources</th><th>Check</th><th></th></tr>{tr}</table>"""
    p = os.path.join(WORK, 'hand_audit_40.html')
    open(p, 'w').write(page)
    return p


def main():
    by = salary_by_season()
    cols, tags = tag_table()
    mx = max_check(by)
    rk, rk_n = rookie_scale_check()
    ra, ra_n, ln, ra_unk = raise_and_length_check(by)
    r27, m27 = reconcile_2026_27()
    tx = taxcheck.check()
    # B40: every team-season's tax bill follows the one rule (a published bill added to reported_taxpayers.json with no
    # fill_tax_bills.py run, or a hand edit, shows here and as a new finding in the nightly refresh)
    tb = fill_tax_bills.off_rule(taxcheck.T, taxcheck.R)      # [{'row': 'season|team', 'problem': ...}]
    # B66: every team-season's season-end tax fields are what season_end.py computes from the rows on file (a salary row,
    # a ledger correction or a code change with no fill_season_end.py run shows here, a finding a row in the nightly refresh)
    try:
        se = [{'row': k, 'fields': f} for k, f in sorted(fill_season_end.differences(taxcheck.T, fill_season_end.computed()).items())]
    except SystemExit as e:
        # GM Savant's ledger or transaction pages missing or cut short: one finding, and the rest of the night's run goes
        # on (review of #145); the rows on file are left as they are
        se = [{'row': 'all', 'fields': [f'cannot check: {e}']}]
    # B99: every team-season's coverage (a left-out season names the men it is short), the name links and NBA ids, and the
    # reported_* fields follow build_history's rules (a ledger correction, a bill added to reported_taxpayers.json or a
    # code change with no fill_coverage.py run shows here, a finding a row in the nightly refresh)
    try:
        cv = [{'row': p.split(':')[0].split(' ')[0], 'problem': p} for p in fill_coverage.problems(
            D('salaries_history.json')['rows'], taxcheck.T, D(os.path.join('gm_feed', 'coverage.json')))]
    except (SystemExit, ImportError) as e:      # GM Savant's files, or nba_api's offline list, not on this machine
        cv = [{'row': 'all', 'problem': f'cannot check: {e}'}]
    hc = hard_cases()
    au = audit_list()
    p = audit_html(au)
    out = {'tags': {'columns': cols, 'rows': tags}, 'max_salary': mx, 'rookie_scale': {'checked': rk_n, 'outside': rk},
           'raises': {'checked': ra_n, 'first_year_not_on_file': ra_unk, 'over': ra}, 'length': ln, 'reconcile_2026_27': {'teams': r27, 'mismatches': m27},
           'tax_history': tx, 'tax_bills': tb, 'season_end': se, 'coverage_rules': cv, 'hard_cases': hc, 'audit': au}
    json.dump(out, open(os.path.join(HERE, 'out', 'module4.json'), 'w'), indent=1, default=str)
    print('rows', len(ROWS))
    print('max: over the maximum', len(mx))
    print('rookie scale: checked', rk_n, 'outside 80-120%', len(rk), 'explained', sum(1 for x in rk if x['explained']))
    print('raises: checked', ra_n, 'steps over 8%', len(ra), 'explained', sum(1 for x in ra if x['explained']), 'length flags', len(ln))
    print('2026-27 mismatches', len(m27))
    print('tax history: found', sum(1 for x in tx if x['kind'] == 'taxpayer found'), 'fn', sum(1 for x in tx if x['kind'] == 'false negative'),
          'fp', sum(1 for x in tx if x['kind'] == 'false positive'))
    print('tax bills off the rule (fill_tax_bills.py --check)', len(tb))
    print('season-end tax fields off the code (fill_season_end.py --check)', len(se))
    print('coverage, name links and reported bills off the rules (fill_coverage.py --check)', len(cv))
    print('hard cases', {k: bool(v) for k, v in hc.items()})
    print('audit page', p)


if __name__ == '__main__':
    main()
