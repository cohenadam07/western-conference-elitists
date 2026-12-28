"""Do Draft Savant's "Predictive signals" line up with how first-rounders turned out?

    python3 tools/why/draft_signals.py DIR      DIR holds the Data Room's nba-player_stats-<season>*.parquet, 2010-11 to 2025-26

First-round picks, 2010 to 2021, from public/data.json. How a man turned out is his VORP (Basketball Reference's, in wins-like
units) added up over the five seasons after his draft. A season he didn't play is a zero, and so is one below replacement:
otherwise a man who never got off the bench would rank above one who played 30 minutes and struggled. Rank correlation, so one
star can't carry it. "after pick" is what is left once the pick itself is held still: does the stat know something teams didn't?
"together" is age and Box Plus/Minus, each with the other held still: young players put up smaller numbers, so age on its own
looks like nothing. Ranges are 95%, from resampling the players. Writes research/why-care/draft-signals.json. Needs duckdb."""
import glob, json, math, os, random, sys, unicodedata

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')
FIRST, LAST, YEARS = 2010, 2021, 5
# the six on the panel, and which way is good. The rest are there to see whether the right six were picked.
SIGNALS = ['age', 'stl', 'wing', 'bpm', 'reach', 'blk']
LOWER = {'age', 'tov', 'pick'}
ALIAS = {'enes kanter': 'enes freedom', 'nic claxton': 'nicolas claxton'}


def norm(n):
    n = unicodedata.normalize('NFKD', n).encode('ascii', 'ignore').decode().lower().replace('.', '').replace("'", '').replace('-', ' ')
    w = [x for x in n.split() if x not in ('jr', 'sr', 'ii', 'iii', 'iv', 'v')]
    n = ' '.join(w)
    return ALIAS.get(n, n)


def ranks(a):
    o = sorted(range(len(a)), key=lambda i: a[i])
    r, i = [0.0] * len(a), 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and a[o[j + 1]] == a[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def pearson(x, y):
    n = len(x); mx, my = sum(x) / n, sum(y) / n
    xy = sum((a - mx) * (b - my) for a, b in zip(x, y))
    return xy / math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))


def spearman(x, y):
    return pearson(ranks(x), ranks(y))


def partial(x, y, z):
    a, b, c = spearman(x, y), spearman(x, z), spearman(y, z)
    return (a - b * c) / math.sqrt((1 - b * b) * (1 - c * c))


def turned_out(rows, name, year):
    """rows: {normal name: {season start: VORP}}. None if we have never heard of him."""
    s = rows.get(norm(name))
    return None if s is None else sum(max(v, 0) for y, v in s.items() if year <= y < year + YEARS)


def main(folder):
    import duckdb
    rows, latest = {}, 0
    for f in sorted(glob.glob(os.path.join(folder, '*player_stats-*.parquet'))):
        y = int(os.path.basename(f).split('player_stats-')[1][:4]); latest = max(latest, y)
        for n, v in duckdb.sql(f"select player, value from read_parquet('{f}') where stat='vorp' and value is not null").fetchall():
            rows.setdefault(norm(n), {})[y] = v
    assert latest >= LAST + YEARS - 1, 'missing seasons'
    men, lost = [], []
    for p in json.load(open(os.path.join(ROOT, 'public/data.json')))['players']:
        if not p.get('draft_pick') or p['draft_pick'] > 30 or not FIRST <= p['draft_year'] <= LAST:
            continue
        v = turned_out(rows, p['name'], p['draft_year'])
        if v is None:
            lost.append(f"{p['name']} {p['draft_year']} #{p['draft_pick']}"); v = 0.0
        men.append((p, v))
    print(len(men), 'first-rounders;', len(lost), 'with no NBA row, counted as zero:', lost)
    rnd = random.Random(1)

    def score(key):
        t = [((-1 if key in LOWER else 1) * (p['draft_pick'] if key == 'pick' else p['m'][key]['v']), v, -p['draft_pick'])
             for p, v in men if key == 'pick' or (p['m'].get(key) or {}).get('v') is not None]
        if len(t) < 150:
            return None
        col = lambda s, i: [r[i] for r in s]
        boot = sorted(spearman(col(s, 0), col(s, 1)) for s in ([rnd.choice(t) for _ in t] for _ in range(1000)))
        out = {'n': len(t), 'r': round(spearman(col(t, 0), col(t, 1)), 3), 'range': [round(boot[25], 3), round(boot[974], 3)]}
        if key != 'pick':
            out['after_pick'] = round(partial(col(t, 0), col(t, 1), col(t, 2)), 3)
        return out

    t = [(-p['m']['age']['v'], p['m']['bpm']['v'], v) for p, v in men if all((p['m'].get(k) or {}).get('v') is not None for k in ('age', 'bpm'))]
    pair = lambda s, i: partial([r[i] for r in s], [r[2] for r in s], [r[1 - i] for r in s])
    together = {'n': len(t)}
    for i, k in enumerate(('age', 'bpm')):
        boot = sorted(pair([rnd.choice(t) for _ in t], i) for _ in range(1000))
        together[k] = {'r': round(pair(t, i), 3), 'range': [round(boot[25], 3), round(boot[974], 3)]}
    keys = sorted({k for p, _ in men for k in p['m']})
    res = {k: s for k in ['pick'] + keys if (s := score(k))}
    out = {'drafts': [FIRST, LAST], 'seasons_after': YEARS, 'men': len(men), 'no_nba_row': len(lost), 'signals': {k: res[k] for k in ['pick'] + SIGNALS if k in res},
           'together': together,
           'others': {k: v for k, v in sorted(res.items(), key=lambda x: -abs(x[1]['r'])) if k not in SIGNALS + ['pick']}}
    with open(os.path.join(ROOT, 'research/why-care/draft-signals.json'), 'w') as f:
        f.write(json.dumps(out, indent=1) + '\n')
    print(together)
    for g in ('signals', 'others'):
        for k, v in out[g].items():
            print(f'{g:8s}{k:8s}', v)


if __name__ == '__main__':
    main(sys.argv[1])
