"""test_charges.py — waived players and ended contracts the lists get wrong (B451).

    python3 test_charges.py"""
import copy
import json
import os
import unittest

import charges as C
from test_max_deals import deal

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = C.load()
BY = {e['player']: e for e in DATA['charges']}
DAY = '2026-12-22'


def listed(e, **change):
    c = deal([e['listed'][s] for s in sorted(e['listed'])], br=e['br_id'], team=e['team'], nba_id=e['nba_id'], type='veteran')
    for s in c['seasons']:
        s.update(dead_money=e['player'] in ('Damian Lillard',), **change)
    return c


def run(cs, *names, as_of=DAY):
    cs = copy.deepcopy(cs)
    return C.apply(cs, as_of, {'charges': [BY[n] for n in names]}), cs


class Charges(unittest.TestCase):
    def test_an_option_turned_down_comes_off(self):
        done, cs = run([listed(BY['Nicolas Batum'])], 'Nicolas Batum')
        self.assertEqual((done[0]['was'], done[0]['now'], cs), (5_881_680, 0, []))

    def test_the_set_off_lowers_every_season(self):
        done, cs = run([listed(BY['Damian Lillard'])], 'Damian Lillard')
        self.assertEqual({s['cap_hit'] for s in cs[0]['seasons']}, {21_311_053})
        self.assertTrue(all(s['dead_money'] for s in cs[0]['seasons']))

    def test_a_converted_two_way_never_counts(self):
        _, cs = run([listed(BY['Pete Nance'])], 'Pete Nance')
        self.assertEqual([(s['two_way'], s['cap_hit']) for s in cs[0]['seasons']], [(True, 0)])

    def test_money_still_owed_is_added_once(self):
        done, cs = run([], 'DeMar DeRozan')
        self.assertEqual([(s['team'], s['cap_hit'], s['dead_money']) for s in cs[0]['seasons']], [('SAC', 3_333_333, True)] * 3)
        self.assertEqual(run(cs, 'DeMar DeRozan')[0], [])                  # the list, or an earlier run, has it
        self.assertEqual(run([], 'DeMar DeRozan', as_of='2026-07-01')[0], [])   # before he was waived

    def test_another_figure_on_the_list_ends_the_entry(self):
        c = listed(BY['Jordan Hawkins'])
        c['seasons'][0]['cap_hit'] += 1
        self.assertEqual(run([c], 'Jordan Hawkins')[0], [])

    def test_a_contract_with_his_new_team_is_left_alone(self):
        c = listed(BY['Damian Lillard'], team='POR')
        self.assertEqual(run([c], 'Damian Lillard')[0], [])


class TheFile(unittest.TestCase):
    def test_every_entry_is_whole(self):
        for e in DATA['charges']:
            self.assertTrue(e['fact'] and e['waived'] and e['nba_id'], e['player'])
            self.assertTrue(not e['listed'] or set(e['listed']) == set(e['counts']), e['player'])
            self.assertTrue(e['sources'] and all(x['url'].startswith('https://') and not any(w in x['url'] for w in ('fanspo', 'spotrac.com', 'salaryswish')) for x in e['sources']), e['player'])

    def test_a_charge_for_days_worked_is_his_salary_by_the_day(self):
        self.assertLessEqual(abs(BY['Tony Bradley']['counts']['2026-27'] - 2_449_421 * 44 / 174), 1)     # 44 of the season's 174 days

    def test_the_build_leaves_none_we_can_correct(self):
        cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))['contracts']
        self.assertEqual(C.apply(copy.deepcopy(cur), DAY), [])


if __name__ == '__main__':
    unittest.main()
