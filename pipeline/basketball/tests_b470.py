"""B470: the talent line behind NBA Coaching's wins above talent was fitted on the margin of every game over the
possessions of the games whose play-by-play covers them, so Golden State 2015-16 (47 covered games of 82) went in at
+18.25 with a net rating of +8.75.

    python3 pipeline/basketball/tests_b470.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import build as B  # noqa: E402
import cts as CT  # noqa: E402


def warriors():
    d = json.load(open(os.path.join(HERE, "coaching", "fixtures", "b470_gsw_2015-16.json")))
    cts = {("GSW", c): dict(results=CT.results([r for r in d["rows"] if r["coach"] == c]), expect=dict(talent=t)) for c, t in d["talent"].items()}
    return {"2015-16": dict(cts=cts, rows=d["rows"])}


class TalentLine(unittest.TestCase):
    def test_golden_state_2015_16_goes_in_at_its_own_net(self):
        b = warriors()
        rows = b["2015-16"]["rows"]
        self.assertEqual((len(rows), sum(1 for r in rows if r["poss"])), (82, 47))
        (season, team, talent, net, wins, games), = B.talent_points(b)
        self.assertEqual((season, team, talent, wins, games), ("2015-16", "GSW", 8.84, 73, 82))
        self.assertAlmostEqual(net, 8.75, places=2)             # +18.25 until Dec 2026
        self.assertEqual(B.net_mismatches(B.talent_points(b), b), [])

    def test_two_coaches_weigh_by_their_possessions(self):
        b = warriors()
        s = b["2015-16"]
        for i, r in enumerate(s["rows"]):       # the same games, as if a second man had coached the last 39 (made up)
            r["coach"] = "one" if i < 43 else "two"
        s["cts"] = {("GSW", c): dict(results=CT.results([r for r in s["rows"] if r["coach"] == c]), expect=dict(talent=8.84)) for c in ("one", "two")}
        self.assertAlmostEqual(B.talent_points(b)[0][3], 8.75, places=1)
        self.assertEqual(B.net_mismatches(B.talent_points(b), b), [])

    def test_the_guard_names_a_net_the_team_did_not_have(self):
        b = warriors()
        R = b["2015-16"]["cts"][("GSW", "kerrst01c")]["results"]
        old = 100.0 * (R["pts"] - R["opp_pts"]) / R["poss_avg"]      # the sum the line was fitted on
        self.assertAlmostEqual(old, 18.25, places=2)
        got = B.net_mismatches([("2015-16", "GSW", 8.84, old, 73, 82)], b)
        self.assertEqual(got, ["GSW 2015-16 +18.25, its games +8.75"])

    def test_the_guard_stops_the_build(self):
        real = B.talent_points
        B.talent_points = lambda b: [("2015-16", "GSW", 8.84, 18.25, 73, 82)]
        try:
            with self.assertRaisesRegex(SystemExit, r"GSW 2015-16 \+18.25, its games \+8.75"):
                B.pass_two(warriors(), {"coaches": {}}, {}, "/nonexistent", "/nonexistent", ["2015-16"])
        finally:
            B.talent_points = real


if __name__ == "__main__":
    unittest.main(verbosity=1)
