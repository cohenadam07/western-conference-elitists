"""test_splits.py — published year-by-year salaries, guessed splits, maximums on a cap not set yet (B449).

    python3 test_splits.py"""
import copy
import json
import os
import unittest

import splits as S
from test_max_deals import TH, deal

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = S.load()
CAPS = {'2027-28': {'salary_cap': 176_000_000}}


def one(c, data=None, th=None, caps=None):
    cs = [copy.deepcopy(c)]
    done = S.apply(cs, TH if th is None else th, data or DATA, CAPS if caps is None else caps)
    return [s['cap_hit'] for s in cs[0]['seasons']], cs[0], done


def br_only(c):
    for s in c['seasons']:
        s['sources'] = [{'source': 'Basketball-Reference', 'value': s['cap_hit'], 'url': 'u'}]
    return c


class Published(unittest.TestCase):
    WHITE = br_only(deal([22_839_506, 24_666_667, 26_493_827], signed='2026-07-06', br='whiteco01', team='CHA'))

    def test_coby_white_is_paid_most_in_the_first_season(self):
        got, c, _ = one(self.WHITE)
        self.assertEqual(got, [26_811_594, 24_666_667, 22_521_739])
        self.assertEqual(sum(got), 74_000_000)
        self.assertEqual(c['guaranteed_remaining'], 74_000_000)

    def test_it_follows_him_in_a_trade_and_stops_once_the_list_changes(self):
        self.assertEqual(one({**copy.deepcopy(self.WHITE), 'team': 'BOS'})[0][0], 26_811_594)
        other = copy.deepcopy(self.WHITE)
        other['seasons'][0]['cap_hit'] = 26_800_000
        self.assertEqual(one(other)[2], [])

    def test_no_two_seasons_share_a_source_row(self):
        c = one(self.WHITE)[1]
        self.assertEqual([s['sources'][0]['value'] for s in c['seasons']], [26_811_594, 24_666_667, 22_521_739])

    def test_every_entry_is_whole(self):
        ids = [d['br_id'] for d in DATA['deals']]
        self.assertEqual(len(ids), len(set(ids)))
        for d in DATA['deals']:
            self.assertEqual(set(d['before']), set(d['salaries']), d['player'])
            self.assertNotEqual(d['before'], d['salaries'], d['player'])
            self.assertTrue(d['sources'] and all(x['url'].startswith('https://') and 'fanspo' not in x['url'] and 'spotrac.com' not in x['url'] for x in d['sources']), d['player'])

    def test_published_totals(self):
        want = {'Coby White': 74_000_000, 'Brandon Miller': 208_800_000, 'Saddiq Bey': 55_500_000, 'Austin Reaves': 180_000_000,
                'Mohamed Diawara': 11_279_212, 'Cason Wallace': 135_000_000, 'Andrew Wiggins': 33_830_356, 'Kevin Huerter': 27_000_000,
                'Bennedict Mathurin': 15_375_000, 'Moritz Wagner': 18_450_000}
        for d in DATA['deals']:
            if d['player'] in want:
                self.assertLessEqual(abs(sum(d['salaries'].values()) - want.pop(d['player'])), 1, d['player'])
        self.assertEqual(want, {})

    def test_no_raise_breaks_the_cba(self):
        for d in DATA['deals']:                          # Art. VII s.5(a): at most 8% of the first salary a year, up or down
            v = [d['salaries'][k] for k in sorted(d['salaries'])]
            if d['player'] == 'Austin Reaves':           # his first season is the maximum; the later three rise by 8% of it
                self.assertTrue(all(abs(b - a) <= v[0] * .08 + 1 for a, b in zip(v, v[1:])))
            for a, b in zip(v, v[1:]):
                self.assertLessEqual(abs(b - a), v[0] * .08 + 2, d['player'])


class ProjectedMaximum(unittest.TestCase):
    WEMBY = deal([16_868_245, 43_500_000, 46_980_000, 50_460_000, 53_940_000, 57_420_000], signed='2026-07-10', br='wembavi01')

    def test_priced_on_the_newest_projection(self):
        got, c, _ = one(self.WEMBY)
        self.assertEqual(got, [16_868_245, 44_000_000, 47_520_000, 51_040_000, 54_560_000, 58_080_000])
        self.assertIn('projected', c['seasons'][1]['figure_basis'])

    def test_a_new_projection_moves_it_and_the_real_cap_settles_it(self):
        self.assertEqual(one(self.WEMBY, caps={'2027-28': {'salary_cap': 180_000_000}})[0][1], 45_000_000)
        th = {**TH, '2027-28': {'salary_cap': {'value': 178_000_000}}}
        got, c, _ = one(self.WEMBY, th=th)
        self.assertEqual((got[1], c['seasons'][1]['verification']), (44_500_000, 'cba'))

    def test_without_a_projection_nothing_moves(self):
        self.assertEqual(one(self.WEMBY, caps={})[2], [])


class LaterSeasons(unittest.TestCase):
    ENTRY = next(d for d in DATA['later_seasons'] if d['player'] == 'Trevon Brazile')

    def seasons(self, amounts):
        c = br_only(deal(amounts, br='brazitr01', team='DEN'))
        for s in c['seasons']:
            s['as_of'] = '2026-12-21'
        cs = [c]
        return S.later_seasons(cs, {'later_seasons': [self.ENTRY]}), [s['cap_hit'] for s in cs[0]['seasons']]

    def test_the_rest_of_a_four_year_minimum(self):
        done, got = self.seasons([1_357_763])
        self.assertEqual((len(done), got), (1, [1_357_763, 2_294_370, 2_694_363, 2_918_152]))
        self.assertLess(abs(sum(got) - 9_300_000), 50_000)                 # the published total, $9.3 million

    def test_it_stops_once_the_list_has_them(self):
        self.assertEqual(self.seasons([1_357_763, 2_294_370]), ([], [1_357_763, 2_294_370]))


class PartlyPublished(unittest.TestCase):
    def test_unpublished_seasons_share_what_is_left_of_the_total(self):
        d = next(d for d in DATA['deals'] if d.get('rest_estimated'))
        first = d['before']['2026-27']
        got, c, _ = one(br_only(deal([first, round(first * 1.05), round(first * 1.1)], br=d['br_id'])))
        self.assertEqual((got[0], sum(got)), (d['salaries']['2026-27'], d['total']))
        self.assertEqual([s['figure_basis'] == S.ESTIMATE for s in c['seasons']], [False, True, True])

    def test_a_whole_deal_known_only_by_its_total_says_so(self):
        for d in DATA['deals']:
            if d.get('estimate'):
                _, c, _ = one(br_only(deal([d['before'][k] for k in sorted(d['before'])], first=int(min(d['before'])[:4]), br=d['br_id'])))
                self.assertTrue(all(s['figure_basis'] == S.ESTIMATE for s in c['seasons']), d['player'])


class Guessed(unittest.TestCase):
    AS_OF = '2026-12-22'

    def names(self, c, seen=()):
        return S.estimated([copy.deepcopy(c)], self.AS_OF, set(seen))

    def test_equal_raises_to_a_round_total_are_an_estimate(self):
        c = br_only(deal([22_839_506, 24_666_667, 26_493_827], signed='2026-07-06', br='x'))
        self.assertEqual(self.names(c), ['P'])
        cs = [c]
        S.estimated(cs, self.AS_OF, set())
        self.assertTrue(all(s['figure_basis'] == S.ESTIMATE for s in cs[0]['seasons']))

    def test_an_extension_after_the_old_deal(self):
        self.assertEqual(self.names(br_only(deal([2_406_205, 4_629_630, 5_000_000, 5_370_370], signed='2026-07-23', br='x'))), ['P'])

    def test_not_an_estimate(self):
        rows = [22_839_506, 24_666_667, 26_493_827]
        self.assertEqual(self.names(br_only(deal(rows, signed='2026-07-06', br='x')), seen={'x'}), [])           # the same elsewhere
        self.assertEqual(self.names(deal(rows, signed='2026-07-06', br='x')), [])                                 # ESPN has it too
        self.assertEqual(self.names(br_only(deal(rows, signed='2024-07-06', br='x'))), [])                        # long since filed
        self.assertEqual(self.names(br_only(deal([5_490_967, 5_700_000, 6_200_000], signed='2026-07-06', br='x'))), [])


class RealFile(unittest.TestCase):
    def test_the_build_leaves_no_listed_guess_we_can_correct(self):
        cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))['contracts']
        self.assertEqual([m['player'] for m in S.apply(copy.deepcopy(cur), TH)], [])


if __name__ == '__main__':
    unittest.main()
