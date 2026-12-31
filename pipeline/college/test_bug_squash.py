"""Checks for the Dec 8 2026 bug squash, CBB side: wave 1 (B53) and wave 5 (B49). Offline.

    python3 -W ignore pipeline/college/test_bug_squash.py
"""
import json
import os
import sys
import tempfile
import math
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

    def test_a_ranked_recruit_keeps_his_ranking(self):
        import identity as I
        keep = I.OUT
        with tempfile.TemporaryDirectory() as d:
            try:
                I.OUT = d
                json.dump({"4684301": {"rec": {"rank": 50, "stars": 4}}, "1": {"rec": {"rank": 9, "stars": 5}}}, open(os.path.join(d, "2023-24.json"), "w"))
                json.dump({"4684301": {"rec": None}, "1": {"rec": {"rank": 8, "stars": 5}}, "2": {"rec": None}}, open(os.path.join(d, "2025-26.json"), "w"))
                got = I.last_recs("2026-27")
            finally:
                I.OUT = keep
        self.assertEqual({e: r["rank"] for e, r in got.items()}, {"4684301": 50, "1": 8})     # the newest one on file; a man without one gets none
        import inspect
        self.assertIn("prev_rec.get(e) if not r", inspect.getsource(I.build))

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
        rows = [["a", "2024-25", "Center", 21.0, "A", "1", 20.0, 0.60],
                ["b", "2026-27", "Center", 21.2, "B", "2", 20.0, 0.60],    # A's twin, nine games into the season in progress
                ["c", "2023-24", "Center", 21.5, "C", "3", 18.0, 0.58],
                ["d", "2022-23", "Center", 20.5, "D", "4", 10.0, 0.45],
                ["e", "2026-27", "Center", 21.0, "E", "5", 19.0, 0.59]]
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



class B58(unittest.TestCase):
    """B58 (Dec 2026): the CBB possession log. Each case is a few plays of a real 2026-27 game's shape, between
    A (home) and B (away), with no substitutions (so no lineups): what the possession log and the team's
    possession count must say."""

    def game(self, plays, score):
        import rebuild as R
        P = []
        h = a = 0
        for i, (clock, team, tid, text, made) in enumerate(plays):
            shot = tid in ("558", "572")
            val = 1 if tid == "540" else (3 if "three" in text else 2) if shot else 0
            if made:
                h, a = (h + val, a) if team == "A" else (h, a + val)
            P.append({"i": i, "seq": i, "pid": f"g{i}", "type": tid, "tid": tid, "text": text, "period": 1, "clock": float(clock),
                      "team": team, "score_home": h, "score_away": a, "scoring": bool(made), "shooting": shot or tid == "540",
                      "value": val, "pts_att": val, "x": None, "y": None, "ath": [f"{team}1"]})
        assert (h, a) == score, (h, a)
        box = {k: 0 for k in ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "reb", "ast", "tov", "stl", "blk", "pf")}
        g = {"gid": "t", "home": "A", "away": "B", "non_d1": [], "plays": P, "season": "2026-27",
             "teams": {"A": {"id": "A", "abbr": "A", "score": h}, "B": {"id": "B", "abbr": "B", "score": a}},
             "players": [dict(box, eid=f"{t}1", name=t, team=t, starter=True, dnp=False, min=40.0) for t in ("A", "B")]}
        r = self.r = R.rebuild_game(g)
        log = [(x[0], x[6]) for x in r["poss"]]
        n = {t["team"]: t["poss"] for t in r["team"]}
        pts = {t: sum(p for tm, p in log if tm == t) for t in ("A", "B")}
        return log, n, pts

    def test_own_free_throw_rebound_keeps_the_possession(self):
        # A makes 1 of 2, misses 2 of 2, and the feed calls A's rebound defensive: one A possession, with its point
        log, n, pts = self.game([(600, "A", "558", "A1 misses jumper", 0), (598, "B", "587", "B1 Defensive Rebound.", 0),
                                 (590, "A", "519", "Foul on A1.", 0), (590, "B", "540", "B1 makes free throw 1 of 2", 1),
                                 (590, "B", "540", "B1 misses free throw 2 of 2", 0), (589, "B", "587", "B1 Defensive Rebound.", 0),
                                 (580, "B", "572", "B1 misses layup", 0), (578, "A", "587", "A1 Defensive Rebound.", 0)], (0, 1))
        self.assertEqual(pts["B"], 1, log)
        self.assertEqual([t for t, _ in log], ["A", "B"] + (["A"] if len(log) > 2 else []), log)

    def test_foul_and_technical_together_score_on_a_possession(self):
        # B misses and A gets a dead-ball team rebound (which by itself changes nothing); B fouls and is called for a
        # technical at that clock; A shoots four. A personal foul's free throws open A's possession: all four points
        # land on it (UNC v Western Carolina, Dec 2026). Until Dec 2026 they read as a technical's and left the log.
        log, n, pts = self.game([(600, "A", "558", "A1 misses jumper", 0), (598, "B", "587", "B1 Defensive Rebound.", 0),
                                 (592, "B", "558", "B1 misses jumper", 0), (590, "A", "449", "A Deadball Team Rebound.", 0),
                                 (590, "B", "519", "Foul on B1.", 0), (590, "B", "521", "Technical Foul on B1.", 0),
                                 (590, "A", "540", "A1 makes free throw 1 of 2", 1), (590, "A", "540", "A1 makes free throw 2 of 2", 1),
                                 (590, "A", "540", "A1 makes free throw 1 of 2", 1), (590, "A", "540", "A1 makes free throw 2 of 2", 1),
                                 (580, "B", "558", "B1 misses jumper", 0), (578, "A", "587", "A1 Defensive Rebound.", 0)], (4, 0))
        self.assertEqual(pts["A"], 4, log)
        self.assertEqual([t for t, _ in log][:4], ["A", "B", "A", "B"], log)

    def test_a_technical_alone_still_changes_nothing(self):
        # A has the ball and is called for a technical; B shoots two and A keeps the ball: one A possession, and B's
        # two points come on no possession of B's (the rule, unchanged)
        log, n, pts = self.game([(600, "B", "558", "B1 misses jumper", 0), (598, "A", "587", "A1 Defensive Rebound.", 0),
                                 (595, "A", "521", "Technical Foul on A1.", 0), (595, "B", "540", "B1 makes free throw 1 of 2", 1),
                                 (595, "B", "540", "B1 makes free throw 2 of 2", 1), (585, "A", "572", "A1 makes layup", 1),
                                 (575, "B", "558", "B1 misses jumper", 0), (573, "A", "587", "A1 Defensive Rebound.", 0)], (2, 2))
        self.assertEqual([t for t, _ in log][:3], ["B", "A", "B"], log)
        self.assertEqual(log[1], ("A", 2), log)
        self.assertEqual(pts["B"], 0, log)

    def test_a_clock_tick_between_free_throws_is_one_trip(self):
        # 1 of 2 at 590, 2 of 2 logged at 589: one A possession, not two
        log, n, pts = self.game([(600, "B", "558", "B1 misses jumper", 0), (598, "A", "587", "A1 Defensive Rebound.", 0),
                                 (590, "B", "519", "Foul on B1.", 0), (590, "A", "540", "A1 makes free throw 1 of 2", 1),
                                 (589, "A", "540", "A1 makes free throw 2 of 2", 1), (580, "B", "558", "B1 misses jumper", 0),
                                 (578, "A", "587", "A1 Defensive Rebound.", 0)], (2, 0))
        self.assertEqual([t for t, _ in log][:3], ["B", "A", "B"], log)
        self.assertEqual(n["A"] - n["B"], 0, (n, log))

    def test_a_clock_tick_before_the_and_one(self):
        # A scores at 590; the foul and the scorer's "1 of 1" are logged at 589: one A possession of 3 points
        log, n, pts = self.game([(600, "B", "558", "B1 misses jumper", 0), (598, "A", "587", "A1 Defensive Rebound.", 0),
                                 (590, "A", "572", "A1 makes layup", 1), (589, "B", "519", "Foul on B1.", 0),
                                 (589, "A", "540", "A1 makes free throw 1 of 1", 1), (580, "B", "558", "B1 misses jumper", 0),
                                 (578, "A", "587", "A1 Defensive Rebound.", 0)], (3, 0))
        self.assertEqual([t for t, _ in log][:3], ["B", "A", "B"], log)
        self.assertEqual(log[1], ("A", 3), log)

    def test_the_refresh_gate_holds_the_log(self):
        import pandas as pd
        import audit_onoff as AO

        def G(gap=0, mid=0, n=300, cols=True, over=0, other=0):
            rows = [dict(gid=str(i), pbp_ok=True, lineup_ok=i % 2 == 0, log_gap=0, mid_trip=int(i < mid), tech_out=0, tech_over=0,
                         poss_logged=140, other_starts=int(i < other)) for i in range(n)]
            rows[0]["log_gap"] = gap
            rows[1]["tech_over"] = over
            d = pd.DataFrame(rows)
            return d if cols else d.drop(columns=["log_gap", "mid_trip", "tech_out"])

        f = {}
        self.assertEqual(AO.check_possession_log("2026-27", G(), f, True), [])
        self.assertEqual((f["log_gap_games"], f["mid_trip_games"]), (0, 0))
        self.assertTrue(AO.check_possession_log("2026-27", G(gap=1), {}, True))          # one point off the log fails
        self.assertEqual(AO.check_possession_log("2026-27", G(mid=30), {}, True), [])    # 10%: under the ceiling
        self.assertTrue(AO.check_possession_log("2026-27", G(mid=31), {}, True))         # over it
        self.assertTrue(AO.check_possession_log("2026-27", G(over=2), {}, True))         # a foul's trip read as a technical's
        self.assertEqual(AO.check_possession_log("2026-27", G(other=300), {}, True), [])  # 300 of 42,000: 0.7%
        G2 = G(); G2["other_starts"] = 5                                                  # 1,500 of 42,000: 3.6%
        self.assertTrue(AO.check_possession_log("2026-27", G2, {}, True))
        self.assertTrue(AO.check_possession_log("2026-27", G(cols=False), {}, True))     # the refresh needs the columns
        self.assertEqual(AO.check_possession_log("2024-25", G(cols=False), {}, False), [])  # an old season's tables, outside the refresh


class ShotClock(unittest.TestCase):
    """CBB Savant 1.7.0, Dec 21 2026: each shot's seconds into the shot clock (t_in, behind the late-clock stats and
    the play-context clock split) after a miss that goes out of bounds. ESPN logs only a dead-ball team rebound."""

    game = B58.game

    def t_in(self, plays, score=(0, 0)):
        self.game(plays, score)
        return [s["t_in"] for s in self.r["shots"]]

    def test_the_other_teams_ball(self):
        # Purdue v Penn State, Jan 10 2026: Cox misses at 18:58, Penn State ball at 18:56, Rice's three at 18:33 (it read 0)
        self.assertEqual(self.t_in([(1138, "A", "558", "A1 misses 23-foot three point jumper", 0), (1136, "B", "449", "B Deadball Team Rebound.", 0),
                                    (1113, "B", "558", "B1 makes 25-foot three point jumper", 1)], (0, 3))[1], 23.0)

    def test_the_offense_keeps_it(self):
        self.assertEqual(self.t_in([(1100, "B", "558", "B1 misses jumper", 0), (1098, "A", "587", "A1 Defensive Rebound.", 0),
                                    (1075, "A", "558", "A1 misses jumper", 0), (1073, "A", "449", "A Deadball Team Rebound.", 0),
                                    (1066, "A", "572", "A1 misses layup", 0)])[1:], [23.0, 7.0])

    def test_a_block_out_of_bounds_does_not_reset_it(self):
        self.assertEqual(self.t_in([(1100, "B", "558", "B1 misses jumper", 0), (1098, "A", "587", "A1 Defensive Rebound.", 0),
                                    (1080, "A", "572", "A1 misses layup", 0), (1080, "B", "618", "B1 Block.", 0),
                                    (1079, "A", "449", "A Deadball Team Rebound.", 0), (1074, "A", "558", "A1 misses jumper", 0)])[1:], [18.0, 24.0])

    def test_between_free_throws_it_means_nothing(self):
        self.assertEqual(self.t_in([(1100, "B", "558", "B1 misses jumper", 0), (1098, "A", "587", "A1 Defensive Rebound.", 0),
                                    (1090, "B", "519", "Foul on B1.", 0), (1090, "A", "540", "A1 misses free throw 1 of 2", 0),
                                    (1090, "A", "449", "A Deadball Team Rebound.", 0), (1090, "A", "540", "A1 misses free throw 2 of 2", 0),
                                    (1088, "B", "587", "B1 Defensive Rebound.", 0), (1080, "B", "558", "B1 misses jumper", 0)])[1], 8.0)

    def test_no_logged_start_is_no_estimate(self):
        # the feed lost how B got the ball: not tracked, never 0 seconds in
        self.assertEqual(self.t_in([(1100, "A", "558", "A1 misses jumper", 0), (1080, "B", "558", "B1 misses jumper", 0),
                                    (1078, "B", "586", "B1 Offensive Rebound.", 0), (1070, "B", "572", "B1 misses layup", 0)])[1:], [None, 8.0])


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
        for drop, keep in (("5314439", "5175366"), ("5254160", "5311913")):      # B227 added more pairs (test_b224_b228.py)
            self.assertEqual(SP.MAP[drop], keep)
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

class B132Net(unittest.TestCase):
    """B132's gate stopped the Dec 19 2026 CBB refresh: one 2026-27 assist % (garbage time in) had an adjusted
    value and no raw one. The raw divides by his season total of (his minutes share of the team's makes - own makes),
    an estimate that goes below zero in a short stint he outscores; the fit clips it at zero game by game. A basket in
    a 0-minute box game left one game at -1, so the season netted to no raw value while the clipped total still gave
    an adjusted one. The adjusted side now asks the raw side's question."""

    def frame(self):
        import pandas as pd
        # "N": +1 chance in one game, -1 in the other (a make above his estimated share of the team's)
        rows = [("A", "t1", "o1", 6, 2, 2), ("A", "t1", "o2", 5, 1, 1), ("B", "t2", "o1", 7, 3, 1), ("B", "t2", "o2", 4, 2, 0),
                ("N", "t3", "o1", 3, 2, 1), ("N", "t3", "o2", 1, 2, 0)]
        df = pd.DataFrame({"eid": [r[0] for r in rows], "team": [r[1] for r in rows], "tm_opp": [r[2] for r in rows],
                           "neutral": [False] * 6, "tm_home": [1, 0, 1, 0, 1, 0]})
        c = pd.DataFrame({"Tfgm": [r[3] for r in rows], "fgm": [r[4] for r in rows], "ast": [r[5] for r in rows]})
        c["astd"] = (c.Tfgm - c.fgm).clip(lower=0)
        return df, c

    def test_raw_side_has_no_value(self):
        import aggregate as A
        t = self.frame()[1].assign(eid=self.frame()[0].eid).groupby("eid").sum()
        self.assertTrue(math.isnan(A._r(t.ast, t.Tfgm - t.fgm, 100)[list(t.index).index("N")]))

    def test_mult_and_reg_agree_with_it(self):
        import adjust as AJ
        df, c = self.frame()
        for name, fn in (("mult", AJ.mult_values), ("reg", AJ.reg_values)):
            out, _ = fn(df, c, ["ast_pct"])
            self.assertTrue(math.isnan(out["ast_pct"]["N"]), f"{name}: N has no raw assist % and read {out['ast_pct']['N']}")
            for e in ("A", "B"):
                self.assertFalse(math.isnan(out["ast_pct"][e]), f"{name}: {e} lost his value")

    def test_nobody_else_moves(self):
        import adjust as AJ
        df, c = self.frame()
        before = (c.Tfgm - c.fgm).groupby(df.eid.values).sum()
        self.assertEqual(sorted(before[before > 0].index), ["A", "B"])
        self.assertEqual(set(AJ.NET), {"astd", "blkd"}, "a new clipped count needs its raw-side total here too")


class B132Tie(unittest.TestCase):
    """B132's gate stopped the 1.7.0 build: a 2025-26 walk-on (five games, 5 minutes) had 3.0 estimated team makes in
    his minutes and 3 makes of his own, so his season's chances are exactly zero and his raw assist % has no value.
    The adjusted side added up each game's difference and got a hair above zero. These are his five games."""
    TFGM = [0.5750000000000001, 0.0, 1.5, 0.5, 0.42500000000000004]
    FGM = [0.0, 0.0, 1.0, 1.0, 1.0]

    def frame(self):
        import pandas as pd
        n = len(self.TFGM)
        df = pd.DataFrame({"eid": ["W"] * n + ["A"] * n, "team": ["t1"] * n + ["t2"] * n, "tm_opp": [f"o{i % 3}" for i in range(n)] * 2,
                           "neutral": [False] * (2 * n), "tm_home": [1, 0, 1, 0, 1] * 2})
        c = pd.DataFrame({"Tfgm": self.TFGM + [6.0] * n, "fgm": self.FGM + [2.0] * n, "ast": [0.0] * n + [1.0] * n})
        c["astd"] = (c.Tfgm - c.fgm).clip(lower=0)
        return df, c

    def test_the_case_is_a_rounding_tie(self):
        import pandas as pd
        d = pd.Series(self.TFGM) - pd.Series(self.FGM)
        self.assertGreater(d.groupby([0] * 5).sum()[0], 0)       # what the old code asked
        self.assertEqual(sum(self.TFGM) - sum(self.FGM), 0)      # what the raw side asks

    def test_no_adjusted_value_where_raw_has_none(self):
        import adjust as AJ
        import aggregate as A
        df, c = self.frame()
        t = c.assign(eid=df.eid).groupby("eid").sum()
        self.assertTrue(math.isnan(A._r(t.ast, t.Tfgm - t.fgm, 100)[list(t.index).index("W")]))
        for name, fn in (("mult", AJ.mult_values), ("reg", AJ.reg_values)):
            out, _ = fn(df, c, ["ast_pct"])
            self.assertTrue(math.isnan(out["ast_pct"]["W"]), name)
            self.assertFalse(math.isnan(out["ast_pct"]["A"]), name)


class LocalIndexRow(unittest.TestCase):
    """A build on the Mac takes the season in progress's index row from the published index. The published row has
    "final" since B59 (Dec 19 2026) and main() writes its own, so the two met in one dict() and the build died at
    its last step, after 25 minutes."""

    def test_no_field_main_writes_itself(self):
        import ast
        import gzip
        import json
        import os
        import tempfile
        import build as B
        src = open(B.__file__).read()
        call = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "dict"
                    and {"season", "through", "qualified"} <= {k.arg for k in n.keywords} and None in {k.arg for k in n.keywords})
        own = {k.arg for k in call.keywords if k.arg}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cbb"))
            row = dict({k: 1 for k in own}, season="2026-27", tier="full", games=9)
            with gzip.open(os.path.join(d, "cbb", "index.json.gz"), "wt") as fh:
                json.dump({"seasons": [row]}, fh)
            got = B.published_tracked(d, "2026-27")
        self.assertEqual(got, {"tier": "full", "games": 9}, "the published row must carry only what main() does not write")


class SharedId(unittest.TestCase):
    """One ESPN id on two men at once: the man ESPN's record names keeps his own school's games (Omer Yurtseven at NC
    State, not the 53 games the site added up with Tulane's); an id nobody has checked is left out whole."""

    def rows(self, eid, teams):
        import pandas as pd
        return pd.DataFrame([dict(eid=eid, team=t, date=f"2017-01-{d:02d}", pts=p) for t, p in teams for d in range(1, 9)])

    def test_each_case(self):
        import pandas as pd
        import aggregate as A
        solo = self.rows("1", [("9", 4)])
        moved = pd.DataFrame([dict(eid="2", team=t, date=f"2017-{m}-{d:02d}", pts=1) for t, m in (("9", "01"), ("8", "02")) for d in range(1, 9)])
        pg = pd.concat([solo, moved, self.rows("66768", [("152", 6), ("2655", 17)]), self.rows("3", [("7", 1), ("6", 2)])], ignore_index=True)
        got = A.one_man_per_id(pg, "2016-17").groupby(["eid", "team"]).size().to_dict()
        self.assertEqual(got, {("1", "9"): 8, ("2", "9"): 8, ("2", "8"): 8, ("66768", "152"): 8})

    def test_the_other_mans_seasons_go_even_without_a_clash(self):
        import aggregate as A
        self.assertEqual(len(A.one_man_per_id(self.rows("66768", [("2655", 4)]), "2013-14")), 0)       # Tulane, alone
        self.assertEqual(len(A.one_man_per_id(self.rows("66768", [("46", 15)]), "2019-20")), 8)        # Georgetown
        self.assertEqual(len(A.one_man_per_id(self.rows("4067017", [("249", 11)]), "2016-17")), 0)     # North Texas

    def test_a_season_with_no_shared_id_is_untouched(self):
        import aggregate as A
        pg = self.rows("5", [("152", 6)])
        self.assertIs(A.one_man_per_id(pg, "2016-17"), pg)


class ClassYears(unittest.TestCase):
    """A finished season's class years stay put when a man plays on (rebuilding would have moved 138 of them)."""

    def setUp(self):
        import identity as I
        self.I = I

    def test_a_later_appearance_does_not_move_a_finished_season(self):
        # Senior in 2025-26, on no roster now, but his name turns up in a 2026-27 box score
        span = {"9": (2024, 2027)}
        self.assertEqual([self.I.class_in(4, {}, span, "9", y) for y in (2024, 2025, 2026)], ["So", "Jr", "Sr"])
        self.assertEqual([self.I.class_in(4, {}, {"9": (2024, 2026)}, "9", y) for y in (2024, 2025, 2026)], ["So", "Jr", "Sr"])

    def test_a_current_player_still_counts_back_from_today(self):
        self.assertEqual([self.I.class_in(2, {"9": 3}, {"9": (2025, 2027)}, "9", y) for y in (2025, 2026, 2027)], ["Fr", "So", "Jr"])

    def test_the_published_class_is_read_for_finished_seasons_only(self):
        import gzip
        doc = {"cols": ["id", "name", "cls"], "players": [["9", "A", "Sr"], ["8", "B", None], ["4067017", "A.J. Lawson", "Gr"]]}
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "cbb", "s"))
            for s in ("2025-26", "2026-27"):
                with gzip.open(os.path.join(d, "cbb", "s", f"{s}.json.gz"), "wt") as f:
                    json.dump(doc, f)
            self.assertEqual(self.I.published_class("2025-26", d), {"9": "Sr"})
            self.assertEqual(self.I.published_class("2026-27", d), {})
            self.assertEqual(self.I.published_class("2008-09", d), {})

    def test_another_mans_seasons_do_not_start_a_career(self):
        with tempfile.TemporaryDirectory() as d:
            for s in ("2016-17", "2017-18", "2018-19", "2019-20", "2020-21"):
                os.makedirs(os.path.join(d, s))
                with open(os.path.join(d, s, "ids.json"), "w") as f:
                    json.dump({"pos": {}, "names": {"4067017": "A.J. Lawson"}}, f)
            old, self.I.SZ.OUT = self.I.SZ.OUT, d
            try:
                span = self.I.career_span()
            finally:
                self.I.SZ.OUT = old
        self.assertEqual(span["4067017"], (2019, 2021))
        self.assertEqual([self.I.class_in(3, {}, span, "4067017", y) for y in (2019, 2020, 2021)], ["Fr", "So", "Jr"])


class ContextSeasons(unittest.TestCase):
    """A possession log left on disk by a re-run must not switch play context on for a season the site says has none."""

    def test_only_the_rotation_map_before_2025_26(self):
        import context as CX
        seen = {}

        def load(season):
            seen["season"] = season
            return "shots", "log", None, None
        old = CX.load, CX.pbp_rows
        CX.load, CX.pbp_rows = load, lambda P: seen.update(P=P) or (_ for _ in ()).throw(StopIteration)
        try:
            for season, want in (("2023-24", None), ("2024-25", None), ("2025-26", "log"), ("2026-27", "log")):
                with self.assertRaises(StopIteration):
                    CX.build(season, public="/nonexistent", log=lambda m: None)
                self.assertEqual((seen["season"], seen["P"]), (season, want))
        finally:
            CX.load, CX.pbp_rows = old


class B524Level(unittest.TestCase):
    """The schedule-adjusted rates ran high for nearly everyone (2025-26: 100% of regulars above their raw scoring).
    Made-up league: every opponent is the same, so there is no schedule to adjust for."""

    def frame(self):
        import numpy as np
        import pandas as pd
        rng, R = np.random.default_rng(1), []
        for g in range(30):
            o = rng.permutation(12)
            for i in range(0, 12, 2):
                for t, u in ((o[i], o[i + 1]), (o[i + 1], o[i])):
                    for p in range(10):
                        q = 70 - 6.5 * p
                        R.append((f"{t}-{p}", str(t), str(u), q, rng.poisson(q * (0.26 - 0.012 * p)), bool(t < u)))
        df = pd.DataFrame(R, columns=["eid", "team", "opp", "poss", "pts", "home"])
        return df.assign(tm_opp=df.opp, tm_home=df.home, neutral=False), df[["poss", "pts"]].copy()

    def values(self, df, c):
        import adjust as AJ
        r = AJ.reg_values(df, c, ["pts"])
        return AJ, (r[0] if isinstance(r, tuple) else r)

    def test_the_average_is_the_raw_average(self):
        import numpy as np
        df, c = self.frame()
        AJ, v = self.values(df, c)
        t = c.groupby(df.eid).sum()
        raw, a = t.pts / t.poss, v["pts"].reindex(t.index)
        self.assertAlmostEqual(np.average(a, weights=t.poss), t.pts.sum() / t.poss.sum(), places=6)
        self.assertTrue(0.3 < (a > raw).mean() < 0.7, (a > raw).mean())
        self.assertEqual(AJ.level_gate(df, c, v), [])

    def test_the_gate_sees_the_old_level(self):
        df, c = self.frame()
        AJ, v = self.values(df, c)
        self.assertTrue(AJ.level_gate(df, c, {"pts": v["pts"] * 1.06}))

    def test_the_level_holds_when_men_are_lifted_to_zero(self):      # B569, made-up rates
        import numpy as np

        import adjust as AJ
        b, w = np.array([-.05, -.02, 0.0, .09]), np.array([10.0, 10.0, 30.0, 10.0])
        lv = AJ.level_at(.02, b, w)
        self.assertAlmostEqual(float(np.average(np.maximum(lv + b, 0.0), weights=w)), .02, 10)
        self.assertLess(lv + b[0], 0)                                # the case: he is under zero before the lift
        self.assertAlmostEqual(AJ.level_at(.5, b, w), .5 - float(np.average(b, weights=w)), 12)      # nobody under zero: the plain level

    def test_a_season_that_never_recorded_a_stat_has_no_value_for_it(self):
        """2009-10 has no play-by-play: nobody has a shot at the rim on record. The rebuild stopped on it (Dec 28 2026)."""
        import adjust as AJ
        key = next(k for k, (n, d) in AJ.RATE.items() if d not in ("poss",) and "rim" in k)
        df, c = self.frame()
        for k in AJ.RATE[key]:
            c[k] = 0.0
        v = AJ.reg_values(df, c, ["pts", key])[0]
        self.assertTrue(v[key].isna().all())
        self.assertTrue(v["pts"].notna().all())
        self.assertEqual(AJ.level_gate(df, c, v), [])


class B530AuditCountsThePass(unittest.TestCase):
    """The publish check on shots must count an assist on a shot whose shooter ESPN deleted, and still see a wrong row."""

    def counts(self):
        import tempfile
        from unittest import mock
        import pandas as pd
        import audit_shotstats as AU
        shot = dict(gid="1", g=0, team="9", made=1, fam="layup", pb=0, tr=0, three=0, zone="rim")
        S = pd.DataFrame([dict(shot, eid=None, ast="20"), dict(shot, eid="10", ast="20")])      # made up
        P = pd.DataFrame([dict(gid="1", eid=e, team="9") for e in ("10", "20")])
        with tempfile.TemporaryDirectory() as d, mock.patch.object(AU.SZ, "OUT", d):
            os.makedirs(os.path.join(d, "x"))
            S.to_pickle(os.path.join(d, "x", "shots.pkl"))
            P.to_pickle(os.path.join(d, "x", "pg.pkl"))
            return AU.shot_counts("x")

    def test_both_assists_are_the_passers(self):
        c = self.counts()
        self.assertEqual(c.loc[("1", "20", 0), "ast_rim"], 2)
        self.assertNotIn("None", c.index.get_level_values("eid"))


class B530DeletedShooter(unittest.TestCase):
    """Plays as ESPN wrote them for Pittsburgh and Saint Louis in 2022-23: a deleted man is named, his id is not there."""
    MEN = [{"eid": "4396677", "name": "Jamarius Burton", "team": "221"}, {"eid": "4279430", "name": "Nike Sibande", "team": "221"},
           {"eid": "4432957", "name": "Yuri Collins", "team": "139"}, {"eid": "77", "name": "Jake Forrester", "team": "139"}]    # 77: made up

    def ath(self, text, ids, team="221", men=None, shooting=True):
        import normalize as N
        p = [{"text": text, "ath": list(ids), "team": team, "shooting": shooting}]
        N.named_shooters(self.MEN if men is None else men, p)
        return p[0]["ath"]

    def test_the_passer_is_not_the_shooter(self):
        self.assertEqual(self.ath("Jamarius Burton made Three Point Jumper. Assisted by Nike Sibande.", ["4279430"]), ["4396677", "4279430"])
        self.assertEqual(self.ath("Jake Forrester made Dunk. Assisted by Yuri Collins.", ["4432957"], "139"), ["77", "4432957"])

    def test_a_shot_with_no_id_is_his(self):
        self.assertEqual(self.ath("Jamarius Burton missed Layup.", []), ["4396677"])
        self.assertEqual(self.ath("Jamarius Burton made Free Throw.", []), ["4396677"])

    def test_a_deleted_passer(self):
        self.assertEqual(self.ath("Nike Sibande made Layup. Assisted by Jamarius Burton.", ["4279430"]), ["4279430", "4396677"])

    def test_a_shooter_nobody_can_name_stays_unknown(self):
        self.assertEqual(self.ath("Some Body made Dunk. Assisted by Yuri Collins.", ["4432957"], "139"), [None, "4432957"])
        self.assertEqual(self.ath("Some Body missed Layup.", []), [])
        twins = self.MEN + [{"eid": "9", "name": "Jamarius Burton", "team": "221"}]
        self.assertEqual(self.ath("Jamarius Burton missed Layup.", [], men=twins), [])

    def test_a_whole_play_is_left_alone(self):
        self.assertEqual(self.ath("Jamarius Burton made Layup. Assisted by Nike Sibande.", ["1", "2"]), ["1", "2"])
        self.assertEqual(self.ath("Jamarius Burton Turnover.", [], shooting=False), [])


class B530CreditGate(unittest.TestCase):
    """The publish gate sees shots landing on the wrong man: his baskets in the plays leave the box score's."""

    def far(self, *men, ok="1"):
        import pandas as pd

        import audit_shotstats as AU
        return AU.credit(pd.DataFrame([{"gid": "1", "eid": e, "b_fgm": b, "c_fgm": c, "g_fgm": g} for e, b, c, g in men]), {ok})

    def test_the_deleted_man_and_his_passer(self):        # made-up men and counts
        self.assertEqual(self.far(("1", 40, 0, 0), ("2", 40, 60, 0), ("3", 40, 30, 9)), [("1", 40, 0), ("2", 40, 60)])

    def test_garbage_time_counts_and_small_samples_do_not(self):
        self.assertEqual(self.far(("1", 25, 5, 20), ("2", 19, 0, 0)), [])

    def test_a_game_left_out_of_the_stats_is_left_out_here(self):
        self.assertEqual(self.far(("1", 40, 80, 0), ok="2"), [])

    def test_a_season_of_them_stops_the_publish(self):
        import audit_shotstats as AU
        src = open(AU.__file__).read()
        self.assertIn('if len(far) > CREDIT["most"]:\n            probs.append(line)', src)


class B532Samples(unittest.TestCase):
    """A stat from the play-by-play shows the play-by-play sample, and the build writes the sample it names."""

    def test_the_sample_is_the_play_by_play_one(self):
        import config as C
        n = {s.key: s.n for s in C.STATS}
        self.assertEqual((n["uast70"], n["three_ast"]), ("poss_pbp", "n_pbp3"))

    def test_the_build_writes_it(self):
        src = open(os.path.join(HERE, "build.py")).read()
        row = next(l for l in src.split("\n") if 'for k in ("poss", "poss_pbp"' in l)
        self.assertIn('"n_pbp3"', row)


class B531ShotDiet(unittest.TestCase):
    """A share is of every shot, and where the twos have no place the rim and mid-range shares are blank."""

    def test_hartford_2022_23(self):
        import build as B
        # ESPN's plays for its 21 games: 461 threes, 326 twos in a zone (all rim), 346 jumpers with no location
        self.assertEqual(B.shot_diet({"rim": 326, "ab3": 461, "none": 346}), (None, None, 40.7))

    def test_the_gate_sees_the_old_count(self):
        import build as B                                       # Hartford and another team, by the plays and by the box
        self.assertEqual(B.diet_gate({"42": 59.4, "1": 38.0}, {"42": 40.7, "1": 38.4}), [("42", 59.4, 40.7)])
        self.assertEqual(B.diet_gate({"42": 40.7, "1": None}, {"42": 40.7}), [])

    def test_a_few_unplaced_twos_count_as_shots(self):
        import build as B                                       # made-up counts
        self.assertEqual(B.shot_diet({"rim": 40, "paint": 10, "mid": 4, "c3": 10, "ab3": 30, "none": 6}), (40.0, 14.0, 40.0))
        self.assertEqual(B.shot_diet({"rim": 40, "mid": 13, "ab3": 40, "none": 7}), (None, None, 40.0))
        self.assertEqual(B.shot_diet({}), (None, None, None))

    def test_a_man(self):
        import numpy as np
        from placed import placed
        # Joel Soriano 2022-23: 181 of his 280 shots were in a zone, 164 at the rim; made up: 100 twos with 10 and 11 unplaced
        self.assertEqual(list(placed(np.array([181.0, 90, 89, 0]), np.array([280.0, 100, 100, 0]))), [False, True, False, True])


class B619(unittest.TestCase):
    """A fifth year only for a man whose own record proves it, and no file when a source has gone missing."""
    def row(self, team="1", age=18.6, name="Al Bo", cls="Sr"):
        return dict(name=name, team=team, cls=cls, age=age, home="X", high="Y")

    def test_when_he_started(self):
        import collections
        import class_years as Q
        P = {y: self.row(age=18.6 + y - 2012) for y in range(2012, 2017)}
        old = {y: {**p, "age": p["age"] + 1} for y, p in P.items()}
        R = {y: {"a": {"1"}} if y >= 2012 else {} for y in range(2004, 2017)}
        say = lambda P=P, R=R, rec={}: Q.start("a", 2016, P, R, rec, collections.defaultdict(list))      # noqa: B006,E731
        self.assertEqual(say(), (2012, "age"))
        self.assertIsNone(say(P=old)[0], "19.6 in his first season here: he may have been somewhere before")
        self.assertEqual(say(P=old, rec={"a": ({2012}, False)}), (2012, "class"))
        self.assertIsNone(say(rec={"a": ({2012}, True)})[0], "on the junior college list")
        self.assertIsNone(say(rec={"a": ({2011}, False)})[0], "his class is not the season he came in")
        self.assertIsNone(say(R={**R, 2011: {"a": {"1"}}})[0], "on a roster the year before")
        self.assertIsNone(say(P={**P, 2014: self.row(name="Cy Do", age=20.6)})[0], "two names under one id")

    def test_a_missing_source_stops_it(self):
        import class_years as Q
        d = {2025: dict(season="2025-26", of=1000, men={str(i): 5 for i in range(91)})}
        seen, ok = {"age": (1832, .99)}, {2024: (364, 368, .19), 2025: (370, 416, .16)}
        self.assertEqual(Q.gate(d, seen, {}, ok), [])
        for bad in ({**ok, 2024: (300, 368, .19)}, {**ok, 2024: (364, 197, .19)}, {**ok, 2024: (364, 368, .17)}, {**ok, 2025: (370, 416, .1)}):
            self.assertEqual(len(Q.gate(d, seen, {}, bad)), 1)
        self.assertTrue(Q.gate(d, {"age": (1832, .98)}, {}, ok) and Q.gate(d, {}, {}, ok))
        self.assertTrue(Q.gate({2025: {**d[2025], "of": 1200}}, seen, {}, ok), "under 8% proven")
        self.assertTrue(Q.gate(d, seen, {2025: dict(men=dict.fromkeys(range(110)))}, ok), "far fewer than the last file")


if __name__ == "__main__":
    unittest.main(verbosity=2)
