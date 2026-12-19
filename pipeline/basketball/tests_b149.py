"""B149: the with/without build read the final score from the last play ESPN lists.

NBA Coaching Savant's With/Without panel sets each man's counts by ESPN's box score, but only where the box
adds up to the game's final score (a blank box, all zeros, does not). It read the final from the last play in
ESPN's list, and ESPN appends late corrections after "End of Game": in 1,666 of the 31,305 cached games the
last play listed is not the final, and 1,414 of them (55 of 2026-27's 410) were taken for blank boxes and left
unreconciled. withwithout.adds_up reads the final three ways, the last listed score, the highest, and the
plays' own points (the stints', as gamefile counts them, for a running score that itself ends off the box);
any within 2 of the box. The gate (build_season) stops the build, before a file is written, when a box that
matches ESPN's scoreboard final, a reading the plays have no part in, was still not trusted.

The fixtures are five games as NBA Savant's ESPN cache has them:
  401937101  OKC v LAL, Dec 6 2026: final 113-117, then a block and a rebound at 8:52 of the 4th, 94-91
  401070968  DET v PHX, Nov 25 2018: final 118-107, then two plays of the 1st, 13-16 (also a B148 game)
  240115026  UTA v MIA, Jan 15 2004: final 97-85, then a second "End Game" row at 64-64
  400489234  NYK v WAS, Dec 16 2013: reaches 206, a three taken back, ends at 203, the box's points
  401909092  LAL v GSW, Oct 21 2026: the running score ends 130-105; the box, the plays and the NBA say 127

    python3 pipeline/basketball/tests_b149.py
"""
import copy
import gzip
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_games as G  # noqa: E402
import process as P  # noqa: E402
import withwithout as WW  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")


def fixture(gid):
    return json.load(gzip.open(os.path.join(FIX, f"espn-{gid}.json.gz")))


def plays(*scores):
    """A game whose plays carry these running scores, in list order (None: a play with no score)."""
    return {"plays": [{"score_home": s[0], "score_away": s[1]} if s else {"score_home": None, "score_away": None} for s in scores]}


def off_by_40(g):
    """The running score 40 points off on every play (the plays' own points stay right)."""
    for p in g["plays"]:
        if p.get("score_home") is not None:
            p["score_home"] += 40
    return g


def missed(g):
    """off_by_40, and the game's first made three taken out of the plays: neither the running score nor the
    plays' own points (3 short) match the box, and ESPN's scoreboard final (113-117) still does."""
    g = off_by_40(g)
    i = next(i for i, p in enumerate(g["plays"]) if p.get("scoring") and "makes" in (p.get("text") or "") and "three point" in (p.get("text") or ""))
    del g["plays"][i]
    return g


class Rule(unittest.TestCase):
    def test_the_last_play_listed_is_the_final(self):
        self.assertTrue(WW.adds_up(plays((50, 40), (100, 95)), 195, 0))

    def test_a_correction_after_the_final(self):
        # OKC-LAL: the final, then a block and a rebound from earlier in the 4th
        self.assertTrue(WW.adds_up(plays((90, 88), (113, 117), (94, 91)), 230, 0))

    def test_a_basket_taken_back(self):
        # the plays reach 206 and end at 203, the box's points
        self.assertTrue(WW.adds_up(plays((100, 103), (103, 103), (100, 103)), 203, 0))

    def test_within_two_and_not_three(self):
        g = plays((100, 95))
        self.assertEqual([WW.adds_up(g, b, 0) for b in (193, 197, 192, 198)], [True, True, False, False])

    def test_a_blank_box_does_not(self):
        self.assertFalse(WW.adds_up(plays((50, 40), (100, 95)), 0, 0))

    def test_neither_reading_matching_does_not(self):
        # the box between the two readings, more than 2 from each
        self.assertFalse(WW.adds_up(plays((100, 110), (90, 90)), 195, 150))

    def test_plays_without_scores(self):
        self.assertFalse(WW.adds_up(plays(None, None), 195, 0))
        self.assertFalse(WW.adds_up({"plays": []}, 195, 0))

    def test_a_play_without_a_score_is_skipped(self):
        self.assertTrue(WW.adds_up(plays((100, 95), None), 195, 0))

    def test_the_plays_own_points(self):
        # LAL-GSW: the running score ends at 235, the box and the plays' points are 232
        self.assertTrue(WW.adds_up(plays((100, 90), (130, 105)), 232, 232))
        self.assertTrue(WW.adds_up(plays((130, 105)), 232, 234))
        self.assertFalse(WW.adds_up(plays((130, 105)), 232, 229))

    def test_a_blank_box_does_not_even_with_points_in_the_plays(self):
        self.assertFalse(WW.adds_up(plays((100, 95)), 0, 195))

    def test_no_plays_and_no_points(self):
        self.assertFalse(WW.adds_up({"plays": []}, 195, 0))

    def test_one_side_missing_counts_as_zero(self):
        self.assertTrue(WW.adds_up(plays((100, 95), (None, 0)), 195, 0), "the highest still reads 195")


class Fixtures(unittest.TestCase):
    """game_rows on the five games: the box is trusted and sets the counts (on main 401937101, 401070968,
    240115026 and 401909092 are not)."""

    def check(self, gid, fixed):
        rows, rec = WW.game_rows(fixture(gid))
        self.assertEqual((rec["blank_box"], rec["final_missed"], rec["fixed"]), (0, 0, fixed), gid)
        return rows, rec

    def test_okc_lal_2026(self):
        self.check("401937101", 3)

    def test_det_phx_2018(self):
        self.check("401070968", 45)

    def test_a_second_end_game_row(self):
        self.check("240115026", 7)

    def test_a_basket_taken_back_stays_trusted(self):
        self.check("400489234", 1)

    def test_a_running_score_off_the_box(self):
        self.check("401909092", 2)

    def test_the_counts_add_up_to_the_box(self):
        # With + Without is the season: each man's counts over his units are his box line
        g = fixture("401937101")
        rows, _ = WW.game_rows(g)
        for p in g["players"]:
            mine = [u for (t, five), u in rows.items() if t == p["team"] and p["eid"] in five]
            if not mine:
                continue
            for k in WW.BOX:
                self.assertEqual(sum(u["box"][p["eid"]][k] for u in mine), int(p.get(k) or 0), (p["name"], k))

    def test_a_blank_box_is_still_left_alone(self):
        g = fixture("401937101")
        for p in g["players"]:
            p["pts"] = 0
        _, rec = WW.game_rows(g)
        self.assertEqual((rec["blank_box"], rec["final_missed"], rec["fixed"]), (1, 0, 0))

    def test_a_running_score_far_off_is_still_read_by_the_plays(self):
        _, rec = WW.game_rows(off_by_40(fixture("401937101")))
        self.assertEqual((rec["blank_box"], rec["final_missed"]), (0, 0))

    def test_a_box_that_matches_the_scoreboard_alone_is_named(self):
        # the running score 40 off and a three missing from the plays: only ESPN's scoreboard final matches
        _, rec = WW.game_rows(missed(fixture("401937101")))
        self.assertEqual((rec["blank_box"], rec["final_missed"]), (1, 1))

    def test_without_a_scoreboard_final_nothing_is_named(self):
        g = missed(fixture("401937101"))
        g.pop("final")
        _, rec = WW.game_rows(g)
        self.assertEqual((rec["blank_box"], rec["final_missed"]), (1, 0))

    def test_a_box_short_of_everything_is_not_named(self):
        # a man left out of the box: no reading of the final, the scoreboard's included, matches it
        g = fixture("401937101")
        top = max(g["players"], key=lambda p: p.get("pts") or 0)
        g["players"] = [p for p in g["players"] if p is not top]
        _, rec = WW.game_rows(g)
        self.assertEqual((rec["blank_box"], rec["final_missed"]), (1, 0))


class Gate(unittest.TestCase):
    """build_season on a cache of its own (BCS_ESPN_CACHE), as the refresh runs it."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.cache = os.path.join(self.d, "cache")
        self.public = os.path.join(self.d, "public")
        self.alarms = os.path.join(self.d, "alarms.txt")
        self.saved = (os.environ.get("BCS_ESPN_CACHE"), os.environ.get("SAVANT_ALARMS"), G.CACHE_ROOT, P.load)
        os.environ["BCS_ESPN_CACHE"] = self.cache        # the pool's workers import espn_games afresh
        os.environ["SAVANT_ALARMS"] = self.alarms
        G.CACHE_ROOT = self.cache
        P.load = lambda season: None

    def tearDown(self):
        env, alarms, root, load = self.saved
        for k, v in (("BCS_ESPN_CACHE", env), ("SAVANT_ALARMS", alarms)):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        G.CACHE_ROOT, P.load = root, load
        shutil.rmtree(self.d)

    def season(self, *games):
        os.makedirs(os.path.join(self.cache, "2026-27", "games"))
        idx = {}
        for g in games:
            with gzip.open(os.path.join(self.cache, "2026-27", "games", f"{g['gid']}.json.gz"), "wt") as fh:
                json.dump(g, fh)
            idx[g["gid"]] = [g["date"], 2]
        with open(os.path.join(self.cache, "2026-27", "index.json"), "w") as fh:
            json.dump(idx, fh)

    def run_build(self):
        lines = []
        try:
            rec = WW.build_season("2026-27", public=self.public, workers=1, log=lines.append)
        except RuntimeError as e:
            return None, lines, str(e)
        return rec, lines, None

    def test_a_good_season_is_written(self):
        self.season(fixture("401937101"))
        rec, lines, err = self.run_build()
        self.assertIsNone(err)
        self.assertEqual((rec["blank_box"], rec["final_missed"]), (0, 0))
        self.assertTrue(os.path.exists(os.path.join(self.public, "bcs", "ww", "OKC-2026-27.json.gz")))
        self.assertFalse(os.path.exists(self.alarms))

    def test_a_missed_final_stops_the_build(self):
        self.season(missed(fixture("401937101")))
        rec, lines, err = self.run_build()
        self.assertIsNotNone(err, "the build went on")
        self.assertIn("2026-12-06 401937101", err)
        self.assertIn("(B149)", err)
        self.assertFalse(os.path.exists(os.path.join(self.public, "bcs", "ww")), "a file was written")
        self.assertTrue(any(x.startswith("::error::") and "401937101" in x for x in lines))
        self.assertIn("401937101", open(self.alarms).read())

    def test_a_blank_box_does_not_stop_it(self):
        blank = fixture("401937101")
        for p in blank["players"]:
            p["pts"] = 0
        self.season(blank)
        rec, lines, err = self.run_build()
        self.assertIsNone(err)
        self.assertEqual((rec["blank_box"], rec["final_missed"]), (1, 0))

    def test_the_refresh_keeps_going(self):
        # refresh_live calls build_season inside a try: the gate costs the panel a night, never the refresh
        import refresh_live as R
        src = open(R.__file__).read()
        i = src.index("WW.build_season(a.season, public=a.public)")
        self.assertIn("try:", src[max(0, i - 200):i])
        self.assertIn("except Exception", src[i:i + 200])


if __name__ == "__main__":
    unittest.main(verbosity=1)
