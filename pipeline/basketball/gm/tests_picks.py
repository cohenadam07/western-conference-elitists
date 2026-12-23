"""
tests_picks.py — whose pick was it, and under what terms (B474, B475): pick_owner.py, pick_terms.json and their use in the
at-the-time price of a traded pick, on the built state.

    python3 tests_picks.py      # after ledger.py and pick_owner.py
"""
import collections, json, os, unittest

import numpy as np

import lottery, pick_owner as PO, snapshots as SN

L = lambda f: json.load(open(os.path.join(SN.OUT, f)))
A, E, OWN = L('ledger_assets.json'), L('ledger_events.json'), L('pick_owner.json')


def key(year, became):
    return next(k for k, a in A.items() if a.get('kind') == 'pick' and a.get('year') == year and a.get('became') == became)


class Owners(unittest.TestCase):
    def test_known_picks(self):
        """Hand-checked: each pick's original team, from press coverage of the trade."""
        for year, became, team in ((2011, 'irvinky01', 'LAC'), (2006, 'aldrila01', 'NYK'), (2016, 'brownja02', 'BRK'), (2017, 'fultzma01', 'BRK'),
                                   (2017, 'tatumja01', 'SAC'), (1990, 'paytoga01', 'OKC'), (1987, 'pippesc01', 'NYK'), (2003, 'milicda01', 'MEM')):
            self.assertEqual(OWN[key(year, became)]['team'], team, became)

    def test_nearly_every_first_has_a_team(self):
        r1 = [v for k, v in OWN.items() if k.split(':')[2] == '1']
        self.assertGreater(len(r1), 350)
        self.assertGreater(sum(bool(v['team']) for v in r1) / len(r1), .97)

    def test_two_sources_agree(self):
        """Where the draft page names a team, our own trade record starts with the same one, apart from a few chains it missed."""
        c = collections.Counter(v['page'] == v['record'] for k, v in OWN.items() if k.split(':')[2] == '1' and v['page'])
        self.assertGreater(c[True] / sum(c.values()), .92, c)

    def test_the_table_agrees(self):
        """The final standings, which neither source used, put the team where the pick fell."""
        for rnd, least in (('1', .99), ('2', .97)):
            v = [v['fits'] for k, v in OWN.items() if k.split(':')[2] == rnd and v['team'] and v['fits'] is not None]
            self.assertGreater(sum(v) / len(v), least)

    def test_the_table_can_say_no(self):
        """The failure case: a team that finished nowhere near the slot is refused, and with no other source nobody is named."""
        T = PO.standings(lottery.results(), 2011)
        self.assertFalse(PO.fits(T['CHI'], len(T), 2011, 1, 1, 30))              # 62 wins, not the first pick
        self.assertEqual(PO.decide('CHI', True, None, {'CHI': False}), (None, 'one source, table differs'))
        self.assertEqual(PO.decide('LAC', True, 'CHI', {'LAC': True, 'CHI': False})[0], 'LAC')


class Terms(unittest.TestCase):
    def test_every_pick_went_inside_its_terms(self):
        """The slot a pick went at lies outside its protection that year. The three exceptions: Cleveland's 2005 (protection lifted in
        June 2004, the second entry) and two picks that went home before they were used (Memphis 2010, Toronto 2011)."""
        home = {key(2010, 'henryxa01'), key(2011, 'valanjo01')}
        for k, t in SN.TERMS.items():
            lo, hi = max(t, key=lambda x: x.get('from') or '')['years'][str(A[k]['year'])]
            self.assertEqual(lo <= A[k]['overall'] <= hi, k not in home, k)

    def test_terms_as_of_the_day(self):
        k = key(2005, 'mayse01')
        self.assertEqual(SN.terms_as_of(A[k], '1997-10-01')[0][2005], (14, 30))
        self.assertEqual(SN.terms_as_of(A[k], '2004-06-22')[0], {2005: (1, 30)})

    def test_carried_paths_keep_each_years_chances(self):
        """Second calculation: a year's slot chances from the carried paths match simulate()'s own, team by team."""
        P = SN.draft_paths((2013, 2014, 2015), '2012-07-11')
        for Y in (2013, 2015):
            d = lottery.simulate(SN.LR, SN.FITS, SN.M, Y, '2012-07-11', n=500, seed=9)
            for t in ('TOR', 'MIA', 'CHO'):
                self.assertAlmostEqual(np.mean([p[Y].index(t) + 1 for p in P]), float((d[t] * np.arange(61)).sum()), delta=1.8)

    def test_a_ladder_adds_up(self):
        """Unprotected for one year is the plain price; protection can only lower it; a second chance can only raise it."""
        day, t = '2012-07-11', 'TOR'
        plain = SN.pick_value(2013, 1, t, day)['expected_v10']
        one = SN.ladder_value(({2013: (1, 30)}, 0), t, day)['expected_v10']
        top3 = SN.ladder_value(({2013: (4, 30)}, 0), t, day)['expected_v10']
        more = SN.ladder_value(({2013: (4, 30), 2014: (1, 30)}, 0), t, day)
        self.assertLess(abs(one - plain) / plain, .06)
        self.assertLess(top3, one)
        self.assertGreater(more['expected_v10'], top3)
        self.assertEqual(more['p_convey'], 1)


class Prices(unittest.TestCase):
    def test_naming_the_team_prices_better(self):
        """Every traded first since 1981 priced on its trade day, against what its slot turned out to be worth: with the team and the
        terms the average miss is at least a fifth smaller than with the round's average slot."""
        old, new, seen = [], [], set()
        for e in E:
            k = e['asset']
            if not (k.startswith('pick:') and k.split(':')[2] == '1' and e['kind'] == 'trade' and (OWN.get(k) or {}).get('team')) or (k, e['date']) in seen:
                continue
            seen.add((k, e['date']))
            if not (A[k]['year'] >= 1981 and e['date'] < f"{A[k]['year']}-05-15") or len(seen) % 3:      # every third: enough, in a few seconds
                continue
            cm, _ = SN.cmodel(SN.origin(e['date']) or 1985)
            worth = sum(c[min(A[k]['overall'], 60) - 1] for c in cm['by_season_after_draft'])
            lad = SN.terms_as_of(A[k], e['date'])
            t = OWN[k]['team']
            p = SN.ladder_value(lad, t, e['date']) if lad else SN.pick_value(A[k]['year'], 1, t, e['date'])
            old.append(abs(SN.pick_value(A[k]['year'], 1, None, e['date'])['expected_v10'] - worth))
            new.append(abs(p['expected_v10'] - worth))
        self.assertGreater(len(new), 80)
        self.assertLess(np.mean(new), .8 * np.mean(old), (np.mean(old), np.mean(new)))


if __name__ == '__main__':
    unittest.main()
