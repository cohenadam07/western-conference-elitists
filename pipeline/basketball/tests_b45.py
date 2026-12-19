"""B45: the public mirror's closest-defender bands came without FGA and FGM.

Self-creation (savant_engine, selfcr) reads FGA and lost its 2026-27 season window to a KeyError, and the
shot splits' closest-defender panel (ext_engine) skips a row without FGA and was empty for every player.

    python3 pipeline/basketball/tests_b45.py
"""
import gzip
import json
import os
import re
import sys
import tempfile
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import blank_windows as BW  # noqa: E402
import espn_shim as SH  # noqa: E402
import mirror as MI  # noqa: E402
import savant_engine as E  # noqa: E402

# The mirror's header for player_shooting/very_tight.csv (2027, read Dec 19 2026), and the NBA's for the same table.
MIRROR_COLS = ["PLAYER_ID", "PLAYER", "TEAM", "AGE", "GP", "G", "FREQ%", "FGM", "FGA", "FG%", "EFG%", "2FG FREQ%",
               "2FGM", "2FGA", "2FG%", "3FG FREQ%", "3PM", "3PA", "3P%"]
NBA_COLS = ["PLAYER_ID", "PLAYER_NAME", "PLAYER_LAST_TEAM_ID", "PLAYER_LAST_TEAM_ABBREVIATION", "AGE", "GP", "G",
            "FGA_FREQUENCY", "FGM", "FGA", "FG_PCT", "EFG_PCT", "FG2A_FREQUENCY", "FG2M", "FG2A", "FG2_PCT",
            "FG3A_FREQUENCY", "FG3M", "FG3A", "FG3_PCT"]
BAND = dict(season="2026-27", season_type_all_star="Regular Season", close_def_dist_range_nullable="0-2 Feet - Very Tight")


def mirror_frame():
    row = [1641705, "Victor Wembanyama", "SAS", 22, 20, 20, 19.2, 50, 111, 45.0, 47.3, 15.0, 44, 87, 50.6, 4.2, 6, 24, 25.0]
    return pd.DataFrame([row], columns=MIRROR_COLS)


def nba_frame():
    row = [1641705, "Victor Wembanyama", 1610612759, "SAS", 22, 20, 20, 0.192, 50, 111, 0.45, 0.473, 0.15, 44, 87,
           0.506, 0.042, 6, 24, 0.25]
    return pd.DataFrame([row], columns=NBA_COLS)


class Mirror(unittest.TestCase):
    def test_band_map_keeps_fga_and_fgm(self):
        out = MI._rename(mirror_frame(), MI.MAPS["band"])
        self.assertIn("FGA", out.columns)
        self.assertIn("FGM", out.columns)
        self.assertEqual(int(out["FGA"][0]), 111)
        self.assertAlmostEqual(float(out["FGA_FREQUENCY"][0]), 0.192)

    def test_band_answer_carries_every_number_the_nba_does(self):
        out = MI._rename(mirror_frame(), MI.MAPS["band"])
        self.assertEqual(SH.mirror_short(out, nba_frame()), [])

    def test_short_lists_numbers_not_labels(self):
        out = MI._rename(mirror_frame(), MI.MAPS["band"]).drop(columns=["FGA", "FGM"])
        self.assertEqual(SH.mirror_short(out, nba_frame()), ["FGA", "FGM"])


class FakeMirror:
    updated = "2026-12-18"

    def __init__(self, frame):
        self.frame = frame

    def answer(self, name, params):
        return self.frame


class Shim(unittest.TestCase):
    def shim(self, mirror_df):
        d = tempfile.mkdtemp()
        key = E._key("LeagueDashPlayerPtShot", BAND, 0)
        with gzip.open(os.path.join(d, key + ".json.gz"), "wt") as fh:
            fh.write(nba_frame().to_json(orient="records"))
        SH.LOG.clear()
        return SH.Shim("2026-27", None, d, tracking_dir=d, mirror=FakeMirror(mirror_df), mac_through="2026-12-17")

    def test_a_short_mirror_answer_gives_way_to_the_macs_copy(self):
        short = MI._rename(mirror_frame(), MI.MAPS["band"]).drop(columns=["FGA", "FGM"])
        got = self.shim(short).frames("LeagueDashPlayerPtShot", BAND, [0])[0]
        self.assertIn("FGA", got.columns)
        self.assertIn("mirror short LeagueDashPlayerPtShot: FGA, FGM", SH.LOG)

    def test_a_full_mirror_answer_is_still_used(self):
        full = MI._rename(mirror_frame(), MI.MAPS["band"])
        self.shim(full).frames("LeagueDashPlayerPtShot", BAND, [0])
        self.assertIn("from the mirror LeagueDashPlayerPtShot", SH.LOG)
        self.assertFalse([x for x in SH.LOG if x.startswith("mirror short")])


def savant_doc(cells):
    return {"data": {"2026-27": {"players": [{"m": cells(i)} for i in range(30)]}}}


class Gate(unittest.TestCase):
    def test_a_stat_with_last_n_values_and_no_season_values_is_flagged(self):
        doc = savant_doc(lambda i: {"selfcr": {"l10": {"v": 50.0, "n": 40}, "l25": {"v": 49.0, "n": 90}}})
        self.assertEqual(BW.savant(doc, "2026-27"), ["selfcr: no season values while l10 has 30 players, l25 has 30 players"])

    def test_season_values_or_season_only_stats_pass(self):
        both = savant_doc(lambda i: {"selfcr": {"season": {"v": 50.0, "n": 200}, "l10": {"v": 50.0, "n": 40}}})
        only = savant_doc(lambda i: {"defl": {"season": {"v": 3.0, "n": 900}}})
        self.assertEqual(BW.savant(both, "2026-27"), [])
        self.assertEqual(BW.savant(only, "2026-27"), [])

    def test_a_few_rows_are_not_a_pattern(self):
        doc = {"data": {"2026-27": {"players": [{"m": {"x": {"l10": {"v": 1.0, "n": 5}}}}] * (BW.MIN - 1)}}}
        self.assertEqual(BW.savant(doc, "2026-27"), [])

    def test_ext_season_file(self):
        doc = {"keys": ["wo3p", "op3p"], "players": {str(i): {"season": [[40.0, 20], None], "l10": [[41.0, 8], [35.0, 9]]}
                                                     for i in range(30)}}
        self.assertEqual(BW.ext(doc), ["op3p: no season values while l10 has 30 players"])

    def test_an_empty_shot_split_beside_full_ones(self):
        full = {"drib": {}, "touch": {}, "clock": {}}
        doc = {"players": {str(i): {"ss": dict(full)} for i in range(30)}}
        self.assertEqual(BW.panels(doc), ["shot splits: def is empty for every player while another split has 30"])
        doc["players"]["0"]["ss"]["def"] = {}
        self.assertEqual(BW.panels(doc), [])

    def test_the_cloud_refresh_runs_the_gate_and_reports_a_short_mirror(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        self.assertRegex(src, r"(?<![\w.])BW\.check\(")
        self.assertRegex(src, r'startswith\("mirror short"\)')
        self.assertRegex(src, r"alarm\(f\"blank season window: \{msg\}\"\)")


if __name__ == "__main__":
    unittest.main(verbosity=1)
