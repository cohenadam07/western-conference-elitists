"""Checks for the Dec 8 2026 bug squash, CBB side: wave 1 (B53) and wave 5 (B49). Offline.

    python3 -W ignore pipeline/college/test_bug_squash.py
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


class B53(unittest.TestCase):
    def test_age_carried_across_a_season_away(self):
        import identity as I
        keep = I.OUT
        with tempfile.TemporaryDirectory() as d:
            try:
                I.OUT = d
                json.dump({"5106208": {"age": 21.3}}, open(os.path.join(d, "2024-25.json"), "w"))   # Lesburt, at Brown
                json.dump({"5243155": {"age": 20.3}}, open(os.path.join(d, "2025-26.json"), "w"))
                got = I.last_ages("2026-27")
            finally:
                I.OUT = keep
        self.assertEqual(got["5106208"], 22.3)        # a year older than 2024-25, as of 2025-26: 23.3 this season
        self.assertEqual(got["5243155"], 20.3)

    def test_a_pull_with_no_birthdates_keeps_the_last_copy(self):
        import torvik as T
        keep = (T.DIR, T.parse, T.urllib.request.urlopen, T.GAP)

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"x"
        lines = []
        with tempfile.TemporaryDirectory() as d:
            try:
                T.DIR, T.GAP = d, 0
                T.urllib.request.urlopen = lambda *a, **k: Resp()
                good = [["A Player", "Illinois", "2006-03-01"]]
                json.dump(good, open(T.path("2026-27"), "w"))
                os.utime(T.path("2026-27"), (0, 0))                               # due
                T.parse = lambda text: ([["A Player", "Illinois", None]] * 50, 0)   # the Nov 16 file: no birthdates
                T.fetch(["2026-27"], log=lines.append)
                self.assertEqual(json.load(open(T.path("2026-27"))), good)
                self.assertTrue(any("pull failed" in x for x in lines), lines)   # the Mac job's red light
                self.assertFalse(T.due("2026-27"))                               # and it waits its week
            finally:
                T.DIR, T.parse, T.urllib.request.urlopen, T.GAP = keep

    def test_a_refused_ages_push_says_which_case_it_is(self):
        # decided Dec 8 2026: still red (the Control Room has no warning state), but the line says whether it
        # waits on T-Rank or would have pushed too few ages over the published ones
        import cloud_cbb as CB
        keep = CB.CC.HOME
        with tempfile.TemporaryDirectory() as d:
            try:
                CB.CC.HOME = d
                os.makedirs(os.path.join(d, "torvik"))
                json.dump([["A Player", "Illinois", None]] * 3, open(os.path.join(d, "torvik", "2026-27.json"), "w"))
                waiting = CB.ages_failure("2026-27", 0, 5124)
                json.dump([["A Player", "Illinois", "2006-03-01"]], open(os.path.join(d, "torvik", "2026-27.json"), "w"))
                short = CB.ages_failure("2026-27", 900, 5124)
            finally:
                CB.CC.HOME = keep
        self.assertIn("ages push failed: waiting on T-Rank birthdates", waiting)
        self.assertIn("5,124 of 5,124 players without an age", waiting)
        self.assertIn("900 ages of 5,124 players, under half", short)
        self.assertNotIn("waiting", short)
        for line in (waiting, short):          # mac_pull.sh's trap reads "(pull|pack|push|verify) failed" as red
            self.assertRegex(line, r"push failed")



class B49(unittest.TestCase):
    def test_career_percentiles_print_as_the_cards_do(self):
        """The career file's percentiles hold to the page's 1..99 (public/savant-cbb.js pct). Lendeborg's
        2025-26 value, rapm and bi printed "100th" in cbb_player_career while his card read 99th."""
        import pctile as B                                         # build.py's pct, without its scipy
        self.assertEqual(B.pct([1, 2, 3, 4], 9), 99)              # above the whole pool: 100 before
        self.assertEqual(B.pct([1, 2, 3, 4], 0), 1)               # below it: 0 before
        self.assertEqual(B.pct([1, 2, 3, 4], 9, lower=True), 1)   # lower is better, worst of all
        self.assertEqual(B.pct([1, 2, 3, 4], 0, lower=True), 99)
        self.assertEqual(B.pct([1, 2, 3, 4], 3), 63)              # 62.5 rounds up, as Math.round does on the card (62 before)
        self.assertEqual(B.pct([1, 2, 3, 4, 5, 6, 7, 8], 3), 31)   # 31.25: the middle is untouched
        self.assertIsNone(B.pct([1, 2], None))

if __name__ == "__main__":
    unittest.main(verbosity=2)
