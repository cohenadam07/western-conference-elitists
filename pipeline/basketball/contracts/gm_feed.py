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
import datetime as dt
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
TEAMS27 = json.load(open(os.path.join(DATA, 'team_payroll_2026_27.json')))['teams']
PROJ = json.load(open(os.path.join(DATA, 'cap_projections.json')))['seasons']
CUR = json.load(open(os.path.join(DATA, 'contracts_current.json')))
YOC = json.load(gzip.open(os.path.join(DATA, 'years_of_control.json.gz')))
SEASON = '2026-27'
import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
GM_OUT = gm_path.out()
LAST_DONE = '2025-26'
FIRST = '1979-80'          # GM Savant's first season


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


def max_term(s):
    """The longest contract any agreement in force for a signing in season s allows, counted from the signing season
    (Art. IX s.1-2 of each), with its rules; None before 1995-96 (we hold no earlier text; Magic Johnson's 1981 Lakers
    contract ran 25 years). A season two agreements could govern takes the longer: 7 through 2005-06, 6 after."""
    y = int(s[:4])
    if y < 1995:
        return None, []
    if y <= 2005:
        return 7, ['max_term_1995', 'max_term_1999'] if y < 2005 else ['max_term_1999', 'max_term_2005']
    return 6, ['max_term_2005', 'max_term_2011', 'max_term_2017', 'max_term_2023']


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
    paid_by = defaultdict(list)
    for x in paid:
        paid_by[x[0]].append(x)
    # every contract and the seasons it owns: gm_contracts.build, the one place that decides (1.2.0). Until then this
    # feed grew its own chain of seasons from each row, and ran past a player's next signing with another team (Tre Jones,
    # SAS, July 2023: 3 seasons, through his 2025-26 in Chicago; it was 2).
    import gm_contracts as GC
    CON = GC.build(T)
    BLD = GC._B
    owned = {b: {x['season'] for c in cs for x in c['seasons']} for b, cs in CON.items()}
    days = lambda d: dt.date.fromisoformat(d).toordinal()

    def in_force(b, t, s, date):
        """The contract a row (a team holding him on a date, season s) speaks of, and the seasons of it from s: [(season,
        team that paid it)]. A draft row counts the deal he then signed; a short deal before the contract he signed later
        that season counts that season only."""
        drafted = any(e['kind'] == 'drafted' for e in BLD.events.get(b, []))
        for i, c in enumerate(CON.get(b, [])):
            x = next((x for x in c['seasons'] if x['season'] == s), None)
            # (a season can be filed under the team that traded him that season: Baron Davis, 2004-05, filed under New Orleans)
            if not x or not (x['team'] == t or BLD.path(b, t, x['team'], date, f'{int(s[:4]) + 1}-06-30')
                             or BLD.path(b, x['team'], t, BLD.opener(s) if s >= '1979-80' else date, date)):
                continue
            rest = [(y['season'], y['team']) for y in c['seasons'] if y['season'] >= s]
            if c['kind'] not in ('rookie scale', 'draft rights', 'inferred') and not (i == 0 and drafted) and days(c['date']) > days(date) + 10:
                if BLD.opener(s) <= date <= BLD.end(s):
                    return c, rest[:1]
                continue
            return c, rest
        return None, []

    def ahead(b, t, date, c):
        """Contracts after c already signed by the date (an extension that has not started)."""
        cs = CON.get(b, [])
        i = cs.index(c)
        out, prev = [], c
        for n in cs[i + 1:]:
            if n['date'] > date or n['kind'] != 'extension' or n['start'] != nxt(prev['seasons'][-1]['season']):
                break
            out.append(n)
            prev = n
        return out

    cols = YOC['columns']
    rows, n = [], Counter()
    for raw in YOC['rows']:
        r = dict(zip(cols, raw)) if isinstance(raw, list) else raw
        b, t, s, left = r['br_id'], r['team'], r['season'], r['seasons_left_with_salary']
        if s < FIRST:
            # dated before GM Savant's first season (the 1979 draft and offseason: there are no 1978-79 games to file
            # it by, so it fell in 1978-79): it governs 1979-80 on (Magic Johnson, LAL, June 25, 1979)
            s = FIRST
        con, seq = in_force(b, t, s, r['date'])
        left = len(seq)
        too_long = None
        if con and con['end_unknown']:
            # salaries run longer than any one contract could: a signing between them is not on file, so where this
            # contract ends is not known (Tim Duncan, SAS, 2000-01 to 2009-10, salaries rising smoothly through his
            # unrecorded 2003 re-signing). Not available, not a guess at the split.
            mx_rules = max_term(s)[1]
            too_long = f'salaries run past the longest contract the CBA allowed from {con["start"]} ' \
                       f'({", ".join(RULES[i]["section"] + " " + RULES[i]["cba"] for i in mx_rules)}); the signing between them is not on file'
        through = nxt(s, left - 1) if left else None
        after = nxt(through) if through else s                       # the season that shows the contract ended
        # unknown only where that season shows him on the team with no salary on file (Adam, Nov 25: the looser rule)
        t1 = seq[left - 1][1] if left else t                         # the team that paid its last season
        # (a contract on file for that season, under the team he ended it with, says this one had ended: Blake Griffin, LAC, whose
        # 2017-18 is filed under Detroit and is his next contract's)
        unknown = after <= LAST_DONE and (after, t1) in played.get(b, set()) and (b, after, t1) not in paid and after not in owned.get(b, ())
        traded = None
        if unknown and (b, after) in paid_any:
            # traded during that season: the salary history files a season under the team he ended it with, so his
            # contract ran with this team until the trade (James Wiseman, GSW to DET, Feb 2023)
            y0, y1 = f'{after[:4]}-07-01', f'{int(after[:4]) + 1}-06-30'
            traded = next((e['date'] for e in T.LEDGER.get(b, []) if e['kind'] == 'trade' and tm(e['from']) == t1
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
            if ra and rk and rk[0] == through and rk[1] == t1 and (ra != 'rfa_1999' or rk[2] >= 1995):
                rights = {'route': 'end of his rookie-scale contract', 'rules': cite([ra])}
            elif rb and served <= 3 and (rb != 'rfa_1999' or min(T.yos_seasons(b) or ['9999']) >= '1998-99'):
                rights = {'route': f'{served} years of service at the end of his contract', 'rules': cite([rb])}
            if rights:
                rights['label'] = 'eligible for restricted free agency'
                rights['condition'] = 'restricted only if his team made him a qualifying offer, which is not known'
        # draft rights he had not signed on (Hot Rod Williams, CLE, 1985): no contract yet, so the ten-season rule (Adam, Nov 29)
        first = min([x for x, _ in played.get(b, set())] + [x[1] for x in paid_by.get(b, [])] or ['9999'])
        rights_only = not left and first > s and not any(e['kind'] in ('sign', 're-sign') and e['date'] <= r['date'] for e in T.LEDGER.get(b, [])) \
            and any(e['kind'] == 'drafted' and e['date'] <= r['date'] for e in T.LEDGER.get(b, []))
        n['unsigned draft rights'] += rights_only
        status = 'not available' if missing or too_long or rights_only else 'available'
        n['longer than the maximum term'] += bool(too_long)
        n[status] += 1
        n['rights eligible'] += bool(rights)
        rows.append({'br_id': b, 'team': t, 'date': r['date'], 'season': s, 'seasons_under_contract': left,
                     'through': through, 'teams': [u for _, u in seq[:left]], 'traded_during_last': traded, 'two_way_from': two_way, 'rights_after': rights, 'status': status,
                     'unsigned_rights': rights_only or None,
                     'unknown_because': f'{missing[0]}: on the team with no salary on file' if missing else too_long or ('draft rights, not signed' if rights_only else None)})
    # a row for every contract no row speaks of: an extension (and, on every later row of the contract it follows, the
    # extension already signed), and a contract the salaries show that has no signing on file. Never before the team's
    # first row: that would invent a tenure.
    have = {(r['br_id'], r['team'], r['season'], r['date']) for r in rows}
    first = {}
    for r in rows:
        k = (r['br_id'], r['team'])
        first[k] = min(first.get(k, '9999'), r['date'])
    added = 0

    def add(b, t, date, c, why):
        nonlocal added
        s1 = c['start']
        if (b, t, s1, date) in have:
            return
        seq = [(x['season'], x['team']) for x in c['seasons']]
        aft, t1 = nxt(seq[-1][0]), seq[-1][1]
        gap = aft <= LAST_DONE and (aft, t1) in played.get(b, set()) and (b, aft, t1) not in paid and aft not in owned.get(b, ())
        mx_rules = max_term(s1)[1]
        bad = f'salaries run past the longest contract the CBA allowed from {s1} ({", ".join(RULES[i]["section"] + " " + RULES[i]["cba"] for i in mx_rules)}); ' \
              'the signing between them is not on file' if c['end_unknown'] else f'{aft}: on the team with no salary on file' if gap else None
        rows.append({'br_id': b, 'team': t, 'date': date, 'season': s1, 'seasons_under_contract': len(seq), 'through': seq[-1][0],
                     'teams': [u for _, u in seq], 'traded_during_last': None, 'two_way_from': None, 'rights_after': None,
                     'status': 'not available' if bad else 'available', 'unknown_because': bad, 'unsigned_rights': None, 'event': why})
        have.add((b, t, s1, date))
        added += 1
    spoken = set()
    for r in list(rows):
        c, _ = in_force(r['br_id'], r['team'], r['season'], r['date'])
        if not c:
            continue
        if r['season'] <= c['start']:
            spoken.add((id(c), r['team']))
        for n_ in ahead(r['br_id'], r['team'], r['date'], c):
            spoken.add((id(n_), r['team']))
            add(r['br_id'], r['team'], r['date'], n_, 'extension already signed')
    for b, cs in CON.items():
        for c in cs:
            if c['kind'] in ('10-day', 'two-way') or not c['date']:
                continue
            t = c['team'] if c['kind'] == 'extension' else c['seasons'][0]['team']
            if c['kind'] != 'extension' and (id(c), t) in spoken:       # (a later team's row does not speak for the team that signed it)
                continue
            if c['start'] >= FIRST and c['date'] > first.get((b, t), '9999'):
                add(b, t, c['date'], c, 'extension (GM Savant record)' if c['kind'] == 'extension' else 'new contract (inferred from the salaries)')
    rows.sort(key=lambda r: (r['br_id'], r['team'], r['date'], r['season']))
    n['contract rows added'] = added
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


def at_least(status):
    """The least a team with a salary still to come can be: over a line it is already over, or not settled yet."""
    return None if status is None else 'not settled yet' if status == 'under the cap' else status if status == 'over the second apron' else 'at least ' + status


def cap_outlook(T):
    seasons = [SEASON, nxt(SEASON), nxt(SEASON, 2)]
    by = defaultdict(lambda: {s: Counter() for s in seasons})
    for c in CUR['contracts']:
        status = {y['season']: y['option_status'] for y in T.year_rows(c)}
        for s in c['seasons']:
            if s['season'] not in seasons or not s['cap_hit'] or s['two_way']:
                continue
            # an option already picked up is committed (the season in progress, or past its deadline: build_tab's own status)
            k = 'dead_money' if s['dead_money'] else 'committed' if s.get('option') not in ('player', 'team') \
                or str(status.get(s['season']) or '').startswith('exercised') else f"{s['option']}_option"
            by[c['team']][s['season']][k] += s['cap_hit']
    out = {}
    for team, ss in sorted(by.items()):
        out[team] = []
        for s in seasons:
            ln, c = lines(s), ss[s]
            total = c['committed'] + c['dead_money']           # options not yet exercised are shown apart
            with_opts = total + c['player_option'] + c['team_option']
            gone = TEAMS27[team]['missing'] if s == SEASON and not TEAMS27[team].get('complete', True) else None
            if gone:                 # a listed player has no salary: no total, no line and no space (complete.py)
                kinds = {x.get('kind') for x in gone}
                out[team].append({'season': s, 'incomplete': True, 'missing': [{k: x.get(k) for k in ('player', 'short', 'reason', 'since')} for x in gone],
                                  # what is on file, and which of the two columns still lacks someone: always read as "at least"
                                  'committed': c['committed'], 'dead_money': c['dead_money'], 'at_least': total,
                                  'partial': [k for k, n in (('committed', kinds - {'left'}), ('dead_money', kinds & {'left'})) if n],
                                  'player_options': c['player_option'], 'team_options': c['team_option'],
                                  'total': None, 'total_with_options': None, 'lines': ln, 'cap_space': None, 'over_tax_by': None,
                                  'status': at_least(status_of(total, ln)), 'status_with_options': at_least(status_of(with_opts, ln)),
                                  'note': 'commitments on file only: cap holds, unsigned draft picks and future signings are not '
                                          'counted (full cap sheets come later)'})
                continue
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
    co = cap_outlook(T)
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
