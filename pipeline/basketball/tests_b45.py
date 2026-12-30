"""B45: the public mirror's closest-defender bands came without FGA and FGM.

Self-creation (savant_engine, selfcr) reads FGA and lost its 2026-27 season window to a KeyError, and the
shot splits' closest-defender panel (ext_engine) skips a row without FGA and was empty for every player.

    python3 pipeline/basketball/tests_b45.py
"""
import glob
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
import split_days as SD  # noqa: E402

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
        self.assertEqual(int(out["FGM"][0]), 50)
        self.assertAlmostEqual(float(out["FGA_FREQUENCY"][0]), 0.192)

    def test_band_answer_carries_every_number_the_nba_does(self):
        out = MI._rename(mirror_frame(), MI.MAPS["band"])
        self.assertEqual(SH.mirror_short(out, nba_frame()), [])

    def test_short_lists_numbers_not_labels(self):
        out = MI._rename(mirror_frame(), MI.MAPS["band"]).drop(columns=["FGA", "FGM"])
        self.assertEqual(SH.mirror_short(out, nba_frame()), ["FGA", "FGM"])
        self.assertEqual(SH.mirror_short(MI._rename(mirror_frame(), MI.MAPS["band"]).drop(columns=["PLAYER_ID"]), nba_frame()), ["PLAYER_ID"])

    def test_missing_players_count_only_over_the_same_games(self):
        mac = pd.concat([nba_frame(), nba_frame().assign(PLAYER_ID=1630578, PLAYER_NAME="Alperen Sengun")], ignore_index=True)
        mir = MI._rename(mirror_frame(), MI.MAPS["band"])
        self.assertEqual(SH.mirror_missing(mir, mac), [1630578])
        self.assertEqual(SH.mirror_missing(mir.assign(GP=21), mac), [])     # the mirror has a game the Mac's copy lacks


class FakeMirror:
    updated = "2026-12-18"

    def __init__(self, frame):
        self.frame = frame

    def answer(self, name, params):
        return self.frame


class Shim(unittest.TestCase):
    def shim(self, mirror_df, mac=True, mac_df=None):
        d = tempfile.mkdtemp()
        key = E._key("LeagueDashPlayerPtShot", BAND, 0)
        if mac:
            with gzip.open(os.path.join(d, key + ".json.gz"), "wt") as fh:
                fh.write((nba_frame() if mac_df is None else mac_df).to_json(orient="records"))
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

    def test_with_no_mac_copy_the_mirror_answers(self):
        full = MI._rename(mirror_frame(), MI.MAPS["band"])
        got = self.shim(full, mac=False).frames("LeagueDashPlayerPtShot", BAND, [0])[0]
        self.assertEqual(SH.LOG, ["from the mirror LeagueDashPlayerPtShot"])
        self.assertEqual(int(got["FGA"][0]), 111)

    def test_a_mirror_missing_players_over_the_same_games_gives_way(self):
        mac = pd.concat([nba_frame(), nba_frame().assign(PLAYER_ID=1630578, PLAYER_NAME="Alperen Sengun")], ignore_index=True)
        got = self.shim(MI._rename(mirror_frame(), MI.MAPS["band"]), mac_df=mac).frames("LeagueDashPlayerPtShot", BAND, [0])[0]
        self.assertEqual(len(got), 2)
        self.assertIn("mirror missing LeagueDashPlayerPtShot: 1 of the Mac's players", SH.LOG)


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
        self.assertEqual(BW.panels(doc), ["shot splits: def has no players while another split has 30"])
        for i in range(30):
            doc["players"][str(i)]["ss"]["def"] = {}
        self.assertEqual(BW.panels(doc), [])
        del doc["players"]["0"]["ss"]["def"]                # one player short
        self.assertEqual(BW.panels(doc), ["shot splits: def has 29 players while another split has 30"])

    def test_a_man_whose_one_shot_has_no_touch_time(self):
        """B211: Johnny Furphy, 2026-27, one attempt with no touch time on it."""
        def doc(lost, n, band=50):
            ss = lambda k: {"drib": {"0 Dribbles": [100.0, 50.0, k]}, "touch": {"a": [50.0, 50.0, k * band // 100]},  # noqa: E731
                            "clock": {"b": [100.0, 50.0, k]}, "def": {"c": [100.0, 50.0, k]}}
            players = {str(i): {"ss": ss(200)} for i in range(30)}
            players["lost"] = {"ss": {k: v for k, v in ss(n).items() if k != lost}}
            return {"players": players}
        self.assertEqual(BW.panels(doc("touch", 1, 100)), [])
        self.assertEqual(BW.panels(doc("touch", BW.FEW - 1, 100)), [])
        self.assertEqual(BW.panels(doc("touch", BW.FEW, 100)), ["shot splits: touch has 30 players while another split has 31"])
        # a band lost for everyone: each man still has the split, half its shots are gone
        self.assertEqual(BW.panels(doc("clock", 1, 50)), ["shot splits: touch has 3000 attempts while another split has 6001"])

    def test_every_published_season_passes(self):
        files = sorted(glob.glob(os.path.join(HERE, "..", "..", "public", "savant-ext", "panels", "*.json")))
        self.assertGreater(len(files), 10)
        # the season in progress: while the Mac's upload is behind, its older splits are held to the box scores (B588)
        public = os.path.join(HERE, "..", "..", "public")
        rd = lambda p: json.load(open(p)) if os.path.exists(p) else None  # noqa: E731
        now, shots = rd(os.path.join(public, "savant-current.json")), rd(SD.path(public))
        for f in files:
            season = os.path.basename(f)[:-5]
            box = SD.box_for(now, season, shots) if season in now["seasons"] else None
            with open(f) as fh:
                self.assertEqual(BW.panels(json.load(fh), box), [], f)

    def test_a_partial_season_loss_and_empty_cells(self):
        part = savant_doc(lambda i: {"x": {"l10": {"v": 1.0, "n": 9}, **({"season": {"v": 1.0, "n": 99}} if i == 0 else {})}})
        self.assertEqual(BW.savant(part, "2026-27"), ["x: 1 players with season values while l10 has 30 players"])
        nulls = savant_doc(lambda i: {"x": {"l10": {"v": 1.0, "n": 9}, "season": {"v": None, "n": 0}}})
        self.assertEqual(BW.savant(nulls, "2026-27"), ["x: no season values while l10 has 30 players"])
        doc = {"keys": ["k"], "players": {str(i): {"season": [[None, 0]], "l10": [[41.0, 8]]} for i in range(30)}}
        self.assertEqual(BW.ext(doc), ["k: no season values while l10 has 30 players"])

    def test_exactly_min_players_is_a_pattern(self):
        doc = {"data": {"2026-27": {"players": [{"m": {"x": {"l10": {"v": 1.0, "n": 5}}}}] * BW.MIN}}}
        self.assertEqual(len(BW.savant(doc, "2026-27")), 1)

    def test_check_runs_all_three(self):
        sv = savant_doc(lambda i: {"selfcr": {"l10": {"v": 50.0, "n": 40}}})
        ex = {"keys": ["op3p"], "players": {str(i): {"l10": [[35.0, 9]]} for i in range(30)}}
        pn = {"players": {str(i): {"ss": {"drib": {}, "touch": {}, "clock": {}}} for i in range(30)}}
        got = BW.check(sv, ex, pn, "2026-27")
        self.assertEqual(len(got), 3)
        self.assertTrue(got[0].startswith("selfcr:") and got[1].startswith("op3p:") and got[2].startswith("shot splits: def"))

    def test_the_cloud_refresh_gate_reads_this_runs_files_and_alarms(self):
        import cloud_refresh as CR
        import ext_files as XFL
        out = tempfile.mkdtemp()
        os.makedirs(os.path.dirname(XFL.season_path(out, "2026-27")), exist_ok=True)
        os.makedirs(os.path.dirname(XFL.panels_path(out, "2026-27")), exist_ok=True)
        json.dump({"keys": ["op3p"], "players": {str(i): {"l10": [[35.0, 9]]} for i in range(30)}}, open(XFL.season_path(out, "2026-27"), "w"))
        json.dump({"players": {str(i): {"ss": {"drib": {}, "touch": {}, "clock": {}}} for i in range(30)}}, open(XFL.panels_path(out, "2026-27"), "w"))
        said = []
        CR.blank_gate(savant_doc(lambda i: {"selfcr": {"l10": {"v": 50.0, "n": 40}}}), "2026-27", out, said.append)
        self.assertEqual([m.split(":")[1].strip() for m in said], ["selfcr", "op3p", "shot splits"])
        said = []
        CR.blank_gate({"data": {}}, "2026-27", out, said.append)       # a check that breaks is an alarm, never a failed run
        self.assertEqual(len(said), 1)
        self.assertIn("the check failed", said[0])

    def test_the_cloud_refresh_reports_the_mirror(self):
        import cloud_refresh as CR
        said = []
        CR.report_short(["from the mirror X", "mirror short LeagueDashPlayerPtShot: FGA, FGM"], said.append)
        self.assertEqual(said, ["the public mirror answered with fewer columns than the Mac's copy, so the Mac's was used: "
                                "LeagueDashPlayerPtShot: FGA, FGM"])
        said = []
        CR.report_short(["mirror missing LeagueDashPtStats: 8 of the Mac's players"], said.append)
        self.assertEqual(said, [])                                      # the Mac's copy answered in full: a warning

    def test_the_cloud_refresh_calls_both(self):
        import ast
        tree = ast.parse(open(os.path.join(HERE, "cloud_refresh.py")).read())
        main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
        calls = {n.func.id for n in ast.walk(main) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertLessEqual({"blank_gate", "report_short"}, calls)
        gate = next(n for n in ast.walk(main) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "blank_gate")
        self.assertEqual(ast.literal_eval(gate.args[2]), "out")         # this run's files, not yesterday's
        guards = [ast.unparse(n.test) for n in ast.walk(main) if isinstance(n, ast.If) and any(c is gate for b in n.body for c in ast.walk(b))]
        self.assertTrue(any("rc == 0" in g for g in guards), guards)
        self.assertFalse([g for g in guards if "tracking" in g])        # every night, Mac upload or not

if __name__ == "__main__":
    unittest.main(verbosity=1)
