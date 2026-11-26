"""gm_feed.py — Module 6, Phase A: what the Contract tab hands NBA GM Savant beyond Module 3's files (light: seconds).

Reads only this pipeline's outputs (data/, cba_thresholds.json) and writes data/gm_feed/:
  apron_status.json     every team-season's cap line in GM Savant's five values (salary_slots.APRON_STATUS), with the
                        page's own label. 2011-12 to 2022-23 had one apron: shown "over the apron", kept internally
                        as the first-apron status, with a note (Adam, Nov 25 2026).
  control.json.gz       years of control: seasons under contract (Module 3's years_of_control), whether the team could
                        then hold him as a restricted free agent (CBA text by era; only "eligible": whether it made
                        the qualifying offer is not on file), and whether every season it spans has complete salary
                        coverage. Control is "not available" only where the season after it shows him on the
                        team with no salary on file (Adam, Nov 25); there GM Savant keeps today's rule, labelled.
  cap_outlook.json      each team's next three seasons: commitments (options apart), dead money, the cap, tax and
                        apron lines (set, projected with its source, or not set), cap space and status. Cap holds are
                        not modelled (full cap sheets come later).
  coverage.json         which team-seasons have complete salary coverage.

    python3 gm_feed.py
"""
import gzip
import json
import os
import shutil
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'data')
OUT = os.path.join(DATA, 'gm_feed')
sys.path.insert(0, HERE)
from cba_rules import RULES  # noqa: E402

TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
PAY = json.load(open(os.path.join(DATA, 'team_payroll_history.json')))['teams']
PROJ = json.load(open(os.path.join(DATA, 'cap_projections.json')))['seasons']
CUR = json.load(open(os.path.join(DATA, 'contracts_current.json')))
YOC = json.load(gzip.open(os.path.join(DATA, 'years_of_control.json.gz')))
SEASON = '2026-27'
LAST_DONE = '2025-26'


def nxt(s, k=1):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def cite(ids):
    return [{'rule': i, 'cba': RULES[i]['cba'], 'section': RULES[i]['section'], 'page': RULES[i]['page']} for i in ids]


def thr(s, f):
    return ((TH.get(s) or {}).get(f) or {}).get('value')


# ------------------------------------------------------------------ 1. apron status
APRON_ONE = 'the CBA then had one apron; it is kept as the first-apron status'
MAP = {'under the cap': ('under the cap', 'under the cap'), 'over the cap': ('over the cap', 'over the cap'),
       'taxpayer': ('over the tax', 'over the tax'), 'first apron': ('over the first apron', 'over the first apron'),
       'second apron': ('over the second apron', 'over the second apron')}


def apron_status():
    out = {}
    for k, v in PAY.items():
        line = v.get('line')
        if line == 'apron':
            st, label, note = 'over the first apron', 'over the apron', APRON_ONE
        elif line in MAP:
            (st, label), note = MAP[line], None
        else:
            st, label, note = None, None, 'no cap line: the season\'s thresholds are not on file'
        out[k] = {'apron_status': st, 'label': label, 'note': note, 'line': line, 'coverage': v.get('coverage')}
    return out


# ------------------------------------------------------------------ 2. coverage and control
def coverage():
    return {k: v.get('coverage') == 'complete' for k, v in PAY.items()}


def rfa_rules(end):
    """The restricted-free-agency rules in force for a contract ending after season `end`."""
    y = int(end[:4])
    if y >= 2023:
        return 'rfa_rookie_2023', 'rfa_three_years_2023'
    if y >= 2005:
        return 'rfa_2005', 'rfa_2005'          # the same text in the 2011 (p.256) and 2017 (pp.310, 312) agreements
    if y >= 1999:
        return 'rfa_1999', 'rfa_1999'
    return None, None                           # not found in the 1995 text


def control(T):
    """T: build_tab, for years of service (yos_seasons) and each first-round pick's rookie deal (rookie_deal)."""
    rookie_end = {}
    for b in T.FIRST_PICK:
        hist = sorted({(r['season'], r['team']): r for r in T.HIST_BY.get(b, []) if r['cap_hit']
                       and not (r.get('detail') or {}).get('dead_money')}.values(), key=lambda r: r['season'])
        rk = T.rookie_deal(b, hist)
        if rk and 'seasons' in rk and len(rk['seasons']) == 4:      # both option years run: the route to restricted
            rookie_end[b] = (rk['seasons'][-1][0], rk['seasons'][-1][2], rk['draft'])
    tm = lambda c: {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX', 'NJN': 'BKN', 'SEA': 'OKC', 'VAN': 'MEM', 'NOH': 'NOP', 'NOK': 'NOP',
                    'CHH': 'CHA', 'WSB': 'WAS', 'KCK': 'SAC', 'SDC': 'LAC'}.get(c, c)
    played = {b: {(x, tm(y)) for x, y in v} for b, v in T.PLAYED.items()}
    paid = {(r['br_id'], r['season'], r['team']) for r in T.HIST}     # any contract on file, a $0 two-way row too
    paid_any = {(x[0], x[1]) for x in paid}
    cols = YOC['columns']
    rows, n = [], Counter()
    for raw in YOC['rows']:
        r = dict(zip(cols, raw)) if isinstance(raw, list) else raw
        b, t, s, left = r['br_id'], r['team'], r['season'], r['seasons_left_with_salary']
        through = nxt(s, left - 1) if left else None
        after = nxt(through) if through else s                       # the season that shows the contract ended
        # unknown only where that season shows him on the team with no salary on file (Adam, Nov 25: the looser rule)
        unknown = after <= LAST_DONE and (after, t) in played.get(b, set()) and (b, after, t) not in paid
        traded = None
        if unknown and (b, after) in paid_any:
            # traded during that season: the salary history files a season under the team he ended it with, so his
            # contract ran with this team until the trade (James Wiseman, GSW to DET, Feb 2023)
            y0, y1 = f'{after[:4]}-07-01', f'{int(after[:4]) + 1}-06-30'
            traded = next((e['date'] for e in T.LEDGER.get(b, []) if e['kind'] == 'trade' and tm(e['from']) == t
                           and y0 <= e['date'] <= y1), None)
            if traded:
                unknown, left, through = False, left + 1, after
        two_way = None
        if unknown:
            y1 = f'{int(after[:4]) + 1}-06-30'
            sg = [e for e in T.LEDGER.get(b, []) if e['kind'] in ('sign', 're-sign') and tm(e['to']) == t and e['date'] <= y1]
            if sg and max(sg, key=lambda e: e['date']).get('contract') == 'two-way':
                # a two-way contract, on the ledger: two-way pay is not in Team Salary, so no salary row (known)
                unknown, two_way = False, max(sg, key=lambda e: e['date'])['date']
        missing = [after] if unknown else []
        rights = None
        if through and through <= LAST_DONE and not traded:          # traded away: any rights are the new team's
            ra, rb = rfa_rules(through)
            served = sum(1 for x in T.yos_seasons(b) if x <= through)
            rk = rookie_end.get(b)
            if ra and rk and rk[0] == through and rk[1] == t and (ra != 'rfa_1999' or rk[2] >= 1995):
                rights = {'route': 'end of his rookie-scale contract', 'rules': cite([ra])}
            elif rb and served <= 3 and (rb != 'rfa_1999' or min(T.yos_seasons(b) or ['9999']) >= '1998-99'):
                rights = {'route': f'{served} years of service at the end of his contract', 'rules': cite([rb])}
            if rights:
                rights['label'] = 'eligible for restricted free agency'
                rights['condition'] = 'restricted only if his team made him a qualifying offer, which is not known'
        status = 'not available' if missing else 'available'
        n[status] += 1
        n['rights eligible'] += bool(rights)
        rows.append({'br_id': b, 'team': t, 'date': r['date'], 'season': s, 'seasons_under_contract': left,
                     'through': through, 'traded_during_last': traded, 'two_way_from': two_way, 'rights_after': rights, 'status': status,
                     'unknown_because': f'{missing[0]}: on the team with no salary on file' if missing else None})
    return rows, n


# ------------------------------------------------------------------ 3. cap outlook
def lines(s):
    """The season's cap, tax and apron lines: set, projected (source and date), or not set."""
    if thr(s, 'salary_cap'):
        return {'status': 'set', 'cap': thr(s, 'salary_cap'), 'tax': thr(s, 'tax_level'),
                'first_apron': thr(s, 'first_apron'), 'second_apron': thr(s, 'second_apron')}
    p = PROJ.get(s)
    if not p:
        return {'status': 'not set yet'}
    base = '2023-24'
    k = p['salary_cap'] / thr(base, 'salary_cap')
    return {'status': 'projected', 'cap': p['salary_cap'], 'tax': p.get('tax_level'),
            'first_apron': int(round(thr(base, 'first_apron') * k)), 'second_apron': int(round(thr(base, 'second_apron') * k)),
            'source': p['source'], 'reported': p['reported'], 'basis': p['basis'],
            'aprons_basis': "each apron's 2023-24 level times the projected cap over the 2023-24 cap",
            'rules': cite(['apron_levels_2023', 'cap_growth_limit'])}


def status_of(total, ln):
    if not ln.get('cap'):
        return None
    for f, st in (('second_apron', 'over the second apron'), ('first_apron', 'over the first apron'), ('tax', 'over the tax')):
        if ln.get(f) and total > ln[f]:
            return st
    return 'over the cap' if total > ln['cap'] else 'under the cap'


def cap_outlook():
    seasons = [SEASON, nxt(SEASON), nxt(SEASON, 2)]
    by = defaultdict(lambda: {s: Counter() for s in seasons})
    for c in CUR['contracts']:
        for s in c['seasons']:
            if s['season'] not in seasons or not s['cap_hit'] or s['two_way']:
                continue
            k = 'dead_money' if s['dead_money'] else f"{s['option']}_option" if s.get('option') in ('player', 'team') else 'committed'
            by[c['team']][s['season']][k] += s['cap_hit']
    out = {}
    for team, ss in sorted(by.items()):
        out[team] = []
        for s in seasons:
            ln, c = lines(s), ss[s]
            total = c['committed'] + c['dead_money']           # options not yet exercised are shown apart
            with_opts = total + c['player_option'] + c['team_option']
            out[team].append({'season': s, 'committed': c['committed'], 'dead_money': c['dead_money'],
                              'player_options': c['player_option'], 'team_options': c['team_option'],
                              'total': total, 'total_with_options': with_opts, 'lines': ln,
                              'cap_space': max(ln['cap'] - total, 0) if ln.get('cap') else None,
                              'over_tax_by': (total - ln['tax']) if ln.get('tax') and total > ln['tax'] else 0 if ln.get('tax') else None,
                              'status': status_of(total, ln), 'status_with_options': status_of(with_opts, ln),
                              'note': 'commitments on file only: cap holds, unsigned draft picks and future signings are not '
                                      'counted (full cap sheets come later)'})
    return out


def main():
    free = shutil.disk_usage(os.path.expanduser('~')).free / 1e9
    if free < 5:
        sys.exit(f'STOPPED: {free:.1f} GB free')
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        import build_tab as T
    os.makedirs(OUT, exist_ok=True)
    ap = apron_status()
    json.dump({'note': 'Each team-season\'s cap line in NBA GM Savant\'s five values (salary_slots.APRON_STATUS).',
               'teams': ap}, open(os.path.join(OUT, 'apron_status.json'), 'w'), indent=0)
    rows, n = control(T)
    json.dump({'note': __doc__.split('control.json.gz')[1].split('cap_outlook.json')[0].strip(), 'rows': rows},
              gzip.open(os.path.join(OUT, 'control.json.gz'), 'wt'))
    co = cap_outlook()
    json.dump({'as_of': CUR.get('as_of'), 'teams': co}, open(os.path.join(OUT, 'cap_outlook.json'), 'w'), indent=0)
    cov = coverage()
    json.dump({'note': 'team-seasons with complete salary coverage (Module 3)', 'complete': sorted(k for k, v in cov.items() if v),
               'partial': sorted(k for k, v in cov.items() if not v)}, open(os.path.join(OUT, 'coverage.json'), 'w'), indent=0)
    print('apron status:', dict(Counter(v['label'] for v in ap.values())))
    print('control rows:', len(rows), dict(n))
    print('cap outlook teams:', len(co), '| 2027-28 lines:', co[next(iter(co))][1]['lines'].get('status'))
    print('coverage: complete', sum(cov.values()), 'of', len(cov))


if __name__ == '__main__':
    main()
