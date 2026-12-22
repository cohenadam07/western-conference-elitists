"""One-off, December 2026: put the B264 to B273, B325, B326, B349 and B390 to B392 fixes into the finished seasons' files.

nflverse has revised its expected points since the archive was built, so a full rebuild would move thousands of
numbers these bugs have nothing to do with. This takes only what a named bug touches from a build of the fixed code
and leaves every other value in the published files exactly as it is. It is not part of any refresh.

    python3 patch_b264.py <step> <published public/> <old build> <new build> <out>

step      archive, coaching, weekly, older, pace, charting, dataroom (in that order: older, charting and dataroom go
          on from what the steps before them wrote to <out>); then weights, on the patched public/
old, new  folders built from the same raw files by the code before the fixes and by the code with them:
          football-savant-data.json, coaching-savant-data.json, weekly/ and pace/ (NFL_RAW: the raw files)
          For charting (B349) they are two builds of 2024, without the rule in ftn_charted.py and with it, each with
          football-savant-data.json, weekly/ and splits/.
out       a folder laid out like public/; only files that change are written. Data Room: DATAROOM_HOSTED also gets
          the plays and player_games files, and <old build> is the folder with the published ones.

The season being played is left out everywhere: the refresh rebuilds it. check_b264.py works the results out again
from the raw plays.
"""
import collections
import copy
import csv
import glob
import gzip
import json
import os
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..', 'dataroom'))
from teams import CANON, canon  # noqa: E402
from tracked import dropback  # noqa: E402

RAW = os.environ.get('NFL_RAW', 'raw')
PUBLISHED_RAW = os.environ.get('NFL_RAW_PUBLISHED', RAW)      # the same, 1999-2008 plays carrying the values the site published
LAST = 2025                         # the last finished season
MOVED = collections.defaultdict(collections.Counter)      # what changed: field -> season -> values
KICKING = ('fg50', 'fgoe', 'fgoeout')
SCRAMBLES, UNNAMED = range(1999, 2006), range(2003, 2009)       # B391; B390 and B392
KS = ('comps', 'wcomps', 'wflaws')
UNCHARTED = '2024_07_BAL_TB'        # B349
CATCHES = ('yacrec', 'ybcr')        # never published for 2006 to 2008, though the plays carry them (B270)


def dumps(o):
    return json.dumps(o, separators=(',', ':'), allow_nan=False)


def read(path):
    with (gzip.open(path, 'rt') if path.endswith('.gz') else open(path)) as f:
        return json.load(f)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as f:
        f.write(text)


def num(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 0.0
    return v if v == v else 0.0


def same_format(path):
    """The published file, and proof that writing it back gives the same bytes."""
    with open(path) as f:
        text = f.read()
    body = json.loads(text)
    assert dumps(body) == text, path + ' would not be written back as it was'
    return body, text


# ---------------------------------------------------------------- the archive
def archive(pub, old, new, out):
    import build as B
    S, _ = same_format(os.path.join(pub, 'football-savant-data.json'))
    O, N = (read(os.path.join(d, 'football-savant-data.json')) for d in (old, new))
    before = copy.deepcopy({s: [p for p in S['data'][s]['players'] if p['pos'] in ('QB', 'K')] for s in S['seasons']})
    for s in S['seasons']:
        if int(s) > LAST:
            continue
        o, n = ({p['id']: p for p in x['data'][s]['players']} for x in (O, N))
        line = {r['player_id']: r for r in csv.DictReader(open(os.path.join(RAW, 'reg_%s.csv' % s)))}
        moved = {q['team']: q['coach'] for i, q in n.items() if q.get('coach') != o[i].get('coach')}
        for p in S['data'][s]['players']:
            m = p['m']
            if p['id'] not in n:        # nflverse has since taken him out of the season: his row stays as published
                assert 'anya' not in m and p['pos'] != 'K' and p.get('team') not in moved, (s, p['name'])
                assert not 2006 <= int(s) <= 2008, (s, p['name'])
                print('  not in the source any more, left alone:', s, p['name'])
                continue
            a, b = o[p['id']], n[p['id']]
            if 'anya' in m:                                                     # B264
                was = m['anya']
                p['awin'] = dict(anya=was)          # what the award's weights were fitted on
                if was == a['m']['anya']:
                    m['anya'] = b['m']['anya']
                else:           # nflverse has since changed his attempts: his published ones, sack yards taken off
                    r = line[p['id']]
                    m['anya'] = round(was - 2 * abs(num(r['sack_yards_lost']))
                                      / (p['d']['att'] + num(r['sacks_suffered'])), 4)
                    print('  own published attempts used:', s, p['name'], was, m['anya'])
                MOVED['anya'][s] += m['anya'] != was
            if 'fg50' in b['m']:                                                # B267, B268
                assert m.get('fg50') == a['m'].get('fg50'), (s, p['name'], 'fg50 was revised upstream')
                MOVED['fg50'][s] += m.get('fg50') != b['m']['fg50']
                MOVED['fga50 added'][s] += 1
                m['fg50'], p['d']['fga50'] = b['m']['fg50'], b['d']['fga50']
            assert ('fg50' in m) == ('fg50' in b['m']), (s, p['name'])
            for k in CATCHES:                                                   # B270
                if k in b['m'] and k not in m and k not in a['m']:
                    m[k] = b['m'][k]
                    MOVED[k + ' filled'][s] += 1
            if a.get('coach') != b.get('coach'):                                # B265
                assert p['coach'] == a['coach'], (s, p['name'], p['coach'])
                p['coach'] = b['coach']
                MOVED['coach'][s] += 1
    # similar players: worked out from the headline stats, so only where one of those moved. The published ones have
    # to come out of the published numbers first, or this would change them for some other reason.
    kept = lambda p: {k: p.get(k) or [] for k in KS}
    bare = lambda c: {k: [{q: v for q, v in x.items() if q != 'name'} for x in c[k]] for k in KS}
    pool = lambda rows: {x: [p for p in rows if p['pos'] == x] for x in ('QB', 'K')}
    for s in S['seasons']:
        if int(s) > LAST:
            continue
        again = copy.deepcopy(before[s])
        B.add_comps(again, pool(again))
        for p, q in zip(before[s], again):
            assert bare(kept(p)) == bare(kept(q)), (s, p['name'], 'similar players do not repeat')
        rows = [p for p in S['data'][s]['players'] if p['pos'] in ('QB', 'K')]
        B.add_comps(rows, pool(rows))
        for p, q in zip(before[s], rows):
            assert p['id'] == q['id']
            for k in KS:
                MOVED['similar players: ' + k][s] += bare(kept(p))[k] != bare(kept(q))[k]
    now = {m['key']: m for m in N['cfg']['metrics']}
    S['cfg']['metrics'] = [now[m['key']] if m['key'] in KICKING else m for m in S['cfg']['metrics']]
    S['cfg']['denoms']['fga50'] = N['cfg']['denoms']['fga50']
    write(os.path.join(out, 'football-savant-data.json'), dumps(S))


# ---------------------------------------------------------------- NFL Coaching
def coaching(pub, old, new, out):
    import coaches as C
    import pandas as pd
    from coaches import fix_head_coaches
    S, _ = same_format(os.path.join(pub, 'coaching-savant-data.json'))
    O, N = (read(os.path.join(d, 'coaching-savant-data.json')) for d in (old, new))
    key = lambda s: (s['season'], s['team'])
    # how often he called a pass, with the scrambles counted (B391): from the published plays, by the old rule and the new
    g = fix_head_coaches(pd.read_csv(os.path.join(RAW, 'schedules.csv'), low_memory=False))
    with mock.patch.object(C, 'RAW', PUBLISHED_RAW):
        calls = {y: C.build_style(y, g) for y in SCRAMBLES}
        with mock.patch.object(C, 'dropback', lambda d: d.qb_dropback):
            flags = {y: C.build_style(y, g) for y in SCRAMBLES}
    # (coach, season) of everyone who took a team to a club that has since moved: his defence was missing that game
    sch = fix_head_coaches(pd.read_csv(os.path.join(RAW, 'schedules.csv'), low_memory=False))
    visited = {(g.away_coach.strip(), int(g.season)) for g in sch[sch.game_type == 'REG'].itertuples(index=False)
               if g.home_team in CANON and isinstance(g.away_coach, str)}
    for name, c in S['coaches'].items():
        assert json.loads(dumps({k: v for k, v in C.career_of(c['seasons']).items() if k != 'po_n'})) == c['career'], name
        o, n = ({key(s): s for s in x['coaches'][name]['seasons']} for x in (O, N))
        for s in c['seasons']:
            if s['season'] > LAST:
                continue
            a, b, clubs = o[key(s)], n[key(s)], s['team'].split('/')
            for k in sorted(set(a) | set(b)):
                away = k == 'def_epa' and (name, s['season']) in visited
                if a.get(k) == b.get(k) and not away:
                    continue
                if k == 'proe' and s['season'] < 2006:      # nflverse has since worked it out back to 2001; the site
                    assert s.get(k) is None                 # starts it in 2006, for every coach
                    continue
                why = ('B266' if any(t in CANON for t in clubs)
                       else 'B266 visitor' if away
                       else 'B325' if k == 'sec_play' and s['season'] < 2001
                       else 'B326' if k == 'nohuddle' and s['season'] < 2003 else None)
                assert why, (name, key(s), k, 'moves for no named reason')
                if k in b:
                    MOVED['%s %s %s' % (why, k, 'filled' if s.get(k) is None else 'changed')][str(s['season'])] += s.get(k) != b[k]
                    s[k] = b[k]
                elif k in s:
                    MOVED['%s %s blanked' % (why, k)][str(s['season'])] += 1
                    del s[k]
        for s in c['seasons']:                                                  # B391
            for t in s['team'].split('/') if s['season'] in SCRAMBLES else ():
                k2 = (name, canon(t))
                for k in ('pass_rate', 'early_pass'):
                    v = calls[s['season']].get(k2, {}).get(k)
                    if v is None:
                        assert s.get(k) is None, (name, s['season'], k)
                        continue
                    assert len(s['team'].split('/')) == 1, (name, s['season'])
                    u = round(flags[s['season']][k2][k], 3)
                    # win probability is on file to four places, so a play on the 20-80% line can fall either way
                    assert abs(s[k] - u) < 0.5 or t in CANON, (name, s['season'], k, s[k], u, 'not what the old code gives')
                    was, s[k] = s[k], round(v if t in CANON else s[k] + v - flags[s['season']][k2][k], 3)
                    MOVED['B391 %s changed' % k][str(s['season'])] += was != s[k]
        order = {k: i for i, k in enumerate(['season', 'team'])}
        assert all(k in s for s in c['seasons'] for k in order)
        was, c['career'] = c['career'], C.career_of(c['seasons'], LAST + 1)     # B327: 2026 is no miss yet
        c['career'] = json.loads(dumps(c['career']))
        for k in set(was) | set(c['career']):
            if was.get(k) != c['career'].get(k):
                MOVED['career ' + k]['all'] += 1
    for uid, u in S['units'].items():
        a, b = O['units'][uid], N['units'][uid]
        if a != b:
            assert [k for k in b if a.get(k) != b[k]] == ['hc'] and u['hc'] == a['hc'], uid
            u['hc'] = b['hc']
            MOVED['B266 unit head coach list'][str(u['season'])] += 1
    write(os.path.join(out, 'coaching-savant-data.json'), dumps(S))


# ---------------------------------------------------------------- game lines
def weekly(pub, old, new, out):
    import weekly as W
    for y in range(1999, LAST + 1):
        line = {(r['player_id'], int(r['week'])): r for r in csv.DictReader(open(os.path.join(RAW, 'wk_%d.csv' % y)))
                if r['season_type'] == 'REG'}
        for path in sorted(glob.glob(os.path.join(pub, 'football-weekly', str(y), 'pack-*.json'))):
            a, text = same_format(path)
            b = read(os.path.join(new, 'weekly', str(y), os.path.basename(path)))
            for pid, r in a.items():
                n = len(r['w'])
                if 'anya' in r['m']:                                            # B264
                    for i, (w, v) in enumerate(zip(r['w'], r['m']['anya'])):
                        if v is None:
                            continue
                        x = line[(pid, w)]
                        den = max(num(x['attempts']) + num(x['sacks_suffered']), 1)
                        base = num(x['passing_yards']) + 20 * num(x['passing_tds']) - 45 * num(x['passing_interceptions'])
                        lost = abs(num(x['sack_yards_lost']))
                        if abs(W.sig(round((base + lost) / den, 4)) - v) < 2e-4 * max(1, abs(v)):
                            nv = W.sig(round((base - lost) / den, 4))
                        else:       # nflverse has since changed his attempts: his published ones, as in the season line
                            nv = W.sig(round(v - 2 * lost / (r['d']['att'][i] + num(x['sacks_suffered'])), 4))
                            print('  own published attempts used:', y, 'week', w, pid, v, nv)
                        MOVED['anya'][str(y)] += nv != v
                        r['m']['anya'][i] = nv
                if r['pos'] != 'K' and not (2006 <= y <= 2008):
                    continue
                q = b.get(pid)
                if q is None:
                    assert r['pos'] != 'K', (y, pid)
                    continue
                at = {w: i for i, w in enumerate(q['w'])}
                col = lambda sec, k: [(q[sec].get(k) or {i: None for i in at.values()})[at[w]] if w in at else None for w in r['w']]
                if r['pos'] == 'K':                                             # B267, B268
                    was, z = r['m'].get('fg50') or [None] * n, col('m', 'fg50')
                    assert not any(u is not None and v is None for u, v in zip(was, z)), (y, pid)
                    MOVED['fg50'][str(y)] += sum(u != v for u, v in zip(was, z))
                    if any(v is not None for v in z):
                        r['m']['fg50'], r['d']['fga50'] = z, col('d', 'fga50')
                        MOVED['fga50 added'][str(y)] += sum(v is not None for v in z)
                if 2006 <= y <= 2008:                                           # B270
                    for k in CATCHES:
                        was, z = r['m'].get(k) or [None] * n, col('m', k)
                        assert all(u is None or u == v for u, v in zip(was, z)), (y, pid, k, was, z)
                        if was != z:
                            r['m'][k] = z
                            MOVED[k + ' filled'][str(y)] += sum(u != v for u, v in zip(was, z))
                r['m'], r['d'] = dict(sorted(r['m'].items())), dict(sorted(r['d'].items()))
            t = dumps(a)
            if t != text:
                write(os.path.join(out, 'football-weekly', str(y), os.path.basename(path)), t)


# ---------------------------------------------------------------- 1999 to 2008: scrambles, and targets nobody recorded


def why91(y, pos, k):
    """The bug that moves stat k of a man in season y, or None."""
    if y in UNNAMED and pos != 'QB' and k in ('epatot', 'wpa', 'xfp', 'fpoe', 'tdoe', 'sospr', 'tgt', 'ydshr', 'tdshr', 'fdshr',
                                              'xyacoe', 'dpig', 'dpiyds'):
        return 'B390'
    if y in SCRAMBLES and k in ('epadb', 'srdb', 'scrrate', 'twrate', 'fddb', 'sackpct', 'td3conv', 'rztd', 'epadbng', 'epadbadj',
                                'sosp', 'comp', 'wpa', 'db', 'td3', 'ngdb', 'sospr', 'drv', 'ppd', 'tddrv', 'to3'):
        return 'B391'
    return None


def put(row, k, a, b, tag, ys, near):
    """Give row[k] what the fixed code makes of the published plays (b). a is what the old code makes of the same plays.
    They are on file to three or four places, so where a is not quite what was published, the published number is moved
    by b - a. Anything further off than `near` is listed."""
    was, new = row.get(k), b.get(k)
    if was is None and new is None:
        return
    if near is not None and was is not None and a.get(k) is not None and abs(was - a[k]) > near * max(1, abs(was)):
        OFF[tag + ' ' + k].append((ys, was, a[k], new))
    if isinstance(was, float) and isinstance(new, float) and a.get(k) is not None and was != a[k]:
        new = round(was + new - a[k], 4)
    MOVED['%s %s %s' % (tag, k, 'filled' if was is None else 'blanked' if new is None else 'changed')][ys] += was != new
    if new is None:
        row.pop(k, None)
    else:
        row[k] = new


OFF = collections.defaultdict(list)     # published values the old code does not give back from the published plays


def older(pub, old, new, out):
    """`old` and `new` are builds of 1999 to 2008 by the code before and after B390 to B392, from play-by-play carrying the
    values the site published (nfl.plays in the Data Room), with splits/ and maps/. Goes on from what is in <out>."""
    import build as B
    have = lambda rel: os.path.join(out if os.path.exists(os.path.join(out, rel)) else pub, rel)
    S = read(have('football-savant-data.json'))
    O, N = (read(os.path.join(d, 'football-savant-data.json')) for d in (old, new))
    show = lambda p: {k: [{q: v for q, v in x.items() if q != 'name'} for x in p.get(k) or []] for k in KS}
    for y in range(1999, 2009):
        ys = str(y)
        rows = S['data'][ys]['players']
        o, n = ({p['id']: p for p in x['data'][ys]['players']} for x in (O, N))
        spots = {'QB', 'WR', 'TE', 'RB'}
        pool = lambda r: {x: [p for p in r if p['pos'] == x] for x in spots}
        before = {p['id']: show(p) for p in rows}
        again = copy.deepcopy([p for p in rows if p['pos'] in spots])
        B.add_comps(again, pool(again))
        same = sum(show(p) == before[p['id']] for p in again)
        assert same == len(again), (y, 'similar players do not repeat', same, len(again))
        for p in rows:
            a, b = o.get(p['id']), n.get(p['id'])
            if a is None:
                assert not any(why91(y, p['pos'], k) for k in p['m']), (y, p['name'])
                continue
            assert a['pos'] == p['pos'] or not (set(a['m']) ^ set(b['m'])), (y, p['name'], a['pos'], p['pos'])
            for sec in ('m', 'd'):
                for k in sorted(set(a[sec]) | set(b[sec])):
                    if a[sec].get(k) == b[sec].get(k) or k == 'sav':
                        continue
                    tag = why91(y, p['pos'], k)
                    assert tag, (y, p['name'], p['pos'], k, a[sec].get(k), b[sec].get(k), 'moves for no named reason')
                    put(p[sec], k, a[sec], b[sec], tag, ys, 2e-3)
            if a.get('acc') != b.get('acc'):                                    # "6th in the league in targets", on six
                gone = [x for x in p.get('acc') or [] if x['s'] != 'targets']
                more = [x for x in b.get('acc') or [] if x not in gone]
                MOVED['B390 league ranks in targets'][ys] += 1
                p['acc'] = b['acc'] if more and all(x in b['acc'] for x in gone) else gone
                if not p['acc']:
                    del p['acc']
            if a['qualified'] != b['qualified']:
                assert (y in UNNAMED and b['qualified']) or y in SCRAMBLES, (y, p['name'])
                MOVED['%s now qualified' % ('B391' if p['pos'] == 'QB' else 'B390')][ys] += 1
                p['qualified'] = b['qualified']
                print('  now qualified:', y, p['name'], p['pos'], p['d'])
        for t, r in S['data'][ys]['tm'].items():                                # B391: every team's dropbacks
            a, b = O['data'][ys]['tm'][t], N['data'][ys]['tm'][t]
            for side in ('o', 'd'):
                for k in sorted(set(a[side]) | set(b[side])):
                    if a[side].get(k) != b[side].get(k):
                        assert y in SCRAMBLES and k in ('db', 'pepa', 'psucc', 'hit', 'sk'), (y, t, k)
                        put(r[side], k, a[side], b[side], 'B391 team', ys, 2e-3)
            for k in ('sd', 'so'):
                if a.get(k) != b.get(k):
                    assert y in SCRAMBLES, (y, t, k)
                    put(r, k, a, b, 'B391 team', ys, 2e-3)
        for k, v in N['data'][ys]['lg'].items():
            if O['data'][ys]['lg'][k] != v:
                assert y in SCRAMBLES, (y, k)
                put(S['data'][ys]['lg'], k, O['data'][ys]['lg'], N['data'][ys]['lg'], 'B391 league', ys, 2e-3)
        a, b = ({r['tm']: r for r in x['data'][ys]['lines']} for x in (O, N))
        for r in S['data'][ys]['lines']:                                        # the line grade divides by dropbacks too
            u, v = a[r['tm']], b[r['tm']]
            for k in ('g', 'run', 'runsr', 'five'):
                assert u[k] == v[k], (y, r['tm'], k)
            for k in ('db', 'sackr', 'hitr'):
                if u[k] != v[k]:
                    assert y in SCRAMBLES, (y, r['tm'], k)
                    put(r, k, u, v, 'B391 line', ys, 2e-3)
        if y in SCRAMBLES:                                                      # ranked again on whole sacks and hits
            rate = lambda r, k: round(r[k] * r['db'] / 100) / r['db']
            for k in ('sackr', 'hitr'):
                pool_k = [rate(r, k) for r in S['data'][ys]['lines']]
                for r in S['data'][ys]['lines']:
                    v = int(round(B.pct_rank(rate(r, k), pool_k, True)))
                    MOVED['B391 line pct ' + k][ys] += v != r['pct'][k]
                    r['pct'][k] = v
            for r in S['data'][ys]['lines']:
                v = int(round(sum(r['pct'].values()) / 3.0))
                MOVED['B391 line score'][ys] += v != r['score']
                r['score'] = v
        S['data'][ys]['lines'].sort(key=lambda r: (-r['score'], r['tm']))
        mine = [p for p in rows if p['pos'] in spots]
        B.add_comps(mine, pool(mine))
        for p in mine:
            for k in KS:
                MOVED['similar players: ' + k][ys] += show(p)[k] != before[p['id']][k]
    now = {m['key']: m for m in N['cfg']['metrics']}
    for i, m in enumerate(S['cfg']['metrics']):
        if m['key'] in ('epatot', 'wpa', 'xfp', 'fpoe', 'tdoe'):
            S['cfg']['metrics'][i] = now[m['key']]
    write(os.path.join(out, 'football-savant-data.json'), dumps(S))

    # game lines
    for y in range(1999, 2009):
        ys = str(y)
        for path in sorted(glob.glob(os.path.join(pub, 'football-weekly', ys, 'pack-*.json'))):
            name = os.path.basename(path)
            a, b, body = (read(x) for x in (os.path.join(old, 'weekly', ys, name), os.path.join(new, 'weekly', ys, name),
                                            have('football-weekly/%s/%s' % (ys, name))))
            text = dumps(body)
            for pid, r in body.items():
                if pid not in a:
                    continue
                u, v = a[pid], b[pid]
                assert u['w'] == v['w'], (y, pid)
                at = {w: i for i, w in enumerate(u['w'])}
                for sec in ('m', 'd'):
                    for k in sorted(set(u[sec]) | set(v[sec])):
                        cu, cv = (x[sec].get(k) or [None] * len(at) for x in (u, v))
                        if cu == cv:
                            continue
                        tag = why91(y, r['pos'], k)
                        assert tag, (y, pid, r['pos'], k, 'moves for no named reason')
                        col = r[sec].get(k) or [None] * len(r['w'])
                        for i, w in enumerate(r['w']):
                            if w in at and cu[at[w]] != cv[at[w]]:
                                cell = {k: col[i]} if col[i] is not None else {}
                                put(cell, k, {k: cu[at[w]]}, {k: cv[at[w]]}, tag + ' game', ys, 5e-3)
                                col[i] = cell.get(k)
                        if any(x is not None for x in col):
                            r[sec][k] = col
                        else:
                            r[sec].pop(k, None)
                r['m'], r['d'] = dict(sorted(r['m'].items())), dict(sorted(r['d'].items()))
            t = dumps(body)
            if t != text:
                write(os.path.join(out, 'football-weekly', ys, name), t)

    # splits and maps
    for y in range(1999, 2009):
        rel = 'football-splits/%d.json' % y
        body, text = same_format(os.path.join(pub, rel))
        a, b = (read(os.path.join(d, 'splits', '%d.json' % y)) for d in (old, new))
        ys = str(y)
        if y in UNNAMED:                                                        # B392
            MOVED['B392 splits, receivers taken out'][ys] += len(body['t'])
            body['t'], body['lg']['t'], body['dims'] = {}, b['lg']['t'], b['dims']
        if y in SCRAMBLES:                                                      # B391
            assert a['dims'] == b['dims'] or y in UNNAMED
            for pid in sorted(set(body['q']) | set(b['q'])):
                r, u, v = body['q'].setdefault(pid, {}), a['q'].get(pid) or {}, b['q'].get(pid) or {}
                for k in sorted(set(u) | set(v)):
                    if u.get(k) != v.get(k):
                        MOVED['B391 splits, quarterback rows'][ys] += r.get(k) != v.get(k)
                        if r.get(k) != u.get(k) and k in r and k in u and any(abs(f - g) > 2e-3 * max(1, abs(f)) for f, g in zip(r[k], u[k])):
                            OFF['splits row'].append((ys, r[k], u[k], v.get(k)))
                        if k in v:
                            r[k] = v[k]
                        else:
                            r.pop(k, None)
                if not r:
                    del body['q'][pid]
            body['lg']['q'] = b['lg']['q']
        for part in ('r',) + (() if y in UNNAMED else ('t',)):
            assert a[part] == b[part], (y, part)
        t = dumps(body)
        if t != text:
            write(os.path.join(out, rel), t)
    index, _ = same_format(os.path.join(pub, 'football-maps', 'index.json'))
    for y in range(2006, 2009):                                                 # B392
        body, _ = same_format(os.path.join(pub, 'football-maps', '%d.json' % y))
        MOVED['B392 target maps taken out'][str(y)] += len(body['rec'])
        for pid in body['rec']:
            index[pid]['rec'].remove(y)
        body['rec'] = {}
        write(os.path.join(out, 'football-maps', '%d.json' % y), dumps(body))
    for pid in list(index):
        index[pid] = {k: v for k, v in index[pid].items() if v}
        if not index[pid]:
            del index[pid]
    write(os.path.join(out, 'football-maps', 'index.json'), dumps(index))
    for k, v in OFF.items():
        print('  published values the old code does not give back:', k, len(v), v[:3])


def moved_spread(was, old, new):
    """[men, cut points...] the site published, moved by what the fix changes. The plays' source has been revised since
    the site published, so the new spread itself would bring that in too: on a quarterback's EPA total it is thirty
    times the size of the fix. A cut point that ends up past its neighbour is put back in order."""
    assert len(was) == len(old) == len(new)
    cuts = [round(w + n - o, 3) for w, o, n in zip(was[1:], old[1:], new[1:])]
    return [was[0] + new[0] - old[0]] + sorted(cuts, reverse=was[1] > was[-1])


def pace(pub, old, new, out):
    """The spread of every season's line through week N. `old` and `new` are pace/ folders from the plays the site
    published, by the published code and the fixed code; only quarterbacks, receivers, backs and kickers move."""
    mine = {'QB': ('anya', 'epadb', 'srdb', 'scrrate', 'twrate', 'fddb', 'sackpct', 'td3conv', 'rztd', 'epadbng', 'epadbadj', 'sosp',
                   'comp', 'wpa', 'ppd', 'tddrv', 'to3'),
            'K': ('fg50',)}
    catch = CATCHES + ('epatot', 'wpa', 'xfp', 'fpoe', 'tdoe', 'sospr', 'ydshr', 'tdshr', 'fdshr', 'xyacoe', 'dpig', 'dpiyds')
    for n in range(1, 18):
        name = 'w%02d.json' % n
        a, text = same_format(os.path.join(pub, 'football-pace', name))
        was, b = read(os.path.join(old, name)), read(os.path.join(new, name))
        assert a['seasons'] == b['seasons'] == was['seasons']
        for pos, row in a['pools'].items():
            if pos not in b['pools']:
                continue
            for k in sorted(set(was['pools'][pos]) | set(b['pools'][pos])):
                u, v = was['pools'][pos].get(k), b['pools'][pos].get(k)
                if u == v:
                    continue
                # a stat no bug touches moves only when men join its pool: the 29 receivers and 4 quarterbacks now ranked
                joined = k not in mine.get(pos, catch)
                assert not joined or pos != 'K' and v and v[0] > (u[0] if u else 0), (n, pos, k, 'moves for no named reason')
                MOVED['%s %s, %s' % (pos, k, 'more men in the pool' if joined else 'new' if k not in row else 'gone' if v is None else 'changed')]['week %02d' % n] += 1
                if v is None:
                    row.pop(k, None)
                elif k not in row or not u:
                    row[k] = v
                else:
                    row[k] = moved_spread(row[k], u, v)
            a['pools'][pos] = dict(sorted(row.items()))
        write(os.path.join(out, 'football-pace', name), dumps(a))


# ---------------------------------------------------------------- 2024, BAL at TB: no throw charted
def charting(pub, old, new, out):
    import build as B
    have = lambda rel: os.path.join(out if os.path.exists(os.path.join(out, rel)) else pub, rel)
    A = read(have('football-savant-data.json'))
    P = read(os.path.join(pub, 'football-savant-data.json'))['data']['2024']['players']
    o, n = ({p['id']: p for p in read(os.path.join(d, 'football-savant-data.json'))['data']['2024']['players']} for d in (old, new))
    rows, spots = A['data']['2024']['players'], set()
    for p in rows:
        a, b = o.get(p['id']), n.get(p['id'])
        for sec in ('m', 'd') if a else ():
            for k in sorted(set(a[sec]) | set(b[sec])):
                # the award keeps the score it was given; what it would be is in the notes for the owner
                if a[sec].get(k) == b[sec].get(k) or k == 'sav':
                    continue
                assert p['team'] in ('BAL', 'TB') and k in b[sec], (p['name'], k)
                MOVED['2024 card %s.%s' % (sec, k)]['2024'] += p[sec].get(k) != b[sec][k]
                p[sec][k] = b[sec][k]
                spots.add(p['pos'])
    show = lambda p: {k: [{q: v for q, v in x.items() if q != 'name'} for x in p.get(k) or []] for k in KS}
    pool = lambda r: {x: [p for p in r if p['pos'] == x] for x in spots}
    again = copy.deepcopy([p for p in P if p['pos'] in spots])
    B.add_comps(again, pool(again))
    was = {p['id']: show(p) for p in P}
    assert all(show(p) == was[p['id']] for p in again), 'similar players do not repeat'
    was = {p['id']: show(p) for p in rows}
    mine = [p for p in rows if p['pos'] in spots]
    B.add_comps(mine, pool(mine))
    for p in mine:
        for k in KS:
            MOVED['2024 similar players: ' + k]['2024'] += show(p)[k] != was[p['id']][k]
    write(os.path.join(out, 'football-savant-data.json'), dumps(A))

    for path in sorted(glob.glob(os.path.join(old, 'weekly', '2024', 'pack-*.json'))):
        name = os.path.basename(path)
        a, b, body, hit = read(path), read(os.path.join(new, 'weekly', '2024', name)), read(have('football-weekly/2024/' + name)), 0
        for pid, r in body.items():
            if pid not in a:
                continue
            w = a[pid]['w']
            assert w == b[pid]['w']
            for sec in ('m', 'd'):
                for k in sorted(set(a[pid][sec]) | set(b[pid][sec])):
                    u, v = (x[pid][sec].get(k) or [None] * len(w) for x in (a, b))
                    for i, wk in enumerate(w):
                        if u[i] != v[i]:
                            assert wk == 7 and r['t'][r['w'].index(7)] in ('BAL', 'TB'), (pid, wk, k)
                            r[sec][k][r['w'].index(7)] = v[i]
                            MOVED['week 7 %s' % ('blanked' if v[i] is None else 'changed')]['2024'] += 1
                            hit = 1
                    if k in r[sec] and not any(x is not None for x in r[sec][k]):
                        del r[sec][k]
        if hit:
            write(os.path.join(out, 'football-weekly', '2024', name), dumps(body))

    a, b = (read(os.path.join(d, 'splits', '2024.json')) for d in (old, new))
    body, _ = same_format(os.path.join(pub, 'football-splits', '2024.json'))
    for part in ('q', 'r', 't'):
        for pid, r in body[part].items():
            u, v = a[part].get(pid) or {}, b[part].get(pid) or {}
            for k in sorted(set(u) | set(v)):
                if u.get(k) != v.get(k) and k in r:
                    MOVED['splits %s %s' % (part, k.split('.')[0])]['2024'] += 1
                    if k in v:
                        r[k] = v[k]
                    else:
                        del r[k]
    write(os.path.join(out, 'football-splits', '2024.json'), dumps(body))


# ---------------------------------------------------------------- the Data Room
def dataroom(pub, live, new, out):
    """plays, player_games and games. `live` is a folder with the published plays and player_games files under their
    plain names (pipeline/dataroom/fetch.py); the game lines come from `out` where this patch changed them."""
    import pandas as pd
    import nfl as D
    from common import clean, frame_rows, write_table
    hosted = os.environ['DATAROOM_HOSTED']
    sch = pd.read_csv(os.path.join(RAW, 'schedules.csv'), low_memory=False)
    blanks_last = lambda v: (v is None, v or '')
    for y in range(1999, LAST + 1):
        ys = str(y)
        # plays: the added ones, the zeros that meant "not recorded", the columns not kept that year
        j = read(os.path.join(live, 'nfl-plays-%d.json.gz' % y))
        C, R = j['columns'], j['rows']
        I = {c: i for i, c in enumerate(C)}
        assert C == D.PLAY_COLUMNS, y
        for c in D.ZERO_IS_BLANK:
            for r in R:
                if r[I[c]] == 0:
                    r[I[c]] = None
                    MOVED['plays %s 0 to blank' % c][ys] += 1
        for c, span in D.UNTRACKED_PLAYS.items():
            for r in R if y in span else ():
                MOVED['plays %s %s to blank' % (c, r[I[c]])][ys] += r[I[c]] is not None
                r[I[c]] = None
        if y in (1999, 2000):                                                   # B273
            t = D.load_plays(y)
            have = {(r[I['game_id']], r[I['play_id']]) for r in R}
            add = [r for r in frame_rows(t[t.play_type.isna()], D.PLAY_COLUMNS, D.DIGITS)
                   if (r[I['game_id']], r[I['play_id']]) not in have]
            order = {k: i for i, k in enumerate(zip(t.game_id, t.play_id))}     # as a build writes them
            R += add
            R.sort(key=lambda r: order[(r[I['game_id']], r[I['play_id']])])
            MOVED['plays rows added'][ys] += len(add)
        if y in SCRAMBLES:                                                      # B391
            f = pd.DataFrame(R, columns=C).rename(columns={'scramble': 'qb_scramble', 'passer_id': 'passer_player_id',
                                                           'rusher_id': 'rusher_player_id'})
            for r, v in zip(R, dropback(f)):
                if v == 1 and r[I['qb_dropback']] != 1:
                    r[I['qb_dropback']] = 1
                    MOVED['plays qb_dropback, scrambles flagged'][ys] += 1
        if y == 2024:                                                           # B349
            for r in R:
                if r[I['game_id']] == UNCHARTED:
                    for c, _ in D.FTN:
                        MOVED['plays FTN columns of 2024 BAL at TB to blank'][ys] += r[I[c]] is not None
                        r[I[c]] = None
        path = os.path.join(hosted, 'nfl', 'plays', '%d.json.gz' % y)
        write_table(path, 'nfl', 'plays', y, C, R, j['through'])

        # player_games
        j = read(os.path.join(live, 'nfl-player_games-%d.json.gz' % y))
        C, R = j['columns'], j['rows']
        I = {c: i for i, c in enumerate(C)}
        for c, span in D.UNTRACKED_BOX.items():
            for r in R if y in span and c in I else ():
                if r[I[c]] is not None:
                    MOVED['player_games %s %s to blank' % (c, 'zero' if r[I[c]] == 0 else 'partial count')][ys] += 1
                    r[I[c]] = None
        games = {}
        for g in sch[(sch.season == y) & (sch.game_type == 'REG')].itertuples(index=False):
            for t in (g.home_team, g.away_team):
                games[(canon(t), int(g.week))] = [g.game_id, str(g.gameday)[:10]]
        lines, before = {}, {}
        for path in glob.glob(os.path.join(pub, 'football-weekly', ys, 'pack-*.json')):
            mine = os.path.join(out, 'football-weekly', ys, os.path.basename(path))
            for at, f in ((before, path), (lines, mine if os.path.exists(mine) else path)):
                for pid, v in read(f).items():
                    for i, w in enumerate(v['w']):
                        at[(pid, w)] = (v, i)
        cell = lambda at, key, sec, k: clean(((at[key][0].get(sec) or {}).get(k) or [None] * (at[key][1] + 1))[at[key][1]])
        names = lambda sec, at: {k for v, _ in at.values() for k in v[sec]}
        for sec, pre in (('m', ''), ('d', 'n_')):
            for k in sorted(names(sec, lines)):
                c = pre + k
                if c in I:
                    continue
                first = next((i for i, x in enumerate(C) if x.startswith('n_')), len(C))
                span = range(first, len(C)) if pre else range(C.index(min(names('m', before) & set(C), key=C.index)), first)
                at = next((i for i in span if C[i] > c), span[-1] + 1)
                C.insert(at, c)
                for r in R:
                    r.insert(at, None)
                I = {x: i for i, x in enumerate(C)}
        for r in R:
            g = games.get((r[I['team']], r[I['week']]))                         # B271
            if r[I['game_id']] is None and g:
                r[I['game_id']], r[I['date']] = g
                MOVED['player_games game_id and date filled'][ys] += 1
            assert g is None or r[I['game_id']] == g[0], (y, r[I['player']], r[I['week']], r[I['game_id']], g)
            key = (r[I['player_id']], r[I['week']])
            for sec, pre in (('m', ''), ('d', 'n_')):                           # what the game lines changed, and only that
                for k in set(before[key][0][sec]) | set(lines[key][0][sec]):
                    u, x, c = cell(before, key, sec, k), cell(lines, key, sec, k), pre + k
                    if u == x:
                        continue
                    assert r[I[c]] == u, (y, key, c, r[I[c]], u, 'the published table is not the published game line')
                    MOVED['player_games %s %s' % (c, 'filled' if u is None else 'blanked' if x is None else 'changed')][ys] += 1
                    r[I[c]] = x
        R.sort(key=lambda r: (r[I['week']], blanks_last(r[I['game_id']]), blanks_last(r[I['team']]), r[I['player_id']]))
        write_table(os.path.join(hosted, 'nfl', 'player_games', '%d.json.gz' % y), 'nfl', 'player_games', y, C, R, j['through'])

        # games: built again from those plays, and only what a named bug touches taken from it
        j = read(os.path.join(pub, 'dataroom', 'nfl', 'games', '%d.json.gz' % y))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(D, 'PUB', tmp):
            b = read(D.build_games(y, os.path.join(hosted, 'nfl', 'plays', '%d.json.gz' % y))['path'])
        C, R = j['columns'], j['rows']
        assert C == b['columns'], y
        I = {c: i for i, c in enumerate(C)}
        key = lambda r: (r[I['game_id']], r[I['home']])
        N, changed = {key(r): r for r in b['rows']}, False
        assert set(N) == {key(r) for r in R}, y
        for r in R:
            for c, u, v in zip(C, r, N[key(r)]):
                if u == v:
                    continue
                ok = (c in ('team', 'opponent', 'coach')                                            # B271, B265
                      or y in SCRAMBLES and ('dropbacks' in c or 'pass_epa' in c or c == 'pass_success_rate'))     # B391
                MOVED['games %s%s' % (c, '' if ok else ', moved at the source, left alone')][ys] += 1
                if ok:
                    r[I[c]], changed = v, True
        if changed:
            write_table(os.path.join(out, 'dataroom', 'nfl', 'games', '%d.json.gz' % y), 'nfl', 'games', y, C, R, j['through'])


# ---------------------------------------------------------------- what a career weighs four rates by
def weights(pub, old, new, out):
    """B268, second half: third downs, red-zone dropbacks and carries, and extra points. No season's rate moves; each
    gets its count beside it. `new` is the folder of season tallies (NFL_AGG) made from the published plays by the fixed
    code; `old` is not used."""
    import metrics as M
    S, _ = same_format(os.path.join(pub, 'football-savant-data.json'))
    rates = {'td3conv': ('qb', 'td3_conv', 'td3', 'td3'), 'rztd': ('qb', 'rz_td', 'rz_db', 'rzdb'),
             'rztdcar': ('rush', 'rz_td', 'rz_car', 'rzcar'), 'patpct': ('kick', 'pat_made', 'pat_att', 'pata')}
    for s in S['seasons']:
        if int(s) > LAST:
            continue
        plays, tally = read(os.path.join(new, 'pbp_%s.json' % s)), collections.defaultdict(collections.Counter)
        for sec, keys in (('qb', ('td3', 'td3_conv', 'rz_db', 'rz_td')), ('rush', ('rz_car', 'rz_td'))):
            for r in plays[sec]:
                for k in keys:
                    tally[sec, r['pid']][k] += r.get(k) or 0
        for r in csv.DictReader(open(os.path.join(RAW, 'reg_%s.csv' % s))):
            tally['kick', r['player_id']].update(pat_made=num(r.get('pat_made')), pat_att=num(r.get('pat_att')))
        for p in S['data'][s]['players']:
            for key, (sec, made, tries, d) in rates.items():
                if key not in p['m']:
                    continue
                t = tally[sec, p['id']]
                assert t[tries], (s, p['name'], key, 'has a rate and no tries')
                if abs(100 * t[made] / t[tries] - p['m'][key]) > 0.001:      # the source has since changed a play or two
                    # Jacksonville 2001 and 2002: it had given many of the club's touchdowns to the other side. The tries stand.
                    assert abs(100 * t[made] / t[tries] - p['m'][key]) < 5 or t[tries] < 25 or p['team'] == 'JAX' and s in ('2001', '2002'), \
                        (s, p['name'], p['team'], key, p['m'][key], t[made], t[tries])
                    print('  the count is today\'s, the rate is the published one:', s, p['name'], key, p['m'][key], t[made], t[tries])
                if d in p['d']:
                    assert abs(p['d'][d] - t[tries]) <= 1, (s, p['name'], d)
                    continue
                p['d'][d] = t[tries]
                MOVED[d + ' added'][s] += 1
    now = {m['key']: m for m in M.METRICS}
    for m in S['cfg']['metrics']:
        if m['key'] in rates:
            assert {k: v for k, v in now[m['key']].items() if k != 'wden'} == {k: v for k, v in m.items() if k != 'wden'}, m['key']
            m['wden'] = now[m['key']]['wden']
    assert all(M.DENOMS[k] == v for k, v in S['cfg']['denoms'].items())
    S['cfg']['denoms'] = dict(M.DENOMS)
    write(os.path.join(out, 'football-savant-data.json'), dumps(S))


STEPS = dict(archive=archive, coaching=coaching, weekly=weekly, older=older, pace=pace, charting=charting, dataroom=dataroom, weights=weights)

if __name__ == '__main__':
    STEPS[sys.argv[1]](*sys.argv[2:6])
    for k, c in sorted(MOVED.items()):
        c = {s: v for s, v in c.items() if v}
        if c:
            print('%-32s %6d  %s' % (k, sum(c.values()), ' '.join('%s:%d' % x for x in sorted(c.items()))))
