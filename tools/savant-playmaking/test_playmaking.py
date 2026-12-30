"""
tools/savant-playmaking/test_playmaking.py: "Shots he sets up" on NBA Savant (pipeline/basketball/playmaking.py).
Run by check.mjs (npm run check:savant-playmaking).

1. Hand-worked: six shots and three passers small enough to add up on paper: worth of a look, good looks, gain over the
   shooter's usual shot, the teammates and kinds.
2. Openness: every label the NBA's ranges can give, a quarter that doesn't match ESPN, a day not read, a day thrown out.
3. The failure path: each check fails when what it guards is broken, and a failed season writes no file, raises the
   alarm, and says why; an openness file that can't be read costs the openness line and nothing else.
4. The real models score real rows: a lob to a dunker is worth more than the same lob to a guard who never dunks.
5. The openness day file (openness_days.bundle) from raw NBA rows."""
import json
import math
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline", "basketball"))
import playmaking as PM  # noqa: E402


def scored(rows):
    """[(shooter, passer, value, chance, made, kind, label)] -> the table PM.score returns."""
    d = pd.DataFrame(rows, columns=["pid", "who", "value", "ps", "made", "kind", "lab"])
    d["p0"], d["spot"], d["pts"] = d.ps, d.ps, d.value * d.ps
    d["period"], d["date"], d["gid"], d["seq"], d["x"], d["y"] = 1, "2026-12-23", [str(i % 7) for i in range(len(d))], range(len(d)), 0.0, 0.0
    d["op"] = d.lab.map({0: 0, 1: 0, 8: 0, 2: 1, 3: 1, 9: 1, 7: .5}).astype(float)
    return d


SIX = [(1, 10, 2, .9, 1, "lob", 3), (1, 10, 2, .5, 1, "rim", 1), (2, 10, 3, .4, 1, "set3", 7), (2, 11, 3, .3, 1, "set3", -1), (1, 0, 2, .4, 0, "mid", -1), (2, 0, 3, .3, 0, "off3", -1)]


class HandWorked(unittest.TestCase):
    def test_six_shots(self):
        doc, pages = PM.summarize(scored(SIX))
        # worth 1.8, 1.0, 1.2, 0.9, 0.8 and 0.9: 6.6 over six shots is 1.10 a shot
        self.assertAlmostEqual(doc["lg"]["shot"], 1.1)
        r = doc["rows"][10]
        self.assertEqual(r["n"], 3)
        self.assertAlmostEqual(r["look"], (1.8 + 1.0 + 1.2) / 3)
        self.assertAlmostEqual(r["good"], 2 / 3)                         # 1.8 and 1.2 are over 1.10, 1.0 is not
        one, two = (3.6 + 30 * 1.1) / 33, (3.0 + 30 * 1.1) / 33          # each shooter's usual shot, leaning on 30 average ones
        self.assertAlmostEqual(r["gain"], (1.8 - one + 1.0 - one + 1.2 - two) / 3)
        self.assertAlmostEqual(r["open"], (1 + 0 + .5) / 3)              # open, not open, either
        self.assertEqual((r["on"], r["os"]), (3, 2))
        self.assertIsNone(doc["rows"][11]["open"])                       # his one assist was on a day not read
        self.assertEqual([m[:2] for m in pages[10]["mates"]], [[1, 2], [2, 1]])
        self.assertEqual({k: v[0] for k, v in pages[10]["kinds"].items()}, {"set3": 1, "rim": 1, "lob": 1})
        self.assertEqual(r["pct"], {})                                   # three assists are never ranked

    def test_setups(self):
        rows = [(1, 10, 2, .9, 1, "lob", l) for l in (0, 8, 7, 3)] + [(2, 10, 3, .4, 1, "set3", l) for l in (9, 2, 3, -1, 7)] + [(2, 10, 2, .5, 1, "rim", 1)] * 2
        pg = PM.summarize(scored(rows))[1][10]
        got = [(pg["mates"][m][0], PM.KINDS[k], n, round(v, 6), yes, no) for m, k, n, v, yes, no in pg["pairs"]]
        # five threes: three surely open, one either way, one not tracked. Four lobs: one open, two guarded, one either way.
        self.assertEqual(got, [(2, "set3", 5, 1.2, 3, 0), (1, "lob", 4, 1.8, 1, 2)])       # two shots at the rim are too few to list

    def test_pool(self):
        rows = []
        for w in range(100, 122):                                        # 22 passers with 100 assists, one more good look each
            rows += [(1, w, 2, .8 if i < 20 + w - 100 else .3, 1, "rim", -1) for i in range(100)]
        rows += [(1, 200, 2, .8, 1, "rim", -1)] * 99                     # 99 assists, all good: a grade, no rank
        doc, _ = PM.summarize(scored(rows))
        self.assertEqual(doc["pool"], dict(min=100, n=22, ranked=True))
        self.assertEqual((doc["rows"][121]["rank"], doc["rows"][100]["rank"]), (1, 22))
        self.assertEqual(doc["rows"][121]["pct"]["good"], 98)            # 21.5 of 22
        self.assertNotIn("rank", doc["rows"][200])
        got = {}
        n = PM.put("2026-27", [{"id": 121}, {"id": 200}, {"id": 5}], doc, lambda p, k, w, v, s, nd: got.setdefault(p["id"], {}).update({k: (round(v, nd), s)}))
        self.assertEqual((n, list(got)), (1, [121]))
        self.assertEqual(got[121]["pmgood"], (41.0, 100))
        self.assertNotIn("pmopen", got[121])                             # not tracked is left out, never zero


class Openness(unittest.TestCase):
    def label(self, bands, made=2, value=2):
        s = scored([(1, 10, value, .5, 1, "rim", -1)] * made)
        days = {"2026-12-23": {"1": {"1": [[b, 0] if value == 2 else [0, b] for b in bands]}}}
        lab, odds, bad = PM.open_labels(s, dict(days=days))
        return list(lab), [None if math.isnan(o) else o for o in odds], bad

    def test_labels(self):
        self.assertEqual(self.label([0, 0, 0, 2]), ([3, 3], [1, 1], 0))      # both with nobody within 6 feet
        self.assertEqual(self.label([1, 1, 0, 0]), ([8, 8], [0, 0], 0))      # both under 4 feet, which is which unknown
        self.assertEqual(self.label([0, 0, 1, 1]), ([9, 9], [1, 1], 0))
        self.assertEqual(self.label([0, 1, 1, 0]), ([7, 7], [.5, .5], 0))    # one open, one not: half each
        self.assertEqual(self.label([0, 0, 0, 1], value=3, made=1), ([3], [1], 0))
        self.assertEqual(self.label([0, 0, 0, 1]), ([-1, -1], [None, None], 2))   # the NBA has one make, ESPN two: not forced

    def test_day_not_read(self):
        s = scored(SIX)
        self.assertEqual(list(PM.open_labels(s, dict(days={}))[0]), [-1] * 6)
        self.assertEqual(list(PM.open_labels(s, None)[0]), [-1] * 6)

    def test_a_game_the_cameras_missed_is_left_out_whole(self):
        s = scored([(1, 10, 2, .5, 1, "rim", -1)] * 6 + [(1, 10, 2, .5, 1, "rim", 3)] * 14)
        s["gid"] = ["dark"] * 5 + ["fine"] + ["dark"] * 4 + ["fine"] * 10       # 5 of 9 unmatched, and 1 of 11
        self.assertEqual(list(PM.untracked_games(s, dict(days={"2026-12-23": {}}))), ["dark"])
        self.assertEqual(PM.untracked_games(s, dict(days={})), {})

    def test_makes_espn_never_saw(self):
        s = scored([(1, 10, 2, .5, 1, "rim", -1)] * 2)
        day = {"1": {"1": [[1, 0], [0, 0], [0, 1], [2, 0]]}, "2": {"9": [[0, 0], [0, 0], [0, 0], [1, 0]]}}
        self.assertEqual(PM.extra_makes(s, dict(days={"2026-12-23": day})), 3)  # one two too many, a three, another man's


class Gate(unittest.TestCase):
    def setUp(self):
        self.s = scored(SIX)
        self.doc, self.pages = PM.summarize(self.s)

    def test_clean(self):
        self.assertEqual(PM.check(self.s, self.doc, self.pages, {10: 3, 11: 1}), [])

    def test_each_break_is_caught(self):
        self.doc["rows"][10]["good"] += .01
        self.assertIn("second count disagrees on passer 10", PM.check(self.s, self.doc, self.pages)[0])
        self.doc, self.pages = PM.summarize(self.s)
        self.pages[10]["mates"].pop()
        self.assertIn("don't add up", PM.check(self.s, self.doc, self.pages)[0])
        self.doc, self.pages = PM.summarize(self.s)
        self.assertIn("off the box scores by 2 of 6", PM.check(self.s, self.doc, self.pages, {10: 5, 11: 1})[0])
        big = pd.concat([self.s] * 1000, ignore_index=True)
        big["p0"] = np.where(big.made == 1, .9, .1)                      # the average-shooter model wins: the shooter half is broken
        d, p = PM.summarize(big)
        self.assertTrue(any("knowing the shooter no longer helps" in x for x in PM.check(big, d, p)))

    def live(self, tmp, scorer, tracking=None, box=None):
        said, told = [], []
        L = PM.Live(lambda: pd.DataFrame(dict(ASSIST_ID=[10])), lambda: box, lambda: {1: "A One", 2: "B Two"}, tracking, said.append, told.append, out=tmp)
        keep, PM.score = PM.score, scorer
        try:
            return L("2026-27"), said, told
        finally:
            PM.score = keep

    def test_a_failed_season_writes_nothing_and_says_why(self):
        with tempfile.TemporaryDirectory() as tmp:
            doc, said, _ = self.live(tmp, lambda df, od: self.s, box={10: 9, 11: 9})
            self.assertIsNone(doc)
            self.assertFalse(os.path.exists(os.path.join(tmp, "ext-playmaking")))
            self.assertIn("nothing new published", said[0])
            self.assertEqual(set(PM.WHY["2026-27"]), set(PM.KEYS))
            doc, said, _ = self.live(tmp, lambda df, od: self.s, box={10: 3, 11: 1})      # the next good night clears it
            self.assertEqual((said, list(PM.WHY["2026-27"])), ([], ["pmopen"]))      # openness alone, which nobody has read
            idx = json.load(open(os.path.join(tmp, "ext-playmaking", "index.json")))
            self.assertEqual((idx["players"]["10"][0], idx["open"]), (3, None))
            self.assertEqual(json.load(open(os.path.join(tmp, "ext-playmaking", "p", "10.json")))["mates"][0][:3], [1, "A One", 2])

    def test_a_broken_openness_file_costs_only_the_openness(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "openness"))
            open(os.path.join(tmp, "openness", "2026-27.json.gz"), "w").write("not a gzip")
            doc, said, told = self.live(tmp, lambda df, od: self.s, tracking=tmp)
            self.assertIsNotNone(doc)
            self.assertEqual(said, [])
            self.assertIn("could not be read", told[0])


class NightlyPath(unittest.TestCase):
    """One made-up game through the real code: ESPN's parsed plays, the shim's shot chart, the refresh's own call."""

    def test_espn_plays_to_the_leaderboard(self):
        import types
        import espn_shim as SH
        import ext_engine as XE
        import espn_tables as T
        shots = [dict(eid=f"e{1 + i % 2}", team="CHI", made=i % 3 != 2, assisted=("e9" if i % 3 == 0 else "e8" if i % 3 == 1 else None), three=i % 2 == 1,
                      action="Jump Shot" if i % 2 else "Driving Layup Shot", x=25.0, y=T.ESPN_Y_OFFSET + (25.5 if i % 2 else 1.0), dist=25 if i % 2 else 1,
                      clock=300.0, period=1 + i % 4, seq=i) for i in range(330)]
        g = dict(gid="g1", date="2026-12-23", home="CHI", away="MIA")
        t = types.SimpleNamespace(parsed=[dict(g=g, shots=shots)], idmap=dict(e1=203507, e2=1627741, e9=99, e8=98), names={99: "Nine Passer"},
                                  team_ids=dict(CHI=1), unmapped=set(), player_games=lambda: pd.DataFrame())
        with tempfile.TemporaryDirectory() as tmp:
            shim = SH.Shim("2026-27", t, tmp, tracking_dir=tmp, mac_through="2026-12-20")
            said, box = [], {99: 110, 98: 110}
            src = PM.Live(shim.shot_rows, lambda: box, lambda: t.names, tmp, said.append, said.append, out=tmp)
            men = [dict(id=99, m={}), dict(id=98, m={}), dict(id=5, m={})]
            keep = (XE.LANE, XE.PLAYMAKING_SOURCE, XE.apply_all, XE.live_shots, PM.MIN_POOL)
            XE.LANE, XE.PLAYMAKING_SOURCE, XE.apply_all, XE.live_shots, PM.MIN_POOL = "cloud", src, lambda *a, **k: {}, lambda s: None, 2
            br, sys.modules["br_ext"] = sys.modules.get("br_ext"), types.SimpleNamespace(rows=lambda *a, **k: {1: {}})
            try:
                XE.apply_live("2026-27", men, log=lambda *_: None)
                self.assertEqual(said, [])
                self.assertEqual(set(men[0]["m"]), {"pmgood", "pmlook", "pmgain"})
                self.assertEqual(men[0]["m"]["pmgood"]["season"]["n"], 110)
                self.assertEqual(men[2]["m"], {})
                self.assertTrue(os.path.exists(os.path.join(tmp, "ext-playmaking", "p", "98.json")))
                box[98] = 90                                              # the box score has 20 fewer: nothing goes out
                men[0]["m"].clear()
                XE.apply_live("2026-27", men, log=lambda *_: None)
                self.assertIn("off the box scores by 20 of 200", said[0])
                self.assertEqual(men[0]["m"], {})
            finally:
                XE.LANE, XE.PLAYMAKING_SOURCE, XE.apply_all, XE.live_shots, PM.MIN_POOL = keep
                sys.modules.pop("br_ext") if br is None else sys.modules.update(br_ext=br)


class DayFile(unittest.TestCase):
    def test_raw_rows_to_the_cloud_and_back(self):
        import openness_days as OD
        with tempfile.TemporaryDirectory() as tmp:
            day = {}
            OD.put(day, 1, 3, [(1, 2, 0, 4, 1), (5, 0, 0, 0, 0)])        # 2 twos made on 4, no three on 1, nobody within 6 feet
            OD.put(day, 1, 0, [(1, 0, 1, 0, 1)])                         # and a three made with a man on him
            OD.save(os.path.join(tmp, "raw"), "2026-27", "2026-12-23", day)
            self.assertEqual(OD.bundle(os.path.join(tmp, "raw"), "2026-27", tmp), 1)
            od = PM.read_open(os.path.join(tmp, "openness", "2026-27.json.gz"))
            self.assertEqual((od["through"], list(od["days"]["2026-12-23"]["1"])), ("2026-12-23", ["1"]))
            s = scored([(1, 10, 2, .5, 1, "rim", -1), (1, 10, 2, .5, 1, "rim", -1), (1, 10, 3, .4, 1, "set3", -1), (1, 0, 2, .5, 0, "rim", -1)])
            self.assertEqual(list(PM.open_labels(s, od)[0]), [3, 3, 0, -1])

    def test_a_short_backfill_day_is_left_out(self):
        import openness_days as OD
        with tempfile.TemporaryDirectory() as tmp:
            f = os.path.join(tmp, "o.jsonl")
            with open(f, "w") as g:
                for d, n in (("1223", 16), ("0102", 15)):
                    for i in range(n):
                        g.write(json.dumps(dict(d=d, q=i // 4 + 1, b=i % 4, r=[[1, 1, 2, 0, 0]])) + "\n")
            self.assertEqual(OD.add(os.path.join(tmp, "raw"), "2026-27", f), 1)
            self.assertEqual(os.listdir(os.path.join(tmp, "raw", "2026-27")), ["2026-12-23.json"])


class RealModel(unittest.TestCase):
    def test_same_lob_different_finisher(self):
        def shot(pid, act, dist, x, y, three=False):
            return dict(PLAYER_ID=pid, GAME_DATE="20261223", ACTION_TYPE=act, SHOT_TYPE="3PT Field Goal" if three else "2PT Field Goal",
                        SHOT_ZONE_BASIC="Above the Break 3" if three else "Restricted Area", SHOT_DISTANCE=dist, LOC_X=x, LOC_Y=y, PERIOD=1,
                        MINUTES_REMAINING=5, SECONDS_REMAINING=0, SHOT_MADE_FLAG=1, GAME_ID="1", GAME_EVENT_ID=1, ASSIST_ID=10)
        giannis, trae, hield, gobert = 203507, 1629027, 1627741, 203497
        s = PM.score(pd.DataFrame([shot(giannis, "Alley Oop Layup shot", 1, 0, 10), shot(trae, "Alley Oop Layup shot", 1, 0, 10),
                                   shot(hield, "Jump Shot", 25, 0, 250, True), shot(gobert, "Jump Shot", 25, 0, 250, True)]))
        self.assertEqual(list(s.kind), ["lob", "lob", "set3", "set3"])
        self.assertGreater(s.pts[0], s.pts[1])
        self.assertGreater(s.pts[2], s.pts[3] + .15)


if __name__ == "__main__":
    unittest.main()
