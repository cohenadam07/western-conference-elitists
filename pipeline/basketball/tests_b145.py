"""B145: a man seated in the other team's five.

ESPN's 2012-13 play-by-play has plays typed as substitutions whose men are the other team's: on
opening night (DAL at LAL, Oct 30 2012, 7:38 of the 2nd) a Rodrigue Beaubois three is a "substitution"
tagged DAL with Metta World Peace and Antawn Jamison as its athletes. espn_tables.parse_game applied it
to Dallas, and World Peace sat in Dallas's five for five stints while Jamison stayed on for the Lakers.
A substitution is now made by the team the box score lists both of its men for, whatever its tag (or
none), and one naming a man from each side changes no one (espn_tables.sub_owner, which the
"First substitution" stat uses too). refresh_live.sides_check is the nightly check, and the Mac's
strict run (`--standing`) holds every processed season to it. The five fixtures are those games as
NBA Savant's ESPN cache has them.

    python3 pipeline/basketball/tests_b145.py
"""
import contextlib
import gzip
import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_tables as T  # noqa: E402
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


MSG = "game 1 (2012-10-30): Metta World Peace (LAL) in DAL's five, period 2, 142 seconds"


def proc_game(**kw):
    """A processed game with World Peace in Dallas's five, player keys as process.load gives them (ints)."""
    g = dict(gid="1", date="2012-10-30", home="LAL", away="DAL", stype=2, stints_ok=True,
             players={1: dict(name="Metta World Peace", team="LAL"), 2: dict(name="Antawn Jamison", team="LAL"),
                      9: dict(name="Shawn Marion", team="DAL")},
             team={"LAL": dict(espn="LAL", home=True), "DAL": dict(espn="DAL", home=False)},
             stints=[[2, 600.0, 458.0, [2, 3, 4, 5, 6], [1, 9, 7, 8, 10]]])
    g.update(kw)
    return g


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

    def test_indiana_keeps_its_five_through_the_two_sided_change(self):
        # the change names a Pacer and a Celtic: given to either side it costs Jermaine O'Neal (box 46) nine minutes
        g = fixture("230427002")
        x = GF.game(g)
        sec = sum(s[1] - s[2] for s in x["stints"] if s[1] - s[2] > 0 and "615" in [str(a) for a in s[3] + s[4]])
        self.assertAlmostEqual(sec / 60, 46.0, delta=0.5)


class Rule(unittest.TestCase):
    TEAM_OF = {"1": "LAL", "2": "LAL", "9": "DAL"}
    ON = {"LAL": set(), "DAL": set()}

    def test_the_mens_team_over_the_tag(self):
        self.assertEqual(T.sub_owner(["1", "2"], "DAL", self.TEAM_OF, self.ON), "LAL")

    def test_the_mens_team_when_untagged(self):
        self.assertEqual(T.sub_owner(["1", "2"], None, self.TEAM_OF, self.ON), "LAL")

    def test_a_man_from_each_side_is_no_ones(self):
        self.assertIsNone(T.sub_owner(["1", "9"], "LAL", self.TEAM_OF, self.ON))
        self.assertIsNone(T.sub_owner(["9", "1"], "DAL", self.TEAM_OF, self.ON))

    def test_with_one_known_man_the_tag_stands(self):
        self.assertEqual(T.sub_owner(["1"], "DAL", self.TEAM_OF, self.ON), "DAL")

    def test_a_team_not_in_the_game_leaves_the_tag(self):
        # a box team the game does not have (a code of another day) is not a side to give it to
        self.assertEqual(T.sub_owner(["1", "2"], "DAL", self.TEAM_OF, {"LAC": set(), "DAL": set()}), "DAL")

    def test_first_substitution_is_the_mens_team(self):
        # TOR at POR, Dec 2012: Victor Claver for Wesley Matthews at 7:25 of the 1st, tagged TOR with a rebound's text.
        # Portland's first change at 275 seconds, not the 630 of its first tagged one; Toronto's stays at 166
        x = GF.game(fixture("400278184"))
        self.assertEqual((x["team"]["POR"]["first_sub"], x["team"]["TOR"]["first_sub"]), (275.0, 166.0))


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

    def test_int_ids_as_process_load_gives_them(self):
        self.assertEqual(R.sides_check({"games": [proc_game()]}), [MSG])

    def test_a_man_in_the_home_five(self):
        g = proc_game(stints=[[2, 600.0, 458.0, [9, 2, 3, 4, 5], [7, 8, 10, 11, 12]]])
        self.assertEqual(R.sides_check({"games": [g]}),
                         ["game 1 (2012-10-30): Shawn Marion (DAL) in LAL's five, period 2, 142 seconds"])

    def test_a_playoff_game_whose_stints_do_not_add_up(self):
        self.assertEqual(R.sides_check({"games": [proc_game(stype=3, stints_ok=False)]}), [MSG])

    def test_every_game_of_the_season(self):
        clean = proc_game(gid="0", stints=[[1, 720.0, 600.0, [1, 2, 3, 4, 5], [9, 6, 7, 8, 10]]])
        self.assertEqual(R.sides_check({"games": [clean, proc_game()]}), [MSG])


class Wiring(unittest.TestCase):
    def run_refresh(self, proc):
        fake = types.ModuleType("process")
        fake.load = lambda season: proc
        quiet = {"notes": [], "warnings": [], "problems": [], "covered": {}}
        stubs = dict(ids_check=lambda *a: [], cards_through=lambda *a: None, newest_date=lambda path: "2012-10-30",
                     game_ids_check=lambda *a: [], finals_check=lambda *a: ([], 0), stints_check=lambda *a: [],
                     rotation_check=lambda *a: [], pages_check=lambda *a: [], moves_check=lambda *a: [],
                     standing_check=lambda *a, **k: quiet)
        if hasattr(R, "nba_gids_check"):        # B77's gate, once merged: the NBA's game ids, against its log
            stubs.update(game_log=lambda season: (None, "no log in this test", False), nba_gids_check=lambda *a: ([], []))
        saved = {k: getattr(R, k) for k in stubs}
        old = sys.modules.get("process")
        sys.modules["process"] = fake
        out = io.StringIO()
        try:
            for k, v in stubs.items():
                setattr(R, k, v)
            with contextlib.redirect_stdout(out):
                rc = R.check_data_room("/nonexistent", "2012-13")
        finally:
            for k, v in saved.items():
                setattr(R, k, v)
            if old is None:
                sys.modules.pop("process", None)
            else:
                sys.modules["process"] = old
        return rc, out.getvalue()

    def test_a_man_in_the_wrong_five_stops_the_publish(self):
        # cloud_run.sh adds the coaching files only when the refresh exits 0
        rc, log = self.run_refresh({"games": [proc_game()]})
        self.assertEqual(rc, 4)
        self.assertIn("::error::NBA Coaching Savant stints 2012-13: " + MSG, log)

    def test_a_clean_season_goes_through(self):
        g = proc_game(stints=[[2, 600.0, 458.0, [1, 2, 3, 4, 5], [9, 6, 7, 8, 10]]])
        rc, log = self.run_refresh({"games": [g]})
        self.assertEqual(rc, 0)
        self.assertIn("every man in a five is one the game's box score lists for that team (B145)", log)


class EverySeason(unittest.TestCase):
    """`refresh_live.py --standing` (the Mac, before it commits past seasons) reads every processed season."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = self.tmp.name
        os.makedirs(os.path.join(self.out, "games"))

    def tearDown(self):
        self.tmp.cleanup()

    def season(self, name, games):
        # as the build writes it: JSON, so the player keys are strings
        with gzip.open(os.path.join(self.out, "games", f"{name}.json.gz"), "wt") as fh:
            json.dump({"games": games}, fh)

    def test_a_past_seasons_wrong_seat_is_a_problem(self):
        # the fault in the first season of three, so a check that read only the newest would miss it
        self.season("2011-12", [proc_game()])
        for name in ("2012-13", "2013-14"):
            self.season(name, [proc_game(stints=[[1, 720.0, 600.0, [1, 2, 3, 4, 5], [9, 6, 7, 8, 10]]])])
        problems, n = R.sides_all(self.out)
        self.assertEqual((problems, n), (["2011-12: " + MSG + " (B145)"], 3))

    def test_the_exit_code(self):
        quiet = {"notes": [], "warnings": [], "problems": [], "covered": {}}
        saved = R.standing_check
        R.standing_check = lambda *a, **k: quiet
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                self.season("2013-14", [])
                clean = R.standing_cli("/nonexistent", self.out)
                self.season("2012-13", [proc_game()])
                bad = R.standing_cli("/nonexistent", self.out)
        finally:
            R.standing_check = saved
        self.assertEqual((clean, bad), (0, 1))

    def test_none_processed_is_a_problem_not_a_pass(self):
        problems, n = R.sides_all(self.out)
        self.assertEqual(n, 0)
        self.assertEqual(len(problems), 1)
        self.assertIn("no processed season", problems[0])

    def test_more_than_twenty_are_counted(self):
        g = proc_game(stints=[[2, 600.0 - i, 599.0 - i, [2, 3, 4, 5, 6], [1, 9, 7, 8, 10]] for i in range(25)])
        self.season("2012-13", [g])
        problems, _ = R.sides_all(self.out)
        self.assertEqual(len(problems), 21)
        self.assertEqual(problems[-1], "2012-13: and 5 more men in the other team's five (B145)")

    def test_the_command_fails_on_it(self):
        self.season("2012-13", [proc_game()])
        pub = tempfile.mkdtemp(dir=self.out)
        cmd = [sys.executable, "-W", "ignore", os.path.join(HERE, "coaching", "refresh_live.py"), "--standing",
               "--public", pub, "--out", self.out]
        p = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("PROBLEM: 2012-13: " + MSG + " (B145)", p.stdout)
        self.assertIn("sides check: 1 problem(s) over 1 processed season(s)", p.stdout)


if __name__ == "__main__":
    unittest.main()
