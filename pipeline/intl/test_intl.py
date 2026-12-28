"""test_intl.py — the pipeline's own rules, on small made-up games. No network, no private files, no birthdates of
real people (every name, date and score below that is not marked as real is made up).

    python3 pipeline/intl/test_intl.py          (npm run check:savant-intl runs it)
    INTL_PIPELINE=<dir>/pipeline python3 ...    the same tests against another checkout's pipeline
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("INTL_PIPELINE") or os.path.dirname(HERE))
os.environ["INTL_OUT"] = tempfile.mkdtemp(prefix="intl-test-")

import pandas as pd  # noqa: E402

from intl import aggregate as A  # noqa: E402
from intl import identity as ID  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import ratings as RT  # noqa: E402
from intl import rebuild as R  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl import xfg as XF  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

ZERO = {k: 0 for k in ("points", "fieldGoalsMade2", "fieldGoalsMade3", "fieldGoalsAttempted2", "fieldGoalsAttempted3",
                       "freeThrowsMade", "freeThrowsAttempted", "offensiveRebounds", "defensiveRebounds", "totalRebounds",
                       "assistances", "turnovers", "steals", "blocksFavour", "blocksAgainst", "foulsCommited",
                       "foulsReceived", "plusMinus", "valuation")}


def line(code, minutes, start=False, name=None, **stats):
    """One man's box row, as the feed writes it."""
    return {"player": {"person": {"code": code, "name": name or f"MADE UP, {code}"}, "dorsal": code[-2:]},
            "stats": dict(ZERO, timePlayed=minutes * 60, startFive=start, **stats)}


def normalized(local, road, hs=80, as_=70, season="2003-04", league="eurocup"):
    """normalize() over made-up raw files, read from memory."""
    raw = {"stats": {"local": {"players": local, "team": {}}, "road": {"players": road, "team": {}}}}
    keep = el.http.read
    el.http.read = lambda path: raw.get(path.split(".")[-3])
    try:
        row = {"local": {"club": {"code": "AAA", "name": "A"}, "score": hs}, "road": {"club": {"code": "BBB", "name": "B"}, "score": as_}}
        return el.normalize("U", "U2003", 1, row, league, season)
    finally:
        el.http.read = keep


def five(prefix, minutes=40):
    return [line(f"{prefix}{i}", minutes, True, points=10, fieldGoalsMade2=5, fieldGoalsAttempted2=10) for i in range(5)]


class HeightsAndWeights(unittest.TestCase):
    """B307: a height or weight no person has is not listed."""

    def collect(self, lists):
        """collect() over made-up season lists: {season year: [person]}."""
        keep = el.season_codes, el.people
        el.season_codes = lambda comp, year, refresh=False: [str(year)] if comp == "E" and year in lists else []
        el.people = lambda comp, code, refresh=False: [{"person": p, "club": {"code": "AAA"}} for p in lists[int(code)]]
        try:
            return ID.collect()[0]
        finally:
            el.season_codes, el.people = keep

    def test_impossible_values_are_not_listed(self):
        p = self.collect({2024: [{"code": "T1", "name": "SLIP, HEIGHT", "height": 2, "weight": 90},
                                 {"code": "T2", "name": "SLIP, WEIGHT", "height": 201, "weight": 10},
                                 {"code": "T3", "name": "POUNDS, IN", "height": 77, "weight": 187},
                                 {"code": "T4", "name": "SMALL, REAL", "height": 160, "weight": 50},
                                 {"code": "T5", "name": "BIG, REAL", "height": 229, "weight": 143}]})
        got = {i: (v.get("ht"), v.get("wt")) for i, v in p.items()}
        self.assertEqual(got, {"elT1": (None, 90), "elT2": (201, None), "elT3": (None, None), "elT4": (160, 50), "elT5": (229, 143)})

    def test_an_old_bundle_cannot_put_one_back(self):
        people = {"elT1": {"ht": 19, "wt": 80}, "elT2": {"ht": 200, "wt": 205}, "elT3": {}}
        ID.drop_impossible(people)
        self.assertEqual(people, {"elT1": {"wt": 80}, "elT2": {"ht": 200}, "elT3": {}})


class OneManOneId(unittest.TestCase):
    """B300: one man the feed gave two codes is one player, and a new pair stops the build."""

    def setUp(self):
        self.keep = getattr(el, "same_player", None)
        el.same_player = lambda: {"OLD1": "NEW1"}

    def tearDown(self):
        el.same_player = self.keep

    def test_the_retired_code_is_filed_under_the_kept_one(self):
        g = normalized([line("OLD1", 40, True)] + five("H")[1:], five("V"))
        self.assertEqual({p["eid"] for p in g["players"]}, {"NEW1", "H1", "H2", "H3", "H4", "V0", "V1", "V2", "V3", "V4"})

    def test_two_codes_in_one_box_score_are_two_men(self):
        with self.assertRaises(ValueError):
            normalized([line("OLD1", 40, True), line("NEW1", 40, True)] + five("H")[2:], five("V"))

    def test_an_older_bundles_ids_follow_him(self):
        self.assertEqual(ID.by_kept_id({"elOLD1": 1, "elX": 2}), {"elNEW1": 1, "elX": 2})
        self.assertEqual(ID.by_kept_id({"elOLD1": "2024-25", "elNEW1": "2019-20"}, max), {"elNEW1": "2024-25"})

    def test_the_gate_names_a_new_pair(self):
        p = {"elA": {"name": "LUO, HANCHÉN", "bdate": "1990-05-05"}, "elB": {"name": "HANCHEN, LUO", "bdate": "1990-05-05"},
             "elC": {"name": "LUO, HANCHEN", "bdate": "1990-05-06"}, "elD": {"name": "LUO, HANCHEN"}}
        self.assertEqual([x[:2] for x in ID.same_man_private(p)], [("elA", "elB")])

    def test_the_gate_reads_published_ages(self):
        d = tempfile.mkdtemp()
        for lbl, players in (("2024-25", [("elA", "Same Name", 20.0), ("elB", "Other Man", 20.0)]),
                             ("2025-26", [("elC", "Same Name", 21.0), ("elD", "Other Man", 23.0)])):
            os.makedirs(os.path.join(d, "eurocup", lbl))
            with gzip.open(os.path.join(d, "eurocup", lbl, "players.json.gz"), "wt") as f:
                json.dump({"players": [{"id": i, "name": n, "age": a} for i, n, a in players]}, f)
        self.assertEqual([x[:2] for x in ID.same_man_public(d)], [("elA", "elC")])

    def test_the_list_holds_codes_and_names_only(self):
        with open(os.path.join(HERE, "manual", "same_player.csv")) as f:
            text = f.read()
        self.assertEqual(text.splitlines()[0], "code,name,kept_code,kept_name,verdict,evidence")
        self.assertNotRegex(text, r"\d{4}-\d{2}-\d{2}|\b(19|20)\d\d(?!-\d\d\b)\b", "no date, no birth year")


def meta(*games):
    return {f"G{i}": {"home": h, "away": a, "teams": {h: {"score": hs}, a: {"score": as_}}} for i, (h, hs, a, as_) in enumerate(games)}


class Records(unittest.TestCase):
    """B301: a team's record is its final scores."""

    def test_every_final_counts_and_a_level_leg_is_a_draw(self):
        r = RT.records(meta(("AAA", 91, "BBB", 91), ("AAA", 20, "BBB", 0), ("CCC", 70, "AAA", 80)))
        self.assertEqual({t: (x["gp"], x["w"], x["l"], x["d"]) for t, x in r.items()},
                         {"AAA": (3, 2, 0, 1), "BBB": (2, 0, 1, 1), "CCC": (1, 0, 1, 0)})

    def test_luck_is_wins_above_the_points(self):
        r = RT.records(meta(("AAA", 81, "BBB", 80), ("BBB", 80, "AAA", 81), ("AAA", 60, "BBB", 62), ("BBB", 79, "AAA", 79)))
        self.assertAlmostEqual(r["AAA"]["luck"] + r["BBB"]["luck"], 0, places=9)
        self.assertGreater(r["AAA"]["luck"], 0.4)      # 2-1-1 on level points


class NoMinutes(unittest.TestCase):
    """B303: a man the box has playing in no time at all keeps his game."""

    def test_the_play_by_play_fills_the_hole_or_nothing_does(self):
        self.assertAlmostEqual(R.missing_minutes(26.67, 173.3), 26.67)       # real: EuroCup 2024-25 game 106
        self.assertAlmostEqual(R.missing_minutes(30.0, 195.0), 30.0)         # one overtime
        self.assertIsNone(R.missing_minutes(40.0, 200.0))                     # no hole: a man read as on all game
        self.assertIsNone(R.missing_minutes(38.0, 173.6))                     # real: Next Gen 2008-09, 11 minutes over
        self.assertIsNone(R.missing_minutes(0.0, 200.0))

    def test_box_only_game_keeps_him_with_minutes_unknown(self):
        g = normalized(five("H") + [line("H9", 0, points=4, freeThrowsMade=4, freeThrowsAttempted=4), line("H8", 0),
                                    line("H7", 0, foulsCommited=1)], five("V"))
        rows = {r["eid"]: r for r in R.box_only(g)["rows"]}
        self.assertIn("H9", rows)
        self.assertEqual((rows["H9"]["min"], rows["H9"]["poss"], rows["H9"]["pts"]), (None, None, 4))
        self.assertNotIn("H8", rows, "no line at all: he sat")
        self.assertNotIn("H7", rows, "a lone foul can be a bench technical")


def season_files(rows, team, shots=None):
    d = os.path.join(SZ.OUT, "eurocup", "2024-25")
    os.makedirs(d, exist_ok=True)
    for name, obj in (("rows", rows), ("team", team), ("games", {}), ("game_gates", []), ("shots", shots or [])):
        with gzip.open(os.path.join(d, f"{name}.json.gz"), "wt") as f:
            json.dump(obj, f)


class Rates(unittest.TestCase):
    def test_unknown_minutes_count_the_game_and_stay_out_of_every_rate(self):
        g = normalized(five("H") + [line("H9", 0, points=4, freeThrowsMade=4, freeThrowsAttempted=4, valuation=4)], five("V"))
        r = R.box_only(g)
        season_files(r["rows"], r["team"])
        t, rt = A.player_table("eurocup", "2024-25", gt=False)
        self.assertEqual(t.games["H9"], 1)
        self.assertEqual(rt.pir["H9"], 4)
        self.assertTrue(pd.isna(rt.pts["H9"]) and pd.isna(rt.ft["H9"]) and pd.isna(rt.usg["H9"]))
        self.assertAlmostEqual(t["min"]["H0"], 40)
        # nor do his shots of that game, or of one whose box does not have him, count in his zones
        shot = lambda eid, gid: {"eid": eid, "gid": gid, "x": 0.0, "y": 100.0, "three": False, "made": True, "since_change": 9.0}  # noqa: E731
        gid = r["rows"][0]["gid"]
        t, _ = A.player_table("eurocup", "2024-25", gt=True, shots=[shot("H0", gid), shot("H9", gid), shot("H0", "OTHER")])
        self.assertEqual((t.n_loc["H0"], t.n_loc["H9"]), (1, 0))

    def test_garbage_time_shots_leave_the_zone_table(self):
        """B304."""
        shot = lambda made, garbage: {"eid": "H0", "gid": "G", "x": 0.0, "y": 100.0, "three": False, "made": made,  # noqa: E731
                                      "ast": None, "garbage": garbage, "since_change": 9.0, "after_oreb": False,
                                      "poss_start": "made", "home": True, "fb": None}
        shots = [shot(True, False), shot(False, False), shot(True, True), shot(True, True)]
        out, all_ = A.shot_counts(shots, "2024-25", False)["H0"], A.shot_counts(shots, "2024-25", True)["H0"]
        self.assertEqual((out["n_loc"], out["fgm_pbp"], all_["n_loc"], all_["fgm_pbp"]), (2, 1, 4, 3))
        season_files([], [], shots)
        era = XF.era("2024-25")
        flat = {era: {"coef": [0.0], "intercept": 0.0, "cols": ["d"], "comps": []}}      # xFG 50% on every shot
        self.assertEqual(XF.shotmaking("eurocup", "2024-25", flat)["H0"], (0.0, 2))
        self.assertEqual(XF.shotmaking("eurocup", "2024-25", flat, gt=True)["H0"], (25.0, 4))


def play(n, team, eid, kind, clock, period=1, minute=1, made=None):
    return {"i": n, "n": n, "period": period, "clock": clock, "minute": minute, "team": team, "eid": eid, "kind": kind, "made": made,
            "x": 0.0, "y": 100.0, "zone": None, "fb": None, "sc": None, "pot": None, "in_shotfile": True}


class Clocks(unittest.TestCase):
    """B394, B395: the feed's wrong minutes, and the seasons whose clock has no seconds."""

    def clocks(self, plays):
        el.fix_clocks(plays)
        return [p["clock"] for p in plays]

    def test_a_stuck_minute_is_read_from_the_minute_field(self):
        # real shape: EuroCup 2013-14, second quarter, minutes 11 to 13 stamped 11:00, 10:07, 10:55, 10:45
        q2 = [play(i, "AAA", "H0", "fg2", c, 2, m) for i, (c, m) in enumerate([(660.0, 11), (607.0, 11), (655.0, 12), (645.0, 13)])]
        self.assertEqual(self.clocks(q2), [600.0, 547.0, 535.0, 465.0])
        ot = [play(0, "AAA", "H0", "fg2", 645.0, 5, 42)]
        self.assertEqual(self.clocks(ot), [225.0])

    def test_a_sound_quarter_is_left_alone(self):
        q = [play(0, "AAA", "H0", "fg2", 600.0, 2, 11), play(1, "AAA", "H0", "fg2", 465.0, 2, 14)]       # a late minute stays the clock's
        self.assertEqual(self.clocks(q), [600.0, 465.0])

    def test_a_club_under_another_code_is_that_club(self):
        men = [{"eid": f"H{i}", "team": "JMA"} for i in range(5)] + [{"eid": f"V{i}", "team": "BBB"} for i in range(5)]
        plays = [play(0, "JAM", "H0", "fg2", 500.0), play(1, "BBB", "V0", "fg2", 490.0)]
        self.assertEqual(el.fix_team_codes(plays, ("JMA", "BBB"), men), "JAM->JMA")
        self.assertEqual(plays[0]["team"], "JMA")
        other_game = [play(0, "CCC", "X0", "fg2", 500.0), play(1, "BBB", "V0", "fg2", 490.0)]
        self.assertIsNone(el.fix_team_codes(other_game, ("JMA", "BBB"), men), "another game's plays are nobody's here")

    def test_a_clock_that_stands_still_says_nothing_of_transition(self):
        # real shape: Next Gen 2012-13 game 12, every play of a minute stamped 10:59, so 92% of its shots read as transition
        def game(clock):
            shots = [{"eid": "H0", "gid": "G", "period": 1 + i // 30, "clock": clock(i), "x": 0.0, "y": 100.0, "three": False, "made": False,
                      "since_change": 1.0} for i in range(120)]
            gate = {}
            R.stuck_clock(shots, gate)
            return gate["same_clock"], A.shot_counts(shots, "2012-13")["H0"]
        same, c = game(lambda i: 599.0 - 60 * (i % 30 // 3))
        self.assertEqual((same, c["n_loc"], c.get("n_ord"), c.get("fb")), (1.0, 120, None, None))
        same, c = game(lambda i: 599.0 - 19 * (i % 30))
        self.assertEqual((same, c["n_loc"], c["n_ord"], c["fb"]), (0.0, 120, 120, 120))

    def test_a_clock_without_seconds_is_told(self):
        from intl import build as B
        self.assertTrue(B.no_seconds({"whole_minutes": 0.99}))
        self.assertFalse(B.no_seconds({"whole_minutes": 0.03}) or B.no_seconds({"tier": "box"}))


class NoPossessions(unittest.TestCase):
    """B396: a game whose plays cannot be cut into possessions takes them from its box score."""

    def test_a_box_filed_as_one_minute_of_plays(self):
        g = normalized(five("H"), five("V"), season="2012-13")
        g["plays"] = [play(i, t, f"{h}{i % 5}", "fg2", 598.0, made=i % 10 < 5)
                      for i, (t, h) in enumerate([("AAA", "H")] * 50 + [("BBB", "V")] * 50)]
        r = R.rebuild_game(g)
        self.assertTrue(r["gate"]["poss_from_box"])
        self.assertEqual({t["team"]: t["poss"] for t in r["team"]}, {"AAA": 50, "BBB": 50})
        self.assertTrue(all(abs(x["poss"] - 50) < 1e-9 and x["est_poss"] for x in r["rows"]))
        self.assertEqual((r["stints"], r["poss"], len(r["shots"])), ([], [], 100))
        self.assertFalse(SZ.game_clean(r["gate"]))
        c = A.shot_counts(r["shots"], "2012-13")["H0"]
        self.assertEqual((c["n_loc"], c.get("n_ord"), c.get("uast_m")), (10, None, None), "where he shot, not when or off whose pass")

    def test_a_season_far_from_the_formula_stops_the_build(self):
        g = {"has_pbp": True, "box_players": 1, "box_match": 1, "five": {}, "minutes_players": 1, "minutes_within": 1, "shotfile_fgm": 1,
             "box_fgm": 1, "assists": 0, "assists_linked": 0, "team_minutes_ok": True, "poss_ratio": .93, "poss_est": {"A": 100.0, "B": 100.0}}
        s = SZ.season_gates([dict(g, gid=str(i), poss={"A": 93, "B": 93}) for i in range(30)], True)
        self.assertFalse(s["pass_poss"])
        self.assertTrue(SZ.season_gates([dict(g, gid=str(i), poss={"A": 98, "B": 98}) for i in range(30)], True)["pass_poss"])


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
        from intl import adjust as AJ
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

        from intl import adjust as AJ
        b, w = np.array([-.05, -.02, 0.0, .09]), np.array([10.0, 10.0, 30.0, 10.0])
        lv = AJ.level_at(.02, b, w)
        self.assertAlmostEqual(float(np.average(np.maximum(lv + b, 0.0), weights=w)), .02, 10)
        self.assertLess(lv + b[0], 0)                                # the case: he is under zero before the lift
        self.assertAlmostEqual(AJ.level_at(.5, b, w), .5 - float(np.average(b, weights=w)), 12)      # nobody under zero: the plain level


class RostersAndShownValues(unittest.TestCase):
    """B525, B526: a man who moved is on both rosters with what he did for each; a career row prints the card's number."""

    def test_a_man_who_moved(self):
        from intl import build as B
        df = pd.DataFrame([("P1", "BAY", "g1", 20.0), ("P1", "BAY", "g2", 10.5), ("P1", "TEL", "g3", 30.0), ("P2", "TEL", "g3", 5.0),
                           ("P3", "TEL", "g3", None), ("p2", "TEL", "g4", 4.0)], columns=["eid", "team", "gid", "min"])
        keep, B.ID.wid_for = B.ID.wid_for, lambda league, e: e.upper()      # the feed's P2 and p2 are one man
        try:
            self.assertEqual(B.rosters("euroleague", df), {"BAY": [["P1", 30.5, 2]], "TEL": [["P1", 30.0, 1], ["P2", 9.0, 2], ["P3", None, 1]]})
        finally:
            B.ID.wid_for = keep

    def test_the_card_s_number(self):
        from intl import build as B
        p = {"adj": [26.4, None, 0.0], "raw": [25.1, 7.0, 3.0]}
        self.assertEqual([B.shown(p, i) for i in range(3)], [26.4, 7.0, 0.0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
