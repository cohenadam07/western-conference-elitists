"""Does each part hold up on plays the model has not seen? Run by hand when anything in spec.py changes.

    python3 adjepa/validate.py 2026

Every half-season (games split in two by id) from 2018 on is predicted from earlier seasons and the other half of its
own. Two numbers for each part:
  slope   1 means the part is the right size, under 1 that it takes out too much, over 1 too little
  lost    how much worse unseen plays are predicted without it, in percent of all the variance in EPA, with a t value
          that treats each team's game as one observation
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_state as B  # noqa: E402
import design  # noqa: E402
import plays as P  # noqa: E402
import spec  # noqa: E402
from season import half  # noqa: E402
from solve import History  # noqa: E402


def cluster_t(x, g):
    s = pd.Series(x).groupby(g).sum()
    return s.sum() / np.sqrt((s ** 2).sum())


def main(season, first=P.FIRST, start=2018):
    info = P.players()
    d, field = B.load(first, season - 1, info)
    tal = B.talent(first, season, info, B.receiver_ratings(d, field, season, first))
    for kind in ('pass', 'run'):
        x = d[kind]
        b = design.blocks(x, field[kind], kind, tal)
        model, slope = spec.LINE[kind]
        line = slope * B.line_model(x, b, model)[0]
        chunk = x.season.values + .5 * half(x.game_id)
        h = History(b, B.centre(x.epa_ - line), chunk, kind)
        ks = sorted(h.gram)
        test = [k for k in ks if k >= start]
        eff = B.fits(h, [[s for s in ks if int(s) < int(k) or (int(s) == int(k) and s != k)] for k in test])
        rows, cols, y = [], [], []
        for k, e in zip(test, eff):
            i = np.where(chunk == k)[0]
            c = {p: (line[i] if p == 'line' else sum(h.part(e, o, i) for o in names)) for p, names in spec.PARTS[kind]}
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


if __name__ == '__main__':
    main(int(sys.argv[1]))
