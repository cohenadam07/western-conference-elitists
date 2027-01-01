"""A man no roster list has for 2011-12 or 2012-13, who played for the same team before and after, sat the season out: he stayed
(Jan 2027). The live seasons keep the roster list's word."""
import os
import sys
import unittest
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build as B  # noqa: E402


def man(eid, name, value, to, minutes=500, cls="So"):
    return dict(eid=eid, name=name, cls=cls, src="returning", prev=None, prev_season=None, min=minutes, role=0.5, value=value, rate=1.0, next={"to": to} if to else None)


def rows(a, b, c):
    """Gonzaga's Kelly Olynyk and Missouri's Laurence Bowers: on the floor in a and c, on no list in b."""
    return {"classes": {}, "seasons": {
        a: {"2250": [man("46207", "Kelly Olynyk", 39.9, "left"), man("1", "Stayed", 60.1, "stayed"), man("2", "Gone", 100.0, "left")], "142": [man("41074", "Laurence Bowers", 189.0, "left", cls="Jr")]},
        b: {"2250": [man("1", "Stayed", 50.0, "stayed")], "142": [man("3", "New", 10.0, "left")]},
        c: {"2250": [man("46207", "Kelly Olynyk", 200.0, None), man("2", "Gone", None, None, minutes=0)], "142": [man("41074", "Laurence Bowers", 150.0, None)]}}}


class SatOut(unittest.TestCase):
    def retention(self, s, R, team):
        v = {}
        B.roster_block(s, team, defaultdict(dict, R=R), v)
        return round(v["retention"][0], 1)

    def test_olynyk_and_bowers_stayed(self):
        R = rows("2010-11", "2011-12", "2012-13")
        self.assertEqual(self.retention("2011-12", R, "2250"), 50.0, "39.9 and 60.1 of 200; a man with no minutes after is still gone")
        self.assertEqual(self.retention("2011-12", R, "142"), 100.0)

    def test_another_team_is_not_the_same_team(self):
        R = rows("2010-11", "2011-12", "2012-13")
        R["seasons"]["2012-13"]["99"] = R["seasons"]["2012-13"].pop("142")
        self.assertEqual(self.retention("2011-12", R, "142"), 0.0)

    def test_live_seasons_do_not_move(self):
        for a, b, c in (("2009-10", "2010-11", "2011-12"), ("2012-13", "2013-14", "2014-15"), ("2018-19", "2019-20", "2020-21")):
            R = rows(a, b, c)
            self.assertEqual(self.retention(b, R, "142"), 0.0)
            self.assertEqual(self.retention(b, R, "2250"), 30.1, "60.1 of 200")

    def test_the_raw_table_says_so_only_for_an_added_season(self):
        k = B.MOVE_COLS.index("next")
        said = lambda a, b, c: {r[3]: r[k] for r in B.data_roster(a, {"R": rows(a, b, c)})["rows"]}  # noqa: E731
        self.assertEqual(said("2011-12", "2012-13", "2013-14")["Kelly Olynyk"], "stayed")
        self.assertEqual(said("2011-12", "2012-13", "2013-14")["Gone"], "left")
        self.assertEqual(said("2010-11", "2011-12", "2012-13")["Kelly Olynyk"], "left")


if __name__ == "__main__":
    unittest.main()
