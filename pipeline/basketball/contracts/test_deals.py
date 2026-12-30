"""test_deals.py: who signed a contract, what kind it is, when he is restricted, and shared ranks (B376 to B378, B380).

    python3 pipeline/basketball/contracts/test_deals.py

The rules (deals.py, cba_engine.py) need nothing; the tests that read a note or build a player's file need GM Savant's
working files (gm_path.py) and are skipped without them.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gm_path  # noqa: E402

try:
    gm_path.out()
    HAVE_GM = True
except SystemExit:
    HAVE_GM = False
NEEDS_GM = "GM Savant's working files are not on this machine"
TODAY = '2026-12-22'


def deal(kind, signed, seasons, team='UTA', **more):
    first, last = (int(x[:4]) for x in seasons)
    return {'type': kind, 'date_signed': signed, 'team': team, 'years': None, 'seasons': [
        {'season': f'{y}-{str(y + 1)[2:]}'} for y in range(first, last + 1)], **more}


# --- B378
class SharedRanks(unittest.TestCase):
    def test_equal_salaries_share_the_best_rank(self):
        import deals
        self.assertEqual(deals.ranks([('a', 9), ('b', 7), ('c', 7), ('d', 7), ('e', 5)]), {'a': 1, 'b': 2, 'c': 2, 'd': 2, 'e': 5})

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_every_rank_on_the_tab_is_one_more_than_the_men_paid_more(self):
        import build_tab as T
        for i, v in T.TOT.items():
            self.assertEqual(T.LEAGUE[i], 1 + sum(x > v for x in T.TOT.values()), i)
        for i, (k, n, p) in T.AT_POS.items():
            same = [T.TOT[j] for j in T.TOT if (T.SAV.get(j) or {}).get('pos') == p]
            self.assertEqual((k, n), (1 + sum(x > T.TOT[i] for x in same), len(same)), i)
        self.assertLess(len(set(T.LEAGUE.values())), len(T.LEAGUE))          # there are ties to share


# --- B377
class WhoSignedHim(unittest.TestCase):
    def team(self, c, events=(), stints=(), played=()):
        import deals
        return deals.signing_team(c, list(events), list(stints), list(played))

    def test_the_ledger_signing(self):
        # Paul George signed with Philadelphia on July 6, 2024 and was traded to Boston on July 6, 2026
        c = deal('veteran', '2024-07-06', ('2026-27', '2027-28'), 'BOS')
        ev = [{'kind': 'sign', 'date': '2024-07-06', 'to': 'PHI'}, {'kind': 'trade', 'date': '2026-07-06', 'to': 'BOS'}]
        self.assertEqual(self.team(c, ev), 'PHI')

    def test_an_extension_is_the_team_that_held_him_that_day(self):
        # Jaylen Brown, July 26, 2023: the ledger has no extensions
        c = deal('extension', '2023-07-26', ('2026-27', '2028-29'), 'PHI')
        st = [('BOS', '2019-10-21', '2026-07-06', 'multi-year', 'trade'), ('PHI', '2026-07-06', '9999-12-31', 'multi-year', None)]
        self.assertEqual(self.team(c, [], st), 'BOS')

    def test_his_team_that_season_when_the_ledger_is_silent(self):
        c = deal('extension', '2023-10-23', ('2026-27', '2026-27'), 'MIA')
        self.assertEqual(self.team(c, [], [], [('2023-24', 'MIL')]), 'MIL')
        self.assertEqual(self.team(deal('extension', '2026-09-25', ('2026-27', '2028-29'), 'GSW'), [], [], [('2025-26', 'GSW')]), 'GSW')

    def test_unknown_stays_unknown(self):
        c = deal('extension', '2023-10-23', ('2026-27', '2026-27'), 'MIA')
        self.assertIsNone(self.team(c))
        self.assertIsNone(self.team(c, [], [], [('2023-24', 'MIL'), ('2023-24', 'BOS')]))
        self.assertIsNone(self.team(deal('minimum', None, ('2026-27', '2026-27'), 'LAL')))

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_the_tab_names_him(self):
        import build_tab as T
        for b, signed, now, team, name in (('townska01', '2022-07-07', 'NYK', 'MIN', 'Minnesota Timberwolves'),
                                           ('antetgi01', '2023-10-23', 'MIA', 'MIL', 'Milwaukee Bucks'),
                                           ('georgpa01', '2024-07-06', 'BOS', 'PHI', 'Philadelphia 76ers'),
                                           ('brownja02', '2023-07-26', 'PHI', 'BOS', 'Boston Celtics')):
            c = deal('veteran', signed, ('2026-27', '2027-28'), now)
            row = next(x for x in T.contracts_list(None, b, [c]) if x['current'])
            self.assertEqual((row['team'], row['team_name']), (team, name))
        row = next(x for x in T.contracts_list(None, 'nobody', [deal('minimum', None, ('2026-27', '2026-27'), 'LAL')]) if x['current'])
        self.assertEqual((row['team'], row['team_name']), (None, 'not on file'))


# --- B376
class WhatKindOfDeal(unittest.TestCase):
    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_a_contract_extension_is_an_extension(self):
        import build_contracts as B
        kinds = lambda n: [e['kind'] for e in B.parse_notes([n])['events']]
        self.assertEqual(kinds('Signed 5-yr/$185M rookie scale contract extension October 21, 2024.'), ['extension'])
        self.assertEqual(kinds('Signed 4-yr/$70M contract extension April 15, 2024.'), ['extension'])
        self.assertEqual(kinds('Signed 3-yr/$17M contract July 9, 2026.'), ['contract'])
        self.assertEqual(kinds('Signed 4-yr/$19M rookie scale contract July 2, 2023.'), ['rookie_scale'])

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_a_rookie_note_with_an_extension_behind_it(self):
        import build_contracts as B
        run = ['2026-27', '2027-28', '2028-29']
        self.assertIn('Hoops Rumors', B.extension_unnoted({'kind': 'rookie_scale'}, {'starts': '2027-28'}, run))
        self.assertIsNone(B.extension_unnoted({'kind': 'rookie_scale'}, None, run))
        self.assertIsNone(B.extension_unnoted({'kind': 'extension'}, {'starts': '2027-28'}, run))

    def test_only_the_fourth_season_ends_a_rookie_deal(self):
        import deals
        end = lambda *a: deals.rookie_end(deal(*a), TODAY)
        self.assertEqual(end('rookie_scale', '2023-07-02', ('2026-27', '2026-27')), 'fourth')
        self.assertIsNone(end('rookie_scale', '2023-07-02', ('2026-27', '2031-32')))          # Keyonte George's record
        self.assertIsNone(end('extension', '2024-10-21', ('2026-27', '2029-30')))             # Alperen Sengun's

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_george_and_sengun_are_not_restricted(self):
        import build_tab as T
        for b, c in (('georgke01', deal('rookie_scale', '2023-07-02', ('2026-27', '2031-32'))),
                     ('sengual01', deal('rookie_scale', '2024-10-21', ('2026-27', '2029-30'), 'HOU'))):
            self.assertEqual(T.free_agent(c, b)['type'], 'unrestricted', b)
        c = deal('rookie_scale', T.LEDGER['georgke01'][-1]['date'], ('2026-27', '2026-27'))      # had he not signed one
        self.assertIn('restricted, if', T.free_agent(c, 'georgke01')['type'])

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_a_season_under_the_extension_is_listed_once(self):
        import build_tab as T
        c = deal('extension', '2024-10-21', ('2026-27', '2029-30'), 'HOU')
        c['years'] = 5
        self.assertEqual([(x['type'], x['years']) for x in T.contracts_list(None, 'sengual01', [c])],
                         [('extension', 5), ('rookie_scale', 4)])


# --- B380
class OptionTurnedDown(unittest.TestCase):
    def test_a_rookie_deal_that_stops_early(self):
        import deals
        topic = deal('rookie_scale', '2024-07-06', ('2026-27', '2026-27'))
        self.assertEqual(deals.rookie_end(topic, TODAY), 'declined')
        self.assertEqual(deals.rookie_end(topic, '2026-11-02'), 'open')              # the deadline day itself

    def test_he_is_unrestricted_under_art_xi_4b(self):
        from cba_engine import Engine
        E = Engine()
        self.assertEqual(E.free_agent_type(3, False, False, True, option_declined=True).value, 'unrestricted')
        self.assertEqual(E.free_agent_type(3, False, False, True).value, 'restricted')

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_topic_on_the_tab(self):
        import build_tab as T
        c = deal('rookie_scale', '2024-07-06', ('2026-27', '2026-27'), 'OKC')
        self.assertEqual(T.free_agent(c, 'topicni01')['type'], 'unrestricted')
        self.assertEqual(T.extension(c, 'topicni01', None, None)['status'], 'not eligible')


# --- B502, B506
def paid(kind, signed, first, *pay, **more):
    y = int(first[:4])
    return {'type': kind, 'date_signed': signed, 'team': 'GSW', 'years': None, 'total_value_reported': None, 'contract_check': None,
            'seasons': [{'season': f'{y + k}-{str(y + k + 1)[2:]}', 'cap_hit': v, 'dead_money': False} for k, v in enumerate(pay)], **more}


class WhenAnExtensionStarts(unittest.TestCase):
    def test_it_starts_when_the_tracker_says_not_when_he_signed(self):
        import deals
        podz = paid('extension', '2026-10-10', '2026-27', 5679458, 19642857, 20535714, 21428571, 22321429, 26071429)
        self.assertEqual(deals.extensions_of(podz, {'2026-27': ('2027-28', 5, 'GSW')}),
                         [{'start': '2027-28', 'years': 5, 'signed': '2026-10-10', 'signed_in': '2026-27', 'total': 110000000, 'reported': False}])

    def test_a_record_with_two(self):
        import deals
        mitchell = paid('extension', '2024-07-07', '2026-27', 50, 53, 64, 69, 75, years=3, total_value_reported=150,
                        contract_check={'starts': '2027-28', 'years': 4, 'reported_total': 276})
        got = deals.extensions_of(mitchell, {'2024-25': ('2025-26', 3, 'CLE'), '2026-27': ('2027-28', 4, 'CLE')})
        self.assertEqual([(x['start'], x['years'], x['signed'], x['signed_in'], x['total']) for x in got],
                         [('2025-26', 3, '2024-07-07', '2024-25', 150), ('2027-28', 4, None, '2026-27', 276)])

    def test_an_extension_on_a_free_agent_deal(self):
        import deals
        poeltl = paid('veteran', '2023-07-06', '2026-27', 19, 27, 28, 29, years=4, contract_check={'starts': '2027-28', 'years': 3, 'reported_total': 84})
        said = {'2025-26': ('2027-28', 3, 'TOR')}
        self.assertFalse(deals.is_extension(poeltl, said))
        self.assertEqual([(x['start'], x['years'], x['signed'], x['signed_in']) for x in deals.extensions_of(poeltl, said)], [('2027-28', 3, None, '2025-26')])

    def test_the_word_the_note_left_out(self):
        import deals
        said = {'2024-25': ('2025-26', 4, 'BOS')}
        self.assertTrue(deals.is_extension(paid('veteran', '2024-07-06', '2026-27', 30, 32, 34, years=4), said))              # Derrick White
        self.assertFalse(deals.is_extension(paid('veteran', '2024-07-06', '2026-27', 30, 32, years=2), said))                 # another length
        self.assertFalse(deals.is_extension(paid('dead money', '2024-07-06', '2026-27', 30, 32, 34, years=4), said))
        nembhard = paid('not stated', None, '2026-27', 19, 21)
        self.assertTrue(deals.is_extension(nembhard, {'2024-25': ('2025-26', 3, 'IND')}))
        self.assertEqual(deals.extensions_of(nembhard, {'2024-25': ('2025-26', 3, 'IND')}, [('2025-26', 18)])[0]['total'], 58)

    def test_the_nights_reading_goes_over_the_file(self):
        import extension_starts
        got = extension_starts.terms({'extensions': [{'br_id': 'new01', 'signed_in': '2026-27', 'start': '2027-28', 'years': 2},
                                                     {'br_id': 'podzibr01', 'signed_in': '2026-27', 'start': '2027-28', 'years': 4}]})
        self.assertEqual(got['new01'], {'2026-27': ('2027-28', 2, None)})
        self.assertEqual(got['podzibr01']['2026-27'], ('2027-28', 4, 'GSW'))
        self.assertEqual(got['antetgi01']['2020-21'], ('2021-22', 5, 'MIL'))

    def test_no_tracker_no_check(self):
        import deals
        self.assertEqual(deals.extensions_of(paid('extension', '2018-10-01', '2026-27', 9, years=2), {})[0]['start'], '2025-26')
        self.assertEqual(deals.extensions_of(paid('veteran', '2024-07-06', '2026-27', 9), {}), [])


class ADealFollowsHim(unittest.TestCase):
    ROWS = [{'season': s, 'team': t, 'cap_hit': v} for s, t, v in (('2021-22', 'UTA', 28), ('2022-23', 'CLE', 31), ('2023-24', 'CLE', 33), ('2024-25', 'CLE', 35), ('2025-26', 'CLE', 46))]

    def test_a_trade_moves_it(self):
        import deals
        trade = [{'date': '2022-09-03', 'kind': 'trade', 'to': 'CLE'}]
        self.assertEqual(deals.follow(self.ROWS, trade, 'UTA', '2021-22', '9999'), [(r['season'], r['cap_hit']) for r in self.ROWS])
        self.assertEqual(deals.follow(self.ROWS, [], 'UTA', '2021-22', '9999'), [('2021-22', 28)])

    def test_the_season_he_signs_again_is_the_new_deals(self):
        import deals
        ev = [{'date': '2022-09-03', 'kind': 'trade', 'to': 'CLE'}, {'date': '2024-07-07', 'kind': 're-sign', 'to': 'CLE'}]
        self.assertEqual([s for s, _ in deals.follow(self.ROWS, ev, 'UTA', '2021-22', '2024-07-07')], ['2021-22', '2022-23', '2023-24'])
        rows = [{'season': '2015-16', 'team': 'PHX', 'cap_hit': 5}, {'season': '2015-16', 'team': 'HOU', 'cap_hit': 1}]            # let go in March
        self.assertEqual(deals.follow(rows, [{'date': '2016-03-08', 'kind': 'sign', 'to': 'HOU'}], 'PHX', '2015-16', '2016-03-08'), [('2015-16', 5)])

    def test_a_deal_and_the_extension_after_it_are_two(self):
        import deals
        row = {'start': '2021-22', 'team': 'UTA', 'signed': '2020-11-22', 'type': 'multi-year', 'years': 5, 'total': 173, 'total_basis': 'x'}
        seasons = [(r['season'], r['cap_hit']) for r in self.ROWS]
        a, b = deals.cut_at_extensions(row, seasons, {'2022-23': ('2024-25', 4, 'CLE')})
        self.assertEqual((a['start'], a['years'], a['total'], a['type'], a['signed']), ('2021-22', 3, 92, 'multi-year', '2020-11-22'))
        self.assertEqual((b['start'], b['years'], b['total'], b['type'], b['signed'], b['signed_in'], b['team']), ('2024-25', 2, 81, 'extension', None, '2022-23', 'CLE'))
        self.assertIn('2 of the 4 he signed for', b['total_basis'])
        self.assertEqual(deals.cut_at_extensions(row, seasons, {}), [row])

    @unittest.skipUnless(HAVE_GM, NEEDS_GM)
    def test_every_tracked_extension_is_listed_once_and_no_longer_than_signed(self):
        import build_tab as T
        cur = {}
        for c in T.CUR['contracts']:
            cur.setdefault(c['br_id'], []).append(c)
        seen = 0
        for b, said in T.EXTENSIONS.items():
            rows = [x for x in T.contracts_list((cur.get(b) or [{}])[0].get('nba_id'), b, cur.get(b, [])) if x['type'] == 'extension']
            for when, (start, years, team) in said.items():
                mine = [x for x in rows if x['start'] == start]
                self.assertEqual(len(mine), 1, (b, when, start))
                self.assertLessEqual(mine[0]['years'] or 0, years, (b, when))
                self.assertEqual(mine[0]['team'], team, (b, when))
                seen += 1
        self.assertGreater(seen, 200)


class SignedTheDayHisRightsMoved(unittest.TestCase):
    """B541: Joshua Jefferson, the 28th pick in 2026, signed with Brooklyn the day Minnesota's trade of his rights went through. The trade was
    not read, so his rookie-scale deal was typed a veteran's, with the wrong option deadlines and free agency."""

    def basis(self, moves, signed, team):
        import ast
        import collections
        import datetime as dt
        src = open(os.path.join(HERE, 'build_contracts.py')).read()
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'rookie_scale_signing')
        led = {'x': [{'date': d, 'kind': k, 'from': f, 'to': t} for d, k, f, t in moves]}
        ns = {'dt': dt, 'defaultdict': collections.defaultdict, '_LEDGER': led}
        exec(compile(ast.Module(body=[fn], type_ignores=[]), 'build_contracts.py', 'exec'), ns)
        return ns['rookie_scale_signing']('x', signed, team)

    def test_the_trade_of_that_day_counts(self):
        moves = [('2026-06-23', 'drafted', 'DRAFT', 'MIN'), ('2026-07-10', 'trade', 'MIN', 'BRK'), ('2026-07-10', 're-sign', 'BRK', 'BRK')]
        self.assertIn('the rookie scale', self.basis(moves, '2026-07-10', 'BKN') or '')

    def test_another_teams_signing_is_still_not_one(self):
        moves = [('2026-06-23', 'drafted', 'DRAFT', 'MIN'), ('2026-07-05', 'lapsed (inferred)', 'MIN', 'POOL'), ('2026-07-10', 'sign', 'POOL', 'BRK')]
        self.assertIsNone(self.basis(moves, '2026-07-10', 'BKN'))


if __name__ == '__main__':
    unittest.main()
