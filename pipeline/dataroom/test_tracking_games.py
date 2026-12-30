"""The cloud's gate for the Mac's game-by-game tracking bundle (nba.write_tracking_games).

    python3 -W ignore pipeline/dataroom/test_tracking_games.py
"""
import gzip
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba  # noqa: E402

PG_COLS = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'min', 'fga', 'fg3a']


def setup(rows, check=None, pg_rows=None):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'games'))
    doc = {'schema': 1, 'sport': 'nba', 'table': 'tracking_games', 'season': '2026-27', 'through': '2026-12-02',
           'columns': ['date', 'player_id', 'player', 'team', 'drives', 'deflections'], 'rows': rows,
           'check': check if check is not None else {'ok': True, 'off': 0}}
    with gzip.open(os.path.join(d, 'games', '2026-27.json.gz'), 'wt') as g:
        json.dump(doc, g)
    pg = {'schema': 1, 'season': '2026-27', 'through': '2026-12-03', 'columns': PG_COLS, 'rows': pg_rows or [
        ['g1', '2026-12-01', 1, 'A', 'AAA', 'BBB', 30, 9, 2], ['g2', '2026-12-02', 1, 'A', 'AAA', 'CCC', 25, 6, 0],
        ['g1', '2026-12-01', 2, 'B', 'BBB', 'AAA', 12, 3, 0], ['g3', '2026-12-03', 2, 'B', 'BBB', 'DDD', 20, 4, 1]]}
    with gzip.open(os.path.join(d, 'pg.json.gz'), 'wt') as g:
        json.dump(pg, g)
    return d


def no_published(table, season):
    raise RuntimeError('no published file')


def run(d, live=None, published=None):
    msgs = []
    nba.CATALOG = os.path.join(d, 'catalog.json.gz')       # not this checkout's: `live` is what is published
    if live:
        with gzip.open(nba.CATALOG, 'wt') as g:
            json.dump({'sports': {'nba': {'tracking_games': {'seasons': {'2026-27': {'through': live}}}}}}, g)
    r = nba.write_tracking_games('2026-27', d, os.path.join(d, 'pg.json.gz'), out=os.path.join(d, 'out'), log=msgs.append,
                                 published=published or no_published)
    return r, ' '.join(msgs)


GOOD = [['2026-12-01', 1, 'A', 'AAA', 5, 2], ['2026-12-02', 1, 'A', 'AAA', 3, 0], ['2026-12-01', 2, 'B', 'BBB', 0, 1]]


def test_good():
    r, _ = run(setup(GOOD))
    assert r and r['rows'] == 3 and r['through'] == '2026-12-02', r
    doc = json.load(gzip.open(r['path']))
    assert doc['columns'][:6] == nba.TG_KEY and doc['rows'][0][:6] == ['g1', '2026-12-01', 1, 'A', 'AAA', 'BBB'], doc['rows'][0]
    assert doc['checked']['ok'] is True


def test_check_failed():
    r, m = run(setup(GOOD, check={'ok': False, 'off': 4}))
    assert r is None and 'did not pass its check' in m, m


def test_row_without_game():
    r, m = run(setup(GOOD + [['2026-12-02', 2, 'B', 'BBB', 4, 0]]))
    assert r is None and 'no player-game' in m, m
    # a row of zeros and blanks with no game carries no numbers: left out and counted
    r, m = run(setup(GOOD + [['2026-12-02', 2, 'B', 'BBB', None, 0]]))
    assert r and r['rows'] == 3 and '1 empty rows' in m, m


def test_missing_tracking():
    r, m = run(setup(GOOD[:2]))
    assert r is None and '1 of 3 player-games without tracking' in m, m


def test_duplicate():
    try:
        run(setup(GOOD + [GOOD[0]]))
    except ValueError as e:
        assert 'two tracking rows' in str(e)
    else:
        raise AssertionError('a duplicate row was accepted')


def test_never_replaced_by_a_shorter_table():
    # B450, Dec 22 2026: the table ran through Dec 20 and was replaced by one through Dec 14
    r, m = run(setup(GOOD), live='2026-12-03')
    assert r is None and 'runs through 2026-12-03 and stays' in m, m
    for live in ('2026-12-02', '2026-12-01'):       # the same day (corrected rows) or a newer one goes out
        r, m = run(setup(GOOD), live=live)
        assert r and r['through'] == '2026-12-02', m


COLS = nba.TG_KEY + ['cs_fgm', 'cs_fga', 'cs_fg3m', 'cs_fg3a', 'cs_pts', 'pu_fgm', 'pu_fga', 'pu_fg3m', 'pu_fg3a', 'pu_pts', 'deflections']


def line(game, pid, cs, pu, defl=1):
    return [game, '2026-12-01', pid, 'A', 'AAA', 'BBB', *cs, *pu, defl]


def test_a_blank_three_is_a_zero_only_where_the_box_has_none():
    # made-up lines in NBA.com's shape: a big with no threes, and a man with threes and a blank
    rows = [line('g1', 1, [1, 2, None, None, 2], [0, 1, None, None, 0]), line('g1', 2, [1, 2, None, None, 2], [0, 1, 0, 1, 0])]
    n, off = nba.shot_blanks(rows, COLS, {('g1', 1): (5, 0), ('g1', 2): (7, 3)})
    assert (n, off) == (4, []), (n, off)
    assert rows[0] == line('g1', 1, [1, 2, 0, 0, 2], [0, 1, 0, 0, 0]), rows[0]
    assert rows[1] == line('g1', 2, [1, 2, None, None, 2], [0, 1, 0, 1, 0]), rows[1]


def test_a_game_nobody_tracked_is_blank_not_zero():
    # LAL v DEN, Dec 23 2026 (401910184): every man at zero tries, 182 shots in the box
    z = [0, 0, None, None, 0]
    rows = [line('g1', 1, z, z), line('g1', 2, z, z), line('g2', 1, z, z), line('g2', 2, [1, 3, 1, 2, 3], z)]
    n, off = nba.shot_blanks(rows, COLS, {('g1', 1): (15, 6), ('g1', 2): (4, 0), ('g2', 1): (2, 0), ('g2', 2): (8, 4)})
    assert off == ['g1'], off
    assert rows[0] == line('g1', 1, [None] * 5, [None] * 5) and rows[1] == line('g1', 2, [None] * 5, [None] * 5), rows[:2]
    assert rows[2] == line('g2', 1, [0] * 5, [0] * 5), rows[2]          # tracked, and he had none
    assert rows[3][6:11] == [1, 3, 1, 2, 3]


# B640, Dec 29 2026: 320 of 31,722 totals off, every one in the hustle table, and drives, touches and passes that matched
# to the last day were held back with them.
HUSTLE = {'ok': False, 'compared': 31722, 'off': 320, 'through': '2026-12-02', 'tables_off': ['hustle']}


def hustle_run(check=HUSTLE, published=None):
    d = setup([])
    camera = ['drives']
    cols = ['date', 'player_id', 'player', 'team', *camera, *nba.TG_HUSTLE]
    p = os.path.join(d, 'games', '2026-27.json.gz')
    doc = json.load(gzip.open(p))
    doc.update(columns=cols, check=check, rows=[r[:5] + [99] * len(nba.TG_HUSTLE) for r in GOOD])       # 99: numbers that failed
    with gzip.open(p, 'wt') as g:
        json.dump(doc, g)
    return run(d, published=published or (lambda t, s: {
        'through': '2026-12-01', 'columns': nba.TG_KEY + camera + nba.TG_HUSTLE,
        'rows': [['g1', '2026-12-01', 1, 'A', 'AAA', 'BBB', 4, *range(13)]]}))


def test_hustle_alone_off_does_not_hold_the_camera_columns():
    r, m = hustle_run()
    assert r and r['through'] == '2026-12-02' and '320 off' in r['held'], (r, m)
    doc = json.load(gzip.open(r['path']))
    rows = {(x[0], x[2]): x[6:] for x in doc['rows']}
    assert rows[('g1', 1)] == [5, *range(13)], rows                  # the new drives, the hustle numbers that passed
    assert rows[('g2', 1)] == [3] + [None] * 13, rows                # after them: blank, never the ones that failed
    assert rows[('g1', 2)] == [0] + [None] * 13, rows                # no published row: blank, not zero
    assert doc['hustle_through'] == '2026-12-01' and doc['checked']['ok'] is False
    # held a second time: the published file runs on, and its hustle still ends where it ended
    r, _ = hustle_run(published=lambda t, s: dict(doc))
    again = json.load(gzip.open(r['path']))
    assert again['hustle_through'] == '2026-12-01' and again['rows'] == doc['rows'], again


def test_anything_else_off_still_holds_the_table():
    for check in ({**HUSTLE, 'tables_off': ['drives', 'hustle']}, {**HUSTLE, 'tables_off': ['drives']}, {**HUSTLE, 'tables_off': []},
                  {k: v for k, v in HUSTLE.items() if k != 'tables_off'}, {**HUSTLE, 'why': 'season totals not fetched'},
                  {**HUSTLE, 'compared': 0}, {**HUSTLE, 'through': '2026-12-01'}):
        r, m = hustle_run(check)
        assert r is None and 'did not pass its check' in m, (check, m)


def test_no_published_hustle_to_keep_holds_the_table():
    r, m = hustle_run(published=no_published)
    assert r is None and 'could not be read to keep' in m, m


def test_the_hustle_columns_are_the_macs():
    sys.path.insert(0, os.path.join(HERE, '..', 'basketball'))
    import tracking_games
    assert nba.TG_HUSTLE == [c for c, (table, _) in tracking_games.COLUMNS.items() if table == 'hustle']


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
