"""One season's plays, with what the model needs to know about each: who was on the field, who coached, the spot he
was in, the weather and what the offense and defense showed.

A dropback and a carry are counted as the player's card counts them (tracked.dropback, pbp_agg.agg_qb and agg_rush),
except that a fumbled snap is not a carry here: nobody blocked or defended a run on it.

Who was on the field comes from the participation file (2016 on). It is published after the season, so the season in
progress, and 2013 to 2015, use each man's share of his team's snaps in that game instead.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import play_callers  # noqa: E402
from teams import canon  # noqa: E402
from tracked import dropback  # noqa: E402

FIRST = 2013                        # snap counts, the first record of who was on the field
RAW = os.environ.get('NFL_RAW', 'raw')

PBP = ['play_id', 'game_id', 'home_team', 'away_team', 'season_type', 'week', 'posteam', 'defteam', 'yardline_100',
       'half_seconds_remaining', 'game_seconds_remaining', 'down', 'goal_to_go', 'ydstogo', 'play_type', 'yards_gained',
       'shotgun', 'no_huddle', 'qb_dropback', 'qb_kneel', 'qb_spike', 'qb_scramble', 'score_differential', 'wp', 'epa',
       'qb_epa', 'sack', 'qb_hit', 'two_point_attempt', 'passer_player_id', 'rusher_player_id', 'receiver_player_id', 'season', 'weather',
       'temp', 'wind', 'roof', 'surface', 'aborted_play', 'posteam_timeouts_remaining']
FLAGS = ['qb_dropback', 'qb_scramble', 'qb_kneel', 'qb_spike', 'two_point_attempt', 'sack', 'qb_hit', 'aborted_play',
         'goal_to_go', 'no_huddle', 'shotgun']
PART = ['offense_players', 'defense_players', 'offense_personnel', 'defenders_in_box', 'number_of_pass_rushers',
        'was_pressure', 'defense_coverage_type']
FTN = ['n_defense_box', 'n_pass_rushers', 'is_motion', 'is_play_action', 'is_screen_pass', 'is_rpo', 'is_trick_play']

LINE = {'T', 'G', 'C', 'OL', 'OT', 'OG', 'LS'}
SKILL = {'WR', 'TE', 'RB', 'FB', 'HB'}
BACKS = {'RB', 'HB', 'FB'}


def raw(*p):
    return os.path.join(RAW, *p)


def players():
    p = pd.read_csv(raw('players.csv'), low_memory=False,
                    usecols=['gsis_id', 'pfr_id', 'display_name', 'position', 'draft_pick', 'rookie_season'])
    return p.dropna(subset=['gsis_id']).drop_duplicates('gsis_id')


def group(position):
    return ('OL' if position in LINE else 'SK' if position in SKILL else 'QB' if position == 'QB' else 'D')


def _join(d, path, cols):
    """Columns of a play-level file that calls the game and play nflverse_game_id and (nflverse_)play_id."""
    if not os.path.exists(path):
        for c in cols:
            d[c] = np.nan
        return d
    t = pd.read_csv(path, low_memory=False).rename(
        columns={'nflverse_game_id': 'game_id', 'nflverse_play_id': 'play_id'})
    for c in cols:
        if c not in t:
            t[c] = np.nan
    t['play_id'] = t.play_id.astype(float)
    return d.merge(t[['game_id', 'play_id'] + cols].drop_duplicates(['game_id', 'play_id']),
                   on=['game_id', 'play_id'], how='left')


def season_plays(y, info):
    """Every dropback and called run of season y that has an EPA, one row each."""
    d = pd.read_parquet(raw('pbp', 'pbp_%d.parquet' % y), columns=PBP)
    for c in FLAGS:
        d[c] = pd.to_numeric(d[c], errors='coerce').fillna(0)
    d['qb_dropback'] = dropback(d)
    d = d[d.play_type.isin(['pass', 'run']) & (d.qb_kneel == 0) & (d.qb_spike == 0) & (d.two_point_attempt == 0)
          & d.posteam.notna() & d.defteam.notna() & d.epa.notna()].copy()
    d['play_id'] = d.play_id.astype(float)
    d = _join(d, raw('part', 'part_%d.csv' % y), PART)
    d = _join(d, raw('ftn_%d.csv' % y), FTN)
    # a game counts as charted once its pass rushers are filled in, not when its rows first appear
    d['charted'] = (d.groupby('game_id').n_pass_rushers.transform('sum') > 20) & d.n_defense_box.notna()

    d['isdb'] = d.qb_dropback == 1
    d['isrun'] = (d.play_type == 'run') & (d.qb_scramble == 0) & (d.aborted_play == 0) & ~d.isdb
    d = d[d.isdb | d.isrun].sort_values(['game_id', 'play_id']).reset_index(drop=True)
    d['qb'] = d.passer_player_id.where(d.passer_player_id.notna(), d.rusher_player_id).where(d.isdb)
    # the quarterback on a run is the last man to drop back for that team in that game
    by = d.groupby(['game_id', 'posteam']).qb
    d['handoff'] = by.ffill()
    d['handoff'] = d.handoff.fillna(d.groupby(['game_id', 'posteam']).qb.bfill())

    d['receiver'] = d.receiver_player_id
    d['back'] = d.rusher_player_id.map(dict(zip(info.gsis_id, info.position))).isin(BACKS)

    s = play_callers.fix_head_coaches(pd.read_csv(raw('schedules.csv'), low_memory=False)).set_index('game_id')
    s = s.reindex(d.game_id)
    home = (d.posteam == d.home_team).values
    hc = np.where(home, s.home_coach.values, s.away_coach.values)
    dhc = np.where(home, s.away_coach.values, s.home_coach.values)

    def callers(team, side, head):
        who = {k: (play_callers.caller(y, k[0], side, k[1]) or (None,))[0] for k in set(zip(team, d.week))}
        return pd.Series([who[k] for k in zip(team, d.week)], index=d.index).fillna(pd.Series(head, index=d.index))
    d['ocall'], d['dcall'] = callers(d.posteam, 'O', hc), callers(d.defteam, 'D', dhc)
    d['posteam'], d['defteam'] = d.posteam.map(canon), d.defteam.map(canon)
    return d


def snaps(y, info):
    """Each man's share of his team's snaps, one row a man a game. Empty before the season's first counts are out."""
    cols = ['game_id', 'week', 'team', 'pfr_player_id', 'offense_pct', 'defense_pct']
    path = raw('snaps_%d.csv' % y)
    s = pd.read_csv(path, usecols=cols) if os.path.exists(path) else pd.DataFrame(columns=cols)
    s = s.drop_duplicates(['game_id', 'team', 'pfr_player_id'])
    s['p'] = s.pfr_player_id.map(info.dropna(subset=['pfr_id']).drop_duplicates('pfr_id').set_index('pfr_id').gsis_id)
    s['team'] = s.team.map(canon)
    return s.dropna(subset=['p'])


def last_counted(rest, week, s):
    """Which game's snap counts stand for each play: its own, or, when they are not out yet (they come a day or so after
    the plays), that team's latest earlier game. None where a team has no counts at all."""
    have = {t: sorted(set(zip(g.week, g.game_id))) for t, g in s.groupby('team')}
    rest = rest.assign(week=week.loc[rest.row].values)
    for team in ('posteam', 'defteam'):
        got = {}
        for g, t, w in set(zip(rest.game_id, rest[team], rest.week)):
            past = [i for i in have.get(t, []) if i[0] <= w]
            got[g, t] = g if (w, g) in past else past[-1][1] if past else None
        rest[team + '_game'] = [got[k] for k in zip(rest.game_id, rest[team])]
    return rest.drop(columns=['game_id', 'week'])


def on_field(d, y, info):
    """(play row, player, side, group, weight) for the ten men around the ball and the eleven against them.

    weight is 1 where the participation file names all eleven, and otherwise his share of the snaps in that game (or in
    his team's last counted game, see last_counted)."""
    pos = dict(zip(info.gsis_id, info.position))
    named = (d.offense_players.fillna('').astype(str).str.count(';').eq(10)
             & d.defense_players.fillna('').astype(str).str.count(';').eq(10)).values
    out = []
    for side, col in (('O', 'offense_players'), ('D', 'defense_players')):
        x = d.loc[named, col].astype(str).str.split(';').explode()
        out.append(pd.DataFrame({'row': x.index.values, 'p': x.values, 'side': side, 'w': 1.0}))
    rest = d.loc[~named, ['game_id', 'posteam', 'defteam']].rename_axis('row').reset_index()
    if len(rest):
        s = snaps(y, info)
        rest = last_counted(rest, d.week, s)
        for side, team, share in (('O', 'posteam', 'offense_pct'), ('D', 'defteam', 'defense_pct')):
            m = rest.merge(s.loc[s[share] > 0, ['game_id', 'team', 'p', share]],
                           left_on=[team + '_game', team], right_on=['game_id', 'team'])
            out.append(pd.DataFrame({'row': m.row, 'p': m.p, 'side': side, 'w': m[share].astype(float)}))
    f = pd.concat(out, ignore_index=True)
    f['g'] = f.p.map(lambda i: group(pos.get(i)))
    return f


def _cut(x, bins):
    """Which bin, as text. Not recorded stays missing: older pandas would write it 'nan' and give it a number of its own."""
    c = pd.cut(pd.to_numeric(x, errors='coerce'), bins, labels=False).astype(float)
    return c.astype(str).where(c.notna())


def situation(d, run):
    """{block: {feature: value of each play}}. A value of None is 'not recorded', which never carries a number."""
    s = d.season
    # charting changed hands in 2023, and the two crews do not count a box or a rusher the same way
    crew = np.where(s >= 2023, 'b', 'a')
    dome = d.roof.isin(['dome', 'closed'])
    wx = d.weather.fillna('').str.lower()
    wet = (wx.str.contains(r'rain|shower|drizzle|snow|flurr|wintry|sleet')
           & ~wx.str.contains(r'no rain|chance|0% rain') & ~dome)
    left = d.game_seconds_remaining.fillna(0)
    clock = np.where(left > 1800, 'h1', np.where(left > 900, 'q3', np.where(left > 300, 'q4a', 'q4b')))

    def known(v, ok):
        return pd.Series(v, index=d.index).astype(object).where(ok, None)

    b = {
        'down': {
            'dd': d.down.fillna(0).astype(int).astype(str) + '_' + _cut(d.ydstogo, [0, 1, 2, 3, 4, 6, 9, 10, 14, 99]),
            'yl': _cut(d.yardline_100, [0, 2, 5, 10, 15, 20, 30, 40, 50, 60, 75, 85, 95, 100]),
            'gtg': d.goal_to_go.astype(int).astype(str)},
        'score': {
            'sc': pd.Series(clock, index=d.index) + '_' + _cut(d.score_differential.fillna(0),
                                                             [-99, -17, -9, -4, -1, 0, 3, 8, 16, 99]),
            'wp': _cut(d.wp, [-.1, .02, .05, .1, .2, .35, .5, .65, .8, .9, .95, .98, 1.1]),
            'two': (d.half_seconds_remaining <= 120).astype(str) + d.posteam_timeouts_remaining.astype(str)},
        'weather': {
            'wind': _cut(d.wind.where(~dome, 0), [-1, 0, 5, 10, 15, 20, 99]),
            'temp': _cut(d.temp.where(~dome, 70), [-50, 25, 35, 45, 60, 80, 120]),
            'wet': wet.astype(str), 'dome': dome.astype(str),
            'grass': d.surface.fillna('').str.contains('grass').astype(str)},
        'tempo': {'nh': d.no_huddle.astype(int).astype(str),
                  'sg': d.shotgun.astype(int).astype(str) + (d.down >= 3).astype(str)},
    }
    b['design'] = {c: known(d[c].fillna(False).astype(bool).astype(str), d.charted)
                   for c in ('is_play_action', 'is_screen_pass', 'is_rpo', 'is_motion', 'is_trick_play')}
    per = d.offense_personnel.fillna('').astype(str)
    b['personnel'] = {'per': known(per.str.extract(r'(\d+) RB')[0].fillna('x') + per.str.extract(r'(\d+) TE')[0].fillna('x'),
                                   per != '')}
    box = pd.to_numeric(d.defenders_in_box, errors='coerce')
    box = box.where(box > 0).fillna(d.n_defense_box.where(d.n_defense_box > 0))
    b['box'] = {'box': known(_cut(box, [0, 4, 5, 6, 7, 8, 9, 20]) + crew, box.notna())}
    if not run:
        rush = pd.to_numeric(d.number_of_pass_rushers, errors='coerce')
        rush = rush.where(rush > 0).fillna(d.n_pass_rushers.where(d.n_pass_rushers > 0))
        # before 2023 the coverage is blank on sacks and scrambles, so knowing it would give the result away
        cov = d.defense_coverage_type.astype(object)
        cov = cov.where((s >= 2023) & cov.notna() & ~cov.isin(['BLOWN', 'PREVENT']), None)
        b['coverage'] = {'rush': known(_cut(rush, [0, 2, 3, 4, 5, 6, 20]) + crew, rush.notna()), 'cov': cov}
    return b
