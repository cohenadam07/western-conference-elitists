"""B535, B536 and B538 (Dec 2026): which week the season is through, and when it is over.

On Dec 24 2026 the page said "through week 14, week 15 under way" though week 15 had ended on the 21st and was in the
numbers: the week was read as the median team's games played, one low after the byes. And the first stat line of week 18
(two of its games are on a Saturday) would have ended the season for all 32 teams.

The schedules here are made up: four teams, two games a week, one bye each.

    python3 -W ignore pipeline/football/tests_b535.py
"""
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as B  # noqa: E402

PAIRS = [('ATL', 'BUF'), ('CHI', 'DAL')]


def season(played, stats, y=2026, weeks=18, byes=()):
    """Files for a season: `played` and `stats` say how many of each week's two games have a score and a stat line."""
    d = tempfile.mkdtemp()
    with open(os.path.join(d, 'schedules.csv'), 'w') as fh:
        fh.write('season,game_type,week,home_team,away_team,home_score,away_score\n')
        for w in range(1, weeks + 1):
            for i, (h, a) in enumerate(PAIRS):
                if (w, i) not in byes:
                    fh.write(f"{y},REG,{w},{h},{a},{'20,17' if i < played.get(w, 0) else ','}\n")
        fh.write(f'{y},WC,{weeks + 1},ATL,CHI,,\n')
    with open(os.path.join(d, f'wk_{y}.csv'), 'w') as fh:
        fh.write('week,season_type,team,player\n')
        for w, n in stats.items():
            for h, a in PAIRS[:n]:
                fh.write(f'{w},REG,{h},{"x" * 900}\n{w},REG,{a},{"x" * 900}\n')
    return mock.patch.object(B, 'RAW', d)


def records(n):
    return {(t, 2026): dict(w=n, l=0, t=0) for p in PAIRS for t in p}


class Week(unittest.TestCase):
    def progress(self, played, stats, games, **kw):
        with season(played, stats, **kw):
            wk, _, frac, done = B.season_progress(2026, records(games))
            return wk, done

    def test_a_finished_week_after_the_byes(self):          # the bug: 14 games each after 15 weeks
        full = {w: 2 for w in range(1, 16)}
        self.assertEqual(self.progress(full, full, 14, byes={(6, 0), (9, 1)}), (15, 15))

    def test_thursday_night_does_not_finish_a_week(self):
        full = {w: 2 for w in range(1, 15)} | {15: 1}
        self.assertEqual(self.progress(full, full, 14), (15, 14))

    def test_scores_in_before_the_stats(self):
        p, s = {w: 2 for w in range(1, 16)}, {w: 2 for w in range(1, 15)} | {15: 1}
        self.assertEqual(self.progress(p, s, 14), (15, 14))

    def test_week_one_on_a_thursday(self):
        self.assertEqual(self.progress({1: 1}, {1: 1}, 0), (1, 0))


class Over(unittest.TestCase):
    def test_saturday_of_week_18_is_not_the_end(self):      # B538
        full = {w: 2 for w in range(1, 18)}
        with season(full | {18: 1}, full | {18: 1}):
            self.assertTrue(B.season_live(2026))
            self.assertEqual(B.season_progress(2026, records(16))[::3], (18, 17))

    def test_it_ends_when_week_18_does(self):
        full = {w: 2 for w in range(1, 19)}
        with season(full, full):
            self.assertFalse(B.season_live(2026))
            self.assertEqual(B.season_progress(2026, records(17)), (None, {}, 1.0, None))

    def test_a_season_of_17_weeks(self):
        full = {w: 2 for w in range(1, 18)}
        with season(full, full, y=2020, weeks=17):
            self.assertFalse(B.season_live(2020))

    def test_no_schedule_file(self):
        with season({1: 2}, {w: 1 for w in range(1, 19)}):
            os.remove(os.path.join(B.RAW, 'schedules.csv'))
            self.assertFalse(B.season_live(2026))


class DefensiveLine(unittest.TestCase):
    """B536: Jalen Ramsey, week 12 of 2026: an interception, two passes defended, no tackle, and a blank line."""

    def line(self, **kw):
        r = dict(player_id='00-1', games=1, recent_team='ATL', def_tackles_solo=0, def_tackle_assists=0, def_sacks=0, def_qb_hits=0,
                 def_interceptions=0, def_pass_defended=0, def_fumbles_forced=0, def_tackles_for_loss=0)
        return B.build_player(dict(r, **kw), 'CB', {}, {}, {}, {}, {}, {}, None, None, None, None, None, {}, None, 17,
                              lambda y, dist: 0.7, 2026)[0]

    def test_an_interception_and_no_tackle(self):
        m = self.line(def_interceptions=1, def_pass_defended=2)
        self.assertEqual((m['int'], m['pd'], m['tkl']), (1, 2, 0))      # sacks are not on a corner's card

    def test_a_tackle_still_opens_it(self):
        self.assertEqual(self.line(def_tackles_solo=3)['tkl'], 3)

    def test_nothing_recorded_stays_blank(self):
        self.assertNotIn('int', self.line())


if __name__ == '__main__':
    unittest.main()
