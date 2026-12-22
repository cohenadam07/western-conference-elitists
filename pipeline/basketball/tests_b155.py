"""B155: substitutions ESPN logged with one man's name blank.

ESPN's feed for 2012-13 to 2025-26 has 2,680 substitutions with one name blank and only the other man's id:
"enters the game for Marcus Smart" (Smart went out; who came in is blank) and "Rashad Vaughn enters the game
for" (Vaughn came in; who went out is blank). 2,490 of them are in 2017-18 to 2019-20 and none in 2026-27; most
come in pairs at one clock, the two halves of one substitution. espn_tables.parse_game dropped them (fewer
than two ids), so the man who went out stayed on and the man who came in stayed off: Aron Baynes, BOS at CLE,
Oct 17 2017, 16.9 minutes against the box's 19 and Marcus Smart 37.2 against 35; Patrick Baldwin Jr., LAC at
CHI, Jan 20 2026, 0 seconds against 5 box minutes and three plays. The period-start five read a lone id as a
man on the floor, so a man whose first mention was "X enters the game for" could start the period.

Now half_sub reads which way the named man went, the batch at one clock nets the halves with the whole
substitutions (a pair of halves is one substitution), and a half that leaves the five short or long is
completed from the period's later plays (_complete_halves), or left as before when they don't settle it. The
fixtures are the games as NBA Savant's ESPN cache has them.

    python3 pipeline/basketball/tests_b155.py
"""
import gzip
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_tables as T  # noqa: E402
import ext_pbp as P  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")
BAYNES, SMART = "2968439", "2990992"                                  # BOS, 400974437
MILLER, BALDWIN = "4396818", "4433246"                                # LAC, 401810469
NTILIKINA, DOTSON, KANTER, MUDIAY = "4230547", "2991149", "6447", "3892818"   # NYK, 401070802
EDEY, ALDAMA = "4600663", "4593125"                                   # MEM, 401809807


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def sub(text, ath, team="BOS", clock=100.0, period=1):
    return {"tid": "584", "text": text, "ath": ath, "team": team, "clock": clock, "period": period}


def play(ath, team="BOS", tid="92", text="shot", clock=90.0, period=1):
    return {"tid": tid, "text": text, "ath": ath, "team": team, "clock": clock, "period": period}


class HalfSub(unittest.TestCase):
    def test_blank_incoming_man_is_a_man_going_out(self):
        self.assertEqual(T.half_sub(sub("enters the game for Marcus Smart", [SMART])), ("out", SMART))

    def test_blank_outgoing_man_is_a_man_coming_in(self):
        self.assertEqual(T.half_sub(sub("Rashad Vaughn enters the game for ", ["3137733"])), ("in", "3137733"))
        self.assertEqual(T.half_sub(sub("Rashad Vaughn enters the game for.", ["3137733"])), ("in", "3137733"))

    def test_a_whole_substitution_is_not_a_half(self):
        self.assertIsNone(T.half_sub(sub("Aron Baynes enters the game for Marcus Smart", [BAYNES, SMART])))

    def test_one_id_with_both_names_is_not_a_half(self):
        # names that _sub_ids could not fit stay what they were
        self.assertIsNone(T.half_sub(sub("Ruben Boumtje-Boumtje enters the game for Alvin Williams.", ["931"])))

    def test_no_names_and_no_ids_are_not_halves(self):
        self.assertIsNone(T.half_sub(sub("enters the game for", ["931"])))
        self.assertIsNone(T.half_sub(sub("enters the game for Marcus Smart", [])))

    def test_a_play_that_is_not_a_substitution(self):
        self.assertIsNone(T.half_sub(play([SMART], text="enters the game for Marcus Smart")))

    def test_sub_pair(self):
        self.assertEqual(T.sub_pair(sub("A enters the game for B", ["1", "2"]), ["1", "2"]), ("1", "2"))
        self.assertEqual(T.sub_pair(sub("enters the game for B", ["2"]), ["2"]), (None, "2"))
        self.assertEqual(T.sub_pair(sub("A enters the game for", ["1"]), ["1"]), ("1", None))
        self.assertIsNone(T.sub_pair(sub("A enters the game for B.", ["1"]), ["1"]))
        self.assertIsNone(T.sub_pair(sub("enters the game for B", ["2"]), []))   # its man is the other team's
        self.assertIsNone(T.sub_pair(sub("enters the game for B", ["2"]), ["9"]))  # not the half's man

    def test_who_came_in_reads_a_half_the_way_it_went(self):
        # "enters the game for 5" before 5 is seen leaving: he was on, so "X for 5" earlier was a phantom
        team_of = {a: "BOS" for a in "1234567"}
        rest = [sub("enters the game for 5", ["5"], clock=80.0), play(["7"], clock=70.0)]
        self.assertEqual(T._who_came_in(rest, "BOS", {"1", "2", "3", "4", "5"}, "5", team_of), ("phantom", None))
        rest = [sub("5 enters the game for ", ["5"], clock=80.0), play(["7"], clock=70.0)]
        self.assertEqual(T._who_came_in(rest, "BOS", {"1", "2", "3", "4", "6"}, "5", team_of), ("in", "7"))


class CompleteHalves(unittest.TestCase):
    ON = {"1", "2", "3", "4", "5"}

    def team_of(self, *extra):
        return {a: "BOS" for a in ["1", "2", "3", "4", "5", "6", "7", "8"] + list(extra)}

    def test_short_takes_the_first_man_the_plays_put_on(self):
        net = self.ON - {"5"}
        rest = [play(["1"]), play(["7"]), play(["6"])]
        self.assertEqual(T._complete_halves(net, {"5": "out"}, set(), rest, "BOS", self.team_of()), net | {"7"})

    def test_short_a_man_brought_in_later_was_off(self):
        net = self.ON - {"5"}
        rest = [sub("7 enters the game for 1", ["7", "1"], clock=80.0), play(["7"]), play(["6"])]
        self.assertEqual(T._complete_halves(net, {"5": "out"}, set(), rest, "BOS", self.team_of()), net | {"6"})

    def test_short_a_man_taken_out_later_was_on(self):
        net = self.ON - {"5"}
        rest = [sub("1 enters the game for 6", ["1", "6"], clock=80.0)]
        self.assertEqual(T._complete_halves(net, {"5": "out"}, set(), rest, "BOS", self.team_of()), net | {"6"})

    def test_short_a_half_the_plays_contradict_is_undone(self):
        # LAL, Oct 20 2017: "enters the game for Jordan Clarkson", and Clarkson is taken out again later
        net = self.ON - {"5"}
        rest = [play(["5"]), play(["6"])]
        self.assertEqual(T._complete_halves(net, {"5": "out"}, set(), rest, "BOS", self.team_of()), self.ON)

    def test_short_a_whole_substitutions_man_stays_out(self):
        net = self.ON - {"5", "4"} | {"9"}
        rest = [play(["5"]), play(["4"])]
        got = T._complete_halves(net, {"5": "out", "4": "out", "9": "in"}, {"5", "9"}, rest, "BOS",
                                 self.team_of("9"))
        self.assertEqual(got, net | {"4"})

    def test_short_with_no_word_from_the_plays(self):
        self.assertIsNone(T._complete_halves(self.ON - {"5"}, {"5": "out"}, set(), [], "BOS", self.team_of()))

    def test_the_other_teams_men_are_not_candidates(self):
        tof = dict(self.team_of(), x="CLE")
        self.assertIsNone(T._complete_halves(self.ON - {"5"}, {"5": "out"}, set(), [play(["x"], team="CLE")], "BOS", tof))

    def test_a_bench_technical_is_not_a_mention(self):
        rest = [play(["7"], tid="35"), play(["6"])]
        got = T._complete_halves(self.ON - {"5"}, {"5": "out"}, set(), rest, "BOS", self.team_of())
        self.assertEqual(got, (self.ON - {"5"}) | {"6"})

    def test_long_drops_the_man_a_later_substitution_brings_in(self):
        net = self.ON | {"6"}
        rest = [play(["1"]), sub("4 enters the game for 7", ["4", "7"], clock=80.0)]
        self.assertEqual(T._complete_halves(net, {"6": "in"}, set(), rest, "BOS", self.team_of()), net - {"4"})

    def test_long_a_whole_substitutions_man_stays_in(self):
        net = self.ON | {"6"}
        rest = [sub("6 enters the game for 7", ["6", "7"], clock=80.0)]
        self.assertIsNone(T._complete_halves(net, {"6": "in", "5": "in"}, {"6", "8"}, rest, "BOS", self.team_of()))

    def test_long_a_half_the_plays_contradict_is_undone(self):
        # MEM, Nov 26 2025: "Zach Edey enters the game for ", and Edey is brought in again at the same clock
        net = self.ON | {"6"}
        rest = [sub("6 enters the game for 5", ["6", "5"], clock=80.0)]
        self.assertEqual(T._complete_halves(net, {"6": "in"}, set(), rest, "BOS", self.team_of()), self.ON)

    def test_long_a_silent_man_is_not_dropped(self):
        self.assertIsNone(T._complete_halves(self.ON | {"6"}, {"6": "in"}, set(), [play(["1"])], "BOS", self.team_of()))

    def test_long_two_candidates_for_one_place(self):
        rest = [sub("4 enters the game for 7", ["4", "7"]), sub("3 enters the game for 8", ["3", "8"])]
        self.assertIsNone(T._complete_halves(self.ON | {"6"}, {"6": "in"}, set(), rest, "BOS", self.team_of()))


class PeriodStart(unittest.TestCase):
    def test_a_man_whose_first_mention_is_coming_in_does_not_start(self):
        team_of = {a: "BOS" for a in "1234567"}
        plays = [sub("6 enters the game for ", ["6"], clock=700.0, period=2),
                 play(["1"], clock=690.0, period=2), play(["2"], clock=680.0, period=2),
                 play(["3"], clock=670.0, period=2), play(["4"], clock=660.0, period=2),
                 play(["6"], clock=650.0, period=2)]
        got = T._starters_for_period(plays, 2, team_of, {"BOS": {"1", "2", "3", "4", "5"}}, {})
        self.assertEqual(got["BOS"], {"1", "2", "3", "4", "5"})

    def test_a_man_going_out_was_on(self):
        team_of = {a: "BOS" for a in "1234567"}
        plays = [sub("enters the game for 7", ["7"], clock=700.0, period=2)] + \
            [play([a], clock=690.0 - i, period=2) for i, a in enumerate("1234")]
        got = T._starters_for_period(plays, 2, team_of, {"BOS": {"1", "2", "3", "4", "5"}}, {})
        self.assertEqual(got["BOS"], {"1", "2", "3", "4", "7"})


class MadeUpGame(unittest.TestCase):
    """A small game of my own: BOS 1-7 (1-5 start), CLE 11-17 (11-15 start)."""

    def game(self, plays):
        def man(eid, team, starter):
            return {"eid": eid, "name": "P" + eid, "team": team, "starter": starter, "dnp": False, "min": 10.0, "pts": 0}

        def p(seq, clock, tid, ath, team, text):
            return {"seq": seq, "pid": str(seq), "type": "t", "tid": str(tid), "text": text, "period": 1, "clock": clock,
                    "team": team, "score_home": 0, "score_away": 0, "scoring": False, "shooting": tid == 92, "value": 0,
                    "pts_att": 2 if tid == 92 else 0, "x": None, "y": None, "ath": ath}
        return {"gid": "1", "date": "2020-01-01", "home": "BOS", "away": "CLE",
                "players": [man(str(i), "BOS", i <= 5) for i in range(1, 8)] + [man(str(i), "CLE", i <= 15) for i in range(11, 18)],
                "plays": [p(1, 720, 615, ["1", "11"], "BOS", "jump ball")] + [p(i + 2, *x) for i, x in enumerate(plays)]
                + [p(99, 0, 412, [], None, "End of 1st")]}

    def test_a_half_tagged_with_the_other_team_does_not_seat_its_man(self):
        # "P16 enters the game for " tagged BOS: 16 is CLE's, so it is no change to Boston's five
        g = self.game([(600, 92, ["1"], "BOS", "P1 misses jumper"), (500, 584, ["16"], "BOS", "P16 enters the game for "),
                       (400, 92, ["2"], "BOS", "P2 misses jumper"), (300, 584, ["4", "6"], "BOS", "P4 enters the game for P6")])
        for st in T.parse_game(g)["stints"]:
            self.assertNotIn("16", st.on["BOS"])

    def test_a_lone_half_completed_from_the_plays(self):
        # "enters the game for P5" at 5:00, then 6 shoots: 6 came in for 5
        g = self.game([(300, 584, ["5"], "BOS", "enters the game for P5"), (200, 92, ["6"], "BOS", "P6 misses jumper")])
        out = T.parse_game(g)
        self.assertEqual((out["seconds"].get("5"), out["seconds"].get("6")), (420.0, 300.0))
        self.assertEqual(out["unsettled"], [])

    def test_a_half_the_plays_cannot_settle_is_recorded(self):
        # "enters the game for P5" at 5:00 and no word after of who came in: the five stays as it was, and says so
        g = self.game([(300, 584, ["5"], "BOS", "enters the game for P5"), (200, 92, ["1"], "BOS", "P1 misses jumper")])
        out = T.parse_game(g)
        self.assertEqual(out["unsettled"], [(1, 300.0, "BOS")])
        self.assertEqual(out["seconds"].get("5"), 720.0)


class Games(unittest.TestCase):
    def seconds(self, gid):
        return T.parse_game(fixture(gid))["seconds"]

    def box(self, gid):
        return {p["eid"]: p["min"] for p in fixture(gid)["players"]}

    def within_a_minute(self, gid, *men):
        sec, box = self.seconds(gid), self.box(gid)
        for a in men:
            self.assertLessEqual(abs(sec.get(a, 0) / 60 - box[a]), 1.0, (gid, a, sec.get(a, 0) / 60, box[a]))

    def test_baynes_comes_in_for_smart(self):
        # main: Baynes 16.9 of 19, Smart 37.2 of 35
        self.within_a_minute("400974437", BAYNES, SMART)

    def test_baldwin_plays_the_last_five_minutes(self):
        # main: Baldwin 0 seconds of 5 minutes (three plays), Miller 27.3 of 22
        self.within_a_minute("401810469", BALDWIN, MILLER)
        self.assertEqual(T.floor_gaps(dict(T.parse_game(fixture("401810469")), g=fixture("401810469"))), [])

    def test_two_pairs_of_halves_at_one_clock(self):
        # NYK, Nov 2 2018, 3:35 of the 3rd: "Enes Kanter enters the game for ", "Emmanuel Mudiay enters the
        # game for ", "enters the game for Frank Ntilikina", "enters the game for Damyean Dotson".
        # main: Ntilikina 35.6 of 32, Dotson 38.8 of 36, Kanter 17.7 of 20, Mudiay 12.4 of 16
        self.within_a_minute("401070802", NTILIKINA, DOTSON, KANTER, MUDIAY)
        out = T.parse_game(fixture("401070802"))
        after = [s for s in out["stints"] if s.period == 3 and s.start >= 214.0 > s.end]
        self.assertEqual(len(after), 1)
        self.assertTrue({KANTER, MUDIAY} <= after[0].on["NYK"])
        self.assertFalse({NTILIKINA, DOTSON} & after[0].on["NYK"])

    def test_a_half_the_plays_dont_settle_changes_nothing(self):
        # MEM, Nov 26 2025, overtime: "Zach Edey enters the game for " between two free throws, then the whole
        # "Zach Edey enters the game for Santi Aldama" at the same clock
        self.within_a_minute("401809807", EDEY, ALDAMA)
        out = T.parse_game(fixture("401809807"))
        for s in out["stints"]:
            self.assertEqual(len(s.on["MEM"]), 5)

    def test_a_half_tagged_with_the_other_team_is_not_theirs(self):
        # ESPN tags plays with the wrong team (B145); a half is read for the team its man is on
        g = fixture("401070802")
        for p in g["plays"]:
            if T.half_sub(p) and p["team"] == "NYK" and p["text"].startswith("Enes Kanter"):
                p["team"] = "DAL"
        out, ref = T.parse_game(g), T.parse_game(fixture("401070802"))
        self.assertEqual([sorted(s.on["DAL"]) for s in out["stints"]], [sorted(s.on["DAL"]) for s in ref["stints"]])

    def test_every_five_is_five(self):
        for gid in ("400974437", "401810469", "401070802", "401809807"):
            for s in T.parse_game(fixture(gid))["stints"]:
                for t, five in s.on.items():
                    self.assertEqual(len(five), 5, (gid, s.period, s.start, t))

    def test_the_play_by_play_count_gives_baldwin_the_game(self):
        c = P.season_counts([fixture("401810469")], T.parse_game)
        self.assertEqual(c[BALDWIN]["gp"], 1)
        self.assertGreaterEqual(c[BALDWIN]["sec"], 240.0)

    def test_the_same_every_run(self):
        import subprocess
        code = ("import sys,json,gzip;sys.path[:0]=[%r];import espn_tables as T;"
                "o=T.parse_game(json.load(gzip.open(%r)));print(o['seconds'].get(%r))"
                % (HERE, os.path.join(FIX, "espn-401070802.json.gz"), MUDIAY))
        got = {subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONHASHSEED=str(s)),
                              capture_output=True, text=True).stdout.strip() for s in (1, 2, 3, 4)}
        self.assertEqual(len(got), 1)


class HalvesCheck(unittest.TestCase):
    """The nightly check (espn_tables.unsettled_halves, cloud_refresh.halves_gate)."""

    @classmethod
    def setUpClass(cls):
        cls.pg = dict(T.parse_game(fixture("401810469")), g=fixture("401810469"))

    def unsettled(self, **seconds):
        pg = dict(self.pg, unsettled=[(4, 318.0, "LAC")], seconds=dict(self.pg["seconds"], **seconds))
        return pg

    def test_the_fixed_game_is_settled(self):
        self.assertEqual(self.pg["unsettled"], [])
        self.assertEqual(T.unsettled_halves(self.pg), [])

    def test_an_unsettled_half_with_minutes_off_is_named(self):
        got = T.unsettled_halves(self.unsettled(**{BALDWIN: 0}))
        self.assertEqual(len(got), 1)
        gid, date, team, period, clock, off = got[0]
        self.assertEqual((gid, date, team, period, clock), ("401810469", "2026-01-20", "LAC", 4, 318.0))
        self.assertIn(("Patrick Baldwin Jr.", 5.0, 0.0), off)

    def test_an_unsettled_half_with_the_minutes_right_is_not(self):
        self.assertEqual(T.unsettled_halves(self.unsettled()), [])

    def test_the_other_teams_minutes_do_not_count(self):
        chi = [b["eid"] for b in self.pg["g"]["players"] if b["team"] == "CHI" and (b["min"] or 0) > 10][0]
        self.assertEqual(T.unsettled_halves(self.unsettled(**{chi: 0})), [])

    def test_the_gate_alarms(self):
        import types
        import cloud_refresh as CR
        said = []
        CR.halves_gate(types.SimpleNamespace(parsed=[self.unsettled(**{BALDWIN: 0})]), said.append)
        self.assertEqual(len(said), 1)
        self.assertIn("LAC, ESPN game 401810469 (2026-01-20), period 4 at 318 s", said[0])
        self.assertIn("Patrick Baldwin Jr. 0.0 stint min of 5", said[0])
        said.clear()
        CR.halves_gate(types.SimpleNamespace(parsed=[self.pg]), said.append)
        self.assertEqual(said, [])
        CR.halves_gate(types.SimpleNamespace(parsed=[{"unsettled": [(1, 1.0, "X")]}]), said.append)   # breaks
        self.assertEqual(len(said), 1)
        self.assertIn("blank-name substitution check failed", said[0])

    def test_the_gate_runs_in_the_refresh(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        box = src.index("box-score gate: every team-game's player points equal ESPN's final score")
        self.assertIn("halves_gate(tables, alarm)", src[box:box + 300])


if __name__ == "__main__":
    unittest.main()
