"""Hand-worked cases for habits.py, and three real team-games counted by eye from the published stints.

    python3 pipeline/basketball/coaching/test_habits.py
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import habits as H  # noqa: E402

FIVE, SWAP, BENCH = [1, 2, 3, 4, 5], [1, 2, 3, 4, 6], [6, 7, 8, 9, 10]


def stint(period, start, home5, margin=0, away5=(21, 22, 23, 24, 25), end=0):
    return dict(gid="g", home="AAA", away="BBB", period=period, start=float(start), end=float(end), home5=list(home5), away5=list(away5), margin_home_start=margin)


class OneGame(unittest.TestCase):
    def test_a_game_by_hand(self):
        game = [stint(1, 720, FIVE), stint(1, 300, SWAP), stint(2, 720, BENCH), stint(2, 400, FIVE[::-1]), stint(3, 720, FIVE),
                stint(4, 720, SWAP, 3), stint(4, 170, FIVE, 2), stint(4, 60, SWAP, 2), stint(4, 20, FIVE, 1)]
        # three different fives (the order of the names is not a new one); none of the starters open the second, four the
        # fourth; the five changes at 2:50, 1:00 and 0:20
        self.assertEqual(H.one_game(H.team_stints(game, "home")), dict(fives_g=3, q2_starters=0, q4_starters=4, late_swaps=3))
        self.assertEqual(H.one_game(H.team_stints(game, "away")), dict(fives_g=1, q2_starters=5, q4_starters=5, late_swaps=0))

    def test_a_change_counts_by_when_the_new_five_comes_in(self):
        # the first change is at 3:20, too early; the second at 1:40 counts though the five it ends came in at 3:20
        game = [stint(1, 720, FIVE), stint(4, 720, BENCH, 1, end=200), stint(4, 200, FIVE, 1, end=100), stint(4, 100, SWAP, 1)]
        self.assertEqual(H.one_game(H.team_stints(game, "home"))["late_swaps"], 1)

    def test_a_close_finish_with_one_five_is_a_zero(self):
        self.assertEqual(H.one_game(H.team_stints([stint(1, 720, FIVE), stint(4, 200, FIVE, 1)], "home"))["late_swaps"], 0)

    def test_a_five_on_for_no_time_is_not_a_lineup(self):
        # two substitutions at the same clock are one change
        game = [stint(1, 720, FIVE), stint(4, 720, FIVE, 1, end=90), stint(4, 90, SWAP, 1, end=90), stint(4, 90, [1, 2, 3, 6, 7], 1)]
        self.assertEqual(H.one_game(H.team_stints(game, "home")), dict(fives_g=2, q4_starters=5, late_swaps=1))

    def test_a_decided_game_has_no_late_swaps(self):
        game = [stint(1, 720, FIVE), stint(4, 170, FIVE, 9, end=60), stint(4, 60, BENCH, -9)]
        self.assertNotIn("late_swaps", H.one_game(H.team_stints(game, "home")))


class Season(unittest.TestCase):
    def folder(self, **tables):
        d = tempfile.mkdtemp()
        for name, rows in tables.items():
            os.makedirs(os.path.join(d, name))
            cols = list(rows[0])
            with gzip.open(os.path.join(d, name, "2025-26.json.gz"), "wt") as fh:
                json.dump(dict(columns=cols, rows=[[r[c] for c in cols] for r in rows]), fh)
        return d

    def run_(self, size, called, team="AAA", gid="g"):
        return dict(gid=gid, team=team, kind="run_against", b=size, c=called)

    def test_runs_stints_and_playoffs(self):
        games = [dict(gid="g", team=t, coach=c, type="RS", stints_ok=ok) for t, c, ok in (("AAA", "ann", True), ("BBB", "bob", False))]
        games.append(dict(gid="p", team="AAA", coach="ann", type="PO", stints_ok=True))
        runs = [self.run_(8, True), self.run_(12, False), self.run_(7, True), self.run_(9, True, gid="p"), self.run_(10, False, "BBB")]
        runs.append(dict(gid="g", team="AAA", kind="timeout", b=11, c="own"))
        d = self.folder(games=games, stints=[stint(1, 720, FIVE)], decisions=runs)
        # two runs of eight or more for ann, one answered; bob's game has incomplete stints, so his runs count and his fives do not
        self.assertEqual(H.season([d], "2025-26"), {("AAA", "ann"): dict(fives_g=(1.0, 1), run_answer=(50.0, 2)), ("BBB", "bob"): dict(run_answer=(0.0, 1))})

    def test_this_builds_own_table_comes_first(self):
        old = self.folder(games=[dict(gid="old")])
        new = self.folder(games=[dict(gid="new")])
        self.assertEqual(H.table([new, old], "games", "2025-26"), [dict(gid="new")])
        self.assertEqual(H.table([os.path.join(new, "none"), old], "games", "2025-26"), [dict(gid="old")])


class RealGames(unittest.TestCase):
    def test_counted_by_eye(self):
        """The fives were listed as letters, stint by stint, and counted on paper before the code was asked.
        (Houston's 23rd five, ACEFI, was on for no time at 2.3 seconds of the second overtime.)"""
        for season, gid, team, want in (
                ("2004-05", "241105013", "SAS", dict(fives_g=14, q2_starters=2, q4_starters=3, late_swaps=1)),    # at LAL, Nov 5 2004
                ("2025-26", "401809243", "OKC", dict(fives_g=20, q2_starters=2, q4_starters=2, late_swaps=2)),    # v HOU, two overtimes
                ("2025-26", "401809243", "HOU", dict(fives_g=22, q2_starters=3, q4_starters=3, late_swaps=2))):
            stints = [s for s in H.table([H.DATA], "stints", season) if s["gid"] == gid]
            self.assertEqual(H.one_game(H.team_stints(stints, "home" if stints[0]["home"] == team else "away")), want, (gid, team))


if __name__ == "__main__":
    unittest.main()
