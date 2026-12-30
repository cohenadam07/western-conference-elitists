"""NBA Savant's Data Room tables: player-games and shots.

    python3 pipeline/dataroom/nba.py player_games 1996-97:2025-26     the archive, from the Mac's cache
    python3 pipeline/dataroom/nba.py shots 2024-25                     pulls ShotChartDetail per team

Both tables come from the same NBA tables NBA Savant is built from, through the engine's
own client (savant_engine.call), so a row here is the row the page counted:
    player_games   PlayerGameLogs (Regular Season), one row per player per game
    shots          ShotChartDetail, one call per team-season (a league-wide call stops at 102,400
                   rows, measured Nov 2026), one row per field-goal attempt

For the season in progress the cloud refresh runs the same functions with the ESPN shim
installed (pipeline/basketball/cloud_refresh.py), which is where the page's own numbers come
from in season; see build_current().

Run the archive from the Mac's Basketball-Savant folder (its cache/ holds the game logs):
    cd ~/Basketball-Savant && python3 <repo>/pipeline/dataroom/nba.py player_games 1996-97:2025-26

Estimates are labeled in the dictionary: possessions and usage are worked out from the box
score (the NBA's own per-game possessions are an Advanced table this pipeline has never pulled).
"""
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import frame_rows, write_table, newest, read_table  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
OUT_PUBLIC = os.environ.get('DATAROOM_PUBLIC', os.path.join(ROOT, 'public', 'dataroom'))
OUT_HOSTED = os.environ.get('DATAROOM_HOSTED', os.path.join(ROOT, 'out', 'dataroom'))
CATALOG = os.path.join(ROOT, 'public', 'dataroom', 'catalog.json.gz')
SEASON_TYPE = 'Regular Season'
FIRST_SEASON = '1996-97'       # the first season the NBA's game logs and shot charts have

PG_COLUMNS = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'home', 'result',
              'min', 'pts', 'fgm', 'fga', 'fg3m', 'fg3a', 'ftm', 'fta', 'oreb', 'dreb', 'reb', 'ast', 'tov',
              'stl', 'blk', 'blka', 'pf', 'pfd', 'plus_minus', 'dd2', 'td3', 'ts', 'usg', 'team_poss', 'poss']
SHOT_COLUMNS = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'home', 'period', 'clock',
                'seconds_left', 'event_id', 'made', 'value', 'action', 'zone', 'area', 'range', 'distance',
                'x', 'y', 'assisted']


def gid(v):
    """A game id as text: the NBA's 10-digit id ("0022400061"; restored if it came as the integer
    22400061), or ESPN's event id in the season in progress (the cloud's shim reads ESPN)."""
    t = str(v)
    return t.zfill(10) if len(t) == 8 and t.isdigit() else t


def seasons_between(a, b):
    out = []
    y = int(a[:4])
    while y <= int(b[:4]):
        out.append(f'{y}-{str(y + 1)[2:]}')
        y += 1
    return out


# ---------------------------------------------------------------- player-games
def player_games_frame(gl, season):
    """PlayerGameLogs frame (NBA or shim) -> the Data Room's player_games rows (a DataFrame)."""
    g = gl.copy()
    if not len(g):
        return pd.DataFrame(columns=PG_COLUMNS)
    num = ['MIN', 'PTS', 'FGM', 'FGA', 'FG3M', 'FG3A', 'FTM', 'FTA', 'OREB', 'DREB', 'REB', 'AST', 'TOV', 'STL', 'BLK',
           'BLKA', 'PF', 'PFD', 'PLUS_MINUS', 'DD2', 'TD3']
    for c in num:
        g[c] = pd.to_numeric(g[c], errors='coerce') if c in g.columns else np.nan
    g['GAME_ID'] = g['GAME_ID'].map(gid)
    g['date'] = pd.to_datetime(g['GAME_DATE']).dt.strftime('%Y-%m-%d')
    m = g['MATCHUP'].astype(str)
    g['home'] = m.str.contains(' vs. ').astype(int)
    g['opponent'] = m.str.split(r' vs\. | @ ', regex=True).str[-1]
    # team and opponent totals in each game, for possessions and usage
    t = g.groupby(['GAME_ID', 'TEAM_ABBREVIATION'])[['MIN', 'FGA', 'FTA', 'OREB', 'TOV']].sum().reset_index()
    t['tposs'] = t.FGA + 0.44 * t.FTA - t.OREB + t.TOV
    o = t.rename(columns={'TEAM_ABBREVIATION': 'opponent', 'tposs': 'oposs'})[['GAME_ID', 'opponent', 'oposs']]
    t = t.merge(o, on='GAME_ID')
    t = t[t.TEAM_ABBREVIATION != t.opponent]
    t['team_poss'] = 0.5 * (t.tposs + t.oposs)
    t = t.rename(columns={'MIN': 'tmin', 'FGA': 'tfga', 'FTA': 'tfta', 'TOV': 'ttov'})[
        ['GAME_ID', 'TEAM_ABBREVIATION', 'tmin', 'tfga', 'tfta', 'ttov', 'team_poss']]
    g = g.merge(t, on=['GAME_ID', 'TEAM_ABBREVIATION'], how='left')
    tsa = g.FGA + 0.44 * g.FTA
    g['ts'] = np.where(tsa > 0, g.PTS / (2 * tsa), np.nan)
    share = np.where(g.tmin > 0, g.MIN / (g.tmin / 5.0), np.nan)
    g['poss'] = g.team_poss * share
    plays = g.tfga + 0.44 * g.tfta + g.ttov
    g['usg'] = np.where((g.MIN > 0) & (plays > 0), 100.0 * (g.FGA + 0.44 * g.FTA + g.TOV) * (g.tmin / 5.0) / (g.MIN * plays), np.nan)
    out = pd.DataFrame({
        'game_id': g.GAME_ID, 'date': g.date, 'player_id': g.PLAYER_ID.astype(int), 'player': g.PLAYER_NAME,
        'team': g.TEAM_ABBREVIATION, 'opponent': g.opponent, 'home': g.home, 'result': g.WL.where(g.WL.astype(str) != '', None),
        'min': g.MIN.round(2), 'pts': g.PTS, 'fgm': g.FGM, 'fga': g.FGA, 'fg3m': g.FG3M, 'fg3a': g.FG3A, 'ftm': g.FTM,
        'fta': g.FTA, 'oreb': g.OREB, 'dreb': g.DREB, 'reb': g.REB, 'ast': g.AST, 'tov': g.TOV, 'stl': g.STL,
        'blk': g.BLK, 'blka': g.BLKA, 'pf': g.PF, 'pfd': g.PFD, 'plus_minus': g.PLUS_MINUS, 'dd2': g.DD2, 'td3': g.TD3,
        'ts': g.ts, 'usg': g.usg.round(1), 'team_poss': g.team_poss.round(1), 'poss': g.poss.round(1)})
    out = out.sort_values(['date', 'game_id', 'team', 'player_id'], kind='mergesort').reset_index(drop=True)
    return out[PG_COLUMNS]


def write_player_games(season, gl, out=None):
    df = player_games_frame(gl, season)
    rows = frame_rows(df, PG_COLUMNS, {'ts': 3, 'min': 2, 'usg': 1, 'team_poss': 1, 'poss': 1})
    through = newest(rows, PG_COLUMNS)
    path = os.path.join(out or OUT_HOSTED, 'nba', 'player_games', f'{season}.json.gz')
    raw, gz = write_table(path, 'nba', 'player_games', season, PG_COLUMNS, rows, through, {'season_type': SEASON_TYPE})
    return {'season': season, 'rows': len(rows), 'raw': raw, 'gz': gz, 'through': through, 'path': path}


# ---------------------------------------------------------------- shots
def shots_frame(frames, season, assisted=None, home_of=None):
    """ShotChartDetail frames (one per team) -> shots rows. `assisted` maps (game_id, event_id) -> 0/1.
    `home_of` maps (game_id, team) -> 1/0 from the game logs: the NBA's two tables disagree on which
    side was at home in a few neutral-site games (2024-25's Mexico City game), and the Data Room
    takes the game logs' word in both tables so they join cleanly."""
    s = pd.concat([f for f in frames if f is not None and len(f)], ignore_index=True) if frames else pd.DataFrame()
    if not len(s):
        return pd.DataFrame(columns=SHOT_COLUMNS)
    s = s.drop_duplicates(['GAME_ID', 'GAME_EVENT_ID', 'PLAYER_ID'])
    s['GAME_ID'] = s['GAME_ID'].map(gid)
    ds = s['GAME_DATE'].astype(str)
    s['date'] = ds.str.slice(0, 4) + '-' + ds.str.slice(4, 6) + '-' + ds.str.slice(6, 8) if not ds.str.contains('-').any() else ds.str.slice(0, 10)
    # The shot chart names the shooter's team only by id (and TEAM_NAME, a full name on stats.nba.com);
    # HTM / VTM are the game's two codes as they were that season (NJN, SEA ...). A team's code is
    # the one that is in every one of its games. (Until Nov 11 2026 this read a TEAM_ABBREVIATION
    # column the NBA's table doesn't have: every shot had no team and the home team as opponent.)
    code = {}
    for tid, grp in s.groupby('TEAM_ID'):
        both = pd.concat([grp.HTM, grp.VTM]).value_counts()
        code[tid] = both.index[0] if len(both) else None
    s['team'] = s.TEAM_ID.map(code)
    mins = pd.to_numeric(s.MINUTES_REMAINING, errors='coerce')
    secs = pd.to_numeric(s.SECONDS_REMAINING, errors='coerce')
    per = pd.to_numeric(s.PERIOD, errors='coerce')
    out = pd.DataFrame({
        'game_id': s.GAME_ID, 'date': s.date, 'player_id': pd.to_numeric(s.PLAYER_ID).astype(int), 'player': s.PLAYER_NAME,
        'team': s.team, 'home': None, 'opponent': None, 'period': per,
        'clock': [f'{int(a)}:{int(b):02d}' if a == a and b == b else None for a, b in zip(mins, secs)],
        'seconds_left': mins * 60 + secs, 'event_id': pd.to_numeric(s.GAME_EVENT_ID).astype(int),
        'made': pd.to_numeric(s.SHOT_MADE_FLAG).astype(int),
        'value': np.where(s.SHOT_TYPE.astype(str).str.startswith('3'), 3, 2),
        # area and range are the NBA's own; in the ESPN-built season in progress, from x, y (basketball/shot_areas.py)
        'action': s.ACTION_TYPE, 'zone': s.SHOT_ZONE_BASIC, 'area': s.get('SHOT_ZONE_AREA'), 'range': s.get('SHOT_ZONE_RANGE'),
        'distance': pd.to_numeric(s.SHOT_DISTANCE, errors='coerce'), 'x': pd.to_numeric(s.LOC_X, errors='coerce'),
        'y': pd.to_numeric(s.LOC_Y, errors='coerce')})
    out['opponent'] = np.where(out.team.values == s.HTM.values, s.VTM.values, s.HTM.values)
    home = (out.team.values == s.HTM.values).astype(int)
    if home_of:
        home = np.array([home_of.get((g, t), h) for g, t, h in zip(out.game_id, out.team, home)])
    out['home'] = home
    if assisted is not None:
        out['assisted'] = [assisted.get((g, e)) for g, e in zip(out.game_id, out.event_id)]
    elif 'ASSISTED' in s.columns:
        # the ESPN-built season in progress (espn_shim.py): ESPN's own record of the assist on the play
        out['assisted'] = [None if v is None or v != v else int(v) for v in s.ASSISTED]
    else:
        out['assisted'] = None
    out = out.sort_values(['date', 'game_id', 'period', 'seconds_left', 'event_id'], ascending=[True, True, True, False, True],
                          kind='mergesort').reset_index(drop=True)
    return out[SHOT_COLUMNS]


def home_map(gl):
    """(game_id, team) -> 1 at home, 0 away, from a PlayerGameLogs frame's MATCHUP."""
    if gl is None or not len(gl):
        return {}
    g = gl[['GAME_ID', 'TEAM_ABBREVIATION', 'MATCHUP']].drop_duplicates(['GAME_ID', 'TEAM_ABBREVIATION'])
    return {(gid(a), b): int(' vs. ' in str(c)) for a, b, c in zip(g.GAME_ID, g.TEAM_ABBREVIATION, g.MATCHUP)}


def write_shots(season, frames, assisted=None, out=None, extra=None, home_of=None, log=print):
    df = shots_frame(frames, season, assisted, home_of)
    if assisted is None and len(df) and df.assisted.isna().all():
        # a finished season from the NBA's shot chart, which has no assists: ESPN's play-by-play joined on (B51)
        import nba_assisted as NA
        df['assisted'] = NA.flags(season, df, log=log)
    rows = frame_rows(df, SHOT_COLUMNS)
    through = newest(rows, SHOT_COLUMNS)
    path = os.path.join(out or OUT_HOSTED, 'nba', 'shots', f'{season}.json.gz')
    raw, gz = write_table(path, 'nba', 'shots', season, SHOT_COLUMNS, rows, through, dict({'season_type': SEASON_TYPE}, **(extra or {})))
    return {'season': season, 'rows': len(rows), 'raw': raw, 'gz': gz, 'through': through, 'path': path}


# ---------------------------------------------------------------- through the engine
def _engine():
    # the caller's engine: the Mac's (archive, run from ~/Basketball-Savant) or the cloud's (with the shim)
    eng = os.environ.get('NBA_ENGINE_DIR', os.getcwd())
    if eng not in sys.path:
        sys.path.insert(0, eng)
    import savant_engine as E
    return E


def fetch_game_logs(season):
    E = _engine()
    from nba_api.stats.endpoints import playergamelogs as G
    return E.call(G.PlayerGameLogs, dict(season_nullable=season, season_type_nullable=SEASON_TYPE))


def team_ids():
    from nba_api.stats.static import teams
    return sorted(t['id'] for t in teams.get_teams())


def fetch_shots(season, log=print):
    E = _engine()
    from nba_api.stats.endpoints import shotchartdetail as SC
    frames = []
    for tid in team_ids():
        params = dict(team_id=tid, player_id=0, season_nullable=season, season_type_all_star=SEASON_TYPE,
                      context_measure_simple='FGA')
        df = E.call(SC.ShotChartDetail, params, frame=0)
        if os.environ.get('DATAROOM_DISK_LIGHT') == '1':
            # the raw responses are ~3 MB a team-season; savant_shots.py throws them away too
            try:
                import savant_config as C
                os.remove(os.path.join(C.CACHE_DIR, E._key('ShotChartDetail', params, 0) + '.json'))
            except OSError:
                pass
        if df is not None and len(df):
            df = df.copy()
            frames.append(df)
    log(f'  {season}: {sum(len(f) for f in frames)} shots from {len(frames)} teams')
    return frames


def reconcile_card(pg_path, card_path, season):
    """The player-games just written, summed, against the season card the same pass wrote
    (out/current.json): 3PA, FTA, 2PA and TS% for every player (tools/dataroom/reconcile.py's
    rule). -> (players compared, mismatches, an example)."""
    import gzip
    import json as _json
    from collections import Counter, defaultdict
    with gzip.open(pg_path, 'rt') as f:
        d = _json.load(f)
    with open(card_path) as f:
        card = _json.load(f)
    ix = {c: i for i, c in enumerate(d['columns'])}
    tot = defaultdict(Counter)
    for r in d['rows']:
        for k in ('pts', 'fga', 'fg3a', 'fta'):
            tot[r[ix['player_id']]][k] += r[ix[k]] or 0
    n = bad = 0
    ex = None
    for p in (card.get('data', {}).get(season) or {}).get('players', []):
        t, m = tot.get(p['id']), p.get('m') or {}
        if t is None:
            continue
        sn = lambda k: ((m.get(k) or {}).get('season') or {})  # noqa: E731
        checks = [(k, got, sn(key).get('n')) for k, key, got in (('3PA', 'tp3', t['fg3a']), ('FTA', 'ft', t['fta']), ('2PA', 'tp2', t['fga'] - t['fg3a'])) if sn(key).get('n') is not None]
        tsa = t['fga'] + 0.44 * t['fta']
        if sn('ts').get('v') is not None and tsa > 0 and abs(round(t['pts'] / (2 * tsa), 3) - sn('ts')['v']) > 0.0011:
            checks.append(('TS', round(t['pts'] / (2 * tsa), 3), sn('ts')['v']))
        if not checks:
            continue
        n += 1
        off = [c for c in checks if c[0] == 'TS' or c[1] != c[2]]
        if off:
            bad += 1
            ex = ex or (p.get('name'), off)
    return n, bad, ex


# ---------------------------------------------------------------- tracking games
TG_KEY = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent']
# the columns that come from NBA.com's hustle table (tracking_games.COLUMNS; the test holds the two lists together)
TG_HUSTLE = ['contests', 'contests_2', 'contests_3', 'deflections', 'charges', 'screen_ast', 'screen_ast_pts', 'loose_balls',
             'loose_balls_off', 'loose_balls_def', 'box_outs', 'box_outs_off', 'box_outs_def']
TG_MISSING_MAX = 0.02   # share of the season's player-games (with minutes, through the bundle's date) allowed to lack tracking


def published_through(table, season, path=None):
    """The last day of a season's published table, from the catalog in this checkout (None: not published)."""
    path = path or CATALOG
    if not os.path.exists(path):
        return None
    with gzip.open(path, 'rt') as g:
        t = json.load(g)['sports'].get('nba', {}).get(table) or {}
    return ((t.get('seasons') or {}).get(season) or {}).get('through')


def only_hustle_off(doc):
    """The Mac's check of the whole bundle ran, and every total that is off is in the hustle table: the camera
    tables matched NBA.com's season totals to the last day."""
    chk = doc.get('check') or {}
    return bool(not chk.get('ok') and not chk.get('why') and (chk.get('compared') or 0) > 0 and chk.get('through') == doc.get('through')
                and chk.get('tables_off') == ['hustle'])


def published_table(table, season):
    """The season's published file, checked against the catalog's sha256 (fetch.py)."""
    import tempfile

    import fetch
    with tempfile.TemporaryDirectory() as d:
        if fetch.main('nba', table, d, [season]):
            raise RuntimeError(f'the published {table} {season} could not be fetched')
        return read_table(os.path.join(d, f'nba-{table}-{season}.json.gz'))


SHOT_KINDS = ('cs', 'pu')             # catch-and-shoot, pull-up


def shot_blanks(rows, columns, box):
    """A blank and a zero say what they mean in the catch-and-shoot and pull-up columns. box: {(game, player): (fga, fg3a)}.

    B544: NBA.com leaves a man's threes blank when he took none of a kind that day and nothing else is missing. Where
    the box score has him at no threes at all, that blank is a zero; any other blank stays (a real gap).
    B545: Lakers v Nuggets, Dec 23 2026, was not tracked, and all 30 men carried zeros for a game with 182 shots.
    Where nobody in a game has a catch-and-shoot or pull-up try and the box score has shots, those columns are blank.
    Changes rows in place -> (zeros filled, [games blanked])."""
    I = {c: columns.index(c) for k in SHOT_KINDS for c in (f'{k}_fgm', f'{k}_fga', f'{k}_fg3m', f'{k}_fg3a', f'{k}_pts') if c in columns}
    if not I:
        return 0, []
    tries, shots = {}, {}
    for r in rows:
        g = r[0]
        tries[g] = tries.get(g, 0) + sum(r[I[c]] or 0 for c in I if c.endswith('_fga'))
        shots[g] = shots.get(g, 0) + (box[(g, r[2])][0] or 0)
    untracked = sorted(g for g in tries if not tries[g] and shots[g])
    filled = 0
    for r in rows:
        if r[0] in untracked:
            for i in I.values():
                r[i] = None
            continue
        for k in SHOT_KINDS:
            if f'{k}_fga' not in I or r[I[f'{k}_fga']] is None or box[(r[0], r[2])][1] != 0:
                continue
            for c in (f'{k}_fg3m', f'{k}_fg3a'):
                if c in I and r[I[c]] is None:
                    r[I[c]], filled = 0, filled + 1
    return filled, untracked


def write_tracking_games(season, tracking_dir, pg_path, out=None, log=print, published=published_table):
    """The Mac's game-by-game tracking and hustle bundle (pipeline/basketball/tracking_games.py, in the
    tracking-data upload as games/<season>.json.gz) -> the Data Room's nba.tracking_games, each row tied
    to its game in this season's player_games. Published only when the Mac's check against NBA.com's
    season totals passed, every row has exactly one player-game, and almost every player-game with
    minutes through the bundle's date has its tracking row, and never when it ends before the version
    already published (B450: a morning's check held back six days that had matched, and the table lost
    them). Otherwise nothing is written (the last published version stays, and its `through` says how old it is).

    When the hustle table alone is off (B640, Dec 29 2026: 320 of 31,722 totals, all hustle, held four days of drives,
    touches and passes that matched), the camera columns go out. The hustle columns keep the values already published,
    which passed their own check, and are blank after them, never the new ones: `hustle_through` names the last day."""
    src = os.path.join(tracking_dir or '', 'games', f'{season}.json.gz')
    if not tracking_dir or not os.path.exists(src):
        log(f'  data room tracking_games {season}: no bundle in the Mac\'s upload')
        return None
    doc = read_table(src)
    if doc.get('table') != 'tracking_games' or doc.get('season') != season or doc.get('schema') != 1:
        raise ValueError(f"the Mac's bundle is {doc.get('table')} {doc.get('season')} schema {doc.get('schema')}")
    chk = doc.get('check') or {}
    held = only_hustle_off(doc)
    if not chk.get('ok') and not held:
        log(f"::warning::the Mac's tracking games for {season} did not pass its check against NBA.com ({chk.get('why') or str(chk.get('off')) + ' totals off'}); not published")
        return None
    cols = doc['columns']
    if cols[:4] != ['date', 'player_id', 'player', 'team']:
        raise ValueError(f'unexpected bundle columns {cols[:4]}')
    through = doc['through']
    live = published_through('tracking_games', season)
    if live and through < live:
        log(f"::warning::the Mac's tracking games for {season} stop at {through}; the published table runs through {live} and stays")
        return None
    if held:
        try:
            old = published('tracking_games', season)
            oc = [old['columns'].index(c) for c in ('game_id', 'player_id', *TG_HUSTLE)]
            old_hustle = {(str(r[oc[0]]), int(r[oc[1]])): [r[i] for i in oc[2:]] for r in old['rows']}
            hustle_through = old.get('hustle_through') or old['through']
        except Exception as e:  # noqa
            log(f"::warning::the Mac's hustle numbers for {season} did not pass its check against NBA.com ({chk.get('off')} totals off), "
                f'and the published ones could not be read to keep ({repr(e)[:160]}); not published')
            return None
    pg = read_table(pg_path)
    pc = pg['columns']
    P = {c: pc.index(c) for c in ('game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'min', 'fga', 'fg3a')}
    games = {}
    for r in pg['rows']:
        games[(int(r[P['player_id']]), r[P['date']])] = r
    rows, seen, later, unmatched, empty = [], set(), 0, [], []
    for r in doc['rows']:
        k = (int(r[1]), r[0])
        if k in seen:
            raise ValueError(f'two tracking rows for player {k[0]} on {k[1]}')
        seen.add(k)
        if pg.get('through') and r[0] > pg['through']:
            later += 1
            continue
        g = games.get(k)
        if g is None:
            # NBA.com sometimes lists a player in one or two tables for a game the box score has him
            # out of (DeAndre Jordan, Nov 29 2026: zeros in catch-and-shoot and pull-ups, in no other
            # table). A row with nothing but zeros and blanks carries no numbers; it is left out and
            # counted. A row with any real number and no game stops the table.
            if all(v in (None, 0) for v in r[4:]):
                empty.append(f'{r[2]} {r[0]}')
            else:
                unmatched.append(f'{r[2]} {r[0]}')
            continue
        rows.append([g[P['game_id']], r[0], k[0], g[P['player']], g[P['team']], g[P['opponent']], *r[4:]])
    played = [k for k, g in games.items() if k[1] <= through and (g[P['min']] or 0) > 0]
    missing = [k for k in played if k not in seen]
    if unmatched or len(missing) > TG_MISSING_MAX * max(1, len(played)):
        log(f"::warning::tracking_games {season}: {len(unmatched)} tracking rows with no player-game (e.g. {unmatched[:3]}), "
            f"{len(missing)} of {len(played)} player-games without tracking; not published")
        return None
    rows.sort(key=lambda r: (r[1], str(r[0]), r[4], r[2]))
    path = os.path.join(out or OUT_HOSTED, 'nba', 'tracking_games', f'{season}.json.gz')
    columns = TG_KEY + cols[4:]
    filled, untracked = shot_blanks(rows, columns, {(g[P['game_id']], k[0]): (g[P['fga']], g[P['fg3a']]) for k, g in games.items()})
    if held:
        at = [columns.index(c) for c in TG_HUSTLE]
        for r in rows:
            keep = old_hustle.get((str(r[0]), r[2])) if r[1] <= hustle_through else None
            for j, i in enumerate(at):
                r[i] = keep[j] if keep else None
    raw, gz = write_table(path, 'nba', 'tracking_games', season, columns, rows, through,
                          {'season_type': SEASON_TYPE, 'checked': chk, **({'hustle_through': hustle_through} if held else {}), 'without_tracking': len(missing), 'empty_without_game': empty, 'shots_not_tracked': untracked})
    log(f'  data room tracking_games {season}: {len(rows)} rows through {through} ({len(missing)} player-games without tracking, '
        f'{len(empty)} empty rows with no box-score game left out, {later} after the box scores; {filled} blank threes were zeros, '
        f'shot types not tracked in {len(untracked)} games)')
    rep = {'season': season, 'rows': len(rows), 'raw': raw, 'gz': gz, 'through': through, 'path': path}
    if held:
        rep['held'] = (f"tracking games {season}: NBA.com's hustle days do not add up to its season totals ({chk.get('off')} off); "
                       f'hustle columns stop at {hustle_through}, the camera columns run through {through}')
    return rep


def build_current(season, out_public=None, out_hosted=None, log=print, card=os.path.join('out', 'current.json'), tracking=None):
    """The season in progress, inside the cloud refresh (the ESPN shim answers E.call). The
    player-games are held to the season card the same pass wrote before anything is kept: a table
    that fails its reconciliation is never shipped (BUILD.md ground rule 1), so on a mismatch both
    files are removed and publish.sh has nothing to upload."""
    gl = fetch_game_logs(season)
    rep = [write_player_games(season, gl, out_hosted)]
    try:
        rep.append(write_shots(season, fetch_shots(season, log=log), out=out_hosted, home_of=home_map(gl)))
    except Exception as e:  # noqa
        log(f'  data room shots {season}: failed ({repr(e)[:120]})')
    if card and os.path.exists(card):
        n, bad, ex = reconcile_card(rep[0]['path'], card, season)
        if bad or not n:
            for r in rep:
                os.remove(r['path'])
            log(f'::warning::the Data Room NBA tables for {season} did not reconcile with the season card ({bad} of {n} players off, e.g. {ex}); not published')
            return []
        log(f'  data room: {n} players reconcile with the season card')
    try:
        r = write_tracking_games(season, tracking, rep[0]['path'], out_hosted, log=log)
        if r:
            rep.append(r)
    except Exception as e:  # noqa
        log(f'::warning::the Data Room tracking_games {season} failed: {repr(e)[:160]}')
    return rep


if __name__ == '__main__':
    what, span = sys.argv[1], sys.argv[2]
    a, b = (span.split(':') + [span])[:2]
    for s in seasons_between(a, b):
        if what == 'player_games':
            r = write_player_games(s, fetch_game_logs(s))
        elif what == 'shots':
            r = write_shots(s, fetch_shots(s), home_of=home_map(fetch_game_logs(s)))
        else:
            raise SystemExit(f'unknown table {what}')
        print(f"nba {what} {s}: {r['rows']} rows, {r['raw']/1e6:.1f} MB raw, {r['gz']/1e6:.2f} MB gz, through {r['through']}", flush=True)
