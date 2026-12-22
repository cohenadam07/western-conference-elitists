"""The numbers patch_b264.py put into the finished seasons, worked out a second time from the raw plays.

    NFL_RAW=raw python3 check_b264.py <folder laid out like public/>

Uses none of the pipeline's code but the club-code table: play-by-play for passing, long kicks, yards after the catch,
dropbacks and a coach's points per play, the league schedule for who played whom, and FTN's file for catchable throws.
NFL_PLAYS is a folder with the nfl.plays files the Data Room published before the patch (nfl-plays-1999.json.gz and on).
The dropback numbers of 1999 to 2005 are held to those plays: nflverse has since revised their expected points and
relabelled some throws as spikes.

Prints how many values agree and lists the ones that do not. nflverse's stat lines and its play-by-play disagree on a
throw here and there, so a passing or receiving value may differ on up to 1 in 200. Catchable throws may differ on 1 in
100: FTN has changed a few plays since. A kick, a coaching value or the
tries behind a rate may not differ at all, and a career rate by no more than one play. Exits 1 past that.
"""
import collections
import glob
import gzip
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from teams import CANON, canon  # noqa: E402

RAW = os.environ.get('NFL_RAW', 'raw')
PLAYS = os.environ['NFL_PLAYS']
PUB = sys.argv[1]
COLS = ['game_id', 'play_id', 'week', 'season_type', 'play_type', 'two_point_attempt', 'qb_spike', 'sack', 'pass_attempt', 'complete_pass', 'interception',
        'pass_touchdown', 'passing_yards', 'yards_gained', 'passer_player_id', 'receiver_player_id', 'yards_after_catch',
        'posteam', 'defteam', 'epa', 'shotgun', 'field_goal_attempt', 'field_goal_result', 'kick_distance', 'kicker_player_id',
        'down', 'yardline_100', 'first_down', 'touchdown', 'td_team', 'qb_scramble', 'rusher_player_id', 'extra_point_attempt',
        'extra_point_result']


def pbp(y):
    p = pd.read_parquet(os.path.join(RAW, 'pbp', 'pbp_%d.parquet' % y) if os.path.isdir(os.path.join(RAW, 'pbp'))
                        else os.path.join(RAW, 'pbp_%d.parquet' % y), columns=COLS)
    p = p[p.season_type == 'REG']
    return p


def passing(p, by):
    x = p[(p.two_point_attempt != 1) & p.passer_player_id.notna()]
    sk = x[x.sack == 1]
    th = x[(x.sack != 1) & (x.pass_attempt == 1)]
    k = lambda f: [f[c] for c in by]
    t = pd.DataFrame({'att': th.groupby(k(th)).size(), 'yds': th.groupby(k(th)).passing_yards.sum(),
                      'td': th.groupby(k(th)).pass_touchdown.sum(), 'int': th.groupby(k(th)).interception.sum()})
    t = t.join(pd.DataFrame({'sk': sk.groupby(k(sk)).size(), 'lost': -sk.groupby(k(sk)).yards_gained.sum()}), how='outer').fillna(0)
    t['anya'] = (t.yds + 20 * t.td - 45 * t['int'] - t.lost) / (t.att + t.sk)
    return t


def kicks(p, by):
    x = p[(p.field_goal_attempt == 1) & (p.kick_distance >= 50) & p.kicker_player_id.notna()]
    g = x.groupby([x[c] for c in by])
    return pd.DataFrame({'n': g.size(), 'made': g.field_goal_result.apply(lambda s: (s == 'made').sum())})


def after_catch(p):
    x = p[(p.complete_pass == 1) & (p.two_point_attempt != 1) & p.receiver_player_id.notna()]
    return x.groupby('receiver_player_id').agg(n=('complete_pass', 'size'), yac=('yards_after_catch', 'sum'))


def coached(p, g, S, y, seen, off):
    """NFL Coaching: the seasons of a club that has since moved, and the defence of everyone who visited one."""
    plays = p[p.play_type.isin(['pass', 'run']) & p.posteam.notna()]
    o = plays.groupby(['game_id', 'posteam']).agg(n=('epa', 'size'), k=('epa', 'count'), epa=('epa', 'sum'))
    for name, c in S['coaches'].items():
        for s in c['seasons']:
            if s['season'] != y or '/' in s['team']:
                continue
            t = canon(s['team'])
            home, away = g[g.home_coach.str.strip() == name], g[g.away_coach.str.strip() == name]
            visited = any(h in CANON for h in away.home_team)
            if s['team'] not in CANON and not visited or len(home) + len(away) != s['w'] + s['l'] + s['t']:
                continue
            games = [(i, canon(x)) for i, x in zip(home.game_id, home.away_team)] + [(i, canon(x)) for i, x in zip(away.game_id, away.home_team)]
            for key, rows in (('def_epa', [o.loc[x] for x in games if x in o.index]),
                              ('off_epa', [o.loc[(i, t)] for i, _ in games if (i, t) in o.index] if s['team'] in CANON else [])):
                if rows:
                    v = sum(r.epa for r in rows) / sum(r.k for r in rows)
                    seen['coaching ' + key] += 1
                    if s.get(key) is None or abs(v - s[key]) > 0.00051:
                        off['coaching ' + key].append((abs(v - (s.get(key) or 9)), y, name, s['team'], s.get(key), v))


def lines(p, y, seen, off):
    """The game lines: each passer's ANY/A and each kicker's long tries, one game at a time."""
    q, k = passing(p, ['passer_player_id', 'week']), kicks(p, ['kicker_player_id', 'week'])
    for path in glob.glob(os.path.join(PUB, 'football-weekly', str(y), 'pack-*.json')):
        for i, r in json.load(open(path)).items():
            for w, v in zip(r['w'], r['m'].get('anya') or []):
                if v is not None and r['pos'] == 'QB' and (i, w) in q.index:
                    seen['game ANY/A'] += 1
                    e = abs(q.anya[(i, w)] - v)
                    if e > max(0.006, 0.006 * abs(v)):
                        off['game ANY/A'].append((round(e, 3), y, i, w, v, round(q.anya[(i, w)], 3)))
            if r['pos'] == 'K':
                n = len(r['w'])
                for w, v, a in zip(r['w'], r['m'].get('fg50') or [None] * n, r['d'].get('fga50') or [None] * n):
                    x = k.loc[(i, w)] if (i, w) in k.index else None
                    if v is None and x is None:
                        continue
                    seen['game 50+ field goals'] += 1
                    if x is None or v is None or a != x.n or abs(100 * x.made / x.n - v) > 0.06:
                        off['game 50+ field goals'].append((99, y, i, w, v, a, x is not None and (int(x.made), int(x.n))))


def dropbacks(y, rows, tm, seen, off):
    """1999 to 2005: throws, sacks and a listed quarterback's scrambles, counted off the play type and not off nflverse's
    dropback flag. Season, team and game (B391). A team may be two plays apart: ten in all, five scrambles by a passer
    with under five throws that season (Kordell Stewart 2005, Marques Tuiasosopo 2001, Daunte Culpepper 1999, Dameyune
    Craig 2000), which the site leaves out, and five by a receiver or back that the source itself calls dropbacks."""
    pos = pd.read_csv(os.path.join(RAW, 'players.csv'), usecols=['gsis_id', 'position'], low_memory=False)
    qbs = set(pos.gsis_id[pos.position == 'QB'])
    with gzip.open(os.path.join(PLAYS, 'nfl-plays-%d.json.gz' % y), 'rt') as f:
        j = json.load(f)
    p = pd.DataFrame(j['rows'], columns=j['columns'])
    p = p[(p.season_type == 'REG') & (p.two_point != 1)]
    ran = (p.play_type == 'run') & (p.scramble == 1) & p.rusher_id.isin(qbs)
    x = p[(p.play_type == 'pass') | ran].assign(ran=ran)
    x['who'] = x.passer_id.where(~x.ran, x.rusher_id)
    q = x.groupby('who').agg(n=('ran', 'size'), ran=('ran', 'sum'), epa=('qb_epa', 'sum'))
    w = x.groupby(['who', 'week']).agg(n=('ran', 'size'), epa=('qb_epa', 'sum'))
    for r in rows:
        if r['pos'] == 'QB' and r['qualified'] and r['id'] in q.index:
            seen['dropbacks'] += 1
            v = q.loc[r['id']]
            if abs(v.epa / v.n - r['m']['epadb']) > 0.0021 or abs(100 * v.ran / v.n - r['m']['scrrate']) > 0.26 or abs(v.n - r['d']['db']) > 1:
                off['dropbacks'].append((round(abs(v.epa / v.n - r['m']['epadb']), 4), y, r['name'], r['m']['epadb'], round(v.epa / v.n, 4),
                                         r['m']['scrrate'], round(100 * v.ran / v.n, 2), r['d']['db'], int(v.n)))
    t = x.groupby('posteam').agg(n=('ran', 'size'), epa=('epa', 'sum'))
    for k, r in tm.items():
        seen['team dropbacks'] += 1
        if abs(t.n[k] - r['o']['db']) > 2 or abs(t.epa[k] - r['o']['pepa']) > 2.1:
            off['team dropbacks'].append((round(abs(t.epa[k] - r['o']['pepa']), 2), y, k, r['o']['db'], int(t.n[k]), r['o']['pepa'], round(t.epa[k], 2)))
    for path in glob.glob(os.path.join(PUB, 'football-weekly', str(y), 'pack-*.json')):
        for i, r in json.load(open(path)).items():
            for wk, v, n in zip(r['w'], r['m'].get('epadb') or [], r['d'].get('db') or []) if r['pos'] == 'QB' else ():
                if v is not None and (i, wk) in w.index and n >= 5:
                    seen['game EPA / dropback'] += 1
                    e = w.epa[(i, wk)] / w.n[(i, wk)]
                    if abs(e - v) > max(0.006, 0.006 * abs(v)):
                        off['game EPA / dropback'].append((round(abs(e - v), 3), y, i, wk, v, round(e, 3), n, int(w.n[(i, wk)])))


PARTS = {'td3conv': 'td3', 'rztd': 'rzdb', 'rztdcar': 'rzcar', 'patpct': 'pata'}      # a rate, and what a career weighs it by
FULL = {'td3conv': 'db', 'rztd': 'db', 'rztdcar': 'car', 'patpct': 'g'}              # what it was weighed by before


def parts(p, rows, y, seen, off, careers):
    """How many tries are behind a season's third-down, red-zone and extra-point rates, and what a career comes to when
    its seasons are weighed by them, against every try of the career counted in one go (B268)."""
    p = p[p.two_point_attempt != 1]
    qbs = p[p.passer_player_id.notna()].passer_player_id.value_counts()
    ran = (p.play_type == 'run') & (p.qb_scramble == 1) & p.rusher_player_id.isin(qbs.index[qbs >= 5])
    x = p[((p.play_type == 'pass') & (p.qb_spike != 1)) | ran]
    who = x.passer_player_id.where(x.passer_player_id.notna(), x.rusher_player_id)
    late, red = x.down.isin([3, 4]), x.yardline_100 <= 20
    score = lambda f: (f.touchdown == 1) & (f.td_team == f.posteam)
    c = p[(p.play_type == 'run') & p.rusher_player_id.notna() & (p.yardline_100 <= 20)]
    k = p[(p.extra_point_attempt == 1) & p.kicker_player_id.notna()]
    made = {'td3conv': (late & (x.first_down == 1)).groupby(who).sum(), 'rztd': (red & score(x)).groupby(who).sum(),
            'rztdcar': score(c).groupby(c.rusher_player_id).sum(), 'patpct': (k.extra_point_result == 'good').groupby(k.kicker_player_id).sum()}
    tries = {'td3conv': late.groupby(who).sum(), 'rztd': red.groupby(who).sum(),
             'rztdcar': c.groupby('rusher_player_id').size(), 'patpct': k.groupby('kicker_player_id').size()}
    for r in rows:
        for key, d in PARTS.items():
            if key not in r['m']:
                continue
            n, name = int(tries[key].get(r['id'], 0)), 'tries behind ' + key
            seen[name] += 1
            if abs(n - (r['d'].get(d) or 0)) > 1:
                off[name].append((abs(n - (r['d'].get(d) or 0)), y, r['name'], r['d'].get(d), n))
            e = careers[key].setdefault(r['id'], [r['name'], 0, 0.0, 0.0, 0, 0, 0.0, 0.0])
            if r['d'].get(d):
                for i, v in enumerate((1, r['m'][key] * r['d'][d], r['d'][d], int(made[key].get(r['id'], 0)), n,
                                       r['m'][key] * (r['d'].get(FULL[key]) or 0), r['d'].get(FULL[key]) or 0), 1):
                    e[i] += v


# When the archive was built the source had many Jacksonville touchdowns of 2001 and 2002 down to the other side. The site's
# red-zone rates of those two seasons still say so, and these men's careers with them. Their tries are right.
JAX = {('rztd', 'Mark Brunell'), ('rztd', 'Jonathan Quinn'), ('rztd', 'David Garrard'),
       ('rztdcar', 'Stacey Mack'), ('rztdcar', 'Fred Taylor')}


def pooled(careers, seen, off):
    """Careers may be one play apart, where the source has since changed one."""
    for key, men in careers.items():
        moved = []
        for i, (name, n, acc, wt, made, tries, was, full) in men.items():
            if n < 2 or not tries or not wt:
                continue
            seen['career ' + key] += 1
            v, u = acc / wt, 100 * made / tries
            if (key, name) in JAX:
                print('  Jacksonville 2001 and 2002, touchdowns since corrected at the source:', name, round(v, 2), 'here,', round(u, 2), 'in the plays')
            elif abs(v - u) * tries / 100 > 1.01:
                off['career ' + key].append((round(abs(v - u), 2), name, round(v, 2), round(u, 2), tries))
            if full:
                moved.append((abs(v - was / full), name, round(was / full, 1), round(v, 1), int(wt)))
        big = sorted((m for m in moved if m[4] >= 100), reverse=True)
        print(key, 'careers of two seasons or more:', len(moved), 'shown number moves:', sum(m[2] != m[3] for m in moved),
              'by a point or more:', sum(m[0] >= 1 for m in moved), 'most on 100 tries or more:', [m[1:] for m in big[:6]])


def targets(p, rows, y, seen, off):
    """A receiver's season totals are on file only in a season whose incompletions say who they were thrown to (B390)."""
    miss = p[(p.play_type == 'pass') & (p.sack != 1) & (p.complete_pass != 1) & (p.interception != 1) & (p.two_point_attempt != 1)]
    named = miss.receiver_player_id.notna().mean()
    for r in rows:
        if r['pos'] in ('WR', 'TE', 'RB') and r['d'].get('rec', 0) >= 1:
            seen['receiver totals tracked or not'] += 1
            if ('epatot' in r['m']) != (named > 0.5) or named <= 0.5 and {'wpa', 'xfp', 'fpoe', 'tdoe', 'sospr', 'tgt', 'catch'} & (set(r['m']) | set(r['d'])):
                off['receiver totals tracked or not'].append((99, y, r['name'], round(named, 4), r['m'].get('epatot'), r['m'].get('wpa')))


def charted(p, rows, y, seen, off):
    """Catchable throws from FTN's own file, without a game in which no throw was charted (B349)."""
    f = pd.read_csv(os.path.join(RAW, 'ftn_%d.csv' % y), low_memory=False)
    read = f.read_thrown.notna() & ~f.read_thrown.astype(str).str.strip().isin(['', '0', 'nan'])
    f = f[f.nflverse_game_id.isin(set(f.nflverse_game_id[read]))]
    x = p[(p.pass_attempt == 1) & (p.sack != 1) & (p.two_point_attempt != 1) & (p.qb_spike != 1) & p.passer_player_id.notna()]
    x = x.merge(f, left_on=['game_id', 'play_id'], right_on=['nflverse_game_id', 'nflverse_play_id'])
    c = x.is_catchable_ball.astype(str).str.upper().isin(['TRUE', '1', '1.0'])
    rate = 100 * c.groupby(x.passer_player_id).mean()
    for r in rows:
        if r['pos'] == 'QB' and 'catchable' in r['m'] and r['id'] in rate.index:
            seen['catchable'] += 1
            e = abs(rate[r['id']] - r['m']['catchable'])
            if e > 0.006:
                off['catchable'].append((round(e, 3), y, r['name'], r['m']['catchable'], round(rate[r['id']], 3)))


def main():
    S = json.load(open(os.path.join(PUB, 'coaching-savant-data.json')))
    d = json.load(open(os.path.join(PUB, 'football-savant-data.json')))['data']
    sch = pd.read_csv(os.path.join(RAW, 'schedules.csv'), low_memory=False)
    seen, off, bad_run = collections.Counter(), collections.defaultdict(list), False
    careers = {k: {} for k in PARTS}
    for y in range(1999, 2026):
        p = pbp(y)
        q, k = passing(p, ['passer_player_id']), kicks(p, ['kicker_player_id'])
        yac = after_catch(p) if 2006 <= y <= 2008 else None
        g = sch[(sch.season == y) & (sch.game_type == 'REG')]
        for r in d[str(y)]['players']:
            i, m = r['id'], r['m']
            if 'anya' in m and i in q.index and r['pos'] == 'QB':
                e = abs(q.anya[i] - m['anya'])
                seen['ANY/A'] += 1
                if e > 0.006:
                    off['ANY/A'].append((round(e, 3), y, r['name'], m['anya'], round(q.anya[i], 4), int(q.att[i])))
            if r['pos'] == 'K' and ('fg50' in m or i in k.index):
                seen['50+ field goals'] += 1
                v = 100 * k.made[i] / k.n[i] if i in k.index else None
                if v is None or 'fg50' not in m or abs(v - m['fg50']) > 0.006 or r['d'].get('fga50') != k.n[i]:
                    off['50+ field goals'].append((99, y, r['name'], m.get('fg50'), r['d'].get('fga50'), v, i in k.index and int(k.n[i])))
            if yac is not None and 'yacrec' in m and i in yac.index:
                seen['YAC per catch'] += 1
                e = abs(yac.yac[i] / yac.n[i] - m['yacrec'])
                if e > 0.006:
                    off['YAC per catch'].append((round(e, 3), y, r['name'], m['yacrec'], round(yac.yac[i] / yac.n[i], 4), int(yac.n[i])))
        coached(p, g, S, y, seen, off)
        lines(p, y, seen, off)
        targets(p, d[str(y)]['players'], y, seen, off)
        parts(p, d[str(y)]['players'], y, seen, off, careers)
        if y <= 2005:
            dropbacks(y, d[str(y)]['players'], d[str(y)]['tm'], seen, off)
        if y >= 2022:
            charted(p, d[str(y)]['players'], y, seen, off)
        print(y, end=' ', flush=True)
    print()
    pooled(careers, seen, off)
    for k, n in seen.items():
        bad = sorted(off[k], reverse=True)
        print('%s: %d checked, %d agree, %d do not' % (k, n, n - len(bad), len(bad)))
        for b in bad[:12]:
            print('   ', *b)
        bad_run |= len(bad) > (0 if 'field' in k or 'career' in k or 'behind' in k or 'coaching' in k or 'tracked' in k else n / 100 if k == 'catchable' else n / 200)
    sys.exit(1 if bad_run else 0)


if __name__ == '__main__':
    main()
