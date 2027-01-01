"""The NCAA's classes (ncaa_class.py): python3 test_ncaa_class.py"""
import gzip
import json
import os
import unittest

import ncaa_class as L
from config import SEASONS

UP = {"Fr": 1, "So": 2, "Jr": 3, "Sr": 4}


def shown(season):
    with gzip.open(os.path.join(L.CBB, "s", season + ".json.gz"), "rt") as fh:
        d = json.load(fh)
    c = {k: i for i, k in enumerate(d["cols"])}
    return {str(p[c["id"]]): (p[c["name"]], p[c["cls"]], p[c["min"]] if "min" in c else None) for p in d["players"]}


class NcaaClass(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.S = {s: shown(s) for s in SEASONS}

    def test_known_men(self):
        """By hand, from their schools' rosters. The last two sat out a year, and our old count had them a year too high."""
        for s, name, want in (("2009-10", "John Wall", "Fr"), ("2009-10", "DeMarcus Cousins", "Fr"), ("2010-11", "Kyrie Irving", "Fr"), ("2010-11", "Kemba Walker", "Jr"),
                              ("2013-14", "Julius Randle", "Fr"), ("2012-13", "Ryan Harrow", "So"), ("2017-18", "De'Andre Hunter", "Fr")):
            self.assertIn(want, [c for n, c, _ in self.S[s].values() if n == name], f"{name} {s}")

    def test_the_site_shows_the_ncaas_class(self):
        for s in SEASONS:
            now = L.now(s)
            off = [v[0] for e, v in self.S[s].items() if e in now and v[1] != now[e]]
            self.assertEqual(off, [], s)
            self.assertGreater(len([e for e in self.S[s] if e in now]) / len(self.S[s]), .85, f"{s}: too few men found on the NCAA's rosters")

    def test_nobody_goes_back_a_class_or_skips_one(self):
        """Save two men (Jack Foley, 2013-14) whose two classes are also what ESPN says: then there is nothing better to put in."""
        changed = lambda s, e: e in L.seed()[s]["was"]                              # noqa: E731
        both = 0
        for a, b in zip(SEASONS, SEASONS[1:]):
            x, y = L.now(a), L.now(b)
            bad = [e for e in x.keys() & y.keys() if x[e] in UP and y[e] in UP and not 0 <= UP[y[e]] - UP[x[e]] <= 1]
            self.assertEqual([e for e in bad if changed(a, e) or changed(b, e)], [], f"{a} to {b}")
            both += len(bad)
        self.assertLessEqual(both, 2)

    def test_one_freshman_year(self):
        """2021-22's second-time freshmen (2020-21 did not count against anybody) are sophomores, and PJ Haggerty, six games in his first year, is a freshman."""
        for s, name, want in (("2020-21", "Kenneth Lofton Jr.", "Fr"), ("2021-22", "Kenneth Lofton Jr.", "So"), ("2021-22", "Norchad Omier", "So"), ("2023-24", "PJ Haggerty", "Fr")):
            self.assertEqual([c for n, c, _ in self.S[s].values() if n == name], [want], f"{name} {s}")
        full = set()
        for s in SEASONS:
            fresh = {e for e, v in self.S[s].items() if v[1] == "Fr"}
            self.assertEqual(sorted(fresh & full), [], s)
            if s != SEASONS[-1]:
                full |= {e for (e, _), x in L.shares(s).items() if x > L.FULL and e in fresh}

    def test_the_rules_on_made_up_men(self):
        fr = {"a": {2020: ["Fr", "Fr"], 2021: ["Fr", "So"], 2022: ["So", "Jr"]}, "b": {2020: ["Fr", "Fr"], 2021: ["Fr", "So"]}}
        self.assertEqual(L.once(fr, {("a", 2020): .31, ("b", 2020): .30}), [("a", 2021)])
        self.assertEqual((fr["a"][2021][0], fr["b"][2021][0]), ("So", "Fr"))
        back = {"c": {2016: [None, "Jr"], 2017: ["Fr", "Sr"]}, "d": {2012: ["Jr", "Jr"], 2013: [None, "Sr"], 2014: ["Jr", "Gr"]}}
        L.settle(back)
        self.assertEqual([back["c"][2017][0], back["d"][2013][0], back["d"][2014][0]], [None, "Jr", "Jr"])

    def test_what_was_fitted_on_the_old_count_still_reads_it(self):
        s = "2012-13"
        was = L.seed()[s]["was"]
        e = next(e for e, v in self.S[s].items() if v[0] == "Ryan Harrow")
        self.assertEqual((was[e], L.counted(s, e, "So"), L.counted(s, int(e), "So")), ("Jr", "Jr", "Jr"))
        same = next(e for e in L.now(s) if e not in was)
        self.assertEqual(L.counted(s, same, "Fr"), "Fr")


if __name__ == "__main__":
    unittest.main()
