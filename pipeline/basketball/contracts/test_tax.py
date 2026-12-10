"""test_tax.py — the luxury tax against the published bills (bug squash B40).

    python3 -m unittest test_tax -v          (from pipeline/basketball/contracts)

A two-way player converted to a standard deal counts from the conversion, dated by Basketball-Reference (B66: Joshua
Primo, LAC 2023-24; Alfonzo McKinnie, GSW 2018-19). Counting the figures on file as they stood billed nine teams the
league's lists say paid no tax; counted for the days (season_end.converted_amount) eight of them are not billed. The bill GM Savant shows is the published
one where there is one, else the computed one, and says which (build_history.tax_bill). taxcheck.py flags any gap over
the larger of 1% and $0.5M. The tests that replay the ledger need GM Savant's working files (gm_path.py) and are
skipped without them; they build the team payrolls into a temporary folder, never data/.
"""
import copy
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
    def test_an_excluded_two_way_paid_above_two_way_pay_has_no_dated_conversion(self):
        """B66: 92 two-way rows on file carry more than two-way pay. 67 are dated conversions and now count; the 25 left
        have no conversion on Basketball-Reference's pages (Culver, ATL 2022-23, $6.4M) and stay out."""
        import season_end as SE
        conv = SE.conversions()
        over = [(v['season'], v['team'], x['player']) for v in payroll().values()
                for x in v['two_way_excluded'] if x['amount'] > two_way_pay(v['season']) + 1000
                and conv.get((x['br_id'], v['season'], v['team'])) and x['signed'] <= conv[(x['br_id'], v['season'], v['team'])] <= v['last_game']]
        self.assertEqual(over, [])
        left = sum(1 for v in payroll().values() for x in v['two_way_excluded'] if x['amount'] > two_way_pay(v['season']) + 1000)
        self.assertLessEqual(left, 25)


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class ReportedBills(unittest.TestCase):
    def test_lac_2023_24_and_gsw_2018_19_are_within_100k_of_the_published_bill(self):
        for team, y in (('LAC', 2024), ('GSW', 2019)):                    # Primo, converted Nov 15, 2023; McKinnie, Oct 12, 2018
            v = season(team, y)
            self.assertLessEqual(abs(v['tax_owed'] - v['reported_bill']), 100_000, f'{team} {y}: {v["tax_owed"]:,} vs {v["reported_bill"]:,}')

    def test_mia_2019_20_is_a_taxpayer(self):
        """On the league's list (a $2.46M bill); missed until Chris Silva's conversion (Jan 15, 2020) counted."""
        self.assertGreater(season('MIA', 2020)['tax_owed'], 0)


# The nine teams wave 4's first fix billed though the league's lists say they paid no tax (B40, B66)
NINE = [('ATL', 2023), ('CLE', 2023), ('NYK', 2024), ('PHI', 2024), ('POR', 2024), ('NOP', 2025), ('PHI', 2025), ('DET', 2026), ('ORL', 2026)]


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class Conversions(unittest.TestCase):
    def test_none_of_the_nine_shows_a_bill(self):
        self.assertEqual([(t, y, season(t, y)['tax_bill']) for t, y in NINE if season(t, y)['tax_bill']], [])

    def test_eight_of_the_nine_compute_no_tax(self):
        billed = [(t, y, season(t, y)['tax_owed']) for t, y in NINE if (t, y) != ('NOP', 2025) and (season(t, y)['tax_owed'] or 0) > 0]
        self.assertEqual(billed, [])

    def test_new_orleans_2024_25_is_shown_as_the_list_says(self):
        """REVIEW (B66): our rows put New Orleans $78k under the line before Brandon Boston Jr.'s conversion and $518k over
        after it; ESPN's Bobby Marks had it under after the Theis trade, and the league's list says it paid none. The
        computation is kept (taxcheck counts it), the bill shown is the list's."""
        v = season('NOP', 2025)
        self.assertGreater(v['tax_owed'], 0)
        self.assertEqual((v['tax_bill'], v['tax_bill_basis']), (0, 'reported list: no tax'))

    def test_each_conversion_counts_as_the_rule_says(self):
        rows = {(x['player'], v['season']): x for v in payroll().values() for x in v.get('two_way_converted', [])}
        cases = {('Joshua Primo', '2023-24'): (1_764_341, 'a minimum for the days'),   # the 3-YOS minimum x 152/174, on file
                 ('Jeff Dowtin Jr.', '2023-24'): (146_961, 'prorated here'),           # $2,324,653 on file for ten days
                 ('Alfonzo McKinnie', '2018-19'): (1_349_383, 'whole season'),       # converted before opening night
                 ('Dylan Windler', '2023-24'): (None, 'to his waiver'),              # converted Oct 21, waived Dec 13
                 ('Dru Smith', '2023-24'): (1_801_769, 'whole season'),              # waived Mar 6: guaranteed by then
                 ('Jordan Goodwin', '2022-23'): (900_000, 'below any full-season minimum')}
        for k, (amount, basis) in cases.items():
            x = rows[k]
            self.assertIn(basis, x['basis'], k)
            if amount is not None:
                self.assertEqual(x['counted'], amount, k)
        w = rows[('Dylan Windler', '2023-24')]
        self.assertLess(w['counted'], 0.35 * w['amount_on_file'])                # Oct 24 to Dec 15: 53 of 174 days


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class ConversionSource(unittest.TestCase):
    def test_missing_transaction_pages_stop_the_build(self):
        import season_end as SE
        keep, SE._CONV, SE.FACTS = (SE._CONV, SE.FACTS), None, tempfile.mkdtemp()
        try:
            with self.assertRaises(SystemExit):
                SE.conversions()
        finally:
            shutil.rmtree(SE.FACTS)
            SE._CONV, SE.FACTS = keep

    def test_the_conversions_load(self):
        import season_end as SE
        self.assertGreaterEqual(len(SE.conversions()), SE.MIN_CONVERSIONS)


class ConvertedAmount(unittest.TestCase):
    """season_end.converted_amount on its own (no GM files needed for the arithmetic; the season's days come from them)."""

    @unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
    def test_the_rule(self):
        import season_end as SE
        mins = (2_019_706, 2_092_354)
        self.assertEqual(SE.converted_amount(2_019_706, '2023-10-21', '2023-24', scale=mins), (2_019_706, 'whole season'))
        a, why = SE.converted_amount(1_764_341, '2023-11-15', '2023-24', scale=(2_019_706,))
        self.assertEqual((a, why.split(' (')[0]), (1_764_341, 'on file, already prorated'))
        a, why = SE.converted_amount(2_324_653, '2024-04-04', '2023-24', scale=mins)
        self.assertEqual(a, round(2_324_653 * 11 / 174))
        a, why = SE.converted_amount(341_830, '2019-03-13', '2018-19', next_salary=3_540_000)
        self.assertEqual(a, 341_830)                                              # no more than 1.1 x his next salary's share
        a, why = SE.converted_amount(2_019_706, '2023-10-21', '2023-24', waived='2023-12-13', scale=mins)
        self.assertEqual(a, round(2_019_706 * 53 / 174))
        self.assertEqual(SE.converted_amount(500_000, '2024-04-20', '2023-24')[0], 0)   # after the season
        # waived after the guarantee date (Jan 10): the rest of the season stays on the books
        self.assertEqual(SE.guarantee_day('2023-24'), '2024-01-10')
        self.assertEqual(SE.converted_amount(1_764_341, '2023-11-15', '2023-24', waived='2024-04-13', scale=mins)[0], 1_764_341)
        self.assertEqual(SE.converted_amount(2_019_706, '2023-10-21', '2023-24', waived='2024-03-06', scale=mins)[0], 2_019_706)
        # below the season's lowest full-season minimum: no full season pays that, so it is the days already
        a, why = SE.converted_amount(900_000, '2023-02-10', '2022-23', scale=(1_017_781, 1_637_966))
        self.assertEqual((a, 'below any full-season minimum' in why), (900_000, True))
        # a minimum for the days, to two days' pay (Mike James, PHX 2017-18: 18 days of the 0-YOS minimum)
        a, why = SE.converted_amount(87_552, '2017-12-07', '2017-18', waived='2017-12-22', scale=(815_615, 1_312_611))
        self.assertEqual(a, 87_552)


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
        from tax_bills import tax_bill                                    # 2019-20: the league charged 85.4% (every listed
        rl = {'charged_share': 0.854, 'teams': ['X'], 'complete_list': True}   # team that season has a published bill)
        self.assertEqual(tax_bill(rl, 'X', 1_000_000), (854_000, 'computed'))
        mil = season('MIL', 2020)                                         # B66: not on 2019-20's complete list, so no bill shown
        self.assertGreater(mil['tax_owed'], 0)
        self.assertEqual((mil.get('tax_bill'), mil.get('tax_bill_basis')), (0, 'reported list: no tax'))
        self.assertEqual(tax_bill({'teams': ['X']}, 'Y', 1_000), (1_000, 'computed'))   # a list not called complete: computed



class FilledBills(unittest.TestCase):
    """The published payroll rows carry the bill GM Savant shows (fill_tax_bills.py), by build_history's own rule, with
    nothing else changed. Needs no GM Savant files."""

    @classmethod
    def setUpClass(cls):
        import fill_tax_bills
        cls.F = fill_tax_bills
        cls.teams = json.load(open(fill_tax_bills.PAYROLL))['teams']
        cls.rep = json.load(open(fill_tax_bills.REPORTED))['seasons']

    def test_every_row_has_its_bill_by_the_rule(self):
        self.assertEqual(self.F.problems(self.teams, self.rep), [])

    def test_the_published_bills_and_the_2019_20_share(self):
        t = self.teams
        self.assertEqual((t['2023-24|LAC']['tax_bill'], t['2023-24|LAC']['tax_bill_basis']), (142_400_000, 'reported (estimate)'))
        self.assertEqual((t['2023-24|GSW']['tax_bill'], t['2023-24|GSW']['tax_bill_basis']), (176_900_000, 'reported (estimate)'))
        self.assertEqual((t['2019-20|MIA']['tax_bill'], t['2019-20|MIA']['tax_bill_basis']), (2_461_242, 'reported'))
        self.assertEqual((t['2011-12|DAL']['tax_bill'], t['2011-12|DAL']['tax_bill_basis']), (2_738_843, 'reported'))
        # a taxpayer with no published bill: the computed bill, at the league's 85.4% in 2019-20 and in full otherwise
        comp = [r for r in t.values() if r['tax_bill_basis'] == 'computed']
        self.assertTrue(comp)
        for r in comp:
            share = self.rep.get(r['season'], {}).get('charged_share', 1)
            self.assertEqual(r['tax_bill'], int(round(r['tax_owed'] * share)), r['season'] + r['team'])
        # no tax and no published bill: neither field has a value
        none = [r for r in t.values() if r['tax_bill_basis'] is None]
        self.assertTrue(none and all(r['tax_bill'] is None and not r['tax_owed'] for r in none))

    def test_the_fill_changes_nothing_else(self):
        # the rows without the two fields, refilled: the same rows, every other field and their order kept
        bare = {k: {f: v for f, v in r.items() if f not in ('tax_bill', 'tax_bill_basis')} for k, r in self.teams.items()}
        again = self.F.fill(bare, self.rep)
        self.assertEqual(json.dumps(again), json.dumps(self.teams))
        self.assertEqual(json.dumps(self.F.fill(again, self.rep)), json.dumps(again))      # a second fill changes nothing
        for k in ('2023-24|LAC', '1990-91|BOS'):
            keys = list(again[k])
            self.assertEqual(keys[keys.index('reported_source') + 1:keys.index('reported_source') + 3], ['tax_bill', 'tax_bill_basis'])

    def test_a_bill_the_rule_disagrees_with_is_found(self):
        t = json.loads(json.dumps(self.teams))
        t['2023-24|LAC']['tax_bill'] = t['2023-24|LAC']['tax_owed']                 # the computed bill where one was published
        del t['2018-19|GSW']['tax_bill_basis']                                       # a field missing
        t['2018-19|LAC']['tax_bill_basis'] = 'reported'                              # the right bill, the wrong basis (an estimate)
        none = next(k for k, r in t.items() if r['tax_bill_basis'] is None)
        t[none]['tax_bill_basis'] = 'computed'                                       # a basis on a row with no tax
        zero = next(k for k, r in t.items() if r['tax_bill_basis'] == 'computed' and r['tax_bill'] == 0) if any(
            r['tax_bill_basis'] == 'computed' and r['tax_bill'] == 0 for r in t.values()) else None
        if zero:
            t[zero]['tax_bill'] = 0.0                                                # the same number, another type
        moved = '2011-12|DAL'
        r = t[moved]; t[moved] = {k: v for k, v in r.items() if k not in ('tax_bill', 'tax_bill_basis')}
        t[moved].update(tax_bill=r['tax_bill'], tax_bill_basis=r['tax_bill_basis'])  # right values, at the end of the row
        want = sorted(['2023-24|LAC', '2018-19|GSW', '2018-19|LAC', none, moved] + ([zero] if zero else []))
        self.assertEqual(sorted(b['row'] for b in self.F.off_rule(t, self.rep)), want)
        self.assertEqual(len(self.F.problems(t, self.rep)), len(want))

    def test_the_nightly_refresh_reports_each_row_once_and_a_new_one_as_new(self):
        import refresh
        d = tempfile.mkdtemp()
        try:
            def findings(rows):
                p = os.path.join(d, 'm.json')
                json.dump({'tax_bills': [{'row': r, 'problem': 'x'} for r in rows]}, open(p, 'w'))
                return {f for f in refresh.findings(p) if f[0] == 'tax bill'}
            night1 = findings(['2023-24|LAC', '2023-24|GSW'])                         # two rows in one season: two findings
            self.assertEqual(len(night1), 2)
            night2 = findings(['2023-24|LAC', '2023-24|GSW', '2023-24|PHX'])
            self.assertEqual({f[1] for f in night2 - night1}, {'2023-24|PHX'})       # a third row the next night is new
        finally:
            shutil.rmtree(d)

    def test_one_rule_for_the_fill_and_a_full_rebuild(self):
        src = open(os.path.join(HERE, 'build_history.py')).read()
        self.assertIn('from tax_bills import ESTIMATE, tax_bill', src)
        self.assertNotIn('def tax_bill(', src)



@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class SeasonEndFill(unittest.TestCase):
    """fill_season_end.py: the season-end tax fields rewritten from the rows on file, every other field kept (B66)."""

    @classmethod
    def setUpClass(cls):
        import fill_season_end as F
        cls.F = F
        cls.new = F.computed()

    def test_the_rows_on_file_are_what_the_code_computes(self):
        self.assertEqual(self.F.differences(payroll(), self.new), {})

    def test_a_changed_field_is_found_and_the_fill_touches_nothing_else(self):
        t = copy.deepcopy(payroll())
        t['2023-24|LAC']['tax_owed'] = 1
        t['2019-20|MIA']['tax_bill'] = 99
        del t['2018-19|GSW']['two_way_converted']
        t['2023-24|LAC']['roster'] = 'kept'                                       # not a season-end field: never touched
        self.assertEqual(sorted(self.F.differences(t, self.new)), ['2018-19|GSW', '2019-20|MIA', '2023-24|LAC'])
        out = self.F.fill(t, self.new)
        self.assertEqual(self.F.differences(out, self.new), {})
        self.assertEqual(out['2023-24|LAC']['roster'], 'kept')
        keys = list(out['2018-19|GSW'])
        self.assertEqual(keys[keys.index('two_way_excluded') + 1], 'two_way_converted')   # where a rebuild puts it

    def test_the_nightly_refresh_reports_a_row_off_the_code(self):
        import refresh
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, 'm.json')
            json.dump({'season_end': [{'row': '2023-24|LAC', 'fields': ['tax_owed']}]}, open(p, 'w'))
            self.assertEqual({f for f in refresh.findings(p) if f[0] == 'season-end tax fields'},
                             {('season-end tax fields', '2023-24|LAC', 'fill_season_end.py --check')})
        finally:
            shutil.rmtree(d)


if __name__ == '__main__':
    unittest.main()
