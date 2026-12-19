"""B145: a man seated in the other team's five.

ESPN's 2012-13 play-by-play has plays typed as substitutions whose men are the other team's: on
opening night (DAL at LAL, Oct 30 2012, 7:38 of the 2nd) a Rodrigue Beaubois three is a "substitution"
tagged DAL with Metta World Peace and Antawn Jamison as its athletes. espn_tables.parse_game applied it
to Dallas, and World Peace sat in Dallas's five for five stints while Jamison stayed on for the Lakers.
A substitution is now made by the team the box score lists both of its men for, whatever its tag (or
none), and one naming a man from each side changes no one. refresh_live.sides_check is the
nightly check. The two fixtures are those games as NBA Savant's ESPN cache has them.

    python3 pipeline/basketball/tests_b145.py
"""
import gzip
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import gamefile as GF  # noqa: E402
import refresh_live as R  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def seats_of(g, x, eid):
    """The sides of the stints (with time on them) that seat ESPN id `eid`."""
    out = []
    for s in x["stints"]:
        if s[1] - s[2] <= 0:
            continue
        for five, side in ((s[3], g["home"]), (s[4], g["away"])):
            if eid in [str(p) for p in five]:
                out.append(side)
    return out


def wrong_seats(g, x):
    team_of = {p["eid"]: p["team"] for p in g["players"]}
    return [(str(p), side) for s in x["stints"] if s[1] - s[2] > 0
            for five, side in ((s[3], g["home"]), (s[4], g["away"])) for p in five
            if team_of.get(str(p)) not in (None, side)]


class Parse(unittest.TestCase):
    def test_world_peace_sits_only_in_the_lakers_five(self):
        g = fixture("400277723")
        x = GF.game(g)
        mwp = next(p["eid"] for p in g["players"] if p["name"] == "Metta World Peace")
        self.assertEqual(set(seats_of(g, x, mwp)), {"LAL"})
        self.assertEqual(wrong_seats(g, x), [])

    def test_haddadi_sits_only_in_phoenixs_five(self):
        g = fixture("400278793")                       # SAC at PHX, Mar 28 2013
        x = GF.game(g)
        self.assertEqual(set(seats_of(g, x, "3478")), {"PHX"})
        self.assertEqual(wrong_seats(g, x), [])

    def test_five_a_side_and_the_points_as_before(self):
        # the bad play still loses Beaubois's three (stints_ok stays false, B48); nothing else moves
        g = fixture("400277723")
        x = GF.game(g)
        self.assertTrue(all(len(s[3]) == 5 and len(s[4]) == 5 for s in x["stints"] if s[1] - s[2] > 0))
        self.assertEqual({t: v["stint_pts"] for t, v in x["team"].items()}, {"LAL": 91.0, "DAL": 96.0})
        self.assertFalse(x["stints_ok"])

    def test_the_substitution_goes_to_the_team_its_men_are_on(self):
        # minutes in the stints against ESPN's box score: the lost change kept Jamison on for the Lakers
        # (21.5 of 15) and Morris on for Phoenix (28.9 of 25)
        for gid, want in (("400277723", {"Metta World Peace": 36.0, "Antawn Jamison": 15.0}),
                          ("400278793", {"Hamed Ehaddadi": 13.0, "Markieff Morris": 25.0})):
            g = fixture(gid)
            x = GF.game(g)
            for p in g["players"]:
                if p["name"] in want:
                    sec = sum(s[1] - s[2] for s in x["stints"] if s[1] - s[2] > 0 and p["eid"] in [str(a) for a in s[3] + s[4]])
                    self.assertAlmostEqual(sec / 60, want[p["name"]], delta=0.5, msg=(gid, p["name"]))

    def test_a_substitution_naming_a_man_from_each_side_changes_no_one(self):
        # BOS v IND, Apr 27 2003, 8:53 of the 4th, tagged BOS: "Al Harrington enters the game for Eric Williams"
        g = fixture("230427002")
        x = GF.game(g)
        self.assertEqual(wrong_seats(g, x), [])
        self.assertEqual(set(seats_of(g, x, "308")), {"IND"})
        sec = sum(s[1] - s[2] for s in x["stints"] if s[1] - s[2] > 0 and "929" in [str(a) for a in s[3] + s[4]])
        self.assertAlmostEqual(sec / 60, 31.0, delta=0.5)              # Eric Williams, 22.1 before
        self.assertTrue(x["stints_ok"])

    def test_an_untagged_substitution_is_made_by_its_mens_team(self):
        # PHX at HOU, 2014-15: "P.J. Tucker enters the game for A. J. Price" twice, with no team; both were dropped
        g = fixture("400579326")
        self.assertTrue(any(p["team"] is None and int(p.get("tid") or 0) == 584 for p in g["plays"]))
        x = GF.game(g)
        for name, box in (("P.J. Tucker", 35.0), ("A.J. Price", 13.0)):
            e = next(p["eid"] for p in g["players"] if p["name"] == name)
            sec = sum(s[1] - s[2] for s in x["stints"] if s[1] - s[2] > 0 and e in [str(a) for a in s[3] + s[4]])
            self.assertAlmostEqual(sec / 60, box, delta=0.7, msg=name)   # 24.0 and 24.0 before

    def test_the_rule_is_in_the_parser(self):
        src = open(os.path.join(HERE, "espn_tables.py")).read()
        self.assertIn('if len(ids) >= 2 and team_of[ids[0]] == team_of[ids[1]] and team_of[ids[0]] in on:', src)
        self.assertIn('elif len(ids) >= 2 and team_of[ids[0]] != team_of[ids[1]]:', src)
        self.assertIn('if owner == t and len(ids) >= 2:', src)


class Gate(unittest.TestCase):
    def proc(self, home_five, away_five, box, team=None):
        return {"games": [dict(gid="1", date="2012-10-30", home="LAL", away="DAL", players=box,
                               team=team or {"LAL": dict(espn="LAL", home=True), "DAL": dict(espn="DAL", home=False)},
                               stints=[[2, 600.0, 458.0, home_five, away_five]])]}

    BOX = {"1": dict(name="Metta World Peace", team="LAL"), "2": dict(name="Antawn Jamison", team="LAL"),
           "9": dict(name="Shawn Marion", team="DAL")}

    def test_a_man_in_the_other_five_is_named(self):
        out = R.sides_check(self.proc([2, 3, 4, 5, 6], [1, 9, 7, 8, 10], self.BOX))
        self.assertEqual(out, ["game 1 (2012-10-30): Metta World Peace (LAL) in DAL's five, period 2, 142 seconds"])

    def test_a_man_the_box_leaves_out_is_not_judged(self):
        self.assertEqual(R.sides_check(self.proc([1, 2, 3, 4, 5], [9, 7, 8, 10, "e11"], self.BOX)), [])

    def test_espns_code_of_the_day(self):
        # 2002-03: the box score says SEA, the franchise is OKC
        box = {"1": dict(name="Reggie Evans", team="SEA")}
        team = {"OKC": dict(espn="SEA", home=True), "DAL": dict(espn="DAL", home=False)}
        p = self.proc([1, 2, 3, 4, 5], [6, 7, 8, 9, 10], box, team)
        p["games"][0]["home"] = "OKC"
        self.assertEqual(R.sides_check(p), [])

    def test_a_stint_with_no_time_is_not_judged(self):
        p = self.proc([2, 3, 4, 5, 6], [1, 9, 7, 8, 10], self.BOX)
        p["games"][0]["stints"][0][2] = 600.0
        self.assertEqual(R.sides_check(p), [])

    def test_the_refresh_runs_it(self):
        src = open(os.path.join(HERE, "coaching", "refresh_live.py")).read()
        i, j = src.index("def check_data_room("), src.index("def standing_check(")
        self.assertIn("problems = sides_check(proc)", src[i:j])


if __name__ == "__main__":
    unittest.main()
