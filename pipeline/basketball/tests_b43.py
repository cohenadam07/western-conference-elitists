"""B43: NBA Savant's finished seasons counted by the rules the season in progress is counted by.

seed/ext-pbp holds the finished seasons' play-by-play counts, made on the Mac from ESPN's games. Nothing rebuilt
them when the counting rules changed: the transition window went to 10 s from the miss in Dec 2026 (B43) and
every past season kept the old count, and the December fixes to substitutions, box repeats, names and the
in-season tournament final (B101, B141, B145, B146, B148, B154) reached only the season in progress. The seed
was counted again on Dec 19 2026 (tools/b43_from_cache.py, read-only over the Mac's ESPN cache), and
seed/ext-pbp-rules.json records the fingerprint of the rules it was counted under (seed_rules.py). These tests
fail when the code's fingerprint differs, so a change to the counting rules comes with a recount, and they pin
cases checked by hand against the NBA's own game logs.

    python3 pipeline/basketball/tests_b43.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import seed_rules as R  # noqa: E402

SEED = os.path.join(HERE, "seed", "ext-pbp")
SEASONS = [f"{y}-{str(y + 1)[2:]}" for y in range(2002, 2026)]


def season(s):
    return json.load(open(os.path.join(SEED, f"{s}.json")))


class Fingerprint(unittest.TestCase):
    def test_the_seed_was_counted_under_the_rules_the_code_has(self):
        rec = json.load(open(R.RULES))
        self.assertEqual(rec["fingerprint"], R.fingerprint(),
                         "the play-by-play counting rules changed since seed/ext-pbp was made: count the finished "
                         "seasons again (tools/b43_from_cache.py) and record the rules (seed_rules.write)")
        self.assertEqual(rec["parts"], R.parts())

    def test_every_finished_season_is_in_the_record_and_the_seed(self):
        rec = json.load(open(R.RULES))
        self.assertEqual(rec["seasons"], SEASONS)
        self.assertEqual(sorted(f[:-5] for f in os.listdir(SEED) if f.endswith(".json")), SEASONS)

    def copy(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d)
        os.makedirs(os.path.join(d, "coaching"))
        for m in R.MODULES + ("espn_source", "seed_rules"):
            shutil.copy(os.path.join(HERE, m + ".py"), os.path.join(d, m + ".py"))
        os.makedirs(os.path.join(d, "seed"))
        for f in R.DATA:
            shutil.copy(os.path.join(HERE, f), os.path.join(d, f))
        return d

    def print_in(self, d):
        return subprocess.run([sys.executable, "-c", "import seed_rules as R; print(R.fingerprint())"], cwd=d,
                              capture_output=True, text=True, check=True).stdout.strip()

    def test_a_rule_change_moves_it(self):
        for m, old, new in (("ext_pbp", "TRANSITION_MISS_SECONDS = 10.0", "TRANSITION_MISS_SECONDS = 11.0"),
                            ("espn_tables", "SUB_ID = 584", "SUB_ID = 585")):
            d = self.copy()
            p = os.path.join(d, m + ".py")
            src = open(p).read()
            self.assertIn(old, src)
            open(p, "w").write(src.replace(old, new, 1))
            self.assertNotEqual(self.print_in(d), R.fingerprint(), m)

    def test_the_game_filter_and_the_aliases_move_it(self):
        d = self.copy()
        p = os.path.join(d, "espn_source.py")
        src = open(p).read()
        i = src.index("def counts_in_season")
        open(p, "w").write(src[:i] + src[i:].replace("return", "return not", 1))
        self.assertNotEqual(self.print_in(d), R.fingerprint())
        d = self.copy()
        a = os.path.join(d, "seed", "espn_aliases.json")
        open(a, "a").write("\n")
        self.assertNotEqual(self.print_in(d), R.fingerprint())

    def test_a_comment_or_a_docstring_does_not(self):
        d = self.copy()
        p = os.path.join(d, "ext_pbp.py")
        src = open(p).read()
        open(p, "w").write("# a note\n" + src.replace('"""', '"""Edited. ', 1))
        self.assertEqual(self.print_in(d), R.fingerprint())

    def test_the_rest_of_espn_source_does_not(self):
        d = self.copy()
        p = os.path.join(d, "espn_source.py")
        open(p, "a").write("\n\ndef unrelated():\n    return 1\n")
        self.assertEqual(self.print_in(d), R.fingerprint())


class ByHand(unittest.TestCase):
    """Games played (gp: games with time on the floor in the plays) against the NBA's own game logs
    (PlayerGameLogs, the Mac's cache), Dec 19 2026."""
    CASES = (
        ("2023-24", "1630559", 82, "Austin Reaves: 82, not 83 with the 2023 tournament final (B101)"),
        ("2004-05", "2604", 33, "Theron Smith CHA: 33, not 83 with Steven Smith's games (B146)"),
        ("2005-06", "2774", 66, "Bernard Robinson CHA: 66, not 24"),
        ("2006-07", "101150", 61, "Lou Williams PHI: 61, not 48"),
        ("2008-09", "200766", 9, "Marcus Williams GSW: 9, none before (B134)"),
        ("2012-13", "203187", 8, "Chris Johnson MEM: 8, none before (B134)"),
    )

    def test_cases(self):
        for s, pid, gp, why in self.CASES:
            row = season(s).get(pid)
            self.assertIsNotNone(row, why)
            self.assertEqual(row.get("gp"), gp, why)


class Transition(unittest.TestCase):
    """The 10 s window (B43): before the recount the league's transition share of shots read 11.5% to 13.1% in
    2002-03 to 2016-17 and 16.4% to 17.1% after; it now reads 14.0% to 15.9% and 17.1% to 18.1%."""

    def test_every_season_has_transition_shots_at_the_new_rate(self):
        for s in SEASONS:
            d = season(s)
            tr = sum((r.get("tr_fga") or 0) for r in d.values())
            hc = sum((r.get("hc_fga") or 0) for r in d.values())
            share = tr / (tr + hc)
            self.assertGreater(share, 0.135, s)
            self.assertLess(share, 0.19, s)

    def test_threes_in_transition_are_counted_in_2002_03_and_2021_22(self):
        for s in ("2002-03", "2021-22"):
            self.assertGreater(sum((r.get("tr_fg3m") or 0) for r in season(s).values()), 500, s)


if __name__ == "__main__":
    unittest.main(verbosity=1)
