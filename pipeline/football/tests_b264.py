"""The NFL number fixes of Dec 22 2026 (B264-B273, B325-B327). Every row built here is made up; the archive checks
at the end read the files the site ships.

    python3 pipeline/football/tests_b264.py
"""
import glob
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(HERE, '..', 'dataroom'))
PUBLIC = os.path.join(HERE, '..', '..', 'public')


class PlayoffGamePages(unittest.TestCase):
    """B272: a club that later moved had no plays in its own playoff game."""

    def test_plays_take_the_schedules_code(self):
        import games_build as GB
        g = pd.DataFrame({'posteam': ['LA', 'TEN', None], 'defteam': ['TEN', 'LA', None],
                          'penalty_team': [None, 'LA', None], 'td_team': ['LA', None, None], 'timeout_team': [None, None, 'LA']})
        out = GB.on_schedule_codes(g, 'TEN', 'STL')
        self.assertEqual(list(out.posteam)[:2], ['STL', 'TEN'])
        self.assertEqual(list(out.defteam)[:2], ['TEN', 'STL'])
        self.assertEqual(out.penalty_team[1], 'STL')
        self.assertEqual(out.td_team[0], 'STL')
        self.assertEqual(out.timeout_team[2], 'STL')
        self.assertEqual(g.posteam[0], 'LA')          # the caller's frame is left alone
        blank = GB.on_schedule_codes(pd.DataFrame({'posteam': ['', 'MIN']}), 'STL', 'MIN')
        self.assertEqual(list(blank.posteam.notna()), [False, True])      # a two-minute warning has no team

    def test_a_team_with_no_plays_is_not_written(self):
        import games_build as GB
        with self.assertRaises(ValueError):
            GB.check_game({'id': 'made_up', 'team': {'TEN': {'plays': 74}, 'STL': {'plays': 0}}})
        GB.check_game({'id': 'made_up', 'team': {'TEN': {'plays': 74}, 'STL': {'plays': 60}}})

    def test_every_page_on_file_has_both_teams(self):
        files = [f for f in glob.glob(os.path.join(PUBLIC, 'football-games', '*.json')) if os.path.basename(f)[0].isdigit()]
        self.assertGreater(len(files), 300)
        for f in files:
            with open(f) as fh:
                j = json.load(fh)
            sides = {j['home']['t'], j['away']['t']}
            for t in sides:
                self.assertGreater(j['team'][t]['plays'], 25, f'{j["id"]}: {t}')
            self.assertLessEqual({d['t'] for d in j['drives']}, sides, j['id'])


def season(y, best=0, g=17, **k):
    return dict(season=y, team='PHI', g=g, w=9, l=8, t=0, pw=0, pl=0, sb=0, best=best, **k)


class PlayoffRate(unittest.TestCase):
    """B327: the season being played counted as a missed playoffs."""

    def sched(self, div_scores):
        rows = [dict(season=2025, game_type='DIV', home_score=20, away_score=17)] * 4
        rows += [dict(season=2026, game_type='REG', home_score=20, away_score=17)]
        rows += [dict(season=2026, game_type='DIV', home_score=s, away_score=s) for s in div_scores]
        return pd.DataFrame(rows)

    def test_when_a_season_is_settled(self):
        import coaches as C
        self.assertEqual(C.unsettled_season(self.sched([])), 2026)
        self.assertEqual(C.unsettled_season(self.sched([20, 17, 24, None])), 2026)
        self.assertIsNone(C.unsettled_season(self.sched([20, 17, 24, 10])))

    def test_the_rate_leaves_it_out(self):
        import coaches as C
        ss = [season(y, best=1) for y in range(2021, 2026)] + [season(2026, g=14)]
        c = C.career_of(ss, 2026)
        self.assertEqual((c['po'], c['po_n'], c['porate'], c['seasons']), (5, 5, 100.0, 6))
        c = C.career_of(ss, None)              # settled, and he missed: now it counts
        self.assertEqual((c['po'], c['po_n'], c['porate']), (5, 6, 83.3))

    def test_a_first_season_still_being_played_has_no_rate(self):
        import coaches as C
        c = C.career_of([season(2026, g=14)], 2026)
        self.assertEqual((c['po'], c['po_n'], c['porate']), (0, 0, None))


def card(pos, y=2025, qb=None, rush=None, rec=None, ex=None, **row):
    """One player's season through the season card's own function."""
    import build as B
    r = dict(player_id='x', games=17, **row)
    return B.build_player(r, pos, {}, {}, {}, {}, {}, {}, qb, rush, rec, None, None, {}, None, 17,
                          lambda y, dist: 0.7, y, ex=ex)


class AdjustedNetYards(unittest.TestCase):
    """B264: the source writes yards lost to sacks as a negative number, and they were added."""
    LINE = dict(attempts=500, completions=330, passing_yards=4000, passing_tds=30, passing_interceptions=10,
                sacks_suffered=40, sack_yards_lost=-280)

    def test_sack_yards_are_taken_away(self):
        m, _ = card('QB', **self.LINE)
        self.assertAlmostEqual(m['anya'], (4000 + 600 - 450 - 280) / 540, places=3)
        m, _ = card('QB', **dict(self.LINE, sack_yards_lost=280))      # if the source ever drops the sign
        self.assertAlmostEqual(m['anya'], (4000 + 600 - 450 - 280) / 540, places=3)

    def test_the_award_keeps_the_input_its_weights_were_fitted_on(self):
        import award as A
        self.assertAlmostEqual(A.anya_as_fitted(self.LINE), (4000 + 600 - 450 + 280) / 540)
        p = dict(pos='QB', m=dict(anya=7.2, cpoe=1.0), awin=dict(anya=8.2))
        self.assertEqual(A.as_fitted(p)['m'], dict(anya=8.2, cpoe=1.0))
        self.assertEqual(p['m']['anya'], 7.2)                            # the card's own number is left alone


class FinishingCoach(unittest.TestCase):
    """B265: a card named the coach who was fired in the season, not the one who finished it."""

    def test_the_last_games_coach(self):
        import build as B
        d = tempfile.mkdtemp()
        try:
            g = [dict(season=2024, game_type='REG', gameday=day, home_team='CHI', away_team='GB', home_score=20, away_score=17,
                      home_coach='Matt Eberflus', away_coach='Matt LaFleur') for day in ('2024-11-17', '2024-12-08')]
            pd.DataFrame(g).to_csv(os.path.join(d, 'schedules.csv'), index=False)
            with mock.patch.object(B, 'RAW', d):
                rec = B.load_records()
            self.assertEqual(rec[('CHI', 2024)]['coach'], 'Thomas Brown')
            self.assertEqual(rec[('GB', 2024)]['coach'], 'Matt LaFleur')
        finally:
            shutil.rmtree(d)


class LongKicks(unittest.TestCase):
    ROW = dict(fg_att=10, fg_made=7, fg_long=56, fg_made_list='30;31;32;33;34;52;56', fg_missed_list='55',
               fg_blocked_list='58;40')

    def test_a_blocked_long_try_is_a_miss(self):
        """B267"""
        m, d = card('K', **self.ROW)
        self.assertAlmostEqual(m['fg50'], 50.0, places=3)          # 2 of 4, the blocked 58 among them
        self.assertEqual(d['fga50'], 4)
        self.assertAlmostEqual(m['fgoe'], (7 - 8 * 0.7) / 8, places=3)       # over expected still leaves blocks out

    def test_one_blocked_kick_a_game_is_still_read(self):
        """B267: where no kicker had two blocks in a game, the column came in as numbers and no block counted."""
        import build as B
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, 'wk_2024.csv')
            pd.DataFrame([dict(player_id='a', fg_att=2, fg_made=1, fg_made_list='51', fg_blocked_list='54'),
                          dict(player_id='b', fg_att=1, fg_made=1, fg_made_list='30', fg_blocked_list=None)]).to_csv(p, index=False)
            rows = B.read_lines(p).to_dict('records')
        finally:
            shutil.rmtree(d)
        m, n = card('K', **{k: v for k, v in rows[0].items() if k != 'player_id'})
        self.assertEqual((m['fg50'], n['fga50']), (50.0, 2))
        self.assertNotIn('fg50', card('K', **{k: v for k, v in rows[1].items() if k != 'player_id'})[0])

    def test_a_kickers_games_add_up_to_his_season(self):
        """B267, B268, on the files the site ships."""
        with open(os.path.join(PUBLIC, 'football-savant-data.json')) as f:
            data = json.load(f)['data']
        checked = 0
        for y in range(1999, 2026):
            season = {p['id']: p for p in data[str(y)]['players'] if p['pos'] == 'K'}
            for f in glob.glob(os.path.join(PUBLIC, 'football-weekly', str(y), 'pack-*.json')):
                with open(f) as fh:
                    for i, r in json.load(fh).items():
                        if i in season:
                            tries = sum(v or 0 for v in r['d'].get('fga50') or [])
                            self.assertEqual(tries, season[i]['d'].get('fga50') or 0, (y, season[i]['name']))
                            made = sum((v or 0) * (n or 0) for v, n in zip(r['m'].get('fg50') or [], r['d'].get('fga50') or []))
                            if tries:
                                self.assertAlmostEqual(made / tries, season[i]['m']['fg50'], delta=0.06, msg=str((y, season[i]['name'])))
                                checked += 1
        self.assertGreater(checked, 850)

    def test_a_window_weighs_it_by_long_tries(self):
        """B268"""
        import metrics as M
        row = next(m for m in M.METRICS if m['key'] == 'fg50')
        self.assertEqual((row['den'], row['thr'], row['wden']), ('fga', 40, 'fga50'))
        self.assertIn('fga50', M.DENOMS)


class PartsOfASample(unittest.TestCase):
    """B268, second half: rates made of third downs, the red zone and extra points, weighed by all his plays or games."""
    KEYS = {'td3conv': ('td3', 'db', 80), 'rztd': ('rzdb', 'db', 60), 'rztdcar': ('rzcar', 'car', 30), 'patpct': ('pata', 'g', 10)}

    def test_each_names_its_own_tries(self):
        import metrics as M
        import weekly as W
        for k, (wden, den, thr) in self.KEYS.items():
            row = next(m for m in M.METRICS if m['key'] == k)
            self.assertEqual((row['wden'], row['den'], row['thr']), (wden, den, thr))       # who is ranked is as before
            self.assertIn(wden, M.DENOMS)
            self.assertNotIn(wden, M.DENOM_CORE)
        # two made-up spans: 1 for 1, then 9 for 19, with the bigger number of all plays on the first
        for k, (wden, den, _) in self.KEYS.items():
            m, d = W.join([({k: 100.0}, {den: 90, wden: 1}), ({k: 900 / 19}, {den: 10, wden: 19})])
            self.assertAlmostEqual(m[k], 50.0, msg=k)
            self.assertEqual(d[den], 100)

    def test_a_card_carries_them(self):
        from collections import defaultdict
        m, d = card('QB', qb=defaultdict(float, db=300, att=280, td3=80, td3_conv=30, rz_db=40, rz_td=10), attempts=280)
        self.assertEqual((d['td3'], d['rzdb'], round(m['td3conv'], 2), round(m['rztd'], 2)), (80, 40, 37.5, 25.0))
        m, d = card('RB', rush=defaultdict(float, car=100, rz_car=20, rz_td=5), carries=100)
        self.assertEqual((d['rzcar'], round(m['rztdcar'], 2)), (20, 25.0))
        m, d = card('K', fg_att=10, fg_made=8, pat_att=30, pat_made=27)
        self.assertEqual((d['pata'], round(m['patpct'], 2)), (30, 90.0))

    def test_on_file(self):
        """Every season's rate has its count, and the two make a whole number of plays wherever the source has not since
        changed one (check_b264.py counts the plays themselves)."""
        with open(os.path.join(PUBLIC, 'football-savant-data.json')) as f:
            data = json.load(f)['data']
        seen = apart = 0
        for y in range(1999, 2026):
            for p in data[str(y)]['players']:
                for k, (wden, _, _) in self.KEYS.items():
                    self.assertEqual(k in p['m'], wden in p['d'] and (wden != 'td3' or k in p['m']), (y, p['name'], k))
                    if k in p['m']:
                        made = p['m'][k] * p['d'][wden] / 100
                        seen += 1
                        apart += abs(made - round(made)) > 0.001
        self.assertGreater(seen, 8000)
        self.assertLess(apart, 45)


class CatchesWithoutTargets(unittest.TestCase):
    """B270: 2006 to 2008 have yards after the catch and no target counts."""

    def test_yards_after_catch_need_no_targets(self):
        rec = dict(tgt=0, rec=98, yac=359, ay_c=1134, ay=1134, deep=0)
        m, _ = card('WR', y=2007, rec=rec, receptions=98, receiving_yards=1493, targets=0)
        self.assertAlmostEqual(m['yacrec'], 359 / 98, places=3)
        self.assertAlmostEqual(m['ybcr'], 1134 / 98, places=3)
        m, _ = card('WR', y=2005, rec=rec, receptions=98, receiving_yards=1493, targets=0)
        self.assertNotIn('yacrec', m)                    # not recorded before 2006


class MovedClubs(unittest.TestCase):
    """B266: OAK, SD and STL in the schedule are LV, LAC and LA in the play-by-play."""

    def test_home_plays_go_to_the_home_coach(self):
        import coaches as C
        d = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(d, 'pbp'))
            rows = []
            for t, o, epa in (('LV', 'KC', 0.5), ('KC', 'LV', -0.5)):
                for i in range(30):
                    rows.append(dict(game_id='2015_01_KC_OAK', posteam=t, defteam=o, play_type='pass', epa=epa, down=1, ydstogo=10,
                                     yardline_100=60, wp=0.5, qtr=1, half_seconds_remaining=1500 - i, shotgun=1, no_huddle=0,
                                     qb_dropback=1, qb_scramble=0, passer_player_id='q', rusher_player_id=None, pass_oe=1.0, special=0, two_point_attempt=0, season_type='REG',
                                     game_seconds_remaining=3600 - 30 * i, penalty=0, aborted_play=0))
            pd.DataFrame(rows).to_parquet(os.path.join(d, 'pbp', 'pbp_2015.parquet'))
            g = pd.DataFrame([dict(season=2015, game_id='2015_01_KC_OAK', home_team='OAK', away_team='KC', home_coach='Home Man',
                                   away_coach='Away Man')])
            with mock.patch.object(C, 'RAW', d):
                st = C.build_style(2015, g)
            self.assertEqual(set(st), {('Home Man', 'LV'), ('Away Man', 'KC')})
            self.assertAlmostEqual(st[('Home Man', 'LV')]['off_epa'], 0.5)
        finally:
            shutil.rmtree(d)


class NotTracked(unittest.TestCase):
    def test_tempo_starts_in_2001(self):
        """B325"""
        import coaches as C
        self.assertEqual([C.tracked('sec_play', y) for y in (1999, 2000, 2001, 2025)], [False, False, True, True])

    def test_no_huddle_starts_in_2003(self):
        """B326"""
        import coaches as C
        self.assertEqual([C.tracked('nohuddle', y) for y in (1999, 2002, 2003, 2025)], [False, False, True, True])
        self.assertTrue(C.tracked('shotgun', 1999))


class CoachingOnFile(unittest.TestCase):
    """B266, B325, B326, B327 on the file the site ships."""

    def test_every_coach(self):
        with open(os.path.join(PUBLIC, 'coaching-savant-data.json')) as f:
            coaches = json.load(f)['coaches']
        moved = 0
        for name, c in coaches.items():
            car, ss = c['career'], c['seasons']
            self.assertIn(len(ss) - car['po_n'], (0, 1), name)
            self.assertLessEqual(car['po'], car['po_n'], name)
            if car['po_n']:
                self.assertAlmostEqual(car['porate'], 100 * car['po'] / car['po_n'], delta=0.051, msg=name)
            else:
                self.assertIsNone(car['porate'], name)
            for r in ss:
                who = '%s %d' % (name, r['season'])
                self.assertTrue(r['season'] >= 2001 or r.get('sec_play') is None, who)
                self.assertTrue(r['season'] >= 2003 or r.get('nohuddle') is None, who)
                self.assertTrue(r['season'] >= 2006 or r.get('proe') is None, who)
                if set(r['team'].split('/')) & {'OAK', 'SD', 'STL'}:
                    self.assertIsNotNone(r.get('off_epa'), who)
                    moved += 1
        self.assertEqual(moved, 60)


class NoTargets(unittest.TestCase):
    """B390, B392: from 2003 to 2008 an incompletion does not name the man it was thrown to."""
    GONE = ('epatot', 'wpa', 'xfp', 'fpoe', 'tdoe', 'sospr', 'tgt', 'catch')

    def row(self, pos, y, **k):
        rec = dict(tgt=60, tgt_succ=35, rec=60, tgt_epa=70.0, wpa=2.0, sos_n=60, sos_x=1.0, xyac_n=60, yac_x=400, xyac=350, yac=400, ay_c=500,
                   rz_tgt=0, ay=0, deep=0)
        ex = dict(xfp_n=16, xfp=160, xfp_fp=240, xtd=4, xtd_td=9, t_recy=2000, t_rectd=20, t_recfd=150)
        return card(pos, y=y, rec=rec, ex=ex, receptions=60, receiving_yards=900, receiving_epa=70.0, targets=1, **k)

    def test_a_receivers_totals_are_not_tracked(self):
        for pos in ('WR', 'TE', 'RB'):
            m, d = self.row(pos, 2007)
            self.assertEqual([k for k in self.GONE if k in m], [], pos)
            self.assertNotIn('tgt', d)                              # so 20 catches qualify him, not 35 targets
            self.assertAlmostEqual(m['ydshr'], 45.0, places=3)      # a share of what was caught needs no target
            self.assertAlmostEqual(m['xyacoe'], 50 / 60, places=3)
        for y in (2002, 2009):
            self.assertEqual(self.row('WR', y)[0]['epatot'], 70.0)

    def test_a_quarterback_keeps_his(self):
        m, _ = card('QB', y=2007, qb=dict(db=500, db_epa=50.0, db_succ=250, scr=20, tw=10, wpa=1.5), attempts=450, passing_epa=50.0)
        self.assertEqual((m['epatot'], m['wpa']), (50.0, 1.5))

    def test_on_file(self):
        with open(os.path.join(PUBLIC, 'football-savant-data.json')) as f:
            data = json.load(f)['data']
        for y in range(1999, 2026):
            men = [p for p in data[str(y)]['players'] if p['pos'] in ('WR', 'TE', 'RB')]
            out = y in range(2003, 2009)
            self.assertEqual(any('epatot' in p['m'] or 'wpa' in p['m'] for p in men), not out, y)
            if out:
                self.assertFalse(any(k in p['m'] for p in men for k in self.GONE), y)
                self.assertFalse(any('tgt' in p['d'] for p in men), y)
                self.assertFalse(any(a['s'] == 'targets' for p in men for a in p.get('acc') or []), y)
                self.assertTrue(all(p['qualified'] for p in men if p['pos'] != 'RB' and p['d'].get('rec', 0) >= 20), y)
            with open(os.path.join(PUBLIC, 'football-splits', '%d.json' % y)) as f:
                self.assertEqual(bool(json.load(f)['t']), not out, y)
            with open(os.path.join(PUBLIC, 'football-maps', '%d.json' % y)) as f:
                self.assertEqual(bool(json.load(f)['rec']), y >= 2009, y)


class Scrambles(unittest.TestCase):
    """B391: qb_dropback is 0 on most scrambles of 1999 to 2005."""

    def test_a_scramble_is_a_dropback(self):
        from tracked import dropback
        d = pd.DataFrame(dict(qb_dropback=[1] * 5 + [0, 0, 0, 0], qb_scramble=[0] * 5 + [1, 1, 0, 1],
                              play_type=['pass'] * 5 + ['run', 'no_play', 'run', 'run'],
                              passer_player_id=['qb'] * 5 + [None] * 4, rusher_player_id=[None] * 5 + ['qb', 'qb', 'qb', 'back']))
        # a scramble; one wiped out by a penalty; a plain run; a running back's carry with the flag on it
        self.assertEqual(list(dropback(d))[5:], [1, 0, 0, 0])

    def test_on_file(self):
        with open(os.path.join(PUBLIC, 'football-savant-data.json')) as f:
            data = json.load(f)['data']
        for y in range(1999, 2026):
            q = [p['m']['scrrate'] for p in data[str(y)]['players'] if p['pos'] == 'QB' and p['qualified']]
            self.assertGreater(sum(q) / len(q), 2.0, y)             # 0.0 in 2003 before
        vick = next(p for p in data['2004']['players'] if p['name'] == 'Mike Vick')
        self.assertGreater(vick['m']['scrrate'], 15)
        self.assertAlmostEqual(vick['m']['epadb'], -0.05, delta=0.01)


class Baselines(unittest.TestCase):
    """The spread of every season's line through week N (football-pace)."""

    def test_only_the_fix_moves_a_spread(self):
        from patch_b264 import moved_spread
        # made up: the source moved the top from 9 to 7 since the site published, the fix adds a man and 0.5 at the top
        self.assertEqual(moved_spread([50, 1, 5, 9], [50, 1, 4, 7], [51, 1, 4, 7.5]), [51, 1, 5, 9.5])
        self.assertEqual(moved_spread([50, 1, 5, 5.1], [50, 1, 4, 5], [50, 1, 4.5, 5]), [50, 1, 5.1, 5.5])       # back in order
        self.assertEqual(moved_spread([50, 9, 5, 1], [50, 9, 5, 1], [50, 9, 5, 0.5]), [50, 9, 5, 0.5])            # low is good

    def test_on_file(self):
        for n in range(1, 18):
            with open(os.path.join(PUBLIC, 'football-pace', 'w%02d.json' % n)) as f:
                pools = json.load(f)['pools']
            for pos, row in pools.items():
                for k, v in row.items():
                    self.assertIn(v[1:], (sorted(v[1:]), sorted(v[1:], reverse=True)), (n, pos, k))
            for pos in ('WR', 'TE'):                                     # 2003 to 2008 has no receiver totals (B390)
                self.assertLess(pools[pos]['epatot'][0], pools[pos]['recy'][0], (n, pos))


class DataRoom(unittest.TestCase):
    """The nfl tables: B265, B269, B271, B273."""

    def setUp(self):
        import nfl as N
        self.N, self.d = N, tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, 'pbp'))
        for k in ('RAW', 'OUT', 'PUB'):
            q = mock.patch.object(N, k, self.d)
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(N, 'SCHED', os.path.join(self.d, 'schedules.csv'))
        q.start()
        self.addCleanup(q.stop)
        self.addCleanup(shutil.rmtree, self.d)

    def plays(self, y, rows):
        import pyarrow as pa
        import pyarrow.parquet as pq
        base = dict(game_id=f'{y}_01_KC_OAK', season_type='REG', week=1, game_date=f'{y}-09-12', home_team='LV', away_team='KC',
                    posteam='LV', defteam='KC', play_type=None, epa=0.0, qb_epa=0.0, success=0.0, pass_attempt=0.0, rush_attempt=0.0,
                    sack=0.0, complete_pass=0.0, field_goal_attempt=0.0, extra_point_attempt=0.0, punt_attempt=0.0,
                    kickoff_attempt=0.0, no_huddle=0.0, qb_hit=0.0)
        pq.write_table(pa.Table.from_pylist([dict(base, play_id=i + 1, **r) for i, r in enumerate(rows)]),
                       os.path.join(self.d, 'pbp', f'pbp_{y}.parquet'))

    def test_a_real_play_without_a_play_type_is_kept(self):
        self.plays(1999, [dict(play_type='pass', pass_attempt=1.0, epa=0.4, qb_epa=0.4), dict(pass_attempt=1.0, complete_pass=1.0),
                          dict(rush_attempt=1.0, epa=0.7), {}, dict(extra_point_attempt=1.0, epa=0.1)])
        t = self.N.load_plays(1999)
        self.assertEqual(list(t.play_id), [1, 2, 3, 5])                  # the timeout is not a play
        self.assertEqual(int(t.complete_pass.sum()), 1)
        self.assertTrue(pd.isna(t.epa[1]))                               # a written 0 is no EPA
        self.assertEqual(t.epa[2], 0.7)
        self.assertTrue(t.no_huddle.isna().all())

    def test_a_count_of_no_men_is_blank(self):
        self.plays(2022, [dict(play_type='run', rush_attempt=1.0), dict(play_type='pass', pass_attempt=1.0)])
        gid = '2022_01_KC_OAK'
        pd.DataFrame(dict(nflverse_game_id=[gid] * 2, nflverse_play_id=[1, 2], n_defense_box=[0, 6], n_pass_rushers=[0, 4],
                          read_thrown=['', '1'])
                     ).to_csv(os.path.join(self.d, 'ftn_2022.csv'), index=False)
        t = self.N.load_plays(2022)
        self.assertEqual([None if pd.isna(v) else v for v in t.ftn_box], [None, 6])
        self.assertEqual([None if pd.isna(v) else v for v in t.ftn_rushers], [None, 4])
        self.assertEqual(list(t.no_huddle), [0, 0])                      # recorded, and none

    def schedule(self, y, day='-09-12', home='OAK'):
        pd.DataFrame([dict(season=y, game_type='REG', week=1, gameday=f'{y}{day}', game_id=f'{y}_01_KC_{home}', home_team=home,
                           away_team='KC', home_score=20, away_score=17, home_coach='Fired Man', away_coach='Andy Reid', spread_line=1,
                           total_line=44, location='Home', overtime=0, home_moneyline=1, away_moneyline=1, home_rest=7, away_rest=7,
                           div_game=1, roof='', surface='', temp=60, wind=5, home_qb_id='q', away_qb_id='r', home_qb_name='Q',
                           away_qb_name='R')]).to_csv(os.path.join(self.d, 'schedules.csv'), index=False)

    def games(self, y):
        import gzip
        p = os.path.join(self.d, 'p.json.gz')
        with gzip.open(p, 'wt') as f:
            json.dump(dict(columns=self.N.PLAY_COLUMNS, rows=[]), f)
        self.N.build_games(y, p)
        with gzip.open(os.path.join(self.d, 'nfl', 'games', f'{y}.json.gz'), 'rt') as f:
            j = json.load(f)
        return [dict(zip(j['columns'], r)) for r in j['rows']]

    def test_a_game_without_plays_has_todays_team_code(self):
        self.schedule(2000)
        self.assertEqual({r['team'] for r in self.games(2000)}, {'LV', 'KC'})

    def test_the_coach_is_the_man_who_coached_the_game(self):
        self.schedule(2025, '-11-16', 'NYG')
        self.assertEqual({r['team']: r['coach'] for r in self.games(2025)}['NYG'], 'Mike Kafka')

    def test_untracked_box_columns_are_blank(self):
        import gzip
        for y, tgt, tfl in ((2007, None, None), (2012, 12, 0)):
            self.schedule(y)
            pd.DataFrame([dict(player_id='p1', week=1, season_type='REG', targets=12, def_tackles_for_loss=0, receptions=8,
                               receiving_yards_after_catch=30)]).to_csv(os.path.join(self.d, f'wk_{y}.csv'), index=False)
            with mock.patch.object(self.N, '_weekly_players', lambda y: {'p1': dict(pos='WR', w=[1], t=['LV'], o=['KC'])}), \
                    mock.patch.object(self.N, '_names', lambda y: {}):
                self.N.build_player_games(y)
            with gzip.open(os.path.join(self.d, 'nfl', 'player_games', f'{y}.json.gz'), 'rt') as f:
                j = json.load(f)
            r = dict(zip(j['columns'], j['rows'][0]))
            self.assertEqual((r['targets'], r['tackles_for_loss'], r['receptions'], r['receiving_yac']), (tgt, tfl, 8, 30))
            self.assertEqual(r['game_id'], f'{y}_01_KC_OAK')             # B271: found under the club's old code


if __name__ == '__main__':
    unittest.main()
