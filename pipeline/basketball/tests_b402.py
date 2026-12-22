"""B402 (Dec 2026): a double technical is one ESPN play (type 30) naming both men, and was counted for neither: Dillon Brooks'
2025-26 read 16 where ESPN's own season total has 20 (16 + 4 doubles). Hanging on the rim (33) was counted as a flagrant and a
personal foul, a flagrant 2 (31) as neither, a taunting technical (27) as nothing, and foul trouble missed the second man of a
double personal foul and the clear-path, away-from-the-play and inbound fouls. Real games from the ESPN cache.

    python3 pipeline/basketball/tests_b402.py
"""
import contextlib
import copy
import gzip
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]

import espn_tables as T  # noqa: E402
import ext_config as XC  # noqa: E402
import ext_pbp as P  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def by_name(g):
    c, nm = P.game_counts(g, T.parse_game(g)), {p["eid"]: p["name"] for p in g["players"]}
    return {nm[a]: v for a, v in c.items() if a in nm}


class DoubleTechnicals(unittest.TestCase):
    def test_one_on_each_man(self):
        c = by_name(fixture("401909327"))           # "Double technical foul: Ausar Thompson and Myles Turner", Nov 27 2026
        self.assertEqual((c["Ausar Thompson"]["tech"], c["Myles Turner"]["tech"]), (1, 1))
        c = by_name(fixture("230427002"))           # the older wording: "Paul Pierce Double Technical Foul. Jamaal Tinsley gains possession."
        self.assertGreaterEqual(min(c["Paul Pierce"]["tech"], c["Jamaal Tinsley"]["tech"]), 1)

    def test_a_name_missing_or_not_in_the_box_counts_for_the_other_alone(self):
        g = fixture("401909327")
        p = next(p for p in g["plays"] if str(p["tid"]) == "30")
        for second in ([], ["999999"]):             # "D'Angelo Russell and ", and a coach's id: both happen
            h = copy.deepcopy(g)
            next(q for q in h["plays"] if q["pid"] == p["pid"])["ath"] = p["ath"][:1] + second
            c = P.game_counts(h, T.parse_game(h))
            self.assertEqual(c[p["ath"][0]]["tech"], 1)
            self.assertFalse(c.get("999999", {}).get("tech"))
            self.assertFalse(c[p["ath"][1]].get("tech"))


class HangingAndFlagrants(unittest.TestCase):
    def as_type(self, tid):
        g = fixture("401071433")                    # "Jaren Jackson Jr. hanging techfoul", Jan 30 2019
        next(p for p in g["plays"] if str(p["tid"]) == "33")["tid"] = tid
        return by_name(g)["Jaren Jackson Jr."]

    def test_hanging_on_the_rim_is_counted_apart(self):
        c = self.as_type("33")
        self.assertEqual((c["hang"], c.get("flag", 0), c.get("tech", 0)), (1, 0, 0))

    def test_flagrant_one_and_two(self):
        for t in ("31", "32"):
            c = self.as_type(t)
            self.assertEqual((c.get("hang", 0), c["flag"]), (0, 1), t)

    def test_a_taunting_technical_is_a_technical(self):
        c = by_name(fixture("400278184"))["Quincy Acy"]           # Jan 2 2013; ESPN's totals have them (Stephenson 2013-14: 14 = 8 + 4 + 2)
        self.assertEqual(c["tech"], 1)

    def test_the_words(self):
        m = XC.BY_KEY["tech"]
        self.assertIn("double technical", m["what"])
        self.assertIn("hanging on the rim", m["formula"])


class PersonalFouls(unittest.TestCase):
    """Every man's personal fouls in the plays are the box score's."""

    def test_whole_games(self):
        for gid, why in (("240115026", "double personal foul, Raja Bell and Eddie Jones"), ("400974437", "inbound foul"),
                         ("400278184", "taunting technical, not a personal"), ("401909327", "double technical, not a personal")):
            g = fixture(gid)
            c = P.game_counts(g, T.parse_game(g))
            self.assertEqual({p["name"]: c[p["eid"]].get("pf", 0) for p in g["players"]}, {p["name"]: p["pf"] or 0 for p in g["players"]}, why)

    def test_each_kind(self):
        for tid, charged in ((31, 1), (32, 1), (37, 1), (38, 1), (39, 1), (40, 1), (41, 1), (46, 1), (257, 1), (33, 0), (27, 0), (29, 0), (34, 0),
                             (35, 0), (48, 0)):
            g = fixture("401071433")
            before = by_name(g)["Jaren Jackson Jr."]["pf"]        # hanging (33) in the feed: not in it
            next(p for p in g["plays"] if str(p["tid"]) == "33")["tid"] = str(tid)
            self.assertEqual(by_name(g)["Jaren Jackson Jr."]["pf"] - before, charged, tid)


class Recount(unittest.TestCase):
    """tools/recount_pbp.py on a cache of one real game."""

    def run_it(self, seed_change=None, *flags):
        import espn_history as H
        import recount_pbp as RP
        from unittest import mock
        g = fixture("401909327")
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as said:
            os.makedirs(os.path.join(d, "2026-27", "games"))
            os.makedirs(os.path.join(d, "seed"))
            shutil.copy(os.path.join(FIX, "espn-401909327.json.gz"), os.path.join(d, "2026-27", "games", "401909327.json.gz"))
            json.dump({"401909327": [g["date"][:10], 2, g["home"], g["away"]]}, open(os.path.join(d, "2026-27", "index.json"), "w"))
            men = [{"id": int(p["eid"]), "name": p["name"], "team": p["team"], "m": {}} for p in g["players"]]
            json.dump({"data": {"2026-27": {"players": men}}}, open(os.path.join(d, "savant-data.json"), "w"))
            with mock.patch.object(H, "PUBLIC", d), mock.patch.object(RP, "SEED", os.path.join(d, "seed")), \
                 mock.patch.object(RP.S, "_get", None), mock.patch.object(RP.S, "season_dates", lambda s: (None, RP.dt.date(2026, 11, 30))):
                want = {}
                for eid, v in P.season_counts([copy.deepcopy(g)], T.parse_game).items():
                    want[eid] = dict(v)
                seed = copy.deepcopy(want)
                if seed_change:
                    seed_change(seed)
                json.dump(seed, open(os.path.join(d, "seed", "2026-27.json"), "w"))
                code = RP.main([d, os.path.join(d, "out"), "2026-27", *flags])
                got = json.load(open(os.path.join(d, "out", "2026-27.json")))
                left = json.load(open(os.path.join(d, "seed", "2026-27.json")))
            return code, got, want, left == seed, said.getvalue()

    def test_same_counts_as_the_season_loop(self):
        code, got, want, _, said = self.run_it()
        self.assertEqual(code, 0)
        self.assertGreater(len(got), 15)
        for k, v in got.items():
            self.assertEqual({a: b for a, b in v.items() if b}, want[k])
        self.assertIn("men moved: none", said)
        self.assertIn("personal fouls 39 in the plays, 39 in the box, the same for 26 of 26 men (0 games' box has none)", said)

    def test_only_the_expected_counters_may_move(self):
        def no_tech(seed):
            for v in seed.values():
                v.pop("tech", None)

        def no_starts(seed):
            for v in seed.values():
                v.pop("starts", None)
        self.assertEqual(self.run_it(no_tech, "--expect", "tech")[0], 0)
        code, _, _, untouched, said = self.run_it(no_starts, "--expect", "tech", "--into-seed")
        self.assertEqual((code, untouched), (1, True))
        self.assertIn("something else moved", said)


if __name__ == "__main__":
    unittest.main()
