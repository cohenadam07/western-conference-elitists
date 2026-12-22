"""A game that is in the FTN file but not charted yet is left out, never counted as zeros (B324, Dec 2026).

FTN posts a game's play list before the charting. Week 15 2026 CHI at BUF and SEA at PHI sat blank for days, and
Josh Allen's Week 15 read 0% catchable while Caleb Williams' season fell from 71.7% to 64.4%.

Every play below is made up. The two shapes are the real ones: a charted game's rows, and an uncharted game's rows as
FTN ships them (blank text, zero counts, FALSE flags, and is_no_huddle already filled in).

    python3 pipeline/football/tests_b324.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.append(os.path.join(HERE, '..', 'dataroom'))
import ftn_agg  # noqa: E402
import nfl  # noqa: E402
import splits  # noqa: E402
import weekly  # noqa: E402

DONE, WAITING, SPARSE = '2026_01_AAA_BBB', '2026_02_AAA_CCC', '2026_03_AAA_DDD'
QB, WR = '00-0000001', '00-0000002'
N = 40                                   # throws a game, enough for the splits' minimums
FLAGS = ['is_no_huddle', 'is_motion', 'is_play_action', 'is_screen_pass', 'is_rpo', 'is_trick_play',
         'is_qb_out_of_pocket', 'is_interception_worthy', 'is_throw_away', 'is_catchable_ball', 'is_contested_ball',
         'is_created_reception', 'is_drop', 'is_qb_sneak', 'is_qb_fault_sack']


def ftn_row(game, play, charted):
    r = dict(nflverse_game_id=game, nflverse_play_id=play, starting_hash=None, qb_location=None, read_thrown=None,
             n_offense_backfield=0, n_defense_box=0, n_blitzers=0, n_pass_rushers=0, **{c: False for c in FLAGS})
    r['is_no_huddle'] = play % 10 == 0   # arrives with the play list, charted or not
    if charted:
        r.update(starting_hash='L', qb_location='S', read_thrown='1', n_offense_backfield=1, n_defense_box=6,
                 n_pass_rushers=4, is_motion=play % 2 == 0, is_catchable_ball=play % 4 != 0)
    return r


def pbp_row(game, week, play):
    r = {c: None for c in {src for _, src in nfl.PBP} | set(ftn_agg.PBP_COLS) | set(splits.PBP_COLS)}
    r.update(game_id=game, play_id=play, season_type='REG', week=week, game_date='2026-09-%02d' % (7 * week),
             home_team=game[-3:], away_team='AAA', posteam='AAA', defteam=game[-3:], qtr=1, down=1, ydstogo=10,
             yardline_100=50, score_differential=0, roof='outdoors', play_type='pass', qb_dropback=1, pass_attempt=1,
             complete_pass=1, sack=0, qb_kneel=0, qb_spike=0, qb_scramble=0, two_point_attempt=0, interception=0,
             touchdown=0, pass_touchdown=0, rush_touchdown=0, first_down=0, yards_gained=5, passing_yards=5,
             receiving_yards=5, air_yards=5, epa=0.1, qb_epa=0.1, success=1, passer_player_id=QB,
             receiver_player_id=WR)
    return r


class Uncharted(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.tmp.name
        os.makedirs(os.path.join(d, 'pbp'))
        games = [(DONE, 1), (WAITING, 2), (SPARSE, 3)]
        plays = range(1, N + 1)
        pd.DataFrame([pbp_row(g, w, p) for g, w in games for p in plays]).to_parquet(
            os.path.join(d, 'pbp', 'pbp_2026.parquet'))
        # the third game has one charted play and the rest blank: started, so it stays
        pd.DataFrame([ftn_row(g, p, g == DONE or (g == SPARSE and p == 1)) for g, _ in games for p in plays]).to_csv(
            os.path.join(d, 'ftn_2026.csv'), index=False)
        pd.DataFrame([dict(gsis_id=QB, position='QB'), dict(gsis_id=WR, position='WR')]).to_csv(
            os.path.join(d, 'players.csv'), index=False)
        ftn_agg.RAW = splits.RAW = nfl.RAW = d
        ftn_agg.OUT = splits.OUT = os.path.join(d, 'out')
        cls.log = io.StringIO()
        with contextlib.redirect_stdout(cls.log):
            ftn_agg.run_season(2026)
            splits.run_season(2026)
            cls.plays = nfl.load_plays(2026)
        with open(os.path.join(d, 'out', 'ftn_2026.json')) as f:
            cls.agg = json.load(f)
        with open(os.path.join(d, 'out', '2026.json')) as f:
            cls.split = json.load(f)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_card_leaves_the_game_out_of_both_halves(self):
        for table, den in (('qb', 'chart_att'), ('rec', 'chart_tgt')):
            weeks = {r['week']: r for r in self.agg[table]}
            self.assertNotIn(2, weeks, table)
            self.assertEqual((weeks[1]['catchable'], weeks[1][den]), (30, N), table)
        self.assertNotIn(2, {r['week'] for r in self.agg['line']})

    def test_a_game_with_one_charted_play_stays(self):
        self.assertIn(3, {r['week'] for r in self.agg['qb']})
        self.assertEqual(self.plays[self.plays.game_id == SPARSE].motion.notna().sum(), N)

    def test_the_splits_keep_the_plays_but_not_as_no_motion(self):
        q = self.split['q'][QB]
        self.assertEqual(q['all'][0], 3 * N)
        self.assertEqual(q['motion.y'][0] + q['motion.n'][0], 2 * N)
        self.assertEqual(q['pa.n'][0], 2 * N)

    def test_the_data_room_says_null_not_zero(self):
        cols = [c for c, _ in nfl.FTN]
        g = self.plays[self.plays.game_id == WAITING]
        self.assertEqual(len(g), N)
        self.assertEqual(int(g[cols].notna().sum().sum()), 0)
        self.assertEqual(int(self.plays[self.plays.game_id == DONE].motion.sum()), N // 2)

    def test_the_log_names_the_game_each_time(self):
        lines = [x for x in self.log.getvalue().splitlines() if 'not charted yet' in x]
        self.assertEqual(len(lines), 3)
        for x in lines:
            self.assertIn(WAITING, x)
            self.assertNotIn(DONE, x)
            self.assertNotIn(SPARSE, x)

    def test_the_page_is_told_which_games_are_waiting(self):
        played = {(1, 'AAA'), (1, 'BBB'), (2, 'AAA'), (2, 'CCC')}
        self.assertEqual(weekly.uncharted(2026, played, {(1, 'AAA'), (1, 'BBB')}), {'2': ['AAA', 'CCC']})
        self.assertEqual(weekly.uncharted(2021, played, set()), {})      # FTN starts in 2022
        with open(os.path.join(HERE, '..', '..', 'public', 'football-savant.html'), encoding='utf-8') as f:
            page = f.read()
        self.assertIn('idx.uncharted', page)
        self.assertIn("wait?'Not charted yet'", page)

    def test_a_game_whose_throws_were_never_charted_is_left_out(self):
        """B349: BAL at TB, Week 7 of 2024. The look before the snap is there on some plays, not one throw is."""
        import ftn_charted
        rows = [ftn_row(DONE, p, True) for p in range(1, 5)]
        for p in range(1, 5):
            r = ftn_row(WAITING, p, False)
            if p < 3:
                r.update(starting_hash='L', qb_location='S', n_offense_backfield=1, n_defense_box=6, is_motion=True)
            rows.append(r)
        f = pd.DataFrame(rows)
        self.assertEqual(ftn_charted.uncharted_games(f), [WAITING])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(set(ftn_charted.charted_only(f, 'test').nflverse_game_id), {DONE})
        f.loc[(f.nflverse_game_id == WAITING) & (f.nflverse_play_id == 1), 'is_catchable_ball'] = True
        self.assertEqual(ftn_charted.uncharted_games(f), [])         # one charted throw keeps the game


if __name__ == '__main__':
    unittest.main()
