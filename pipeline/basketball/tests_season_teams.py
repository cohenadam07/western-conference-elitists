"""tests_season_teams.py — B117 (Dec 18 2026): a finished season's player sits under the team of his last game.

    python3 -W ignore pipeline/basketball/tests_season_teams.py

Until Dec 2026 the 1996-97 to 2025-26 seasons took a player's team from the NBA's player index, his team when the index
was read (a retired man's, the team NBA.com files his career under): Michael Jordan's 2001-02 read Chicago, and 1,036
of 14,569 player-seasons read a team other than the one each man finished the season with. On the code before the fix
season_teams.py does not exist and the published archive fails Published.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import season_teams as ST   # noqa: E402

ARCHIVE = os.path.join(HERE, "..", "..", "public", "savant-data.json")


def log(pid, date, team, gid=None):
    return dict(PLAYER_ID=pid, GAME_DATE=date, GAME_ID=gid or f"{date}-{team}", TEAM_ABBREVIATION=team)


class LastGame(unittest.TestCase):
    def test_the_team_of_his_last_game(self):
        logs = [log(893, "2001-10-30", "WAS"), log(893, "2002-04-16", "WAS"),
                # Adonal Foyle 2008-09: Orlando, traded to Memphis, waived, back with Orlando. Basketball-Reference lists
                # his teams in the order he joined them, so its last row reads Memphis.
                log(1, "2008-11-01", "ORL"), log(1, "2009-02-20", "MEM"), log(1, "2009-04-10", "ORL"),
                # JaVale McGee 2014-15, logged out of order: the date decides, not the row
                log(2, "2015-03-01", "PHI"), log(2, "2014-11-01", "DEN")]
        self.assertEqual(ST.last_teams(logs), {893: "WAS", 1: "ORL", 2: "PHI"})

    def test_the_box_when_no_game_is_logged(self):
        players = [{"id": 893, "team": "CHI"}, {"id": 3, "team": "SAC"}, {"id": "br:x", "team": "BOS"}]
        t, n = ST.season_table(players, [log(893, "2002-04-16", "WAS")], {3: "SAS"})
        self.assertEqual(t, {893: "WAS", 3: "SAS"})
        self.assertEqual((n["games"], n["box"], n["neither"]), (1, 1, 1))

    def test_apply_and_differences(self):
        d = {"data": {"2001-02": {"players": [{"id": 893, "name": "Michael Jordan", "team": "CHI"}]},
                      "1995-96": {"players": [{"id": 893, "name": "Michael Jordan", "team": "CHI"}]}}}
        table = {"2001-02": {"893": "WAS"}}
        self.assertEqual(ST.differences(d, table), [("2001-02", 893, "Michael Jordan", "CHI", "WAS")])
        ST.apply(d, table)
        self.assertEqual([d["data"][s]["players"][0]["team"] for s in ("2001-02", "1995-96")], ["WAS", "CHI"])
        self.assertEqual(ST.differences(d, table), [])


class Published(unittest.TestCase):
    """The archive this checkout publishes against the committed table, every listed player-season."""

    def test_archive(self):
        if not os.path.exists(ARCHIVE):
            self.skipTest("no public/savant-data.json in this checkout")
        d = json.load(open(ARCHIVE))
        table = ST.load_table()
        self.assertGreaterEqual(sum(len(v) for v in table.values()), 14569)
        self.assertEqual(min(table), "1996-97")
        diff = ST.differences(d, table)
        self.assertEqual(diff, [], f"{len(diff)} player-seasons under another team, e.g. {diff[:3]}")
        jordan = {s: p["team"] for s, b in d["data"].items() for p in b["players"] if p.get("id") == 893}
        self.assertEqual((jordan["2001-02"], jordan["2002-03"], jordan["1997-98"]), ("WAS", "WAS", "CHI"))


if __name__ == "__main__":
    unittest.main()
