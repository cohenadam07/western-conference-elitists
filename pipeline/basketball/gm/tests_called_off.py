"""tests_called_off.py — trades that never happened, trades listed twice, and a draft night in order (Dec 22, 2026).

    python3 -W ignore tests_called_off.py          (needs the built ledger in out/)

Three trades undone by a failed physical were on the books and graded; Kyrie Irving's was on them twice; Houston's 2011 draft-night trades ran backwards.
"""
import collections, datetime as dt, json, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
import facts  # noqa: E402
import ledger  # noqa: E402


def out(name):
    return json.load(open(os.path.join(HERE, 'out', name)))


E = out('ledger_events.json')
T = out('ledger_trades.json')
R = out('ledger_repairs.json')


def moves(br, kinds=('trade', 'repair')):
    return [(e['date'], e['kind'], e['from'], e['to']) for e in E if e['asset'] == f'player:{br}' and e['kind'] in kinds]


class CalledOff(unittest.TestCase):
    def test_none_of_them_is_on_the_books(self):
        for c in facts.CALLED_OFF:
            who = ledger.pname(c['player'])
            self.assertFalse([t['tx'] for t in T if t['date'] == c['date'] and who in ledger.pname(t['text'])], c['player'])

    def test_their_players_never_moved(self):
        self.assertEqual(moves('willima07')[0][:4], ('2025-06-30', 'trade', 'CHO', 'PHO'))
        self.assertEqual(moves('motiedo01'), [('2011-06-23', 'trade', 'MIN', 'HOU')])
        self.assertEqual([m for m in moves('bolbo01') if m[0] >= '2022-01-01'][0], ('2022-01-19', 'trade', 'DEN', 'BOS'))

    def test_a_real_trade_that_day_stays(self):
        self.assertIn(('2022-02-10', 'trade', 'BOS', 'ORL'), moves('bolbo01'))

    def test_the_rule_needs_the_day_and_the_player(self):
        self.assertIsNotNone(ledger.called_off('2025-02-06', ['Dalton Knecht', 'Mark Williams']))
        self.assertIsNone(ledger.called_off('2025-06-30', ['Mark Williams']))
        self.assertIsNone(ledger.called_off('2025-02-06', ['Khris Middleton']))


class Once(unittest.TestCase):
    def test_kyrie_irving_went_to_boston_once(self):
        self.assertEqual([m for m in moves('irvinky01') if m[3] == 'BOS'], [('2017-08-30', 'trade', 'CLE', 'BOS')])

    def test_nobody_goes_the_same_way_twice_in_120_days(self):
        went = collections.defaultdict(list)
        for e in E:
            if e['kind'] == 'trade' and e['asset'].startswith('player:'):
                went[(e['asset'], e['from'], e['to'])].append(dt.date.fromisoformat(e['date']))
        twice = [k for k, v in went.items() for a, b in zip(sorted(v), sorted(v)[1:]) if (b - a).days < 120]
        self.assertEqual(twice, [])


class December2026(unittest.TestCase):
    """Two trades Basketball-Reference had blank or short (B422), as Hoops Rumors and NBA.com list them."""
    def went(self, frm, to, day):
        return sorted(e['asset'] for e in E if e['kind'] == 'trade' and e['date'][:10] in day and (e['from'], e['to']) == (frm, to))

    def test_gordon_to_the_clippers(self):
        day = ('2026-12-16', '2026-12-17')
        self.assertEqual(self.went('DEN', 'LAC', day), ['pick:2031:1:CLE', 'pick:2032:2:SAC', 'player:gordoaa01', 'player:nnajize01'])
        self.assertEqual(self.went('LAC', 'DEN', day), ['player:dunnkr01', 'player:hachiru01', 'player:jonesde02'])

    def test_porter_to_new_orleans_with_four_picks(self):
        day = ('2026-12-10', '2026-12-11')
        self.assertEqual(self.went('BRK', 'NOP', day), ['pick:2027:1:NYK', 'pick:2027:2:LAL', 'pick:2028:2:BRK', 'pick:2029:1:HOU', 'player:mannte01', 'player:portemi01'])
        self.assertEqual(self.went('NOP', 'BRK', day), ['player:murphtr02', 'player:poolejo01'])


class DraftNight(unittest.TestCase):
    def test_parsons_goes_to_minnesota_and_back(self):
        self.assertEqual(moves('parsoch01')[:2], [('2011-06-23', 'trade', 'HOU', 'MIN'), ('2011-06-23', 'trade', 'MIN', 'HOU')])
        self.assertFalse([r for r in R if r['asset'] == 'player:parsoch01'])


if __name__ == '__main__':
    unittest.main()
