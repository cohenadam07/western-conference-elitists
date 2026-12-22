"""B372, B373: a season a paid man missed left out of his availability, and a fantasy week that began on the day of the
last refresh.

    python3 -W ignore pipeline/basketball/tests_b372.py

The games played and the salaries are real (NBA.com game logs; public/contracts/data/salaries). The box-score lines
behind the games, the player with a namesake and the schedule are made up.
"""
import datetime as dt
import json
import os
import sys
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
os.environ["SAVANT_PUBLIC"] = os.path.join(ROOT, "public")

import cloud_refresh as CR  # noqa: E402
import projections as P  # noqa: E402
import tests_b259 as B  # noqa: E402

S = "2026-27"
LAST3 = ["2025-26", "2024-25", "2023-24"]
# id: name, first season, games played in 2025-26, 2024-25, 2023-24 (None: did not play), availability by the rule
MEN = {
    1630169: ("Tyrese Haliburton", "2020-21", (None, 73, 69), 142 / 246),       # Indiana paid him $45.6 million
    1630180: ("Saddiq Bey", "2020-21", (72, None, 63), 135 / 246),              # Washington
    203500: ("Steven Adams", "2013-14", (32, 57, None), 89 / 246),              # Houston
    203081: ("Damian Lillard", "2012-13", (None, 58, 73), 131 / 246),           # Portland, beside Milwaukee's dead money
    1627777: ("Georges Niang", "2016-17", (None, 79, 82), 161 / 164),           # only Memphis's dead money: waived
    1629645: ("Kevin Porter Jr.", "2019-20", (38, 75, None), 113 / 164),        # only Oklahoma City's dead money
    1627732: ("Ben Simmons", "2017-18", (None, 51, 15), 66 / 164),              # nobody: out of the league
    1626168: ("Trey Lyles", "2015-16", (None, 69, 58), 127 / 164),              # nobody
    203999: ("Nikola Jokic", "2015-16", (65, 70, 79), 214 / 246),               # missed no season
}


def history():
    out = {}
    for pid, (_, first, gp, _a) in MEN.items():
        out.setdefault(first, {})[pid] = {"GP": 10}
        for s, g in zip(LAST3, gp):
            if g is not None:
                out.setdefault(s, {})[pid] = {"GP": g}
    return out


class Availability(unittest.TestCase):
    def test_the_rule(self):
        paid, missing = P.paid_men(LAST3, {pid: m[0] for pid, m in MEN.items()})
        self.assertEqual(missing, [])
        for pid, (name, _f, _g, want) in MEN.items():
            self.assertAlmostEqual(P.availability(pid, S, history(), paid), want, 9, name)

    def test_before_his_debut_and_never(self):
        h = {"2025-26": {5: {"GP": 41}}}
        self.assertEqual(P.availability(5, S, h, {"2024-25": {5}}), 0.5)     # paid, hurt, not yet debuted: left out
        self.assertEqual(P.availability(6, S, h, {}), 0.75)                  # no game in three seasons: as before

    def test_rows_without_an_nba_id(self):
        """Jimmy Butler's rows have no id. Only one man of that name may take them."""
        rows = json.load(open(os.path.join(ROOT, "public", "contracts", "data", "salaries", "2024-25.json")))
        ix = {c: i for i, c in enumerate(rows["columns"])}
        mine = [r for r in rows["rows"] if r[ix["player"]].startswith("Jimmy Butler")]
        self.assertTrue(mine)
        paid, _ = P.paid_men(["2024-25"], {202710: "Jimmy Butler III"})
        self.assertIn(202710, paid["2024-25"])
        if all(r[ix["player_id"]] is None for r in mine):
            paid, _ = P.paid_men(["2024-25"], {202710: "Jimmy Butler III", 1: "Jimmy Butler"})
            self.assertFalse({202710, 1} & paid["2024-25"])

    def test_no_salary_file_turns_the_refresh_red(self):
        paid, missing = P.paid_men(["1950-51"], {})
        self.assertEqual((paid, missing), ({}, ["1950-51"]))
        said = []
        CR.fantasy_gate(said.append, dict(players={}, no_salaries=missing), None, S)
        self.assertIn("no salaries for 1950-51", said[0])

    def test_the_real_build(self):
        """projections.build, the refresh's own call: Giannis played 2024-25 and 2025-26, missed 2023-24, Milwaukee paid."""
        t = B.Fantasy()
        old = t.build(t.index())["players"][str(B.GIANNIS)]["gp_rate"]
        self.assertAlmostEqual(old, 20 / 164, 3)                            # no game before 2023-24: not yet debuted
        real = P.availability
        with mock.patch.object(P, "availability", lambda pid, s, h, paid: real(pid, s, dict(h, **{"2013-14": {B.GIANNIS: {"GP": 1}}}), paid)):
            self.assertAlmostEqual(t.build(t.index())["players"][str(B.GIANNIS)]["gp_rate"], 20 / 246, 3)

    def test_the_explainer_says_it(self):
        page = open(os.path.join(ROOT, "public", "basketball-savant.html")).read()
        for k in ("pj_ros", "fx_games"):
            line = next(x for x in page.split("\n") if x.startswith(f" {k}:"))
            self.assertIn("counts as 0 of 82 when an NBA team paid him that season", line)


class Week(unittest.TestCase):
    """B373, over a made-up schedule: XXX plays Mon Dec 14, Mon Dec 21 (at home) and Wed Dec 23; ZZZ Sun Dec 13."""
    SCHED = [("1", dt.date(2026, 12, 13), "ZZZ", "YYY"), ("2", dt.date(2026, 12, 14), "YYY", "XXX"),
             ("4", dt.date(2026, 12, 23), "ZZZ", "XXX"), ("3", dt.date(2026, 12, 21), "XXX", "YYY")]

    def test_the_weeks_earlier_games_stay_in_the_file(self):
        for day in (21, 22, 25, 27):
            t = P.team_games(self.SCHED, dt.date(2026, 12, day))
            self.assertEqual(t["XXX"], [["2026-12-14", "YYY", 0], ["2026-12-21", "YYY", 1], ["2026-12-23", "ZZZ", 0]], day)
            self.assertEqual(t["ZZZ"], [["2026-12-23", "XXX", 1]])                  # two weeks back: gone

    def test_games_left_is_from_today(self):
        """The file's own counts come from team_windows, over the whole schedule."""
        w = P.team_windows(self.SCHED, dt.date(2026, 12, 22))["XXX"]
        self.assertEqual((w["left"], w["next7"]), (1, ["2026-12-23"]))

    def test_the_real_build_writes_it(self):
        today = dt.date.today()
        mon = today - dt.timedelta(days=today.weekday())
        t = B.Fantasy()
        with mock.patch.object(P, "sleeper_injuries", lambda: None):
            real = P.team_games
            seen = {}
            with mock.patch.object(P, "team_games", lambda s, d: seen.setdefault("t", real([("9", mon, "XXX", "YYY")], d))):
                self.assertEqual(t.build(t.index())["sched"]["XXX"], [[mon.isoformat(), "YYY", 1]])


if __name__ == "__main__":
    unittest.main()
