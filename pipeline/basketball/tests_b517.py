"""B517 (Dec 2026): 2025-26 ball screens were blank for every player and team, and the site said the NBA had published
none. The NBA had; our stored copy of the season was older than the table. A finished season's blank stat now needs its
tables or a true reason.

    python3 -W ignore pipeline/basketball/tests_b517.py
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

import ext_config as XC   # noqa: E402
import ext_files as XFL   # noqa: E402
import ext_guard as G     # noqa: E402


def season_file(public, season, why=None, through=None):
    """A season file, written by the real writer, where one man has one stat and everything else is blank."""
    row = [None] * len(XFL.KEYS)
    row[XFL.KEYS.index('rimfreq')] = [0.3, 50]
    doc = {'schema': XFL.SCHEMA, 'season': season, 'generated': 'x', 'through': through, 'keys': XFL.KEYS,
           'windows': ['season'], 'players': {'1': {'season': row}}, 'why': why or {}}
    XFL.write(XFL.season_path(public, season), doc)
    return json.load(open(XFL.season_path(public, season)))


class NoUnexplainedBlank(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pub = self.tmp.name

    def test_a_finished_season_with_an_unexplained_blank_is_stopped(self):
        d = season_file(self.pub, '2025-26')
        self.assertEqual(d['withheld']['bsh75'], XC.WITHHELD_DEFAULT)
        bad = G.unexplained(self.pub, live='2026-27')
        self.assertEqual(len(bad), 1)
        self.assertIn('bsh75', bad[0])

    def test_a_true_reason_passes(self):
        blank = season_file(self.pub, '2025-26')['withheld']
        season_file(self.pub, '2025-26', why={k: 'a checked reason' for k in blank})
        self.assertEqual(G.unexplained(self.pub, live='2026-27'), [])

    def test_the_season_in_progress_is_left_to_its_own_refresh(self):
        season_file(self.pub, '2026-27', through='2026-12-27')
        self.assertEqual(G.unexplained(self.pub, live='2026-27'), [])
        self.assertEqual(len(G.unexplained(self.pub, live='2027-28')), 1)       # and is held to it once it is over

    def test_the_old_wording_is_caught_too(self):
        p = XFL.season_path(self.pub, '2025-26')
        d = season_file(self.pub, '2025-26')
        d['withheld'] = {'bss75': 'The NBA published no values for this stat this season.'}
        json.dump(d, open(p, 'w'))
        self.assertEqual(len(G.unexplained(self.pub)), 1)

    def test_the_default_does_not_blame_the_nba(self):
        self.assertNotIn('NBA', XC.withheld_reason('bsh75', '2025-26'))


class TeamBlocks(unittest.TestCase):
    def test_every_finished_season_with_the_table_has_all_30_teams(self):
        d = json.load(open(os.path.join(ROOT, 'public', 'savant-teams.json')))['data']
        for s in (s for s in d if s >= XC.BY_KEY['bsh75']['first']):
            for t in d[s]['teams']:
                self.assertTrue((t.get('bs') or {}).get('why') or {'o', 'd'} <= set(t.get('bs') or {}), f"{s} {t['abbr']}")

    def test_2025_26_by_hand(self):
        """The NBA's team table for 2025-26, read directly: Atlanta ran 5,960 screens on offense and faced 6,265."""
        d = json.load(open(os.path.join(ROOT, 'public', 'savant-teams.json')))['data']['2025-26']['teams']
        atl = next(t for t in d if t['abbr'] == 'ATL')['bs']
        self.assertEqual((atl['o']['n'], atl['o']['ppp'], atl['d']['n'], atl['d']['ppp']), (5960, 1.138, 6265, 1.1))


if __name__ == '__main__':
    unittest.main()
