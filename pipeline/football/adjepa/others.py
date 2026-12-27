"""EPA for the players who do not throw or carry: receivers, pass rushers, everyone in coverage or against the run,
punters and kickers.

  route   EPA of a receiver's targets, less the defense, the spot, the play design and the weather
  rush    EPA a pass rusher's hurries, hits and sacks took away, less how easily that passer and line give them up
  cov     EPA of the targets a man was charted on, less how good the passing game was and the weather
  stop    EPA his tackles took away on the runs that failed. Nothing is taken out: allowing for who he faced did not hold up
  punt    EPA per punt, less the spot, the weather and the return team
  kick    points over what an average kicker makes from there, less the weather

Each is {player: [how many, plain total, {part: per one}]}, except that a punter's plain number is per punt already, as
the passers' is, and a receiver's parts are totals. A total is divided by the count the card shows (snaps for the first
four), so it agrees with the card's own rates. How each was tested, and what was tried and dropped (a
defender's EPA while on the field, single linemen, a receiver's quarterback), is in README.md.
"""
import os
import sys

import numpy as np
import pandas as pd

import design
import plays as P
import spec

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from pfr_charted import charted_only  # noqa: E402

CHARTED = 2018                      # first season with charted hurries and targets for defenders
UNITS = ('route', 'rush', 'cov', 'stop', 'punt', 'kick')

# What one of each is worth, from every play since 2018. A target from its catch, yards, touchdown and interception (77
# percent of its EPA); a hurry, hit or sack against a dropback with none of them.
TARGET = {'one': -.731, 'def_completions_allowed': .503, 'def_yards_allowed': .073, 'def_receiving_td_allowed': 1.515,
          'def_ints': -2.933}
PRESSURE = {'def_times_hurried': .16, 'def_times_hitqb': .40, 'def_sacks': 1.63}
CHART = ['def_targets', *list(TARGET)[1:], *PRESSURE]

# How much of what he faced lands on one man, measured inside a man's own season (validate.py): EPA allowed a coverage
# snap for each point the passing game (and the weather) is worth; and, for a rusher, how much of his own rate one standard
# deviation of the offense's pressure is worth.
FACED = {'CB': (.11, .26), 'S': (.08, .17), 'LB': (.05, .12)}
GIVES = 1.8
STEADY = 250                        # pass snaps at the average rate mixed into a rusher's own before it is scaled

SPOT = {'CB': 'CB', 'DB': 'CB', 'S': 'S', 'SS': 'S', 'FS': 'S', 'SAF': 'S', 'LB': 'LB', 'ILB': 'LB', 'MLB': 'LB',
        'OLB': 'ED', 'DE': 'ED', 'DT': 'DI', 'NT': 'DI', 'DL': 'DI'}
CATCHERS = {'WR': 'WR', 'TE': 'TE', 'RB': 'RB', 'HB': 'RB', 'FB': 'RB'}
TACKLE = ['solo_tackle_1_player_id', 'solo_tackle_2_player_id', 'assist_tackle_1_player_id', 'assist_tackle_2_player_id',
          'assist_tackle_3_player_id', 'assist_tackle_4_player_id', 'tackle_with_assist_1_player_id',
          'tackle_with_assist_2_player_id']
KICKS = ['season', 'game_id', 'play_id', 'season_type', 'posteam', 'defteam', 'home_team', 'field_goal_attempt',
         'field_goal_result', 'kick_distance', 'punt_attempt', 'epa', 'wind', 'temp', 'roof', 'surface', 'weather',
         'kicker_player_id', 'punter_player_id', 'yardline_100']
WIND, TEMP = 8., 60.                # an ordinary day, for the outdoor games whose weather was not written down
YARDS = [0, 38, 42, 46, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 100]
RETURN = .05                        # spread of return teams, and of punters, in EPA a punt


# ------------------------------------------------------------------------------------------------- receivers
def catches(d, info):
    """The targets, with the receiver's position."""
    x = design.select(d, 'target')
    x['spot'] = x.who.map(dict(zip(info.gsis_id, info.position))).map(CATCHERS)
    return x[x.spot.notna()].reset_index(drop=True)


def catch_blocks(x, field, talent=None):
    """The target columns, with the average, the play design and the defense read position by position: a screen is a
    good play for a back and a poor one for a receiver."""
    b = design.blocks(x, field[field.side == 'D'], 'target', talent)
    spot = x.spot.values.astype(str)
    for k in ('SK', 'SKs', 'OL', 'OLs', 't:SK', 't:OL'):
        b.pop(k, None)
    r, k, w = b['c:season']
    b['c:season'] = (r, np.char.add(k.astype(str), np.char.add('~', spot[r])), w)
    r, k, w = b['c:design']
    b['c:design'] = (r, np.array(['%s~%s=%s' % (a.split('=')[0], s, a.split('=')[1]) for a, s in zip(k, spot[r])], str), w)
    r, k, w = b['DEF']
    b['DEFp'] = (r, np.char.add(k.astype(str), np.char.add('|', spot[r])), w)
    return b


def route(x, parts):
    """Totals over his targets. Parts are measured from the average target to his position that season."""
    reg = (x.season_type == 'REG').values
    x, q = x[reg], parts[reg]
    q = q - q.groupby([x.season, x.spot]).transform('mean')
    q = q.assign(who=x.who.values, season=x.season.values, n=1., total=x.epa_.values)
    return q.groupby(['season', 'who']).sum()


# ------------------------------------------------------------------------------------------------- defenders
def charted(y, info):
    path = P.raw('advw_def_%d.csv' % y)
    if y < CHARTED or not os.path.exists(path):
        return None
    a = pd.read_csv(path, usecols=['game_id', 'pfr_player_id'] + CHART)
    a = charted_only(a, '%d defenders' % y)
    a['p'] = a.pfr_player_id.map(info.dropna(subset=['pfr_id']).drop_duplicates('pfr_id').set_index('pfr_id').gsis_id)
    a = a.dropna(subset=['p']).drop_duplicates(['p', 'game_id'])
    a[CHART] = a[CHART].fillna(0)
    a['cov'] = a.def_targets * TARGET['one'] + sum(a[c] * v for c, v in TARGET.items() if c != 'one')
    a['rush'] = sum(a[c] * v for c, v in PRESSURE.items())
    return a[['p', 'game_id', 'def_targets', 'cov', 'rush']]


def faced(x, field, offense, pressure, weather):
    """One row a defender a game: his pass snaps, and what the offense was worth on them. The three arrays are one number
    a dropback; the first two must come from the other half of the games, so his own play is not in them."""
    reg = (x.season_type == 'REG').values
    v = pd.DataFrame({'offense': offense, 'pressure': pressure, 'weather': weather})[reg]
    v = v - v.groupby(x.season[reg]).transform('mean')
    f = field[(field.side == 'D') & reg[field.row.values]]
    m = v.reindex(f.row).mul(f.w.values, axis=0).assign(n=f.w.values, p=f.p.values, game_id=x.game_id.values[f.row],
                                                       season=x.season.values[f.row])
    t = m.groupby(['season', 'p', 'game_id'], as_index=False).sum()
    for c in v:
        t[c] /= t.n
    return t


def coverage_and_rush(y, t, info):
    """{'cov': rows, 'rush': rows} for season y. t: faced()."""
    a = charted(y, info)
    if a is None:
        return {}
    t = t[t.season == y]
    # He counts for what he was charted with even where the lineups never list him: his game is then all chart, no snaps
    t = t.merge(a[a.game_id.isin(t.game_id)], on=['p', 'game_id'], how='outer')
    t = t.fillna(dict.fromkeys(['def_targets', 'cov', 'rush', 'n', 'offense', 'pressure', 'weather'], 0))
    # the odd receiver or lineman sent in on defense counts as a linebacker, the middle of the three
    t['spot'] = t.p.map(dict(zip(info.gsis_id, info.position))).map(SPOT).fillna('LB')
    # a game nobody has charted says nothing about anyone in it: its sacks alone do not make it a charted one (B534)
    t = t[t.game_id.isin(a.game_id)]
    out = {'cov': {}, 'rush': {}}
    usual = t.groupby('spot').rush.sum() / t.groupby('spot').n.sum()
    for (p, spot), g in t.groupby(['p', 'spot']):
        n = g.n.sum()
        if n < 1:
            continue
        mean = {c: (g[c] * g.n).sum() / n for c in ('offense', 'pressure', 'weather')}
        # both for everyone: the card may call a man a linebacker whom the player file calls an end
        a, b = FACED.get(spot, FACED['LB'])
        out['cov'][p] = [n, g['cov'].sum(), {'off': -a * mean['offense'], 'wx': -b * mean['weather']}]
        rate = (g.rush.sum() + usual[spot] * STEADY) / (n + STEADY)
        out['rush'][p] = [n, g.rush.sum(), {'off': -GIVES * rate * mean['pressure']}]
    return out


def stops(y, d):
    """EPA his tackles took away on called runs that lost EPA, shared between the men credited."""
    r = d[d.isrun & (d.season_type == 'REG') & (d.epa < 0)][['game_id', 'play_id', 'epa']]
    t = pd.read_parquet(P.raw('pbp', 'pbp_%d.parquet' % y), columns=['game_id', 'play_id'] + TACKLE)
    t['play_id'] = t.play_id.astype(float)
    m = r.merge(t, on=['game_id', 'play_id']).melt(['game_id', 'play_id', 'epa'], TACKLE, value_name='p')
    m = m.dropna(subset=['p']).drop_duplicates(['game_id', 'play_id', 'p'])
    m['share'] = 1 / m.groupby(['game_id', 'play_id']).p.transform('size')
    m['saved'] = -m.epa * m.share
    g = m.groupby('p')
    return {p: [n, v, {}] for p, n, v in zip(g.size().index, g.share.sum(), g.saved.sum())}


# ------------------------------------------------------------------------------------------------- kickers and punters
def kicking(y):
    d = pd.read_parquet(P.raw('pbp', 'pbp_%d.parquet' % y), columns=KICKS)
    d = d[(d.season_type == 'REG') & ((d.field_goal_attempt == 1) | (d.punt_attempt == 1))]
    d = d.sort_values(['game_id', 'play_id']).reset_index(drop=True)
    dome = d.roof.isin(['dome', 'closed'])
    sky = d.weather.fillna('').str.lower()
    wet = sky.str.contains(r'rain|shower|drizzle|snow|flurr|wintry|sleet') & ~sky.str.contains(r'no rain|chance|0% rain')
    d['w'] = np.where(dome, 0, d.wind.fillna(WIND)) / 10
    d['cold'] = np.where(dome, 0, (50 - d.temp.fillna(TEMP)).clip(lower=0)) / 10
    d['wet'] = (wet & ~dome).astype(float)
    d['dome'] = dome.astype(float)
    d['alt'] = (d.home_team == 'DEN').astype(float)
    d['grass'] = d.surface.fillna('').str.contains('grass').astype(float)
    return d


def field_goals(d):
    # a blocked kick is left out, as the card's other over-expected rows leave it out
    return d[(d.field_goal_attempt == 1) & d.kick_distance.notna() & d.kicker_player_id.notna()
             & d.field_goal_result.isin(['made', 'missed'])]


def distance(k):
    """Distance bends at 35, 45 and 53 yards, and kickers get better by the year."""
    x, t = k.kick_distance.values / 10, (k.season.values - 2016) / 5
    return np.column_stack([np.ones(len(k)), x, np.maximum(x - 3.5, 0), np.maximum(x - 4.5, 0), np.maximum(x - 5.3, 0),
                            t, t * x, t ** 2])


def sky(k):
    far = np.maximum(k.kick_distance.values / 10 - 3, 0)
    return np.column_stack([k.w, k.w * far, k.cold, k.cold * far, k.wet, k.wet * far, k.alt * far, k.dome, k.grass])


def logistic(x, made):
    """Make-or-miss curve; every term but the first is pulled very slightly toward zero."""
    b, pull = np.zeros(x.shape[1]), np.r_[1e-9, np.full(x.shape[1] - 1, .1)]
    for _ in range(50):
        q = 1 / (1 + np.exp(-x @ b))
        step = np.linalg.solve(x.T @ (x * (q * (1 - q))[:, None]) + np.diag(pull), x.T @ (made - q) - pull * b)
        b += step
        if np.abs(step).max() < 1e-10:
            return b
    raise RuntimeError('adjusted EPA: the field goal curve did not settle')


def kick(d, st):
    k = field_goals(d)
    made = (k.field_goal_result == 'made').values.astype(float)
    bare = 1 / (1 + np.exp(-distance(k) @ np.array(st['bare'])))
    full = 1 / (1 + np.exp(-np.column_stack([distance(k), sky(k)]) @ np.array(st['full'])))
    t = pd.DataFrame({'p': k.kicker_player_id.values, 'plain': 3 * (made - bare), 'wx': 3 * (bare - full)})
    g = t.groupby('p')
    return {p: [n, v, {'wx': w}] for p, n, v, w in zip(g.size().index, g.size(), g.plain.sum(), g.wx.mean())}


def punts(d):
    u = d[(d.punt_attempt == 1) & d.epa.notna() & d.punter_player_id.notna()]
    return u.assign(spot=pd.cut(u.yardline_100, YARDS, labels=False).fillna(-1).astype(int).astype(str))


def punt_weather(u):
    return np.column_stack([u.w, u.w ** 2, u.cold, u.wet, u.dome, u.alt, u.grass])


def each(keys, levels):
    """One column a level, 1 where the key is it."""
    return (np.asarray(keys, object)[:, None] == np.asarray(levels, object)[None, :]).astype(float)


def punt(d, st):
    """The spot and the weather are priced by past seasons; the return teams are weighed against the punters here."""
    u = punts(d)
    known = u.spot.map(st['spot']).fillna(0).values, punt_weather(u) @ np.array(st['wx'])
    y = u.epa.clip(-4, 4).values - known[0] - known[1]
    cols = [np.ones((len(u), 1))]
    for k in (u.defteam, u.punter_player_id):
        cols.append(each(k, sorted(k.unique())))
    x = np.hstack(cols)
    pen = np.r_[1e-6, np.full(x.shape[1] - 1, st['noise'] / RETURN ** 2)]
    b = np.linalg.solve(x.T @ x + np.diag(pen), x.T @ y)
    n = cols[1].shape[1]
    t = pd.DataFrame({'spot': known[0], 'wx': known[1], 'ret': cols[1] @ b[1:1 + n]})
    t = -(t - t.mean())
    g = t.assign(p=u.punter_player_id.values, total=u.epa.values, n=1.).groupby('p')
    s = g.sum()
    return {p: [r.n, r.total / r.n, {k: getattr(r, k) / r.n for k in ('spot', 'wx', 'ret')}] for p, r in zip(s.index, s.itertuples())}


def learn_kicking(d):
    """What finished seasons say about distance, field position and weather, for kick() and punt()."""
    k = field_goals(d)
    made = (k.field_goal_result == 'made').values.astype(float)
    u = punts(d)
    y = u.epa.clip(-4, 4)
    noise = float(y.var())
    spots = sorted(u.spot.unique())
    fixed = np.hstack([each(u.season, sorted(u.season.unique())),
                       each(u.spot, spots), punt_weather(u)])
    n = len(np.unique(u.season))
    pull = np.r_[np.full(n + len(spots), noise), np.full(fixed.shape[1] - n - len(spots), noise / .2 ** 2)]
    # going round the teams and the punters in turn: each season's return team and punter against the rest
    team, man = (u.defteam + u.season.astype(str)), (u.punter_player_id + u.season.astype(str))
    a = np.linalg.inv(fixed.T @ fixed + np.diag(pull)) @ fixed.T
    t, m = np.zeros(len(u)), np.zeros(len(u))
    for _ in range(200):
        b = a @ (y.values - t - m)
        was = t, m
        r = pd.Series(y.values - fixed @ b, index=u.index)
        t = ((r - m).groupby(team).transform('sum') / (team.groupby(team).transform('size') + noise / RETURN ** 2)).values
        m = ((r - t).groupby(man).transform('sum') / (man.groupby(man).transform('size') + noise / RETURN ** 2)).values
        if max(np.abs(t - was[0]).max(), np.abs(m - was[1]).max()) < 1e-9:
            break
    return {'kick': {'bare': [round(float(v), 6) for v in logistic(distance(k), made)],
                     'full': [round(float(v), 6) for v in logistic(np.column_stack([distance(k), sky(k)]), made)]},
            'punt': {'spot': {s: round(float(v), 6) for s, v in zip(spots, b[n:])},
                     'wx': [round(float(v), 6) for v in b[n + len(spots):]], 'noise': round(noise, 6)}}


def tidy(rows):
    return {p: [round(float(n), 2), round(float(v), 4), {k: round(float(q), 5) for k, q in parts.items()}]
            for p, (n, v, parts) in rows.items()}


def route_rows(t, y):
    """route()'s totals for season y in the shape of the others. The parts here are totals too, not per target: the
    card divides everything by his routes. Design is left out where no play was charted (before 2022)."""
    t = t.loc[y] if y in t.index.get_level_values(0) else t.iloc[:0]
    parts = [k for k, _ in spec.PARTS['catch'] if len(t) and t[k].abs().max() > 1e-9]
    return {p: [r['n'], r['total'], {k: r[k] for k in parts}] for p, r in t.iterrows()}
