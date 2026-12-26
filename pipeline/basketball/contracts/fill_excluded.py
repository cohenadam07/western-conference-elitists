"""fill_excluded.py: mark the salaries the league took off a team's books (build_history.CAREER_ENDING) in the rows on file, and
rewrite team_salary_listed (the plain sum of the rows that count) from the rows, and nothing else (B515).

A full build_history.py run needs two source caches that are on no disk (B70, as fill_tax_bills.py explains), so a grant added to
CAREER_ENDING is written into the rows here, by the same function, in the place a rebuild writes it. Three older totals left behind by corrected rows (IND 2003-04, POR 2009-10,
DET 2010-11) were caught up with them. Then run
fill_season_end.py: Team Salary and the tax fields follow from the rows.

    python3 fill_excluded.py           fill, and list every row marked
    python3 fill_excluded.py --check   exit 1 if any row or total differs from what the code gives
"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
FILE = os.path.join(HERE, 'data', 'salaries_history.json')
PAYROLL = os.path.join(HERE, 'data', 'team_payroll_history.json')
LAST = ('team_code', 'team_name', 'dead_money', 'reason', 'nba_id')      # what a rebuild writes after the two fields


def marked(B, row):
    """The row as a rebuild writes it."""
    r = copy.deepcopy(row)
    B.career_ending(r, r['cap_hit'])
    if not r.get('excluded'):
        return r
    d = r['detail']
    if 'dead_money' in d:
        d['dead_money'] = d.pop('dead_money')
    B.reasons([r])
    for k in LAST:
        if k in r:
            r[k] = r.pop(k)
    return r


def listed(rows):
    out = {}
    for r in rows:
        k = f"{r['season']}|{r['team']}"
        out[k] = out.get(k, 0) + (0 if r.get('amnesty') or r.get('excluded') else r['cap_hit'] or 0)
    return out


def main(argv=None):
    check = '--check' in (sys.argv[1:] if argv is None else argv)
    import build_history as B
    doc, pay = json.load(open(FILE)), json.load(open(PAYROLL))
    rows = [marked(B, r) if (r['br_id'], r['team']) in B.CAREER_ENDING else r for r in doc['rows']]
    moved = [(o, r) for o, r in zip(doc['rows'], rows) if json.dumps(o) != json.dumps(r)]
    sums = listed(rows)
    off = [(k, t['team_salary_listed'], sums.get(k, 0)) for k, t in pay['teams'].items() if t['team_salary_listed'] != sums.get(k, 0)]
    for _, r in moved:
        print('off the books:', r['player'], r['season'], r['team'], r['cap_hit'])
    for k, a, b in off:
        print('listed payroll:', k, a, '->', b)
    if check:
        return 1 if moved or off else 0
    doc['rows'] = rows
    for k, _, b in off:
        pay['teams'][k]['team_salary_listed'] = b
    json.dump(doc, open(FILE, 'w'))
    json.dump(pay, open(PAYROLL, 'w'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
