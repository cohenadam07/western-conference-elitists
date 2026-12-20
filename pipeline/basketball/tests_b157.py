"""B157: NBA Coaching counted the 2023 In-Season Tournament final as a regular-season game.

ESPN's note for Lakers-Pacers, Dec 9 2023 (401607495), is "NBA In-Season Tournament Championship", from before the
event was renamed the NBA Cup. coaching/espn_games.counts matched only "cup championship", so the game went into the
2023-24 index as a regular-season game, and from there into NBA Coaching's rotation, stints and decisions: the Lakers
and the Pacers had 83 regular-season games, Austin Reaves 83 in Darvin Ham's rotation. The NBA does not count the
final, and NBA Coaching's own games file leaves it out (it is the only game id in the 75 rotation, stints and decisions
files of 2002-03 to 2026-27 that the season's games file does not hold, Dec 19 2026).

Now counts() refuses it; espn_games.settle_index holds a saved index to counts() without fetching anything (a
finished season's index is written once), and process.process runs it first; refresh_live.standing_check matches
every game id of the three files to the games file (KNOWN_EXTRA_GAMES holds the 2023 final until 2023-24 is processed
again). espn_source.counts_in_season has the same gap, B101, fixed with the past-season rebuild.

    python3 pipeline/basketball/tests_b157.py
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_games as G  # noqa: E402
import refresh_live as R  # noqa: E402


def game(note, home="LAL", away="IND", gid="401607495"):
    return {"gid": gid, "home": home, "away": away, "note": note}


def write_gz(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt") as fh:
        json.dump(obj, fh)


class Counts(unittest.TestCase):
    def test_the_2023_final_under_its_first_name_is_left_out(self):
        self.assertFalse(G.counts(game("NBA In-Season Tournament Championship")))

    def test_the_cup_final_is_left_out(self):
        self.assertFalse(G.counts(game("Emirates NBA Cup Championship", "OKC", "MIL")))
        self.assertFalse(G.counts(game("NBA Cup Championship", "NYK", "SAS")))

    def test_tournament_group_and_knockout_games_still_count(self):
        for note in ("NBA In-Season Tournament - West Group A", "NBA In-Season Tournament - Semifinals",
                     "Emirates NBA Cup - Quarterfinals", None, ""):
            self.assertTrue(G.counts(game(note)), note)

    def test_old_names_count_and_all_star_teams_do_not(self):
        self.assertTrue(G.counts(game(None, "SEA", "NJ")))
        self.assertFalse(G.counts(game("All-Star Game", "EAST", "WEST")))


class SettleIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root, G.CACHE_ROOT, self.was = self.tmp.name, self.tmp.name, G.CACHE_ROOT
        self.d = os.path.join(self.root, "2023-24")
        self.files = {"401607495": game("NBA In-Season Tournament Championship"),
                      "401607493": game("NBA In-Season Tournament - Semifinals", "LAL", "NOP", "401607493"),
                      "401584689": game(None, "DEN", "LAL", "401584689")}
        for g, n in self.files.items():
            write_gz(os.path.join(self.d, "games", f"{g}.json.gz"), n)
        self.index = {"401607495": ["2023-12-09", 2, "LAL", "IND"], "401607493": ["2023-12-07", 2, "LAL", "NOP"],
                      "401584689": ["2023-10-24", 2, "DEN", "LAL"], "401585000": ["2024-01-01", 2, "BOS", "NYK"]}
        json.dump(self.index, open(os.path.join(self.d, "index.json"), "w"))

    def tearDown(self):
        G.CACHE_ROOT = self.was
        self.tmp.cleanup()

    def test_the_final_is_taken_out_and_nothing_else(self):
        said = []
        self.assertEqual(G.settle_index("2023-24", log=said.append), ["401607495"])
        want = {k: v for k, v in self.index.items() if k != "401607495"}
        self.assertEqual(G.index_of("2023-24"), want)          # a game with no saved file (401585000) is kept
        self.assertEqual(len(said), 1)
        self.assertIn("401607495", said[0])

    def test_no_game_file_is_touched(self):
        before = {f: open(os.path.join(self.d, "games", f), "rb").read() for f in os.listdir(os.path.join(self.d, "games"))}
        G.settle_index("2023-24", log=lambda *a: None)
        after = {f: open(os.path.join(self.d, "games", f), "rb").read() for f in os.listdir(os.path.join(self.d, "games"))}
        self.assertEqual(before, after)

    def test_a_settled_index_is_not_written_again(self):
        G.settle_index("2023-24", log=lambda *a: None)
        p = os.path.join(self.d, "index.json")
        os.utime(p, (1_000_000_000, 1_000_000_000))
        self.assertEqual(G.settle_index("2023-24", log=lambda *a: None), [])
        self.assertEqual(os.path.getmtime(p), 1_000_000_000)
        self.assertEqual(sorted(os.listdir(self.d)), ["games", "index.json"])      # no .tmp left behind

    def test_an_unreadable_game_file_is_kept(self):
        open(os.path.join(self.d, "games", "401584689.json.gz"), "wb").write(b"not gzip")
        self.assertEqual(G.settle_index("2023-24", log=lambda *a: None), ["401607495"])
        self.assertIn("401584689", G.index_of("2023-24"))

    def test_no_index_no_change(self):
        self.assertEqual(G.settle_index("2001-02", log=lambda *a: None), [])
        self.assertFalse(os.path.exists(os.path.join(self.root, "2001-02")))

    def test_process_settles_first(self):
        src = open(os.path.join(HERE, "coaching", "process.py")).read()
        body = src[src.index("def process(season"):]
        self.assertLess(body.index("G.settle_index(season"), body.index("idx = G.index_of(season)"))


GAMES = ["type", "coach", "gid", "date", "team", "fg3r", "trans_share", "o_trans_share", "pace"]


class StandingCheck(unittest.TestCase):
    """The games of the rotation, stints and decisions files against the season's games file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pub = self.tmp.name
        self.games = [["RS", "Coach A", f"g{i}", "2024-01-01", "LAL", 0.40, 0.17, 0.17, 99.0] for i in range(400)]
        self.files = {k: [[f"g{i}", "2024-01-01", "LAL"] for i in range(400)] for k in ("rotation", "stints", "decisions")}
        self.columns = {k: ["gid", "date", "team"] for k in self.files}

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, **kw):
        write_gz(os.path.join(self.pub, "bcs", "data", "games", "2023-24.json.gz"), dict(columns=GAMES, rows=self.games))
        for k, rows in self.files.items():
            write_gz(os.path.join(self.pub, "bcs", "data", k, "2023-24.json.gz"), dict(columns=self.columns[k], rows=rows))
        kw.setdefault("known", {})
        kw.setdefault("known_games", {})
        kw.setdefault("in_progress", "2099-00")
        return R.standing_check(self.pub, **kw)

    def b157(self, r, key="problems"):
        return [p for p in r[key] if "(B157)" in p]

    def test_clean(self):
        r = self.run_check()
        self.assertEqual(self.b157(r), [])
        self.assertEqual(r["covered"]["files matched to the games"], 3)

    def test_the_final_in_every_file(self):
        for rows in self.files.values():
            rows.append(["401607495", "2023-12-09", "LAL"])
        got = self.b157(self.run_check())
        self.assertEqual(len(got), 3)
        self.assertIn("2023-24: 1 game(s) in the stints file that the season's games file does not hold, e.g. 401607495", " ".join(got))

    def test_known_is_a_note_and_says_when_it_is_gone(self):
        self.files["rotation"].append(["401607495", "2023-12-09", "LAL"])
        known = {("2023-24", "401607495"): "B157"}
        r = self.run_check(known_games=known)
        self.assertEqual(self.b157(r), [])
        self.assertTrue(any(n.startswith("known (B157): 2023-24 401607495") for n in r["notes"]))
        self.files["rotation"].pop()
        r = self.run_check(known_games=known)
        self.assertTrue(any("is gone: take it out of KNOWN_EXTRA_GAMES" in n for n in r["notes"]))

    def test_a_past_season_is_a_warning_to_the_cloud(self):
        self.files["decisions"].append(["401607495", "2023-12-09", "LAL"])
        r = self.run_check(live="2026-27")
        self.assertEqual(self.b157(r), [])
        self.assertEqual(len(self.b157(r, "warnings")), 1)
        self.assertEqual(len(self.b157(self.run_check(live="2023-24"))), 1)

    def test_team_games_without_an_id_yet(self):
        # the season in progress before registry.py: rows with neither coach nor game id, their games in the stints
        for r in self.games[:4]:
            r[1], r[2] = None, None
        r = self.run_check(live="2023-24")
        self.assertEqual(self.b157(r), [])
        self.assertTrue(any("no more than the 4 team-game(s)" in n for n in r["notes"]))
        self.files["stints"] += [[f"x{i}", "2024-01-02", "LAL"] for i in range(5)]           # more than could be those
        self.assertEqual(len(self.b157(self.run_check(live="2023-24"))), 1)

    def test_no_gid_column_is_a_problem(self):
        self.columns["rotation"] = ["game", "date", "team"]
        got = self.b157(self.run_check())
        self.assertEqual(len(got), 1)
        self.assertIn("rotation file has no gid column", got[0])

    def test_before_2002_03_is_not_matched(self):
        os.makedirs(os.path.join(self.pub, "bcs", "data", "games"), exist_ok=True)
        write_gz(os.path.join(self.pub, "bcs", "data", "games", "2001-02.json.gz"), dict(columns=GAMES, rows=[]))
        write_gz(os.path.join(self.pub, "bcs", "data", "stints", "2001-02.json.gz"), dict(columns=["gid"], rows=[["z"]]))
        r = self.run_check()
        self.assertEqual(self.b157(r), [])
        self.assertEqual(r["covered"]["files matched to the games"], 3)


class Published(unittest.TestCase):
    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "public", "bcs", "data", "games")), "no published coaching files")
    def test_only_the_known_final(self):
        pub = os.path.join(ROOT, "public")
        r = R.standing_check(pub, known_games={})
        self.assertEqual(sorted(p for p in r["problems"] if "(B157)" in p),
                         [f"2023-24: 1 game(s) in the {k} file that the season's games file does not hold, e.g. 401607495: "
                          f"a game the NBA does not count, such as a Cup final? (B157)" for k in ("decisions", "rotation", "stints")])
        r = R.standing_check(pub)
        self.assertEqual([p for p in r["problems"] if "(B157)" in p], [])
        self.assertGreaterEqual(r["covered"]["files matched to the games"], 75)


if __name__ == "__main__":
    unittest.main()
