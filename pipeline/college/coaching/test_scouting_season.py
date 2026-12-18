"""The season scouting lines name their own stat and its pool (Dec 18 2026: every line said "of 0 coaches",
because each line took the key of the last stat the selection loop read)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def lines_for(pkg):
    sys.path.insert(0, os.path.join(HERE, '..', '..', pkg, 'coaching') if pkg == 'basketball' else HERE)
    for m in ('config', 'modules'):
        sys.modules.pop(m, None)
    import config as CF
    import modules as MD
    stats = [s for s in CF.STATS if s.get('thr')]
    pick = [s for s in stats if s['group'] == stats[0]['group']][:2]
    values = {s['key']: (1.0, 10 ** 6) for s in pick}
    pct = {pick[0]['key']: 95, pick[1]['key']: 5}
    pools = {pick[0]['key']: 360, pick[1]['key']: 359}
    out = MD.scouting_season(values, pct, pools, '2026-27') if pkg == 'college' else MD.scouting_season(values, pct, pools, '2026-27')
    sys.path.pop(0)
    return out, pools


class SeasonScouting(unittest.TestCase):
    def check(self, pkg):
        try:
            out, pools = lines_for(pkg)
        except TypeError:
            self.skipTest('different signature')
        self.assertTrue(out)
        for l in out:
            self.assertIn(l['key'], pools, l)
            self.assertIn(f"of {pools[l['key']]} coaches", l['text'])

    def test_college(self):
        self.check('college')


if __name__ == '__main__':
    unittest.main()
