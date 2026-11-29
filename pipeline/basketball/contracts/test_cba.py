"""test_cba.py — Module 1 tests: every rule, the thresholds' provenance, and the reproduction test.

    python3 -m unittest test_cba -v          (from pipeline/basketball/contracts)

Where the CBA prints a worked example, the test uses the CBA's own numbers, so the engine is held to the
agreement's arithmetic, not ours. Needs the cached agreements and releases (Module 0/1 caches).
"""
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cba_engine import Engine  # noqa: E402
from cba_rules import RULES  # noqa: E402
import releases as REL  # noqa: E402

TXT = os.path.expanduser('~/Basketball-Savant/contracts_work/cba')
E = Engine()
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))
S = TH['seasons']


def norm(s):
    return re.sub(r'\s+', ' ', s.replace('’', "'").replace('“', '"').replace('”', '"'))


class Citations(unittest.TestCase):
    def test_every_rule_names_article_section_and_text(self):
        for rid, r in RULES.items():
            self.assertTrue(r['cba'] and r['section'] and r['plain'], rid)

    def test_cited_page_carries_the_rule(self):
        pages = {}
        for rid, r in RULES.items():
            if r['page'] is None:
                continue
            if r['cba'] not in pages:
                pages[r['cba']] = open(os.path.join(TXT, f"cba{r['cba']}.txt"), encoding='utf8', errors='replace').read().split('\f')
            pg = norm(pages[r['cba']][r['page'] - 1])
            for term in r['terms']:
                self.assertIn(norm(term), pg, f"{rid}: '{term}' not on {r['cba']} CBA PDF page {r['page']}")

    def test_unpaged_rules_terms_appear_in_their_agreement(self):
        for rid, r in RULES.items():
            if r['page'] is None:
                t = norm(open(os.path.join(TXT, f"cba{r['cba']}.txt"), encoding='utf8', errors='replace').read())
                for term in r['terms']:
                    self.assertIn(norm(term), t, f'{rid}: {term}')


class Thresholds(unittest.TestCase):
    def test_one_row_per_season_1984_to_2026(self):
        self.assertEqual(list(S)[0], '1984-85')
        self.assertEqual(list(S)[-1], '2026-27')
        self.assertEqual(len(S), 43)

    def test_every_value_has_a_status_and_a_source(self):
        for s, r in S.items():
            for f, v in r.items():
                if not isinstance(v, dict) or 'status' not in v:
                    continue
                st = v['status']
                self.assertIn(st, TH['meta']['statuses'], (s, f))
                if st in ('published', 'reported', 'cba_text', 'computed'):
                    self.assertTrue(v.get('source') and v['source'].get('url'), (s, f, 'source link'))
                    self.assertTrue(v.get('value') is not None or v.get('picks') or v.get('yos'), (s, f))
                if st == 'did_not_exist':
                    self.assertIsNone(v.get('value'), (s, f))
                    self.assertTrue(v.get('source') or v.get('note'), (s, f, 'did_not_exist needs its basis'))
                if st == 'not_found':
                    self.assertIsNone(v.get('value'), (s, f))

    def test_published_figures_appear_in_their_release(self):
        for s, r in S.items():
            for f, v in r.items():
                if isinstance(v, dict) and v.get('status') == 'published' and isinstance(v['value'], int):
                    url = v['source']['url']
                    c, b = REL.get(url, offline=True)
                    t = REL.text_of(b).replace('‑', '-')
                    m = v['value'] / 1e6
                    forms = {f'{m:.3f}', f'{m:.2f}', f'{m:.1f}', f'{v["value"]:,}', f'{m:g}'}
                    self.assertTrue(any(x in t for x in forms), (s, f, v['value'], url))

    def test_lines_that_did_not_exist(self):
        self.assertEqual(S['1999-00']['tax_level']['status'], 'did_not_exist')
        self.assertEqual(S['2010-11']['first_apron']['status'], 'did_not_exist')
        self.assertEqual(S['2022-23']['second_apron']['status'], 'did_not_exist')
        self.assertEqual(S['2016-17']['two_way_salary']['status'], 'did_not_exist')
        self.assertEqual(S['1994-95']['rookie_scale']['status'], 'did_not_exist')

    def test_cba_formulas_round_to_the_published_figures(self):
        """The CBA states no rounding. Measured: the exceptions equal their formula to the nearest $1,000 exactly; the
        tax level, minimum team salary and aprons land within $1,000 (the league works from the unrounded cap), except
        the 2023-24 tax level, $28,000 above 121.5% of the published cap (not explainable from published figures)."""
        c23 = S['2023-24']['salary_cap']['value']
        a1_23 = S['2023-24']['first_apron']['value']
        a2_23 = S['2023-24']['second_apron']['value']
        for s in ('2023-24', '2024-25', '2025-26', '2026-27'):
            cap = S[s]['salary_cap']['value']
            r = lambda x: int(round(x / 1000) * 1000)
            if s != '2023-24':
                self.assertLessEqual(abs(r(cap * 1.215) - S[s]['tax_level']['value']), 1000, s)
            self.assertLessEqual(abs(r(cap * 0.90) - S[s]['minimum_team_salary']['value']), 1000, s)
            self.assertEqual(r(cap * 0.0912), S[s]['mle_non_taxpayer']['value'], s)
            self.assertEqual(r(cap * 0.05678), S[s]['mle_room']['value'], s)
            self.assertEqual(r(5e6 * cap / c23), S[s]['mle_taxpayer']['value'], s)
            if s != '2023-24':
                self.assertLessEqual(abs(r(a1_23 * cap / c23) - S[s]['first_apron']['value']), 1000, s)
                self.assertLessEqual(abs(r(a2_23 * cap / c23) - S[s]['second_apron']['value']), 1000, s)
        self.assertEqual(S['2023-24']['tax_level']['value'] - r(c23 * 1.215), 28_000)

    def test_2011_12_minimum_team_salary_is_the_fixed_figure(self):
        self.assertEqual(S['2011-12']['minimum_team_salary']['value'], 46_435_000)

    def test_cap_history_from_the_2000_release(self):
        self.assertEqual(S['1984-85']['salary_cap']['value'], 3_600_000)
        self.assertEqual(S['1998-99']['salary_cap']['value'], 30_000_000)

    def test_2004_05_release_minimums_equal_the_1999_cba_table(self):
        url = REL.SOURCES['2004-05'][0]
        c, b = REL.get(url, offline=True)
        t = REL.text_of(b)
        seg = t[t.find('The minimum salaries for the 2004-05 season'):][:400]
        got = [int(x.replace(',', '')) for x in re.findall(r'\$([\d,]{6,9})', seg)][:11]
        self.assertEqual(got, [S['2004-05']['minimum_scale']['yos'][str(y)] for y in range(11)])

    def test_rookie_scale_chain_matches_a_real_contract(self):
        """2025-26 No. 1 pick: 120% of the computed scale = $13,825,920 (Basketball-Reference, Cooper Flagg)."""
        self.assertEqual(round(1.2 * E.rookie_scale('2025-26', 1, 1)), 13_825_920)

    def test_1995_and_1999_rookie_tables_checked_against_the_scans(self):
        for s in ('1996-97', '1998-99', '2001-02'):
            self.assertGreaterEqual(S[s]['rookie_scale']['source']['rows_checked_against_scan'], 28, s)


class Reproduction(unittest.TestCase):
    def test_trade_allowance_2025_26(self):
        """The CBA's $7.5 million indexed to the cap: $8,527,011 for 2025-26; published as $8,527,000."""
        r = S['2025-26']['expanded_tpe_allowance']
        self.assertEqual(r['exact'], 8_527_011)
        self.assertEqual(r['value'], 8_527_000)
        self.assertEqual(r['status'], 'reported')            # Hoops Rumors reporting the NBA's figure (Adam)
        self.assertIn('hoopsrumors.com/2025/06/salary-cap-tax-line-set-for-2025-26', r['source']['url'])


class TeamStatus(unittest.TestCase):
    def test_team_salary_counts_waived_and_holds_but_not_two_way(self):
        r = E.team_salary('2026-27', [{'kind': 'contract', 'amount': 150e6}, {'kind': 'waived', 'amount': 10e6},
                                      {'kind': 'cap_hold', 'amount': 5e6}, {'kind': 'two_way', 'amount': 600_000}])
        self.assertEqual(r.value, 165_000_000)
        self.assertIn('two_way_excluded', r.rules)

    def test_incomplete_roster_charge(self):
        r = E.team_salary('2026-27', [{'kind': 'contract', 'amount': 100e6}, {'kind': 'players_counted', 'n': 10, 'offseason': True}])
        self.assertEqual(r.value, 100_000_000 + 2 * E.min_salary('2026-27', 0))

    def test_apron_team_salary_differs_from_team_salary(self):
        self.assertEqual(E.apron_team_salary(200e6, plus=3e6, minus=1e6).value, 202_000_000)

    def test_team_lines(self):
        s = '2026-27'
        self.assertEqual(E.team_line(s, 150e6).value, 'under the cap')
        self.assertEqual(E.team_line(s, 180e6).value, 'over the cap')
        self.assertEqual(E.team_line(s, 205e6).value, 'taxpayer')
        self.assertEqual(E.team_line(s, 205e6, apron_team_salary=210e6).value, 'first apron')
        self.assertEqual(E.team_line(s, 220e6, apron_team_salary=225e6).value, 'second apron')

    def test_aprons_formula_matches_the_cba_example(self):
        """Art. VII s.2(a)(4)(iii) example: cap $134M (2023-24), $123.655M (2022-23) -> tax $162.81M, first apron
        $169.807M, second apron $180.31M."""
        tax = 134e6 * 1.215
        self.assertAlmostEqual(tax, 162.81e6, delta=1)
        self.assertAlmostEqual(tax + 6.716e6 * ((123.655e6 + 134e6) / 2) / 123.655e6, 169.807e6, delta=1000)
        self.assertAlmostEqual(tax + 17.5e6, 180.31e6, delta=1)


class Tax(unittest.TestCase):
    def test_brackets_match_the_cba_examples(self):
        self.assertEqual(Engine._brackets(15e6, 5e6, [1.5, 1.75, 2.5, 3.25]), 28_750_000)     # 2023 CBA, 2023-24
        self.assertEqual(Engine._brackets(15e6, 6e6, [1.0, 1.25, 3.5, 4.75]), 24_000_000)     # 2023 CBA, 2025-26
        self.assertEqual(Engine._brackets(15e6, 6.5e6, [3.0, 3.25, 5.5, 6.75]), 51_625_000)   # 2023 CBA, 2026-27 repeater
        self.assertEqual(Engine._brackets(11e6, 5e6, [1.5, 1.75, 2.5, 3.25]), 18_750_000)     # 2017 / 2011 CBA
        self.assertEqual(Engine._brackets(11e6, 5e6, [2.5, 2.75, 3.5, 4.25]), 29_750_000)     # 2017 / 2011 repeater
        self.assertEqual(Engine._brackets(25e6, 5e6, [1.5, 1.75, 2.5, 3.25]), int(5e6 * (1.5 + 1.75 + 2.5 + 3.25 + 3.75)))

    def test_eras(self):
        self.assertEqual(E.luxury_tax('1999-00', 50e6).value, 0)
        self.assertEqual(E.luxury_tax('2008-09', 81.15e6).value, 10_000_000)                # $1 for $1
        tl = S['2013-14']['tax_level']['value']
        self.assertEqual(E.luxury_tax('2013-14', tl + 11e6).value, 18_750_000)
        tl = S['2018-19']['tax_level']['value']
        self.assertEqual(E.luxury_tax('2018-19', tl + 11e6, [True, True, True, False]).value, 29_750_000)
        self.assertEqual(E.luxury_tax('2018-19', tl + 11e6, [True, False, False, True]).value, 18_750_000)

    def test_2014_15_repeater_needs_all_three_prior_seasons(self):
        tl = S['2014-15']['tax_level']['value']
        self.assertTrue(E.luxury_tax('2014-15', tl + 1e6, [True, True, True]).detail['repeater'])
        self.assertFalse(E.luxury_tax('2014-15', tl + 1e6, [False, True, True]).detail['repeater'])

    def test_2023_cba_rates_change_in_2025_26(self):
        s = '2025-26'
        tl, b = S[s]['tax_level']['value'], S[s]['tax_bracket_amount']['value']
        self.assertEqual(E.luxury_tax(s, tl + b).value, b)                                    # $1.00 for $1 first slice
        s = '2024-25'
        tl, b = S[s]['tax_level']['value'], S[s]['tax_bracket_amount']['value']
        self.assertEqual(E.luxury_tax(s, tl + b).value, int(round(1.5 * b)))

    def test_1999_era_tax_needs_the_trigger(self):
        tl = S['2002-03']['tax_level']['value']
        self.assertEqual(E.luxury_tax('2002-03', tl + 2e6).value, 2_000_000)                # collected (NBA release)
        self.assertIsNone(E.luxury_tax('2001-02', 60e6).value)                               # trigger not known


class Trades(unittest.TestCase):
    def test_standard_and_cushion(self):
        a1 = S['2026-27']['first_apron']['value']
        self.assertEqual(E.max_incoming('2026-27', [20e6], a1 - 1).detail['standard'], 20_250_000)
        self.assertEqual(E.max_incoming('2026-27', [20e6], a1 + 1).detail['standard'], 20_000_000)

    def test_expanded(self):
        s, a1 = '2026-27', S['2026-27']['first_apron']['value']
        allow = S[s]['expanded_tpe_allowance']['value']
        d = E.max_incoming(s, [5e6, 1e6], a1 - 1).detail
        self.assertEqual(d['expanded'], 12_250_000)                                          # 200% + $250K
        d = E.max_incoming(s, [20e6], a1 - 1).detail
        self.assertEqual(d['expanded'], int(20e6 + allow))                                   # 100% + allowance
        d = E.max_incoming(s, [60e6], a1 - 1).detail
        self.assertEqual(d['expanded'], 75_250_000)                                          # 125% + $250K
        self.assertNotIn('expanded', E.max_incoming(s, [20e6], a1 + 1).detail)

    def test_second_apron_cannot_aggregate(self):
        a2 = S['2026-27']['second_apron']['value']
        self.assertIsNone(E.max_incoming('2026-27', [10e6, 10e6], a2 + 1).detail['aggregated'])

    def test_room_trade(self):
        cap = S['2026-27']['salary_cap']['value']
        d = E.max_incoming('2026-27', [1e6], 150e6, team_salary_before=cap - 10e6).detail
        self.assertEqual(d['room'], 10_250_000)

    def test_aggregation_wait_cba_example(self):
        self.assertEqual(E.can_aggregate('2023-11-20', '2023-12-20', '2024-02-08').value, '2024-01-20')
        self.assertIsNone(E.can_aggregate('2023-11-20', '2024-01-21', '2024-02-08').value)
        self.assertEqual(E.can_aggregate('2023-12-15', '2024-01-10', '2024-02-08').detail['lifts'], '2024-02-07')

    def test_waiting_periods(self):
        self.assertEqual(E.trade_restriction('2026-07-10', 'free_agent').value, '2026-12-15')
        self.assertEqual(E.trade_restriction('2026-10-01', 'free_agent').value, '2027-01-01')
        self.assertEqual(E.trade_restriction('2026-07-10', 'free_agent', 10e6, 13e6, True, True).value, '2027-01-15')
        self.assertEqual(E.trade_restriction('2026-07-10', 'draft_rookie').value, '2026-08-09')
        self.assertEqual(E.trade_restriction('2026-08-01', 'extension').value, '2027-02-01')
        self.assertEqual(E.trade_restriction('2026-08-01', 'designated_veteran_extension').value, '2027-08-01')

    def test_poison_pill(self):
        r = E.poison_pill(10e6, [30e6, 32e6, 34e6, 36e6])
        self.assertEqual(r.value, {'outgoing_for_sender': 10e6, 'incoming_for_receiver': 28_400_000})

    def test_no_trade_clause_and_trade_bonus(self):
        self.assertTrue(E.no_trade_clause_allowed(8, 4).value)
        self.assertFalse(E.no_trade_clause_allowed(8, 3).value)
        self.assertEqual(E.trade_bonus_cap(100e6).value, 15_000_000)

    def test_hard_caps(self):
        self.assertEqual(E.hard_cap_from('2026-27', 'mle_non_taxpayer').value['line'], 'first apron')
        self.assertEqual(E.hard_cap_from('2026-27', 'aggregate_salaries').value['line'], 'second apron')
        self.assertEqual(E.hard_cap_from('2019-20', 'bae').value['line'], 'apron')
        self.assertIsNone(E.hard_cap_from('2008-09', 'bae').value)

    def test_pick_freeze_cba_example(self):
        self.assertEqual(E.pick_freeze('2024-25').value, 2032)
        self.assertIsNone(E.pick_freeze('2023-24').value)


class Extensions(unittest.TestCase):
    def test_veteran_eligibility(self):
        self.assertEqual(E.veteran_extension('2024-07-08', 4, 20e6, '2026-27').value['eligible_from'], '2026-07-08')
        self.assertEqual(E.veteran_extension('2024-07-08', 5, 20e6, '2026-27').value['eligible_from'], '2027-07-08')
        self.assertFalse(E.veteran_extension('2025-07-08', 2, 20e6, '2026-27').value['eligible'])

    def test_veteran_first_year_limit(self):
        r = E.veteran_extension('2024-07-08', 4, 20e6, '2026-27', eaps=12e6, yos=8)
        self.assertEqual(r.value['first_year_max'], 28_000_000)
        # 140% and 105% are of the final season's salary; the maximum needs the new season's cap, so an unset one is None
        r = E.veteran_extension('2024-07-06', 4, 52_298_736, '2028-29', yos=12).value
        self.assertEqual((r['first_year_max'], r['limit_140'], r['max_105'], r['tier']), (None, 73_218_230, 54_913_673, '35%'))

    def test_october_extension_counts_from_october_1(self):
        self.assertEqual(E.veteran_extension('2024-10-21', 3, 36e6, '2028-29', yos=7, deemed='2024-10-01').value['eligible_from'], '2026-10-01')

    def test_rookie_window(self):
        r = E.rookie_extension_window('2026-10-20').value
        self.assertEqual((r['opens'], r['closes']), ('2026-07-06T12:00:00', '2026-10-19T18:00:00'))

    def test_higher_max_criteria(self):
        h = {'2025-26': {'all_nba'}}
        self.assertTrue(E.meets_higher_max(h, '2025-26').value)
        self.assertFalse(E.meets_higher_max({'2023-24': {'all_nba'}}, '2025-26').value)
        self.assertTrue(E.meets_higher_max({'2023-24': {'dpoy'}, '2024-25': {'all_nba'}}, '2025-26').value)
        self.assertTrue(E.meets_higher_max({'2023-24': {'mvp'}}, '2025-26').value)


class MaxMin(unittest.TestCase):
    def test_max_tiers_and_105(self):
        cap = S['2026-27']['salary_cap']['value']
        self.assertEqual(E.max_salary('2026-27', 3).value, round(0.25 * cap))
        self.assertEqual(E.max_salary('2026-27', 12).value, round(0.35 * cap))
        self.assertEqual(E.max_salary('2026-27', 3, prior_salary=50e6).value, 52_500_000)
        self.assertEqual(E.max_salary('2026-27', 8, higher_tier='designated_veteran_35pct').value, round(0.35 * cap))

    def test_1999_floors(self):
        self.assertEqual(E.max_salary('1999-00', 3).value, 9_000_000)                     # 25% of $34M < $9M floor

    def test_minimum_deal_pay_vs_cap(self):
        r = E.minimum_deal('2026-27', 10).value
        self.assertEqual(r['paid'], E.min_salary('2026-27', 10))
        self.assertEqual(r['cap_hit'], E.min_salary('2026-27', 2))
        self.assertEqual(E.minimum_deal('2026-27', 1).value['league_reimburses'], 0)


class FreeAgency(unittest.TestCase):
    def test_option_deadlines(self):
        self.assertEqual(E.option_deadline('2027-28', 'player_option').value, '2027-06-29')
        self.assertEqual(E.option_deadline('2027-28', 'team_option', would_be_rfa=True).value, '2027-06-24')
        self.assertEqual(E.option_deadline('2027-28', 'rookie_team_option').value, '2026-10-31')

    def test_rfa_ufa(self):
        self.assertEqual(E.free_agent_type(4, True, False, True).value, 'restricted')
        self.assertEqual(E.free_agent_type(5, False, False, True).value, 'unrestricted')
        self.assertEqual(E.free_agent_type(2, False, False, False).value, 'unrestricted')

    def test_bird(self):
        self.assertEqual(E.bird_type(3).value, 'Bird')
        self.assertEqual(E.bird_type(2).value, 'Early Bird')
        self.assertEqual(E.bird_type(1).value, 'Non-Bird')
        self.assertEqual(E.bird_first_year_limit('2026-27', 'Non-Bird', 10e6, 5).value, 12_000_000)
        self.assertEqual(E.bird_first_year_limit('2026-27', 'Early Bird', 10e6, 3).value, 17_500_000)

    def test_rookie_qualifying_offer(self):
        s = '2023-24'
        y1, y2, y3, opt, qo = S[s]['rookie_scale']['picks']['3']
        self.assertEqual(E.rookie_qualifying_offer(s, 3, 10e6).value, int(round(10e6 * (1 + qo / 100))))
        n = S[s]['rookie_scale']['picks']['9']
        nine = int(round(1.2 * n[2] * (1 + n[3] / 100) * (1 + n[4] / 100)))
        self.assertEqual(E.rookie_qualifying_offer(s, 20, 3e6, starter_criteria=True).value, nine)
        f = S[s]['rookie_scale']['picks']['15']
        fifteen = int(round(1.2 * f[2] * (1 + f[3] / 100) * (1 + f[4] / 100)))
        self.assertEqual(E.rookie_qualifying_offer(s, 2, 14e6, starter_criteria=False).value, min(int(round(14e6 * 1.405)), fifteen))

    def test_qualifying_offer_veteran(self):
        self.assertEqual(E.qualifying_offer_veteran('2026-27', 4e6, '2024-25', 3).value, 5_400_000)
        self.assertEqual(E.qualifying_offer_veteran('2026-27', 4e6, '2022-23', 3).value, 5_000_000)


class Waived(unittest.TestCase):
    def test_no_stretch_counts_as_due(self):
        self.assertEqual(E.waived_cap_hits('2026-10-01', {'2026-27': 10e6, '2027-28': 12e6}).value, {'2026-27': 10e6, '2027-28': 12e6})

    def test_stretch_in_season(self):
        r = E.waived_cap_hits('2026-10-01', {'2026-27': 10e6, '2027-28': 12e6, '2028-29': 14e6}, stretch=True)
        self.assertEqual(r.detail['seasons_spread'], 5)                                       # 2 x 2 + 1
        self.assertEqual(r.value['2026-27'], 10e6)
        self.assertEqual(r.value['2027-28'], 5_200_000)

    def test_stretch_in_summer_includes_coming_season(self):
        r = E.waived_cap_hits('2026-07-15', {'2026-27': 10e6, '2027-28': 11e6}, stretch=True)
        self.assertEqual(r.detail['seasons_spread'], 5)
        self.assertEqual(r.value['2026-27'], 4_200_000)

    def test_no_stretch_before_2011(self):
        with self.assertRaises(ValueError):
            E.waived_cap_hits('2009-10-01', {'2009-10': 1e6, '2010-11': 1e6}, stretch=True)

    def test_stretch_limit(self):
        cap = S['2026-27']['salary_cap']['value']
        self.assertFalse(E.stretch_allowed('2026-27', 0.10 * cap, 0.06 * cap).value)

    def test_set_off(self):
        m1 = E.min_salary('2026-27', 1)
        self.assertEqual(E.set_off('2026-27', m1 + 2e6, 5).value, 1_000_000)
        self.assertEqual(E.set_off('2026-27', m1 + 2e6, 5, stretched_over=['2026-27', '2027-28']).value,
                         {'2026-27': 500_000, '2027-28': 500_000})


if __name__ == '__main__':
    unittest.main()
