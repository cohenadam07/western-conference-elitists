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


if __name__ == "__main__":
    unittest.main()
