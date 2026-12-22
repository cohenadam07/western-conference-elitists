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
KEYS = {'pass': ('QB', 'epadbx', 'epadb'), 'run': ('RB', 'epacarx', 'epacar')}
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
            'rusher_player_id weather temp wind roof surface aborted_play posteam_timeouts_remaining').split()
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
            out += [('c:design', '%s=%s' % (k, f[k].strip().upper() in ('TRUE', '1', '1.0')))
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
        if r['kind'] == 'run':
            e.append(('ME', r['who'], 1.))
        for i, w in men(r['game_id'], r['week'], a, 'O'):
            if r['kind'] == 'run' and i in (r['who'], r['qb']):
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
    out = {}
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
        block = {p: np.zeros(len(mine)) for p in spec.BLOCKERS[kind]}
        for h in (0, 1):
            eff = s.run(v, side != h)
            for p, names in spec.BLOCKERS[kind].items():
                block[p] = np.where(side == h, slope * sum(s.play(eff, b) for b in names), block[p])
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
    return out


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
    return bad


def main(y, page_path):
    with open(page_path) as f:
        page = json.load(f)
    with gzip.open(os.path.join(HERE, 'state.json.gz'), 'rt') as f:
        state = json.load(f)
    path = os.path.join(os.environ.get('NFL_AGG', 'agg'), 'adjepa_%d.json' % y)
    if state['season'] != y:
        got = [p['id'] for p in page['data'][str(y)]['players'] if 'epadbx' in p['m'] or 'epacarx' in p['m']]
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
