"""test_deals.py: who signed a contract, what kind it is, when he is restricted, and shared ranks (B376 to B378, B380).

    python3 pipeline/basketball/contracts/test_deals.py

The rules (deals.py, cba_engine.py) need nothing; the tests that read a note or build a player's file need GM Savant's
working files (gm_path.py) and are skipped without them.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm_path  # noqa: E402

try:
    gm_path.out()
    HAVE_GM = True
except SystemExit:
    HAVE_GM = False
NEEDS_GM = "GM Savant's working files are not on this machine"
TODAY = '2026-12-22'


def deal(kind, signed, seasons, team='UTA', **more):
    first, last = (int(x[:4]) for x in seasons)
    return {'type': kind, 'date_signed': signed, 'team': team, 'years': None, 'seasons': [
        {'season': f'{y}-{str(y + 1)[2:]}'} for y in range(first, last + 1)], **more}


# --- B378
class SharedRanks(unittest.TestCase):
    def test_equal_salaries_share_the_best_rank(self):
        import deals
        self.assertEqual(deals.ranks([('a', 9), ('b', 7), ('c', 7), ('d', 7), ('e', 5)]), {'a': 1, 'b': 2, 'c': 2, 'd': 2, 'e': 5})

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_every_rank_on_the_tab_is_one_more_than_the_men_paid_more(self):
        import build_tab as T
        for i, v in T.TOT.items():
            self.assertEqual(T.LEAGUE[i], 1 + sum(x > v for x in T.TOT.values()), i)
        for i, (k, n, p) in T.AT_POS.items():
            same = [T.TOT[j] for j in T.TOT if (T.SAV.get(j) or {}).get('pos') == p]
            self.assertEqual((k, n), (1 + sum(x > T.TOT[i] for x in same), len(same)), i)
        self.assertLess(len(set(T.LEAGUE.values())), len(T.LEAGUE))          # there are ties to share


if __name__ == '__main__':
    unittest.main()
