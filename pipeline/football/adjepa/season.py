"""Adjusted EPA for the season being played. This is what the daily refresh runs.

    python3 adjepa/season.py 2026         # writes agg/adjepa_2026.json

What past seasons taught the model is in state.json.gz (build_state.py): how much each situation is worth, and a
starting opinion of every man, defense and coach with how sure it is. This season's plays move those opinions, and the
new effects say how much of a man's EPA came from what was around him. Needs only numpy.

Not run for a season the state was not built for: the file is then not written and the card says "not tracked".
"""
import gzip
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design  # noqa: E402
import others  # noqa: E402
import plays as P  # noqa: E402
import spec  # noqa: E402

AGG = os.environ.get('NFL_AGG', 'agg')
STATE = os.path.join(HERE, 'state.json.gz')


def half(games):
    """0 or 1 for each game, the same on every machine."""
    return games.map({g: int(hashlib.md5(g.encode()).hexdigest(), 16) % 2 for g in games.unique()}).values


def outcome(d, model):
    """What a model explains. The two line outcomes are in standard deviations of their own season."""
    if model not in ('pressure', 'lineyards'):
        return d.epa_.values.astype(float)
    if model == 'pressure':
        # charted pressure where the season has it; until then, a hit or a sack
        hit = ((d.qb_hit == 1) | (d.sack == 1)).astype(float)
        p = pd.to_numeric(d.was_pressure.astype(object).map({True: 1, False: 0, 'True': 1, 'False': 0}), errors='coerce')
        v = p.where(p.notna(), hit)
    else:
        # a loss is mostly the line's, the first four yards are theirs, half of the next six, and none after that
        y = d.yards_gained.fillna(0)
        v = pd.Series(np.where(y < 0, 1.2 * y.clip(-6, 0), np.where(y <= 4, y, np.where(y <= 10, 4 + .5 * (y - 4), 7.))),
                      index=d.index)
    g = v.groupby(d.season)
    return ((v - g.transform('mean')) / g.transform('std')).values


def weigh(blocks, coef, n):
    """Sum of coef[key] * weight over each play. Keys with no coefficient count zero."""
    r, k, w = blocks
    u, i = np.unique(k, return_inverse=True)
    c = np.array([coef.get(x, 0.0) for x in u]) if len(u) else np.zeros(0)
    return np.bincount(r, c[i] * w, minlength=n) if len(r) else np.zeros(n)


def solve(blocks, y, model, st, rows=None):
    """This season's effects: {block: {key: effect}}, from the plays in rows (all when None)."""
    n = len(y)
    known = sum((weigh(v, st['c'][b], n) for b, v in blocks.items() if b in st['c']), np.zeros(n))
    use = np.ones(n, bool) if rows is None else rows
    cols, names, mean, var = [], [], [], []
    sp = spec.SPREAD[model]
    for b in ('ME', 'QB', 'SK', 'OL', 'D', 'CALL', 'OFF', 'DEF', 'DEFp', 'DCALL', 'GAME'):
        if b not in sp:
            continue
        r, k, w = blocks[b]
        lv, c = np.unique(k, return_inverse=True)
        m = np.zeros((n, len(lv)))
        np.add.at(m, (r, c), w)
        cols.append(m)
        names += [(b, x) for x in lv]
        prior = st['p'].get(b, {})
        for x in lv:
            a, v = prior.get(x, (0.0, sp[b] ** 2))
            mean.append(a)
            var.append(v + sp.get(b + 's', 0.0) ** 2)      # this season's own effect rides on top of the career
    X = np.column_stack([np.ones(n)] + cols)
    mean, pen = np.array([0.0] + mean), spec.NOISE[model] / np.array([spec.FLAT] + var)
    x, t = X[use], (y - known)[use]
    b = np.linalg.solve(x.T @ x + np.diag(pen), x.T @ t + pen * mean)
    out = {}
    for (blk, key), v in zip(names, b[1:]):
        out.setdefault(blk, {})[key] = float(v)
    return out


def blocking(d, blocks, kind, state):
    """{part: EPA of each play his blockers are good for}, rated on what they did in the other half of the games. Also what
    the whole offense was worth to the line's outcome on each play, rated the same way."""
    model, slope = spec.LINE[kind]
    y, h = outcome(d, model), half(d.game_id)
    out, whole = {part: np.zeros(len(d)) for part in spec.BLOCKERS[kind]}, np.zeros(len(d))
    for k in (0, 1):
        e = solve(blocks, y, model, state[model], h != k)
        for part, names in spec.BLOCKERS[kind].items():
            z = sum((weigh(blocks[b], e[b], len(d)) for b in names if b in e), np.zeros(len(d)))
            out[part][h == k] = slope * z[h == k]
        whole[h == k] = brings(blocks, e, len(d))[h == k]
    return out, whole


def brings(blocks, e, n):
    """What the offense is worth on each play under effects e."""
    return sum((weigh(blocks[b], e[b], n) for b in spec.OFFENSE if b in e), np.zeros(n))


def season_parts(d, blocks, kind, state):
    """EPA to add to each play for each thing taken out of it, and what the offense was worth to the line's outcome."""
    n = len(d)
    block, whole = blocking(d, blocks, kind, state)
    e = solve(blocks, outcome(d, kind) - sum(block.values()), kind, state[kind])
    return priced(blocks, kind, state, e, block, d.index), block, whole


def priced(blocks, kind, state, e, block, index):
    n = len(index)
    out = {}
    for part, names in spec.PARTS[kind]:
        v = block.get(part, np.zeros(n))
        for b in names:
            coef = state[kind]['c'].get(b) if b.startswith('c:') else e.get(b)
            if coef and b in blocks:
                v = v + weigh(blocks[b], coef, n)
        out[part] = -v
    return pd.DataFrame(out, index=index)


def cards(d, parts):
    """One row a man a season, regular season only: plays, plain EPA per play and each part, which are measured from the
    average play of that season so that the parts of a whole season cancel out."""
    reg = (d.season_type == 'REG').values
    x, q = d[reg], parts[reg]
    q = q - q.groupby(x.season).transform('mean')
    q = q.assign(who=x.who.values, season=x.season.values, raw=x.epa_.values, n=1.0)
    g = q.groupby(['who', 'season'])
    t = g.mean().drop(columns='n')
    t.insert(0, 'n', g.n.sum())
    return t.reset_index()


def load_state(y, path=STATE):
    with gzip.open(path, 'rt') as f:
        s = json.load(f)
    return s if s['season'] == y else None


def run(y, state):
    info = P.players()
    d = P.season_plays(y, info)
    out = {}
    for kind in ('pass', 'run'):
        x = design.select(d, kind).reset_index(drop=True)
        f = P.on_field(x, y, info)
        b = design.blocks(x, f, kind)
        parts, block, whole = season_parts(x, b, kind, state)
        out[kind] = cards(x, parts)
        if kind == 'pass':
            # what each defender faced: the offense as the other half of its games shows it
            y0, h, offense = outcome(x, kind) - block['line'], half(x.game_id), block['line'].copy()
            for k in (0, 1):
                offense[h == k] += brings(b, solve(b, y0, kind, state[kind], h != k), len(x))[h == k]
            met = others.faced(x, f, offense, whole, -parts['wx'].values)
    x = others.catches(d, info)
    f = P.on_field(x, y, info)
    b = others.catch_blocks(x, f)
    e = solve(b, (x.epa_ - x.groupby('spot').epa_.transform('mean')).values, 'catch', state['catch'])
    kicks = others.kicking(y)
    rest = {'route': others.route_rows(others.route(x, priced(b, 'catch', state, e, {}, x.index)), y),
            **others.coverage_and_rush(y, met, info), 'stop': others.stops(y, d),
            'punt': others.punt(kicks, state['punt']), 'kick': others.kick(kicks, state['kick'])}
    return out, rest


def as_json(t, y, rest):
    """{kind: {player: [plays, plain EPA per play, {part: EPA per play}]}}. A part nobody recorded that season (play
    design before 2022) is left out, not zero. rest is the other positions' rows (others.py)"""
    out = {}
    for k, x in t.items():
        x = x[x.season == y]
        parts = [p for p, _ in spec.PARTS[k] if x[p].abs().max() > 0]
        out[k] = {r['who']: [int(r['n']), round(r['raw'], 5), {p: round(r[p], 5) for p in parts}]
                  for r in x.to_dict('records')}
    out.update({k: others.tidy(v) for k, v in rest.items()})
    return out


if __name__ == '__main__':
    y = int(sys.argv[1])
    state, out = load_state(y), os.path.join(AGG, 'adjepa_%d.json' % y)
    if os.path.exists(out):
        os.remove(out)
    if state is None:
        print('adjusted EPA: state.json.gz was not built for %d, so the season goes without it. '
              'See "Every August" in pipeline/football/adjepa/README.md.' % y)
        sys.exit(0)
    t, rest = run(y, state)
    j = as_json(t, y, rest)
    with open(out, 'w') as f:
        json.dump(j, f, separators=(',', ':'))
    print('adjusted EPA %d: %s' % (y, ', '.join('%d %s' % (len(v), k) for k, v in j.items())))
