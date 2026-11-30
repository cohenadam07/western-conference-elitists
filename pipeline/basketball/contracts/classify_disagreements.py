"""classify_disagreements.py — why do sources disagree on a season's salary? (start of Module 1, Adam's ask)

Sample: the 40 hard cases of Module 0 (results.json) and 60 players drawn at random (sample60.json), all
read from the cache. Each pair of sources (ESPN, Basketball-Reference, Patricia Bender) that both carry a
player-season and differ is given the FIRST cause below that explains it, each test mechanical:

  team_split      a source has more than one row (traded or waived: BR adds dead money) and the other
                  source's figure equals one of those rows
  rounding        within $1,000
  year_shift      one source's figure equals the other's figure for the next or previous season (a season
                  filed under the wrong year); the odd one out of three sources is the one in error
  lockout_paid    1998-99 or 2011-12, and one figure equals Bender's "paid" (lockout-reduced) figure
  minimum_cap     one figure is the player's minimum for that season and the other is the two-years-of-service
                  minimum (a one-year minimum deal: cash vs cap hit, CBA Art. VII s.3(f) / Art. IV s.6(h))
  rookie_scale    one figure is exactly 80/100/120% of his rookie scale amount and the other is not
  average         one figure equals the average of the other source's figures over 2-6 consecutive seasons
  small_gap       under 15%: consistent with likely/unlikely bonuses or cap hit vs cash; not provable here
  conflict        none of the above

    python3 classify_disagreements.py      (reads ~/Basketball-Savant/contracts_work/*.json)
"""
import json
import os
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.expanduser('~/Basketball-Savant/contracts_work')
sys.path.insert(0, os.path.join(HERE, '..', '..', '..', 'research', 'contract-tab', 'module0'))
os.environ.setdefault('GM_CACHE', os.path.expanduser('~/Basketball-Savant/cache_contracts'))
import bender  # noqa: E402
import test40  # noqa: E402

import sys as _sys  # noqa: E402
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm_path  # noqa: E402
ASSETS = gm_path.out('ledger_assets.json')
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
ALIAS = {'poeltja01': ['jakob poeltl'], 'joneshe01': ['herb jones'], 'hollaro01': ['ron holland'], 'olajuha01': ['akeem olajuwon']}


def adj(s, k):
    y = int(s[:4]) + k
    return f'{y}-{str(y + 1)[2:]}'


def load():
    R = json.load(open(os.path.join(WORK, 'results.json')))
    S = json.load(open(os.path.join(WORK, 'sample60.json')))
    for v in R.values():
        v['group'] = 'hard cases'
    for v in S.values():
        v['group'] = 'random'
    return {**R, **S}


def bender_rows(B, brid, name, s, first):
    if s < first:                       # Jaren Jackson Jr. must not inherit his father's rows
        return []
    for n in [test40.norm(name)] + ALIAS.get(brid, []):
        if n in B.get(s, {}):
            return B[s][n]
    return []


def main():
    P = load()
    B = {bender.season(f): bender.parse(f, test40.norm) for f in bender.FILES}
    picks = {}
    for a in json.load(open(ASSETS)).values():
        if a.get('kind') == 'pick' and a.get('round') == 1 and a.get('became'):
            picks[a['became']] = (a['year'], a['overall'])
    counts = defaultdict(Counter)
    agree = defaultdict(Counter)
    examples = defaultdict(list)
    errors = Counter()
    for brid, p in P.items():
        br = p['br'].get('salaries', {})
        if not br and not p['espn']:
            continue
        first = min(list(br) + list(p['espn']) or ['9999'])
        series = {'espn': {s: [{'salary': e['salary']}] for s, e in p['espn'].items() if e.get('salary')},
                  'br': {s: rows for s, rows in br.items()},
                  'bender': {}}
        for s in B:
            rows = bender_rows(B, brid, p['name'], s, first)
            if rows:
                series['bender'][s] = rows
        one = {src: {s: rows[0]['salary'] for s, rows in d.items() if len(rows) == 1 and rows[0]['salary']} for src, d in series.items()}
        for a, b in (('espn', 'bender'), ('espn', 'br'), ('br', 'bender')):
            for s in sorted(set(series[a]) & set(series[b])):
                ra, rb = series[a][s], series[b][s]
                va = sum(x['salary'] or 0 for x in ra)
                vb = sum(x['salary'] or 0 for x in rb)
                if not va or not vb:
                    continue
                era = 'before 2016-17' if s < '2016' else '2016-17 on'
                if va == vb:
                    agree[(a, b, era, p['group'])]['same'] += 1
                    continue
                agree[(a, b, era, p['group'])]['differ'] += 1
                cause = classify(a, b, s, ra, rb, va, vb, one, series, brid, picks, TH)
                counts[(a, b, p['group'])][cause] += 1
                if cause == 'year_shift':
                    errors[odd_one_out(s, one, a, b)] += 1
                examples[cause].append(f"{p['name']} {s} {a}={va:,} {b}={vb:,}")
    print('AGREEMENT to the dollar, by pair and era (random sample | hard cases):')
    for (a, b, era, g), c in sorted(agree.items()):
        n = c['same'] + c['differ']
        print(f'  {a:>6} vs {b:<6} {era:15} {g:10} {c["same"]:4}/{n:<4} = {c["same"] / n:.0%}')
    print('\nCAUSES of disagreement:')
    for (a, b, g), c in sorted(counts.items()):
        tot = sum(c.values())
        print(f'  {a:>6} vs {b:<6} {g:10} n={tot:3}  ' + ', '.join(f'{k} {v} ({v / tot:.0%})' for k, v in c.most_common()))
    print('\nyear_shift: source judged in error (odd one out of three; "unclear" with two sources):', dict(errors))
    for k, v in examples.items():
        print(f'\n-- {k} ({len(v)})')
        for x in v[:6]:
            print('   ', x)
    json.dump({'agree': {'|'.join(k): v for k, v in agree.items()}, 'causes': {'|'.join(k): v for k, v in counts.items()},
               'examples': {k: v[:40] for k, v in examples.items()}, 'year_shift_errors': errors},
              open(os.path.join(WORK, 'disagreements.json'), 'w'), indent=1)


def near(x, y, tol=1000):
    return x is not None and y is not None and abs(x - y) <= tol


def classify(a, b, s, ra, rb, va, vb, one, series, brid, picks, th):
    if len(ra) > 1 or len(rb) > 1:
        rows = [x['salary'] for x in (ra if len(ra) > 1 else rb)]
        other = vb if len(ra) > 1 else va
        if any(near(other, r) for r in rows) or len(ra) > 1 or len(rb) > 1:
            return 'team_split'
    if near(va, vb):
        return 'rounding'
    for k in (-1, 1):
        if near(va, one[b].get(adj(s, k))) or near(vb, one[a].get(adj(s, k))):
            return 'year_shift'
    if s in ('1998-99', '2011-12'):
        paid = [x.get('paid') for x in (ra if a == 'bender' else rb if b == 'bender' else []) if x.get('paid')]
        if paid and (near(va, paid[0]) or near(vb, paid[0])):
            return 'lockout_paid'
    ms = (th.get(s, {}).get('minimum_scale') or {}).get('yos')
    if ms:
        mins = set(ms.values())
        two = ms.get('2')
        if (va in mins or vb in mins) and (near(va, two, 1) or near(vb, two, 1)):
            return 'minimum_cap'
    if brid in picks:
        d, pick = picks[brid]
        k = int(s[:4]) - d
        rs = (th.get(f'{d}-{str(d + 1)[2:]}', {}).get('rookie_scale') or {}).get('picks')
        if rs and 0 <= k <= 2 and str(pick) in {str(x) for x in rs}:
            base = (rs.get(str(pick)) or rs.get(pick))[k]
            hits = [any(near(v, round(base * q), 1) for q in (0.8, 1.0, 1.2)) for v in (va, vb)]
            if hits[0] != hits[1]:
                return 'rookie_scale'
    for x, other in ((va, b), (vb, a)):
        seq = one[other]
        for n in range(2, 7):
            for start in range(-n + 1, 1):
                ss = [adj(s, start + i) for i in range(n)]
                if all(t in seq for t in ss) and near(x, sum(seq[t] for t in ss) / n, 5000):
                    return 'average'
    if abs(va - vb) / max(va, vb) < 0.15:
        return 'small_gap'
    return 'conflict'


def odd_one_out(s, one, a, b):
    vals = {src: one[src].get(s) for src in ('espn', 'br', 'bender')}
    have = {k: v for k, v in vals.items() if v}
    if len(have) == 3:
        for k in have:
            rest = [v for kk, v in have.items() if kk != k]
            if near(rest[0], rest[1]) and not near(have[k], rest[0]):
                return k
    return 'unclear (two sources)'


if __name__ == '__main__':
    main()
