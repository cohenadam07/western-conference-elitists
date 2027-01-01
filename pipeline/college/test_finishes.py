"""What the nightly build calls a tournament game while a season is on (finishes.live_rounds). Every finished season is held
against its bracket by finishes.py --check; these are the cases that one cannot see.   python3 test_finishes.py"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import finishes as F  # noqa: E402

CONF = {"1": "7", "2": "7", "3": "8", "4": 7}
NCAA = "NCAA Men's Basketball Championship - East Region - "


def one(date, home, away, stype, note):
    return F.live_rounds("2026-27", [("9", date, home, away, stype, note)], CONF).get("9")


class Live(unittest.TestCase):
    def test_names(self):
        for date, away, stype, note, want in [
                ("2027-03-14", "2", 2, "Big Ten Tournament - Final", ["7", 1]), ("2027-03-10", "2", 2, "Big Ten Tournament - 1st Round", ["7", 11]),
                ("2027-03-16", "3", 3, NCAA + "First Four", ["NCAA", 7]), ("2027-03-18", "3", 3, NCAA + "1st Round", ["NCAA", 6]),
                ("2027-03-25", "3", 3, NCAA + "Sweet 16", ["NCAA", 4]), ("2027-04-05", "3", 3, "NCAA Men's Basketball Championship - National Championship", ["NCAA", 1]),
                ("2027-03-30", "3", 3, "NIT - Semifinal", ["NIT", 2]), ("2027-03-24", "3", 3, "CIT", ["CIT", None])]:
            self.assertEqual(one(date, "1", away, stype, note), want, note)

    def test_left_alone(self):
        self.assertIsNone(one("2026-11-25", "1", "2", 2, "Maui Invitational - Semifinal"), "a November event between two of one league")
        self.assertIsNone(one("2027-03-12", "1", "3", 2, "Something - Final"), "two leagues")
        self.assertIsNone(one("2027-03-02", "1", "2", 2, ""), "a league game")
        self.assertIsNone(one("2027-03-02", "1", "2", 2, float("nan")), "a blank note in the games table")
        self.assertIsNone(one("2027-03-20", "1", "3", 3, "A new event nobody knows"), "the page says Postseason")


if __name__ == "__main__":
    unittest.main()
