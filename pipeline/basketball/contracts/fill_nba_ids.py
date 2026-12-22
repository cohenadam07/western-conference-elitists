"""fill_nba_ids.py: rewrite the salary history's NBA ids from the rows on file, and nothing else (B375).

A full build_history.py run needs two source caches that are on no disk (B70, as fill_tax_bills.py explains). The ids
come last in it and rest only on the finished rows, Basketball-Reference's season totals (GM Savant's facts), and
season_teams.json, so they are recomputed here from the rows on file by the same function (build_history.nba_ids). A row that changes hands
also changes how many of a team's players have a salary, so those counts in team_payroll_history.json (coverage, its share
and the dead-money count) are rewritten too, by build_history.coverage_fields. No dollar figure moves. Then run
fill_season_end.py: a row's id is named in tax_adjustments.

    python3 fill_nba_ids.py           fill, and list every row whose id changed (name, season, team, old id, new id)
    python3 fill_nba_ids.py --check   exit 1 if any row or count differs from what the code gives, or a salary over the minimum
                                      has no id and is not listed in data/unlinked_salaries.json
"""
import argparse
import copy
import json
import os
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FILE = os.path.join(HERE, 'data', 'salaries_history.json')
PAYROLL = os.path.join(HERE, 'data', 'team_payroll_history.json')


def counts(B, rows, played, teams):
    """{team-season: {field: (on file, computed)}} where a coverage field differs from the rows."""
    by, roster, sal, out = defaultdict(list), defaultdict(set), B.salaried(rows), {}
    for r in rows:
        by[(r['season'], r['team'])].append(r)
    for b, st in played.items():
        for k in st:
            roster[k].add(b)
    for k, t in teams.items():
        at = tuple(k.split('|'))
        new = B.coverage_fields(at[0], by.get(at, []), roster.get(at, set()), sal)
        d = {f: (t.get(f), v) for f, v in new.items() if t.get(f) != v}
        if d:
            out[k] = d
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    import build_history as B
    doc = json.load(open(FILE))
    old = doc['rows']
    rows = copy.deepcopy(old)
    cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))['contracts']
    played = B.played_seasons()
    how = B.nba_ids(rows, cur, played)
    if len(rows) != len(old):
        raise SystemExit(f'{len(old)} rows on file, {len(rows)} after matching: nothing written')
    moved = [(o, r) for o, r in zip(old, rows) if (o['nba_id'], o['br_id']) != (r['nba_id'], r['br_id'])]
    for o, r in moved:
        print('\t'.join(str(x) for x in (r['player'], r['season'], r['team'], o['br_id'], r['br_id'], o['nba_id'], r['nba_id'],
                                         r['cap_hit'], 'dead money' if r.get('dead_money') else '', how[r['br_id']])))
    print(f'{len(moved)} rows, {len({r["br_id"] for _, r in moved})} players')
    B.ids_gate(rows)
    pay = json.load(open(PAYROLL))
    off = counts(B, rows, played, pay['teams'])
    for k, d in sorted(off.items()):
        print(k + ': ' + ', '.join(f'{f} {x} -> {y}' for f, (x, y) in d.items()))
    print(f'{len(off)} team-seasons with other counts')
    if a.check:
        return 1 if moved or off else 0
    for k, d in off.items():
        pay['teams'][k].update({f: y for f, (_, y) in d.items()})
    json.dump(pay, open(PAYROLL + '.tmp', 'w'))
    os.replace(PAYROLL + '.tmp', PAYROLL)
    doc['rows'] = rows
    json.dump(doc, open(FILE + '.tmp', 'w'))
    os.replace(FILE + '.tmp', FILE)
    return 0


if __name__ == '__main__':
    sys.exit(main())
