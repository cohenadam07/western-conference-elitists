"""B322: a traded man's play types cover only his old team, and the card says how many games that is.

    python3 pipeline/basketball/tests_b322.py

Dejounte Murray's and Nikola Jokic's games are theirs through Dec 20 2026 (Synergy's rows had Murray's 9 with New
Orleans and none of his 6 with Phoenix); the possessions are made up.
"""
import os
import sys
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import extras_engine as X  # noqa: E402

S, MURRAY, JOKIC = "2026-27", 1627749, 203999


def logs():
    rows = [(MURRAY, "NOP", d) for d in range(1, 10)] + [(MURRAY, "PHX", d) for d in range(20, 26)] + [(JOKIC, "DEN", d) for d in range(1, 28)]
    rows = [dict(PLAYER_ID=p, TEAM_ABBREVIATION=t, GAME_ID=f"{t}{d}", GAME_DATE=f"2026-11-{d:02d}", MIN=30) for p, t, d in rows]
    return pd.DataFrame(rows + [dict(PLAYER_ID=JOKIC, TEAM_ABBREVIATION="DEN", GAME_ID="DNP", GAME_DATE="2026-11-30", MIN=0)])


def table(name, params):
    row = lambda p, tid, t, gp, poss: dict(PLAYER_ID=p, TEAM_ID=tid, TEAM_ABBREVIATION=t, GP=gp, POSS=poss, POSS_PCT=1 / len(X.PLAY_TYPES), PPP=1.0, PERCENTILE=0.5)  # noqa: E731,E501
    return pd.DataFrame([row(MURRAY, 1610612740, "NOP", 9, 40), row(JOKIC, 1610612743, "DEN", 27, 60)])


class PlayTypeGames(unittest.TestCase):
    def run_it(self, live, game_logs=logs):
        players = [dict(id=MURRAY, name="Dejounte Murray"), dict(id=JOKIC, name="Nikola Jokić"), dict(id=5, name="No rows")]
        with mock.patch.object(X.E, "call", lambda cls, params, **k: table(cls.__name__, params)), \
                mock.patch.object(X, "load_game_logs", lambda s: game_logs()):
            X.apply_playtypes(S, players, live=live)
        return {p["id"]: p for p in players}

    def test_the_games_behind_the_panel(self):
        got = self.run_it(True)
        self.assertEqual(got[MURRAY]["ptg"], [["NOP", 9, 9], ["PHX", 0, 6]])
        self.assertEqual(got[JOKIC]["ptg"], [["DEN", 27, 27]])       # a game he did not play is not one of his
        self.assertNotIn("ptg", got[5])

    def test_the_numbers_stay(self):
        def broken():
            raise OSError("no game logs")
        with_, without = self.run_it(True), self.run_it(True, broken)
        self.assertEqual(with_[MURRAY]["pt"], without[MURRAY]["pt"])
        self.assertNotIn("ptg", without[MURRAY])

    def test_a_finished_season_is_untouched(self):
        self.assertNotIn("ptg", self.run_it(False)[MURRAY])

    def test_the_cutoff_travels_with_the_data(self):
        self.assertEqual(X.playtype_meta([])["short_games"], 3)


if __name__ == "__main__":
    unittest.main()
