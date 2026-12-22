"""College football's play ids keep every digit (B397): the plays table's real build, on made-up plays.

    python3 -W ignore pipeline/dataroom/test_cfb_play_ids.py        (part of npm run check:dataroom)

ESPN's play ids have 18 digits. Written as numbers, the connector and the Parquet copies (JavaScript) rounded them, and
two to four plays of a game shared one id. The ids below are made up in ESPN's form; so is every other value.
"""
import gzip
import json
import os
import sys
import tempfile
import types

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', '..')))
TMP = tempfile.mkdtemp()
os.environ['DATAROOM_HOSTED'] = TMP
import cfb  # noqa: E402
from common import write_table  # noqa: E402

GAME = 401012246
# four neighbours a double cannot tell apart, and a short id as the season in progress has
IDS = [401012246101849901, 401012246101849902, 401012246101849903, 401012246101849904, 4010122461]


def as_javascript(v):
    """What JSON.parse gives for the value: a number is a double, text is text."""
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v


def frame():
    d = pd.DataFrame({'game_id': [GAME] * 5, 'play_id': IDS[::-1], 'off': [1, 2, 1, 2, 1], 'deff': [2, 1, 2, 1, 2], 'home': [1] * 5})
    zero = ('season_type week period secs_half secs_game down dist ytg score_diff yards ep epa wp wpa succ sc garbage_cfbd garbage_wp '
            'is_pass is_rush attp comp f_sack f_int f_fum_lost is_td fd f_scramble f_kneel f_spike f_pen f_pen_noplay xpass xc rz pdn '
            'c_ok c_shotgun c_nh c_air c_yac c_press c_n_tk').split()
    none = ('drive_id passer rusher receiver sack1 int_by pbu_by ff_by tk1 tk2 c_hur1 c_hur2 c_pbu1 c_tk1 c_tk2 c_tk3').split()
    for c in zero:
        d[c] = 0
    for c in none:
        d[c] = float('nan')
    for c in ('cat', 'ptype', 'c_depth', 'c_side', 'c_run_dir'):
        d[c] = 'x'
    return d


def build():
    """cfb.build_plays itself, its two inputs (the page's play frame and the published names) made up."""
    pg = types.ModuleType('pipeline.cfb.playergame')
    pg.prepare_plays = lambda y, games, which: frame()
    import pipeline.cfb as pkg
    pkg.playergame = pg
    sys.modules['pipeline.cfb.playergame'] = pg
    games = pd.DataFrame({'game_id': [GAME], 'season': [2025], 'home': [1], 'away': [2], 'home_team': ['Home'], 'away_team': ['Away'],
                          'date': ['2025-09-06T19:30:00Z']})
    cfb._names = lambda y: {}
    real = pd.read_parquet
    pd.read_parquet = lambda *a, **k: games
    try:
        cfb.build_plays(2025)
    finally:
        pd.read_parquet = real
    return json.load(gzip.open(os.path.join(TMP, 'cfb', 'plays', '2025.json.gz')))


def test_build_keeps_every_id():
    d = build()
    p = d['columns'].index('play_id')
    got = [as_javascript(r[p]) for r in d['rows']]
    assert len(set(got)) == 5, f'{len(set(got))} different ids read back for 5 plays'
    assert got == [str(i) for i in sorted(IDS)], got      # every digit, in the order of the numbers they spell


def test_writer_refuses_a_number_no_reader_keeps():
    path = os.path.join(TMP, 't.json.gz')
    for v, ok in ((2 ** 53 - 1, True), (2 ** 53, False), (-2 ** 53, False), (str(2 ** 60), True), (1.5, True), (None, True)):
        try:
            write_table(path, 'x', 'y', 1, ['a', 'an_id'], [[1, v]], None)
            wrote = True
        except ValueError as e:
            wrote = False
            assert 'an_id' in str(e) and 'text' in str(e), e
        assert wrote == ok, (v, wrote)


def test_retype_changes_only_the_ids():
    """A published season (ids as numbers, every digit in the file) comes out as a fresh build writes it."""
    fresh = build()
    built = open(os.path.join(TMP, 'cfb', 'plays', '2025.json.gz'), 'rb').read()
    old = json.loads(json.dumps(fresh))
    p = old['columns'].index('play_id')
    for r in old['rows']:
        r[p] = int(r[p])
    src = tempfile.mkdtemp()
    f = os.path.join(src, 'cfb-plays-2025.json.gz')

    def published(doc):
        with gzip.open(f, 'wt') as g:
            json.dump(doc, g)
    published(old)
    cfb.retype_plays(src, 2025)
    assert open(os.path.join(TMP, 'cfb', 'plays', '2025.json.gz'), 'rb').read() == built, 'not the bytes a build writes'
    published(fresh)          # a season already done stays as it is
    cfb.retype_plays(src, 2025)
    assert open(os.path.join(TMP, 'cfb', 'plays', '2025.json.gz'), 'rb').read() == built
    old['rows'][1][p] = old['rows'][0][p]
    published(old)            # two plays with one id in the file itself: refused, not published
    try:
        cfb.retype_plays(src, 2025)
    except ValueError as e:
        assert '5 rows, 4 different plays' in str(e), e
    else:
        raise AssertionError('a repeated id was written')


if __name__ == '__main__':
    bad = 0
    for name, fn in [(k, v) for k, v in list(globals().items()) if k.startswith('test_')]:
        try:
            fn()
            print('ok  ', name)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print('FAIL', name, repr(e)[:300])
    print(f'cfb play ids: {bad} failed')
    sys.exit(1 if bad else 0)
