"""B159: a substitution that names a man ESPN's box has not playing.

Found Dec 20 2026 tracing the past-season recount (B43) against the NBA's own game logs: Jerian Grant had 61 games
in 2018-19 by the play-by-play and 60 by the NBA. ORL-MEM, Mar 22 2019 (401071753), 3rd quarter: " enters the
game for Wesley Iwundu" at 4:02 (the man who came in left blank), then "Khem Birch enters the game for Jerian
Grant" at 2:10, with Grant not playing in ESPN's box (and no game for him in the NBA's logs). Read whole, Grant
was the man who came in at 4:02 and played 1.9 minutes; Terrence Ross, 36 minutes in the box, had 33.7. A scan
of every game 2002-03 to 2025-26 on the Mac found 16 such player-games.

espn_tables.parse_game now reads such a substitution as a half (sat_out_blanked: the other man came in or went
out, his partner blank, which B155 settles from the later plays), team by team, where that leaves the team's
men no further from ESPN's box minutes. A man the plays name on anything but a substitution played, whatever
the box says. The fixtures are the games from the Mac's ESPN cache.

    python3 pipeline/basketball/tests_b159.py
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
GRANT, BIRCH, ROSS, IWUNDU, AUGUSTIN = "2531047", "2578240", "6619", "3074797", "3415"      # ORL, 401071753
SWIFT, WRIGHT, BATTIER = "829", "959", "976"                                                # MEM, 250312022
DAVIS = "187"                                                                                # DET, 251203004


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def sub(text, ath, team="ORL", period=3, clock=130.0):
    return {"tid": str(T.SUB_ID), "type": "Substitution", "text": text, "ath": list(ath), "team": team,
            "period": period, "clock": clock}


def play(ath, tid=131, team="ORL"):
    return {"tid": str(tid), "type": "Jump Shot", "text": "", "ath": list(ath), "team": team, "period": 3, "clock": 100.0}


BOX = [{"eid": "a", "team": "ORL", "dnp": False}, {"eid": "b", "team": "ORL", "dnp": True},
       {"eid": "c", "team": "ORL", "dnp": False}, {"eid": "d", "team": "ORL", "dnp": True}]


class SatOutBlanked(unittest.TestCase):
    def test_in_for_a_man_who_did_not_play_is_a_half_in(self):
        plays, found = T.sat_out_blanked([sub("A enters the game for B", ["a", "b"])], BOX, {"ORL"})
        self.assertEqual(found, {"ORL"})
        self.assertEqual(plays[0]["ath"], ["a"])
        self.assertEqual(T.half_sub(plays[0]), ("in", "a"))
        self.assertEqual(T.sub_pair(plays[0], ["a"]), ("a", None))

    def test_a_man_who_did_not_play_coming_in_is_a_half_out(self):
        plays, _ = T.sat_out_blanked([sub("B enters the game for C", ["b", "c"])], BOX, {"ORL"})
        self.assertEqual(T.half_sub(plays[0]), ("out", "c"))
        self.assertEqual(T.sub_pair(plays[0], ["c"]), (None, "c"))

    def test_only_the_teams_asked(self):
        p = sub("A enters the game for B", ["a", "b"])
        plays, found = T.sat_out_blanked([p], BOX, set())
        self.assertEqual(found, {"ORL"})
        self.assertIs(plays[0], p)

    def test_a_man_the_plays_name_played(self):
        p = sub("A enters the game for B", ["a", "b"])
        plays, found = T.sat_out_blanked([p, play(["b"])], BOX, {"ORL"})
        self.assertEqual(found, set())
        self.assertIs(plays[0], p)

    def test_a_bench_play_is_not_playing(self):
        bench = next(iter(T.BENCH_IDS))
        plays, found = T.sat_out_blanked([sub("A enters the game for B", ["a", "b"]), play(["b"], tid=bench)], BOX, {"ORL"})
        self.assertEqual(found, {"ORL"})
        self.assertEqual(plays[0]["ath"], ["a"])

    def test_both_men_not_playing_is_left(self):
        p = sub("B enters the game for D", ["b", "d"])
        plays, found = T.sat_out_blanked([p], BOX, {"ORL"})
        self.assertEqual(found, set())
        self.assertIs(plays[0], p)

    def test_the_original_play_is_not_changed(self):
        p = sub("A enters the game for B", ["a", "b"])
        T.sat_out_blanked([p], BOX, {"ORL"})
        self.assertEqual(p["ath"], ["a", "b"])
        self.assertNotIn("half", p)


class Grant(unittest.TestCase):
    """ORL-MEM, Mar 22 2019: the box has Grant not playing; the reading as a half puts ORL's men closer to it."""

    @classmethod
    def setUpClass(cls):
        cls.g = fixture("401071753")
        cls.pg = T.parse_game(cls.g)
        cls.raw = T._parse(cls.g)
        cls.box = {b["eid"]: b["min"] for b in cls.g["players"]}

    def err(self, pg, team="ORL"):
        return sum(abs(pg["seconds"].get(e, 0) / 60 - (b["min"] or 0)) for b in self.g["players"] if b["team"] == team
                   for e in [b["eid"]])

    def test_old_reading_put_him_on(self):
        self.assertAlmostEqual(self.raw["seconds"].get(GRANT, 0), 112, delta=1)
        self.assertEqual(self.raw["sat_teams"], {"ORL"})

    def test_he_is_off(self):
        self.assertEqual(self.pg["seconds"].get(GRANT, 0), 0)
        self.assertEqual(self.pg["sat_out"], ["ORL"])
        self.assertFalse([s for s in self.pg["stints"] if GRANT in s.on.get("ORL", ()) and s.seconds > 0])

    def test_ross_comes_to_his_box(self):
        self.assertAlmostEqual(self.raw["seconds"][ROSS] / 60, 33.7, delta=0.1)
        self.assertAlmostEqual(self.pg["seconds"][ROSS] / 60, 35.6, delta=0.1)
        self.assertEqual(self.box[ROSS], 36.0)

    def test_team_closer_to_the_box(self):
        self.assertLess(self.err(self.pg), self.err(self.raw) - 3)

    def test_every_five_is_five(self):
        for s in self.pg["stints"]:
            if s.seconds > 0:
                self.assertEqual(len(s.on["ORL"]), 5, (s.period, s.start, sorted(s.on["ORL"])))

    def test_no_check_left(self):
        pg = dict(self.pg, g=self.g)
        self.assertEqual(T.sat_gaps(pg), [])
        self.assertEqual(T.sat_gaps(dict(self.raw, g=self.g)), [("401071753", "2019-03-22", "Jerian Grant", "ORL", 112)])

    def test_memphis_unchanged(self):
        for e, b in ((b["eid"], b) for b in self.g["players"] if b["team"] == "MEM"):
            self.assertEqual(self.pg["seconds"].get(e, 0), self.raw["seconds"].get(e, 0), b["name"])


class TheBoxDecides(unittest.TestCase):
    def test_no_box_minutes_no_reading(self):
        g = fixture("401071753")
        for b in g["players"]:
            if b["team"] == "ORL":
                b["min"] = 0.0
        pg = T.parse_game(g)
        self.assertEqual(pg["sat_out"], [])
        self.assertAlmostEqual(pg["seconds"].get(GRANT, 0), 112, delta=1)

    def test_a_reading_that_leaves_more_plays_off_the_floor_is_not_made(self):
        real = T._parse

        def worse(g, fixes=frozenset(), sat=frozenset()):
            pg = real(g, fixes, sat)
            if sat:
                pg["offacts"] = dict(pg["offacts"], ORL=100)
            return pg
        T._parse = worse
        try:
            pg = T.parse_game(fixture("401071753"))
        finally:
            T._parse = real
        self.assertEqual(pg["sat_out"], [])
        self.assertAlmostEqual(pg["seconds"].get(GRANT, 0), 112, delta=1)

    def test_a_reading_further_from_the_box_is_not_made(self):
        real = T._parse

        def worse(g, fixes=frozenset(), sat=frozenset()):
            pg = real(g, fixes, sat)
            if sat:
                pg["seconds"] = dict(pg["seconds"], **{ROSS: 0})
            return pg
        T._parse = worse
        try:
            pg = T.parse_game(fixture("401071753"))
        finally:
            T._parse = real
        self.assertEqual(pg["sat_out"], [])

    def test_repairs_keep_the_reading(self):
        """DET, Dec 3 2005 (Dale Davis not playing in the box): a B158 repair is tried on the reading kept. Read as a
        half, the game offers none, so the plain reading's one is offered to it."""
        real, calls = T._parse, []
        g = fixture("251203004")
        offered = real(g)["cands"]
        self.assertEqual(len(offered), 1)

        def spy(g, fixes=frozenset(), sat=frozenset()):
            calls.append((frozenset(fixes), frozenset(sat)))
            pg = real(g, fixes, sat)
            if sat and not fixes:
                pg["cands"] = list(offered)
            return pg
        T._parse = spy
        try:
            pg = T.parse_game(g)
        finally:
            T._parse = real
        self.assertEqual(pg["sat_out"], ["DET"])
        tried = [c for c in calls if c[0]]
        self.assertTrue(tried)
        self.assertTrue(all(s == {"DET"} for _, s in tried), tried)
        self.assertEqual(pg["seconds"].get(DAVIS, 0), 0)

    def test_a_game_without_one_is_as_before(self):
        g = fixture("401937109")
        pg, raw = T.parse_game(g), T._parse(g)
        self.assertEqual(raw["sat_teams"], set())
        self.assertEqual(pg["sat_out"], [])


class SwiftKept(unittest.TestCase):
    """POR-MEM, Mar 12 2005: "Lorenzen Wright enters the game for Stromile Swift", Swift not playing in the box. Read
    as a half, the plays settle the man who went out wrongly (Wright 32.2 of 39, Battier 41 of 36): the box keeps
    the old reading, and the nightly check names him."""

    @classmethod
    def setUpClass(cls):
        cls.g = fixture("250312022")
        cls.pg = T.parse_game(cls.g)

    def test_old_reading_kept(self):
        self.assertEqual(self.pg["sat_out"], [])
        self.assertAlmostEqual(self.pg["seconds"][SWIFT], 41, delta=1)
        self.assertAlmostEqual(self.pg["seconds"][WRIGHT] / 60, 38.3, delta=0.1)

    def test_the_half_reading_was_worse(self):
        half = T._parse(self.g, sat={"MEM"})
        self.assertAlmostEqual(half["seconds"][BATTIER] / 60, 41.0, delta=0.1)

    def test_check_names_him(self):
        self.assertEqual(T.sat_gaps(dict(self.pg, g=self.g)), [("250312022", "2005-03-12", "Stromile Swift", "MEM", 41)])


class SatGaps(unittest.TestCase):
    G = {"gid": "1", "date": "2026-01-01", "home": "T", "away": "U",
         "players": [{"eid": "x", "team": "T", "dnp": True, "name": "X", "min": 0.0},
                     {"eid": "y", "team": "T", "dnp": False, "name": "Y", "min": 10.0},
                     {"eid": "z", "team": "T", "dnp": True, "name": "Z", "min": 0.0},
                     {"eid": "w", "team": "T", "dnp": True, "name": "W", "min": 0.0}],
         "plays": [{"tid": "131", "ath": ["z"], "period": 1, "clock": 100.0, "team": "T", "text": ""},
                   {"tid": str(T.SUB_ID), "ath": ["y", "x"], "period": 1, "clock": 90.0, "team": "T", "text": ""}]}

    def test_only_a_man_not_playing_and_not_named(self):
        pg = {"g": self.G, "seconds": {"x": 5, "y": 600, "z": 300}}
        self.assertEqual(T.sat_gaps(pg), [("1", "2026-01-01", "X", "T", 5)])

    def test_off_the_floor_is_fine(self):
        self.assertEqual(T.sat_gaps({"g": self.G, "seconds": {"y": 600}}), [])


class Gate(unittest.TestCase):
    def setUp(self):
        import cloud_refresh as R
        self.R = R
        self.alarms = []

    def tables(self, *pgs):
        return type("Tables", (), {"parsed": list(pgs)})()

    def test_alarms_on_a_man_not_playing_on_the_floor(self):
        g = fixture("250312022")
        self.R.sat_gate(self.tables(dict(T.parse_game(g), g=g)), self.alarms.append)
        self.assertEqual(len(self.alarms), 1)
        self.assertIn("Stromile Swift (MEM, ESPN game 250312022, 2005-03-12): 41 s", self.alarms[0])

    def test_quiet_when_none(self):
        g = fixture("401071753")
        self.R.sat_gate(self.tables(dict(T.parse_game(g), g=g)), self.alarms.append)
        self.assertEqual(self.alarms, [])

    def test_a_broken_check_is_an_alarm(self):
        self.R.sat_gate(self.tables({"g": None}), self.alarms.append)
        self.assertEqual(len(self.alarms), 1)
        self.assertIn("did-not-play check failed", self.alarms[0])

    def test_wired_into_the_refresh(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        self.assertIn("    sat_gate(tables, alarm)\n", src)


if __name__ == "__main__":
    unittest.main()
