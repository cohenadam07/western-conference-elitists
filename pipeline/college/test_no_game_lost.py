"""test_no_game_lost.py: a refresh that has lost games must fetch them again, and must not publish (Dec 29 2026).

    python3 -W ignore pipeline/college/test_no_game_lost.py

Made-up games through the real sweep() and keep_games(); no network.
"""
import contextlib
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cloud_cbb as CB  # noqa: E402
import espn_cbb as E  # noqa: E402

TODAY = dt.date(2026, 12, 29)


class EmptyDays(unittest.TestCase):
    def asked(self, seen):
        """The days sweep() asks ESPN for, from a stored season."""
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "2026-27"))
        json.dump(seen, open(os.path.join(d, "2026-27", "days.json"), "w"))
        out = []

        def board(day):
            out.append(day.isoformat())
            return {"events": []}
        with mock.patch.object(E, "ROOT", d), mock.patch.object(E, "scoreboard", board), mock.patch.object(E, "conferences", lambda *a, **k: {}), \
                mock.patch.object(E, "add_missed", lambda *a, **k: 0), mock.patch.object(E, "repair", lambda *a, **k: 0):
            E.sweep("2026-27", through=TODAY, log=lambda m: None)
        return set(out)

    def test_an_empty_day_is_asked_again(self):
        a, b = E.season_days("2026-27")
        seen = {(a + dt.timedelta(n)).isoformat(): [{"id": str(n), "status": E.FINAL}] for n in range((TODAY - a).days + 1)}
        seen["2026-12-01"] = []
        asked = self.asked(seen)
        self.assertIn("2026-12-01", asked)
        self.assertNotIn("2026-12-03", asked)            # a settled day is left alone
        self.assertIn("2026-12-28", asked)               # and a new one is asked as before


class Published(unittest.TestCase):
    def keep(self, published, held, season=None):
        b = {"season": season or CB.SEASON, "games": published}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            CB.keep_games(b, [{"id": g} for g in held])
        return out.getvalue()

    def test_a_copy_missing_three_days_is_stopped(self):
        ids = [str(i) for i in range(2806)]
        with self.assertRaises(SystemExit) as e:
            self.keep(ids, ids[151:])
        self.assertIn("lacks 151 games", str(e.exception))

    def test_one_game_with_a_new_id_only_warns(self):
        self.assertIn("1 published game", self.keep(["1", "2", "3"], ["2", "3", "4"]))

    def test_new_games_and_a_new_season_pass(self):
        self.assertEqual(self.keep(["1"], ["1", "2"]), "")
        self.assertEqual(self.keep([str(i) for i in range(50)], [], season="1999-00"), "")

    def test_the_refresh_asks_before_it_builds(self):
        t = open(os.path.join(HERE, "cloud_cbb.py")).read()
        body = t[t.index("def refresh(site)"):]
        self.assertLess(body.index("keep_games("), body.index('run("season.py"'))


if __name__ == "__main__":
    unittest.main()
