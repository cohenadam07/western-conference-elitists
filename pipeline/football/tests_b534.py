"""B534 and B568 (Dec 2026): a game nobody has charted is not a game nobody was thrown at.

Pro Football Reference's weekly file never got 16 games of 2023 to 2025 beyond their sacks, and runs days behind the stat
table all season. Both were counted as games with no targets, hurries or hits: on Dec 22 2026 Rock Ya-Sin read 9.2 targets
per 100 snaps, 11.4 in the games that were charted.

The three-week season here is made up: DET's week 2 is in the file with sacks alone, and its week 3 is not in it yet.

    python3 -W ignore pipeline/football/tests_b534.py
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pfr_charted  # noqa: E402
import pfr_week  # noqa: E402

DEF = ['def_ints', 'def_targets', 'def_completions_allowed', 'def_yards_allowed', 'def_receiving_td_allowed',
       'def_air_yards_completed', 'def_yards_after_catch', 'def_times_blitzed', 'def_times_hurried', 'def_times_hitqb',
       'def_sacks', 'def_pressures', 'def_tackles_combined', 'def_missed_tackles', 'def_adot']


def made_up():
    d = tempfile.mkdtemp()
    rows = [dict(game_id=f'2026_0{w}_CHI_DET', game_type='REG', week=w, team='DET', opponent='CHI', pfr_player_id='x',
                 **{**dict.fromkeys(DEF, 0), **m})
            for w, m in ((1, dict(def_targets=6, def_completions_allowed=4, def_yards_allowed=50, def_pressures=2,
                                  def_times_hurried=2, def_missed_tackles=1)),
                         (2, dict(def_sacks=1, def_pressures=1)))]
    pd.DataFrame(rows + [dict(r, pfr_player_id='pad' + ' ' * 200) for r in rows]).to_csv(os.path.join(d, 'advw_def_2026.csv'), index=False)
    pd.DataFrame([dict(player_id='g', season_type='REG', week=w, team='DET', receptions=0, targets=0, attempts=0, sacks_suffered=0,
                       def_tackles_solo=3, def_tackle_assists=0, def_sacks=float(w == 2), def_interceptions=0, def_pass_defended=1)
                  for w in (1, 2, 3)]).to_csv(os.path.join(d, 'wk_2026.csv'), index=False)
    pd.DataFrame([dict(game_type='REG', week=w, team='DET', pfr_player_id='x', defense_snaps=60) for w in (1, 2, 3)]
                 ).to_csv(os.path.join(d, 'snaps_2026.csv'), index=False)
    return d


class Uncharted(unittest.TestCase):
    def setUp(self):
        pfr_week._CACHE.clear()
        self.raw = made_up()

    def test_which_games(self):
        self.assertEqual(pfr_charted.uncharted_games(pd.read_csv(os.path.join(self.raw, 'advw_def_2026.csv'))), ['2026_02_CHI_DET'])
        self.assertEqual(pfr_week.uncharted(2026, self.raw), {(2, 'DET'), (3, 'DET')})

    def test_counts_and_what_they_are_set_against(self):
        r = pfr_week.season_rows(2026, {'x': 'g'}, self.raw)[('g', 2026)]
        self.assertEqual((r['def_tgt'], r['def_prss'], r['def_chart_g'], r['def_out_s'], r['def_out_sk'], r['def_out_ball']), (6, 2, 1, 120, 1, 2))
        self.assertAlmostEqual(r['def_m_tkl_percent'], 1 / 4)      # a miss and week 1's three tackles, not all nine

    def test_one_week_at_a_time(self):
        wk = pfr_week.week_rows(2026, {'x': 'g'}, self.raw)
        self.assertEqual(wk[1][('g', 2026)]['def_tgt'], 6)
        self.assertNotIn(2, wk)                                    # nothing charted: no row, never a zero

    def test_a_file_that_has_everything_changes_nothing(self):
        p = os.path.join(self.raw, 'wk_2026.csv')
        t = pd.read_csv(p)
        t[t.week == 1].to_csv(p, index=False)
        d = os.path.join(self.raw, 'advw_def_2026.csv')
        x = pd.read_csv(d)
        x[x.week == 1].to_csv(d, index=False)
        r = pfr_week.season_rows(2026, {'x': 'g'}, self.raw)[('g', 2026)]
        self.assertNotIn('def_chart_g', r)


class FinishedSeasons(unittest.TestCase):
    """The adjusted EPA of 2023 to 2025 (adjepa/past.json.gz) leaves the uncharted games out too: a season built before the
    rule would bring them back. The cases are read from the file itself against the same file as it was before Dec 28 2026."""

    @classmethod
    def setUpClass(cls):
        with gzip.open(os.path.join(HERE, 'adjepa', 'past.json.gz'), 'rt') as f:
            cls.past = json.load(f)

    def test_a_man_with_no_charted_game_has_no_number(self):
        for season, man in (('2024', '00-0032774'), ('2024', '00-0039313'), ('2025', '00-0033463')):
            for kind in ('cov', 'rush'):
                self.assertNotIn(man, self.past[season][kind], f'{man} {season} {kind}')
            self.assertIn(kind, self.past[season])

    def test_only_charted_snaps_are_counted(self):
        # pass snaps: all he played, then those in the games that were charted
        for season, man, played, charted in (('2023', '00-0034485', 438, 388), ('2024', '00-0037191', 614, 536), ('2025', '00-0036380', 642, 548)):
            for kind in ('cov', 'rush'):
                n = self.past[season][kind][man][0]
                self.assertNotEqual(n, played, f'{man} {season}: the uncharted games are back in')
                self.assertEqual(n, charted)

    def test_the_page_shows_the_same_season(self):
        """build.py puts past.json.gz into the archive: both must have been written from the same build."""
        self.assertTrue(all(len(self.past[y]['cov']) == len(self.past[y]['rush']) > 900 for y in ('2023', '2024', '2025')))


if __name__ == '__main__':
    unittest.main()
