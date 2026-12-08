"""test_tax.py — the luxury tax against the published bills (bug squash B40).

    python3 -m unittest test_tax -v          (from pipeline/basketball/contracts)

A two-way record with more than two-way pay on file is the standard deal he converted to, and should count (Joshua
Primo, LAC 2023-24; Alfonzo McKinnie, GSW 2018-19). That fix is held (its two tests are expected failures): with the
amounts on file it bills nine teams the league's lists say paid no tax. The bill GM Savant shows is the published
one where there is one, else the computed one, and says which (build_history.tax_bill). taxcheck.py flags any gap over
the larger of 1% and $0.5M. The tests that replay the ledger need GM Savant's working files (gm_path.py) and are
skipped without them; they build the team payrolls into a temporary folder, never data/.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm_path  # noqa: E402

try:
    gm_path.out()
    HAVE_GM = True
except SystemExit:
    HAVE_GM = False
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
_TEAMS = {}


def two_way_pay(season):
    """A full season's two-way pay (half the 0-years minimum), worked out here rather than taken from the code under test."""
    return round(TH[season]['minimum_scale']['yos']['0'] * 0.5)


def payroll():
    """build_history.team_seasons() on the committed salary rows, written to a temporary folder."""
    if not _TEAMS:
        import build_history as B
        rows = json.load(open(os.path.join(HERE, 'data', 'salaries_history.json')))['rows']
        was = B.DATA
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copy(os.path.join(HERE, 'data', 'reported_taxpayers.json'), tmp)
            B.DATA = tmp
            try:
                _TEAMS.update(B.team_seasons(rows, defaultdict(set)))
            finally:
                B.DATA = was
    return _TEAMS


def season(team, end_year):
    """One team-season the way GM Savant looks it up (salary_slots.season: 'YYYY-YY|TEAM')."""
    return payroll()[f'{end_year - 1}-{str(end_year)[2:]}|{team}']


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class TwoWayPay(unittest.TestCase):
    @unittest.expectedFailure        # held from wave 4: the two-way conversion fix (~/.wce-orch/wave4-questions.md, B40)
    def test_no_excluded_two_way_is_paid_above_two_way_pay(self):
        over = [(v['season'], v['team'], x['player'], x['amount']) for v in payroll().values()
                for x in v['two_way_excluded'] if x['amount'] > two_way_pay(v['season']) + 1000]
        self.assertEqual(over, [])


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class ReportedBills(unittest.TestCase):
    @unittest.expectedFailure        # held from wave 4: the two-way conversion fix (~/.wce-orch/wave4-questions.md, B40)
    def test_lac_2023_24_and_gsw_2018_19_are_within_100k_of_the_published_bill(self):
        for team, y in (('LAC', 2024), ('GSW', 2019)):                    # Primo, converted Nov 15, 2023; McKinnie, Oct 12, 2018
            v = season(team, y)
            self.assertLessEqual(abs(v['tax_owed'] - v['reported_bill']), 100_000, f'{team} {y}: {v["tax_owed"]:,} vs {v["reported_bill"]:,}')


class TaxcheckThreshold(unittest.TestCase):
    def test_a_gap_over_the_larger_of_one_percent_and_half_a_million_is_flagged(self):
        import taxcheck
        self.assertTrue(hasattr(taxcheck, 'flagged'), 'taxcheck.py has no flag rule (it listed only gaps over 10%)')
        cases = [(132_264_226, 142_400_000, True),        # LAC 2023-24 before the fix: $10.1M but 7.1%, under the old 10%
                 (46_487_775, 51_500_000, True),          # GSW 2018-19 before the fix: $5.0M but 9.7%
                 (142_409_186, 142_400_000, False),       # LAC 2023-24 after
                 (3_400_000, 3_900_000, False),           # $0.5M exactly is not over
                 (60_000_000, 60_550_000, False),         # $0.55M, but under 1% of $60.55M
                 (60_000_000, 60_700_000, True),          # over 1%
                 (1_000_000, 1_600_000, True)]            # $0.6M on a small bill
        for ours, reported, want in cases:
            self.assertEqual(taxcheck.flagged(ours, reported), want, (ours, reported))


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class GmSavantBill(unittest.TestCase):
    def test_lac_2023_24_reads_the_published_bill(self):
        v = season('LAC', 2024)                                           # ESPN's June 2024 figure, an estimate
        self.assertEqual((v.get('tax_bill'), v.get('tax_bill_basis')), (142_400_000, 'reported (estimate)'))

    def test_an_official_bill_is_reported_and_no_bill_is_computed(self):
        dal = season('DAL', 2012)                                         # the league's 2011-12 list, to the dollar
        self.assertEqual((dal.get('tax_bill'), dal.get('tax_bill_basis')), (2_738_843, 'reported'))
        gsw = season('GSW', 2023)                                         # a taxpayer with no published bill
        self.assertEqual((gsw.get('tax_bill'), gsw.get('tax_bill_basis')), (gsw['tax_owed'], 'computed'))
        mil = season('MIL', 2020)                                         # 2019-20: the league charged 85.4%
        self.assertEqual((mil.get('tax_bill'), mil.get('tax_bill_basis')), (round(mil['tax_owed'] * 0.854), 'computed'))


if __name__ == '__main__':
    unittest.main()
