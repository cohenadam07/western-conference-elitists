"""B259, B260, B261: "Year N" one too high, age 0 for waived men, and a Fantasy tab with no forwards.

    python3 -W ignore pipeline/basketball/tests_b259.py

The people are real: ESPN's `experience.years` as its rosters gave it on Dec 22 2026, and each man's 2025-26 card. The
box-score lines in the Fantasy test are made up.
"""
import datetime as dt
import json
import os
import re
import sys
import tempfile
import types
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import cloud_refresh as CR  # noqa: E402
import espn_shim as SH  # noqa: E402
import projections as P  # noqa: E402
import savant_engine as E  # noqa: E402

S = "2026-27"
KNUEPPEL, CONLEY, PLUMLEE, FALL, ROOKIE, UKOMADU = 1642851, 201144, 203486, 1629605, 1643999, 1643998


def card(pid, name, exp, birthdate=None, college=None, pos="Wing", height=None, weight=None, age=20.0):
    m = {k: dict(season=dict(v=v, n=None)) for k, v in (("height", height), ("strength", weight)) if v}
    return dict(id=pid, name=name, team="XXX", pos=pos, exp=exp, birthdate=birthdate, college=college, age=age, m=m)


ARCHIVE = {"2021-22": [card(FALL, "Tacko Fall", 3)],
           "2025-26": [card(KNUEPPEL, "Kon Knueppel", 1), card(CONLEY, "Mike Conley", 19),
                       card(PLUMLEE, "Mason Plumlee", 13, "1990-03-05", "Duke", "Center", 84.0, 254.0)]}
# what the live file said on Dec 22 2026
LIVE = [card(KNUEPPEL, "Kon Knueppel", 3), card(CONLEY, "Mike Conley", 21), card(PLUMLEE, "Mason Plumlee", None, age=0),
        card(FALL, "Tacko Fall", 5), card(UKOMADU, "John Ukomadu", 3)]
ROSTERS = {"1": dict(name="Kon Knueppel", team="CHA", exp=2, dob="2005-08-03T07:00Z", college="Duke"),
           "2": dict(name="Mike Conley", team="MIN", exp=20, dob="1987-10-11T07:00Z", college="Ohio State"),
           "4": dict(name="Tacko Fall", team="BOS", exp=5, dob="1995-12-10T07:00Z", college="UCF"),
           "5": dict(name="A Rookie", team="BOS", exp=0, dob="2006-01-01T07:00Z", college="Duke"),
           "6": dict(name="John Ukomadu", team="BOS", exp=2, dob="2001-10-30T07:00Z", college=None)}      # Plumlee: waived
IDS = {"1": KNUEPPEL, "2": CONLEY, "3": PLUMLEE, "4": FALL, "5": ROOKIE, "6": UKOMADU}


class Cards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        for fn, data in (("savant-data.json", ARCHIVE), ("savant-current.json", {S: LIVE})):
            with open(os.path.join(self.tmp.name, fn), "w") as f:
                json.dump(dict(data={s: dict(players=ps) for s, ps in data.items()}), f)
        self.cards = CR.last_cards(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def info(self, pid):
        def nothing(name, params, frames):
            raise SH.NotInCloud(name)
        shim = types.SimpleNamespace(seed=nothing)
        CR.install_player_info(shim, ROSTERS, IDS, S, self.cards)
        return shim.seed("CommonPlayerInfo", dict(player_id=pid), [0])[0].iloc[0]

    def test_year_n(self):
        """Knueppel is in his second season, Conley his 20th, Fall came in 2019. Ukomadu has no NBA season on file:
        ESPN's own 2 is his second. The live cards said 3, 21, 5 and 3."""
        for pid, year in ((KNUEPPEL, 2), (CONLEY, 20), (FALL, 8), (UKOMADU, 2), (ROOKIE, 1)):
            self.assertEqual(int(S[:4]) - self.info(pid).FROM_YEAR + 1, year)

    def test_the_player_index_says_the_same(self):
        idx, _ = CR.player_index("2099-00", [], {}, {}, {})          # no seed for that season: an empty index
        self.assertEqual(len(idx), 0)
        with mock.patch.object(CR, "read_seed", lambda *a, **k: None), mock.patch.object(CR, "mac_index", lambda *a, **k: None):
            idx, _ = CR.player_index(S, [], ROSTERS, IDS, {}, self.cards)
        got = dict(zip(idx.PERSON_ID.astype(int), idx.FROM_YEAR.astype(int)))
        self.assertEqual(got, {KNUEPPEL: 2025, CONLEY: 2007, FALL: 2019, ROOKIE: 2026, UKOMADU: 2025})

    def test_a_waived_man_keeps_his_birthdate_and_size(self):
        r = self.info(PLUMLEE)
        self.assertEqual((r.BIRTHDATE[:10], r.SCHOOL, 2026 - r.FROM_YEAR + 1), ("1990-03-05", "Duke", 14))
        self.assertEqual(E._age_from_birthdate(r.BIRTHDATE, E._season_ref_date(S)), 36.91)
        with mock.patch.object(CR, "read_seed", lambda *a, **k: None):
            b = CR.bio_table(S, ROSTERS, IDS, self.cards).set_index("PLAYER_ID").loc[PLUMLEE]
        self.assertEqual((b.PLAYER_HEIGHT_INCHES, b.PLAYER_WEIGHT, b.AGE), (84.0, 254.0, 36))

    def test_an_age_nobody_knows_is_none(self):
        """The engine itself, on a season of one man no source knows anything about."""
        idx = pd.DataFrame([dict(PERSON_ID=5, PLAYER_FIRST_NAME="No", PLAYER_LAST_NAME="Body", TEAM_ABBREVIATION="XXX", POSITION="F")])

        def stop(*a, **k):
            raise KeyboardInterrupt            # everything after the bio block is not under test
        seen = {}

        def combine(universe, season):
            seen.update(universe)
            stop()
        for age in (0, None):
            bio = pd.DataFrame([dict(PLAYER_ID=5, PLAYER_HEIGHT_INCHES=0, PLAYER_WEIGHT=0, AGE=age)]).set_index("PLAYER_ID")
            with mock.patch.object(E, "load_index", lambda s: idx), mock.patch.object(E, "load_bio", lambda s: bio), \
                    mock.patch.object(E, "_attach_combine", combine):
                fn = next(f for f in vars(E).values() if callable(f) and getattr(f, "__doc__", None)
                          and "Run the full per-player pipeline for a single season" in f.__doc__)
                with self.assertRaises(KeyboardInterrupt):
                    fn("1990-91")
            self.assertIsNone(seen[5]["age"])

    def test_the_gate(self):
        said = []
        CR.cards_gate(dict(data={S: dict(players=LIVE)}), S, self.cards, said.append)
        self.assertIn("years in the league: 4 card(s)", said[0])
        self.assertIn("age: 1 card(s) of 2026-27 with none or 0, e.g. Mason Plumlee 0", said[1])
        said = []
        good = [dict(p, exp=e, age=30.0) for p, e in zip(LIVE, (2, 20, 14, 8, 2))]
        CR.cards_gate(dict(data={S: dict(players=good)}), S, self.cards, said.append)
        self.assertEqual(said, [])
        CR.cards_gate({}, S, self.cards, said.append)
        self.assertIn("the check failed", said[0])


GIANNIS, ANT, FLAGG, LATE = 203507, 1630162, 1642843, 77


def line(pid, date, **k):
    return dict(dict(PLAYER_ID=pid, GAME_DATE=pd.Timestamp(date), MIN=30, FGM=8, FGA=16, FG3M=2, FG3A=5, FTM=3, FTA=4, OREB=1,
                     DREB=5, REB=6, AST=4, STL=1, BLK=1, TOV=2, PTS=21, DD2=0, TD3=0), **k)


class Fantasy(unittest.TestCase):
    """projections.build, the refresh's own call, over four men. The NBA lists Giannis as F, so the three-label bucket
    says Wing; his card says Forward."""
    def build(self, index):
        first = pd.DataFrame([line(9, f"2025-11-{d:02d}", REB=9, DREB=8) for d in range(1, 11)]       # last year's rookies:
                             + [line(8, f"2025-11-{d:02d}", REB=3, DREB=2) for d in range(1, 11)]     # a forward, a wing
                             + [line(GIANNIS, f"2025-11-{d:02d}") for d in range(1, 11)])
        old = pd.DataFrame([line(GIANNIS, f"2024-11-{d:02d}") for d in range(1, 11)])
        games = {"2024-25": old, "2025-26": first}
        hist = {s: {int(p): P.totals(g) for p, g in gl.groupby("PLAYER_ID")} for s, gl in games.items()}
        roster = pd.DataFrame([dict(PERSON_ID=p, PLAYER_FIRST_NAME=n, PLAYER_LAST_NAME="X", TEAM_ABBREVIATION="XXX", POSITION=q,
                                    FROM_YEAR=y, DRAFT_NUMBER=1)
                               for p, n, q, y in ((GIANNIS, "Giannis", "F", 2013), (ANT, "Ant", "G", 2020), (FLAGG, "Rook", "F", 2026),
                                                  (LATE, "Nocard", "C", 2026))])
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "out"))
            with open(os.path.join(d, "out", "current.json"), "w") as f:         # what this refresh just wrote
                json.dump(dict(through="2026-12-21", data={S: dict(players=[dict(id=FLAGG, pos="Forward"), dict(id=ANT, pos="Guard")])}), f)
            os.chdir(d)
            try:
                with mock.patch.multiple(P, load_history=lambda s: (hist, games), position_age_index=lambda s: index,
                                         fit_aging=lambda *a: {}, schedule=lambda s: [], team_windows=lambda *a: {},
                                         sleeper_injuries=lambda: None), \
                        mock.patch.object(E, "call", lambda *a, **k: roster), mock.patch.object(E, "load_index", mock.Mock(side_effect=OSError)):
                    P.build(S)
                return json.load(open(P.OUT))
            finally:
                os.chdir(cwd)

    def index(self):
        return {GIANNIS: {"2024-25": ("Forward", 30, "1994-12-06"), "2025-26": ("Forward", 31, "1994-12-06")},
                9: {"2025-26": ("Forward", 20, None)}, 8: {"2025-26": ("Wing", 20, None)}}

    def test_his_cards_position(self):
        men = self.build(self.index())["players"]
        self.assertEqual({p["name"].split()[0]: p["pos"] for p in men.values()},
                         {"Giannis": "Forward", "Ant": "Guard", "Rook": "Forward", "Nocard": "Center"})

    def test_a_newcomers_starting_rates_stay(self):
        """A rookie the NBA lists as F still starts from the wings' average (3 rebounds in 30 minutes, 3.6 per 36)."""
        r = self.build(self.index())["players"][str(FLAGG)]
        self.assertAlmostEqual(r["pre"]["reb"] / r["pre"]["min"] * 36, 3.6, 2)

    def test_the_gate(self):
        doc = dict(data={S: dict(players=[dict(id=GIANNIS, name="Giannis", pos="Forward")])})
        three = {"1": dict(name="A", pos="Guard"), "2": dict(name="B", pos="Wing"), "3": dict(name="C", pos="Center"),
                 str(GIANNIS): dict(name="Giannis", pos="Wing")}
        said = []
        CR.fantasy_gate(said.append, dict(players=three), doc, S)
        self.assertIn("nobody is a Forward", said[0])
        self.assertIn("1 player(s) with another position than their card, e.g. Giannis", said[1])
        said = []
        three[str(GIANNIS)]["pos"] = "Forward"
        CR.fantasy_gate(said.append, dict(players=three), doc, S)
        self.assertEqual(said, [])

    def test_the_gate_knows_the_pages_filter(self):
        page = open(os.path.join(HERE, "..", "..", "public", "savant-fantasy.js")).read()
        got = re.search(r"id=\"fxPos\">'\+\[([^\]]*)\]", page).group(1)
        self.assertEqual([x.strip("' ") for x in got.split(",")], ["All", *CR.FANTASY_POSITIONS])


if __name__ == "__main__":
    unittest.main()
