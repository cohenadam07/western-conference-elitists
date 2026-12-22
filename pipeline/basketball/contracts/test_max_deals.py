"""test_max_deals.py — maximum deals off a projected cap, and trade bonuses (B448).

    python3 test_max_deals.py"""
import copy
import json
import os
import unittest

import max_deals as M

HERE = os.path.dirname(os.path.abspath(__file__))
load = lambda *p: json.load(open(os.path.join(HERE, *p)))
TH = load('cba_thresholds.json')['seasons']
CUR = load('data', 'contracts_current.json')
SUP = {'2026-27': {'caps': [166_000_000], 'set': '2026-06-30', 'source': 'x'}}


def deal(amounts, signed='2025-08-04', first=2026, br='foxde01', team='SAS', option_last=False, **over):
    rows = [{'season': f'{first + k}-{str(first + k + 1)[2:]}', 'team': team, 'cap_hit': v, 'option': None, 'dead_money': False, 'two_way': False,
             'verification': 'two_source', 'marker': None, 'sources': [{'source': 'ESPN', 'value': v, 'url': 'u'}], 'detail': {}} for k, v in enumerate(amounts)]
    if option_last:
        rows[-1]['option'] = 'player'
    return {'player': 'P', 'br_id': br, 'team': team, 'date_signed': signed, 'guaranteed_remaining': sum(amounts) - (amounts[-1] if option_last else 0),
            'seasons': rows, **over}


def run(c, last=None, sup=SUP, bon=()):
    cs = [copy.deepcopy(c)]
    done = M.apply(cs, TH, '2026-27', last=last or {}, sup=sup, bon=list(bon))
    return [s['cap_hit'] for s in cs[0]['seasons']], cs[0], done


class Projected(unittest.TestCase):
    FOX = [49_800_000, 53_784_000, 57_768_000, 61_752_000]

    def test_fox_is_paid_30_percent_of_the_real_cap(self):
        got, c, _ = run(deal(self.FOX))
        self.assertEqual(got, [49_488_300, 53_447_364, 57_406_428, 61_365_492])      # Hoops Rumors' maximum table, 7-9 years, 8% raises
        self.assertEqual(c['guaranteed_remaining'], sum(got))
        self.assertEqual({s['verification'] for s in c['seasons']}, {'cba'})
        self.assertEqual(c['seasons'][0]['sources'][0]['value'], 49_800_000)           # what the lists say stays on file

    def test_banchero_25_percent_with_a_player_option(self):
        got, c, _ = run(deal([41_500_000, 44_820_000, 48_140_000, 51_460_000, 54_780_000], option_last=True))
        self.assertEqual(got, [41_240_250, 44_539_470, 47_838_690, 51_137_910, 54_437_130])
        self.assertEqual(c['guaranteed_remaining'], sum(got[:4]))

    def test_embiid_gets_105_percent_of_his_last_salary(self):
        got, _, _ = run(deal([58_100_000, 62_748_000, 67_396_000], br='embiijo01'), last={('embiijo01', '2025-26'): 55_224_526})
        self.assertEqual(got, [57_985_752, 62_624_612, 67_263_472])                    # ShamSports has the same three figures

    def test_what_it_leaves_alone(self):
        for why, c in (('signed after the cap was set', deal(self.FOX, signed='2026-07-10')),
                       ('not a maximum', deal([49_000_000, 50_500_000, 52_000_000])),
                       ('raises that are not 8% or 5%', deal([49_800_000, 49_800_000])),
                       ('one season by itself', deal([49_800_000])),
                       ('the real figure already', deal([49_488_300, 53_447_364])),
                       ('signing date not known', deal(self.FOX, date_signed=None)),
                       ('a season whose cap is not set', deal([43_500_000, 46_980_000], first=2027, signed='2026-07-10'))):
            sup = {**SUP, '2027-28': {'caps': [174_000_000], 'set': '2027-07-01', 'source': 'x'}}
            got, _, done = run(c, sup=sup)
            self.assertEqual((got, done), ([s['cap_hit'] for s in c['seasons']], []), why)

    def test_checked_by_hand_stands(self):
        c = deal(self.FOX)
        c['seasons'][0]['verification'] = 'hand_checked'
        self.assertEqual(run(c)[0], self.FOX)


class Bonus(unittest.TestCase):
    B = M.bonuses()[0]
    LISTED = [57_078_728, 61_015_192, 64_951_656]

    def test_jaylen_brown(self):
        got, c, _ = run(deal(self.LISTED, br='brownja02', team='PHI', signed='2023-07-26'), bon=[self.B])
        self.assertEqual(got, [57_736_350, 61_672_814, 65_609_278])
        self.assertEqual(got[0], round(0.35 * TH['2026-27']['salary_cap']['value']))    # a bonus can't lift him past the maximum
        self.assertEqual(len({n - o for n, o in zip(got, self.LISTED)}), 1)             # spread evenly over the seasons left
        self.assertEqual(c['guaranteed_remaining'], sum(got))
        for s, v in zip(c['seasons'], got):                                             # each season's own figure at both sources
            self.assertEqual([x['value'] for x in s['sources'][:2]], [v, v])

    def test_it_stops_once_a_list_has_it_or_he_moves(self):
        for c in (deal([57_736_350, 61_672_814, 65_609_278], br='brownja02', team='PHI'), deal(self.LISTED, br='brownja02', team='BOS')):
            self.assertEqual(run(c, bon=[self.B])[2], [])


class Published(unittest.TestCase):
    def test_no_deal_is_priced_off_a_replaced_cap(self):
        self.assertEqual(M.stale(CUR['contracts'], TH), [])

    def test_the_gate_catches_one(self):
        self.assertEqual(M.stale([deal(Projected.FOX)], TH, SUP), ['P 2026-27 49,800,000'])

    def test_nobody_is_paid_over_the_maximum(self):
        """35% of the cap, or 105% of the last salary: the most a deal can start at. Raises can pass it later, so only first seasons."""
        cap, last = TH['2026-27']['salary_cap']['value'], M.last_salaries()
        for c in CUR['contracts']:
            s = c['seasons'][0]
            if s['season'] == '2026-27' and s['cap_hit'] and not s['dead_money']:
                before = last.get((c.get('br_id'), '2025-26')) or 0
                self.assertLessEqual(s['cap_hit'], max(0.35 * cap, 1.08 * before) + 1, c['player'])

    def test_the_eight(self):
        if CUR['season'] != '2026-27':
            self.skipTest('a later season')
        got = {c['br_id']: c['seasons'][0]['cap_hit'] for c in CUR['contracts'] if c.get('br_id')}
        self.assertEqual({k: got[k] for k in ('doncilu01', 'adebaba01', 'foxde01', 'banchpa01', 'holmgch01', 'willija06', 'embiijo01', 'brownja02')},
                         {'doncilu01': 49_488_300, 'adebaba01': 49_488_300, 'foxde01': 49_488_300, 'banchpa01': 41_240_250, 'holmgch01': 41_240_250,
                          'willija06': 41_240_250, 'embiijo01': 57_985_752, 'brownja02': 57_736_350})


if __name__ == '__main__':
    unittest.main()
