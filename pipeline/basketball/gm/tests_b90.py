"""A decision during the season in progress is graded with the season so far, even on the data's last day (B90).

Until Dec 2026 snapshots.in_season() ended the season in progress at its last game so far, which is only where the data
stops. A decision dated on or after it, which is every decision graded the night it appears, counted as out of season
and was graded, and then frozen, with the season-start projection: the Dec 3 2026 PHX-NOP trade read +136.9 at the time
that way, against +71.5 with the season so far like every other in-season decision.

    python3 tests_b90.py        (needs out/games.json: the Mac's checkout or the cloud's state)
"""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import proj  # noqa: E402
import snapshots as S  # noqa: E402


def plus(d, n):
    return (dt.date.fromisoformat(d) + dt.timedelta(days=n)).isoformat()


class InSeason(unittest.TestCase):
    def setUp(self):
        self.live = max(S.SEASON_END)
        if self.live <= proj.LAST_COMPLETE:
            self.skipTest('no season in progress in the data')
        self.last = S.SEASON_END[self.live]          # the newest game in the data

    def test_the_last_day_of_the_data_is_still_in_season(self):
        self.assertEqual(S.in_season(self.last), self.live)

    def test_the_days_after_the_data_are_still_in_season(self):
        for n in (1, 2, 7):
            self.assertEqual(S.in_season(plus(self.last, n)), self.live, n)

    def test_the_season_in_progress_ends_with_its_regular_season(self):
        self.assertIsNone(S.in_season(f'{self.live}-05-01'))
        self.assertIsNone(S.in_season(plus(S.SEASON_START[self.live], -1)))

    def test_finished_seasons_are_unchanged(self):
        for y in (2001, 2012, 2020, 2021, proj.LAST_COMPLETE):
            end = S.SEASON_END[y]
            self.assertEqual(S.in_season(plus(end, -1)), y)
            self.assertNotEqual(S.in_season(end), y)

    def test_a_decision_at_the_edge_gets_the_in_season_model(self):
        # any player with a finished season and games this season: his value is projected with the season so far
        pid = next(p for p, seasons in S.BY.items() if isinstance(p, int) and proj.LAST_COMPLETE in seasons)
        snap = S.project(pid, plus(self.last, 1))
        self.assertEqual(snap.get('basis'), 'projection with the season so far', snap.get('model'))


if __name__ == '__main__':
    unittest.main(verbosity=1)
