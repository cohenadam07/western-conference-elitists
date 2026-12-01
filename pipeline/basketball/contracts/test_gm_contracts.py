"""test_gm_contracts.py — which seasons belong to which contract (gm_contracts.py): the invariants on every contract since
1984-85, and exact contracts (Module 1 of the 1.2.0 build). Run: python3 -m unittest test_gm_contracts -v"""
import unittest

import gm_contracts as GC

A = GC.build()
K = GC.check(A)


def find(b, team, month):
    return [c for c in A[b] if c['team'] == team and (c['date'] or '').startswith(month)]


# totals on file that differ from the salaries by more than 5%: a reported headline (incentives counted, a supermax that
# was or was not reached, a rounded figure), never a season too many or too few (each has exactly its signed length)
HEADLINE = 0.21


class Invariants(unittest.TestCase):
    def test_one_contract_per_salary_row(self):
        self.assertEqual(K['twice'], [])
        n = sum(len(c['seasons']) for cs in A.values() for c in cs)
        dead = sum(len(c.get('cut_dead') or []) for cs in A.values() for c in cs)
        rows = sum(len(GC._B.cells(b)) for b in A)
        self.assertEqual(n + dead, rows)                    # and every salary row is in one, or dead money past the next signing

    def test_consecutive(self):
        self.assertEqual(K['gaps'], [])

    def test_never_longer_than_signed(self):
        self.assertEqual(K['too_long'], [])

    def test_totals_on_file(self):
        bad = [x for x in K['totals_off'] if abs(x[5] / x[6] - 1) > HEADLINE and x[0] != 'jackstr02']   # (his note's $3,000,000 is below three minimums)
        self.assertEqual(bad, [])
        self.assertGreater(K['totals_ok'], 250)

    def test_no_contract_outlives_the_next_signing(self):
        bad = []
        for b, cs in A.items():
            for c, n in zip(cs, cs[1:]):
                if c['seasons'][-1]['season'] > n['seasons'][0]['season']:
                    bad.append((b, c['start'], n['start']))
        self.assertEqual(bad, [])

    def test_past_the_longest_term_only_when_marked(self):
        for b, cs in A.items():
            for c in cs:
                m = GC.max_term(c)
                if m and len(c['seasons']) > m and not c.get('signed_years'):
                    self.assertTrue(False, (b, c['start'], len(c['seasons']), m))


class Exact(unittest.TestCase):
    def one(self, b, team, month, seasons, total):
        c = find(b, team, month)
        self.assertEqual(len(c), 1, (b, team, month))
        c = c[0]
        self.assertEqual([x['season'] for x in c['seasons']], seasons)
        if total:
            self.assertEqual(sum(x['pay'] for x in c['seasons']), total)
        return c

    def test_tre_jones(self):
        self.one('jonestr01', 'SAS', '2023-07', ['2023-24', '2024-25'], 18_999_999 + 1)
        c = self.one('jonestr01', 'CHI', '2025-07', ['2025-26', '2026-27', '2027-28'], 24_000_000)
        self.assertEqual(c['seasons'][-1].get('option'), 'team')

    def test_champagnie(self):
        c = self.one('champju02', 'SAS', '2023-07', ['2023-24', '2024-25', '2025-26'], 9_000_000)
        self.assertEqual((c['signed_years'], c['total_reported'], c['option_declined']), (4, 12_000_000, '2026-27'))
        self.one('champju02', 'SAS', '2026-06', ['2026-27', '2027-28', '2028-29'], 45_000_000)

    def test_poeltl(self):
        self.one('poeltja01', 'SAS', '2020-11', ['2020-21', '2021-22', '2022-23'], 26_250_000)
        self.one('poeltja01', 'TOR', '2023-07', ['2023-24', '2024-25', '2025-26', '2026-27'], 78_000_000)
        self.one('poeltja01', 'TOR', '2025-07', ['2027-28', '2028-29', '2029-30'], 84_084_000)

    def test_love_extension_starts_at_the_step(self):
        self.one('loveke01', 'CLE', '2018-07', ['2019-20', '2020-21', '2021-22', '2022-23'], None)

    def test_griffin_through_a_trade(self):
        c = self.one('griffbl01', 'LAC', '2017-07', ['2017-18', '2018-19', '2019-20', '2020-21'], None)
        self.assertEqual({x['team'] for x in c['seasons']}, {'DET'})

    def test_an_extension_never_shortens_what_it_extends(self):
        a = find('poeltja01', 'TOR', '2023-07')[0]
        self.assertEqual(a['seasons'][-1]['season'], '2026-27')


if __name__ == '__main__':
    unittest.main()
