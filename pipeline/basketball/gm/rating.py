"""
rating.py: how good each player was in a season, for GM Savant (2.0.1, Dec 23, 2026; Savant value alone until then).

It is the one player rating the Value tab uses (pipeline/basketball/contract_value/mix.py), so the two pages never disagree on a player:

  1. his box score that season: BPM and Savant value, offense and defense apart, at mix.json's weights (every season since 1979-80);
  2. what his lineups did beyond it, over that season and the five before (from 2005-06, when it starts).

public/contract-value/court/<season>.json holds both from 2005-06 on; before that the box score part is worked out here the same way.
The third, small part of that rating, how often he starts, is left out: it says what his coach thinks, not what he gave the team.
Value is points above a replacement-level player at his position, Savant value's own definition (the 25th percentile of qualified men).

Why (tests in README.md): summed by team, it goes with a season's net rating better than Savant value in 44 of 44 seasons since 1979-80,
and GM Savant's own forecast built on it tells the next season's teams better in 35 of 37.
"""
import json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
MIX = os.path.join(REPO, 'pipeline', 'basketball', 'contract_value', 'mix.json')
COURT = os.path.join(REPO, 'public', 'contract-value', 'court')
CARDS = os.path.join(REPO, 'public')
THIN = 400                 # possessions of what his minutes a game say of him, in with his own box score (mix.THIN)
SURE = 1500                # possessions in a season to count in what minutes a game say
FIRST = 2006               # the first season with lineups in the rating (2005-06)


def sources(current):
    """The files past seasons' ratings depend on: the weights and every season's file but the one in progress."""
    d = sorted(f for f in os.listdir(COURT) if f.endswith('.json') and f != current + '.json') if os.path.isdir(COURT) else []
    return [os.path.abspath(__file__), MIX] + [os.path.join(COURT, f) for f in d]


def cards(files=('savant-data.json', 'savant-current.json')):
    """{(season, id): (BPM on offense, BPM on defense, usage)} off NBA Savant's cards."""
    out = {}
    for f in files:
        p = os.path.join(CARDS, f)
        for s, x in (json.load(open(p))['data'] if os.path.exists(p) else {}).items():
            for q in x['players']:
                out[(s, q['id'])] = tuple(((q['m'].get(k) or {}).get('season') or {}).get('v') for k in ('obpm', 'dbpm', 'usg'))
    return out


def box(rows, bpm):
    """{id: his box score's rating, points per 100}: a season's rows (value.py's, with their rate), each part against the league that season."""
    n = np.array([r['poss'] for r in rows], float)
    x = np.array([[*(np.nan if v is None else v for v in bpm.get((r['season'], r['id']), (None, None, None))[:2]), r['rate']] for r in rows], float)
    has = ~np.isnan(x) * n[:, None]
    return n, x - (np.nan_to_num(x) * has).sum(0) / np.maximum(has.sum(0), 1)


def usual(seasons):
    """What a man's minutes a game say of each part before his box score does: a level and a step per minute, from every season of SURE possessions."""
    a, b = [], []
    for rows, n, x in seasons:
        for r, k, v in zip(rows, n, x):
            if k >= SURE and not np.isnan(v).any() and r['gp']:
                a.append((1.0, r['min'] / r['gp'])), b.append(v)
    a, b = np.array(a), np.array(b)
    return np.linalg.solve(a.T @ a, a.T @ b).T


def rate(rows, n, x, u, mix):
    """{id: rating, points per 100}."""
    s = rows[0]['season']
    p = os.path.join(COURT, s + '.json')
    court = json.load(open(p)) if int(s[:4]) + 1 >= FIRST and os.path.exists(p) else {}
    (oo, dd, os_, ds), w = mix['start'], mix['weights']
    out = {}
    for r, k, v in zip(rows, n, x):
        c = court.get(str(r['id']))
        if c and c[3] is not None:
            out[r['id']] = c[3] + (c[1] or 0.0)
            continue
        z = u @ [1.0, r['min'] / r['gp'] if r['gp'] else 0.0]
        got = np.where(np.isnan(v), 0.0, k)
        z = (got * np.nan_to_num(v) + THIN * z) / (got + THIN)
        out[r['id']] = float(w['off'] * (oo * z[0] + os_ * z[2]) + w['def'] * (dd * z[1] + ds * z[2]))
    return out


def values(S, bpm, pctile, repl_pct, u=None):
    """Sets rating, repl and value on every row of every season in S ({season: rows}); returns usual(), kept for the nightly run."""
    mix = json.load(open(MIX))
    P = {s: (rs, *box(rs, bpm)) for s, rs in ((s, [r for r in rs if r.get('rate') is not None]) for s, rs in S.items()) if rs}
    u = usual(P.values()) if u is None else np.array(u)
    for s, (rows, n, x) in P.items():
        R = rate(rows, n, x, u, mix)
        repl = {pos: pctile(sorted(R[r['id']] for r in rows if r['pos'] == pos and r['q']), repl_pct) if any(r['q'] and r['pos'] == pos for r in rows) else 0.0
                for pos in {r['pos'] for r in rows}}
        for r in rows:
            r['rating'], r['repl'] = R[r['id']], repl[r['pos']]
            r['value'] = (r['rating'] - r['repl']) * r['poss'] / 100.0
            r['usg'] = bpm.get((s, r['id']), (None, None, None))[2]
    return u.tolist()
