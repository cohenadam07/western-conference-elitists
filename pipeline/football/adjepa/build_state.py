"""The yearly build: everything adjusted EPA has learned from finished seasons.

    NFL_SEASONS=2013-2025 ../fetch.sh                  # about 1 GB, once
    python3 adjepa/build_state.py 2026                 # learns from 2013 to 2025, for use in 2026

Writes, beside this file:
  state.json.gz   what season.py starts 2026 from
  past.json.gz    the finished seasons' numbers: {season: {pass|run: {player: [plays, plain EPA, {part: EPA}]}}}
patch_archive.py then puts past.json.gz into the archive. Needs scipy, and about 10 minutes.

Nothing here is random and nothing depends on today's date, so the same downloads give the same files.
"""
import gzip
import json
import os
import sys
from multiprocessing import get_context

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import design  # noqa: E402
import others  # noqa: E402
import plays as P  # noqa: E402
import spec  # noqa: E402
from season import as_json, cards, half, outcome  # noqa: E402
from solve import History  # noqa: E402

LAG = (1, .6, .35)                  # how much last season, the one before and the one before that count
WORKERS = int(os.environ.get('ADJEPA_WORKERS', '4'))


def lagged(t, y, col, who):
    """Weighted sum of a season column over the three seasons before y, for each man in who."""
    return sum((who.map(t[t.season == y - j].set_index('p')[col]).fillna(0) * q for j, q in enumerate(LAG, 1)),
               pd.Series(0.0, index=who.index))


def talent(first, last, info, rate=None):
    """What was known of each man before each season: pay (share of the cap a year), draft slot while it still says
    something, whether he is a rookie, his share of snaps and targets, and what his past targets were worth."""
    c = pd.read_parquet(P.raw('contracts.parquet'), columns=['gsis_id', 'year_signed', 'apy_cap_pct'])
    c = c.dropna(subset=['gsis_id'])
    c = c[c.year_signed > 2005].groupby(['gsis_id', 'year_signed'], as_index=False).apy_cap_pct.max()
    c = c.sort_values('year_signed')
    tg, sn = [], []
    ids = info.dropna(subset=['pfr_id']).drop_duplicates('pfr_id').set_index('pfr_id').gsis_id
    for y in range(first - 3, last):
        r = pd.read_csv(P.raw('reg_%d.csv' % y), low_memory=False, usecols=['player_id', 'targets', 'recent_team'])
        r['share'] = r.targets / r.groupby('recent_team').targets.transform('sum')
        tg.append(r.groupby('player_id').share.sum().rename_axis('p').reset_index().assign(season=y))
        if y >= P.FIRST:
            s = pd.read_csv(P.raw('snaps_%d.csv' % y))
            s['p'] = s.pfr_player_id.map(ids)
            s['snaps'] = s[['offense_pct', 'defense_pct']].max(axis=1) / 17
            sn.append(s.dropna(subset=['p']).groupby('p').snaps.sum().reset_index().assign(season=y))
    tg = pd.concat(tg)
    sn = pd.concat(sn) if sn else pd.DataFrame({'p': [], 'snaps': [], 'season': []})
    out = []
    for y in range(first, last + 1):
        t = pd.DataFrame({'p': info.gsis_id.values, 'season': y})
        exp = (y - info.rookie_season.fillna(1990)).clip(0, 20).values
        t['pay'] = t.p.map(c[c.year_signed <= y].groupby('gsis_id').apy_cap_pct.last()).fillna(0)
        t['draft'] = np.where(exp < 5, np.exp(-(info.draft_pick.fillna(260).values - 1) / 40.), 0.)
        t['rook'] = (info.rookie_season.values == y).astype(float)
        t['share'] = lagged(tg, y, 'share', t.p) / sum(LAG)
        t['snaps'] = lagged(sn, y, 'snaps', t.p) / 2
        out.append(t)
    t = pd.concat(out, ignore_index=True)
    if rate is None:
        return t.assign(rate=0.0)
    t = t.merge(rate, on=['p', 'season'], how='left')
    return t.assign(rate=t.rate.fillna(0))


_H = None


def _fit(chunks):
    return _H.fit(chunks)


def fits(h, jobs):
    """h.fit for each list of chunks, a few at a time."""
    global _H
    _H = h
    if WORKERS < 2:
        return [h.fit(j) for j in jobs]
    with get_context('fork').Pool(min(WORKERS, len(jobs))) as pool:
        return pool.map(_fit, jobs, chunksize=1)


def receiver_ratings(d, field, last, first=P.FIRST):
    """What each receiver's targets had been worth before each season, with his quarterback, the defense and the spot
    taken out. Only used as something known of him beforehand."""
    x, f = d['target'], field['target']
    h = History(design.blocks(x, f, 'target'), centre(x.epa_), x.season.values, 'target')
    yrs = range(first + 1, last + 1)
    ss = sorted(h.gram)
    eff = fits(h, [[s for s in ss if s < y] for y in yrs])
    return pd.concat([pd.DataFrame({'p': h.levels['ME'], 'rate': b[h.at['ME']], 'season': y})
                      for y, b in zip(yrs, eff)], ignore_index=True)


def centre(y):
    return (y - y.mean()).values


def load(first, last, info, stops=None):
    """{kind: plays}, {kind: who was on the field} for the three sets of plays, all seasons together. stops, when given, is
    filled with each season's run stops (others.py)."""
    d, field = {k: [] for k in ('pass', 'run', 'target')}, {k: [] for k in ('pass', 'run', 'target')}
    at = dict.fromkeys(d, 0)
    for y in range(first, last + 1):
        s = P.season_plays(y, info)
        if stops is not None:
            stops[y] = others.stops(y, s)
        for k in d:
            x = design.select(s, k).reset_index(drop=True)
            f = P.on_field(x, y, info)
            f['row'] += at[k]
            at[k] += len(x)
            d[k].append(x)
            field[k].append(f)
        print('plays', y, flush=True)
    return ({k: pd.concat(v, ignore_index=True) for k, v in d.items()},
            {k: pd.concat(v, ignore_index=True) for k, v in field.items()})


def blocking(x, b, kind):
    """{part: EPA of each play his blockers are good for}, rated on the other half of all games; the line model; and what the
    whole offense was worth to the line's outcome, rated the same way."""
    model, slope = spec.LINE[kind]
    h = half(x.game_id)
    m = History(b, outcome(x, model), x.season.values + .5 * h, model)
    ks = sorted(m.gram)
    e = fits(m, [[k for k in ks if k % 1 == 0], [k for k in ks if k % 1]])
    out, whole = {part: np.zeros(len(x)) for part in spec.BLOCKERS[kind]}, np.zeros(len(x))
    for k in (0, 1):                                   # half 0 is priced with what half 1 taught, and the other way round
        i = np.where(h == k)[0]
        for part, names in spec.BLOCKERS[kind].items():
            out[part][i] = slope * sum(m.part(e[1 - k], o, i) for o in names)
        whole[i] = sum(m.part(e[1 - k], o, i) for o in spec.OFFENSE)
    return out, m, whole


def brings(h, line, games):
    """What the offense was worth on every dropback, as the other half of all games shows it."""
    ks, g, out = sorted(h.gram), half(games), line.copy()
    e = fits(h, [[k for k in ks if k % 1 == 0], [k for k in ks if k % 1]])
    for k in (0, 1):
        i = np.where(g == k)[0]
        out[i] += sum(h.part(e[1 - k], o, i) for o in spec.OFFENSE)
    return out


def all_parts(h, b, block, kind):
    out = {}
    for part, names in spec.PARTS[kind]:
        out[part] = -(block[part] if part in block else sum((h.part(b, o) for o in names), np.zeros(len(h.y))))
    return pd.DataFrame(out)


def snapshot(h, b, tal, season):
    """What one model starts a season from: the worth of each situation, and each man's expected effect and variance."""
    st = {'c': {}, 'p': {}}
    for o in h.names:
        if o.startswith('c:') and o != 'c:season':
            st['c'][o] = {k: round(float(v), 6) for k, v in zip(h.levels[o], b[h.at[o]])}
    t = tal[tal.season == season].set_index('p')
    for o in ('ME', 'QB', 'SK', 'OL', 'D', 'CALL', 'DCALL'):
        if o not in h.at:
            continue
        s = h.at[o]
        var = spec.NOISE[h.model] / (h.seen[s] + h.pen[s])
        mean = pd.Series(b[s], index=h.levels[o])
        var = pd.Series(var, index=h.levels[o])
        if 't:' + o in h.at:
            c = pd.Series(b[h.at['t:' + o]], index=h.levels['t:' + o])
            known = sum(t[k] / design.SCALE[k] * v for k, v in c.items())
            known = known[known != 0]
            mean = mean.reindex(mean.index.union(known.index)).fillna(0).add(known, fill_value=0)
            var = var.reindex(mean.index).fillna(spec.SPREAD[h.model][o] ** 2)
        st['p'][o] = {k: [round(float(mean[k]), 6), round(float(var[k]), 8)] for k in mean.index}
    return st


def active(info, d, season):
    """Men who might play: on the field in the last three seasons, or drafted or signed since."""
    f = set()
    for k in d:
        f |= set(d[k][0].p.values[d[k][1].season.values[d[k][0].row.values] >= season - 3])
        f |= set(d[k][1].qb) | set(d[k][1].who)
    return f | set(info.gsis_id[info.rookie_season >= season - 2])


def build(season, first=P.FIRST):
    info = P.players()
    stops = {}
    d, field = load(first, season - 1, info, stops)
    rate = receiver_ratings(d, field, season, first)
    tal = talent(first, season, info, rate)
    past, state = {}, {'season': season, 'from': first}
    keep = active(info, {k: (field[k], d[k]) for k in d}, season)
    for kind in ('pass', 'run'):
        x = d[kind]
        b = design.blocks(x, field[kind], kind, tal)
        block, m, whole = blocking(x, b, kind)
        model = m.model
        state[model] = snapshot(m, m.fit(sorted(m.gram)), tal, season)
        h = History(b, centre(x.epa_ - sum(block.values())), x.season.values + .5 * half(x.game_id), kind)
        e = h.fit(sorted(h.gram))
        parts = all_parts(h, e, block, kind)
        past[kind] = cards(x, parts)
        if kind == 'pass':
            met = others.faced(x, field[kind], brings(h, block['line'], x.game_id), whole, -parts['wx'].values)
        state[kind] = snapshot(h, e, tal, season)
        for q in (model, kind):
            for o, v in state[q]['p'].items():
                state[q]['p'][o] = {i: a for i, a in v.items() if i in keep or not i.startswith('00-')}
        print(kind, len(past[kind]), 'player-seasons', flush=True)
    caught, parts = catching(d['target'], field['target'], info, tal, season, state, keep)
    kicks = {y: others.kicking(y) for y in range(first, season)}
    state.update(others.learn_kicking(pd.concat(kicks.values(), ignore_index=True)))
    routes, out = others.route(caught, parts), {}
    for y in kicks:
        out[str(y)] = as_json(past, y, {
            'route': others.route_rows(routes, y), **others.coverage_and_rush(y, met, info), 'stop': stops[y],
            'punt': others.punt(kicks[y], state['punt']), 'kick': others.kick(kicks[y], state['kick'])})
    return state, out


def catching(d, field, info, tal, season, state, keep):
    """The receivers' targets and what is taken out of each. Adds the model's snapshot to state."""
    d = d.assign(spot=d.who.map(dict(zip(info.gsis_id, info.position))).map(others.CATCHERS))
    ok = d.spot.notna().values
    at = np.cumsum(ok) - 1
    f = field[ok[field.row.values]]
    x, f = d[ok].reset_index(drop=True), f.assign(row=at[f.row.values])
    h = History(others.catch_blocks(x, f, tal), centre(x.epa_), x.season.values, 'catch')
    e = h.fit(sorted(h.gram))
    state['catch'] = snapshot(h, e, tal, season)
    for o, v in state['catch']['p'].items():
        state['catch']['p'][o] = {i: a for i, a in v.items() if i in keep or not i.startswith('00-')}
    return x, all_parts(h, e, {}, 'catch')


def save(path, j):
    # mtime=0: gzip otherwise writes the time of day into the file
    with open(path, 'wb') as f, gzip.GzipFile(fileobj=f, mode='wb', mtime=0, filename='') as g:
        g.write(json.dumps(j, separators=(',', ':'), sort_keys=True).encode())


if __name__ == '__main__':
    state, past = build(int(sys.argv[1]))
    out = sys.argv[2] if len(sys.argv) > 2 else HERE
    save(os.path.join(out, 'state.json.gz'), state)
    save(os.path.join(out, 'past.json.gz'), past)
