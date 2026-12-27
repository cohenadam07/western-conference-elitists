"""The gate: adjusted EPA for the season being played, worked out a second time by other code.

    python3 adjepa/check.py 2026 ../../public/football-savant-current.json

It reads the raw files itself (no code from plays.py, design.py or season.py's solver), builds its own list of plays,
finds the same effects one family at a time instead of all at once, and compares every man. It also asks what has to be
true whatever the method: the parts add up, a season's parts cancel out, and nobody is outside what football allows.
Exits 1 on any failure, which stops the refresh before anything is published.

A season the state was not built for must have no adjusted EPA at all. That is checked too, and is not a failure.
"""
import csv
import gzip
import hashlib
import json
import math
import os
import re
import sys
from collections import defaultdict

import numpy as np
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
import play_callers  # noqa: E402
import spec  # noqa: E402

RAW = os.environ.get('NFL_RAW', 'raw')
TOL = .002                          # EPA per play, for a man with 50 plays or more
KEYS = {'pass': ('QB', 'epadbx', 'epadb'), 'run': ('RB', 'epacarx', 'epacar'), 'punt': ('P', 'pepax', 'pepa')}
# {kind: (stat, positions, the card's count, the most one part may move it, the furthest it may be from zero)}, the last
# two for a man with 100 snaps, or 10 kicks
MORE = {'route': ('epasnx', ('WR', 'TE', 'RB'), 'opsnap', .08, .5), 'rush': ('rushepa', ('ED', 'DI', 'LB'), 'dpsnap', .03, .2),
        'cov': ('covepa', ('CB', 'S', 'LB'), 'dpsnap', .03, .3), 'stop': ('rsepa', ('ED', 'DI', 'LB', 'CB', 'S'), 'drsnap', 0, .2),
        'kick': ('fgpax', ('K',), None, .3, 2.)}
CATCHER = {'WR': 'WR', 'TE': 'TE', 'RB': 'RB', 'HB': 'RB', 'FB': 'RB'}
PLACE = {'CB': 'CB', 'DB': 'CB', 'S': 'S', 'SS': 'S', 'FS': 'S', 'SAF': 'S', 'LB': 'LB', 'ILB': 'LB', 'MLB': 'LB',
         'OLB': 'ED', 'DE': 'ED', 'DT': 'DI', 'NT': 'DI', 'DL': 'DI'}
MOVED = {'OAK': 'LV', 'SD': 'LAC', 'STL': 'LA', 'LAR': 'LA', 'JAC': 'JAX', 'WSH': 'WAS'}


def rows(*p):
    path = os.path.join(RAW, *p)
    if not os.path.exists(path):
        return []
    with open(path, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def fl(v, no=None):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return no
    return v if math.isfinite(v) else no


def step(v, edges):
    """Which gap between edges v falls in, right edge included; written as plays.py writes it."""
    if v is None or v <= edges[0] or v > edges[-1]:
        return 'nan'
    return '%.1f' % next(i for i, e in enumerate(edges[1:]) if v <= e)


def raw_plays(y):
    want = ('play_id game_id home_team season_type week posteam defteam yardline_100 half_seconds_remaining '
            'game_seconds_remaining down goal_to_go ydstogo play_type yards_gained shotgun no_huddle qb_dropback qb_kneel '
            'qb_spike qb_scramble score_differential wp epa qb_epa sack qb_hit two_point_attempt passer_player_id '
            'rusher_player_id receiver_player_id weather temp wind roof surface aborted_play posteam_timeouts_remaining').split()
    t = pq.read_table(os.path.join(RAW, 'pbp', 'pbp_%d.parquet' % y), columns=want).to_pylist()
    ftn = {(r['nflverse_game_id'], int(float(r['nflverse_play_id']))): r for r in rows('ftn_%d.csv' % y)}
    rushers = defaultdict(float)
    for r in t:
        f = ftn.get((r['game_id'], int(r['play_id'])))
        if f and r['play_type'] in ('pass', 'run') and r['epa'] is not None and r['posteam'] and not (
                r['qb_kneel'] or r['qb_spike'] or r['two_point_attempt']):
            rushers[r['game_id']] += fl(f.get('n_pass_rushers'), 0)
    games = {}
    for g in rows('schedules.csv'):
        if g['season'] == str(y):
            games[g['game_id']] = g
    pos = {p['gsis_id']: p['position'] for p in rows('players.csv') if p['gsis_id']}
    out, last, first, waiting = [], {}, {}, defaultdict(list)
    for r in sorted(t, key=lambda r: (r['game_id'], r['play_id'])):
        if r['play_type'] not in ('pass', 'run') or r['epa'] is None or not r['posteam'] or not r['defteam']:
            continue
        if r['qb_kneel'] or r['qb_spike'] or r['two_point_attempt']:
            continue
        r['f'] = ftn.get((r['game_id'], int(r['play_id'])))
        r['ok'] = bool(r['f'] and rushers[r['game_id']] > 20 and fl(r['f'].get('n_defense_box')) is not None)
        side = (r['game_id'], r['posteam'])
        if r['qb_dropback'] == 1:
            r['qb'] = r['passer_player_id'] or r['rusher_player_id']
            if r['qb']:
                last[side] = r['qb']
                first.setdefault(side, r['qb'])
                if r['qb_epa'] is not None:
                    r.update(kind='pass', who=r['qb'], y=r['qb_epa'])
                    out.append(r)
                spot = CATCHER.get(pos.get(r['receiver_player_id']))
                if spot and r['play_type'] == 'pass' and not r['sack']:
                    out.append({**r, 'kind': 'catch', 'who': r['receiver_player_id'], 'y': r['epa'], 'spot': spot})
        elif r['play_type'] == 'run' and not r['qb_scramble'] and not r['aborted_play']:
            if pos.get(r['rusher_player_id']) in ('RB', 'HB', 'FB'):
                r.update(kind='run', who=r['rusher_player_id'], y=r['epa'], qb=last.get(side))
                if not r['qb']:
                    waiting[side].append(r)
                out.append(r)
    for side, rs in waiting.items():
        for r in rs:
            r['qb'] = first.get(side)
    return [r for r in out if r['qb']], games, pos


def described(r, run):
    """[(block, key)] for the situation of one play."""
    indoor = r['roof'] in ('dome', 'closed')
    sky = (r['weather'] or '').lower()
    wet = (not indoor and re.search('rain|shower|drizzle|snow|flurr|wintry|sleet', sky) is not None
           and re.search('no rain|chance|0% rain', sky) is None)
    left = r['game_seconds_remaining'] or 0
    clock = 'h1' if left > 1800 else 'q3' if left > 900 else 'q4a' if left > 300 else 'q4b'
    down = int(r['down'] or 0)
    half = r['half_seconds_remaining']
    out = [('c:down', 'dd=%d_%s' % (down, step(r['ydstogo'], [0, 1, 2, 3, 4, 6, 9, 10, 14, 99]))),
           ('c:down', 'yl=' + step(r['yardline_100'], [0, 2, 5, 10, 15, 20, 30, 40, 50, 60, 75, 85, 95, 100])),
           ('c:down', 'gtg=%d' % (r['goal_to_go'] or 0)),
           ('c:score', 'sc=%s_%s' % (clock, step(r['score_differential'] or 0, [-99, -17, -9, -4, -1, 0, 3, 8, 16, 99]))),
           ('c:score', 'wp=' + step(r['wp'], [-.1, .02, .05, .1, .2, .35, .5, .65, .8, .9, .95, .98, 1.1])),
           ('c:score', 'two=%s%s' % (half is not None and half <= 120, r['posteam_timeouts_remaining'])),
           ('c:tempo', 'nh=%d' % (r['no_huddle'] or 0)),
           ('c:tempo', 'sg=%d%s' % (r['shotgun'] or 0, down >= 3))]
    if not run:
        out += [('c:weather', 'wind=' + step(0 if indoor else r['wind'], [-1, 0, 5, 10, 15, 20, 99])),
                ('c:weather', 'temp=' + step(70 if indoor else r['temp'], [-50, 25, 35, 45, 60, 80, 120])),
                ('c:weather', 'wet=%s' % wet), ('c:weather', 'dome=%s' % indoor),
                ('c:weather', 'grass=%s' % ('grass' in (r['surface'] or '')))]
    f = r['f']
    if f:
        if r['ok'] and not run:
            out += [('c:design', '%s%s=%s' % (k, '~' + r['spot'] if r['kind'] == 'catch' else '',
                                              f[k].strip().upper() in ('TRUE', '1', '1.0')))
                    for k in ('is_play_action', 'is_screen_pass', 'is_rpo', 'is_motion', 'is_trick_play')]
        box, rush = fl(f.get('n_defense_box'), 0), fl(f.get('n_pass_rushers'), 0)
        if box > 0:
            out.append(('c:box', 'box=%sb' % step(box, [0, 4, 5, 6, 7, 8, 9, 20])))
        if rush > 0 and not run:
            out.append(('c:coverage', 'rush=%sb' % step(rush, [0, 2, 3, 4, 5, 6, 20])))
    return out


def people(ps, y, games, pos):
    """Every play's men, coaches and teams as (block, key, weight)."""
    gsis = {}
    for p in rows('players.csv'):
        if p['pfr_id'] and p['gsis_id']:
            gsis.setdefault(p['pfr_id'], p['gsis_id'])
    share, met = defaultdict(list), set()
    for s in rows('snaps_%d.csv' % y):
        i, team = gsis.get(s['pfr_player_id']), MOVED.get(s['team'], s['team'])
        if i and (i, s['game_id'], team) not in met:
            met.add((i, s['game_id'], team))
            for side, col in (('O', 'offense_pct'), ('D', 'defense_pct')):
                if fl(s[col], 0) > 0:
                    share[s['game_id'], team, side].append((i, float(s[col])))
    counted = {(g, t) for g, t, _ in share}

    def men(game, week, team, side):
        # a game whose counts are not out yet borrows that team's last one that is
        while week and (game, team) not in counted:
            week -= 1
            game = next((g for g, t in counted if t == team and int(g.split('_')[1]) == week), game)
        return share[game, team, side]
    line, skill = {'T', 'G', 'C', 'OL', 'OT', 'OG', 'LS'}, {'WR', 'TE', 'RB', 'FB', 'HB'}
    import pandas as pd
    sched = play_callers.fix_head_coaches(pd.DataFrame(list(games.values())).assign(season=y))
    head = {g['game_id']: g for g in sched.to_dict('records')}
    memo = {}

    def coach(team, side, week, game):
        k = (team, side, week, game)
        if k not in memo:
            c = play_callers.caller(y, team, side, week)
            g = head[game]
            memo[k] = (c or (None,))[0] or g['home_coach' if MOVED.get(team, team) == MOVED.get(g['home_team'], g['home_team'])
                                              else 'away_coach']
        return memo[k]
    out = []
    for r in ps:
        a, b = MOVED.get(r['posteam'], r['posteam']), MOVED.get(r['defteam'], r['defteam'])
        e = [('QB', r['qb'], 1.), ('OFF', '%s|%d' % (a, y), 1.), ('DEF', '%s|%d' % (b, y), 1.),
             ('GAME', r['game_id'] + a, 1.), ('CALL', coach(r['posteam'], 'O', r['week'], r['game_id']), 1.),
             ('DCALL', coach(r['defteam'], 'D', r['week'], r['game_id']), 1.)]
        if r['kind'] != 'pass':
            e.append(('ME', r['who'], 1.))
        if r['kind'] == 'catch':
            e.append(('DEFp', '%s|%d|%s' % (b, y, r['spot']), 1.))
        for i, w in men(r['game_id'], r['week'], a, 'O'):
            if r['kind'] != 'pass' and i in (r['who'], r['qb']):
                continue
            g = 'OL' if pos.get(i) in line else 'SK' if pos.get(i) in skill else None
            if g:
                e.append((g, i, w))
        e += [('D', i, w) for i, w in men(r['game_id'], r['week'], b, 'D')]
        out.append(e)
    return out


class Sweep:
    """The same effects found by going round the families one at a time, each explained by what the others leave over,
    until nothing moves."""

    def __init__(self, known, men, model, st):
        self.model, self.st, sp = model, st, spec.SPREAD[model]
        self.n = len(men)
        self.known = np.array([sum(st['c'].get(b, {}).get(k, 0.) for b, k in e) for e in known])
        self.fam = {}
        for b in sorted({b for e in men for b, _, _ in e} & set(sp)):
            ix, r, c, w = {}, [], [], []
            for i, e in enumerate(men):
                for q, k, v in e:
                    if q == b:
                        r.append(i)
                        c.append(ix.setdefault(k, len(ix)))
                        w.append(v)
            pri = [st['p'].get(b, {}).get(k, (0., sp[b] ** 2)) for k in ix]
            self.fam[b] = (list(ix), np.array(r), np.array(c), np.array(w), np.array([p[0] for p in pri]),
                           spec.NOISE[model] / np.array([p[1] + sp.get(b + 's', 0.) ** 2 for p in pri]))

    def run(self, y, use):
        y = np.where(use, y - self.known, 0.)
        eff = {b: f[4].copy() for b, f in self.fam.items()}
        fit = {b: self.play(eff, b) for b in self.fam}
        mean = 0.
        gram = {}
        for b, (k, r, c, w, m, pen) in self.fam.items():
            x = np.zeros((self.n, len(k)))
            np.add.at(x, (r, c), w)
            x *= use[:, None]
            gram[b] = np.linalg.inv(x.T @ x + np.diag(pen)), x
        for turn in range(4000):
            moved = 0.
            total = sum(fit.values())
            new = (y - total)[use].sum() / (use.sum() + spec.NOISE[self.model])
            moved, mean = abs(new - mean), new
            for b, (k, r, c, w, m, pen) in self.fam.items():
                inv, x = gram[b]
                e = inv @ (x.T @ (y - mean - (total - fit[b])) + pen * m)
                moved = max(moved, np.abs(e - eff[b]).max())
                eff[b] = e
                now = self.play(eff, b)
                total = total - fit[b] + now
                fit[b] = now
            if moved < 1e-6:
                return eff
        raise SystemExit('check.py: the %s sweep never settled' % self.model)

    def play(self, eff, b):
        if b not in self.fam:                          # no snap counts yet, so no linemen
            return np.zeros(self.n)
        k, r, c, w, _, _ = self.fam[b]
        return np.bincount(r, eff[b][c] * w, minlength=self.n)


def again(y, state):
    """{kind: {player: (plays, plain EPA, {part: EPA per play})}} from the raw files."""
    ps, games, pos = raw_plays(y)
    out, brought = {}, [b for b in spec.OFFENSE if not b.startswith('t:') and not b.endswith('s')]
    for kind in ('pass', 'run'):
        mine = [r for r in ps if r['kind'] == kind]
        known, men = [described(r, kind == 'run') for r in mine], people(mine, y, games, pos)
        epa = np.array([r['y'] for r in mine])
        if kind == 'pass':
            v = np.array([1. if r['qb_hit'] or r['sack'] else 0. for r in mine])
        else:
            gain = [r['yards_gained'] or 0 for r in mine]
            v = np.array([1.2 * max(g, -6) if g < 0 else g if g <= 4 else 4 + .5 * (g - 4) if g <= 10 else 7. for g in gain])
        v = (v - v.mean()) / v.std(ddof=1)
        model, slope = spec.LINE[kind]
        side = np.array([int(hashlib.md5(r['game_id'].encode()).hexdigest(), 16) % 2 for r in mine])
        s = Sweep(known, men, model, state[model])
        block, whole, offense = {p: np.zeros(len(mine)) for p in spec.BLOCKERS[kind]}, np.zeros(len(mine)), None
        for h in (0, 1):
            eff = s.run(v, side != h)
            for p, names in spec.BLOCKERS[kind].items():
                block[p] = np.where(side == h, slope * sum(s.play(eff, b) for b in names), block[p])
            whole = np.where(side == h, sum(s.play(eff, b) for b in brought), whole)
        s = Sweep(known, men, kind, state[kind])
        eff = s.run(epa - sum(block.values()), np.ones(len(mine), bool))
        part = {}
        for p, names in spec.PARTS[kind]:
            t = block[p] if p in block else sum(s.play(eff, b) for b in names if b in s.fam)
            part[p] = -(t + np.array([sum(state[kind]['c'].get(b, {}).get(k, 0.) for b, k in e if b in names) for e in known]))
        reg = np.array([r['season_type'] == 'REG' for r in mine])
        who = np.array([r['who'] for r in mine])
        ids, at = np.unique(who[reg], return_inverse=True)
        n = np.bincount(at)
        raw = np.bincount(at, epa[reg]) / n
        part = {p: np.bincount(at, t[reg] - t[reg].mean()) / n for p, t in part.items()}
        out[kind] = {i: (int(n[j]), raw[j], {p: t[j] for p, t in part.items()}) for j, i in enumerate(ids)}
        if kind == 'pass':
            offense = block['line'].copy()
            for h in (0, 1):
                eff = s.run(epa - sum(block.values()), side != h)
                offense += np.where(side == h, sum(s.play(eff, b) for b in brought if b in s.fam), 0)
            sky = np.array([sum(state[kind]['c']['c:weather'].get(k, 0.) for b, k in e if b == 'c:weather') for e in known])
            out.update(defenders(y, mine, men, reg, pos, offense, whole, sky))
    out['route'] = targets([r for r in ps if r['kind'] == 'catch'], y, games, pos, state['catch'])
    out.update(run_stops(y, ps, pos))
    out.update(kicks(y, state))
    return out


def targets(mine, y, games, pos, st):
    """Totals over each receiver's targets, against the average target to his position."""
    known, men = [described(r, False) for r in mine], people(mine, y, games, pos)
    epa, spot = np.array([r['y'] for r in mine], float), np.array([r['spot'] for r in mine])
    s = Sweep(known, men, 'catch', st)
    eff = s.run(epa - np.array([epa[spot == p].mean() for p in spot]), np.ones(len(mine), bool))
    reg = np.array([r['season_type'] == 'REG' for r in mine])
    out = {}
    for i, r in enumerate(mine):
        if reg[i]:
            row = out.setdefault(r['who'], [0, 0., {}])
            row[0] += 1
            row[1] += r['y']
    for p, names in spec.PARTS['catch']:
        t = sum(s.play(eff, b) for b in names if b in s.fam) + np.array(
            [sum(st['c'].get(b, {}).get(k, 0.) for b, k in e if b in names) for e in known], float)
        for q in set(spot):
            t[spot == q] -= t[(spot == q) & reg].mean()
        for i, r in enumerate(mine):
            if reg[i]:
                out[r['who']][2][p] = out[r['who']][2].get(p, 0.) - t[i]
    return out


def defenders(y, mine, men, reg, pos, offense, whole, sky):
    """What each man allowed in coverage and took away rushing the passer, game by game from the charting."""
    import others as O
    gsis = {}
    for p in rows('players.csv'):
        if p['pfr_id'] and p['gsis_id']:
            gsis.setdefault(p['pfr_id'], p['gsis_id'])
    line = {}
    for r in rows('advw_def_%d.csv' % y):
        i = gsis.get(r['pfr_player_id'])
        if i:
            line.setdefault((i, r['game_id']), {k: fl(v, 0.) for k, v in r.items() if k.startswith('def_')})
    if not line:
        return {'cov': {}, 'rush': {}}
    # a game is charted once anybody in it has a target, a hurry or a hit; one with sacks alone never was (B534)
    seen = {g for (_, g), r in line.items() if r['def_targets'] + r['def_times_hurried'] + r['def_times_hitqb'] > 0}
    line = {k: r for k, r in line.items() if k[1] in seen}
    played = {mine[j]['game_id'] for j in np.where(reg)[0]}
    base = [v[reg].mean() for v in (offense, whole, sky)]
    met = {}
    for j in np.where(reg)[0]:
        g = mine[j]['game_id']
        if g in seen:
            for b, i, w in men[j]:
                if b == 'D':
                    q = met.setdefault(i, [0., 0., 0., 0.])
                    q[0] += w
                    for c, v in enumerate((offense, whole, sky)):
                        q[c + 1] += w * (v[j] - base[c])
    allowed, saved = {}, {}
    for i in met:
        l = [line[i, g] for g in played if (i, g) in line]
        allowed[i] = sum(O.TARGET['one'] * r['def_targets'] + sum(v * r[c] for c, v in O.TARGET.items() if c != 'one') for r in l)
        saved[i] = sum(v * r[c] for r in l for c, v in O.PRESSURE.items())
    out = {'cov': {}, 'rush': {}}
    for spot in ('CB', 'S', 'LB', 'ED', 'DI'):
        us = [i for i in met if PLACE.get(pos.get(i), 'LB') == spot and met[i][0] >= 1]
        usual = sum(saved[i] for i in met if PLACE.get(pos.get(i), 'LB') == spot) / max(sum(met[i][0] for i in met if PLACE.get(pos.get(i), 'LB') == spot), 1)
        for i in us:
            n, off, hot, air = met[i]
            a, c = O.FACED[spot if spot in ('CB', 'S') else 'LB']
            out['cov'][i] = (n, allowed[i], {'off': -a * off / n, 'wx': -c * air / n})
            rate = (saved[i] + usual * O.STEADY) / (n + O.STEADY)
            out['rush'][i] = (n, saved[i], {'off': -O.GIVES * rate * hot / n})
    return out


def run_stops(y, ps, pos):
    want = ['game_id', 'play_id', 'season_type', 'play_type', 'epa', 'posteam', 'defteam', 'qb_dropback', 'qb_scramble',
            'qb_kneel', 'qb_spike', 'aborted_play', 'two_point_attempt']
    who = [a + '_%d_player_id' % i for a, n in (('solo_tackle', 2), ('assist_tackle', 4), ('tackle_with_assist', 2))
           for i in range(1, n + 1)]
    out = {}
    for r in pq.read_table(os.path.join(RAW, 'pbp', 'pbp_%d.parquet' % y), columns=want + who).to_pylist():
        if (r['play_type'] == 'run' and r['season_type'] == 'REG' and r['epa'] is not None and r['epa'] < 0 and r['posteam']
                and r['defteam'] and not any(r[c] for c in want[7:])):
            men = {r[c] for c in who if r[c]}
            for i in men:
                n, v, _ = out.get(i, (0., 0., {}))
                out[i] = (n + 1 / len(men), v - r['epa'] / len(men), {})
    return {'stop': out}


def kicks(y, state):
    want = ['season_type', 'field_goal_attempt', 'field_goal_result', 'kick_distance', 'punt_attempt', 'epa', 'wind', 'temp',
            'roof', 'surface', 'weather', 'home_team', 'defteam', 'yardline_100', 'kicker_player_id', 'punter_player_id']
    fg, pu, sp = {}, [], state['punt']

    def chance(b, x):
        return 1 / (1 + math.exp(-sum(p * q for p, q in zip(b, x))))
    for r in pq.read_table(os.path.join(RAW, 'pbp', 'pbp_%d.parquet' % y), columns=want).to_pylist():
        if r['season_type'] != 'REG':
            continue
        indoor, sky = r['roof'] in ('dome', 'closed'), (r['weather'] or '').lower()
        wind = 0. if indoor else (8. if r['wind'] is None else r['wind']) / 10
        cold = 0. if indoor else max(0., 50 - (60. if r['temp'] is None else r['temp'])) / 10
        wet = float(not indoor and re.search('rain|shower|drizzle|snow|flurr|wintry|sleet', sky) is not None
                    and re.search('no rain|chance|0% rain', sky) is None)
        high, grass = float(r['home_team'] == 'DEN'), float('grass' in (r['surface'] or ''))
        if r['field_goal_attempt'] == 1 and r['field_goal_result'] in ('made', 'missed') and r['kicker_player_id'] and r['kick_distance']:
            d, t = r['kick_distance'] / 10, (y - 2016) / 5
            x, far = [1, d, max(d - 3.5, 0), max(d - 4.5, 0), max(d - 5.3, 0), t, t * d, t * t], max(d - 3, 0)
            a = chance(state['kick']['bare'], x)
            b = chance(state['kick']['full'], x + [wind, wind * far, cold, cold * far, wet, wet * far, high * far, indoor, grass])
            n, v, w = fg.get(r['kicker_player_id'], (0, 0., 0.))
            fg[r['kicker_player_id']] = n + 1, v + 3 * ((r['field_goal_result'] == 'made') - a), w + 3 * (a - b)
        elif r['punt_attempt'] == 1 and r['punter_player_id'] and r['epa'] is not None:
            yl = r['yardline_100']
            edges = [0, 38, 42, 46, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100]
            at = sp['spot'].get(str(next((i for i, e in enumerate(edges[1:]) if yl is not None and yl <= e), -1)), 0.)
            pu.append((r['punter_player_id'], r['defteam'], r['epa'], at,
                       sum(p * q for p, q in zip(sp['wx'], [wind, wind * wind, cold, wet, indoor, high, grass]))))
    # return teams and punters in turn, until neither moves
    left = [max(-4, min(4, e)) - a - w for _, _, e, a, w in pu]
    pull, eff = sp['noise'] / .05 ** 2, [defaultdict(float), defaultdict(float)]
    mean = 0.
    for _ in range(3000):
        moved = 0.
        for k in (0, 1):
            s, n = defaultdict(float), defaultdict(int)
            for p, v in zip(pu, left):
                s[p[k]] += v - mean - eff[1 - k][p[1 - k]]
                n[p[k]] += 1
            for q in s:
                new = s[q] / (n[q] + pull)
                moved, eff[k][q] = max(moved, abs(new - eff[k][q])), new
        mean = sum(v - eff[0][p[0]] - eff[1][p[1]] for p, v in zip(pu, left)) / max(len(pu), 1)
        if moved < 1e-9:
            break
    out, avg = {}, [sum(f(p) for p in pu) / max(len(pu), 1) for f in (lambda p: p[3], lambda p: p[4], lambda p: eff[1][p[1]])]
    for i in {p[0] for p in pu}:
        us = [p for p in pu if p[0] == i]
        m = len(us)
        out[i] = (m, sum(p[2] for p in us) / m, {'spot': avg[0] - sum(p[3] for p in us) / m, 'wx': avg[1] - sum(p[4] for p in us) / m,
                                               'ret': avg[2] - sum(eff[1][p[1]] for p in us) / m})
    return {'punt': out, 'kick': {i: (n, v, {'wx': w / n}) for i, (n, v, w) in fg.items()}}


def snap_problems(played, counts):
    """played: {(game, team): week}. counts: rows of the snap file. Eleven men a side, and never far behind the games."""
    bad, total, seen = [], defaultdict(float), set()
    for s in counts:
        k = (s['game_id'], MOVED.get(s['team'], s['team']))
        if (k, s['pfr_player_id']) not in seen:
            seen.add((k, s['pfr_player_id']))
            for col in ('offense_pct', 'defense_pct'):
                total[k, col] += fl(s[col], 0)
    for (k, col), v in total.items():
        if v > 11.5:
            bad.append('%s %s: the snap counts have %.1f men on the field (%s)' % (*k, v, col))
    late = [k for k in played if (k, 'offense_pct') not in total]
    if max(played.values(), default=0) >= 3 and len(late) > len(played) / 4:
        bad.append('snap counts are missing for %d of %d team games' % (len(late), len(played)))
    return bad


def problems(y, first, second, page):
    """Everything wrong with the published numbers, in words. first: agg/adjepa file; second: again(); page: the card file."""
    bad = []
    men = {p['id']: p for p in page['data'][str(y)]['players']}
    for kind, (pos, key, plain) in KEYS.items():
        a, b = first[kind], second[kind]
        if set(a) != set(b):
            bad.append('%s: %d men in one calculation and not the other' % (kind, len(set(a) ^ set(b))))
        gap = 0.
        for i in set(a) & set(b):
            if a[i][0] != b[i][0]:
                bad.append('%s %s: %d plays against %d' % (kind, i, a[i][0], b[i][0]))
            d = max([abs(a[i][1] - b[i][1])] + [abs(a[i][2][p] - b[i][2][p]) for p in a[i][2]])
            if a[i][0] >= 50:
                gap = max(gap, d)
                if d > TOL:
                    bad.append('%s %s: the two calculations differ by %.4f' % (kind, i, d))
        total = sum(v[0] for v in a.values())
        for p in set(next(iter(b.values()))[2]) - set(next(iter(a.values()))[2]):
            if any(abs(v[2][p]) > 1e-9 for v in b.values()):
                bad.append('%s: "%s" was left out, and the second calculation has it' % (kind, p))
        for p in next(iter(a.values()))[2]:
            m = sum(v[0] * v[2][p] for v in a.values()) / total
            if abs(m) > 1e-4:
                bad.append('%s: "%s" averages %.5f over the league, not zero' % (kind, p, m))
        shown = [p for p in men.values() if key in p['m']]
        for p in shown:
            if p['pos'] != pos or 'ax' not in p:
                bad.append('%s %s has %s without its parts' % (p['pos'], p['id'], key))
            elif abs(p['m'][plain] + sum(p['ax'].values()) - p['m'][key]) > 1.5e-4:
                bad.append('%s: the parts do not add up to %s' % (p['id'], key))
            elif p['id'] in a and a[p['id']][0] >= 50 and max(abs(v) for v in p['ax'].values()) > .15:
                bad.append('%s: one part moves him %.3f a play' % (p['id'], max(map(abs, p['ax'].values()))))
            if p['id'] in a and kind == 'pass' and abs(p['m'][plain] - a[p['id']][1]) > 1e-3:
                bad.append('%s: %s on the card is not the one that was adjusted' % (p['id'], plain))
        lost = [p['id'] for p in men.values() if p['pos'] == pos and plain in p['m'] and p['id'] in a and key not in p['m']]
        if lost:
            bad.append('%s missing for %d men who have %s' % (key, len(lost), plain))
        print('%s: %d men twice, largest gap for a man with 50 plays %.5f; %d on cards' % (kind, len(set(a) & set(b)), gap, len(shown)))
    for kind, (key, where, den, most, far) in MORE.items():
        a, b = first.get(kind, {}), second[kind]
        # a man under one snap can fall either side of the line
        if {i for i in set(a) ^ set(b) if (a.get(i) or b.get(i))[0] > 1.01}:
            bad.append('%s: %d men in one calculation and not the other' % (kind, len(set(a) ^ set(b))))
        gap, enough = 0., 10 if kind in ('kick', 'stop') else 50      # kicks and stops, not snaps
        for i in set(a) & set(b):
            n = max(b[i][0], 1)
            if abs(a[i][0] - b[i][0]) > .02 + 1e-3 * n:
                bad.append('%s %s: %.1f plays against %.1f' % (kind, i, a[i][0], b[i][0]))
            d = max([abs(a[i][1] - b[i][1]) / n] + [abs(v - b[i][2].get(p, 0.)) / (n if kind == 'route' else 1) for p, v in a[i][2].items()])
            if n >= enough:
                gap = max(gap, d)
                if d > TOL:
                    bad.append('%s %s: the two calculations differ by %.4f' % (kind, i, d))
        shown = [p for p in men.values() if key in p['m']]
        for p in shown:
            if p['pos'] not in where or (p['id'] not in b and kind not in ('route', 'stop')):
                bad.append('%s %s should not have %s' % (p['pos'], p['id'], key))
                continue
            n, total, parts = b.get(p['id'], (0, 0., {}))
            by = p['d'].get(den) if den else n
            if not by:
                bad.append('%s has %s and no count to divide it by' % (p['id'], key))
                continue
            if by < (10 if kind == 'kick' else 100):
                continue
            want = total / by + sum(v / (by if kind == 'route' else 1) for v in parts.values())
            if abs(want - p['m'][key]) > TOL:
                bad.append('%s: %s on the card is %.4f and should be %.4f' % (p['id'], key, p['m'][key], want))
            axs = (p.get('axs') or {}).get(key) or {}
            if abs(p['m'][key]) > far or any(abs(v) > most for v in axs.values()):
                bad.append('%s: %s of %.3f, parts %s, is out of range' % (p['id'], key, p['m'][key], axs))
        lost = [p['id'] for p in men.values() if p['pos'] in where and p['id'] in a and key not in p['m']
                and (p['d'].get(den) if den else True)]
        if lost:
            bad.append('%s missing for %d men who should have it' % (key, len(lost)))
        print('%s: %d men twice, largest gap for a man with %d plays %.5f; %d on cards' % (kind, len(set(a) & set(b)), enough, gap, len(shown)))
    return bad


def main(y, page_path):
    with open(page_path) as f:
        page = json.load(f)
    with gzip.open(os.path.join(HERE, 'state.json.gz'), 'rt') as f:
        state = json.load(f)
    path = os.path.join(os.environ.get('NFL_AGG', 'agg'), 'adjepa_%d.json' % y)
    if state['season'] != y:
        got = [p['id'] for p in page['data'][str(y)]['players'] if any(k in p['m'] for k in [v[1] for v in KEYS.values()] + [v[0] for v in MORE.values()])]
        if got and str(y) not in json.load(gzip.open(os.path.join(HERE, 'past.json.gz'), 'rt')):
            print('FAILED: %d men have adjusted EPA in a season nothing was built for' % len(got))
            return 1
        print('::warning::Adjusted EPA is not being made for %d: its yearly state has not been built. See "Every August" '
              'in pipeline/football/adjepa/README.md.' % y)
        return 0
    with open(path) as f:
        first = json.load(f)
    t = pq.read_table(os.path.join(RAW, 'pbp', 'pbp_%d.parquet' % y), columns=['game_id', 'posteam', 'week']).to_pylist()
    played = {(r['game_id'], MOVED.get(r['posteam'], r['posteam'])): r['week'] for r in t if r['posteam']}
    bad = snap_problems(played, rows('snaps_%d.csv' % y)) + problems(y, first, again(y, state), page)
    for b in bad[:20]:
        print('FAILED: ' + b)
    if len(bad) > 20:
        print('... and %d more' % (len(bad) - 20))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(int(sys.argv[1]), sys.argv[2]))
