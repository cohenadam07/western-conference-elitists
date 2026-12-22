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


if __name__ == '__main__':
    unittest.main()
