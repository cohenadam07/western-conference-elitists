"""B156: a substitution the period's later plays contradict on both sides.

MIL at DET, Nov 27 2026 (401909327), 12:00 of the 3rd: ESPN logs "AJ Green enters the game for Tyler Herro",
then Herro plays the whole quarter (a dozen shots, a turnover, an assist) and Green is brought in again at
0:24.8. espn_tables.parse_game applied the substitution as logged: Herro 23.1 stint minutes against the box's
35, Green 16.7 against 5. Detroit's halftime batch at the same clock nets Paul Reed on and Javonte Green off,
but Reed's next mention brings him in at 4:07 and Green is taken out at 10:32: Reed 30.9 against 23, Green
19.6 against 28. Counted over the Mac's ESPN cache: 422 whole substitutions contradicted on both sides in 1.43
million (2002-03 to 2026-27), 13 in 2026-27's first 342 games.

Now a batch's moves are undone where the later plays contradict both sides, and only then
(espn_tables._undo_contradicted): a man it put on whose next mention brings him in, and as many men it took
off whose next mention has them on the floor. A batch that nets to nothing (CLE, Nov 6 2026: "Meleek Thomas
enters the game for Donovan Mitchell", "Donovan Mitchell enters the game for Meleek Thomas") is left alone.
cloud_refresh.minutes_gate raises an alarm when a man's stint minutes in the live season miss ESPN's box by
more than 3 minutes. The fixtures are the games as NBA Savant's ESPN cache has them.

    python3 pipeline/basketball/tests_b156.py
"""
import gzip
import json
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_tables as T  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")
HERRO, AJ_GREEN, AMENT = "4395725", "4397475", "5164559"          # MIL, 401909327
JAVONTE, REED = "2596112", "4278562"                              # DET, 401909327
MITCHELL, THOMAS = "3908809", "5041951"                           # CLE, 401909289
KUMINGA, SHANNON = "4433247", "4432847"                           # MIN, 401909091


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def sub(text, ath, team="BOS", clock=80.0):
    return {"tid": "584", "text": text, "ath": ath, "team": team, "clock": clock, "period": 1}


def play(ath, team="BOS", tid="92", clock=70.0):
    return {"tid": tid, "text": "shot", "ath": ath, "team": team, "clock": clock, "period": 1}


TEAM = {a: "BOS" for a in "123456789"}
FIVE = {"1", "2", "3", "4", "6"}            # after "6 enters the game for 5"


class FirstWord(unittest.TestCase):
    def test_acting_is_on_and_coming_in_is_off(self):
        rest = [play(["1"]), sub("7 enters the game for 2", ["7", "2"]), play(["7"])]
        self.assertEqual(T._first_word(rest, "BOS", TEAM), {"1": "on", "7": "off", "2": "on"})

    def test_a_half_counts_the_way_it_went(self):
        rest = [sub("enters the game for 3", ["3"]), sub("8 enters the game for ", ["8"])]
        self.assertEqual(T._first_word(rest, "BOS", TEAM), {"3": "on", "8": "off"})

    def test_bench_and_the_other_team_are_not_mentions(self):
        rest = [play(["1"], tid="35"), play(["x"], team="CLE"), play(["1"])]
        self.assertEqual(T._first_word(rest, "BOS", dict(TEAM, x="CLE")), {"1": "on"})
        rest = [play(["5"], tid="35"), play(["4"], tid="30"), play(["3"], tid="517")]
        self.assertEqual(T._first_word(rest, "BOS", TEAM), {})

    def test_a_bench_technical_does_not_put_the_man_taken_off_back(self):
        rest = [play(["5"], tid="35"), sub("6 enters the game for 1", ["6", "1"], clock=60.0)]
        self.assertEqual(T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, rest, "BOS", TEAM), FIVE)

    def test_to_the_next_substitution_by_either_team(self):
        team = dict(TEAM, x="CLE", y="CLE")
        rest = [play(["1"]), sub("x enters the game for y", ["x", "y"], team="CLE"), play(["2"])]
        self.assertEqual(T._first_word(rest, "BOS", team, to_next_sub=True), {"1": "on"})
        self.assertEqual(T._first_word(rest, "BOS", team), {"1": "on", "2": "on"})
        rest = [play(["1"]), sub("7 enters the game for 3", ["7", "3"]), play(["2"])]
        self.assertEqual(T._first_word(rest, "BOS", TEAM, to_next_sub=True), {"1": "on", "7": "off", "3": "on"})
        rest = [play(["1"]), {"tid": "584", "text": "enters the game for", "ath": [], "team": "BOS", "clock": 60.0, "period": 1}, play(["2"])]
        self.assertEqual(T._first_word(rest, "BOS", TEAM, to_next_sub=True), {"1": "on"})


class UndoContradicted(unittest.TestCase):
    def test_both_sides_contradicted_is_undone(self):
        rest = [play(["5"]), sub("6 enters the game for 1", ["6", "1"], clock=60.0)]
        got = T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, rest, "BOS", TEAM)
        self.assertEqual(got, {"1", "2", "3", "4", "5"})

    def test_only_the_man_who_came_in_contradicted(self):
        rest = [sub("6 enters the game for 1", ["6", "1"], clock=60.0)]
        self.assertEqual(T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, rest, "BOS", TEAM), FIVE)

    def test_only_the_man_who_went_out_contradicted(self):
        self.assertEqual(T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, [play(["5"])], "BOS", TEAM), FIVE)

    def test_the_man_taken_off_seen_only_after_another_substitution(self):
        # IND at ORL, Mar 26 2004: Harrington is next seen after an Orlando substitution, so he may have come back
        team = dict(TEAM, x="CLE", y="CLE")
        rest = [sub("x enters the game for y", ["x", "y"], team="CLE"), play(["5"]), sub("6 enters the game for 1", ["6", "1"])]
        self.assertEqual(T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, rest, "BOS", team), FIVE)

    def test_the_man_who_came_in_acts(self):
        rest = [play(["6"]), play(["5"])]
        self.assertEqual(T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, rest, "BOS", TEAM), FIVE)

    def test_uneven_sides_are_left(self):
        five = {"1", "2", "3", "6", "7"}
        rest = [play(["5"]), sub("6 enters the game for 1", ["6", "1"]), sub("7 enters the game for 2", ["7", "2"])]
        got = T._undo_contradicted(five, {"6": "in", "7": "in", "5": "out", "4": "out"}, rest, "BOS", TEAM)
        self.assertEqual(got, five)

    def test_two_on_each_side(self):
        five = {"1", "2", "3", "6", "7"}
        rest = [play(["5"]), play(["4"]), sub("6 enters the game for 1", ["6", "1"]), sub("7 enters the game for 2", ["7", "2"], clock=50.0)]
        got = T._undo_contradicted(five, {"6": "in", "7": "in", "5": "out", "4": "out"}, rest, "BOS", TEAM)
        self.assertEqual(got, {"1", "2", "3", "4", "5"})

    def test_a_man_the_batch_did_not_move_is_not_judged(self):
        # 3 is on and his next mention brings him in (a repeat ESPN logs); this batch did not put him on
        rest = [play(["5"]), sub("3 enters the game for 1", ["3", "1"])]
        self.assertEqual(T._undo_contradicted(FIVE, {"6": "in", "5": "out"}, rest, "BOS", TEAM), FIVE)

    def test_the_answer_is_a_new_set(self):
        five = set(FIVE)
        got = T._undo_contradicted(five, {}, [], "BOS", TEAM)
        self.assertEqual(got, FIVE)
        self.assertIsNot(got, five)


class Milwaukee(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = fixture("401909327")
        cls.out = T.parse_game(fixture("401909327"))

    def five_at(self, team, period, clock):
        for s in self.out["stints"]:
            if s.period == period and s.start >= clock > s.end:
                return set(s.on[team])
        return None

    def test_herro_plays_the_third(self):
        self.assertIn(HERRO, self.five_at("MIL", 3, 700))
        self.assertNotIn(AJ_GREEN, self.five_at("MIL", 3, 700))
        self.assertIn(AJ_GREEN, self.five_at("MIL", 3, 10))       # brought in at 0:24.8

    def test_detroit_keeps_javonte_green_and_sits_reed(self):
        self.assertIn(JAVONTE, self.five_at("DET", 3, 700))
        self.assertNotIn(REED, self.five_at("DET", 3, 700))

    def test_every_mans_minutes_match_the_box(self):
        sec = self.out["seconds"]
        for b in self.g["players"]:
            if (b["min"] or 0) > 0:
                self.assertLessEqual(abs(sec.get(b["eid"], 0) / 60 - b["min"]), 1.0, b["name"])

    def test_every_shot_is_by_a_man_on(self):
        for p in self.g["plays"]:
            if p["period"] == 3 and p.get("shooting") and p["team"] in ("MIL", "DET") and p["ath"]:
                five = self.five_at(p["team"], 3, p["clock"] + 0.01)
                if five is not None and p["clock"] < 719:
                    self.assertIn(p["ath"][0], five, p["text"])

    def test_the_same_every_run(self):
        import subprocess
        code = ("import sys,json,gzip;sys.path[:0]=[%r];import espn_tables as T;"
                "o=T.parse_game(json.load(gzip.open(%r)));print(o['seconds'].get(%r), o['seconds'].get(%r))"
                % (HERE, os.path.join(FIX, "espn-401909327.json.gz"), HERRO, REED))
        got = {subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONHASHSEED=str(s)),
                              capture_output=True, text=True).stdout.strip() for s in (1, 2, 3, 4)}
        self.assertEqual(len(got), 1)


class Indiana(unittest.TestCase):
    def test_a_man_seen_after_the_other_teams_substitution_stays_off(self):
        # IND at ORL, Mar 26 2004: "Anthony Johnson enters the game for Al Harrington" at 4:22 of the 4th; Harrington
        # next acts at 1:58, after Orlando's substitution at 2:35. The box gives him 37 minutes, which the
        # substitution as logged gives (36.1); undoing it would give 40.5
        g, out = fixture("240326019"), T.parse_game(fixture("240326019"))
        harrington = [b["eid"] for b in g["players"] if b["name"] == "Al Harrington"][0]
        self.assertLess(out["seconds"][harrington] / 60, 37.5)


class OtherGames(unittest.TestCase):
    def within_a_minute(self, gid, *men):
        g, out = fixture(gid), T.parse_game(fixture(gid))
        box = {b["eid"]: b["min"] for b in g["players"]}
        for a in men:
            self.assertLessEqual(abs(out["seconds"].get(a, 0) / 60 - box[a]), 1.0, (gid, a))
        for s in out["stints"]:
            for t, five in s.on.items():
                self.assertEqual(len(five), 5, (gid, s.period, s.start, t))

    def test_a_batch_that_nets_to_nothing_is_left_alone(self):
        self.within_a_minute("401909289", MITCHELL, THOMAS)

    def test_minnesota_is_left_as_logged(self):
        # MIN at MIA, Oct 21 2026, 4:53 of the 3rd: "Jonathan Kuminga enters the game for Terrence Shannon Jr.", and
        # Kuminga is next brought in again, but Shannon is next seen only after Miami's substitution at 3:38: the
        # plays don't say which, so B156's rule lets the substitution stand (Kuminga 31.8 stint minutes of 30,
        # Shannon 17.4 of 20). B158: ESPN's box says which (parse_game's "loose" repair; tests_b158).
        g, out = fixture("401909091"), T._parse(fixture("401909091"))
        self.assertAlmostEqual(out["seconds"][KUMINGA] / 60, 31.8, delta=0.1)
        self.assertEqual(T.minutes_gaps(dict(out, g=g)), [])
        fixed = T.parse_game(fixture("401909091"))
        self.assertEqual([k[0] for k in fixed["repairs"]], ["loose"])
        self.assertAlmostEqual(fixed["seconds"][KUMINGA] / 60, 29.5, delta=0.1)
        self.assertAlmostEqual(fixed["seconds"][SHANNON] / 60, 19.7, delta=0.1)

    def test_earlier_fixtures_still_match(self):
        for gid in ("400975399", "251118007", "400974437", "401810469", "401070802", "401809807"):
            out = T.parse_game(fixture(gid))
            for s in out["stints"]:
                for t, five in s.on.items():
                    self.assertEqual(len(five), 5, (gid, s.period, s.start, t))


class MinutesCheck(unittest.TestCase):
    """The nightly check (espn_tables.minutes_gaps, cloud_refresh.minutes_gate)."""

    @classmethod
    def setUpClass(cls):
        cls.pg = dict(T.parse_game(fixture("401909327")), g=fixture("401909327"))

    def broken(self, **seconds):
        return dict(self.pg, seconds=dict(self.pg["seconds"], **seconds))

    def test_the_fixed_game_is_clean(self):
        self.assertEqual(T.minutes_gaps(self.pg), [])

    def test_herro_as_before_is_named(self):
        got = T.minutes_gaps(self.broken(**{HERRO: 23.1 * 60}))
        self.assertEqual(got, [("401909327", "2026-11-27", "Tyler Herro", "MIL", 35.0, 23.1)])

    def test_three_minutes_is_within(self):
        self.assertEqual(T.minutes_gaps(self.broken(**{HERRO: 32.0 * 60})), [])
        self.assertEqual(len(T.minutes_gaps(self.broken(**{HERRO: 31.9 * 60}))), 1)

    def test_a_man_with_no_box_minutes_is_not_judged(self):
        dnp = [b for b in self.pg["g"]["players"] if not b.get("min")]
        if dnp:
            self.assertEqual(T.minutes_gaps(self.broken(**{dnp[0]["eid"]: 600.0})), [])

    def test_a_man_with_box_minutes_and_no_stints_is_judged(self):
        pg = self.broken()
        pg["seconds"].pop(AMENT, None)
        self.assertEqual([x[2] for x in T.minutes_gaps(pg)], ["Nate Ament"])

    def test_the_gate_alarms(self):
        import cloud_refresh as CR
        said = []
        CR.minutes_gate(types.SimpleNamespace(parsed=[self.broken(**{HERRO: 23.1 * 60})]), said.append)
        self.assertEqual(len(said), 1)
        self.assertIn("Tyler Herro (MIL, ESPN game 401909327, 2026-11-27): 35 min in the box, 23.1 in the stints", said[0])
        said.clear()
        CR.minutes_gate(types.SimpleNamespace(parsed=[self.pg]), said.append)
        self.assertEqual(said, [])
        CR.minutes_gate(types.SimpleNamespace(parsed=[{}]), said.append)    # the check itself breaks
        self.assertEqual(len(said), 1)
        self.assertIn("minutes check failed", said[0])

    def test_the_gate_runs_in_the_refresh(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        box = src.index("box-score gate: every team-game's player points equal ESPN's final score")
        self.assertIn("minutes_gate(tables, alarm)", src[box:box + 300])


if __name__ == "__main__":
    unittest.main()
