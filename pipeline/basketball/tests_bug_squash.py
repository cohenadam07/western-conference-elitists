"""Checks for the Dec 8 2026 bug squash, wave 1 (B10, B11, B09/B24/B43, B51). Offline: one cached ESPN game
(coaching/fixtures) and made-up rows. Each check fails on the bug it is named for.

    python3 pipeline/basketball/tests_bug_squash.py
"""
import copy
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))
sys.path.insert(0, os.path.join(HERE, "..", "dataroom"))
FIXTURE = os.path.join(HERE, "coaching", "fixtures", "espn-401809234.json.gz")   # MIL at ... 2025-26, ESPN's feed as normalized


def game():
    return json.load(gzip.open(FIXTURE, "rt"))


class B10(unittest.TestCase):
    """Two meetings on consecutive nights: each keeps its own ESPN id (POR-OKC Nov 10/11 2026)."""

    def rows(self):
        out = []
        for date, nba in (("2026-11-10", "0022600216"), ("2026-11-11", "0022600226")):
            for team, opp in (("POR", "OKC"), ("OKC", "POR")):
                out.append(dict(team=team, opp=opp, date=date, type="RS", nba_gid=None))
        return out

    def test_join_keeps_both_games(self):
        import context as X
        from collections import defaultdict
        games = [dict(gid="401909965", date="2026-11-10", home="POR", away="OKC", stype=2),
                 dict(gid="401909975", date="2026-11-11", home="POR", away="OKC", stype=2)]
        by_day = defaultdict(list)
        for g in games:
            by_day[(g["date"], frozenset((g["home"], g["away"])))].append(g)
        rows = X.join_espn(self.rows(), {}, by_day)
        got = {(r["date"], r["team"]): r["gid"] for r in rows}
        self.assertEqual(got[("2026-11-10", "POR")], "401909965")
        self.assertEqual(got[("2026-11-11", "POR")], "401909975")
        self.assertEqual(got[("2026-11-11", "OKC")], "401909975")
        self.assertEqual(len({r["gid"] for r in rows}), 2)

    def test_a_game_espn_lacks_is_left_unjoined_not_given_the_nights_before(self):
        """The feed has Nov 10 but not yet Nov 11: the second night's rows stay without an id (the
        refresh's game_ids_check then refuses to publish), never Nov 10's id (reviewer, Dec 8)."""
        import context as X
        from collections import defaultdict
        g = dict(gid="401909965", date="2026-11-10", home="POR", away="OKC", stype=2)
        by_day = defaultdict(list)
        by_day[(g["date"], frozenset(("POR", "OKC")))].append(g)
        rows = X.join_espn(self.rows(), {}, by_day)
        got = {(r["date"], r["team"]): r.get("gid") for r in rows}
        self.assertEqual(got[("2026-11-10", "POR")], "401909965")
        self.assertEqual(got[("2026-11-10", "OKC")], "401909965")
        self.assertIsNone(got.get(("2026-11-11", "POR")))
        self.assertIsNone(got.get(("2026-11-11", "OKC")))

    def test_a_date_off_by_one_still_finds_its_own_game(self):
        import context as X
        from collections import defaultdict
        g = dict(gid="401909999", date="2026-11-16", home="MIN", away="POR", stype=2)
        by_day = defaultdict(list)
        by_day[(g["date"], frozenset(("MIN", "POR")))].append(g)
        rows = [dict(team="MIN", opp="POR", date="2026-11-17", type="RS", nba_gid=None),
                dict(team="POR", opp="MIN", date="2026-11-17", type="RS", nba_gid=None)]
        rows = X.join_espn(rows, {}, by_day)
        self.assertEqual([r["gid"] for r in rows], ["401909999", "401909999"])

    def test_gate_refuses_an_id_on_four_rows(self):
        import refresh_live as RL
        cols = ["gid", "team", "date", "type"]
        good = [["1", "POR", "2026-11-10", "RS"], ["1", "OKC", "2026-11-10", "RS"], ["2", "POR", "2026-11-11", "RS"], ["2", "OKC", "2026-11-11", "RS"]]
        bad = [["1", "POR", "2026-11-10", "RS"], ["1", "OKC", "2026-11-10", "RS"], ["1", "POR", "2026-11-11", "RS"], ["1", "OKC", "2026-11-11", "RS"]]
        proc = {"games": [dict(gid=1, stype=2), dict(gid=2, stype=2)]}
        with tempfile.TemporaryDirectory() as d:
            for name, rows, want in (("good", good, 0), ("bad", bad, 2)):
                p = os.path.join(d, name + ".json.gz")
                open(p, "wb").write(gzip.compress(json.dumps({"columns": cols, "rows": rows}).encode()))
                probs = RL.game_ids_check(p, proc)
                self.assertEqual(len(probs), want, probs)


class B11(unittest.TestCase):
    """A player with no NBA id stays in the box score (as a stand-in id) and the gate holds the finals."""

    def test_stand_in_ids(self):
        import cloud_refresh as CR
        self.assertEqual(CR.standin_id("4684682"), -4684682)
        self.assertTrue(CR.is_standin(-4684682))
        self.assertFalse(CR.is_standin(1643265))

    def test_idmap_keeps_an_unmatched_player_under_a_stand_in(self):
        """build_idmap itself: a player who has played with no NBA id gets minus his ESPN id (so his
        points stay in the box); a DNP gets nothing; a stand-in is never saved; a name matched only
        to a player off this season's index is used but not saved."""
        import json, tempfile
        import cloud_refresh as CR
        games = [dict(players=[dict(eid="11", name="Known Guy", team="UTA", dnp=False),
                               dict(eid="22", name="Nobody Here", team="UTA", dnp=False),
                               dict(eid="33", name="Bench Guy", team="UTA", dnp=True),
                               dict(eid="44", name="Back Again", team="UTA", dnp=False)])]
        known = {1643265: dict(name="Known Guy", team="UTA", src="mac", current=True),
                 1629651: dict(name="Back Again", team="BKN", src="index", current=False)}
        with tempfile.TemporaryDirectory() as d:
            old_ids, old_seed = CR.IDS, CR.SEED
            CR.IDS, CR.SEED = os.path.join(d, "espn_ids.json"), d
            try:
                idmap, unmatched, miss = CR.build_idmap(games, {}, known, log=lambda *a: None)
                saved = json.load(open(CR.IDS))
            finally:
                CR.IDS, CR.SEED = old_ids, old_seed
        self.assertEqual(idmap["11"], 1643265)
        self.assertEqual(idmap["22"], -22)
        self.assertNotIn("33", idmap)
        self.assertEqual(idmap["44"], 1629651)
        self.assertEqual([m[0] for m in miss], ["22"])
        self.assertEqual(sorted(saved), ["11"])

    def test_box_gate(self):
        import pandas as pd
        import cloud_refresh as CR

        class Tables:
            def __init__(self, rows):
                self.df = pd.DataFrame(rows, columns=["GAME_ID", "TEAM_ABBREVIATION", "PTS"])

            def player_games(self):
                return self.df
        g = [dict(gid="401910089", date="2026-12-03", home="POR", away="UTA", final={"POR": 120, "UTA": 109})]
        full = Tables([("401910089", "POR", 120), ("401910089", "UTA", 92), ("401910089", "UTA", 17)])
        short = Tables([("401910089", "POR", 120), ("401910089", "UTA", 92)])     # the dropped player's 17
        self.assertEqual(CR.box_gate(g, full), [])
        self.assertEqual([b["team"] for b in CR.box_gate(g, short)], ["UTA"])
        nofinal = [dict(g[0], final={})]
        self.assertEqual(len(CR.box_gate(nofinal, full)), 2)
        # no allow-list in the repo: every mismatch stops the publish until a person accepts it by name
        self.assertEqual(CR.box_allow(), {})


def stamp_rebounds(g, after):
    """Re-stamp every defensive rebound `after` seconds after the miss before it (None: leave them)."""
    import ext_pbp as XP
    g = copy.deepcopy(g)
    last_miss = None
    plays = g["plays"]
    for i, p in enumerate(plays):
        tid = int(p.get("tid") or 0)
        if p.get("shooting") and not p.get("scoring"):
            last_miss = (p["period"], p["clock"])
        if tid == XP.DREB_ID:
            if last_miss and last_miss[0] == p["period"] and after is not None:
                # never past the next play: a feed is in order (the clock runs down)
                nxt = next((q["clock"] for q in plays[i + 1:] if q["period"] == p["period"]), 0.0)
                p["clock"] = max(nxt, last_miss[1] - after)
    return g


class B09(unittest.TestCase):
    """Transition counts the same shots whichever way the feed stamps the rebound (B09, B24, B43)."""

    def counts(self, g):
        import gamefile as GF
        import ext_pbp as XP
        import espn_tables as T
        x = GF.game(g)
        a = sum(t["trans"][0] for t in x["team"].values())
        c = XP.game_counts(g, T.parse_game(g))
        b = sum(v.get("tr_fga", 0) for v in c.values())
        return a, b

    def test_same_count_at_the_miss_and_three_seconds_later(self):
        g = game()
        at_miss = self.counts(stamp_rebounds(g, 0.0))
        late = self.counts(stamp_rebounds(g, 3.0))
        self.assertGreater(at_miss[0], 0)
        self.assertEqual(at_miss, late)                  # counted from the rebound (the old rule): 18 vs 33 in this game
        self.assertEqual(at_miss[0], at_miss[1])         # the two Savants agree

    def test_counted_from_the_rebound_it_would_move(self):
        # the planted error: the old rule (7 s from the rebound) on the same two stampings
        import gamefile as GF
        keep = (GF.TRANS_MISS_SEC, GF.MISS_TO_REBOUND_MAX)
        try:
            GF.TRANS_MISS_SEC, GF.MISS_TO_REBOUND_MAX = 7.0, -1.0     # -1: never anchor on the miss
            g = game()
            self.assertNotEqual(self.counts(stamp_rebounds(g, 0.0))[0], self.counts(stamp_rebounds(g, 3.0))[0])
        finally:
            GF.TRANS_MISS_SEC, GF.MISS_TO_REBOUND_MAX = keep

    def test_the_window_is_ten_seconds_from_the_miss_in_both_savants(self):
        # decided Dec 8 2026: 10 s keeps 2017-18 to 2025-26 within .01 of what the site showed
        # (pipeline/basketball/coaching/transition_window.py recounts them against the live table)
        import ext_pbp as XP
        import gamefile as GF
        self.assertEqual((XP.TRANSITION_MISS_SECONDS, XP.TRANSITION_SECONDS), (10.0, 7.0))
        self.assertEqual((GF.TRANS_MISS_SEC, GF.TRANS_STEAL_SEC), (10.0, 7.0))

    def test_the_words_say_ten_seconds_of_the_miss_or_seven_of_a_steal(self):
        import importlib.util
        import ext_config as EC
        spec = importlib.util.spec_from_file_location("bcs_config", os.path.join(HERE, "coaching", "config.py"))
        CF = importlib.util.module_from_spec(spec); spec.loader.exec_module(CF)
        texts = [s["what"] for s in CF.STATS if s["key"] in ("trans", "o_trans")]
        texts += [m["what"] + " " + m["formula"] for m in EC.EXT_METRICS if m["key"] == "trfreq"]
        self.assertEqual(len(texts), 3)
        for t in texts:
            self.assertRegex(t, r"10 (seconds|s) of the (opponent's|team's own) (rebounded )?miss")
            self.assertRegex(t, r"7 (seconds|s) of a steal")
            self.assertNotIn("seven seconds", t)


class B51(unittest.TestCase):
    def test_area_and_range_hand_checked(self):
        import shot_areas as A
        # (zone, x, y) -> the NBA's own area and range for that shot (2025-26 shot chart)
        cases = [
            (("Restricted Area", 4, 20), ("Center(C)", "Less Than 8 ft.")),
            (("Above the Break 3", -225, 92), ("Left Side Center(LC)", "24+ ft.")),
            (("Above the Break 3", -81, 243), ("Left Side Center(LC)", "24+ ft.")),
            (("Above the Break 3", 30, 250), ("Center(C)", "24+ ft.")),
            # both sides of the 18-degree split (reviewer, Dec 8): in 2025-26 every above-the-break three
            # at 15-17 degrees is Center (1,842) and every one at 19-21 degrees a side (2,314)
            (("Above the Break 3", -72, 262), ("Center(C)", "24+ ft.")),        # -15.4 degrees
            (("Above the Break 3", 76, 262), ("Center(C)", "24+ ft.")),         # 16.2
            (("Above the Break 3", -81, 234), ("Left Side Center(LC)", "24+ ft.")),   # -19.1
            (("Above the Break 3", 99, 278), ("Right Side Center(RC)", "24+ ft.")),   # 19.6
            (("Right Corner 3", 228, 30), ("Right Side(R)", "24+ ft.")),
            (("Mid-Range", 0, 170), ("Center(C)", "16-24 ft.")),
            (("Mid-Range", -170, 20), ("Left Side(L)", "16-24 ft.")),
            (("In The Paint (Non-RA)", 10, 90), ("Center(C)", "8-16 ft.")),
        ]
        for (z, x, y), want in cases:
            self.assertEqual((A.area(z, x, y), A.zone_range(z, x, y)), want, (z, x, y))

    def test_assisted_join(self):
        import pandas as pd
        import nba_assisted as NA
        shots = pd.DataFrame([
            ("2004-11-03", "NJN", 1, 600, 1), ("2004-11-03", "NJN", 1, 500, 1), ("2004-11-03", "NJN", 1, 400, 0),
            ("2004-11-03", "BOS", 2, 300, 1), ("2004-11-03", "BOS", 2, 100, 1)],
            columns=["date", "team", "period", "seconds_left", "made"])
        es = pd.DataFrame([
            ("2004-11-03", "NJ", -1, 1, 600.4, 1, True),       # same second, ESPN's code for the Nets
            ("2004-11-03", "NJ", -1, 1, 502.0, 1, False),      # two seconds off
            ("2004-11-03", "NJ", -1, 1, 400.0, 0, None),
            ("2004-11-03", "BOS", -1, 2, 300.9, 1, True),
            ("2004-11-03", "BOS", -1, 2, 90.0, 1, True)],      # ten seconds off: not the same shot
            columns=["date", "team", "player_id", "period", "clock", "made", "ast"])
        got = NA.flags("2004-05", shots, es=es, log=lambda *a: None, min_match=0)
        self.assertEqual(got, [1, 0, None, 1, None])
        # before 2003-04: none (2002-03's ESPN play-by-play matches only 79.8% of made shots)
        self.assertEqual(NA.flags("2002-03", shots, es=es, log=lambda *a: None), [None] * 5)
        # 3 of 4 made shots is under the 98% a season needs: the build stops instead of publishing partial flags
        with self.assertRaises(RuntimeError):
            NA.flags("2004-05", shots, es=es, log=lambda *a: None)
        # and a season with no ESPN copy where the build runs stops too, rather than publishing all-null flags
        old = NA.CACHE
        NA.CACHE = "/nonexistent-espn-cache"
        try:
            with self.assertRaises(RuntimeError):
                NA.flags("2004-05", shots, log=lambda *a: None)
        finally:
            NA.CACHE = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
