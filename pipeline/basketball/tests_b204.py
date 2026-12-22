"""B204: a possession that ran over a substitution counted twice for a pair or a five that stayed on.

Found Dec 21 2026: every two-man unit of 2026-27 ran at a pace near 107 where the league's was 98. Castle and
Wembanyama read 1,331 possessions and a 111.9 offensive rating on the Lineups tab, and 1,221 and 122.0 in
With/Without, from the same points. lineup_units adds up its stints' `poss_any`, which credits a possession to
every stint it touched, so a pair on the floor before and after a teammate's (or an opponent's) substitution
in the middle of a possession was counted once for each. espn_tables.unit_repeats takes the repeats back.

The second count here is `pcred`, which parse_game keeps man by man at the possession's end and never adds up
over stints: a unit of one must come to exactly that.

    python3 pipeline/basketball/tests_b204.py
"""
import glob
import gzip
import json
import os
import sys
import types
import unittest
from itertools import combinations

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "coaching")]

import espn_shim as S  # noqa: E402
import espn_tables as T  # noqa: E402

FIX = os.path.join(HERE, "coaching", "fixtures")
GAMES = sorted(glob.glob(os.path.join(FIX, "espn-4019*.json.gz")))      # the 2026-27 fixtures


def units(pg, team, n):
    """{unit: [offense, defense]} possessions: the stints added up, less the repeats."""
    opp = next(t for t in pg["stints"][0].t if t != team)

    def combos(s):
        return combinations(sorted(s.on[team]), n)
    out = {}
    for s in pg["stints"]:
        for c in combos(s):
            u = out.setdefault(c, [0, 0])
            u[0] += s.t[team]["poss_any"]
            u[1] += s.t[opp]["poss_any"]
    raw = {c: tuple(v) for c, v in out.items()}
    for c, (own, opps) in T.unit_repeats(pg, team, combos).items():
        out[c][0] -= own
        out[c][1] -= opps
    return out, raw


class Repeats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.games = [(g, T.parse_game(g)) for g in (json.load(gzip.open(p)) for p in GAMES)]

    def test_fixtures(self):
        self.assertGreaterEqual(len(self.games), 8)

    def test_a_unit_of_one_is_the_mans_own_count(self):
        """The same possessions, counted man by man (pcred) and by stints less the repeats."""
        off = n = raw_off = 0
        for g, pg in self.games:
            for team in (g["home"], g["away"]):
                got, raw = units(pg, team, 1)
                for (a,), (o, d) in got.items():
                    po, pd = pg["pcred"].get(a, (0, 0))
                    off += abs(o - po) + abs(d - pd)
                    raw_off += abs(raw[(a,)][0] - po) + abs(raw[(a,)][1] - pd)
                    n += po + pd
        self.assertEqual(off, 0, f"{off} of {n} possessions apart")
        self.assertGreater(raw_off / n, 0.02)       # the bug: the stints added up run over

    def test_no_unit_beats_its_least_used_man(self):
        for g, pg in self.games:
            for team in (g["home"], g["away"]):
                for size in (2, 5):
                    for c, (o, d) in units(pg, team, size)[0].items():
                        self.assertGreaterEqual(o, 0)
                        self.assertGreaterEqual(d, 0)
                        self.assertLessEqual(o, min(pg["pcred"].get(a, (0, 0))[0] for a in c))
                        self.assertLessEqual(d, min(pg["pcred"].get(a, (0, 0))[1] for a in c))

    def test_the_lineups_table(self):
        """The table the Lineups tab is built from: a team's pairs run within 6% of its games' own pace (they ran
        5% to 11% over it), as the NBA's own lineup tables do (about 3%)."""
        ids = {str(p["eid"]): int(p["eid"]) for g, _ in self.games for p in g["players"]}
        for g, pg in self.games:
            tables = types.SimpleNamespace(parsed=[dict(pg, g=g)], idmap=ids)
            shim = types.SimpleNamespace(t=tables, memo={})
            for team in (g["home"], g["away"]):
                us = S.Shim.lineup_units(shim, team, 2).values()
                sec = sum(u["sec"] for u in us)
                pace = sum(u["team"]["poss_any"] + u["opp"]["poss_any"] for u in us) * 1440 / sec
                game_sec = sum(s.seconds for s in pg["stints"])
                own = sum(t["poss"] for s in pg["stints"] for t in s.t.values()) * 1440 / game_sec
                self.assertLess(pace / own, 1.06, (g["gid"], team))
                self.assertGreaterEqual(pace / own, 1.0, (g["gid"], team))


if __name__ == "__main__":
    unittest.main()
