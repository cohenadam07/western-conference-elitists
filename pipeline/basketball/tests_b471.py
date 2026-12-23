"""B471: men ESPN's plays log under another man's name (coaching/misnamed.py). Jason Williams, a Heat guard, was on the
2005-06 Spurs' roster for 4.6 minutes Melvin Sanders played.

    python3 pipeline/basketball/tests_b471.py
"""
import copy
import gzip
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_tables as T  # noqa: E402
import gamefile as GF  # noqa: E402
import misnamed as M  # noqa: E402
import process as P  # noqa: E402
import withwithout as WW  # noqa: E402


def espn(gid):
    return json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", "espn", f"{gid}.json.gz"), "rt"))


class Misnamed(unittest.TestCase):
    def on(self, g, team):
        """{ESPN id: minutes} of the men the coaching build has playing for the team."""
        return {e: round(p["sec"] / 60, 1) for e, p in GF.game(g)["players"].items() if p["team"] == team and not p["dnp"] and p["sec"] > 0}

    def test_jason_williams_is_not_on_the_2005_06_spurs(self):
        on = self.on(espn("251109030"), "SAS")
        self.assertNotIn("933", on)
        self.assertEqual(on["2492"], 4.6)                       # Melvin Sanders; the box has 4
        self.assertAlmostEqual(sum(on.values()), 240.0, delta=0.5)

    def test_rod_strickland_who_is_not_in_the_box_is_matt_barnes(self):
        g = espn("240119012")
        self.assertNotIn("818", {b["eid"] for b in g["players"]})
        x = GF.game(g)
        self.assertNotIn("818", x["players"])
        self.assertEqual(round(x["players"]["1765"]["sec"] / 60, 1), 19.7)      # the box has 20

    def test_terence_morris_is_moochie_norris(self):
        g = espn("221105010")
        self.assertEqual(M.pairs(g), {"1012": "608"})
        on = self.on(g, "HOU")
        self.assertNotIn("1012", on)
        self.assertEqual(on["608"], 28.9)                       # the box has 29
        s = T.parse_game(M.renamed(g))["stints"]
        got = {k: sum(x.box.get("608", {}).get(k, 0) for x in s) for k in ("pts", "fga", "oreb", "dreb")}
        self.assertEqual((got["pts"], got["fga"], got["oreb"] + got["dreb"]), (10, 9, 3))       # his box line

    def test_with_without_reads_the_game_the_same_way(self):
        rows, _ = WW.game_rows(espn("251109030"))
        men = {e for team, five in rows if team == "SAS" for e in five}
        self.assertIn("2492", men)
        self.assertNotIn("933", men)

    def test_two_men_who_both_played_stay_as_logged(self):
        g = espn("221127009")                                   # Morris has box minutes of his own here
        self.assertEqual(M.pairs(g), {})
        self.assertIs(M.renamed(g), g)

    def test_a_box_with_no_minutes_settles_nothing(self):
        g = espn("400278113")
        self.assertFalse(any(b.get("min") for b in g["players"] if b["team"] == "IND"))
        self.assertEqual(M.pairs(g), {})

    def test_minutes_and_line_that_do_not_agree_are_left(self):
        g = copy.deepcopy(espn("251109030"))
        next(b for b in g["players"] if b["eid"] == "2492")["min"] = 20.0       # made up: the plays give 4.6
        self.assertEqual(M.pairs(g), {})

    def test_two_silent_men_who_both_fit_are_left(self):
        g = copy.deepcopy(espn("251109030"))
        next(b for b in g["players"] if b["eid"] == "242")["min"] = 4.0         # made up: Michael Finley, another 4 minutes
        self.assertEqual(M.pairs(g), {})

    def test_a_season_file_from_before_the_rule_is_read_again(self):
        src = open(os.path.join(HERE, "coaching", "process.py")).read()
        self.assertIn('"misnamed.py"', src.split("def parser_version")[1].split("\ndef ")[0])
        self.assertEqual(len(P.parser_version()), 12)


if __name__ == "__main__":
    unittest.main(verbosity=1)
