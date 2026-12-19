"""B140: the NBA's tracking gives some shots no closest-defender distance, and two things divided by all shots.

Self-creation (savant_engine, selfcr) added the NBA's FGA_FREQUENCY on the 0-2 and 2-4 ft bands, which is
a share of ALL his FGA, so every shot without a band counted as not tight. The shot splits' closest-defender
panel (ext_engine) showed the same frequencies, which summed to 91 for Shai Gilgeous-Alexander. Both now
divide by the shots that have a defender distance. The fixture is SGA's 2026-27 through Dec 16: 590 FGA,
of which 537 are in a band (31 very tight, 252 tight, 186 open, 68 wide open).

    python3 pipeline/basketball/tests_b140.py
"""
import ast
import os
import sys
import unittest

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import defender_check as D  # noqa: E402
import ext_engine as X  # noqa: E402
import savant_config as C  # noqa: E402
import savant_engine as E  # noqa: E402

FP = C.FIELD_MAP["ptshot"]
ALL = 590
SGA = {"very_tight": 31, "tight": 252, "open": 186, "wide": 68}


def band(rows):
    """A LeagueDashPlayerPtShot answer: {player id: FGA}, FGA_FREQUENCY over ALL his FGA as the NBA gives it."""
    df = pd.DataFrame([{"PLAYER_ID": pid, "FGA": fga, "FGA_FREQUENCY": fga / tot} for pid, (fga, tot) in rows.items()])
    return df.set_index("PLAYER_ID") if len(df) else pd.DataFrame(columns=["FGA", "FGA_FREQUENCY"])


def sga_bands(extra=None):
    out = {k: {1628983: (v, ALL)} for k, v in SGA.items()}
    for k, rows in (extra or {}).items():
        out[k].update(rows)
    return out


class SelfCreation(unittest.TestCase):
    def values(self, b, rest=True):
        r = [band(b["open"]), band(b["wide"])] if rest else None
        return {pid: (v, n) for pid, v, n in E.selfcr_values(band(b["very_tight"]), band(b["tight"]), r, FP)}

    def test_divides_by_the_shots_with_a_defender_distance(self):
        got = self.values(sga_bands())[1628983]
        self.assertEqual(got, (round(100 * 283 / 537, 1), 283))
        self.assertEqual(got[0], 52.7)

    def test_the_old_sum_of_frequencies_is_not_it(self):
        # what main published: 100 x (31 + 252) / 590
        self.assertNotEqual(self.values(sga_bands())[1628983][0], 48.0)

    def test_with_every_shot_banded_nothing_moves(self):
        b = {k: {7: (v, 537)} for k, v in SGA.items()}           # all 537 shots have a band
        self.assertEqual(self.values(b)[7][0], round(100 * (31 / 537 + 252 / 537), 1))

    def test_a_player_in_one_tight_band_only(self):
        b = {"very_tight": {}, "tight": {5: (10, 50)}, "open": {5: (30, 50)}, "wide": {}}
        self.assertEqual(self.values(b)[5], (25.0, 10))          # 10 of the 40 banded, not 10 of 50

    def test_no_tight_attempt_is_no_value(self):
        b = {"very_tight": {}, "tight": {}, "open": {9: (30, 30)}, "wide": {}}
        self.assertEqual(self.values(b), {})

    def test_open_and_wide_missing_falls_back_to_the_nbas_share(self):
        self.assertEqual(self.values(sga_bands(), rest=False)[1628983], (48.0, 283))

    def test_the_settle_count_is_still_the_tight_attempts(self):
        self.assertEqual(self.values(sga_bands())[1628983][1], 283)

    def test_the_field_map_names_all_four_bands(self):
        self.assertEqual({k: FP[k] for k in ("range_very_tight", "range_tight", "range_open", "range_wide")},
                         {"range_very_tight": "0-2 Feet - Very Tight", "range_tight": "2-4 Feet - Tight",
                          "range_open": "4-6 Feet - Open", "range_wide": "6+ Feet - Wide Open"})

    def test_it_rounds(self):
        b = {"very_tight": {4: (1, 9)}, "tight": {4: (1, 9)}, "open": {4: (1, 9)}, "wide": {}}
        self.assertEqual(self.values(b)[4], (66.7, 2))           # 2 of 3, not 66.6

    def test_tight_only_with_an_unbanded_shot(self):
        # no row in the open or wide answers at all: those bands are 0 for him, not a reason to fall back
        b = {"very_tight": {6: (5, 6)}, "tight": {}, "open": {}, "wide": {}}
        self.assertEqual(self.values(b)[6], (100.0, 5))

    def test_the_engine_uses_it_with_all_four_bands(self):
        tree = ast.parse(open(os.path.join(HERE, "savant_engine.py")).read())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "build_one_season")
        calls = [n for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)]
        self.assertTrue(any(c.func.id == "selfcr_values" for c in calls), "build_one_season no longer calls selfcr_values")
        keys = {a.value for c in calls if c.func.id == "load_ptshot" for a in c.args if isinstance(a, ast.Constant)}
        self.assertTrue({"range_very_tight", "range_tight", "range_open", "range_wide"} <= keys, keys)
        for c in calls:                                   # every band in this window, not the season's
            if c.func.id == "load_ptshot" and any(isinstance(a, ast.Constant) and str(a.value).startswith("range_") for a in c.args):
                self.assertTrue(isinstance(c.args[0], ast.Name) and c.args[0].id == "ln", ast.dump(c)[:160])
        sums = [n for n in ast.walk(fn) if isinstance(n, ast.BinOp) and "fga_freq" in ast.dump(n)]
        self.assertEqual(sums, [], "a selfcr built from FGA_FREQUENCY is back in build_one_season")


class DefenderPanel(unittest.TestCase):
    def panel(self, bands, drib=None):
        v = {"def": {k: [None, 50.0, n] for k, n in bands.items()}}
        if drib is not None:
            v["drib"] = {"0 Dribbles": [100.0, 50.0, drib]}
        out = {1: v}
        X.rebase_defender(out)
        return out[1]

    def test_shares_are_of_the_banded_shots_and_sum_to_100(self):
        p = self.panel(SGA, drib=ALL)
        self.assertEqual([x[0] for x in p["def"].values()], [5.8, 46.9, 34.6, 12.7])
        self.assertAlmostEqual(sum(x[0] for x in p["def"].values()), 100, delta=0.2)

    def test_it_says_how_many_have_none(self):
        self.assertEqual(self.panel(SGA, drib=ALL)["defn"], [537, 590])

    def test_a_gap_of_one_shot_still_says_so(self):
        self.assertEqual(self.panel(SGA, drib=538)["defn"], [537, 538])

    def test_the_panel_builder_rebases_after_reading_the_bands(self):
        tree = ast.parse(open(os.path.join(HERE, "ext_engine.py")).read())
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_panels_nba")
        call = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "rebase_defender"]
        reads = [n.lineno for n in ast.walk(fn) if isinstance(n, ast.Constant) and n.value == "def"]
        self.assertEqual(len(call), 1)
        self.assertTrue(reads and call[0] > max(reads), (call, reads))

    def test_no_gap_no_note(self):
        self.assertNotIn("defn", self.panel(SGA, drib=537))

    def test_no_dribble_split_no_note(self):
        p = self.panel(SGA)
        self.assertNotIn("defn", p)
        self.assertAlmostEqual(sum(x[0] for x in p["def"].values()), 100, delta=0.2)

    def test_efg_and_attempts_are_untouched(self):
        p = self.panel(SGA, drib=ALL)
        self.assertEqual([x[1:] for x in p["def"].values()], [[50.0, n] for n in SGA.values()])


class Gate(unittest.TestCase):
    """defender_check, the refresh's alarm: the split and Self-creation agree, on the files a run writes."""
    NAMES = ("0-2 Feet - Very Tight", "2-4 Feet - Tight", "4-6 Feet - Open", "6+ Feet - Wide Open")

    def files(self, shares=None, selfcr=52.7, n=283, defn="fixed"):
        d = {k: [None, 50.0, SGA[s]] for k, s in zip(self.NAMES, SGA)}
        ss = {"def": d, "drib": {"0 Dribbles": [100.0, 50.0, ALL]}}
        X.rebase_defender({1: ss})
        if shares is not None:                       # the NBA's own frequencies, as published before B140
            for k, v in zip(self.NAMES, shares):
                d[k][0] = v
            ss.pop("defn", None)
        if defn != "fixed":
            ss["defn"] = defn
        sav = {"data": {"2026-27": {"players": [
            {"id": 1628983, "name": "Shai Gilgeous-Alexander", "m": {"selfcr": {"season": {"v": selfcr, "n": n}}}}]}}}
        return sav, {"players": {"1628983": {"ss": ss}}}

    def test_the_fixed_files_pass(self):
        self.assertEqual(D.check(*self.files(), "2026-27"), [])

    def test_the_files_published_before_b140_alarm_three_times(self):
        out = D.check(*self.files(shares=[5.3, 42.7, 31.5, 11.5], selfcr=48.0), "2026-27")
        self.assertEqual(len(out), 3, out)
        self.assertIn("do not sum to 100: 1 player (Shai Gilgeous-Alexander 91.0)", out[0])
        self.assertIn("None where the bands hold 537 of 590", out[1])
        self.assertIn("Self-creation disagrees", out[2])
        self.assertIn("48.0 where the panel's 283 of 537 is 52.7", out[2])

    def test_the_fallback_night_alarms(self):
        out = D.check(*self.files(selfcr=48.0), "2026-27")
        self.assertEqual(len(out), 1, out)
        self.assertIn("Self-creation disagrees", out[0])

    def test_only_float_noise_is_not_an_alarm(self):
        self.assertEqual(D.check(*self.files(selfcr=52.70000001), "2026-27"), [])
        self.assertEqual(len(D.check(*self.files(selfcr=52.8), "2026-27")), 1)

    def test_a_small_drift_alarms(self):
        self.assertIn("Self-creation disagrees", D.check(*self.files(selfcr=53.0), "2026-27")[0])

    def test_shares_half_a_point_short_alarm(self):
        out = D.check(*self.files(shares=[5.8, 46.9, 34.6, 12.2]), "2026-27")
        self.assertTrue(any("do not sum to 100" in m for m in out), out)

    def test_coverage_that_says_nothing_is_missing_alarms(self):
        out = D.check(*self.files(defn=[537, 537]), "2026-27")
        self.assertEqual(len(out), 1, out)

    def test_missing_coverage_alarms(self):
        sav, pan = self.files()
        pan["players"]["1628983"]["ss"].pop("defn")
        self.assertIn("defn", D.check(sav, pan, "2026-27")[0])

    def test_no_self_creation_where_the_panel_has_tight_shots_alarms(self):
        sav, pan = self.files()
        sav["data"]["2026-27"]["players"][0]["m"] = {}
        out = D.check(sav, pan, "2026-27")
        self.assertEqual(len(out), 1, out)
        self.assertIn("has none", out[0])

    def test_a_band_he_has_no_row_in_counts_zero(self):
        sav, pan = self.files(selfcr=round(100 * 283 / 469, 1))
        d = pan["players"]["1628983"]["ss"]["def"]
        d.pop("6+ Feet - Wide Open")
        X.rebase_defender({1: pan["players"]["1628983"]["ss"]})
        self.assertEqual(D.check(sav, pan, "2026-27"), [])
        sav["data"]["2026-27"]["players"][0]["m"]["selfcr"]["season"]["v"] = 52.7
        self.assertEqual(len(D.check(sav, pan, "2026-27")), 1)

    def test_a_wrong_tight_count_alarms(self):
        out = D.check(*self.files(n=290), "2026-27")
        self.assertEqual(len(out), 1, out)
        self.assertIn("290 tight attempts where the panel has 283", out[0])

    def test_coverage_that_does_not_match_its_bands_alarms(self):
        out = D.check(*self.files(defn=[590, 590]), "2026-27")
        self.assertEqual(len(out), 1, out)
        self.assertIn("defn", out[0])

    def test_the_refresh_alarms_on_the_files_it_wrote(self):
        import tempfile
        import json as J
        import cloud_refresh as CR
        import ext_files as XFL
        sav, pan = self.files(shares=[5.3, 42.7, 31.5, 11.5], selfcr=48.0)
        with tempfile.TemporaryDirectory() as out:
            got = []
            CR.defender_gate(sav, "2026-27", out, got.append)
            self.assertEqual(len(got), 1)
            self.assertIn("wrote no shot-splits panels", got[0])
            p = XFL.panels_path(out, "2026-27")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            J.dump(pan, open(p, "w"))
            got = []
            CR.defender_gate(sav, "2026-27", out, got.append)
            self.assertEqual(len(got), 3, got)          # shares, coverage, Self-creation

    def test_the_refresh_runs_it_after_the_blank_window_gate(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        self.assertIn('blank_gate(d, season, "out", alarm)\n        defender_gate(d, season, "out", alarm)', src)
        self.assertIn("import defender_check as DC", src)


if __name__ == "__main__":
    unittest.main()
