"""Checks for the Dec 8 2026 bug squash, CBB side: wave 1 (B53) and wave 5 (B49). Offline.

    python3 -W ignore pipeline/college/test_bug_squash.py
"""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


class B53(unittest.TestCase):
    def test_age_carried_across_a_season_away(self):
        import identity as I
        keep = I.OUT
        with tempfile.TemporaryDirectory() as d:
            try:
                I.OUT = d
                json.dump({"5106208": {"age": 21.3}}, open(os.path.join(d, "2024-25.json"), "w"))   # Lesburt, at Brown
                json.dump({"5243155": {"age": 20.3}}, open(os.path.join(d, "2025-26.json"), "w"))
                got = I.last_ages("2026-27")
            finally:
                I.OUT = keep
        self.assertEqual(got["5106208"], 22.3)        # a year older than 2024-25, as of 2025-26: 23.3 this season
        self.assertEqual(got["5243155"], 20.3)

    def test_a_pull_with_no_birthdates_keeps_the_last_copy(self):
        import torvik as T
        keep = (T.DIR, T.parse, T.urllib.request.urlopen, T.GAP)

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b"x"
        lines = []
        with tempfile.TemporaryDirectory() as d:
            try:
                T.DIR, T.GAP = d, 0
                T.urllib.request.urlopen = lambda *a, **k: Resp()
                good = [["A Player", "Illinois", "2006-03-01"]]
                json.dump(good, open(T.path("2026-27"), "w"))
                os.utime(T.path("2026-27"), (0, 0))                               # due
                T.parse = lambda text: ([["A Player", "Illinois", None]] * 50, 0)   # the Nov 16 file: no birthdates
                T.fetch(["2026-27"], log=lines.append)
                self.assertEqual(json.load(open(T.path("2026-27"))), good)
                self.assertTrue(any("pull failed" in x for x in lines), lines)   # the Mac job's red light
                self.assertFalse(T.due("2026-27"))                               # and it waits its week
            finally:
                T.DIR, T.parse, T.urllib.request.urlopen, T.GAP = keep

    def test_a_refused_ages_push_says_which_case_it_is(self):
        # decided Dec 8 2026: still red (the Control Room has no warning state), but the line says whether it
        # waits on T-Rank or would have pushed too few ages over the published ones
        import cloud_cbb as CB
        keep = CB.CC.HOME
        with tempfile.TemporaryDirectory() as d:
            try:
                CB.CC.HOME = d
                os.makedirs(os.path.join(d, "torvik"))
                json.dump([["A Player", "Illinois", None]] * 3, open(os.path.join(d, "torvik", "2026-27.json"), "w"))
                waiting = CB.ages_failure("2026-27", 0, 5124)
                json.dump([["A Player", "Illinois", "2006-03-01"]], open(os.path.join(d, "torvik", "2026-27.json"), "w"))
                short = CB.ages_failure("2026-27", 900, 5124)
            finally:
                CB.CC.HOME = keep
        self.assertIn("ages push failed: waiting on T-Rank birthdates", waiting)
        self.assertIn("5,124 of 5,124 players without an age", waiting)
        self.assertIn("900 ages of 5,124 players, under half", short)
        self.assertNotIn("waiting", short)
        for line in (waiting, short):          # mac_pull.sh's trap reads "(pull|pack|push|verify) failed" as red
            self.assertRegex(line, r"push failed")


class B55(unittest.TestCase):
    """Comps (Dec 18 2026): 5,020 finished seasons' comps were 2026-27 seasons, some nine games old (Yaxel Lendeborg
    2024-25: Santiago Trouet 2026-27). A season in progress is in no one's comps."""

    def frame(self):
        import pandas as pd
        feats = {"pts": 1.0, "ts": 1.0}
        rows = [["a", "2024-25", "Big", 21.0, "A", "1", 20.0, 0.60],
                ["b", "2026-27", "Big", 21.2, "B", "2", 20.0, 0.60],    # A's twin, nine games into the season in progress
                ["c", "2023-24", "Big", 21.5, "C", "3", 18.0, 0.58],
                ["d", "2022-23", "Big", 20.5, "D", "4", 10.0, 0.45],
                ["e", "2026-27", "Big", 21.0, "E", "5", 19.0, 0.59]]
        return pd.DataFrame(rows, columns=["e", "s", "pos", "age", "name", "team"] + list(feats)), feats

    def test_no_season_in_progress_in_anyone_s_comps(self):
        import build as B
        df, feats = self.frame()
        comps = B.nearest(df, feats, "2026-27")
        self.assertEqual([c[0] for c in comps[("a", "2024-25")]], ["c", "d"])      # not his twin b
        self.assertEqual(sorted(c[0] for c in comps[("e", "2026-27")]), ["a", "c", "d"])  # a live season's player: finished seasons only
        self.assertEqual(B.comps_from(comps, "2026-27"), [])

    def test_the_build_gate_names_a_live_comp(self):
        import build as B
        self.assertEqual(B.comps_from({("a", "2024-25"): [["b", "B", "2026-27", "2", 0.9]]}, "2026-27"), [("a", "2024-25", "B")])


class B60(unittest.TestCase):
    """One man under two ESPN ids (Dec 2026): Jack Riley (Marquette 2023-24, Western Illinois 2026-27) and Tacko
    Ifaola (Colorado 2025-26, Florida Atlantic 2026-27) were each two players. same_player.json joins them."""

    def summary(self, eid):
        box = {"team": {"id": "2710"}, "statistics": [{"keys": ["minutes", "points"], "totals": ["40", "2"],
               "athletes": [{"athlete": {"id": eid, "displayName": "Jack Riley"}, "stats": ["30", "2"], "starter": True}]}]}
        return {"header": {"competitions": [{"competitors": [{"team": {"id": "2710", "location": "Western Illinois"}, "homeAway": "home", "score": "2"},
                                                            {"team": {"id": "1", "location": "Other"}, "homeAway": "away", "score": "0"}]}]},
                "boxscore": {"players": [box]},
                "plays": [{"id": "1", "sequenceNumber": "1", "type": {"text": "JumpShot", "id": "558"}, "text": "Jack Riley made Jumper.",
                           "period": {"number": 1}, "clock": {"displayValue": "19:30"}, "team": {"id": "2710"}, "homeScore": 2, "awayScore": 0,
                           "scoringPlay": True, "shootingPlay": True, "scoreValue": 2, "participants": [{"athlete": {"id": eid}}]}]}

    def test_a_dropped_id_is_read_as_the_kept_one_in_box_and_plays(self):
        import normalize as N
        g = N.normalize(self.summary("5314439"), "401", {"teams": [{"id": "2710", "conf": "20"}, {"id": "1", "conf": "4"}]}, "2026-27")
        self.assertEqual([p["eid"] for p in g["players"]], ["5175366"])
        self.assertEqual(g["plays"][0]["ath"], ["5175366"])
        g = N.normalize(self.summary("4433625"), "402", {"teams": [{"id": "2710", "conf": "20"}, {"id": "1", "conf": "4"}]}, "2026-27")
        self.assertEqual([p["eid"] for p in g["players"]], ["4433625"])      # anyone else is untouched

    def test_the_two_pairs_and_their_evidence(self):
        import same_player as SP
        self.assertEqual(SP.MAP, {"5314439": "5175366", "5254160": "5311913"})
        self.assertEqual(SP.left(["5254160", "5311913", "1"]), ["5254160"])   # the season gate's question
        self.assertEqual(SP.also("5311913"), ["5254160"])

    def test_a_pair_without_two_facts_is_refused(self):
        import json
        import tempfile
        import same_player as SP
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump({"pairs": [{"keep": "1", "drop": "2", "name": "X", "evidence": ["same name"]}]}, fh)
        with self.assertRaises(SystemExit):
            SP.pairs(fh.name)

    def test_identity_asks_espn_for_the_other_id_when_the_kept_one_has_no_record(self):
        import tempfile
        import espn_cbb as E
        import identity as I
        asked, real_get, real_bio = [], E.get, I.BIO
        def get(url):
            asked.append(url.rsplit("/", 1)[1])
            return {"displayName": "Jack Riley", "height": 79, "weight": 215} if url.endswith("/5314439") else None
        try:
            E.get, I.BIO = get, tempfile.mkdtemp()
            I.fetch_bio("2026-27", ["5175366"], log=lambda m: None)
            self.assertEqual(asked, ["5175366", "5314439"])
            self.assertEqual(I.load_bio("2026-27", "5175366")["ht"], 79)
        finally:
            E.get, I.BIO = real_get, real_bio

    def test_the_season_build_refuses_a_dropped_id(self):
        import season as SZ
        src = open(SZ.__file__).read()
        self.assertIn("still = SP.left(", src)
        self.assertEqual(sorted(set(SZ._ids(["401", "2710", "1", [[["5254160", "x"], 3.0]]]))), ["1", "2710", "401", "5254160", "x"])


class B49(unittest.TestCase):
    def test_career_percentiles_print_as_the_cards_do(self):
        """The career file's percentiles hold to the page's 1..99 (public/savant-cbb.js pct). Lendeborg's
        2025-26 value, rapm and bi printed "100th" in cbb_player_career while his card read 99th."""
        import pctile as B                                         # build.py's pct, without its scipy
        self.assertEqual(B.pct([1, 2, 3, 4], 9), 99)              # above the whole pool: 100 before
        self.assertEqual(B.pct([1, 2, 3, 4], 0), 1)               # below it: 0 before
        self.assertEqual(B.pct([1, 2, 3, 4], 9, lower=True), 1)   # lower is better, worst of all
        self.assertEqual(B.pct([1, 2, 3, 4], 0, lower=True), 99)
        self.assertEqual(B.pct([1, 2, 3, 4], 3), 63)              # 62.5 rounds up, as Math.round does on the card (62 before)
        self.assertEqual(B.pct([1, 2, 3, 4, 5, 6, 7, 8], 3), 31)   # 31.25: the middle is untouched
        self.assertIsNone(B.pct([1, 2], None))

    def test_the_build_gate_names_a_percentile_the_card_would_not_print(self):
        import build as B
        rows = {"a": [{"s": "2025-26", "v": {"value": [53.0, 100], "pts": [0.2, 50], "rapm": [None, None]}}],
                "b": [{"s": "2024-25", "v": {"usg": [9.0, 0]}}, {"s": "2025-26", "v": {"usg": [20.0, 1]}}]}
        self.assertEqual(B.pct_off_card(rows), [("a", "2025-26", "value", 100), ("b", "2024-25", "usg", 0)])


class B132(unittest.TestCase):
    """The opponent-adjusted rates (adjust.py reg_values) gave every player a value, chances or not: a player with
    no threes has an all-zero column in the regression, lsqr gives him 0, and he read exactly the league rate.
    Aidan Kehoe (2025-26, qualified) showed 34.2% from three with no attempts, with a percentile; 1,047 players
    did in 2025-26 and about 93,700 values across the published seasons."""

    def frame(self):
        import pandas as pd
        # three players over four games; "Z" never shoots a three
        rows = [("A", "t1", 3, 8), ("A", "t2", 2, 6), ("B", "t1", 1, 5), ("B", "t2", 4, 9), ("Z", "t1", 0, 0), ("Z", "t2", 0, 0)]
        df = pd.DataFrame({"eid": [r[0] for r in rows], "tm_opp": [r[1] for r in rows], "neutral": [False] * 6, "tm_home": [1, 0, 1, 0, 1, 0]})
        c = pd.DataFrame({"fg3m": [r[2] for r in rows], "fg3a": [r[3] for r in rows]})
        return df, c

    def test_no_chances_no_adjusted_value(self):
        import math
        import adjust as AJ
        df, c = self.frame()
        out, _ = AJ.reg_values(df, c, ["fg3"])
        self.assertTrue(math.isnan(out["fg3"]["Z"]), f"Z took no threes and read {out['fg3']['Z']}")
        self.assertFalse(math.isnan(out["fg3"]["A"]))

    def test_the_others_are_unchanged(self):
        import adjust as AJ
        df, c = self.frame()
        keep = df.eid != "Z"
        full, _ = AJ.reg_values(df, c, ["fg3"])
        alone, _ = AJ.reg_values(df[keep].reset_index(drop=True), c[keep].reset_index(drop=True), ["fg3"])
        for e in ("A", "B"):
            self.assertAlmostEqual(full["fg3"][e], alone["fg3"][e], places=12)

    def test_the_gate(self):
        import build as B
        V = {"fg3": {"r": [33.3, None], "rg": [33.3, None], "a": [34.0, 34.08], "ag": [34.0, None]}, "ft": {"r": [70.0, None]}}
        self.assertEqual(B.adjusted_without_raw(V), [("fg3", "a", 1)])
        V["fg3"]["a"][1] = None
        self.assertEqual(B.adjusted_without_raw(V), [])
        V["fg3"]["ag"][0] = None                           # the reverse: a raw value whose adjusted one went missing
        self.assertEqual(B.adjusted_without_raw(V), [("fg3", "ag", 1)])

    def test_the_season_build_runs_the_gate(self):
        import re
        src = open(os.path.join(HERE, "build.py")).read()
        body = src[src.index("def player_season("):src.index('V["min_share"]')]
        self.assertRegex(body, r"(?<![\w.])adjusted_without_raw\(V\)")
        self.assertIn("raise SystemExit", body[body.index("adjusted_without_raw(V)"):])

if __name__ == "__main__":
    unittest.main(verbosity=2)
