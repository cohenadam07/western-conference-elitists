"""B488: NBA Savant counts a man whose plays ESPN logged under another man's name as himself (coaching/misnamed.py), in the
past seasons' counts, RAPM's stints and the season in progress. NBA Coaching has since B471 (tests_b471.py).

    python3 pipeline/basketball/tests_b488.py
"""
import gzip
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools"), os.path.join(HERE, "coaching")]

import espn_history as H  # noqa: E402
import espn_tables as T  # noqa: E402
import ext_pbp as P  # noqa: E402
import rapm_extract as RX  # noqa: E402
import recount_pbp as RC  # noqa: E402
import seed_rules as R  # noqa: E402

GID = "221105010"                   # HOU, Nov 5 2002: Moochie Norris (608) played 29 minutes, logged as Terence Morris (1012)
MEN = [{"id": 1, "name": "Moochie Norris", "team": "HOU"}, {"id": 2, "name": "Terence Morris", "team": "HOU"}]     # made-up ids


def espn(gid):
    return json.load(gzip.open(os.path.join(HERE, "coaching", "fixtures", "espn", f"{gid}.json.gz"), "rt"))



class Counted(unittest.TestCase):
    def cache(self):
        d = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, d)
        os.makedirs(os.path.join(d, "games"))
        g = espn(GID)
        with gzip.open(os.path.join(d, "games", f"{GID}.json.gz"), "wt") as fh:
            json.dump(g, fh)
        json.dump({GID: [g["date"], 2, g["home"], g["away"]]}, open(os.path.join(d, "index.json"), "w"))
        return d

    def check(self, out):
        self.assertEqual(round(out["1"]["sec"] / 60, 1), 28.9)          # the box has 29
        self.assertNotIn("sec", {k for k, v in out.get("2", {}).items() if v})

    def test_the_recount(self):
        self.check(RC.season("2002-03", self.cache(), MEN)[0])

    def test_espn_history(self):
        out = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, out)
        with mock.patch.object(H.S, "fetch_season", lambda *a, **k: [espn(GID)]), mock.patch.object(H, "archive_players", lambda *a: MEN), \
                mock.patch.object(sys, "argv", ["espn_history.py", "none", out, "2002-03", "2002-03"]), mock.patch("builtins.print"):
            H.main()
        self.check(json.load(open(os.path.join(out, "2002-03.json"))))

    def test_rapm_stints(self):
        rows = json.dumps(RX.game(espn(GID)))
        self.assertIn('"608"', rows)
        self.assertNotIn('"1012"', rows)

    def test_the_season_in_progress(self):
        t = T.SeasonTables("2002-03", [espn(GID)], {}, {}, log=lambda *a: None)
        c = P.game_counts(t.parsed[0]["g"], t.parsed[0])
        self.assertEqual(round(c["608"]["sec"] / 60, 1), 28.9)
        self.assertFalse(c.get("1012", {}).get("sec"))

    def test_a_game_with_nobody_misnamed_is_not_touched(self):
        g = espn("221127009")                                           # Norris and Morris both have minutes in the box
        self.assertIs(H.MN.renamed(g), g)

    def test_the_rule_is_one_the_seed_was_counted_under(self):
        self.assertIn("coaching/misnamed", R.parts())


if __name__ == "__main__":
    unittest.main(verbosity=1)
