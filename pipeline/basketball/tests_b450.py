"""B450: game days that had matched NBA.com's season totals went out of the tracking table.

Dec 22 2026, 5:13 ET: every season total through Dec 20 matched the saved days. 11:04 ET: Dec 15 to 21 were
fetched again and NBA.com's day tables came back with different hustle numbers for Dec 15, 18 and 20 (Clingan
CONTESTED_SHOTS 328 for the season, his days 326), while its season totals still agreed with the 5:13 rows. The
table was cut back to Dec 14. nightly now keeps the rows of every recent day that passes, and when the new rows
of a day don't add up, tries the ones that passed. The season totals must match exactly either way.

    python3 pipeline/basketball/tests_b450.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import tests_b150 as T  # noqa: E402
import tracking_games as TG  # noqa: E402

DAYS, WEEK, SEASON, line = T.DAYS, T.WEEK, T.SEASON, T.line


class NBA(T.NBA):
    """NBA.com whose day tables can answer with other numbers than its season totals count."""

    def __init__(self, played, lag=()):
        super().__init__(played, lag)
        self.day_off = {}

    def ask(self, mod, cls, params):
        if not params.get("date_from_nullable"):
            return super().ask(mod, cls, params)
        keep = self.truth
        self.truth = {k: {c: v + (self.day_off.get(k) or {}).get(c, 0) for c, v in rec.items()} for k, rec in keep.items()}
        try:
            return super().ask(mod, cls, params)
        finally:
            self.truth = keep


class Kept(T.Base):
    def night(self, nba):
        """One run: the week fetched again, then nightly's check and bundle."""
        TG.ask = nba.ask
        for d in WEEK:
            TG.fetch_day(self.root, SEASON, d)
        nba.asked.clear()
        return self.run_nightly(nba)

    def first_night(self, **kw):
        nba = NBA(self.played, **kw)
        self.save(nba)
        self.run_nightly(nba)
        return nba

    def value(self, doc, day, pid, col):
        i = doc["columns"].index(col)
        return next(r[i] for r in doc["rows"] if r[0] == day and r[1] == pid)

    def test_an_older_copy_of_days_that_passed(self):
        nba = self.first_night()
        for d in (DAYS[3], DAYS[5]):
            nba.day_off[(d, 1, "hustle")] = {"CONTESTED_SHOTS": -2}
        rc, doc, log = self.night(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["held"]), (0, True, DAYS[-1], []))
        self.assertEqual(doc["check"]["kept"], {DAYS[3]: ["hustle"], DAYS[5]: ["hustle"]})
        self.assertEqual(self.value(doc, DAYS[3], 1, "contests"), line(1, DAYS[3], "hustle")["CONTESTED_SHOTS"])
        self.assertIn("the rows that passed before do", log)

    def test_a_real_correction_still_wins(self):
        nba = self.first_night()
        nba.bump(DAYS[4], 1, "drives", "DRIVES", 1)              # day table and season totals both move
        nba.day_off[(DAYS[3], 1, "hustle")] = {"DEFLECTIONS": 1}  # an older copy of another day
        rc, doc, _ = self.night(nba)
        self.assertEqual((rc, doc["through"], doc["check"]["kept"]), (0, DAYS[-1], {DAYS[3]: ["hustle"]}))
        self.assertEqual(self.value(doc, DAYS[4], 1, "drives"), line(1, DAYS[4], "drives")["DRIVES"] + 1)

    def test_neither_copy_matches(self):
        # the season totals moved and the day table says something else again: held back, as before
        nba = self.first_night()
        nba.bump(DAYS[4], 1, "hustle", "DEFLECTIONS", 1, season_only=True)
        nba.day_off[(DAYS[4], 1, "hustle")] = {"DEFLECTIONS": -1}
        rc, doc, _ = self.night(nba)
        self.assertEqual((rc, doc["check"]["ok"], doc["through"], doc["check"]["held"]), (0, True, DAYS[3], DAYS[4:]))
        self.assertNotIn("kept", doc["check"])
        self.assertEqual(TG.day_rows(self.root, SEASON, DAYS[4])[1]["hustle"]["DEFLECTIONS"],
                         line(1, DAYS[4], "hustle")["DEFLECTIONS"] - 1, "the new rows stay for the next run")

    def test_a_newest_day_that_never_passed_is_still_held(self):
        nba = self.first_night(lag=[DAYS[-1]])
        nba.day_off[(DAYS[3], 1, "hustle")] = {"DEFLECTIONS": 1}
        rc, doc, _ = self.night(nba)
        self.assertEqual((rc, doc["through"], doc["check"]["held"]), (0, DAYS[-2], [DAYS[-1]]))
        self.assertFalse(os.path.exists(os.path.join(self.root, SEASON, DAYS[-1], TG.PASSED)))

    def test_no_extra_checks_when_nothing_that_passed_is_held(self):
        nba = self.first_night(lag=[DAYS[-1]])
        self.night(nba)
        self.assertEqual(nba.cuts(), [DAYS[-1], T.SETTLED, DAYS[-2]])

    def test_the_next_night_starts_from_the_rows_that_stood(self):
        nba = self.first_night()
        nba.day_off[(DAYS[3], 1, "hustle")] = {"DEFLECTIONS": 1}
        self.night(nba)
        rc, doc, _ = self.night(nba)
        self.assertEqual((rc, doc["through"]), (0, DAYS[-1]))


if __name__ == "__main__":
    unittest.main(verbosity=1)
