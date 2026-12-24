"""test_b420.py: a box that lists the other team's men too (B420), or one man's line twice (B421).

    python3 -W ignore pipeline/college/test_b420.py

Made-up games run through the real normalize() and rebuild_game(); no network. Where the season's raw games are on
this machine, the real ones are read as well.
"""
import json
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import espn_cbb as E  # noqa: E402
import normalize as N  # noqa: E402
import rebuild as R  # noqa: E402

KEYS = ["minutes", "points", "fieldGoalsMade-fieldGoalsAttempted"]
HOME, AWAY = [f"h{i}" for i in range(5)], [f"a{i}" for i in range(5)]
PTS = dict({i: 16 for i in HOME}, **{i: 12 for i in AWAY})             # 80-60


def game(home_box, away_box, plays=()):
    def side(t, men):
        return {"team": {"id": t}, "statistics": [{"keys": KEYS, "totals": [], "athletes": [
            {"athlete": {"id": i, "displayName": i}, "stats": ["40", str(PTS[i]), f"{PTS[i] // 2}-{PTS[i] // 2 + 4}"]} for i in men]}]}
    return {"header": {"competitions": [{"competitors": [
        {"homeAway": "home", "score": "80", "team": {"id": "H"}}, {"homeAway": "away", "score": "60", "team": {"id": "A"}}]}]},
        "boxscore": {"players": [side("A", away_box), side("H", home_box)]}, "plays": list(plays)}


def shot(i, man, team):
    return {"id": str(i), "sequenceNumber": str(i), "type": {"id": "558", "text": "JumpShot"}, "text": f"{man} misses jumper", "period": {"number": 1},
            "clock": {"displayValue": "10:00"}, "team": {"id": team}, "shootingPlay": True, "homeScore": 0, "awayScore": 0, "participants": [{"athlete": {"id": man}}]}


ROSTER = dict({i: {"H"} for i in HOME}, **{i: {"A"} for i in AWAY})


def read(summary, roster):
    ev = {"id": "1", "date": "2016-11-21", "teams": [{"id": "H", "conf": 1}, {"id": "A", "conf": 2}]}
    with mock.patch.object(N, "roster_side", lambda s: roster):
        return N.normalize(summary, "1", ev, "2016-17")


def points(g):
    return {t: sum(p["pts"] for p in g["players"] if p["team"] == t) for t in ("H", "A")}


class B420(unittest.TestCase):
    def test_both_boxes_hold_both_teams(self):
        g = read(game(HOME + AWAY, HOME + AWAY), ROSTER)
        self.assertEqual(points(g), {"H": 80, "A": 60})
        self.assertEqual({p["eid"]: p["team"] for p in g["players"]}, {i: next(iter(t)) for i, t in ROSTER.items()})
        self.assertEqual(len(g["players"]), 10)
        r = R.rebuild_game(g)
        self.assertEqual(r["gate"]["ot"], 0)             # 400 minutes a side read as eight overtimes
        self.assertEqual({t["team"]: t["box"]["fga"] for t in r["team"]}, {"H": 60, "A": 50})

    def test_one_box_holds_both(self):
        self.assertEqual(points(read(game(HOME, HOME + AWAY), ROSTER)), {"H": 80, "A": 60})
        self.assertEqual(points(read(game(HOME + AWAY[:1], AWAY), ROSTER)), {"H": 80, "A": 60})

    def test_no_roster_uses_the_play_by_play(self):
        plays = [shot(n, i, "H" if i in HOME else "A") for n, i in enumerate(HOME + AWAY)]
        self.assertEqual(points(read(game(HOME + AWAY, HOME + AWAY, plays), {})), {"H": 80, "A": 60})

    def test_one_man_nobody_places_goes_where_both_boxes_add_up(self):
        some = {i: t for i, t in ROSTER.items() if i != "a0"}
        g = read(game(HOME + AWAY[:1], AWAY), some)
        self.assertEqual(points(g), {"H": 80, "A": 60})
        self.assertEqual([p["team"] for p in g["players"] if p["eid"] == "a0"], ["A"])
        short = read(game(HOME[1:] + AWAY[:1], AWAY), some)          # the home box is a man short: neither way adds up
        self.assertEqual([p["team"] for p in short["players"] if p["eid"] == "a0"], ["A", "H"])

    def test_nothing_says_which_so_nothing_is_guessed(self):
        self.assertEqual(points(read(game(HOME + AWAY, HOME + AWAY), {})), {"H": 140, "A": 140})
        on_both = {i: {"H", "A"} for i in HOME + AWAY}
        self.assertEqual(points(read(game(HOME + AWAY, HOME + AWAY), on_both)), {"H": 140, "A": 140})

    def test_a_clean_box_is_left_alone(self):
        """A transfer still on his old school's roster is listed once, so he stays where ESPN has him."""
        self.assertEqual(points(read(game(HOME, AWAY), dict(ROSTER, h0={"A"}))), {"H": 80, "A": 60})

    def test_the_real_games(self):
        """Each side adds up to its final score, and to 200 minutes."""
        real = [("2016-17", "400915928"), ("2016-17", "400918459"), ("2016-17", "400926755"), ("2016-17", "400927025"), ("2016-17", "400931950"),
                ("2019-20", "401186214"), ("2024-25", "401719238"), ("2014-15", "400589248"), ("2014-15", "400586689"), ("2013-14", "400496893"), ("2017-18", "400990128"),
                ("2020-21", "401253901"), ("2021-22", "401377086"), ("2021-22", "401406797")]
        read_any = 0
        for s, gid in real:
            try:
                raw = E.read_raw(s, gid)
                ev = {e["id"]: e for e in E.finals(json.load(open(f"{E.ROOT}/{s}/days.json")))}[gid]
            except (OSError, KeyError):
                continue
            if not N.roster_ids(s):
                continue
            read_any += 1
            g = N.normalize(raw, gid, ev, s)
            for t, v in g["teams"].items():
                rows = [p for p in g["players"] if p["team"] == t and not p["dnp"]]
                self.assertEqual(sum(p["pts"] for p in rows), v["score"], (s, gid, t))
                if s < "2020-21":                    # later: an overtime, and two boxes ESPN left minutes out of
                    self.assertEqual(sum(p["min"] for p in rows), 200, (s, gid, t))
        if not read_any:
            self.skipTest("the seasons' raw games are not on this machine")


class B421(unittest.TestCase):
    def box(self, copy="h9", line="h0", plays=None):
        """The home box with h0's whole line again under a sixth man."""
        s = game(HOME, AWAY, [shot(n, i, "H" if i in HOME else "A") for n, i in enumerate(HOME + AWAY)] if plays is None else plays)
        rows = s["boxscore"]["players"][1]["statistics"][0]["athletes"]
        rows.append({"athlete": {"id": copy, "displayName": copy}, "stats": list(next(r for r in rows if r["athlete"]["id"] == line)["stats"])})
        return s

    def test_the_copy_goes(self):
        g = read(self.box(), ROSTER)
        self.assertEqual(points(g), {"H": 80, "A": 60})
        self.assertEqual([p["eid"] for p in g["players"] if p["team"] == "H"], HOME)

    def test_it_stays_unless_everything_agrees(self):
        self.assertEqual(points(read(self.box(plays=[]), ROSTER))["H"], 96)                  # no play-by-play to say who is real
        both = [shot(n, i, "H") for n, i in enumerate(HOME + ["h9"])]
        self.assertEqual(points(read(self.box(plays=both), ROSTER))["H"], 96)                 # both men are in it
        s = self.box()
        s["boxscore"]["players"][1]["statistics"][0]["athletes"][-1]["stats"][0] = "39"       # not the same line
        self.assertEqual(points(read(s, ROSTER))["H"], 96)
        s = self.box()
        s["header"]["competitions"][0]["competitors"][0]["score"] = "90"                      # taking it out would not make the score
        self.assertEqual(points(read(s, ROSTER))["H"], 96)

    def test_two_men_with_the_same_line_in_a_box_that_adds_up(self):
        """All five home men here have the same line, and nobody goes."""
        self.assertEqual(len([p for p in read(game(HOME, AWAY, [shot(1, "h0", "H")]), ROSTER)["players"] if p["team"] == "H"]), 5)


if __name__ == "__main__":
    unittest.main()
