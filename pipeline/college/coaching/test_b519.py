"""B519, B520, B522: shot zones start in 2022-23, starters' minutes need five starters, an interim tag is its own man's."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as CF  # noqa: E402
import cts as CT  # noqa: E402
import wiki_seasons as WS  # noqa: E402

ZONES = ("rim", "mid", "c3", "o_rim", "o_mid")


class Zones(unittest.TestCase):
    # ESPN placed few shots before 2022-23: D1's median corner share reads 0.8% in 2021-22 and 20.6% a year later
    def test_zone_shares_start_when_college_savants_zones_do(self):
        for k in ZONES:
            self.assertFalse(CT.tracked(k, "2021-22"), k)
            self.assertTrue(CT.tracked(k, "2022-23"), k)

    def test_box_score_shares_keep_their_seasons(self):
        for k in ("fg3r", "o_fg3r", "ftr", "starters_min"):
            self.assertTrue(CT.tracked(k, "2013-14"), k)

    def test_every_stat_names_a_first_season(self):
        for k, x in CF.BY_KEY.items():
            self.assertRegex(x["first"], r"^\d{4}-\d\d$", k)


class Starters(unittest.TestCase):
    # made-up box rows: [id, team, points, minutes, starter]
    def box(self, flagged):
        return [[i, "A", 0, m, i < flagged] for i, m in enumerate([40, 38, 35, 30, 27, 20, 10])]

    def test_five_flagged(self):
        self.assertEqual(CT.starters_minutes(self.box(5)), 170)

    def test_one_flagged_is_not_a_game_of_starters(self):
        for n in (0, 1, 4, 6):
            self.assertIsNone(CT.starters_minutes(self.box(n)))


class Interim(unittest.TestCase):
    # the infobox fields as Wikipedia has them
    def test_villanova_2024_25(self):
        name, link, interim = WS.person("[[Kyle Neptune]] (fired), [[Mike Nardi]] (interim)")
        self.assertEqual((link, interim), ("Kyle Neptune", False))

    def test_evansville_2019_20(self):
        v = "[[Walter McCarty]] (placed on admin. leave on Dec. 27, fired on Jan. 21)\n[[Bennie Seltzer]] (interim, from Dec. 27 to Jan. 21)"
        self.assertFalse(WS.person(v)[2])

    def test_his_own_tag_stays(self):
        for v in ("[[Mike Pegues]] (interim)", "[[Mike Pegues]]<br>(interim)", "[[Mike Pegues]]<br/>interim head coach", "Rob Burke (interim)"):
            self.assertTrue(WS.person(v)[2], v)


if __name__ == "__main__":
    unittest.main()
