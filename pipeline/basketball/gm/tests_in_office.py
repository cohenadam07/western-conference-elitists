"""
tests_in_office.py: a GM in office is charged for what he took over as it turned out, as a finished tenure is (B458).

On the built state (out/), against sums made here from the ledger and the value table, not gm5's own functions.

    python3 tests_in_office.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ.get('GM_OUT') or os.path.join(HERE, 'out')
S = json.load(open(os.path.join(OUT, 'gm_spells.json')))
R = '0.05'


class InOffice(unittest.TestCase):
    def test_one_rule_for_everyone(self):
        for s in S:
            who = f"{s['person']} {s['team']} {s['start']}"
            for x in ('inherited', 'left'):                          # half as it looked, half as it turned out (Dec 23 2026), in office or not
                self.assertAlmostEqual(s[x][R], (s[f'{x}_at_time'][R] + s[f'{x}_turned_out'][R]) / 2, delta=0.11, msg=who)
            if s['active']:                                          # what he holds today has not turned out
                self.assertEqual(s['left'], s['left_at_time'], who)
            self.assertAlmostEqual(s['gm_value_added'][R], s['produced_margin_adj'] + s['left'][R] - s['inherited'][R] - s['pick_luck'][R] - s['payroll'], delta=0.21, msg=who)
            self.assertAlmostEqual(s['titles_added'], s['titles_produced_above_average'] + s['titles_left'] - s['titles_inherited'] - s['titles_pick_luck'], delta=0.0004, msg=who)

    def test_the_score_is_the_average_of_its_two_halves(self):
        """The page ranks GMs at the time, as it turned out, or on both (Dec 29 2026): the three differ only in how what he took over and left is valued,
        so his luck in the draft and his payroll are off all of them. Before, Brian Wright was 4th and 3rd on the halves and 17th on their average."""
        for s in S:
            who = f"{s['person']} {s['team']} {s['start']}"
            for h in ('at_time', 'turned_out'):
                self.assertAlmostEqual(s[f'gm_value_added_{h}'][R], s['produced_margin_adj'] + s[f'left_{h}'][R] - s[f'inherited_{h}'][R] - s['pick_luck'][R] - s['payroll'], delta=0.21, msg=who)
                self.assertAlmostEqual(s[f'titles_added_{h}'], s['titles_produced_above_average'] + s[f'titles_left_{h}'] - s[f'titles_inherited_{h}'] - s['titles_pick_luck'], delta=0.0004, msg=who)
            self.assertAlmostEqual(s['gm_value_added'][R], (s['gm_value_added_at_time'][R] + s['gm_value_added_turned_out'][R]) / 2, delta=0.11, msg=who)
            self.assertAlmostEqual(s['titles_added'], (s['titles_added_at_time'] + s['titles_added_turned_out']) / 2, delta=0.0002, msg=who)

    def test_what_one_leaves_the_next_inherits(self):
        """The same roster on the same day has one value, whether the man who took it over is still there or not."""
        left = {(s['team'], json.dumps(s['valued_on']['left'])): s for s in S if not s['active'] and len(s['valued_on']['left']) == 1}
        n = 0
        for s in S:
            p = left.get((s['team'], json.dumps(s['valued_on']['inherited'])))
            if p:
                n += s['active']
                self.assertAlmostEqual(s['inherited'][R], p['left'][R], delta=0.11, msg=f"{s['person']} after {p['person']}")
                self.assertAlmostEqual(s['titles_inherited'], p['titles_left'], delta=0.0002, msg=f"{s['person']} after {p['person']}")
        self.assertGreaterEqual(n, 20)

    def test_horst_and_giannis(self):
        """Giannis Antetokounmpo's seasons in Milwaukee since June 2017 count against Jon Horst, added up by hand: all he gave through 2020-21, on the deal
        John Hammond signed; since then what he gave beyond his pay, as the deals of 2020 and 2023 are charged to Horst (payroll.py)."""
        import gm5
        GR, a = gm5.GR, 'player:antetgi01'
        PAID = {2022: (39344900, 112414000), 2023: (42492492, 123655000), 2024: (45640084, 136021000), 2025: (48787676, 140588000)}         # dollars, cap
        buys = {k: next(v for s, v in c if s == 0.2) for k, c in json.load(open(os.path.join(OUT, 'pay_buys.json'))).items()}
        V = {y: GR.VAL.get((GR.vid_of(a), y), 0.0) for y in range(2018, 2026)}
        got = dict(gm5.realized_beyond(a, '2017-06-16', 'MIL'))
        for y in range(2018, 2022):
            self.assertAlmostEqual(got[y], V[y], delta=0.01)
        for y, (d, cap) in PAID.items():
            self.assertAlmostEqual(got[y], max(0.0, V[y] - d / cap / 0.2 * buys['2018-2023' if y <= 2023 else '2024-2099']), delta=0.5, msg=y)
        worth = sum(v / 1.05 ** (y - 2017) for y, v in got.items())
        asday = sum(v / 1.05 ** (y - 2017) for y, v in gm5.beyond(gm5.weighted(a, '2017-06-16', 'MIL')[0], a, '2017-06-16', 'MIL'))
        h = next(s for s in S if s['person'] == 'Jon Horst')
        print('Giannis by season', {y: round(v, 1) for y, v in got.items()}, 'to 2017:', round(worth, 1), 'as it looked', round(asday, 1), '| all of it as it turned out',
              h['inherited_turned_out'][R], 'at the time', h['inherited_at_time'][R])
        self.assertGreater(worth, asday + 500)                       # he became more than anyone saw, and that is not Horst's doing
        self.assertGreater(h['inherited'][R], worth)
        self.assertGreater(h['titles_inherited_turned_out'], h['titles_inherited_at_time'] + 0.3)

    def test_a_sourced_gap_closes_the_books(self):
        """Phoenix, July 1 to 19, 2010: nobody had the job. Steve Kerr leaves what there was on July 1, Lance Blanks and Lon Babby take what there was
        on the 20th, and what came between is neither's. A gap with no source still changes hands on the day it ends."""
        import gm5
        before, after = [('2008-01-01', '2010-06-30', 1.0, 'day')], [('2010-07-20', '2012-01-01', 1.0, 'day')]
        inh, left = gm5.handovers([('kerr', 'PHO', before), ('babby', 'PHO', after)])
        self.assertEqual(left[0], [('2010-07-01', 1.0, '2010-07-01')])
        self.assertEqual(inh[1], [('2010-07-20', 1.0, '2010-07-20')])
        inh, left = gm5.handovers([('a', 'ZZZ', before), ('b', 'ZZZ', after)])
        self.assertEqual(left[0], inh[1])
        self.assertEqual(left[0], [('2010-07-20', 1.0, '2010-07-20')])


if __name__ == '__main__':
    unittest.main()
