"""fill_nba_ids.py: rewrite the salary history's NBA ids from the rows on file, and nothing else (B375).

A full build_history.py run needs two source caches that are on no disk (B70, as fill_tax_bills.py explains). The ids
come last in it and rest only on the finished rows, Basketball-Reference's season totals (GM Savant's facts), and
season_teams.json, so they are recomputed here from the rows on file by the same function (build_history.nba_ids).

    python3 fill_nba_ids.py           fill, and list every row whose id changed (name, season, team, old id, new id)
    python3 fill_nba_ids.py --check   exit 1 if any row differs from what the code gives, or a salary over the minimum
                                      has no id and is not listed in data/unlinked_salaries.json
"""
import argparse
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FILE = os.path.join(HERE, 'data', 'salaries_history.json')


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    import build_history as B
    doc = json.load(open(FILE))
    old = doc['rows']
    rows = copy.deepcopy(old)
    cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))['contracts']
    how = B.nba_ids(rows, cur, B.played_seasons())
    if len(rows) != len(old):
        raise SystemExit(f'{len(old)} rows on file, {len(rows)} after matching: nothing written')
    moved = [(o, r) for o, r in zip(old, rows) if (o['nba_id'], o['br_id']) != (r['nba_id'], r['br_id'])]
    for o, r in moved:
        print('\t'.join(str(x) for x in (r['player'], r['season'], r['team'], o['br_id'], r['br_id'], o['nba_id'], r['nba_id'],
                                         r['cap_hit'], 'dead money' if r.get('dead_money') else '', how[r['br_id']])))
    print(f'{len(moved)} rows, {len({r["br_id"] for _, r in moved})} players')
    B.ids_gate(rows)
    if a.check:
        return 1 if moved else 0
    doc['rows'] = rows
    json.dump(doc, open(FILE + '.tmp', 'w'))
    os.replace(FILE + '.tmp', FILE)
    return 0


if __name__ == '__main__':
    sys.exit(main())
