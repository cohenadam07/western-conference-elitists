"""
teams.py: what a team was expected to do on the day somebody talked about it.

  title(team, y, day)          GM Savant's title chance for the season ending in y, as of the day (gm/titlecurve.py: fitted only on earlier seasons)
  line(team, y)                the sportsbooks' preseason win total (Coaching Savant's public files; Basketball-Reference's odds pages)
  over(team, y, n)             the chance of n wins or more, from that total and how far teams have landed from theirs in earlier seasons
  series(a, b, y, home)        the chance a beats b in a best of seven (or `best`), from both teams' regular seasons (margins, schedule in), before the series
"""
import collections, functools, glob, gzip, json, math, os, sys
import numpy as np
import base
import titlecurve as TC
import team_codes

GM2 = {'BKN': 'BRK', 'CHA': 'CHO', 'PHX': 'PHO'}            # titlecurve's tables carry Basketball-Reference's three codes


def _code(t, table):
    t = team_codes.canon(t)
    return t if t in table else GM2.get(t, t)


@functools.lru_cache(None)
def seasons():
    """{(team, end year): {w, l, g, line, pw, pl, title}} summed over the coaches of that season."""
    out = {}
    for f in sorted(glob.glob(os.path.join(base.REPO, 'public', 'bcs', 'c', '*.json'))):
        for s in json.load(open(f)).get('seasons') or []:
            k = (team_codes.canon(s['team']), int(s['season'][:4]) + 1)
            r = out.setdefault(k, {'w': 0, 'l': 0, 'pw': 0, 'pl': 0, 'line': None, 'title': False})
            for c in ('w', 'l', 'pw', 'pl'):
                r[c] += s.get(c) or 0
            r['title'] = r['title'] or bool(s.get('title'))
            r['line'] = (s.get('exp') or {}).get('market_total') or r['line']
    return out


BEFORE_1997 = dict(zip(range(1980, 1997), 'LAL BOS LAL PHI BOS LAL BOS LAL LAL DET DET CHI CHI CHI HOU HOU CHI'.split()))      # the coach files mark titles from 1996-97 on


def champion(y):
    if y in BEFORE_1997:
        return BEFORE_1997[y]
    c = [t for (t, yy), r in seasons().items() if yy == y and r['title']]
    return c[0] if len(c) == 1 else None


@functools.lru_cache(None)
def games(y):
    """[(date, team, opponent, home, points, opponent's points, type)] both teams' rows, 1996-97 on."""
    f = os.path.join(base.REPO, 'public', 'bcs', 'data', 'games', base.season(y) + '.json.gz')
    d = json.load(gzip.open(f))
    c = {k: i for i, k in enumerate(d['columns'])}
    return [(r[c['date']], r[c['team']], r[c['opp']], r[c['home']], r[c['pts']], r[c['opp_pts']], r[c['type']]) for r in d['rows']]


def _todate():
    @functools.lru_cache(None)
    def by(y):
        out = collections.defaultdict(list)
        for d, t, o, h, p, q, k in games(y) if y >= 1997 else []:
            if k == 'RS' and p is not None:
                out[team_codes.canon(t)].append((d, p - q))
        return out

    def md(y, team, d):
        g = [m for dd, m in by(y).get(team_codes.canon(team), []) if dd < d]
        return float(np.mean(g)) if g else 0.0
    return md


import types                                                   # noqa: E402
_t = types.ModuleType('titles')                                # titlecurve asks titles.py for three small things; the rest needs GM Savant's state
_t.sig = lambda x: 1.0 / (1.0 + np.exp(-np.asarray(x, float)))
_t.features = lambda kind, x, m: (lambda z: np.c_[np.ones_like(z), z, np.asarray(m, float)] if kind in ('today', 'mid') else np.c_[np.ones_like(z), z])(np.asarray(x, float) / 100.0)
_t.todate_margin = _todate
sys.modules.setdefault('titles', _t)


def title(team, y, day):
    """Reference days are July 15, opening night and February 1. August and September use opening night's: by then the summer's trades are in."""
    teams = TC._REFS[-1]['teams']
    if day[5:7] in ('08', '09', '10'):
        day = min((d for d in TC._DATES if d > day[:4] + '-09-15'), default=day) if day[5:] < '10-20' else day
    p = TC.projected(_code(team, teams), y, as_of=day)
    return None if p is None else p['chance']


def line(team, y):
    return (seasons().get((team_codes.canon(team), y)) or {}).get('line')


@functools.lru_cache(None)
def miss(y):
    """How far teams landed from their preseason totals, in wins per 82, in the seasons before y."""
    return np.array([r['w'] * 82 / (r['w'] + r['l']) - r['line'] * (82 / _full(yy)) for (t, yy), r in seasons().items() if yy < y and r['line'] and r['w'] + r['l'] > 40])


def _full(y):
    return {1999: 50, 2012: 66, 2021: 72}.get(y, 82)


def over(team, y, n):
    """Chance of winning at least n games, seen before the season."""
    l = line(team, y)
    if l is None:
        return None
    m = miss(y) if y > 2000 else miss(2001)
    return float(np.mean(l * 82 / _full(y) + m >= (n - .5) * 82 / _full(y)))


# ---- a playoff series
SD, EDGE = 12.5, 2.6                                           # points: a game's spread around the margin, and the home floor


@functools.lru_cache(None)
def margins(y):
    L = json.load(open(os.path.join(base.GM, 'out', 'luck_margins.json')))
    M = {team_codes.canon(t): r['margin'] for t, r in L[base.season(y)]['teams'].items()}
    if 'CHA' not in M and 'NOP' in M:                          # Charlotte 1988-2002 sits on New Orleans' line there
        M['CHA'] = M['NOP']
    return M


def series_from(gap, home='HHAAHAH', shrink=1.0):
    """{games won by a: {games}}: chance a wins each way, a's edge in margin `gap`, its home games marked."""
    need = len(home) // 2 + 1
    phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
    st, won = {(0, 0): 1.0}, collections.Counter()
    for h in home:
        p = phi((gap * shrink + (EDGE if h == 'H' else -EDGE)) / SD)
        nx = collections.Counter()
        for (a, b), q in st.items():
            for da, r in ((1, p), (0, 1 - p)):
                s = (a + da, b + 1 - da)
                if s[0] == need or s[1] == need:
                    won[s] += q * r
                else:
                    nx[s] += q * r
        st = nx
    return won


def series(a, b, y, home='HHAAHAH', exact=None):
    m = margins(y)
    w = series_from(m[team_codes.canon(a)] - m[team_codes.canon(b)], home)
    need = len(home) // 2 + 1
    return w[exact] if exact else sum(p for (x, _), p in w.items() if x == need)


def played(y):
    """Every best-of series of a season's playoffs: [(team with home floor, other, games won, games lost, home pattern)]."""
    by = collections.defaultdict(list)
    for d, t, o, h, p, q, k in games(y):
        if k not in ('RS', 'PI') and h:
            by[frozenset((t, o))].append((d, t, o, p > q))
    out = []
    for g in by.values():
        g.sort()
        a, b = g[0][1], g[0][2]
        w = sum((t == a) == won for _, t, _, won in g)
        out.append((a, b, w, len(g) - w, ''.join('H' if t == a else 'A' for _, t, _, _ in g)))
    return out


if __name__ == '__main__':
    print(len(seasons()), 'team seasons;', sum(1 for r in seasons().values() if r['line']), 'with a win total')
    print({y: champion(y) for y in range(1997, 2027)})
    print('miss', [round(float(f(miss(2026))), 2) for f in (np.mean, np.std)])
    got = [(series(a, b, y), w > l) for y in range(1997, 2027) for a, b, w, l, h in played(y) if w + l >= 3]
    p, h = np.array([g[0] for g in got]), np.array([g[1] for g in got], float)
    print('series', len(p), 'Brier', round(((p - h) ** 2).mean(), 4), 'base', round(((h.mean() - h) ** 2).mean(), 4))
    for lo in np.arange(.1, 1, .1):
        m = (p >= lo) & (p < lo + .1)
        if m.sum() > 8:
            print(f'  {lo:.1f} n={m.sum()} said {p[m].mean():.2f} happened {h[m].mean():.2f}')
    for t, y, d in (('BOS', 2008, '2007-08-15'), ('MIA', 2011, '2010-07-15'), ('LAL', 2022, '2022-01-10'), ('GSW', 2015, '2014-10-28'), ('OKC', 2026, '2025-10-25')):
        print(t, y, d, title(t, y, d), line(t, y), over(t, y, 50))
