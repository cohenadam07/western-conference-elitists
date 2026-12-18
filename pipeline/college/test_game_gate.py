"""B115 (Dec 18 2026): on/off, lineups and RAPM rest on the points, not the shooting lines.

    python3 pipeline/college/test_game_gate.py

The shooting gate (pbp_ok: 85% of players with the box's full shooting line) dropped 86 games from on/off in
2026-27 that had every point right. A game now reaches the lineup checks when the play-by-play reaches the final
score and every player's points in it equal the box score (season.onoff_basis); the lineup checks and the credit
check (rebuild.conservation) are unchanged, and pbp_ok still decides the shot stats.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import season as SZ  # noqa: E402


def gate(**k):
    side = {"five": 1.0, "clean": 1.0, "off": 0, "off_before": 0}
    g = {"score_ok": True, "box_players": 19, "box_match": 16, "pts_match": 19, "plays": 548, "lineups": "subs",
         "five": {"a": 1.0, "b": 1.0}, "clean": 1.0, "minutes_off": 0, "sides": {"a": dict(side), "b": dict(side)},
         "audit": {"ok": True}}
    g.update(k)
    return g


class GameGate(unittest.TestCase):
    def test_ole_miss_byu(self):
        # 401921709: 16 of 19 shooting lines (three misses absent from the log), every point right
        pbp_ok, lineup_ok = SZ.flags(gate(), False)
        self.assertFalse(pbp_ok, "the shooting gate still decides the shot stats")
        self.assertTrue(lineup_ok, "a game with every point right and clean lineups belongs in on/off")

    def test_401925079_stays_out(self):
        # 998 plays, 3 of 20 players' points right: two records of one game written up together
        self.assertFalse(SZ.flags(gate(plays=998, box_players=20, box_match=3, pts_match=3), False)[1])

    def test_one_point_wrong_stays_out(self):
        self.assertFalse(SZ.flags(gate(pts_match=18), False)[1])

    def test_score_wrong_stays_out(self):
        self.assertFalse(SZ.flags(gate(score_ok=False), False)[1])
        self.assertTrue(SZ.flags(gate(score_ok=False), True)[1], "the play-by-play's own final counts, as before")

    def test_no_plays_stays_out(self):
        self.assertFalse(SZ.flags(gate(plays=0, box_players=0, box_match=0, pts_match=0, lineups="none"), False)[1])

    def test_lineup_checks_unchanged(self):
        self.assertFalse(SZ.flags(gate(audit={"ok": False}), False)[1], "the credit check still applies")
        bad = gate(minutes_off=3, sides={"a": {"five": 1.0, "clean": 0.8, "off": 3, "off_before": 3}, "b": {"five": 1.0, "clean": 1.0, "off": 0}})
        bad["clean"] = 0.8
        self.assertFalse(SZ.flags(bad, False)[1], "the lineup checks still apply")

    def test_old_gate_games_unchanged(self):
        self.assertEqual(SZ.flags(gate(box_match=19), False), (True, True))
        # a game the shooting gate took with two men's points swapped between teammates stays in
        self.assertEqual(SZ.flags(gate(box_match=17, pts_match=17), False), (True, True))


if __name__ == "__main__":
    unittest.main(verbosity=1)
