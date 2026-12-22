"""B401, B404, B405 (Dec 2026): NBA tracking tables that can't be used as they stand, and what is left out because of them.
The league totals below are the real ones, from the season tables the Mac pulled on Oct 26-27 2026.

    python3 pipeline/basketball/tests_b401.py
"""
import os
import sys
import unittest
from unittest import mock

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import ext_config as XC  # noqa: E402
import ext_engine as XE  # noqa: E402
import ext_fetch as F  # noqa: E402
import ext_files as XFL  # noqa: E402
import savant_engine as E  # noqa: E402
import threat as TH  # noqa: E402


def _no_table(*a, **k):
    raise LookupError("no network in a test")


E.call = E.call_frames = _no_table


def nba_pass(season, live=False, drv=None, **tables):
    """One made-up player (id 1, 5,000 possessions) through the NBA tables' pass, with only the tables given."""
    p = [{"id": 1, "m": {}}]
    if drv is not None:
        p[0]["m"]["drv"] = {"season": {"v": drv, "n": 5000}}
    get = lambda m, ln, s: pd.DataFrame([dict(tables[m], PLAYER_ID=1)]).set_index("PLAYER_ID") if m in tables else pd.DataFrame()  # noqa: E731
    log = []
    with mock.patch.object(F, "track", get), mock.patch.object(XE, "_poss_map", lambda ln, s: {1: 5000.0}), \
         mock.patch.object(XE, "_box_map", lambda ln, s: pd.DataFrame([dict(pts=2000)], index=[1])), \
         mock.patch.object(XE, "_windows", lambda live_: [("season", None)]):
        XE.nba_pass(season, p, live, log=log.append)
    return {k: v["season"]["v"] for k, v in p[0]["m"].items() if "season" in v}, log


def finished(season, **vals):
    """A made-up season file with these values, as a history build that made none of them keeps it."""
    old = XFL.season_doc(season, {1: {k: {"season": dict(v=v, n=900)} for k, v in vals.items()}}, ["season"])
    new = XFL.season_doc(season, {1: {"pts": {}}}, ["season"])
    XFL.keep_published(new, old, roster=[1])
    row = ((new["players"].get("1") or {}).get("season")) or [None] * len(XFL.KEYS)
    return {k for k, c in zip(XFL.KEYS, row) if c}, XFL.withheld(new)


class TimeOfPossession(unittest.TestCase):
    # season: (TIME_OF_POSS over MIN) x 480 = minutes of a 48-minute game in which one of the ten men held the ball
    HELD = {"2013-14": 41.55, "2014-15": 41.71, "2015-16": 41.6, "2016-17": 41.34, "2017-18": 41.45, "2018-19": 41.67,
            "2019-20": 41.68, "2020-21": 41.28, "2021-22": 41.44, "2022-23": 41.87, "2023-24": 41.1, "2024-25": 69.65, "2025-26": 47.94}

    def table(self, held, touches=1000):
        return dict(TOUCHES=touches, FRONT_CT_TOUCHES=500, TIME_OF_POSS=2400 * held / 480, MIN=2400, AVG_SEC_PER_TOUCH=3.0,
                    AVG_DRIB_PER_TOUCH=2.0, PTS_PER_TOUCH=0.3, ELBOW_TOUCHES=1, POST_TOUCHES=1, PAINT_TOUCHES=1)

    def test_only_the_two_broken_seasons_fail(self):
        for s, held in self.HELD.items():
            m, log = nba_pass(s, Possessions=self.table(held, 5000))       # 5,000 touches: the older check has nothing to say
            self.assertEqual("top75" in m and "spt" in m, s < "2024-25", (s, log))
            self.assertIn("tch75", m)

    def test_a_finished_season_loses_its_published_numbers_and_says_why(self):
        kept, why = finished("2025-26", top75=4.55, spt=4.52, dpt=2.5)
        self.assertEqual(kept, {"dpt"})
        for k in ("top75", "spt"):
            self.assertIn("47.9 of every 48 minutes", why[k])
            self.assertIn("47.9 of every 48 minutes", XC.BY_KEY[k]["source"])
        self.assertIn("broken", XFL.withheld(XFL.season_doc("2024-25", {1: {"dpt": {"season": dict(v=1, n=1)}}}, ["season"]))["top75"])

    def test_matchup_difficulty_leaves_out_what_the_card_does(self):
        self.assertEqual({(k, s) for k, ss in TH.LEFT_OUT.items() for s in ss}, {x for x in XC.LEFT_OUT if x[0] in TH.EXT_INPUTS})


class PassingWithoutFreeThrowAssists(unittest.TestCase):
    # free-throw assists for each assist, league-wide
    SHARE = {"2013-14": 0.118, "2017-18": 0.0468, "2018-19": 0.0462, "2023-24": 0.0843, "2024-25": 0.0025, "2025-26": 0.0825}
    COUNT_THEM = {"ftast75", "astpass", "astpts75", "ptsc75"}

    def table(self, share):
        return dict(PASSES_MADE=3000, AST=1000, FT_AST=1000 * share, SECONDARY_AST=100, POTENTIAL_AST=1800, AST_PTS_CREATED=2500, AST_TO_PASS_PCT_ADJ=0.4)

    def test_the_four_that_count_them_go_and_the_rest_stay(self):
        for s, share in self.SHARE.items():
            m, _ = nba_pass(s, Passing=self.table(share))
            self.assertEqual(self.COUNT_THEM & set(m), set() if s == "2024-25" else self.COUNT_THEM, s)
            self.assertLessEqual({"pass75", "secast75", "astconv"}, set(m), s)

    def test_a_finished_season_loses_its_published_numbers_and_says_why(self):
        kept, why = finished("2024-25", ftast75=0.1, astpass=9.0, astpts75=12.0, ptsc75=30.0, pass75=60.0)
        self.assertEqual(kept, {"pass75"})
        for k in ("astpass", "astpts75", "ptsc75"):
            self.assertIn("missing free-throw assists", why[k])
        self.assertEqual(finished("2025-26", astpass=9.0)[0], {"astpass"})


class Deflections(unittest.TestCase):
    def test_not_read_before_the_first_full_season(self):
        """The engine's own lines, run on a made-up hustle table: 2015-16 is not tracked, 2016-17 is."""
        import savant_config as C
        src = open(os.path.join(HERE, "savant_engine.py")).read()
        i = src.index("    # defl: deflections / 75")
        block = "\n".join(x[4:] for x in src[i:src.index("    # grav: ", i)].splitlines())
        for s, want in (("2015-16", False), ("2016-17", True)):
            ns = dict(C=C, season=s, universe={1: {"m": {}}}, unavailable=set(), adv_season=pd.DataFrame([dict(poss=5000)], index=[1]),
                      track_poss=E.track_poss, load_hustle=lambda season: pd.DataFrame([dict(DEFLECTIONS=200)], index=[1]))
            exec(block, ns)
            self.assertEqual("defl" in ns["universe"][1]["m"], want, s)
            self.assertEqual("defl" in ns["unavailable"], not want, s)


class Drives(unittest.TestCase):
    """Gilgeous-Alexander's real rows: 1,752 drives in the 2025-26 table against 20.0 a 75 over 4,796 possessions on the card
    (1,279, 18.8 a game); 1,748 against 24.1 over 5,447 in 2023-24 (1,750)."""
    CARD = {"2023-24": (24.1, 5447, 1748), "2024-25": (21.3, 5514, 1983), "2025-26": (20.0, 4796, 1752)}

    def build(self, season, publish):
        import json
        import tempfile
        import build_ext as BE
        v, n, table = self.CARD[season]
        rows = [{"id": 1, "name": "x", "pos": "Guard", "m": {"drv": {"season": {"v": v, "n": n}}, "pts": {"season": {"v": 30.0, "n": n}}}}]
        t = dict(DRIVES=table, DRIVE_PTS=1000, DRIVE_FGM=400, DRIVE_FGA=800, DRIVE_FTA=300, DRIVE_PASSES=700, DRIVE_AST=170, DRIVE_TOV=80, PLAYER_ID=1)
        get = lambda m, ln, s: pd.DataFrame([t]).set_index("PLAYER_ID") if m == "Drives" else pd.DataFrame()  # noqa: E731
        import blank_windows as BW
        with tempfile.TemporaryDirectory() as d, mock.patch.object(F, "track", get), mock.patch.object(XE, "_poss_map", XE._poss_map), \
             mock.patch.object(BE, "_load_json", lambda p: publish if p.endswith(f"/s/{season}.json") and "savant-ext" in p else None), \
             mock.patch.object(BW, "dead", lambda *a: []):
            BE.build_season(season, rows, None, d, log=lambda *_: None)
            doc = json.load(open(XFL.season_path(d, season)))
        row = ((doc["players"].get("1") or {}).get("season")) or [None] * len(XFL.KEYS)
        return {k: c[0] for k, c in zip(XFL.KEYS, row) if c and k in XC.DRIVE_ENDS}, doc["withheld"]

    def test_the_count_that_matches_the_card_is_used(self):
        got, _ = self.build("2023-24", None)
        self.assertEqual(set(got), set(XC.DRIVE_ENDS))
        self.assertEqual(got["drvpass"], round(100 * 700 / 1748, 1))

    def test_a_recounted_season_is_left_out_with_the_reason_even_where_it_was_published(self):
        for s, more in (("2024-25", "36% more"), ("2025-26", "38% more")):
            old = XFL.season_doc(s, {1: {k: {"season": dict(v=1.0, n=900)} for k in XC.DRIVE_ENDS}}, ["season"])
            got, why = self.build(s, old)
            self.assertEqual(got, {}, s)
            self.assertIn(more, why["drvpass"])
            self.assertRegex(why["drvpts"], "broken" if s == "2024-25" else more)   # 2024-25's own fault comes first

    def test_a_new_recount_keeps_what_was_published_from_the_old_one(self):
        with mock.patch.object(XC, "LEFT_OUT", {}):
            got, why = self.build("2025-26", None)
            self.assertEqual(got, {})
            self.assertIn("37% more", why["drvfg"])                 # 1,752 / 1,279
            old = XFL.season_doc("2025-26", {1: {"drvpass": {"season": dict(v=33.0, n=1279)}}}, ["season"])
            self.assertEqual(self.build("2025-26", old)[0], {"drvpass": 33.0})


if __name__ == "__main__":
    unittest.main()
