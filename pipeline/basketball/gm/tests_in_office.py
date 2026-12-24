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
        """Giannis Antetokounmpo's seasons in Milwaukee since June 2017 count against Jon Horst at what he gave, added up by hand."""
        import grade as GR
        ev = [e for e in GR.EV['player:antetgi01'] if e[0] > '2017-06-16' and e[2].get('to') != 'MIL']
        gone = GR.season_of(ev[0][0]) if ev else GR.NOW_SEASON
        V = {y: GR.VAL.get((GR.vid_of('player:antetgi01'), y), 0.0) for y in range(2018, gone)}
        played = sum(v * 1.05 ** (2017 - y) for y, v in V.items())
        h = next(s for s in S if s['person'] == 'Jon Horst')
        print('Giannis by season', {y: round(v, 1) for y, v in V.items()}, 'to 2017:', round(played, 1), '| as it turned out', h['inherited_turned_out'][R], 'at the time', h['inherited_at_time'][R])
        self.assertGreater(played, 2500)
        self.assertGreater(h['inherited_turned_out'][R], h['inherited_at_time'][R] + 1000)
        self.assertGreater(h['inherited'][R], h['inherited_at_time'][R] + 500)
        self.assertGreater(h['titles_inherited_turned_out'], h['titles_inherited_at_time'] + 0.3)


if __name__ == '__main__':
    unittest.main()
