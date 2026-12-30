"""B588: with Adam's Mac off, three of the four shot splits stop at its last upload and the fourth goes on.

Dec 29 2026: dribbles, touch time and shot clock covered games through Dec 25, closest defender through Dec 27. John
Ukomadu's first shots of the season came Dec 26, so he had closest defender alone, and the blank-window check (B45)
took it for a split lost on the way.

    python3 pipeline/basketball/tests_b588.py
"""
import json
import os
import sys
import tempfile
import types
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import blank_windows as BW  # noqa: E402
import defender_check as DC  # noqa: E402
import ext_engine as X  # noqa: E402
import split_days as SD  # noqa: E402

DAY, NOW, S = "2026-12-25", "2026-12-28", "2026-27"
UKOMADU, FURPHY = "1642578", "1641"
PUBLIC = os.path.join(HERE, "..", "..", "public")


def ss(old, defended):
    """A man with `old` shots in each of the three older splits and `defended` by defender distance (0 = no split)."""
    out = {p: {"x": [100.0, 50.0, old]} for p in SD.OLDER} if old else {}
    return dict(out, **({"def": {"y": [100.0, 50.0, defended]}} if defended else {}))


def league(**men):
    """30 men with 100 shots through the day and 104 by defender since, plus the ones named."""
    players = {str(i): {"ss": ss(100, 104)} for i in range(30)}
    return {"players": dict(players, **{k: {"ss": v} for k, v in men.items()})}


BOX = {str(i): 100 for i in range(30)}


class Gate(unittest.TestCase):
    def test_a_man_who_first_shot_after_the_last_upload_is_not_a_loss(self):
        doc = league(**{UKOMADU: ss(0, 10)})
        self.assertEqual(BW.panels(doc, BOX), [])
        self.assertEqual(len(BW.panels(doc)), 3)            # what turned every pull request red
        self.assertEqual(BW.panels(doc, dict(BOX, **{UKOMADU: BW.FEW - 1})), [])

    def test_one_who_had_shot_by_then_still_is(self):
        got = BW.panels(league(**{UKOMADU: ss(0, 10)}), dict(BOX, **{UKOMADU: BW.FEW}))
        self.assertEqual([m.split()[2] for m in got], list(SD.OLDER))
        self.assertIn(UKOMADU, got[0])

    def test_so_is_one_in_no_split_at_all_or_not_in_the_file(self):
        box = dict(BOX, **{UKOMADU: 40})
        for doc in (league(**{UKOMADU: {}}), league()):
            self.assertEqual(len(BW.panels(doc, box)), 4)

    def test_one_older_split_lost_beside_the_other_two(self):
        man = ss(10, 12)
        del man["touch"]
        self.assertEqual([m.split()[2] for m in BW.panels(league(**{"7000": man}), dict(BOX, **{"7000": 10}))], ["touch"])

    def test_closest_defender_lost_for_one_man_or_for_all(self):
        self.assertEqual([m.split()[2] for m in BW.panels(league(**{"7000": ss(10, 0)}), dict(BOX, **{"7000": 10}))], ["def"])
        self.assertEqual(BW.panels(league(**{FURPHY: ss(1, 0)}), dict(BOX, **{FURPHY: 1})), [])   # B211
        none = {"players": {str(i): {"ss": ss(100, 0)} for i in range(30)}}
        self.assertIn("def has no players", BW.panels(none, BOX)[0])

    def test_a_band_lost_for_everyone(self):
        doc = league()
        for p in doc["players"].values():
            p["ss"]["clock"]["x"][2] = 90
        self.assertEqual(BW.panels(doc, BOX), ["shot splits: clock has 2700 attempts where the box scores have 3000 by its last day"])

    def test_the_wrong_last_day(self):
        got = BW.panels(league(), {k: 99 for k in BOX})     # the box scores of a day too early
        self.assertEqual(len(got), 3)
        self.assertIn("that day is wrong", got[0])

    def test_the_older_splits_falling_far_behind_is_not_a_loss(self):
        doc = league()
        for p in doc["players"].values():
            p["ss"]["def"]["y"][2] = 200                    # weeks on: under 95% of closest defender
        self.assertEqual(BW.panels(doc, BOX), [])
        self.assertEqual(len(BW.panels(doc)), 3)


class Days(unittest.TestCase):
    def doc(self, day=DAY, now=NOW):
        return {"through": now, "tracking": {"through": day}, "data": {S: {"players": []}}}

    def test_only_while_behind_and_only_for_that_day(self):
        box = {"season": S, "through": DAY, "shots": BOX}
        self.assertIs(SD.box_for(self.doc(), S, box), BOX)
        self.assertIsNone(SD.box_for(self.doc(day=NOW), S, box))                 # the Mac caught up
        self.assertIsNone(SD.box_for(self.doc(day="2026-12-26"), S, box))        # a newer upload, an old file
        self.assertIsNone(SD.box_for(self.doc(), "2027-28", box))
        self.assertIsNone(SD.box_for(self.doc(), S, None))
        self.assertIsNone(SD.box_for({"through": NOW}, S, box))
        self.assertIsNone(SD.box_for(None, S, box))

    def test_by_hand(self):
        """Ukomadu's four games, from the Data Room: no shots Dec 14 and 16, 4 on Dec 26, 6 on Dec 27."""
        rows = [(1642578, "2026-12-14", 0), (1642578, "2026-12-16", 0), (1642578, "2026-12-26", 4), (1642578, "2026-12-27", 6)]
        self.assertEqual(SD.shots_through(S, DAY, rows)["shots"], {})
        self.assertEqual(SD.shots_through(S, "2026-12-26", rows)["shots"], {UKOMADU: 4})
        self.assertEqual(SD.shots_through(S, "2026-12-27T00:00:00"[:10], rows)["shots"], {UKOMADU: 10})

    def test_the_refresh_writes_the_file_its_gate_reads(self):
        import cloud_refresh as CR
        import ext_files as XFL
        out, said = tempfile.mkdtemp(), []
        rows = [dict(PLAYER_ID=i, GAME_DATE="2026-12-20", FGA=100) for i in range(30)] + [
            dict(PLAYER_ID=int(UKOMADU), GAME_DATE="2026-12-26", FGA=10)]
        tables = types.SimpleNamespace(player_games=lambda: pd.DataFrame(rows))
        XFL.write(XFL.panels_path(out, S), league(**{UKOMADU: ss(0, 10)}))
        CR.blank_gate(self.doc(), S, out, said.append)
        self.assertEqual(len(said), 3)                      # with no file the gate stays as strict as it was
        said.clear()
        CR.shots_through(self.doc(), S, tables, out, said.append)
        CR.blank_gate(self.doc(), S, out, said.append)
        self.assertEqual(said, [])
        rows[-1]["GAME_DATE"] = "2026-12-24"                # the same shots before the upload: a real loss
        CR.shots_through(self.doc(), S, tables, out, said.append)
        CR.blank_gate(self.doc(), S, out, said.append)
        self.assertEqual(len(said), 3)
        said.clear()
        CR.shots_through(self.doc(), S, None, out, said.append)     # a failure is an alarm, never a failed run
        self.assertEqual(len(said), 1)

    def test_the_file_is_published_with_the_panels(self):
        import cloud_publish as CP
        import ext_files as XFL
        site, run = tempfile.mkdtemp(), tempfile.mkdtemp()
        out = os.path.join(run, "out")
        os.makedirs(os.path.join(site, "public"))
        os.makedirs(os.path.join(site, "data"))
        XFL.write(XFL.season_path(out, S), {"season": S, "through": NOW, "players": {}})
        XFL.write(XFL.panels_path(out, S), league())
        XFL.write(SD.path(out), SD.shots_through(S, DAY, [(1, DAY, 5)]))
        with mock.patch.object(CP, "finals", lambda season, cache: []):       # no ESPN in a test
            CP.stage(site, run, S, None)
        self.assertEqual(json.load(open(SD.path(os.path.join(site, "public"))))["shots"], {"1": 5})

    def test_the_order_in_the_refresh(self):
        src = open(os.path.join(HERE, "cloud_refresh.py")).read()
        main = src[src.index("\ndef main("):]
        self.assertLess(main.index("shots_through(d, season, tables"), main.index("blank_gate(d, season"))
        self.assertLess(main.index('d["tracking"] = '), main.index("shots_through(d, season, tables"))


class NoDistance(unittest.TestCase):
    """"defn" = [shots with a defender distance, all shots] is a subtraction across two splits."""
    def test_dropped_for_everyone_when_the_days_differ(self):
        got = {1: ss(100, 104), 2: ss(100, 95)}             # man 2: 5 fewer, but of other games
        X.rebase_defender(got)
        self.assertFalse([p for p, v in got.items() if "defn" in v])
        same = {1: ss(100, 100), 2: ss(100, 95)}
        X.rebase_defender(same)
        self.assertEqual({p: v.get("defn") for p, v in same.items()}, {1: None, 2: [95, 100]})

    def test_the_defender_check_wants_the_same(self):
        doc = {"data": {S: {"players": []}}}
        apart = {"players": {"1": {"ss": ss(100, 104)}, "2": {"ss": ss(100, 95)}}}
        self.assertEqual(DC.check(doc, apart, S), [])
        apart["players"]["2"]["ss"]["defn"] = [95, 100]
        self.assertIn("coverage (defn)", DC.check(doc, apart, S)[0])

    def test_no_finished_season_reads_as_two_days(self):
        folder, live = os.path.join(PUBLIC, "savant-ext", "panels"), json.load(open(os.path.join(PUBLIC, "savant-ext", "live.json")))["season"]
        n = 0
        for f in sorted(os.listdir(folder)):
            splits = [p.get("ss") for p in json.load(open(os.path.join(folder, f)))["players"].values()]
            if f[:-5] != live and any(splits):
                n += 1
                self.assertFalse(SD.newer_defender(splits), f)
        self.assertGreaterEqual(n, 13)


if __name__ == "__main__":
    unittest.main(verbosity=1)
