"""B214 and B217: play-type shares. Golden State and Milwaukee read 0.0% on hundreds of possessions (the NBA sent
POSS_PCT 0), and a traded player's shares were added across teams (Doncic 2024-25: 129.5% in all).

    python3 pipeline/basketball/tests_b214.py

The rows are the NBA's: Golden State's 2026-27 offense on Dec 21 2026, Doncic's 2024-25 offense, Irving's 2022-23 defense.
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ext_engine as XE  # noqa: E402
import ext_fetch as F  # noqa: E402
import extras_engine as X  # noqa: E402
import savant_engine as E  # noqa: E402
import teams_engine as TE  # noqa: E402

DAL, LAL, BKN, GSW = 1610612742, 1610612747, 1610612751, 1610612744
LUKA, KYRIE = 1629029, 202681
GSW_O = dict(Isolation=(145, 0), Transition=(487, .153), PRBallHandler=(495, 0), PRRollman=(144, .045), Postup=(80, .025),
             Spotup=(812, .255), Handoff=(142, .045), Cut=(307, .096), OffScreen=(173, 0), OffRebound=(158, 0), Misc=(239, 0))
DONCIC = [(DAL, "Transition", 108, .179, 1.139, .516), (LAL, "Isolation", 174, .226, 1.063, .861), (DAL, "Isolation", 89, .148, 1.056, .836),
          (LAL, "PRBallHandler", 236, .307, .932, .694), (DAL, "PRBallHandler", 224, .372, .964, .757),
          (LAL, "Postup", 35, .046, 1.086, .743), (DAL, "Postup", 27, .045, .519, .021), (DAL, "Spotup", 55, .091, 1.2, .836),
          (DAL, "Handoff", 39, .065, 1.333, .975), (LAL, "Handoff", 30, .039, 1.033, .689), (DAL, "Cut", 10, .017, 1.5, .872),
          (LAL, "OffScreen", 25, .033, 1.56, .986), (DAL, "OffScreen", 15, .025, 1.2, .862), (DAL, "OffRebound", 10, .017, .9, .167),
          (DAL, "Misc", 22, .037, .682, .837)]
IRVING_D = [(DAL, "Isolation", 13, .063, .769, .9), (BKN, "Isolation", 45, .087, .778, .9), (DAL, "PRBallHandler", 76, .370, .921, .5),
            (BKN, "PRBallHandler", 164, .320, .884, .5), (BKN, "PRRollman", 11, .021, .727, .9), (DAL, "Postup", 12, .058, 1.333, .1),
            (BKN, "Postup", 42, .081, .857, .5), (DAL, "Spotup", 67, .324, .836, .9), (BKN, "Spotup", 146, .283, 1.062, .4),
            (DAL, "Handoff", 13, .063, .923, .5), (BKN, "Handoff", 35, .068, .914, .5), (DAL, "OffScreen", 10, .048, .9, .5),
            (BKN, "OffScreen", 26, .050, .923, .5)]


def table(rows, pid):
    """The tables as E.call would answer them, from (team, type, poss, share, ppp, percentile) rows."""
    def call(Endpoint, p, frame=0, use_cache=True):
        cols = ["PLAYER_ID", "PLAYER_NAME", "TEAM_ID", "POSS", "POSS_PCT", "PPP", "PERCENTILE"]
        return pd.DataFrame([[pid, "x", r[0], *r[2:]] for r in rows if r[1] == p["play_type_nullable"]], columns=cols)
    return mock.patch.object(E, "call", call)


def offense(rows, season, pid=LUKA, live=False):
    p = [dict(id=pid, m={})]
    with table(rows, pid):
        X.apply_playtypes(season, p, live=live)
    return p[0]["pt"]


def defense(rows, season, pid=KYRIE):
    by = {pid: {}}
    empty = lambda *a, **k: pd.DataFrame()  # noqa: E731
    with table(rows, pid), mock.patch.object(XE, "_poss_map", lambda *a: {}), mock.patch.object(XE, "_box_map", lambda *a: None), \
         mock.patch.multiple(F, track=empty, ptshot=empty, network_players=lambda s: [], clutch=empty):
        try:
            XE._panels_nba(season, by, False)
        except Exception:  # noqa: the panels after the play types need tables this test has not got
            pass
    return by[pid]["dpt"]


class Teams(unittest.TestCase):
    def shares(self, rows):
        def call(Endpoint, p, frame=0, use_cache=True):
            if p["type_grouping_nullable"] != "offensive" or p["play_type_nullable"] not in rows:
                return pd.DataFrame()
            poss, pct = rows[p["play_type_nullable"]]
            return pd.DataFrame([dict(TEAM_ID=GSW, POSS=poss, POSS_PCT=pct, PPP=.9, PERCENTILE=.5)])
        with mock.patch.object(E, "call", call):
            return TE.team_playtypes("2026-27")[GSW]["o"]

    def test_golden_state(self):
        b = self.shares(GSW_O)
        self.assertEqual(b["PRBallHandler"], [15.6, .9, 50, 495])        # 495 of 3,182
        self.assertEqual((b["Isolation"][0], b["Misc"][0]), (4.6, 7.5))
        self.assertEqual(b["Spotup"][0], 25.5)                             # the NBA's own stands
        self.assertAlmostEqual(sum(v[0] for v in b.values()), 100, delta=0.5)

    def test_a_missing_table_does_not_inflate_the_rest(self):
        b = self.shares({k: v for k, v in GSW_O.items() if k != "Cut"})
        self.assertAlmostEqual(b["PRBallHandler"][0], 15.6, delta=0.2)

    def test_no_share_to_go_by_is_not_zero(self):
        self.assertIsNone(self.shares({"Isolation": (145, 0), "Misc": (239, 0)})["Isolation"][0])


class Players(unittest.TestCase):
    def test_a_missing_share_beside_real_possessions(self):
        rows = [(GSW, t, p, s, .9, .5) for t, (p, s) in GSW_O.items()]
        self.assertAlmostEqual(offense(rows, "2026-27")["PRBallHandler"][0], 15.6, delta=0.15)      # total read from his other rows
        none = offense([(GSW, "Isolation", 145, 0, .9, .5)], "2026-27")["Isolation"]
        self.assertEqual((none[0], none[3]), (None, 145))

    def test_doncic(self):
        b = offense(DONCIC, "2024-25")
        self.assertEqual(b["PRBallHandler"], [33.6, .948, None, 460])     # 460 of 601 + 768; his teams' 37.2 and 30.7
        self.assertEqual(b["Isolation"][0], 19.2)
        self.assertTrue(30.7 <= b["PRBallHandler"][0] <= 37.2)
        self.assertLess(sum(v[0] or 0 for v in b.values()), 100.5)

    def test_a_type_one_teams_table_left_out_has_no_share(self):
        """The Lakers' rows leave 268 of his 768 possessions unlisted: his transition share there is not known."""
        b = offense(DONCIC, "2024-25")
        self.assertEqual(b["Transition"], [None, 1.139, 52, 108])
        self.assertIsNone(b["Spotup"][0])

    def test_a_type_under_the_floor_for_one_team_keeps_its_share(self):
        his = {t: p for t, (p, s) in GSW_O.items() if t != "Postup"}
        tot = sum(his.values()) + 8                       # 8 post-ups for the second team, under the floor of 10
        rows = [(team, t, p, p / tot, .9, .5) for team in (DAL, LAL) for t, p in his.items()]
        rows.append((DAL, "Postup", 12, 12 / (tot + 4), .9, .5))
        self.assertEqual(offense(rows, "2024-25")["Postup"][0], round(100 * 12 / (2 * tot + 4), 1))

    def test_irving_defense(self):
        b = defense(IRVING_D, "2022-23")
        dal, bkn = 191 / .926, 469 / .910
        self.assertEqual(b["PRBallHandler"][0], round(100 * 240 / (dal + bkn), 1))      # 33.3, was 33.6
        self.assertEqual((b["PRBallHandler"][2], b["PRBallHandler"][3]), (None, 240))
        self.assertAlmostEqual(sum(v[0] or 0 for v in b.values()), 91.5, delta=0.6)      # his two teams': 92.6, 91.0

    def test_one_team_is_the_nbas_own(self):
        rows = [r for r in DONCIC if r[0] == DAL]
        self.assertEqual(offense(rows, "2024-25")["PRBallHandler"], [37.2, .964, 76, 224])


class Gate(unittest.TestCase):
    BAD = {t: [round(100 * s, 1), .9, 50, p] for t, (p, s) in GSW_O.items()}

    def run_gate(self, team_block, players=()):
        import cloud_refresh as CR
        said = []
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "teams.json")
            with open(p, "w") as f:
                json.dump(dict(data={"2026-27": dict(teams=[dict(abbr="GSW", pt=dict(o=team_block, d={}))])}), f)
            CR.shares_gate(said.append, "2026-27", list(players), d, p)
        return said

    def test_a_team_that_does_not_add_up(self):
        said = self.run_gate(self.BAD)
        self.assertEqual(len(said), 1)
        self.assertIn("GSW offense: play-type shares add to 61.9%", said[0])
        self.assertIn("no share for", said[0])
        good = {t: [round(100 * p / 3182, 1), .9, 50, p] for t, (p, s) in GSW_O.items()}
        self.assertEqual(self.run_gate(good), [])

    def test_a_player_over_a_hundred(self):
        good = {t: [9.1, .9, 50, 20] for t in GSW_O}
        old = dict(id=1, name="Doncic", pt=dict(A=[48.8, 1, 1, 460], B=[80.7, 1, 1, 500]))
        self.assertIn("Doncic offense: play-type shares add to 129.5%", self.run_gate(good, [old])[0])

    def test_a_check_that_fails_is_an_alarm(self):
        import cloud_refresh as CR
        said = []
        CR.shares_gate(said.append, "2026-27", teams="/no/such/file")
        self.assertIn("the check failed", said[0])


class Patch(unittest.TestCase):
    def test_only_a_traded_mans_shares_move(self):
        import patch_b213_b217 as P
        old = {"PRBallHandler": [48.8, .948, 69, 460], "Isolation": [27.6, 1.061, 86, 263], "Transition": [17.9, 1.139, 52, 108]}
        new, left = P.fix_shares(old, DONCIC, 11)
        self.assertEqual((new["PRBallHandler"], left), ([33.6, .948, None, 460], []))
        self.assertEqual(P.fix_shares(old, [r for r in DONCIC if r[0] == DAL], 11), (None, []))

    def test_a_cell_the_tables_do_not_match_is_left(self):
        import patch_b213_b217 as P
        new, left = P.fix_shares({"PRBallHandler": [48.8, .948, 69, 500]}, DONCIC, 11)
        self.assertEqual((new["PRBallHandler"][0], len(left)), (48.8, 1))


if __name__ == "__main__":
    unittest.main()
