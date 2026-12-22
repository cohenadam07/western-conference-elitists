"""B213: a source's empty column published as 0.0 with percentiles (fouls drawn and offensive fouls drawn before 2005-06).

    python3 pipeline/basketball/tests_b213.py
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ext_config as XC  # noqa: E402
import ext_engine as XE  # noqa: E402
import ext_files as XFL  # noqa: E402
import savant_engine as E  # noqa: E402


def _no_table(*a, **k):
    raise LookupError("no network in a test")


E.call = E.call_frames = _no_table

GAP = [f"{y}-{str(y + 1)[2:]}" for y in range(2000, 2005)]



def build(season, row):
    """One player through the Basketball Reference pass and the clean-up after it."""
    p = [{"id": 1, "m": {}}]
    with mock.patch.object(XE, "_poss_map", lambda ln, s: {1: 5000.0}), mock.patch.object(XE, "_box_map", lambda ln, s: None), \
         mock.patch.object(XE, "nba_pass", lambda *a, **k: None):
        XE.apply_all(season, p, br_rows={1: row}, log=lambda *_: None)
    return p[0]["m"]


class Blank(unittest.TestCase):
    def test_a_blank_is_not_zero(self):
        row = dict(drawn_offensive=None, drawn_shooting="100", and1s="20", games="80", games_started="80")
        for s in ("1996-97", "2000-01", "2004-05"):
            self.assertNotIn("offd75", build(s, row), s)

    def test_a_blank_in_a_covered_season_is_missing_and_a_zero_is_a_zero(self):
        self.assertNotIn("offd75", build("2010-11", dict(drawn_offensive="", games="80")))
        self.assertEqual(build("2010-11", dict(drawn_offensive="0", games="80"))["offd75"]["season"]["v"], 0.0)

    def test_1999_00_is_kept(self):
        self.assertEqual(build("1999-00", dict(drawn_offensive="50", games="80"))["offd75"]["season"]["v"], 0.75)

    def test_the_seed_is_what_the_config_says(self):
        """Every finished season: Basketball Reference lists offensive fouls drawn exactly where the stat is tracked."""
        d = os.path.join(HERE, "seed", "ext-br")
        for f in sorted(os.listdir(d)):
            rows = json.load(open(os.path.join(d, f))).values()
            total = sum(float(r.get("drawn_offensive") or 0) for r in rows)
            self.assertEqual(total > 500, XC.tracked("offd75", f[:-5]), (f, total))


class Seasons(unittest.TestCase):
    def test_first_seasons(self):
        self.assertEqual((XC.BY_KEY["pfd75"]["first"], XC.BY_KEY["offd75"]["first"]), ("2005-06", "1999-00"))
        self.assertTrue(XC.tracked("offd75", "1999-00") and XC.tracked("offd75", "2005-06") and XC.tracked("nosuch", "1990-91"))
        self.assertFalse(any(XC.tracked("offd75", s) for s in GAP + ["1998-99"]))
        self.assertFalse(XC.tracked("pfd75", "2004-05"))

    def test_the_file_says_why(self):
        doc = XFL.season_doc("2002-03", {1: {"sfd75": {"season": dict(v=2.0, n=900)}}}, ["season"])
        why = XFL.withheld(doc)
        self.assertIn("Not tracked", why["offd75"])
        self.assertNotIn("pfd75", why)                      # before its first season: nothing to explain

    def test_a_rebuild_does_not_bring_the_zeros_back(self):
        old = XFL.season_doc("2002-03", {1: {"offd75": {"season": dict(v=0.0, n=900)}}}, ["season"])
        new = XFL.season_doc("2002-03", {1: {"sfd75": {"season": dict(v=2.0, n=900)}}}, ["season"])
        self.assertNotIn("offd75", XFL.keep_published(new, old))

    def test_the_page_agrees(self):
        page = open(os.path.join(HERE, "..", "..", "public", "basketball-savant.html")).read()
        for k, first in (("pfd75", "2005-06"), ("offd75", "1999-00")):
            i = page.index(f'"key": "{k}"')
            self.assertIn(f'"first": "{first}"', page[i:i + 900], k)


class Gate(unittest.TestCase):
    def doc(self, v):
        return XFL.season_doc("2010-11", {i: {"offd75": {"season": dict(v=v(i), n=900)}} for i in range(200)}, ["season"])

    def test_an_empty_column_is_caught(self):
        import blank_windows as BW
        self.assertIn("offd75: 200 of 200", BW.dead(None, self.doc(lambda i: 0.0), "2010-11")[0])
        self.assertEqual(BW.dead(None, self.doc(lambda i: 0.0 if i % 2 else 0.3), "2010-11"), [])

    def test_the_refresh_gate_runs_it(self):
        import blank_windows as BW
        sv = dict(data={"2010-11": dict(players=[])})
        self.assertIn("empty column", BW.check(sv, self.doc(lambda i: 0.0), None, "2010-11")[0])

    def test_a_history_build_stops(self):
        import build_ext as BE
        ps = [dict(id=i, name=f"P{i}", m=dict(pts=dict(season=dict(v=1, n=5000)))) for i in range(200)]
        rows = {str(i): dict(drawn_offensive="0", drawn_shooting="100", games="80") for i in range(200)}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(BE, "_load_json", lambda p: rows if "ext-br" in p else None), \
             mock.patch.object(XE, "nba_pass", lambda *a, **k: None), mock.patch.object(XE, "_poss_map", XE._poss_map):
            with self.assertRaisesRegex(RuntimeError, "offd75"):
                BE.build_season("2010-11", ps, None, d, log=lambda *_: None)
            self.assertFalse(os.path.exists(XFL.season_path(d, "2010-11")))


class Patch(unittest.TestCase):
    def test_only_the_untracked_go(self):
        import patch_b213_b217 as P
        cell = lambda v: {"season": dict(v=v, n=900)}  # noqa: E731
        doc = XFL.season_doc("2002-03", {1: dict(offd75=cell(0.0), pfd75=cell(0.0), sfd75=cell(2.0)), 2: dict(offd75=cell(0.0))}, ["season"])
        self.assertEqual(P.blank_untracked(doc), dict(offd75=2, pfd75=1))
        self.assertEqual(list(doc["players"]), ["1"])
        row = doc["players"]["1"]["season"]
        self.assertEqual([c for c in row if c], [[2.0, 900]])
        self.assertEqual(P.blank_untracked(doc), {})
        real = XFL.season_doc("1999-00", {1: dict(offd75=cell(1.2))}, ["season"])
        self.assertEqual(P.blank_untracked(real), {})


if __name__ == "__main__":
    unittest.main()
