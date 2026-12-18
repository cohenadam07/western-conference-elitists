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

    def test_the_season_in_progress_lasts_until_the_refit(self):
        """Its playoffs and draft are still its own: until the July refit, origin() is the season before, so out of
        season would project the season just played from its start (review of #142)."""
        for d in (f'{self.live}-04-30', f'{self.live}-05-01', f'{self.live}-06-25'):
            self.assertEqual(S.in_season(d), self.live, d)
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


class ShareOfTheSeason(unittest.TestCase):
    """How much of the season in progress has been played, and so how much is left to project. Until Dec 2026 both
    measured against the dates in the data, which for a season still being played is only the dates so far."""
    def setUp(self):
        self.live = max(S.SEASON_END)
        if self.live <= proj.LAST_COMPLETE:
            self.skipTest('no season in progress in the data')
        last = f'{proj.LAST_COMPLETE - 1}-{str(proj.LAST_COMPLETE)[2:]}'
        self.n_last = len({d for v in S.G[last].values() for d in v})            # games.json, not the code under test

    def test_a_season_in_progress_is_measured_against_a_whole_season(self):
        import instream
        self.assertEqual(instream.full_dates(33, self.live, 164), 164)
        self.assertEqual(instream.full_dates(170, self.live, 164), 170)            # never fewer than it has
        for y in (2001, 2012, 2021, proj.LAST_COMPLETE):
            self.assertEqual(instream.full_dates(100, y, 164), 100, y)          # a finished season: its own dates

    def test_the_day_after_the_data_is_not_the_end_of_the_season(self):
        n = len(S.GAME_DATES[self.live])
        e = S.elapsed(self.live, plus(S.SEASON_END[self.live], 1))
        self.assertAlmostEqual(e, n / max(n, self.n_last))
        if n < self.n_last:                          # (by mid-April the season in progress has as many dates as the last)
            self.assertLess(e, 1.0)
        self.assertEqual(S.elapsed(self.live, S.SEASON_START[self.live]), 0.0)

    def test_finished_seasons_end_at_one(self):
        for y in (2001, 2012, 2021, proj.LAST_COMPLETE):
            self.assertEqual(S.elapsed(y, plus(S.SEASON_END[y], 1)), 1.0, y)

    def test_the_model_input_after_the_player_games_is_not_the_whole_season(self):
        import instream
        PGD = instream.shared()
        if self.live not in PGD:
            self.skipTest('no player-game table for the season in progress')
        by, dates = PGD[self.live]
        pid = next(iter(by))
        share = instream.std(PGD, pid, self.live, plus(dates[-1], 1))[0]
        self.assertAlmostEqual(share, len(dates) / max(len(dates), len(PGD[proj.LAST_COMPLETE][1])))
        if len(dates) < len(PGD[proj.LAST_COMPLETE][1]):
            self.assertLess(share, 1.0)


if __name__ == '__main__':
    unittest.main(verbosity=1)
