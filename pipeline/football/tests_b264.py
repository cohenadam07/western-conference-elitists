"""The NFL number fixes of Dec 22 2026 (B264-B273, B325-B327). Every row built here is made up; the archive checks
at the end read the files the site ships.

    python3 pipeline/football/tests_b264.py
"""
import glob
import json
import os
import sys
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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


if __name__ == '__main__':
    unittest.main()
