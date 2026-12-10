"""test_gm_model.py — the cost grades' round-2 rules (Adam, Dec 1 2026), on data/gm_feed/contract_grades.json and market_model.json
as gm_model.py last wrote them. Run: python3 -m unittest test_gm_model -v"""
import json
import os
import unittest

import gm_model as G

HERE = os.path.dirname(os.path.abspath(__file__))
C = json.load(open(os.path.join(HERE, 'data', 'gm_feed', 'contract_grades.json')))['contracts']
MM = json.load(open(os.path.join(HERE, 'data', 'gm_feed', 'market_model.json')))
SPEC = json.load(open(G.SPEC))


def one(br, team, year):
    x = [g for g in C if g['br_id'] == br and g['team'] == team and g['signed'][:4] == year]
    assert len(x) == 1, (br, team, year, len(x))
    return x[0]


class Round2(unittest.TestCase):
    def test_no_pre_signing_pay(self):
        self.assertNotIn('what he was paid before', SPEC['inputs'])
        self.assertNotIn('what he was paid before', G.INPUTS)
        for n, f in G.INPUTS.items():         # no other input carries it either
            c = {k: 0.0 for k in ('p1', 'late', 'age', 'yos')}
            c.update(prev=0.30, prev_max=True, let_go=True, rfa=True, prev_rookie=False, prev_first=True, two_way=False, undrafted=False,
                     ten_day=False, claimed=False, pos='Wing', resign=True, in_season=False, kind='signing', length=3)
            a = f(c)
            c['prev'], c['prev_max'] = 0.01, False
            self.assertEqual(a, f(c), n)

    def test_waiver_as_signed_then_owed(self):
        g = one('denglu01', 'LAL', '2016')
        self.assertEqual([s['season'] for s in g['seasons']], ['2016-17', '2017-18', '2018-19', '2019-20'])
        self.assertEqual([bool(s.get('after_waiver')) for s in g['seasons']], [False, False, True, True])
        self.assertEqual(g['cost'], g['paid_while_he_played'] + g['owed_after_waiver'])

    def test_young_max_marked(self):
        self.assertTrue(one('cunnica01', 'DET', '2024')['young_max_extension'])
        self.assertFalse(one('poeltja01', 'TOR', '2025')['young_max_extension'])

    def test_gate_is_recorded(self):
        g = MM['gate']
        self.assertEqual(set(g['sets']), {'everything', 'signings', 'extensions'})
        self.assertEqual(g['passed'], not g['fails'])


if __name__ == '__main__':
    unittest.main()
