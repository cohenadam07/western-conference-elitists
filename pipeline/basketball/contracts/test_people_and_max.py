"""Who a salary belongs to (B446) and what the maximum was (B447).  python3 -m unittest test_people_and_max"""
import collections
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROWS = json.load(open(os.path.join(HERE, 'data', 'salaries_history.json')))['rows']
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
GRADES = json.load(open(os.path.join(HERE, 'data', 'gm_feed', 'contract_grades.json')))['contracts']


def pay(br, season):
    return [(r['team'], r['cap_hit'], r.get('nba_id')) for r in ROWS if (r['br_id'], r['season']) == (br, season)]


class People(unittest.TestCase):
    def test_hand_checked(self):
        self.assertEqual(pay('butleji01', '2015-16'), [('CHI', 16_407_500, 202710)])
        self.assertEqual(pay('wilkido01', '1993-94'), [('ATL', 3_500_000, 1122)])                  # filed as "dominque wilkins"
        self.assertEqual([x[2] for x in pay('smithjr01', '2015-16')], [2747])
        self.assertEqual([x[:2] for x in pay('matthwe02', '2009-10')], [('UTA', 457_588)])          # not Portland too
        self.assertEqual(pay('ginobma01', '2002-03'), [('SAS', 1_325_000, 1938)])                  # "emanuel ginobili"
        self.assertEqual(pay('artesro01', '2003-04'), [('IND', 5_473_684, 1897)])                  # Ron Artest, Metta World Peace

        self.assertEqual([x[0] for x in pay('williho01', '1996-97')], ['PHX'])                       # Hot Rod, not John Williams

    def test_one_id_is_one_player_and_one_player_has_one_id(self):
        a, b = collections.defaultdict(set), collections.defaultdict(set)
        for r in ROWS:
            if r.get('nba_id'):
                a[r['nba_id']].add(r['br_id'])
                b[r['br_id']].add(r['nba_id'])
        self.assertEqual({k: v for k, v in a.items() if len(v) > 1}, {})
        self.assertEqual({k: v for k, v in b.items() if len(v) > 1}, {})

    def test_rows_with_no_id_are_small(self):
        """A player paid 5% of the cap with no NBA id would be missing from every ranking (Jimmy Butler was)."""
        big = [(r['player'], r['season'], r['team']) for r in ROWS if not r.get('nba_id') and r['season'] >= '1996-97' and r['cap_hit']
               and not r.get('dead_money') and r['cap_hit'] >= 0.05 * TH[r['season']]['salary_cap']['value']]
        # John Williams, on Boston's 2000-01 books by one source: neither man of that name played after 1998-99 (not known who)
        self.assertEqual(big, [('john williams', '2000-01', 'BOS')])


class Maximum(unittest.TestCase):
    def test_the_salaries_themselves_say_so(self):
        """Players signed at the maximum are paid it to the dollar: two or more of them in each of these seasons."""
        n = collections.Counter((r['season'], r['cap_hit']) for r in ROWS)
        for s, v in (('2005-06', 12_000_000), ('2006-07', 12_455_000), ('2007-08', 13_041_250), ('2009-10', 13_520_500),
                     ('2012-13', 13_668_750), ('2014-15', 14_746_000), ('2015-16', 16_407_500), ('2016-17', 22_116_750)):
            self.assertEqual(TH[s]['max_salary']['value']['0-6'], v)
            self.assertGreaterEqual(n[(s, v)], 2, s)
        self.assertGreaterEqual(n[('2016-17', 26_540_100)], 2)
        self.assertEqual(TH['2017-18']['max_salary']['value'], {'0-6': 24_773_250, '7-9': 29_727_900, '10+': 34_682_550})

    def test_maximum_deals_are_known_as_such(self):
        """Left among the ordinary deals, they pull the going price of a point."""
        got = {(c['br_id'], c['signed'][:4]): c['max_deal'] for c in GRADES}
        for k in (('duranke01', '2016'), ('haywago01', '2014'), ('davisan02', '2015'), ('conlemi01', '2016'), ('boshch01', '2014')):
            self.assertTrue(got[k], k)


if __name__ == '__main__':
    unittest.main()
