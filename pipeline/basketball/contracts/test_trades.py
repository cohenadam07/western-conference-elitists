"""test_trades.py — B104/B103: a traded player's contract is counted once, on the team that has him.

    python3 -W ignore pipeline/basketball/contracts/test_trades.py

The Dec 11 2026 trade (Michael Porter Jr. and Terance Mann to New Orleans, Trey Murphy III and Jordan Poole to
Brooklyn), as the build saw it on Dec 15: Basketball-Reference's lists still had all four on their old teams, ESPN's
rosters had moved them. Before the fix each was counted on both teams.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import trades  # noqa: E402

DEC11 = {'from': 'BKN', 'to': 'NOP', 'date': '2026-12-11'}


class Placed(unittest.TestCase):
    def test_porter_moves_to_new_orleans_once(self):
        team, why = trades.placed('BKN', DEC11, {'NOP'}, {'BKN'})
        self.assertEqual(team, 'NOP')
        self.assertIn('ledger and ESPN roster agree', why)

    def test_murphy_moves_to_brooklyn(self):
        team, _ = trades.placed('NOP', {'from': 'NOP', 'to': 'BKN', 'date': '2026-12-11'}, {'BKN'}, {'NOP'})
        self.assertEqual(team, 'BKN')

    def test_one_fact_alone_holds_the_row(self):
        # the ledger has the trade but ESPN has not moved him yet: nothing moves, the reason is said
        team, why = trades.placed('BKN', DEC11, {'BKN'}, {'BKN'})
        self.assertEqual(team, 'BKN')
        self.assertTrue(why.startswith('held on BKN'))
        team, why = trades.placed('BKN', DEC11, set(), {'BKN'})
        self.assertEqual(team, 'BKN')
        self.assertIn('does not list him on NOP', why)

    def test_both_lists_carry_him_the_old_row_goes(self):
        team, why = trades.placed('BKN', DEC11, {'NOP'}, {'BKN', 'NOP'})
        self.assertIsNone(team)
        self.assertIn('already carries him', why)

    def test_no_trade_or_another_team_changes_nothing(self):
        self.assertEqual(trades.placed('BKN', None, {'NOP'}, {'BKN'}), ('BKN', None))
        self.assertEqual(trades.placed('NOP', DEC11, {'NOP'}, {'BKN', 'NOP'}), ('NOP', None))     # the new team's own row
        self.assertEqual(trades.placed('MIL', DEC11, {'NOP'}, {'MIL'}), ('MIL', None))            # a trade from elsewhere


def c(player, nba_id, team, hit, br_id=None, two_way=False, dead=False):
    return {'player': player, 'nba_id': nba_id, 'br_id': br_id,
            'seasons': [{'season': '2026-27', 'team': team, 'cap_hit': hit, 'dead_money': dead, 'two_way': two_way}]}


class CountedTwice(unittest.TestCase):
    TR = {'portemi01': {'from': 'BKN', 'to': 'NOP', 'date': '2026-12-11'}}

    def test_the_dec_15_build_fails(self):
        rows = [c('Michael Porter Jr.', 1629008, 'BKN', 40806150, 'portemi01'), c('Michael Porter Jr.', 1629008, 'NOP', 40906150),
                c('Terance Mann', 1629611, 'BKN', 15500000, 'mannte01'), c('Terance Mann', 1629611, 'NOP', 15500000)]
        out = trades.counted_twice(rows, '2026-27', self.TR)
        self.assertEqual(len(out), 2)                       # Porter by the trade, Mann by the same figure twice
        self.assertIn('traded BKN to NOP 2026-12-11', out[0])

    def test_paid_by_two_teams_for_real_passes(self):
        rows = [c('Lawson Lovering', 1643133, 'MEM', 125581, 'loverla01'), c('Lawson Lovering', 1643133, 'LAL', 0, 'loverla01', two_way=True),
                c('Kevin Porter Jr.', 1629645, 'MIL', 5390700, dead=True), c('Kevin Porter Jr.', 1629645, 'ORL', 2431769),
                c('A Ten-Day', 1, 'BOS', 125581), c('A Ten-Day', 1, 'NYK', 2000000)]
        self.assertEqual(trades.counted_twice(rows, '2026-27', self.TR), [])


    def test_reviewer_plants(self):
        # Dec 18 2026: the separate reviewer's plants the first version passed
        porter = c('Michael Porter Jr.', 1629008, 'NOP', 40806150, 'portemi01')
        no_id = c('Michael Porter Jr.', None, 'BKN', 40806150)                  # d1: the twin has no id
        self.assertEqual(len(trades.counted_twice([porter, no_id], '2026-27', self.TR)), 1)
        self.assertEqual(len(trades.counted_twice([porter, dict(porter)], '2026-27', self.TR)), 1)   # d2: twice on one team
        bump = c('Michael Porter Jr.', 1629008, 'NOP', 40906150, 'portemi01')
        self.assertEqual(len(trades.counted_twice([porter, bump], '2026-27', self.TR)), 1)           # one team, two figures

    def test_no_trade_record_stops(self):
        # b: a file without the trade record must not pass quietly
        self.assertEqual(len(trades.counted_twice([], '2026-27', None)), 1)


if __name__ == '__main__':
    unittest.main(verbosity=1)
