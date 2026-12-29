"""
tools/savant-ballscreens/test_ball_screens.py: the NBA's Ball Screen Actions on NBA Savant
(pipeline/basketball/ball_screens.py). Run by check.mjs (npm run check:savant-ballscreens).

1. Real rows (fixture_den_2026-27.json, Denver 2026-27 as stats.nba.com served them on Dec 18 2026)
   pass the checks, and the role sums match the second calculation: the same totals summed league-wide
   by separate JavaScript in the browser.
2. Hand-worked cases: Murray as the ball handler, Jokic as the screener and as the screener's defender,
   the Murray-Jokic pair on the panel, Denver's team block.
3. The failure path: a broken partition, coverage rows over the All row or short by more than two,
   a missing team or a team whose pairs don't sit where they should: gate() returns None, raises the
   alarm in $SAVANT_ALARMS and sets the reason the season file shows.
"""
import json
import os
import sys
import tempfile
import unittest
from copy import deepcopy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline", "basketball"))
import ball_screens as BS  # noqa: E402

FX = json.load(open(os.path.join(HERE, "fixture_den_2026-27.json"), encoding="utf-8"))
OFF = [dict(zip(FX["offense"]["cols"], r)) for r in FX["offense"]["rows"]]
DEF = [dict(zip(FX["defense"]["cols"], r)) for r in FX["defense"]["rows"]]
TOFF = dict(zip(FX["team_cols"], FX["team_offense"]))
TDEF = dict(zip(FX["team_cols"], FX["team_defense"]))
MURRAY, JOKIC = 1627750, 203999


def league(team_row, scale_screens=1.1, scale_poss=1.3):
    """30 teams built from one row, each with one All pair row at the given ratios to its team row."""
    teams, pairs = [], []
    for i in range(30):
        t = dict(team_row, TEAM_ID=1610612700 + i, TEAM_ABBREVIATION=f"T{i:02d}")
        teams.append(t)
        pair = {"TEAM_ID": t["TEAM_ID"], "SC_DEF_COVERAGE": "All", "BALL_HANDLER_PLAYER_ID": 1, "SCREENER_PLAYER_ID": 2,
                "BALL_HANDLER_DEFENDER_PLAYER_ID": 1, "SCREENER_DEFENDER_PLAYER_ID": 2,
                "POSS": t["POSS"] * scale_poss, "PTS": t["PTS"] * scale_poss}
        for c in ("BALL_SCREENS",) + tuple(c for part in BS.PARTS.values() for c in part):
            pair[c] = t[c] * scale_screens
        pairs.append(pair)
    return teams, pairs


class RealRows(unittest.TestCase):
    def test_checks_pass(self):
        self.assertEqual(BS.check_pairs(OFF, "offense"), [])
        self.assertEqual(BS.check_pairs(DEF, "defense"), [])

    def test_second_calculation(self):
        off, dfn = BS.role_sums(OFF, "offense"), BS.role_sums(DEF, "defense")
        for who, role, sums, want in ((MURRAY, "h", off, FX["second_calc"]["murray_h"]),
                                      (JOKIC, "s", off, FX["second_calc"]["jokic_s"]),
                                      (JOKIC, "ds", dfn, FX["second_calc"]["jokic_ds"])):
            got = sums[who][role]
            for col, v in want.items():
                self.assertEqual(got[col], v, f"{who} {role} {col}")

    def test_team_rows_partition(self):
        teams, pairs = league(TOFF)
        self.assertEqual(BS.check_teams(pairs, teams, "offense"), [])
        teams, pairs = league(TDEF)
        self.assertEqual(BS.check_teams(pairs, teams, "defense"), [])


class HandWorked(unittest.TestCase):
    vals = BS.player_values(OFF, DEF, {MURRAY: 1500.0, JOKIC: 1600.0})

    def test_murray_handler(self):
        v = self.vals[MURRAY]
        # 747 screens as the handler over 13 pairs (465 of them Jokic's), 704 possessions, 889 points
        self.assertAlmostEqual(v["bsh75"][0], 747 / 1500 * 75)            # 37.35 per 75
        self.assertEqual(v["bsh75"][1], 1500.0)
        self.assertAlmostEqual(v["bshppp"][0], 889 / 704)                  # 1.263
        self.assertEqual(v["bshppp"][1], 704)
        self.assertAlmostEqual(v["bshrej"][0], 100 * 63 / 747)             # 8.4 % rejected
        self.assertAlmostEqual(v["bshrs"][0], 100 * 41 / 747)              # 5.5 % re-screens
        self.assertEqual(v["bshrej"][1], 747)

    def test_jokic_screener(self):
        v = self.vals[JOKIC]
        self.assertAlmostEqual(v["bss75"][0], 916 / 1600 * 75)             # 42.9 per 75
        self.assertAlmostEqual(v["bssppp"][0], 1047 / 864)                 # 1.212
        self.assertAlmostEqual(v["bssroll"][0], 100 * 521 / 916)           # 56.9 % roll
        self.assertAlmostEqual(v["bsspop"][0], 100 * 280 / 916)            # 30.6 % pop
        self.assertAlmostEqual(v["bssslip"][0], 100 * 29 / 916)
        self.assertAlmostEqual(v["bssghost"][0], 100 * 11 / 916)

    def test_jokic_screener_defense(self):
        v = self.vals[JOKIC]
        self.assertAlmostEqual(v["bsdsppp"][0], 837 / 734)                 # 1.140 allowed
        self.assertAlmostEqual(v["bsdsdrop"][0], 100 * 530 / 778)          # 68.1 % drop
        self.assertAlmostEqual(v["bsdssw"][0], 100 * 88 / 778)
        self.assertAlmostEqual(v["bsdsbl"][0], 100 * 49 / 778)
        self.assertEqual(v["bsdsdrop"][1], 778)

    def test_no_possessions_no_per75(self):
        v = BS.player_values(OFF, DEF, {})
        self.assertNotIn("bsh75", v[MURRAY])
        self.assertIn("bshppp", v[MURRAY])

    def test_panel(self):
        pan = BS.panels(OFF)[MURRAY]
        # the Murray-Jokic pair: 465 screens, 436 poss, 552 points; 36 rejected, 275 roll, 148 pop, 11 slip, 7 ghost
        self.assertEqual(pan["h"][0], [JOKIC, "Nikola Jokić", 465, 436, 1.27, 7.7, 59.1, 31.8, 2.4, 1.5])
        # partners with 10+ screens, at most six: Strawther (13) is the seventh, Jones (8) is under ten
        self.assertEqual([x[0] for x in pan["h"]], [JOKIC, 1628963, 203932, 1631128, 1629661, 201942])
        self.assertEqual(pan["n"][0], 747)
        # coverages on his screens (here only the Jokic pair has coverage rows): drop 281 of 465
        self.assertEqual(pan["cov"]["Drop"], [281, 60.4, 1.2])
        self.assertEqual(pan["cov"]["Switch"], [116, 24.9, 1.34])
        self.assertEqual(sum(c[0] for c in pan["cov"].values()), 465)
        jok = BS.panels(OFF)[JOKIC]
        self.assertEqual(jok["s"][0][:4], [MURRAY, "Jamal Murray", 465, 436])
        self.assertEqual(jok["n"][1], 916)

    def test_team_block(self):
        b = BS.team_block(TOFF, TDEF)
        self.assertEqual(b["o"]["per100"], 69.0)        # 1568 screens / 2273 team possessions
        self.assertEqual(b["o"]["ppp"], 1.185)          # 1464 / 1235
        self.assertEqual(b["o"]["roll"], 52.1)          # 817 / 1568
        self.assertEqual(b["o"]["rej"], 9.4)            # 147 / 1568
        self.assertEqual(b["d"]["drop"], 55.0)          # 890 / 1619
        self.assertEqual(b["d"]["ppp"], 1.177)          # 1464 / 1244 allowed
        self.assertEqual(b["d"]["swb"], 28.2)           # 456 / 1619 switches on the ball
        self.assertEqual(b["d"]["n"], 1619)


class FailurePath(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(delete=False)
        self.tmp.close()
        os.environ["SAVANT_ALARMS"] = self.tmp.name
        self.warned = self.tmp.name + ".warnings"
        os.environ["SAVANT_WARNINGS"] = self.warned
        BS.WHY.clear()
        BS._GATED.clear()
        self.teams_o, self.pairs_o = league(TOFF)
        self.teams_d, self.pairs_d = league(TDEF)

    def tearDown(self):
        os.environ.pop("SAVANT_ALARMS", None)
        os.environ.pop("SAVANT_WARNINGS", None)
        if os.path.exists(self.warned):
            os.unlink(self.warned)
        os.unlink(self.tmp.name)

    def bs(self, off=None, dfn=None, toff=None, tdef=None):
        # the real pair rows plus the synthetic league that satisfies the team checks
        return {"off": (off or OFF) + self.pairs_o, "def": (dfn or DEF) + self.pairs_d,
                "toff": toff or self.teams_o, "tdef": tdef or self.teams_d}

    def alarms(self):
        return open(self.tmp.name).read()

    def warnings(self):
        return open(self.warned).read() if os.path.exists(self.warned) else ""

    def test_clean_passes(self):
        got = BS.gate(self.bs(), "2026-27", log=lambda *_: None)
        self.assertIsNotNone(got)
        self.assertEqual(self.alarms(), "")
        self.assertNotIn("2026-27", BS.WHY)

    def assert_blocked(self, bs, needle):
        self.assertIsNone(BS.gate(bs, "2026-27", log=lambda *_: None))
        self.assertIn("ball screens 2026-27", self.alarms())
        self.assertIn(needle, self.alarms())
        self.assertEqual(set(BS.WHY["2026-27"]), set(BS.KEYS))

    def test_broken_partition(self):
        off = deepcopy(OFF)
        off[0]["SC_ROLL"] += 5
        self.assert_blocked(self.bs(off=off), "screener actions sum to 470")

    def test_coverage_over_all(self):
        off = deepcopy(OFF)
        off[2]["BALL_SCREENS"] += 1                     # Drop row: coverages now 466, All 465
        self.assert_blocked(self.bs(off=off), "coverage rows hold 466")

    def test_coverage_short_by_three(self):
        off = deepcopy(OFF)
        off[2]["BALL_SCREENS"] -= 3
        self.assert_blocked(self.bs(off=off), "coverage rows hold 462")

    def test_coverage_short_by_two_is_seen_and_allowed(self):
        off = deepcopy(OFF)
        off[2]["BALL_SCREENS"] -= 2                     # as in 77 real pairs (never more than two)
        self.assertIsNotNone(BS.gate(self.bs(off=off), "2026-27", log=lambda *_: None))

    def test_missing_team(self):
        self.assert_blocked(self.bs(toff=self.teams_o[:29]), "29 team rows, not 30")

    def test_pairs_off_the_team_row(self):
        teams, pairs = league(TOFF, scale_screens=1.5)
        self.pairs_o = pairs
        self.assert_blocked(self.bs(toff=teams), "BALL_SCREENS")

    def test_nothing_fetched(self):
        self.assertIsNone(BS.gate(None, "2026-27"))
        self.assertEqual(self.alarms(), "")


BEHIND = json.load(open(os.path.join(HERE, "fixture_team_table_behind.json"), encoding="utf-8"))["days"]


def real_day(day):
    """(pairs, teams) per side from a real day's totals: one All pair row a team, holding its pairs' sums."""
    out = {}
    for side in ("offense", "defense"):
        base, teams, pairs = (TOFF if side == "offense" else TDEF), [], []
        for tid, ab, gp, scr, poss, pgp, pscr, pposs in BEHIND[day][side]:
            def row(n, p, g):
                r = dict(base, TEAM_ID=tid, TEAM_ABBREVIATION=ab, GP=g, POSS=p, BALL_SCREENS=n)
                for part in BS.PARTS.values():
                    r.update({c: 0 for c in part}, **{part[0]: n})
                return r
            teams.append(row(scr, poss, gp))
            pairs.append(dict(row(pscr, pposs, pgp), SC_DEF_COVERAGE="All", BALL_HANDLER_PLAYER_ID=1, SCREENER_PLAYER_ID=2,
                              BALL_HANDLER_DEFENDER_PLAYER_ID=1, SCREENER_DEFENDER_PLAYER_ID=2))
        out[side] = (pairs, teams)
    return dict(off=out["offense"][0], toff=out["offense"][1], **{"def": out["defense"][0]}, tdef=out["defense"][1])


class TeamTableBehind(FailurePath):
    """B510: the NBA served the same team table every day from Dec 18 2026 while the pair table went on."""
    def played(self, day):
        return {int(k): v for k, v in BEHIND[day]["played"].items()}

    def gate(self, bs, played):
        return BS.gate(bs, "2026-27", lambda *_: None, lambda: played)

    def test_the_real_days(self):
        for day, off, dfn in (("2026-12-18", 2, 3), ("2026-12-23", 20, 13)):
            bs = real_day(day)
            self.assertEqual(len(BS.teams_behind(bs["off"], bs["toff"])), off)
            self.assertEqual(len(BS.teams_behind(bs["def"], bs["tdef"])), dfn)
            got = self.gate(bs, self.played(day))
            self.assertEqual((got["off"], got["def"]), (bs["off"], bs["def"]))     # the players' numbers go out
            self.assertEqual((got["toff"], got["tdef"]), ([], []))                 # the stale team rows don't
            self.assertNotIn("2026-27", BS.WHY)
            self.assertIn("team table is behind", BS.TEAM_WHY["2026-27"])
        self.assertEqual(self.warnings().count("team numbers withheld"), 2)        # the light goes amber
        self.assertEqual(self.alarms(), "")                                        # and the run stays green: no check failed
        self.assertEqual(BS.team_blocks(got["toff"], got["tdef"]), {})

    def test_with_no_warnings_file_it_is_an_alarm(self):
        os.environ.pop("SAVANT_WARNINGS")
        self.gate(real_day("2026-12-23"), self.played("2026-12-23"))
        self.assertIn("team numbers withheld", self.alarms())

    def test_in_step_is_not_behind(self):
        self.assertEqual(BS.teams_behind(OFF, [TOFF]) + BS.teams_behind(DEF, [TDEF]), [])
        self.assertIsNotNone(self.gate(self.bs(), {}))
        self.assertNotIn("2026-27", BS.TEAM_WHY)

    def blocked(self, change, played=None, needle="per game"):
        bs = real_day("2026-12-23")
        change(bs)
        self.assertIsNone(self.gate(bs, self.played("2026-12-23") if played is None else played))
        self.assertIn(needle, self.alarms())
        self.assertEqual(self.warnings(), "")               # a failed check is red, stale team table or not
        self.assertEqual(set(BS.WHY["2026-27"]), set(BS.KEYS))
        self.assertNotIn("2026-27", BS.TEAM_WHY)

    @staticmethod
    def scale(k):
        def go(bs):
            r = bs["off"][0]
            for c in ("BALL_SCREENS", "POSS") + tuple(c for part in BS.PARTS.values() for c in part):
                r[c] *= k
        return go

    def test_too_many_pair_screens_still_blocks(self):
        self.blocked(self.scale(1.3))

    def test_too_few_pair_screens_still_blocks(self):
        self.blocked(self.scale(0.8))

    def test_no_game_counts_blocks(self):
        self.blocked(lambda bs: None, {}, "has 0 games played")

    def test_the_team_page_gets_the_reason(self):
        import types
        import teams_engine as TE
        bs = real_day("2026-12-23")
        fake = types.SimpleNamespace(ball_screens=lambda s: bs, team_games=lambda s: self.played("2026-12-23"), team_ids=lambda: [1, 2])
        old, sys.modules["ext_fetch"] = sys.modules.get("ext_fetch"), fake
        try:
            got = TE.ball_screen_blocks("2026-27")
        finally:
            if old is None:
                del sys.modules["ext_fetch"]
            else:
                sys.modules["ext_fetch"] = old
        self.assertEqual(got, {t: {"why": "not shown: the NBA's 2026-27 team table is behind its player table"} for t in (1, 2)})


if __name__ == "__main__":
    unittest.main(verbosity=1)
