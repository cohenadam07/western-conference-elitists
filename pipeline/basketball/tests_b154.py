"""B154: a dead ball's substitutions taken in the order ESPN lists them.

ESPN lists the substitutions of one dead ball in any order. CHA at home to WAS, Jan 17 2018 (400975399), 4:00
of the 4th: "Dwayne Bacon enters the game for Jeremy Lamb", "Malik Monk enters the game for Dwight Howard",
"Dwight Howard enters the game for Michael Carter-Williams", Howard having come in first to shoot two free
throws at 4:00. espn_tables.parse_game nets a batch by each man's last mention (B13); here that leaves six, so
the batch was taken one substitution at a time as listed, "Monk for Howard" sent off a man who was not on, and
the drop by id took off Bacon, who had just come in: his 4 minutes in the box (two shots in the plays) were 0
in NBA Savant's play-by-play counts and in NBA Coaching's stints, and Howard got 4 minutes he did not play.
The batch can now be taken in an order in which every substitution can happen (espn_tables._legal_order), and
is, when the plays that follow show that five better than the one taken as listed (espn_tables._off_actors):
ESPN also lists substitutions that never happened (DenverGame). The fixtures are the games as NBA Savant's ESPN
cache has them.

    python3 pipeline/basketball/tests_b154.py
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
HOWARD, KAMINSKY, OBRYANT, GRAHAM, LAMB = "2384", "2579294", "2581084", "2595231", "6603"
STONE, MCW, BACON, MONK = "6543", "2596108", "3907821", "4066262"


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


class LegalOrder(unittest.TestCase):
    def test_the_charlotte_batch_has_one_order(self):
        on = {KAMINSKY, LAMB, OBRYANT, MCW, GRAHAM}
        subs = [(BACON, LAMB), (MONK, HOWARD), (HOWARD, MCW)]
        self.assertEqual(T._legal_order(on, subs), {BACON, KAMINSKY, OBRYANT, MONK, GRAHAM})

    def test_no_order_works(self):
        # the man going out is on in no order: the batch is left to _one_sub
        self.assertIsNone(T._legal_order({"a", "b", "c", "d", "e"}, [("f", "x"), ("g", "a")]))

    def test_every_legal_order_ends_at_one_five(self):
        # each mention of a man flips him, so the first order found is the answer whatever ESPN's listing
        import itertools
        on = {KAMINSKY, LAMB, OBRYANT, MCW, GRAHAM}
        subs = [(BACON, LAMB), (MONK, HOWARD), (HOWARD, MCW)]
        for order in itertools.permutations(subs):
            self.assertEqual(T._legal_order(on, list(order)), {BACON, KAMINSKY, OBRYANT, MONK, GRAHAM})

    def test_a_man_mentioned_twice_comes_back(self):
        # out and back in at one dead ball: he is on, the man who briefly replaced him is not
        on = {"a", "b", "c", "d", "e"}
        self.assertEqual(T._legal_order(on, [("f", "a"), ("a", "f")]), on)
        self.assertEqual(T._legal_order(on, [("a", "f"), ("f", "a")]), on)    # listed the other way round

    def test_a_man_already_on_cannot_come_in(self):
        self.assertIsNone(T._legal_order({"a", "b", "c", "d", "e"}, [("b", "a")]))

    def test_seven_substitutions_are_searched(self):
        on = {"a", "b", "c", "d", "e"}
        subs = [("f", "a"), ("g", "b"), ("h", "c"), ("a", "f"), ("b", "g"), ("c", "h"), ("i", "d")]
        self.assertEqual(T._legal_order(on, subs), {"a", "b", "c", "i", "e"})

    def test_a_team_not_five_is_left_alone(self):
        self.assertIsNone(T._legal_order({"a", "b", "c", "d"}, [("f", "a")]))

    def test_a_long_batch_is_not_searched(self):
        on = {"a", "b", "c", "d", "e"}
        subs = [("f", "a"), ("a", "f")] * 4
        self.assertIsNone(T._legal_order(on, subs, limit=7))

    def test_the_answer_is_a_new_set(self):
        on = {KAMINSKY, LAMB, OBRYANT, MCW, GRAHAM}
        got = T._legal_order(on, [(BACON, LAMB)])
        self.assertEqual(got, {KAMINSKY, BACON, OBRYANT, MCW, GRAHAM})
        self.assertEqual(on, {KAMINSKY, LAMB, OBRYANT, MCW, GRAHAM})


class CharlotteGame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = fixture("400975399")
        cls.out = T.parse_game(fixture("400975399"))

    def five_at(self, period, clock):
        for s in self.out["stints"]:
            if s.period == period and s.start >= clock > s.end:
                return set(s.on["CHA"])
        return None

    def test_bacon_and_monk_play_the_last_four_minutes(self):
        self.assertEqual(self.five_at(4, 200), {BACON, KAMINSKY, OBRYANT, MONK, GRAHAM})
        self.assertEqual(self.five_at(4, 100), {BACON, STONE, OBRYANT, MONK, GRAHAM})

    def test_seconds_match_the_box(self):
        sec = self.out["seconds"]
        self.assertEqual(sec.get(BACON), 240.0)          # box: 4 minutes
        self.assertEqual(sec.get(MONK), 240.0)           # box: 4 minutes
        box = {p["eid"]: p["min"] for p in self.g["players"]}
        self.assertLessEqual(abs(sec[HOWARD] / 60 - box[HOWARD]), 1.0)   # 29; he had 33 with the bug

    def test_every_shot_charlotte_takes_after_four_minutes_is_by_a_man_on(self):
        for p in self.g["plays"]:
            if p["period"] == 4 and p["team"] == "CHA" and p.get("shooting") and p["clock"] < 240:
                self.assertIn(p["ath"][0], self.five_at(4, p["clock"] + 0.5), p["text"])

    def test_the_play_by_play_count_gives_bacon_the_game(self):
        c = P.season_counts([fixture("400975399")], T.parse_game)
        self.assertEqual(c[BACON]["gp"], 1)
        self.assertEqual(c[BACON]["sec"], 240.0)

    def test_the_same_every_run(self):
        # the set orders of the old one-at-a-time path changed with the hash seed (Nov 2026); this does not
        import subprocess
        code = ("import sys,json,gzip;sys.path[:0]=[%r];import espn_tables as T;"
                "o=T.parse_game(json.load(gzip.open(%r)));print(o['seconds'].get(%r))"
                % (HERE, os.path.join(FIX, "espn-400975399.json.gz"), BACON))
        got = {subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONHASHSEED=str(s)),
                              capture_output=True, text=True).stdout.strip() for s in (1, 2, 3, 4)}
        self.assertEqual(got, {"240.0"})


class DenverGame(unittest.TestCase):
    """DEN at home to NYK, Nov 18 2005 (251118007), 2:46 of the 1st: "Elson for Anthony", "Najera for Elson",
    "Boykins for Johnson", Elson already on. An order exists in which all three can happen (Najera for Elson,
    Elson for Anthony, Boykins for Johnson), but Anthony shoots the two free throws that follow, rebounds and
    fouls before Buckner replaces him at 1:52: "Elson for Anthony" never happened. The five taken as listed
    (with _one_sub's repair) is kept."""
    ANTHONY, ELSON, NAJERA, BOYKINS, CAMBY, MILLER, BUCKNER = "1975", "234", "591", "87", "125", "557", "111"

    @classmethod
    def setUpClass(cls):
        cls.g = fixture("251118007")
        cls.out = T.parse_game(fixture("251118007"))

    def five_at(self, period, clock):
        for s in self.out["stints"]:
            if s.period == period and s.start >= clock > s.end:
                return set(s.on["DEN"])
        return None

    def test_anthony_stays_on_after_the_batch(self):
        self.assertEqual(self.five_at(1, 150), {self.ANTHONY, self.CAMBY, self.MILLER, self.NAJERA, self.BOYKINS})
        self.assertEqual(self.five_at(1, 100), {self.BUCKNER, self.CAMBY, self.MILLER, self.NAJERA, self.BOYKINS})

    def test_the_legal_order_is_there_but_the_plays_refuse_it(self):
        on = {self.ANTHONY, self.CAMBY, self.MILLER, self.ELSON, "398"}
        subs = [(self.ELSON, self.ANTHONY), (self.NAJERA, self.ELSON), (self.BOYKINS, "398")]
        legal = T._legal_order(on, subs)
        self.assertEqual(legal, {self.ELSON, self.CAMBY, self.MILLER, self.NAJERA, self.BOYKINS})
        plays = T.chronological(fixture("251118007"))
        k = max(i for i, p in enumerate(plays) if p["period"] == 1 and int(p["tid"] or 0) == T.SUB_ID and p["clock"] == 166.0) + 1
        rest = [p for p in plays[k:] if p["period"] == 1]
        team_of = {p["eid"]: p["team"] for p in self.g["players"]}
        self.assertEqual(T._off_actors(legal, rest, "DEN", team_of), {self.ANTHONY})
        self.assertEqual(T._off_actors(self.five_at(1, 150), rest, "DEN", team_of), set())

    def test_seconds_match_the_box(self):
        box = {p["eid"]: p["min"] for p in self.g["players"]}
        for e in (self.ANTHONY, self.ELSON, self.BOYKINS):
            self.assertLessEqual(abs(self.out["seconds"][e] / 60 - box[e]), 1.0, e)


class OffActors(unittest.TestCase):
    def play(self, tid, ath, team="CHA"):
        return {"tid": str(tid), "ath": ath, "team": team, "period": 4, "clock": 100.0}

    def test_stops_at_the_teams_next_substitution(self):
        team_of = {"a": "CHA", "b": "CHA", "x": "WAS"}
        rest = [self.play(92, ["a"]), self.play(T.SUB_ID, ["b", "a"]), self.play(92, ["b"])]
        self.assertEqual(T._off_actors({"c"}, rest, "CHA", team_of), {"a"})

    def test_the_other_teams_substitution_does_not_stop_it(self):
        team_of = {"a": "CHA", "x": "WAS", "y": "WAS"}
        rest = [self.play(T.SUB_ID, ["x", "y"], "WAS"), self.play(92, ["a"])]
        self.assertEqual(T._off_actors(set(), rest, "CHA", team_of), {"a"})

    def test_a_bench_technical_is_not_acting(self):
        team_of = {"a": "CHA"}
        for tid in T.BENCH_IDS:
            self.assertEqual(T._off_actors(set(), [self.play(tid, ["a"])], "CHA", team_of), set())

    def test_stops_at_the_end_of_the_period(self):
        team_of = {"a": "CHA"}
        rest = [self.play(sorted(T.END_PERIOD_IDS)[0], []), self.play(92, ["a"])]
        self.assertEqual(T._off_actors(set(), rest, "CHA", team_of), set())

    def test_the_other_teams_men_are_not_counted(self):
        team_of = {"a": "CHA", "x": "WAS"}
        self.assertEqual(T._off_actors(set(), [self.play(92, ["x", "a"])], "CHA", team_of), {"a"})


class BatchFive(unittest.TestCase):
    """espn_tables._batch_five: the legal order only when the plays that follow show it better."""
    def play(self, tid, ath, team="CHA"):
        return {"tid": str(tid), "ath": ath, "team": team, "period": 4, "clock": 100.0}

    def setUp(self):
        self.on = {KAMINSKY, LAMB, OBRYANT, MCW, GRAHAM}
        self.subs = [(BACON, LAMB), (MONK, HOWARD), (HOWARD, MCW)]
        self.team_of = {e: "CHA" for e in (HOWARD, KAMINSKY, OBRYANT, GRAHAM, LAMB, STONE, MCW, BACON, MONK)}
        self.listed = T._batch_five(self.on, self.subs, [], "CHA", self.team_of)     # no plays: as listed
        self.legal = {BACON, KAMINSKY, OBRYANT, MONK, GRAHAM}

    def test_no_plays_keeps_the_listed_five(self):
        self.assertNotEqual(self.listed, self.legal)
        self.assertEqual(len(self.listed), 5)

    def test_a_tie_keeps_the_listed_five(self):
        rest = [self.play(92, [KAMINSKY]), self.play(92, [GRAHAM])]      # both fives have them
        self.assertEqual(T._batch_five(self.on, self.subs, rest, "CHA", self.team_of), self.listed)

    def test_the_plays_choose_the_legal_five(self):
        rest = [self.play(92, [BACON])]
        self.assertEqual(T._batch_five(self.on, self.subs, rest, "CHA", self.team_of), self.legal)

    def test_the_plays_refuse_the_legal_five(self):
        out = (self.listed - self.legal).pop()
        rest = [self.play(92, [out])]
        self.assertEqual(T._batch_five(self.on, self.subs, rest, "CHA", self.team_of), self.listed)


class FloorCheck(unittest.TestCase):
    """The nightly check (espn_tables.floor_gaps, cloud_refresh.floor_gate)."""
    @classmethod
    def setUpClass(cls):
        g = fixture("400975399")
        cls.pg = T.parse_game(g)
        cls.pg["g"] = fixture("400975399")

    def broken(self, **seconds):
        pg = dict(self.pg)
        pg["seconds"] = dict(self.pg["seconds"], **seconds)
        return pg

    def test_the_fixed_game_is_clean(self):
        self.assertEqual(T.floor_gaps(self.pg), [])

    def test_bacon_dropped_is_named(self):
        got = T.floor_gaps(self.broken(**{BACON: 0}))
        self.assertEqual([(x[2], x[4], x[5]) for x in got], [("Dwayne Bacon", 4.0, 0)])
        self.assertEqual(got[0][0], "400975399")

    def test_thirty_seconds_or_more_is_on_the_floor(self):
        self.assertEqual(T.floor_gaps(self.broken(**{BACON: 30.0})), [])
        self.assertEqual(len(T.floor_gaps(self.broken(**{BACON: 29.0}))), 1)

    def test_a_man_the_plays_never_name_is_not_judged(self):
        pg = self.broken(**{BACON: 0})
        pg["g"] = dict(pg["g"], plays=[p for p in pg["g"]["plays"] if BACON not in (p.get("ath") or [])
                                       or int(p.get("tid") or 0) == T.SUB_ID])
        self.assertEqual(T.floor_gaps(pg), [])

    def test_a_bench_technical_does_not_name_him(self):
        pg = self.broken(**{BACON: 0})
        plays = [p for p in pg["g"]["plays"] if BACON not in (p.get("ath") or [])]
        plays.append({"tid": str(sorted(T.BENCH_IDS)[0]), "ath": [BACON], "period": 4, "clock": 10.0, "team": "CHA"})
        pg["g"] = dict(pg["g"], plays=plays)
        self.assertEqual(T.floor_gaps(pg), [])

    def test_under_two_box_minutes_is_not_judged(self):
        pg = self.broken(**{BACON: 0})
        pg["g"] = dict(pg["g"], players=[dict(b, min=1.0) if b["eid"] == BACON else b for b in pg["g"]["players"]])
        self.assertEqual(T.floor_gaps(pg), [])

    def test_the_gate_alarms(self):
        import types
        import cloud_refresh as CR
        said = []
        CR.floor_gate(types.SimpleNamespace(parsed=[self.broken(**{BACON: 0})]), said.append)
        self.assertEqual(len(said), 1)
        self.assertIn("Dwayne Bacon (CHA, ESPN game 400975399, 2018-01-17): 4 min in the box, 0 s", said[0])
        said.clear()
        CR.floor_gate(types.SimpleNamespace(parsed=[self.pg]), said.append)
        self.assertEqual(said, [])
        CR.floor_gate(types.SimpleNamespace(parsed=[{}]), said.append)    # the check itself breaks
        self.assertEqual(len(said), 1)
        self.assertIn("floor check failed", said[0])

    def test_the_gate_runs_in_the_refresh(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        box = src.index("box-score gate: every team-game's player points equal ESPN's final score")
        self.assertIn("floor_gate(tables, alarm)", src[box:box + 300])


if __name__ == "__main__":
    unittest.main(verbosity=1)
