"""Phase 3, item 2a (Dec 2026): the standing check on the published coaching files (refresh_live.standing_check, held
every night in the cloud refresh) and B92, the challenge announcement ESPN logged twice.

    python3 -W ignore pipeline/basketball/tests_standing.py

Each planted case is the bug's own shape, made small; the published files are checked as they are. On the files
published before the bug squash (c551c09d3e^) the check finds 357 problems in all seven groups (the PR lists them)."""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(HERE, "coaching"))
import refresh_live as R  # noqa: E402

GAMES = ["type", "coach", "gid", "date", "team", "fg3r", "trans_share", "o_trans_share", "pace"]
DECS = ["gid", "date", "team", "opp", "kind", "period", "clock", "a"]


def write_gz(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path, "wt") as fh:
        json.dump(obj, fh)


class Planted(unittest.TestCase):
    """A small league that holds, then each bug put back into it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pub = self.tmp.name
        # 2024-25: 400 regular-season team-games and 4 play-in, all as they should be
        self.games = [["RS", "Coach A", f"g{i}", "2025-01-01", "BOS", 0.40, 0.17, 0.17, 99.0] for i in range(400)]
        self.games += [["PI", "Coach B", f"p{i}", "2025-04-15", "MIA", 0.38, 0.16, 0.16, 97.0] for i in range(4)]
        # 2024-25 challenges: 220, one each, all with a result
        self.decs = [[f"g{i}", "2025-01-01", "BOS", "NYK", "challenge", 2, 100.0, "overturned"] for i in range(220)]
        self.coaches = [dict(id="old01c", hc=True, first="1970-71"), dict(id="new01c", hc=True, first="2010-11")]
        self.pages = {"old01c": dict(records=[dict(season="1970-71", lg="NBA")], career=dict(stats={"tempo_ctl": dict(v=40.0, pct=50)})),
                      "new01c": dict(records=[], career=dict(stats={"tempo_ctl": dict(v=150.0, pct=None)}))}   # unranked: may run past 100

    def tearDown(self):
        self.tmp.cleanup()

    def run_check(self, known=frozenset()):
        write_gz(os.path.join(self.pub, "bcs", "data", "games", "2024-25.json.gz"), dict(columns=GAMES, rows=self.games))
        write_gz(os.path.join(self.pub, "bcs", "data", "decisions", "2024-25.json.gz"), dict(columns=DECS, rows=self.decs))
        os.makedirs(os.path.join(self.pub, "bcs", "c"), exist_ok=True)
        json.dump(dict(coaches=self.coaches), open(os.path.join(self.pub, "bcs", "index.json"), "w"))
        for k, v in self.pages.items():
            json.dump(v, open(os.path.join(self.pub, "bcs", "c", f"{k}.json"), "w"))
        return R.standing_check(self.pub, known)

    def tags(self, known=frozenset()):
        return sorted({p.rsplit("(", 1)[1].rstrip(")") for p in self.run_check(known)[0]})

    def test_clean(self):
        self.assertEqual(self.run_check(), ([], []))

    def test_b09_transition_share(self):
        for r in self.games:
            r[6] = r[7] = 0.096                 # the 2026-27 feed before the fix
        self.assertEqual(self.tags(), ["B09/B24"])

    def test_b17_threes_and_pace(self):
        self.games[0][5] = 0                    # a three-point rate of 0
        self.assertEqual(self.tags(), ["B17"])
        self.games[0][5] = None                 # a blank is a game without play-by-play, not a fault
        self.assertEqual(self.tags(), [])
        for r in self.games[:20]:
            r[8] = 74.4                         # 20 of 400 under 80 (5%); the average stays above 85
        self.assertEqual(self.tags(), ["B17"])

    def test_b26_a_coach_on_every_game(self):
        self.games[-1][1] = None                # a play-in loser with no coach
        self.assertEqual(self.tags(), ["B26"])

    def test_b14_challenges(self):
        self.decs.append(["g0", "2025-01-01", "BOS", "NYK", "challenge", 2, 100.3, None])   # its announcement again
        self.assertEqual(self.tags(), ["B14/B92"])
        self.decs[-1][6] = 40.0                 # a second challenge later in the period: allowed
        self.assertEqual(self.tags(), [])
        self.decs.append(["g0", "2025-01-01", "BOS", "NYK", "challenge", 4, 10.0, "stands"])  # a third in one game
        self.assertEqual(self.tags(), ["B14"])
        self.decs.pop()
        for r in self.decs[:6]:
            r[7] = None                         # 6 of 221 with no result (2.7%)
        self.assertEqual(self.tags(), ["B14"])
        self.decs[0][2] = "NYK"                 # and one filed under the opponent
        self.assertIn("no team or the opponent's", " ".join(self.run_check()[0]))

    def test_b92_known_double_is_a_note_and_says_when_it_is_gone(self):
        self.decs.append(["g0", "2025-01-01", "BOS", "NYK", "challenge", 2, 100.0, None])
        known = {("2024-25", "g0", "BOS", 2, 100.0)}
        problems, notes = self.run_check(known)
        self.assertEqual(problems, [])
        self.assertEqual(len(notes), 1)
        self.assertIn("known (B92)", notes[0])
        self.decs.pop()
        problems, notes = self.run_check(known)
        self.assertEqual(problems, [])
        self.assertIn("is gone: take it out", notes[0])

    def test_b25_ranked_tempo_control(self):
        self.pages["old01c"]["career"]["stats"]["tempo_ctl"]["v"] = 197.2     # Cartwright before the fix
        self.assertEqual(self.tags(), ["B25"])

    def test_b28_basketball_reference_rows(self):
        self.pages["old01c"]["records"] = []    # Season by season empty
        self.assertEqual(self.tags(), ["B28"])


class Published(unittest.TestCase):
    """The files this checkout publishes hold (the same check the nightly refresh makes)."""

    @unittest.skipUnless(os.path.isdir(os.path.join(ROOT, "public", "bcs", "data", "games")), "no published coaching files")
    def test_published_files_hold(self):
        problems, notes = R.standing_check(os.path.join(ROOT, "public"))
        self.assertEqual(problems, [])


class B92(unittest.TestCase):
    """ESPN logged "Warriors Coach's Challenge" twice beside its one result (401307471, Mar 25 2021, 2:29 of the 4th)."""

    def test_one_challenge(self):
        import gamefile as GF
        g = GF.game(json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", "espn", "401307471.json.gz"), "rt")))
        self.assertEqual([(c["team"], c["per"], c["clock"], c["result"]) for c in g["challenges"]], [("GSW", 4, 149.0, "overturned")])


if __name__ == "__main__":
    unittest.main()
