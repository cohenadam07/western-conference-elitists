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

PG_COLS = ['game_id', 'date', 'player_id', 'player', 'team', 'opponent', 'min']


def setup(rows, check=None, pg_rows=None):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, 'games'))
    doc = {'schema': 1, 'sport': 'nba', 'table': 'tracking_games', 'season': '2026-27', 'through': '2026-12-02',
           'columns': ['date', 'player_id', 'player', 'team', 'drives', 'deflections'], 'rows': rows,
           'check': check if check is not None else {'ok': True, 'off': 0}}
    with gzip.open(os.path.join(d, 'games', '2026-27.json.gz'), 'wt') as g:
        json.dump(doc, g)
    pg = {'schema': 1, 'season': '2026-27', 'through': '2026-12-03', 'columns': PG_COLS, 'rows': pg_rows or [
        ['g1', '2026-12-01', 1, 'A', 'AAA', 'BBB', 30], ['g2', '2026-12-02', 1, 'A', 'AAA', 'CCC', 25],
        ['g1', '2026-12-01', 2, 'B', 'BBB', 'AAA', 12], ['g3', '2026-12-03', 2, 'B', 'BBB', 'DDD', 20]]}
    with gzip.open(os.path.join(d, 'pg.json.gz'), 'wt') as g:
        json.dump(pg, g)
    return d


def run(d, live=None):
    msgs = []
    nba.CATALOG = os.path.join(d, 'catalog.json.gz')       # not this checkout's: `live` is what is published
    if live:
        with gzip.open(nba.CATALOG, 'wt') as g:
            json.dump({'sports': {'nba': {'tracking_games': {'seasons': {'2026-27': {'through': live}}}}}}, g)
    r = nba.write_tracking_games('2026-27', d, os.path.join(d, 'pg.json.gz'), out=os.path.join(d, 'out'), log=msgs.append)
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


if __name__ == '__main__':
    for name, fn in list(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
