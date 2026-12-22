"""B259, B260: "Year N" one too high, and age 0 for waived men.

    python3 -W ignore pipeline/basketball/tests_b259.py

The people are real: ESPN's `experience.years` as its rosters gave it on Dec 22 2026, and each man's 2025-26 card.
"""
import datetime as dt
import json
import os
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


if __name__ == "__main__":
    unittest.main()
