"""NBA Coaching Savant: the season scouting lines name their own stat and its pool (Dec 18 2026: each line took
the key of the last stat the selection loop read, so its pool printed 0)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as CF  # noqa: E402
import modules as MD  # noqa: E402


class SeasonScouting(unittest.TestCase):
    def test_each_line_names_its_own_pool(self):
        g0 = CF.STATS[0]['group']
        pick = [s for s in CF.STATS if s['group'] == g0 and s.get('thr')][:2]
        values = {s['key']: (1.0, 10 ** 6) for s in pick}
        pct = {pick[0]['key']: 95, pick[1]['key']: 5}
        pools = {pick[0]['key']: 30, pick[1]['key']: 29}
        out = MD.scouting_season(values, pct, pools, '2026-27', 30)
        self.assertEqual(len(out), 2)
        for line in out:
            self.assertIn(line['key'], pools)
            self.assertIn(f"of {pools[line['key']]} coaches", line['text'])


if __name__ == '__main__':
    unittest.main()
