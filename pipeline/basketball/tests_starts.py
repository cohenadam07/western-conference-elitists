"""The starts behind WCE Lab's Role filter (starts_check.py, cloud_refresh.starts_gate).

    python3 -W ignore pipeline/basketball/tests_starts.py
"""
import copy
import json
import os
import re
import tempfile
import unittest

import sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import starts_check as SC  # noqa: E402

PUBLIC = os.path.join(HERE, "..", "..", "public")
rd = lambda *p: json.load(open(os.path.join(PUBLIC, *p)))  # noqa: E731


def league(nights, on_file=None):
    """Two teams of six: men 1 to 5 of each start every night, the sixth never does."""
    on_file = nights if on_file is None else on_file
    men = [f"{t}{n}" for t in "ab" for n in range(1, 7)]
    players = [{"id": m, "name": m, "m": {"avail": {"season": {"v": 100, "n": nights}}}} for m in men]
    ext = {"keys": ["startp"], "players": {m: {"season": [[0.0 if m[1] == "6" else 100.0, on_file]]} for m in men}}
    return ext, players


class Check(unittest.TestCase):
    def test_ten_starts_a_game_pass(self):
        self.assertEqual(SC.check(*league(20), 20), (None, None))

    def test_last_night_not_in_yet_passes(self):
        self.assertEqual(SC.check(*league(20, 19), 20), (None, None))

    def test_a_source_that_stopped_is_a_warning(self):
        bad, late = SC.check(*league(80, 80 - SC.LATE_GAMES - 1), 80)
        self.assertIsNone(bad)
        self.assertIn("31 games behind", late)

    def test_starts_counted_twice_or_lost_are_an_alarm(self):
        ext, players = league(20)
        self.assertIn("200 starts on file for 19 games", SC.check(ext, players, 19)[0])
        lost = copy.deepcopy(ext)
        lost["players"]["a1"]["season"][0][0] = 0.0       # a starter whose starts were not counted: the Lab would call him a bench man
        self.assertIn("180 starts on file for 20 games", SC.check(lost, players, 20)[0])

    def test_a_man_with_no_starts_on_file_is_allowed_for(self):
        ext, players = league(20)
        ext["players"]["a1"]["season"][0] = None
        self.assertEqual(SC.check(ext, players, 20), (None, None))

    def test_no_starts_at_all(self):
        self.assertIn("not in the season file", SC.check({"keys": [], "players": {}}, [], 20)[0])


class Published(unittest.TestCase):
    def test_the_season_on_the_site(self):
        cur, teams = rd("savant-current.json"), rd("savant-teams-current.json")
        for s, d in cur["data"].items():
            games = sum(t["gp"] for t in teams["data"][s]["teams"]) / 2
            self.assertIsNone(SC.check(rd("savant-ext", "s", f"{s}.json"), d["players"], games)[0])

    def test_the_site_and_the_refresh_wait_as_long(self):
        src = open(os.path.join(HERE, "..", "..", "scripts", "lib", "lab-roles.mjs")).read()
        self.assertEqual(int(re.search(r"NBA_LATE_GAMES = (\d+)", src).group(1)), SC.LATE_GAMES)


class Gate(unittest.TestCase):
    def run_gate(self, ext, players, games):
        import cloud_refresh as CR
        import ball_screens as BS
        said, warned = [], []
        keep, BS.warn = BS.warn, warned.append
        try:
            with tempfile.TemporaryDirectory() as d:
                os.makedirs(os.path.join(d, "savant-ext", "s"))
                json.dump(ext, open(os.path.join(d, "savant-ext", "s", "2026-27.json"), "w"))
                t = os.path.join(d, "teams.json")
                json.dump({"data": {"2026-27": {"teams": [{"abbr": "A", "gp": games}, {"abbr": "B", "gp": games}]}}}, open(t, "w"))
                CR.starts_gate(said.append, "2026-27", players, d, t)
        finally:
            BS.warn = keep
        return said, warned

    def test_the_gate_reads_the_run_s_own_files(self):
        self.assertEqual(self.run_gate(*league(20), 20), ([], []))
        self.assertEqual(len(self.run_gate(*league(20), 19)[0]), 1)
        said, warned = self.run_gate(*league(80, 40), 80)
        self.assertEqual((said, len(warned)), ([], 1))

    def test_a_check_that_breaks_is_an_alarm(self):
        self.assertIn("the check failed", self.run_gate({"keys": ["startp"]}, [{"id": 1}], 20)[0][0])

    def test_the_refresh_calls_it(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        main = src[src.index("def main("):]
        self.assertIn("starts_gate(alarm, season,", main)


if __name__ == "__main__":
    unittest.main()
