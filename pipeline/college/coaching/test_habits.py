"""Hand-worked cases for the college habits.py, and three real team-games counted by eye from the published stints.

    python3 pipeline/college/coaching/test_habits.py
"""
import gzip
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import habits as H  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "public", "cbcs", "data", "stints")
COLS = ["gid", "team", "coach", "period", "start", "end", "five", "pts", "opp_pts"]
FIVE, SWAP, BENCH = list("abcde"), list("abcdf"), list("fghij")


def row(period, start, end, five, pts=0, opp=0, coach="ann", gid="1"):
    return [gid, "9", coach, period, float(start), float(end), five, float(pts), float(opp)]


class ByHand(unittest.TestCase):
    def test_a_season_by_hand(self):
        rows = [
            # 10 up at the half; the starters come back for it bar one; level by 5:00 left, then changes at 2:30 and 0:30
            row(1, 1200, 0, FIVE, 40, 30), row(2, 1200, 300, SWAP, 10, 20), row(2, 300, 150, FIVE), row(2, 150, 30, SWAP, 2, 0), row(2, 30, 0, FIVE),
            # a rout: no close finish, so no late_swaps for this game
            row(1, 1200, 0, FIVE, 50, 20, gid="2"), row(2, 1200, 100, BENCH, gid="2"), row(2, 100, 0, FIVE, gid="2"),
            # nobody on record as the coach
            row(1, 1200, 0, FIVE, coach=None, gid="3")]
        self.assertEqual(H.season(dict(cols=COLS, rows=rows)), {("9", "ann"): dict(fives_g=[2.0, 2], h2_starters=[2.0, 2], late_swaps=[2.0, 1])})

    def test_the_margin_is_the_points_before(self):
        self.assertEqual([s[4] for s in H.team_stints([dict(zip(COLS, r)) for r in (row(1, 1200, 600, FIVE, 9, 2), row(1, 600, 0, SWAP, 0, 10), row(2, 1200, 0, FIVE))])], [0, 7, -3])

    def test_add_says_whether_the_season_must_be_ranked_again(self):
        B = dict(data=dict(stints=dict(cols=COLS, rows=[row(1, 1200, 0, FIVE)])), cts={("9", "ann"): dict(values=dict(spell=[5.0, 1]))})
        self.assertTrue(H.add(B))
        self.assertEqual(B["cts"][("9", "ann")]["values"], dict(spell=[5.0, 1], fives_g=[1.0, 1]))
        self.assertFalse(H.add(B))
        self.assertFalse(H.add(dict(data={}, cts={})))       # a season before the lineup games


class RealGames(unittest.TestCase):
    def test_counted_by_eye(self):
        """The fives were listed as letters, stint by stint with the score, and counted on paper before the code was asked."""
        for season, gid, team, want in (
                ("2025-26", "401856600", "130", dict(fives_g=15, h2_starters=5, late_swaps=0)),     # the title game, Michigan's side
                ("2025-26", "401856600", "41", dict(fives_g=13, h2_starters=5, late_swaps=5)),      # and UConn's, offense for defense at the end
                ("2023-24", "401598922", "2803", dict(fives_g=10, h2_starters=5, late_swaps=1))):
            with gzip.open(os.path.join(DATA, f"{season}.json.gz"), "rt") as fh:
                d = json.load(fh)
            rows = [dict(zip(d["cols"], r)) for r in d["rows"] if r[1] == gid and r[2] == team]
            self.assertEqual(H.NBA.one_game(H.team_stints(rows), opens=(("h2_starters", 2),), last=2), want, (gid, team))


if __name__ == "__main__":
    unittest.main()
