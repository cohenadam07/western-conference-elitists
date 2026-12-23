"""Does each part hold up on plays the model has not seen? Run by hand when anything in spec.py changes.

    python3 adjepa/validate.py 2026

Every half-season (games split in two by id) from 2018 on is predicted from earlier seasons and the other half of its
own. Two numbers for each part:
  slope   1 means the part is the right size, under 1 that it takes out too much, over 1 too little
  lost    how much worse unseen plays are predicted without it, in percent of all the variance in EPA, with a t value
          that treats each team's game as one observation

Then, for defenders, how much of what a man faced lands on his own numbers: FACED and GIVES in others.py, each with its
standard error. A man is only compared with himself in the same season.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_state as B  # noqa: E402
import design  # noqa: E402
import others  # noqa: E402
import plays as P  # noqa: E402
import spec  # noqa: E402
from season import half  # noqa: E402
from solve import History  # noqa: E402


def cluster_t(x, g):
    s = pd.Series(x).groupby(g).sum()
    return s.sum() / np.sqrt((s ** 2).sum())


def within(t, y, cols):
    """Slope of y on cols inside a man's own season, weighted by his snaps, with errors that treat a game as one draw."""
    k, q, n = [t.p, t.season], cols + [y], t.n
    mean = t[q].mul(n, axis=0).groupby(k).transform('sum').div(n.groupby(k).transform('sum'), axis=0)
    m = (t[q] - mean).mul(np.sqrt(n), axis=0)
    a, v = m[cols].values, np.linalg.inv(m[cols].T.values @ m[cols].values)
    b = v @ a.T @ m[y].values
    g = pd.DataFrame(a * (m[y].values - a @ b)[:, None]).groupby(t.game_id.values).sum().values
    return b, np.sqrt(np.diag(v @ (g.T @ g) @ v))


def defenders(t, info, season):
    a = pd.concat([others.charted(y, info) for y in range(others.CHARTED, season)])
    # on the field with nothing charted is a zero, not a missing game
    t = t[t.game_id.isin(a.game_id)].merge(a, on=['p', 'game_id'], how='left').fillna({'cov': 0, 'rush': 0})
    t['spot'] = t.p.map(dict(zip(info.gsis_id, info.position))).map(others.SPOT)
    t = t[t.n >= 1]
    t = t.assign(allowed=t['cov'] / t.n, saved=t.rush / t.n)
    for s in ('CB', 'S', 'LB'):
        b, e = within(t[t.spot == s], 'allowed', ['offense', 'weather'])
        print('coverage %-2s  offense faced %.3f +- %.3f   weather %.2f +- %.2f' % (s, b[0], e[0], b[1], e[1]))
    for s in ('ED', 'DI', 'LB'):
        z = t[t.spot == s]
        g = z.groupby(['p', 'season'])
        own = (g.rush.transform('sum') + z.rush.sum() / z.n.sum() * others.STEADY) / (g.n.transform('sum') + others.STEADY)
        b, e = within(z.assign(x=own * z.pressure), 'saved', ['x'])
        print('pass rush %-2s  pressure the offense gives up %.2f +- %.2f' % (s, b[0], e[0]))


def main(season, first=P.FIRST, start=2018):
    info = P.players()
    d, field = B.load(first, season - 1, info)
    tal = B.talent(first, season, info, B.receiver_ratings(d, field, season, first))
    for kind in ('pass', 'run'):
        x = d[kind]
        b = design.blocks(x, field[kind], kind, tal)
        block, _, pressure = B.blocking(x, b, kind)
        chunk = x.season.values + .5 * half(x.game_id)
        h = History(b, B.centre(x.epa_ - sum(block.values())), chunk, kind)
        ks = sorted(h.gram)
        test = [k for k in ks if k >= start]
        eff = B.fits(h, [[s for s in ks if int(s) < int(k) or (int(s) == int(k) and s != k)] for k in test])
        rows, cols, y = [], [], []
        for k, e in zip(test, eff):
            i = np.where(chunk == k)[0]
            c = {p: (block[p][i] if p in block else sum(h.part(e, o, i) for o in names)) for p, names in spec.PARTS[kind]}
            c['himself and his team'] = sum(h.part(e, o, i) for o in ('ME', 'MEs', 'QB', 'QBs', 't:QB', 'CALL', 'OFF')
                                            if not (kind == 'run' and o in ('QB', 'QBs', 't:QB')))
            c = pd.DataFrame(c)
            rows.append(i)
            cols.append(c - c.mean())
            y.append(x.epa_.values[i] - x.epa_.values[i].mean())
        i, c, y = np.concatenate(rows), pd.concat(cols), np.concatenate(y)
        g = (x.game_id + x.posteam).values[i]
        coef = np.linalg.lstsq(c.values, y, rcond=None)[0]
        whole = y - c.sum(axis=1).values
        print('%s: %d plays, %.2f%% of EPA explained' % (kind, len(y), 100 * (1 - (whole ** 2).mean() / y.var())))
        for j, p in enumerate(c):
            less = (whole + c[p].values) ** 2 - whole ** 2
            print('  %-22s slope %5.2f   lost %.4f%%  t %.1f' % (p, coef[j], 100 * less.mean() / y.var(), cluster_t(less, g)))
        if kind == 'pass':
            wx = -B.all_parts(h, h.fit(ks), block, kind)['wx'].values
            defenders(others.faced(x, field[kind], B.brings(h, block['line'], x.game_id), pressure, wx), info, season)


if __name__ == '__main__':
    main(int(sys.argv[1]))
