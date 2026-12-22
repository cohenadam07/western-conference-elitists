"""tests_swaps.py — what a right to swap picks is worth (swaps.py, Dec 22, 2026).

    python3 -W ignore tests_swaps.py          (needs the built out/)
"""
import json, os, unittest
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
import grade as G  # noqa: E402
import swaps  # noqa: E402

RIGHTS = {a: x for a, x in G.A.items() if x.get('kind') == 'swap' and G.EV.get(a)}
D = json.load(open(os.path.join(HERE, 'out', 'gm_decisions.json')))


def right(year, owes, holds, on=None):
    L = [a for a, x in RIGHTS.items() if x['year'] == year and x['round'] == 1 and x['teams'] == [owes, holds] and on in (None, G.EV[a][0][0])]
    assert len(L) == 1, (year, owes, holds, L)
    return L[0]


class Swaps(unittest.TestCase):
    def test_known_ones(self):
        """The slot taken and the slot given, as the drafts had them."""
        for year, owes, holds, took in ((2017, 'BRK', 'BOS', [1, 27]), (2017, 'SAC', 'PHI', [3, 5]), (2015, 'BRK', 'ATL', [15, 29]), (2023, 'LAC', 'HOU', [20, 30])):
            self.assertEqual(RIGHTS[right(year, owes, holds)].get('took'), took, (year, owes))
        for year, owes, holds in ((2023, 'LAL', 'NOP'), (2012, 'MIA', 'CLE'), (2025, 'HOU', 'OKC')):          # held, and not worth using
            a = right(year, owes, holds)
            self.assertIsNone(RIGHTS[a].get('took'), (year, owes))
            self.assertEqual(sum(v for _, v in G.held(a, 0)), 0)

    def test_as_it_turned_out_by_hand(self):
        """Boston, 2017: what a No. 1 usually brings less what a No. 27 does."""
        a = right(2017, 'BRK', 'BOS')
        day = G.DRAFT_DATE[2017]
        want = sum(v for _, v in G.slot_seasons(2017, 1, day)) - sum(v for _, v in G.slot_seasons(2017, 27, day))
        self.assertAlmostEqual(sum(v for _, v in swaps.turned_out(RIGHTS[a], G.slot_seasons, day)), want, places=3)
        self.assertGreater(want, 200)

    def test_terms_that_change_the_price(self):
        """Cleveland's 2015 pick could be taken only from 15th down; New York's 2011 not at No. 1; Houston's 2021 against the worse of two."""
        a = RIGHTS[right(2015, 'CLE', 'CHI')]
        whole = {k: v for k, v in a.items() if k != 'take'}
        self.assertLess(sum(swaps.seasons(a, '2014-01-06')[0].values()), 0.15 * sum(swaps.seasons(whole, '2014-01-06')[0].values()))
        self.assertEqual(RIGHTS[right(2011, 'NYK', 'HOU')]['take'], {'team': 'NYK', 'protected': 1})
        self.assertEqual(RIGHTS[right(2021, 'HOU', 'OKC')]['give'], ['worst', 'OKC', 'MIA'])

    def test_a_pick_is_on_one_side_only(self):
        """Philadelphia's 2028 first: Brooklyn's (top-8 protected), and what Boston got is the Clippers' (B445)."""
        hold = lambda a: G.EV[a][-1][2]['to']
        self.assertEqual((hold('pick:2028:1:PHI'), hold('pick:2028:1:LAC')), ('BRK', 'BOS'))
        self.assertNotIn('pick:2027:1:PHI', G.EV)

    def test_never_below_nothing(self):
        for a, x in RIGHTS.items():
            day = G.EV[a][0][0]
            if x.get('year') and G.season_of(day) <= x['year']:
                self.assertGreaterEqual(sum(swaps.seasons(x, day)[0].values()), -1e-9, a)

    def test_the_price_by_a_second_route(self):
        """A plain right on another team's own first, priced from the two teams' chances of each slot alone (drawn apart, no shared
        table): within a tenth of the price, or 6 points, over every open first-round right."""
        n = 0
        for a, x in RIGHTS.items():
            if not x.get('year') or x['year'] < G.CUR or x['round'] != 1 or x.get('take') or x.get('give') or x.get('unpriced') or G.EV[a][-1][2]['to'] == 'RETIRED':
                continue
            take, give = (np.array(G.SN.slot_dist(x['year'], G.TODAY)[t][1:31]) for t in x['teams'])
            cm, _ = G.SN.cmodel(G.SN.origin(G.TODAY))
            c = np.array(cm['by_season_after_draft']).sum(axis=0)[:30]
            apart = sum(p * q * max(0.0, c[i] - c[j]) for i, p in enumerate(take) for j, q in enumerate(give))
            v = sum(swaps.seasons(x, G.TODAY)[0].values())
            self.assertLess(abs(v - apart), max(6, 0.1 * max(v, apart)), (a, v, apart))
            n += 1
        self.assertGreater(n, 8)

    def test_priced_right_on_average(self):
        """Every pair of teams, 1992 to 2026: the price is not off the gain that followed by more than chance."""
        R = json.load(open(os.path.join(HERE, 'out', 'swaps_report.json')))
        for r in R['pairs']:
            self.assertTrue(r['gap_95'][0] <= 0 <= r['gap_95'][1], r)
            self.assertLess(r['rmse'], r['rmse_no_option'])

    def test_a_trade_still_adds_to_zero(self):
        by = {}
        for d in D:
            if d['type'] == 'trade' and d['turned_out'] is not None:
                by.setdefault(d['tx'], []).append(d)
        with_swap = {G.EV[a][0][2]['tx'] for a in RIGHTS}
        n = 0
        for tx in with_swap:
            L = by.get(tx, [])
            teams = {t for e in G.BYTX.get(tx, []) for t in (e['from'], e['to']) if t not in G.NON_TEAM}
            if {d['team'] for d in L} == teams:
                self.assertLess(abs(sum(d['turned_out'] for d in L)), 1.0, tx)
                n += 1
        self.assertGreater(n, 30)

    def test_every_correction_has_a_source(self):
        for r in swaps.RIGHTS:
            self.assertTrue(r.get('source'), r)


if __name__ == '__main__':
    unittest.main()
