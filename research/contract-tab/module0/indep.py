"""Whole-league BR team salaries vs Bender, per season: exact agreement, and the shape of disagreements."""
import json
import sys
from collections import Counter

import bender
import test40

BT = json.load(open('brteam.json'))
CODE = {'bender'}


def compare(season):
    code = {bender.season(f): f for f in bender.FILES}.get(season)
    if not code or season not in BT:
        return None
    Bd = bender.parse(code, test40.norm)
    br = [(test40.norm(r['name']), r['salary'], t) for t, v in BT[season].items() for r in v['rows']]
    c = Counter()
    diffs = []
    for n, sal, t in br:
        rows = Bd.get(n)
        if not rows:
            c['BR only'] += 1
            continue
        if any(x['salary'] == sal for x in rows):
            c['exact'] += 1
        elif any(abs(x['salary'] - sal) <= 1000 for x in rows):
            c['within $1,000'] += 1
            diffs.append((n, t, sal, [x['salary'] for x in rows]))
        else:
            c['differ'] += 1
            diffs.append((n, t, sal, [x['salary'] for x in rows]))
    brn = {n for n, _, _ in br}
    c['Bender only'] = sum(1 for n in Bd if n not in brn)
    # Bender's round figures (multiples of 1,000) carried into BR?
    matched = [(n, sal) for n, sal, _ in br if any(x['salary'] == sal for x in Bd.get(n, []))]
    c['exact & round to $1,000'] = sum(1 for _, s in matched if s % 1000 == 0)
    return c, diffs


if __name__ == '__main__':
    for s in sys.argv[1:]:
        r = compare(s)
        if not r:
            print(s, 'no data'); continue
        c, d = r
        both = c['exact'] + c['within $1,000'] + c['differ']
        print(s, dict(c), f"exact share of matched names: {c['exact']/both:.1%}" if both else '')
        for x in d[:8]:
            print('   ', x)
