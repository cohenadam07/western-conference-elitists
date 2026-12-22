"""B403 (Dec 2026): Self-creation for 2024-25 and 2025-26 was still on the July closest-defender tables while the shot split beside
it was on October's (Durant 2025-26: 817 against 974). rebuild_selfcr.py remakes the one stat. All rows here are made up.

    python3 pipeline/basketball/tests_b403.py
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import defender_check as D  # noqa: E402
import rebuild_selfcr as R  # noqa: E402
import savant_config as C  # noqa: E402
import savant_engine as E  # noqa: E402

S = "2025-26"
NEW = {"range_very_tight": 100, "range_tight": 300, "range_open": 350, "range_wide": 250}      # 400 of 1,000 = 40.0


def band(ln, b, season):
    return pd.DataFrame([{C.FIELD_MAP["ptshot"]["fga"]: NEW[b] // (1 if ln is None else 10)}], index=[1])


class Rebuild(unittest.TestCase):
    def run_it(self, *flags, have=lambda season, ln: ln != 75, panel_tight=300):
        old = {w: {"v": 33.0, "n": 330} for w in C.WINDOWS}
        pts = {"season": {"v": 20.0, "n": 900}}
        doc = {"built": "x", "data": {S: {"players": [{"id": 1, "name": "A", "m": {"pts": pts, "selfcr": old}},
                                                      {"id": 2, "name": "B", "m": {"pts": pts, "selfcr": old}}]}}}
        pan = {"players": {"1": {"ss": {"def": {D.VT: [10.0, 50, 100], D.TT: [30.0, 50, panel_tight], "4-6 Feet - Open": [35.0, 50, 350],
                                                "6+ Feet - Wide Open": [25.0, 50, 250]}}}}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(R, "cached", have), mock.patch.object(E, "load_ptshot", band), \
             mock.patch.object(C, "CACHE_DIR", d), contextlib.redirect_stdout(io.StringIO()) as said:
            os.makedirs(os.path.join(d, "savant-ext", "panels"))
            json.dump(doc, open(os.path.join(d, "savant-data.json"), "w"))
            json.dump(pan, open(os.path.join(d, "savant-ext", "panels", f"{S}.json"), "w"))
            code = R.main([S, "--public", d, "--cache", d, *flags])
            return code, doc, json.load(open(os.path.join(d, "savant-data.json"))), said.getvalue()

    def test_every_window_moves_to_the_new_tables_and_nothing_else_changes(self):
        code, old, new, _ = self.run_it()
        a, b = new["data"][S]["players"]
        self.assertEqual(code, 0)
        self.assertEqual(a["m"]["selfcr"], {"season": {"v": 40.0, "n": 400}, "l10": {"v": 40.0, "n": 40}, "l25": {"v": 40.0, "n": 40}})
        self.assertNotIn("selfcr", b["m"], "a man the new tables have no row for keeps no old number")
        self.assertEqual(a["m"]["pts"], old["data"][S]["players"][0]["m"]["pts"])
        self.assertEqual(new["built"], "x")

    def test_check_writes_nothing(self):
        _, old, new, said = self.run_it("--check")
        self.assertEqual(new, old)
        self.assertIn("nothing written", said)

    def test_a_disagreement_with_the_shot_split_stops_the_write(self):
        code, old, new, said = self.run_it(panel_tight=310)
        self.assertEqual((code, new), (1, old))
        self.assertIn("still wrong", said)

    def test_a_missing_season_table_stops_and_never_fetches(self):
        with mock.patch.object(E, "load_ptshot", side_effect=AssertionError("fetched")), self.assertRaises(SystemExit) as e:
            self.run_it(have=lambda season, ln: False)
        self.assertIn("nothing fetched", str(e.exception))


if __name__ == "__main__":
    unittest.main()
