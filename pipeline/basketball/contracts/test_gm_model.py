"""test_gm_model.py — the cost grades' round-2 and round-3 rules (Adam, Dec 1 and Dec 10 2026), on data/gm_feed/contract_grades.json and market_model.json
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
                     ten_day=False, claimed=False, pos='Wing', resign=True, in_season=False, kind='signing', length=3,
                     hon_n=2, hon_mvp=False, higher_max=True)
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

    def test_honours_file_whole(self):
        # round 3 (Adam, Dec 10 2026): the committed honours, one MVP, one DPOY and fifteen All-NBA players a season
        d = json.load(open(G.HONOURS))
        self.assertEqual(set(d['honours']), {'all_nba', 'dpoy', 'mvp'})
        for s, v in d['seasons'].items():
            n = [k for h in v.values() for k in h]
            self.assertEqual((n.count('mvp'), n.count('dpoy')), (1, 1), s)
            self.assertEqual(n.count('all_nba'), 15, s)

    def test_honours_known_on_the_day(self):
        end = lambda s: '2020-08-14' if s == '2019-20' else f'{int(s[:4]) + 1}-04-15'    # noqa: E731 - 2019-20 ran into August
        curry = 201939                    # All-NBA 2023-24 and 2024-25
        self.assertEqual(G.honours_known(curry, '2026-08-01', end)[0], '2025-26')
        self.assertTrue(G.honours_known(curry, '2026-08-01', end)[3])
        self.assertEqual(G.honours_known(curry, '2020-07-09', end)[0], '2018-19')      # before 2019-20's awards
        self.assertEqual(G.honours_known(curry, '2021-02-01', end)[0], '2019-20')      # in season: last season's

    def test_cba_max_tiers(self):
        T = G.CBA.T['2026-27']['max_salary']
        self.assertEqual(G.cba_max('2026-27', 4, False), T['value']['0-6'])
        self.assertEqual(G.cba_max('2026-27', 4, True), T['higher_tiers']['5th_year_30pct'])
        self.assertEqual(G.cba_max('2026-27', 8, True), T['higher_tiers']['designated_veteran_35pct'])
        self.assertEqual(G.cba_max('2026-27', 12, True), T['value']['10+'])
        self.assertEqual(G.cba_max('2010-11', 4, True), G.CBA.T['2010-11']['max_salary']['value']['0-6'])      # no higher tier before 2011
        self.assertEqual(SPEC.get('market_cap'), 'the CBA maximum at signing')
        self.assertIn('honours known that day', SPEC['inputs'])

    def test_spread_grows_at_the_top(self):
        self.assertEqual(SPEC.get('spread'), 'by projection')
        self.assertGreater(float(G.spread(300.0)), float(G.spread(50.0)))
        self.assertGreater(float(G.spread(50.0)), float(G.spread(5.0)))

    def test_gate_is_recorded(self):
        g = MM['gate']
        self.assertEqual(set(g['sets']), {'everything', 'signings', 'extensions'})
        self.assertEqual(g['passed'], not g['fails'])


if __name__ == '__main__':
    unittest.main()
