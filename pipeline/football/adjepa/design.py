"""Turns plays into the model's columns.

A play's EPA is written as a sum of effects: the spot he was in, his own effect, his receivers, his line, the defense,
the coaches, and that team on that day. A block is one family of effects ('SK' is every receiver, tight end and back).
Here a block is three arrays: the play, the name of the effect, and how much of it that play has.
"""
import numpy as np
import pandas as pd

import plays as P

# What each man's pay, draft slot and record say before a snap is taken. In the season's own units, so the
# coefficient the model learns for each can be read; SCALE only keeps them near the same size.
TALENT = {'SK': ('pay', 'draft', 'rook', 'share', 'rate', 'snaps'), 'OL': ('pay', 'draft', 'rook', 'snaps'),
          'D': ('pay', 'draft', 'rook', 'snaps'), 'QB': ('pay', 'draft', 'rook', 'snaps')}
SCALE = {'pay': .05, 'draft': .5, 'rook': .3, 'share': .1, 'rate': .1, 'snaps': .4}


def select(d, kind):
    """The plays one model is fitted on: 'pass' is dropbacks, 'run' is carries by running backs."""
    if kind == 'pass':
        x = d[d.isdb & d.qb.notna() & d.qb_epa.notna()].copy()
        x['who'], x['epa_'] = x.qb, x.qb_epa
    elif kind == 'run':
        x = d[d.isrun & d.rusher_player_id.notna() & d.handoff.notna() & d['back']].copy()
        x['who'], x['epa_'], x['qb'] = x.rusher_player_id, x.epa, x.handoff
    else:
        x = d[d.isdb & (d.play_type == 'pass') & (d.sack == 0) & d.receiver.notna() & d.qb.notna()].copy()
        x['who'], x['epa_'] = x.receiver, x.epa
    return x


def blocks(d, field, kind, talent=None):
    """{block: (row, key, weight)} for plays d (reset index) and the men on the field for them.

    Blocks named 'c:' are the situation; 't:' are what was known of a man before the season; the rest are people and
    teams. One ending in 's' is that man in that season alone, on top of his career."""
    n = np.arange(len(d))
    yr = '|' + d.season.astype(str)
    out = {}

    def one(name, key, w=None):
        k = pd.Series(key).reset_index(drop=True).astype(object)
        ok = k.notna().values
        out[name] = (n[ok], k.values[ok].astype(str), np.ones(ok.sum()) if w is None else np.asarray(w)[ok])

    one('c:season', d.season.astype(str))
    for b, feats in P.situation(d, run=kind == 'run').items():
        rows, keys = [], []
        for f, v in feats.items():
            v = pd.Series(v).reset_index(drop=True)
            ok = v.notna().values
            rows.append(n[ok])
            keys.append((f + '=' + v[ok].astype(str)).values)
        out['c:' + b] = (np.concatenate(rows), np.concatenate(keys).astype(str), np.ones(sum(map(len, rows))))
    if kind != 'pass':
        one('ME', d.who)
        one('MEs', d.who + yr)
    one('QB', d.qb)
    one('QBs', d.qb + yr)
    f = field
    if kind != 'pass':                               # the man himself and his quarterback are not his own help
        f = f[~((f.side == 'O') & ((f.p.values == d.who.values[f.row]) | (f.p.values == d.qb.values[f.row])))]
    offense = {g: f[(f.side == 'O') & (f.g == g)] for g in ('SK', 'OL')}
    for g, x in offense.items():
        out[g] = (x.row.values, x.p.values.astype(str), x.w.values)
        out[g + 's'] = (x.row.values, (x.p + yr.values[x.row]).values.astype(str), x.w.values)
    x = f[f.side == 'D']
    out['D'] = (x.row.values, x.p.values.astype(str), x.w.values)
    one('CALL', d.ocall)
    one('OFF', d.posteam + yr)
    one('DEF', d.defteam + yr)
    one('DCALL', d.dcall)
    one('GAME', d.game_id + d.posteam)

    if talent is not None:
        t = talent.set_index(['p', 'season'])
        for g, cols in TALENT.items():
            if g == 'QB':
                row, who, w = n, d.qb.values, np.ones(len(n))
            else:
                x = f[f.side == 'D'] if g == 'D' else offense[g]
                row, who, w = x.row.values, x.p.values, x.w.values
            v = t.reindex(pd.MultiIndex.from_arrays([who, d.season.values[row]]))[list(cols)].fillna(0).values
            r, k = np.repeat(row, len(cols)), np.tile(np.array(cols), len(row))
            z = (v / np.array([SCALE[c] for c in cols]) * w[:, None]).ravel()
            out['t:' + g] = (r[z != 0], k[z != 0], z[z != 0])
    return out
