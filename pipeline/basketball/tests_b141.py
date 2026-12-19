"""B141: players split between an ESPN stand-in id and their NBA id in NBA Coaching and NBA Savant's
play-by-play stats.

Both matched an ESPN id once, on the first team it appeared for in the season, and only by name. Flip
Murray (ESPN "Ronald Murray") began 2005-06 in Seattle and the archive lists him in Cleveland, so he
was "e1777" for 89 games; Walter Herrmann is "Walter Herrmann Heinrich" to ESPN. espn_alias.py tries
the later teams when the first finds no one, and seed/espn_aliases.json joins three names on their
games and minutes. B142: the team-season files that hold a stand-in id get the same order every run.

    python3 pipeline/basketball/tests_b141.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_alias as EA  # noqa: E402
import espn_history as H  # noqa: E402
import process as P  # noqa: E402
from namematch import Matcher  # noqa: E402

ARCHIVE_0506 = [dict(id=2436, name="Flip Murray", team="CLE"), dict(id=1, name="Ray Allen", team="SEA"),
                dict(id=2, name="Tyronn Lue", team="ATL")]
ARCHIVE_0708 = [dict(id=200766, name="Marcus Williams", team="NJN"), dict(id=201173, name="Marcus Williams", team="LAC"),
                dict(id=200835, name="Walter Herrmann", team="DET"), dict(id=3, name="Jason Williams", team="MIA")]


def game(*players):
    """A parsed coaching game: {ESPN id: {name, team}}."""
    return {"players": {e: {"name": n, "team": t} for e, n, t in players}}


def hist_game(*players):
    """An espn_source game: players as a list with eid."""
    return {"players": [{"eid": e, "name": n, "team": t} for e, n, t in players]}


class Aliases(unittest.TestCase):
    def test_the_three(self):
        self.assertEqual(EA.aliases(), {"3058": 200835, "3478": 201632, "3036": 200790})

    def test_each_says_why(self):
        d = json.load(open(EA.PATH))
        for k, v in d.items():
            if k.startswith("_"):
                continue
            self.assertTrue(k.isdigit(), k)
            self.assertIsInstance(v["nba"], int)
            for f in ("espn_name", "nba_name", "evidence"):
                self.assertTrue(v.get(f), (k, f))
            self.assertIn(" vs ", v["evidence"])          # the games and minutes, both sides

    def test_none_is_already_in_nba_savants_own_map(self):
        saved = json.load(open(os.path.join(HERE, "seed", "espn_ids.json")))
        self.assertEqual(set(EA.aliases()) & set(map(str, saved)), set())

    def test_a_missing_file_is_no_aliases(self):
        self.assertEqual(EA.aliases("/nonexistent/espn_aliases.json"), {})


class AcrossTeams(unittest.TestCase):
    m = Matcher(ARCHIVE_0506 + [dict(id=9, name="Lawrence Murray", team="SEA")])

    def test_a_first_team_match_is_kept(self):
        # his first team finds the Seattle Murray; the later team would find Flip. First wins, as before.
        self.assertEqual(EA.find_across_teams(self.m, [("Ronald Murray", "SEA"), ("Ronald Murray", "CLE")]), 9)

    def test_a_failed_first_team_tries_the_later_ones(self):
        m = Matcher(ARCHIVE_0506)
        self.assertEqual(EA.find_across_teams(m, [("Ronald Murray", "SEA"), ("Ronald Murray", "CLE")]), 2436)

    def test_later_teams_that_disagree_give_no_one(self):
        m = Matcher([dict(id=10, name="Bob Smith", team="BOS"), dict(id=11, name="Joe Smith", team="NYK")])
        self.assertIsNone(EA.find_across_teams(m, [("Al Smith", "MIA"), ("Al Smith", "BOS"), ("Al Smith", "NYK")]))

    def test_nothing_to_go_on(self):
        self.assertIsNone(EA.find_across_teams(self.m, []))


class Coaching(unittest.TestCase):
    def test_flip_murray_2005_06(self):
        games = [game(("1777", "Ronald Murray", "SEA"), ("1", "Ray Allen", "SEA")),
                 game(("1777", "Ronald Murray", "CLE"), ("2", "Tyronn Lue", "ATL"))]
        idmap, unmapped = P.map_ids(games, 2005, ARCHIVE_0506, {}, {})
        self.assertEqual(idmap, {"1777": 2436, "1": 1, "2": 2})
        self.assertEqual(unmapped, {})

    def test_the_alias_where_he_is_on_the_cards(self):
        games = [game(("3058", "Walter Herrmann Heinrich", "CHA")), game(("3058", "Walter Herrmann Heinrich", "DET"))]
        self.assertEqual(P.map_ids(games, 2007, ARCHIVE_0708, {}, EA.aliases())[0], {"3058": 200835})

    def test_no_alias_without_the_card(self):
        games = [game(("3058", "Walter Herrmann Heinrich", "CHA"))]
        idmap, unmapped = P.map_ids(games, 2007, ARCHIVE_0506, {}, EA.aliases())
        self.assertEqual(idmap, {})
        self.assertEqual(unmapped, {"3058": "Walter Herrmann Heinrich"})

    def test_namesakes_go_to_the_one_on_his_team(self):
        # 2007-08: the Arizona Marcus Williams played one game for San Antonio, then the Clippers
        games = [game(("3240", "Marcus Williams", "SA")), game(("3240", "Marcus Williams", "LAC"))]
        self.assertEqual(P.map_ids(games, 2007, ARCHIVE_0708, {}, {})[0], {"3240": 201173})

    def test_a_namesake_on_neither_listed_team_stays_apart(self):
        # 2008-09: the UConn Marcus Williams played for Golden State; the archive lists him in New Jersey (#185)
        games = [game(("3039", "Marcus Williams", "GS"))]
        self.assertEqual(P.map_ids(games, 2007, ARCHIVE_0708, {}, {})[0], {})

    def test_nba_savants_map_still_comes_first(self):
        games = [game(("3058", "Walter Herrmann Heinrich", "CHA"))]
        self.assertEqual(P.map_ids(games, 2007, ARCHIVE_0708, {"3058": 3}, EA.aliases())[0], {"3058": 3})

    def test_a_saved_id_off_the_cards_falls_to_the_alias(self):
        games = [game(("3058", "Walter Herrmann Heinrich", "CHA"))]
        self.assertEqual(P.map_ids(games, 2007, ARCHIVE_0708, {"3058": 99999}, EA.aliases())[0], {"3058": 200835})

    def test_process_uses_it(self):
        src = open(os.path.join(HERE, "coaching", "process.py")).read()
        self.assertIn("map_ids(games, year, archive_players(season), espn_ids(), EA.aliases())", src)


class History(unittest.TestCase):
    def test_flip_murray_and_the_alias(self):
        games = [hist_game(("1777", "Ronald Murray", "SEA"), ("3058", "Walter Herrmann Heinrich", "CHA")),
                 hist_game(("1777", "Ronald Murray", "CLE"))]
        out, miss = H.idmap_for(games, ARCHIVE_0506 + [dict(id=200835, name="Walter Herrmann", team="CHA")])
        self.assertEqual(out, {"1777": 2436, "3058": 200835})
        self.assertEqual(miss, [])

    def test_a_miss_is_named_by_his_first_appearance(self):
        games = [hist_game(("5", "Nobody Here", "SEA")), hist_game(("5", "Nobody Here", "CLE"))]
        self.assertEqual(H.idmap_for(games, ARCHIVE_0506), ({}, ["Nobody Here (SEA)"]))


class FileOrder(unittest.TestCase):
    """B142: a team-season file with a stand-in id was rewritten every run, in a new order."""
    ROWS, MEN, ONOFF = [2436, "e1777", 1628983, 9], [9, "e3058", 201632, 2436], ["e3478", 1628983, 77]

    def run_with_seed(self, seed, rows, men, onoff):
        import subprocess
        code = ("import sys, json; sys.path[:0] = [%r]; import build; "
                "print(json.dumps(build.file_ids(%r, %r, %r)))" % (os.path.join(HERE, "coaching"), rows, men, onoff))
        env = dict(os.environ, PYTHONHASHSEED=str(seed))
        return json.loads(subprocess.run([sys.executable, "-W", "ignore", "-c", code], env=env, capture_output=True, text=True, check=True).stdout.splitlines()[-1])

    def test_the_same_order_whatever_the_hash_seed(self):
        got = {tuple(self.run_with_seed(seed, self.ROWS, self.MEN, self.ONOFF)) for seed in (0, 1, 2, 3, 4, 5)}
        self.assertEqual(len(got), 1, got)
        self.assertEqual(list(got)[0][-3:], ("e1777", "e3058", "e3478"))

    def test_a_file_without_a_stand_in_keeps_its_order(self):
        import build as BLD
        rows, men, onoff = [1630000 + 7 * k for k in range(40)], [1630000 + 7 * k for k in range(0, 40, 3)] + [64, 8], [1630007, 2, 1630000 + 512]
        self.assertEqual(BLD.file_ids(rows, men, onoff), list(set(rows) | set(men) | set(onoff)))

    def test_every_id_once(self):
        import build as BLD
        got = BLD.file_ids(self.ROWS, self.MEN, self.ONOFF)
        self.assertEqual(sorted(map(str, got)), sorted({str(i) for i in self.ROWS + self.MEN + self.ONOFF}))

    def test_the_build_uses_it(self):
        src = open(os.path.join(HERE, "coaching", "build.py")).read()
        self.assertIn("for pid in file_ids(", src)
        self.assertNotIn('ids = {row["id"] for row in r["rows"]} | set(', src)


class RefreshAlarm(unittest.TestCase):
    """B141's refresh gate: a man with regular-season minutes and no NBA id."""

    def proc(self, *games):
        return {"games": [dict(date=d, stype=st, players={pid: dict(name=n, team=t, sec=sec)}) for d, st, pid, n, t, sec in games]}

    def setUp(self):
        import refresh_live
        self.R = refresh_live

    def test_a_stand_in_with_minutes_alarms(self):
        out = self.R.ids_check(self.proc(("2026-12-01", 2, "e3137259", "Gabe Vincent", "SAC", 600),
                                         ("2026-12-03", 2, "e3137259", "Gabe Vincent", "SAC", 300)), "2026-12-18")
        self.assertEqual(len(out), 1)
        self.assertIn("Gabe Vincent (SAC, ESPN 3137259): 15.0 minutes in 2 games and no NBA id", out[0])

    def test_nothing_to_say(self):
        self.assertEqual(self.R.ids_check(self.proc(
            ("2026-12-01", 2, "1629216", "Gabe Vincent", "SAC", 600),        # matched
            ("2026-12-01", 2, "e1", "Did Not Play", "SAC", 0),              # no minutes
            ("2026-12-01", 3, "e2", "Playoffs Only", "SAC", 900),           # the cards are the regular season's
            ("2026-12-19", 2, "e3", "Debut Tonight", "SAC", 900)),          # after the cards' through date
            "2026-12-18"), [])

    def test_the_biggest_first_and_every_team(self):
        out = self.R.ids_check(self.proc(("2026-11-01", 2, "e9", "A", "LAL", 60), ("2026-11-02", 2, "e9", "A", "MEM", 60),
                                         ("2026-11-02", 2, "e8", "B", "CLE", 600)), None)
        self.assertTrue(out[0].startswith("B (CLE"))
        self.assertIn("A (LAL/MEM, ESPN 9): 2.0 minutes in 2 games", out[1])

    def test_the_refresh_runs_it(self):
        src = open(os.path.join(HERE, "coaching", "refresh_live.py")).read()
        i, j = src.index("def check_data_room("), src.index("def standing_check(")
        self.assertIn("split = ids_check(proc, ", src[i:j])
        self.assertIn('print(f"::error::NBA Coaching Savant players {season}: {p}")', src[i:j])


if __name__ == "__main__":
    unittest.main()
