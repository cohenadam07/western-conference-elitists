"""fill_coverage.py — keep the published rows' coverage, B99's links and the reported bills in step with build_history's
rules, and nothing else (B99).

GM Savant shows a team-season's payroll and tax bill only when every man who played for it has a salary on file that
season (build_history.coverage_of; gm_feed's coverage.json). In December 2026, 58 finished team-seasons from 2011-12 on
missed by one or two men, though their Team Salary was already right in most: a salary Bender filed under a spelling
that never linked (A), a two-way player Basketball-Reference lists at $0 (B), a two-way deal running on into the next
season (C). build_history.py now handles all three (link_names, two_way_held) and gives the NBA ids a looser name key
(nba_ids), but it cannot be rerun: its two source caches are on no disk (B70), as fill_tax_bills.py explains. So this
applies the same functions to the rows already on file:

  data/salaries_history.json       a linked name row's br_id, player and detail.name_link; every row's nba_id
  data/team_payroll_history.json   the coverage fields (coverage_of: players_with_salary, roster,
                                   two_way_players_no_figure, roster_share_with_salary, coverage, coverage_reason,
                                   coverage_missing, dead_money_rows) and the reported_* fields (reported_fields; a
                                   bill added to reported_taxpayers.json; fill_tax_bills.py then writes tax_bill)
  data/gm_feed/coverage.json       from those rows, as gm_feed.py writes it

Every other field is left as it was. The men a season is still short of (D: a salary on no source) are named in
coverage_reason; nothing is estimated. Like fill_season_end.py, the result depends on GM Savant's ledger and totals
(gm_path), so a ledger correction can move it: --check says so.

Run Dec 10 2026: 22 name rows linked (A), 45 team-seasons made complete (42 of the 58 from 2011-12, and CHI 2006-07,
BKN and POR 2010-11); 16 of the 58 stay left out, short of 19 player-seasons with no salary on any source (D). 45 of the 152
Basketball-Reference ids with no NBA id took one (236 salary rows); 31 are namesakes, 75 have no NBA id under that name
in nba_api's offline list (most never played a game), one is held by a namesake (the second Marcus Thornton).
After a change, run in this order: fill_coverage.py, fill_tax_bills.py (the bill from reported_bill), then
fill_season_end.py (a linked row's id is named in tax_adjustments: 2009-10 POR, Jeff Ayres).

    python3 fill_coverage.py           fill, and say what changed
    python3 fill_coverage.py --check   exit 1 if any row is off the rules, a left-out season has no reason, or a name
                                       row sits where its name matches one man with no salary (a standing check)
"""
import argparse
import copy
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
DATA = os.path.join(HERE, 'data')
SALARIES = os.path.join(DATA, 'salaries_history.json')
PAYROLL = os.path.join(DATA, 'team_payroll_history.json')
REPORTED = os.path.join(DATA, 'reported_taxpayers.json')
COVERAGE = os.path.join(DATA, 'gm_feed', 'coverage.json')
COVERAGE_FIELDS = ('players_with_salary', 'roster', 'two_way_players_no_figure', 'roster_share_with_salary', 'coverage',
                   'coverage_reason', 'coverage_missing', 'dead_money_rows')
REPORTED_FIELDS = ('reported_taxpayer', 'reported_bill', 'reported_source')
FIELDS = COVERAGE_FIELDS + REPORTED_FIELDS
AFTER = {'coverage_reason': 'coverage', 'coverage_missing': 'coverage_reason'}    # new fields go where a rebuild puts them
ROW_KEYS = ('br_id', 'player', 'nba_id')


def computed(rows, teams):
    """(the salary rows with B99's links and NBA ids, [(row, br_id)] links made, {"season|team": FIELDS}) by
    build_history's own functions, on copies (nothing on file is touched)."""
    import build_history as B
    rows = copy.deepcopy(rows)
    roster, names, _, minutes = B.rosters()
    links = B.link_names(rows, roster, names)
    n = len(rows)
    B.nba_ids(rows, None)
    if len(rows) != n:
        raise SystemExit(f'nba_ids merged {n - len(rows)} salary rows (one_id): not the rows it wrote; nothing written')
    by, any_sal = defaultdict(list), set()
    for r in rows:
        by[(r['season'], r['team'])].append(r)
        if r['cap_hit']:
            any_sal.add((r['br_id'], r['season']))
    held = B.two_way_held(rows)
    rep = json.load(open(REPORTED))['seasons']
    out = {}
    for key in teams:
        s, f = key.split('|')
        out[key] = {**B.coverage_of(s, f, by.get((s, f), []), roster.get((s, f), set()), any_sal, held, names, minutes),
                    **B.reported_fields(rep.get(s, {}), f)}
    return rows, links, out


def fill_rows(teams, new):
    """The payroll rows with FIELDS from new: key order kept, a field new to a row inserted after AFTER's field."""
    gap = sorted((k, f) for k, row in teams.items() for f in FIELDS if f not in row and f not in AFTER)
    if gap or set(teams) != set(new):
        raise SystemExit(f'payroll rows are not what build_history.py writes ({gap[:3]}): nothing written')
    out = {}
    for key, row in teams.items():
        r = {}
        for k, v in row.items():
            if k in AFTER:
                continue                         # written right after coverage, below
            r[k] = new[key][k] if k in FIELDS else v
            if k == 'coverage':
                r['coverage_reason'] = new[key]['coverage_reason']
                r['coverage_missing'] = new[key]['coverage_missing']
        out[key] = r
    return out


def name_rows_left(rows):
    """[text] for each name row (a salary Bender filed under a spelling no pass linked) in a team-season where its loose
    name key (build_history.loose_name) or the link rule's surname test finds exactly one man who played for the team,
    is not a two-way player with no figure, and has no salary on file that season: a link the rules should have made.
    From LINK_FROM, the seasons the link rule covers (see build_history.LINK_FROM for why not before)."""
    import build_history as B
    roster, names, _, _ = B.rosters()
    sal = {(r['br_id'], r['season']) for r in rows if r['cap_hit']}
    held = B.two_way_held(rows)
    tw = B.two_way_set()
    out = []
    for r in rows:
        s, f = r['season'], r['team']
        if not str(r['br_id']).startswith('name:') or not r['cap_hit'] or s < B.LINK_FROM:
            continue
        nm = r['br_id'][5:]
        miss = [b for b in roster.get((s, f), ()) if (b, s) not in sal and (b, s) not in tw and (b, s, f) not in held]
        hit = [b for b in miss if B.loose_name(nm) == B.loose_name(names.get(b)) or B.same_surname(nm, names.get(b) or '')]
        if len(hit) == 1:
            out.append(f"{s}|{f}: salary row {r['br_id']!r} (${r['cap_hit']:,}) and {names.get(hit[0])} ({hit[0]}), who played "
                       f'with no salary on file')
    return out


def problems(rows, teams, cov_doc):
    """Every way the files on disk are off the rules: [text]."""
    import gm_feed
    new_rows, links, new = computed(rows, teams)
    bad = []
    for r, b in links:
        bad.append(f"{r['season']}|{r['team']}: name row {r['detail']['name_link']['as_written']!r} links to {b} by the rule")
    for a, b in zip(rows, new_rows):
        if a['br_id'] == b['br_id'] and any(a.get(k) != b.get(k) for k in ROW_KEYS):
            bad.append(f"{a['season']}|{a['team']} {a['br_id']}: nba_id {a.get('nba_id')!r}, the rule gives {b.get('nba_id')!r}")
    for k, row in teams.items():
        off = [f for f in FIELDS if f not in row or json.dumps(row[f]) != json.dumps(new[k][f])]
        if off:
            bad.append(f'{k}: {", ".join(off)} differ from the rule')
        if row.get('coverage') != 'complete' and not row.get('coverage_reason'):
            bad.append(f'{k}: left out ({row.get("coverage")}) with no coverage_reason')
    want = gm_feed.coverage_doc(gm_feed.coverage(teams))
    if cov_doc != want:
        bad.append('gm_feed/coverage.json does not match the payroll rows (fill_coverage.py or gm_feed.py writes it)')
    bad += name_rows_left(rows)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    sal_doc = json.load(open(SALARIES))
    pay_doc = json.load(open(PAYROLL))
    cov_doc = json.load(open(COVERAGE))
    if a.check:
        bad = problems(sal_doc['rows'], pay_doc['teams'], cov_doc)
        print('\n'.join(bad[:20]) + (f'\n... {len(bad)} in all' if len(bad) > 20 else '') if bad else
              f'coverage: all {len(pay_doc["teams"])} team-seasons and {len(sal_doc["rows"])} salary rows follow the rules')
        return 1 if bad else 0
    import gm_feed
    new_rows, links, new = computed(sal_doc['rows'], pay_doc['teams'])
    ids_before = {r['br_id'] for r in sal_doc['rows'] if r.get('nba_id') is not None}
    flips = sorted(k for k, row in pay_doc['teams'].items() if row.get('coverage') != new[k]['coverage'])
    sal_doc['rows'] = new_rows
    tmp = SALARIES + '.tmp'
    json.dump(sal_doc, open(tmp, 'w'))                       # json.dump's defaults, as build_history.main writes it
    os.replace(tmp, SALARIES)
    pay_doc['teams'] = fill_rows(pay_doc['teams'], new)
    tmp = PAYROLL + '.tmp'
    json.dump(pay_doc, open(tmp, 'w'))                       # as build_history.team_seasons writes it
    os.replace(tmp, PAYROLL)
    tmp = COVERAGE + '.tmp'
    json.dump(gm_feed.coverage_doc(gm_feed.coverage(pay_doc['teams'])), open(tmp, 'w'), indent=0)    # as gm_feed.py does
    os.replace(tmp, COVERAGE)
    ids_after = {r['br_id'] for r in new_rows if r.get('nba_id') is not None}
    print(f'name rows linked: {len(links)}; Basketball-Reference ids given an NBA id: {len(ids_after - ids_before)}; '
          f'coverage changed: {len(flips)} (' + ', '.join(f"{k} {new[k]['coverage']}" for k in flips[:30]) + ')')
    print('coverage now:', dict(Counter(r['coverage'] for r in pay_doc['teams'].values())))
    return 0


if __name__ == '__main__':
    sys.exit(main())
