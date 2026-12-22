"""B158: substitutions ESPN logged that never happened, and one it never logged.

Found by cloud_refresh.minutes_gate (B156) on its first night, Dec 19 2026: 12 player-games in three games of
2026-27 whose stint minutes missed ESPN's box by 3 to 10 minutes, the same before and after #222 and #223.
  * IND at WAS, Dec 10 2026 (401937109), 12:00 of the 4th: "Anthony Davis enters the game for Kyshawn George"
    and "Tre Johnson enters the game for Khris Middleton"; George plays on, Middleton is taken out at 8:39,
    Davis and Johnson are brought in at 8:06 and 6:59. B156's rule left it, because Middleton is next named
    only after a Pacers substitution at 9:28: Davis 36.5 stint minutes against the box's 33, George 30 of 36.
  * PHX at DET, Dec 16 2026 (401910119), 9:59 of the 1st: three Phoenix substitutions that happen again later,
    their men taken off playing on (Dejounte Murray 20.2 of 25, Jamaree Bouyea 27.8 of 23).
  * LAC at MIA, Dec 18 2026 (401910134): Myron Gardner plays from 8:28 of the 2nd with no substitution bringing
    him in, and "Bam Adebayo enters the game for Myron Gardner" at 2:36 took off Klay Thompson instead. Bobby
    Portis, last seen at 9:51, was 24.1 of 14; Gardner 5.8 of 13.

espn_tables.parse_game now makes the repairs the plays allow (the loose reading of B156's rule; a man who acts
while off came in for the one man of the five the later plays do not show on) when ESPN's box minutes confirm
them. The fixtures are the games as the cloud refresh fetched them.

    python3 pipeline/basketball/tests_b158.py
"""
import gzip
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_tables as T  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")
DAVIS, GEORGE, MIDDLETON, JOHNSON, YOUNG = "6583", "5174563", "6609", "5238230", "4277905"       # WAS, 401937109
BRIDGES, MALUACH, MURRAY, IGHODARO, DUNN, BOUYEA = "4066383", "5203685", "3907497", "4601023", "4888725", "4280245"
ROBINSON, LANIER = "3157465", "4700852"                                                       # DET, 401910119
PORTIS, GARDNER, THOMPSON, ADEBAYO = "3064482", "4431772", "6475", "4066261"                    # MIA, 401910134


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def minutes(pg, eid):
    return pg["seconds"].get(eid, 0) / 60


def box(g):
    return {b["eid"]: b["min"] for b in g["players"]}


def sub(text, ath, team="BOS", clock=80.0, tid="584"):
    return {"tid": tid, "text": text, "ath": ath, "team": team, "clock": clock, "period": 1}


def play(ath, team="BOS", tid="92", clock=70.0):
    return {"tid": tid, "text": "shot", "ath": ath, "team": team, "clock": clock, "period": 1}


TEAM = {a: "BOS" for a in "123456789"}
TEAM.update({a: "NYK" for a in "ABCDEFG"})


def ordered(plays):
    return {id(p): i for i, p in enumerate(plays)}


class Washington(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = fixture("401937109")
        cls.pg = T.parse_game(fixture("401937109"))
        cls.raw = T._parse(fixture("401937109"))

    def test_the_fourth_quarter_batch_is_undone(self):
        self.assertEqual([k[0] for k in self.pg["repairs"]], ["loose"])
        self.assertEqual(self.pg["repairs"][0][2], "WAS")

    def test_minutes_match_the_box(self):
        b = box(self.g)
        for eid in (DAVIS, GEORGE, MIDDLETON, JOHNSON):
            self.assertLess(abs(minutes(self.pg, eid) - b[eid]), 1.0, eid)
        self.assertGreater(minutes(self.raw, DAVIS) - b[DAVIS], 3)          # as main had it

    def test_george_and_middleton_start_the_fourth(self):
        s = next(s for s in self.pg["stints"] if s.period == 4 and s.start == 720.0 and s.seconds > 0)
        self.assertIn(GEORGE, s.on["WAS"])
        self.assertIn(MIDDLETON, s.on["WAS"])
        self.assertNotIn(DAVIS, s.on["WAS"])
        self.assertNotIn(JOHNSON, s.on["WAS"])

    def test_no_play_by_a_man_off_the_floor(self):
        self.assertGreater(self.raw["offacts"].get("WAS", 0), 0)
        self.assertEqual(self.pg["offacts"].get("WAS", 0), 0)

    def test_the_minutes_check_is_quiet(self):
        self.assertEqual(T.minutes_gaps(dict(self.pg, g=self.g)), [])
        self.assertTrue(T.minutes_gaps(dict(self.raw, g=self.g)))


class Phoenix(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = fixture("401910119")
        cls.pg = T.parse_game(fixture("401910119"))

    def test_the_early_batch_is_undone(self):
        self.assertEqual([(k[0], k[2]) for k in self.pg["repairs"]], [("loose", "PHX")])

    def test_minutes_match_the_box(self):
        b = box(self.g)
        for eid in (BRIDGES, MALUACH, MURRAY, IGHODARO, DUNN, BOUYEA):
            self.assertLess(abs(minutes(self.pg, eid) - b[eid]), 1.0, eid)

    def test_detroit_keeps_b156s_repair(self):
        self.assertAlmostEqual(minutes(self.pg, ROBINSON), 29.8, delta=0.15)
        self.assertAlmostEqual(minutes(self.pg, LANIER), 22.9, delta=0.15)

    def test_the_minutes_check_is_quiet(self):
        self.assertEqual(T.minutes_gaps(dict(self.pg, g=self.g)), [])


class Miami(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = fixture("401910134")
        cls.pg = T.parse_game(fixture("401910134"))
        cls.raw = T._parse(fixture("401910134"))

    def test_gardner_came_in_for_portis_at_the_clippers_timeout(self):
        self.assertEqual([k[0] for k in self.pg["repairs"]], ["entry"])
        _, at, period, clock, team, tin, tout = self.pg["repairs"][0]
        self.assertEqual((period, clock, team, tin, tout), (2, 532.0, "MIA", GARDNER, PORTIS))

    def test_minutes_match_the_box(self):
        b = box(self.g)
        for eid in (PORTIS, GARDNER, THOMPSON):
            self.assertLess(abs(minutes(self.pg, eid) - b[eid]), 1.3, eid)
        self.assertAlmostEqual(minutes(self.raw, PORTIS), 24.1, delta=0.1)          # as main had it
        self.assertAlmostEqual(minutes(self.raw, GARDNER), 5.8, delta=0.1)

    def test_the_fives_in_the_second_quarter(self):
        for s in self.pg["stints"]:
            if s.period == 2 and s.seconds > 0 and 156.0 <= s.end and s.start <= 532.0:
                self.assertIn(GARDNER, s.on["MIA"], (s.start, s.end))
                self.assertNotIn(PORTIS, s.on["MIA"], (s.start, s.end))
            if s.period == 2 and s.seconds > 0 and s.start <= 156.0:
                self.assertIn(THOMPSON, s.on["MIA"], (s.start, s.end))       # Adebayo came in for Gardner
                self.assertIn(ADEBAYO, s.on["MIA"], (s.start, s.end))

    def test_the_clippers_next_shot_is_against_gardner(self):
        i = next(i for i, s in enumerate(self.pg["shots"]) if s["period"] == 2 and s["clock"] == 510.0)
        s = next(s for s in self.pg["stints"] if i in s.shots)
        self.assertIn(GARDNER, s.on["MIA"])
        self.assertEqual(s.start, 532.0)

    def test_the_inserted_substitution_is_not_in_the_game(self):
        g = fixture("401910134")
        n = len(g["plays"])
        T.parse_game(g)
        self.assertEqual(len(g["plays"]), n)
        self.assertFalse(any(p.get("unlogged") for p in T.chronological(g)))

    def test_no_play_by_a_man_off_the_floor(self):
        self.assertEqual(self.pg["offacts"].get("MIA", 0), 0)
        self.assertGreaterEqual(self.raw["offacts"].get("MIA", 0), 9)

    def test_the_minutes_check_is_quiet(self):
        self.assertEqual(T.minutes_gaps(dict(self.pg, g=self.g)), [])

    def test_same_answer_twice(self):
        again = T.parse_game(fixture("401910134"))
        self.assertEqual(again["seconds"], self.pg["seconds"])
        self.assertEqual(again["repairs"], self.pg["repairs"])


class TheBoxDecides(unittest.TestCase):
    def test_a_repair_the_box_does_not_back_is_not_made(self):
        g = fixture("401910134")
        for b in g["players"]:
            if b["eid"] == PORTIS:
                b["min"] = 24.0
            if b["eid"] == GARDNER:
                b["min"] = 6.0
        pg = T.parse_game(g)
        self.assertEqual(pg["repairs"], [])
        self.assertAlmostEqual(minutes(pg, PORTIS), 24.1, delta=0.1)

    def test_the_loose_reading_the_box_does_not_back_is_not_made(self):
        g = fixture("401937109")
        for b in g["players"]:
            b["min"] = {DAVIS: 36.0, GEORGE: 30.0, MIDDLETON: 12.0, JOHNSON: 25.0}.get(b["eid"], b["min"])
        pg = T.parse_game(g)
        self.assertEqual(pg["repairs"], [])
        self.assertAlmostEqual(minutes(pg, DAVIS), 36.5, delta=0.1)

    def test_the_margin_is_asked(self):
        keep = T.REPAIR_MARGIN
        T.REPAIR_MARGIN = 100.0
        try:
            self.assertEqual(T.parse_game(fixture("401910134"))["repairs"], [])
        finally:
            T.REPAIR_MARGIN = keep

    def test_a_repair_that_leaves_more_plays_off_the_floor_is_not_made(self):
        real = T._parse

        def worse(g, fixes=frozenset(), sat=frozenset()):
            pg = real(g, fixes, sat)
            if fixes:
                pg["offacts"] = dict(pg["offacts"], MIA=100)
            return pg
        T._parse = worse
        try:
            self.assertEqual(T.parse_game(fixture("401910134"))["repairs"], [])
        finally:
            T._parse = real

    def test_b156s_own_undo_is_not_offered_again(self):
        cands = T._parse(fixture("401909327"))["cands"]
        self.assertFalse([c for c in cands if c[0] == "loose" and c[2] == "MIL"])

    def test_no_box_minutes_no_repairs(self):
        g = fixture("401910134")
        for b in g["players"]:
            b["min"] = None
        pg = T.parse_game(g)
        self.assertEqual(pg["repairs"], [])
        self.assertEqual(pg["seconds"], T._parse(fixture("401910134"))["seconds"])

    def test_a_game_with_nothing_to_repair_is_as_parsed(self):
        g = fixture("401909289")
        a, b = T.parse_game(g), T._parse(fixture("401909289"))
        self.assertEqual(a["repairs"], [])
        self.assertEqual(a["seconds"], b["seconds"])
        self.assertNotIn("cands", a)

    def test_the_margin(self):
        self.assertEqual(T.REPAIR_MARGIN, 1.0)


class LooseReading(unittest.TestCase):
    """_undo_contradicted(tight=False): the man taken off may be seen on after a later dead ball."""
    rest = [play(["1"]), sub("A enters the game for B", ["A", "B"], team="NYK", clock=60.0),
            play(["2"], clock=50.0), sub("6 enters the game for 3", ["6", "3"], clock=40.0)]

    def test_tight_leaves_it(self):
        five, last = {"1", "2", "4", "5", "6"}, {"6": "in", "3": "out"}
        self.assertEqual(T._undo_contradicted(five, last, self.rest, "BOS", TEAM), five)

    def test_loose_undoes_it(self):
        five, last = {"1", "2", "4", "5", "6"}, {"6": "in", "3": "out"}
        self.assertEqual(T._undo_contradicted(five, last, self.rest, "BOS", TEAM, tight=False),
                         {"1", "2", "3", "4", "5"})


class LooseFive(unittest.TestCase):
    """_loose_five: offered only where B156's tight reading leaves the batch as logged."""
    def test_a_tight_undo_stands(self):
        rest = [play(["3"], clock=60.0), sub("6 enters the game for 1", ["6", "1"], clock=40.0)]
        five, last = {"1", "2", "4", "5", "6"}, {"6": "in", "3": "out"}
        self.assertEqual(T._undo_contradicted(five, last, rest, "BOS", TEAM), {"1", "2", "3", "4", "5"})
        self.assertIsNone(T._loose_five(five, last, rest, "BOS", TEAM))

    def test_nothing_contradicted_nothing_offered(self):
        rest = [play(["6"], clock=60.0), play(["1"], clock=50.0)]
        self.assertIsNone(T._loose_five({"1", "2", "4", "5", "6"}, {"6": "in", "3": "out"}, rest, "BOS", TEAM))

    def test_the_loose_reading_is_offered(self):
        five, last = {"1", "2", "4", "5", "6"}, {"6": "in", "3": "out"}
        self.assertEqual(T._loose_five(five, last, LooseReading.rest, "BOS", TEAM), {"1", "2", "3", "4", "5"})


class NightlyLine(unittest.TestCase):
    def test_the_minutes_check_says_what_was_repaired(self):
        import contextlib
        import io
        import types
        import cloud_refresh as CR
        pg = T.parse_game(fixture("401910134"))
        pg["g"] = fixture("401910134")
        said, out = [], io.StringIO()
        with contextlib.redirect_stdout(out):
            CR.minutes_gate(types.SimpleNamespace(parsed=[pg]), said.append)
        self.assertEqual(said, [])
        self.assertIn("read again where ESPN's box agrees (B158): 1 in 1 game(s)", out.getvalue())
        self.assertIn("within 3 of ESPN's box (1 games)", out.getvalue())


class EntryCandidate(unittest.TestCase):
    """_entry_candidate on a made-up period: the five is 1-5, and 6 acts at 70.0 while off."""
    FIVE = {"1", "2", "3", "4", "5"}

    def cand(self, plays, at):
        return T._entry_candidate(plays, at, "6", "BOS", self.FIVE, TEAM, ordered(plays))

    def period(self, before, after):
        return before + [play(["6"], clock=70.0)] + after

    def test_the_one_man_not_seen_on_went_out_at_the_last_dead_ball(self):
        before = [play(["5"], clock=100.0), sub("A enters the game for B", ["A", "B"], team="NYK", clock=95.0),
                  sub("C enters the game for D", ["C", "D"], team="NYK", clock=90.0)]
        after = [play(["1"], clock=60.0), play(["2", "3"], clock=50.0), play(["4"], clock=45.0),
                 sub("7 enters the game for 6", ["7", "6"], clock=40.0)]
        p = self.period(before, after)
        self.assertEqual(self.cand(p, 3), ("entry", 3, 1, 90.0, "BOS", "6", "5"))

    def test_not_before_he_last_went_out(self):
        before = [play(["5"], clock=105.0), sub("A enters the game for B", ["A", "B"], team="NYK", clock=100.0),
                  sub("7 enters the game for 6", ["7", "6"], clock=95.0)]
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0), play(["6"], clock=45.0)]
        p = self.period(before, after)
        self.assertEqual(self.cand(p, 3), ("entry", 3, 1, 70.0, "BOS", "6", "5"))

    def test_a_timeout_is_a_dead_ball_too(self):
        before = [play(["5"], clock=100.0), {"tid": "16", "text": "Celtics Full timeout", "ath": [], "team": "BOS",
                                             "clock": 85.0, "period": 1}]
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0), play(["6"], clock=45.0)]
        p = self.period(before, after)
        self.assertEqual(self.cand(p, 2), ("entry", 2, 1, 85.0, "BOS", "6", "5"))

    def test_no_dead_ball_since_he_was_seen_means_now(self):
        before = [sub("A enters the game for B", ["A", "B"], team="NYK", clock=110.0), play(["5"], clock=100.0)]
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0), play(["6"], clock=45.0)]
        p = self.period(before, after)
        self.assertEqual(self.cand(p, 2), ("entry", 2, 1, 70.0, "BOS", "6", "5"))

    def test_two_men_not_seen_on_is_not_settled(self):
        after = [play(["1", "2"], clock=60.0), play(["3"], clock=50.0), play(["6"], clock=45.0)]
        self.assertIsNone(self.cand(self.period([], after), 0))

    def test_a_lone_play_is_not_enough(self):
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0)]
        self.assertIsNone(self.cand(self.period([], after), 0))

    def test_one_play_and_then_taken_out_is(self):
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0),
                 sub("7 enters the game for 6", ["7", "6"], clock=40.0)]
        self.assertIsNotNone(self.cand(self.period([], after), 0))

    def test_brought_in_later_is_not_settled(self):
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0), play(["6"], clock=48.0),
                 sub("6 enters the game for 7", ["6", "7"], clock=40.0)]
        self.assertIsNone(self.cand(self.period([], after), 0))

    def test_a_bench_technical_is_not_a_mention(self):
        before = [play(["5"], clock=100.0), sub("A enters the game for B", ["A", "B"], team="NYK", clock=90.0),
                  play(["5"], tid="35", clock=80.0)]
        after = [play(["1", "2"], clock=60.0), play(["3", "4"], clock=50.0), play(["6"], clock=45.0)]
        p = self.period(before, after)
        self.assertEqual(self.cand(p, 3), ("entry", 2, 1, 90.0, "BOS", "6", "5"))


if __name__ == "__main__":
    unittest.main(verbosity=1)
