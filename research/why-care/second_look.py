"""The second calculation for coach-repeat.json, ufc-rating.json and draft-signals.json: the same questions asked again in pandas
and scipy, sharing no code with tools/why/. Fails if any of them differs.

    python3 research/why-care/second_look.py DIR      DIR as for tools/why/draft_signals.py

The data moves with every refresh, so run the three scripts in tools/why/ first; the last decimals drift from an older run.
"""
import glob, gzip, json, os, sys
import pandas as pd
from scipy.stats import rankdata, spearmanr
import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
bad = []


def read(p):
    b = open(p, 'rb').read()
    return json.loads(gzip.decompress(b) if p.endswith('.gz') else b)


def same(name, got, want, tol):
    if abs(got - want) > tol:
        bad.append(f'{name}: {got} against {want}')


# coaches: a self-join on coach and next listed season
def coaches():
    want, n = read(f'{ROOT}/research/why-care/coach-repeat.json'), 0
    nfl = pd.DataFrame([{**s, 'coach': c, 'year': s['season']} for c, d in read(f'{ROOT}/public/coaching-savant-data.json')['coaches'].items() for s in d['seasons']])
    sets = {'nfl': nfl}
    for k, folder in (('nba', 'bcs'), ('cbb', 'cbcs')):
        rows = []
        for f in glob.glob(f'{ROOT}/public/{folder}/c/*'):
            d = read(f)
            for s in d.get('seasons') or []:
                v = {a: (b[0] if isinstance(b, list) and b else b) for a, b in (s.get('values') or {}).items()}
                rows.append({**v, 'coach': d['id'], 'year': int(str(s['season'])[:4]), 'team': s.get('team') or s.get('school'), 'g': s.get('g') or 0})
        sets[k] = pd.DataFrame(rows)
    for k, df in sets.items():
        df = df[(df.g >= want[k]['least_games']) & (df.year <= want['through'])]
        for stat, w in want[k].items():
            if stat == 'least_games':
                continue
            t = df[['coach', 'year', 'team']].assign(v=pd.to_numeric(df[stat], errors='coerce')).dropna(subset=['v'])
            t['v'] -= t.groupby('year').v.transform('mean')
            t = t.sort_values(['coach', 'year'], kind='stable')
            nx = t.groupby('coach')[['year', 'team', 'v']].shift(-1).add_suffix('2')
            t = pd.concat([t, nx], axis=1).dropna(subset=['v2'])
            t = t[t.year != t.year2]
            for part, q in (('same', t[(t.team == t.team2) & (t.year2 == t.year + 1)]), ('moved', t[t.team != t.team2])):
                if w[part]:
                    same(f'{k} {stat} {part} pairs', len(q), w[part]['pairs'], 0)
                    same(f'{k} {stat} {part}', q.v.corr(q.v2), w[part]['r'], 6e-5)
                    n += 1
    return n


# UFC: one row a fighter a fight, with running counts
def ufc():
    want = read(f'{ROOT}/research/why-care/ufc-rating.json')
    rows = []
    for i, x in enumerate(sorted(read(f'{ROOT}/public/ufc-savant-fights.json').values(), key=lambda x: x['date'])):
        if {f['res'] for f in x['f']} == {'W', 'L'}:
            rows += [{'i': i, 'date': x['date'], 'id': f['id'], 'elo': f['elo'], 'won': f['res'] == 'W'} for f in x['f']]
    t = pd.DataFrame(rows)
    g = t.groupby('id').won
    t['before'], t['wins'] = g.cumcount(), g.cumsum() - t.won
    w, l = t[t.won].set_index('i'), t[~t.won].set_index('i')
    m = w.join(l, rsuffix='_l')
    m = m[(m.date >= str(want['since'])) & (m.before >= 3) & (m.before_l >= 3) & (m.elo != m.elo_l) & (m.elo.fillna(0) != 0) & (m.elo_l.fillna(0) != 0)]
    same('ufc fights', len(m), want['fights'], 0)
    same('ufc rating', 100 * (m.elo > m.elo_l).mean(), want['rating_right'], .051)
    a, b = m.wins / m.before, m.wins_l / m.before_l
    s = want['same_fights']
    same('ufc same fights', (a != b).sum(), s['fights'], 0)
    same('ufc rating, same fights', 100 * (m.elo > m.elo_l)[a != b].mean(), s['rating_right'], .051)
    same('ufc record', 100 * (a > b)[a != b].mean(), s['better_record_right'], .051)
    # what the odds said, all fights together, against what happened
    p = 1 / (1 + 10 ** (-(m.elo - m.elo_l).abs() / 400))
    b = pd.DataFrame(want['said_and_won'])
    same('ufc odds', 100 * p.mean(), (b.said * b.fights).sum() / b.fights.sum(), .06)


# the draft: least squares on ranks in place of the partial-correlation formula
def draft(folder):
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'why'))
    from draft_signals import norm   # names only: the matching is a list of spellings, not a sum
    want = read(f'{ROOT}/research/why-care/draft-signals.json')
    v = pd.concat([pd.read_parquet(f).query("stat == 'vorp'").assign(y=int(os.path.basename(f).split('player_stats-')[1][:4])) for f in glob.glob(f'{folder}/*player_stats-*.parquet')])
    v = v.dropna(subset=['value']).assign(name=lambda d: d.player.map(norm), value=lambda d: d.value.clip(lower=0)).drop_duplicates(['name', 'y'], keep='last')
    p = pd.DataFrame([{**{k: (s or {}).get('v') for k, s in q['m'].items()}, 'pick': q['draft_pick'], 'yr': q['draft_year'], 'name': norm(q['name'])}
                      for q in read(f'{ROOT}/public/data.json')['players'] if q.get('draft_pick') and q['draft_pick'] <= 30 and 2010 <= q['draft_year'] <= 2021]).reset_index()
    j = p[['index', 'name', 'yr']].merge(v, on='name')
    j = j[(j.y >= j.yr) & (j.y < j.yr + 5)]
    p['out'] = p['index'].map(j.groupby('index').value.sum()).fillna(0)
    same('draft men', len(p), want['men'], 0)
    for k, w in want['signals'].items():
        q = p.dropna(subset=[k])
        same(f'draft {k} men', len(q), w['n'], 0)
        same(f'draft {k}', spearmanr(q[k] * (-1 if k in ('age', 'pick') else 1), q.out)[0], w['r'], 6e-4)
    q = p.dropna(subset=['age', 'bpm'])
    R = {k: rankdata(q[k]) for k in ('age', 'bpm', 'out')}
    left = lambda y, x: y - np.polyval(np.polyfit(x, y, 1), x)
    for k, o in (('age', 'bpm'), ('bpm', 'age')):
        r = np.corrcoef(left(R[k], R[o]), left(R['out'], R[o]))[0, 1]
        same(f'draft {k} with {o} still', r * (-1 if k == 'age' else 1), want['together'][k]['r'], 6e-4)


print(coaches(), 'coach numbers'); ufc(); draft(sys.argv[1])
print('\n'.join(bad) if bad else 'coaches, UFC and draft: the second calculation agrees')
sys.exit(bool(bad))
