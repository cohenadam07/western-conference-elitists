"""Who a draft pick was made for (B550), empty front offices and last-seen days (B549). Offline: the functions are read from the source, so no
GM state is needed.

    python3 -W ignore pipeline/basketball/gm/tests_draft_rights.py
"""
import ast
import copy
import datetime as dt
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('GM_ASOF', '2026-12-20')
import credit as CR          # noqa: E402
import facts                 # noqa: E402
import ledger as L           # noqa: E402
import tenures as T          # noqa: E402
from tests_bug_squash_4 import tenure          # noqa: E402

SRC = open(os.path.join(HERE, 'grade.py')).read()
OUTSIDE = {'POOL', 'DRAFT', 'OPENING', 'RETIRED'}


def rights(events, opener='2019-10-22'):
    """grade.rights_chain on a made-up ledger of one player: events are (date, kind, from, to)."""
    want = {'made_with_the_draft', 'rights_chain'}
    body = [n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name in want
            or isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'DEAL_DAYS']
    ev = [(d, i, {'date': d, 'kind': k, 'from': f, 'to': t}) for i, (d, k, f, t) in enumerate(events)]
    ns = {'dt': dt, 'EV': {'player:x': ev}, 'NON_TEAM': OUTSIDE, 'season_opener_after': lambda d: opener}
    exec(compile(ast.Module(body=body, type_ignores=[]), 'grade.py', 'exec'), ns)
    return ns['rights_chain']('player:x', events[0][0], events[0][3])


class DraftRights(unittest.TestCase):
    DAY = ('2019-06-20', 'drafted', 'DRAFT', 'AAA')

    def test_a_deal_made_with_the_draft_moves_the_pick(self):
        self.assertEqual(rights([self.DAY, ('2019-07-06', 'trade', 'AAA', 'BBB'), ('2019-07-07', 'trade', 'BBB', 'CCC')]), ('CCC', False, None))

    def test_a_trade_weeks_later_does_not(self):
        # Minnesota was credited with drafting Andrew Wiggins (Cleveland's pick, traded August 23, 2014)
        self.assertEqual(rights([self.DAY, ('2019-08-23', 'trade', 'AAA', 'BBB')]), ('AAA', False, 1))
        self.assertEqual(rights([self.DAY, ('2019-06-20', 'trade', 'AAA', 'BBB'), ('2019-08-01', 'trade', 'BBB', 'CCC')]), ('BBB', False, 2))

    def test_after_the_opener_nothing_counts(self):
        self.assertEqual(rights([self.DAY, ('2019-12-15', 'trade', 'AAA', 'BBB')]), ('AAA', False, None))

    def test_rights_given_up_end_the_chain(self):
        self.assertEqual(rights([self.DAY, ('2019-07-01', 'lapsed (inferred)', 'AAA', 'POOL'), ('2019-07-05', 'sign', 'POOL', 'BBB')]), ('AAA', False, None))

    def test_two_deals_of_one_day_filed_in_the_wrong_order(self):
        # Brandon Boston Jr., Memphis to New Orleans to the Clippers, August 7, 2021
        got = rights([self.DAY, ('2019-07-07', 'repair', 'AAA', 'BBB'), ('2019-07-07', 'trade', 'BBB', 'CCC'), ('2019-07-07', 'repair', 'CCC', 'AAA'),
                      ('2019-07-07', 'trade', 'AAA', 'BBB')])
        self.assertEqual(got, ('CCC', False, None))

    def test_every_listed_deal_has_a_source(self):
        for (aid, day, team), (with_draft, source, says) in facts.RIGHTS_DEALS.items():
            self.assertTrue(aid.startswith('player:') and dt.date.fromisoformat(day) and len(team) == 3 and source.startswith('https://') and says)
            self.assertIsInstance(with_draft, bool)


class TradeThenSignature(unittest.TestCase):
    """De'Andre Hunter signed with Atlanta the day New Orleans' trade of his rights went through. The signing was booked first, so his rights
    read as given up the day before and New Orleans kept the pick's grade."""

    def order(self, first, then):
        rows = [('2019-07-07', 2, n, p) for n, p in enumerate((first, then))]
        return [p['kind'] for _, _, _, p in L.same_day_order(rows)]

    SIGN = {'kind': 'sign', 'to': 'ATL', 'players': [{'id': 'x'}], 'date': '2019-07-07'}

    def test_the_trade_comes_first(self):
        trade = {'kind': 'trade', 'date': '2019-07-07', 'legs': [{'from': 'NOP', 'to': 'ATL', 'items': [{'kind': 'player', 'id': 'x'}]}]}
        self.assertEqual(self.order(self.SIGN, trade), ['trade', 'sign'])

    def test_a_sign_and_trade_keeps_its_order(self):
        out = {'kind': 'trade', 'date': '2019-07-07', 'legs': [{'from': 'ATL', 'to': 'BOS', 'items': [{'kind': 'player', 'id': 'x'}]}]}
        self.assertEqual(self.order(self.SIGN, out), ['sign', 'trade'])

    def test_a_player_outranks_an_unnamed_pick(self):
        # each deal seemed to wait for the other: one hands on the man, the other "a 2022 second"
        man, second = {'kind': 'player', 'id': 'b'}, {'kind': 'pick', 'year': 2022, 'round': 2}
        on = {'kind': 'trade', 'date': '2021-08-07', 'n': 'on', 'legs': [{'from': 'NOP', 'to': 'LAC', 'items': [man]}, {'from': 'LAC', 'to': 'NOP', 'items': [second]}]}
        first = {'kind': 'trade', 'date': '2021-08-07', 'n': 'first', 'legs': [{'from': 'MEM', 'to': 'NOP', 'items': [man]}, {'from': 'NOP', 'to': 'MEM', 'items': [second]}]}
        for rows in ([on, first], [first, on]):
            got = [p['n'] for _, _, _, p in L.same_day_order([('2021-08-07', 2, n, p) for n, p in enumerate(rows)])]
            self.assertEqual(got, ['first', 'on'])

    def test_a_signing_does_not_wait_for_a_waiver(self):
        waived = {'kind': 'waive', 'date': '2019-07-07', 'from': 'ATL', 'players': [{'id': 'x'}]}
        self.assertEqual(self.order(self.SIGN, waived), ['sign', 'waive'])


class EmptyOffice(unittest.TestCase):
    GAP = [{'team': 'ZZP', 'from': '2010-07-01', 'to': '2010-07-19', 'source': 'https://example.com', 'says': 'nobody yet'}]

    def heads(self):
        return [tenure('Kerr', 'ZZP', '2007-06-06', 'day', '2010-06-30', 'day'), tenure('Babby', 'ZZP', '2010-07-20', 'day', '2013-04-22', 'day')]

    def who(self, ts, day, vacant):
        s = next(s for s in CR.segments_for('ZZP', ts, vacant=vacant) if s['from'] <= day <= s['to'])
        return [p['person'] for p in s['people']], s

    def test_moves_in_a_sourced_gap_are_nobodys(self):
        ts = self.heads()
        CR.date_handovers(ts, vacant=self.GAP)
        people, s = self.who(ts, '2010-07-05', self.GAP)
        self.assertEqual(people, [])
        self.assertTrue(s['vacancy'] and s['source'])
        self.assertEqual(self.who(ts, '2010-06-30', self.GAP)[0], ['Kerr'])
        self.assertEqual(self.who(ts, '2010-07-20', self.GAP)[0], ['Babby'])

    def test_a_man_still_in_a_job_does_not_start_the_next(self):
        # Geoff Petrie: Portland until he resigned in May 1994, then Sacramento, whose last man has no dated end. The order the teams come in is no matter
        por = [{'team': 'ZZP', 'from': '1994-05-19', 'to': '1994-07-12', 'source': 'https://example.com', 'says': 'resigned'}]
        jobs = [tenure('Reynolds', 'ZZS', '1989-12-19', 'day', '1994-04-24', 'offseason', ew=['1994-04-24', '1994-11-04']),
                tenure('Petrie', 'ZZS', '1994-11-04', 'offseason', '2013-06-17', 'day', sw=['1994-04-25', '1994-11-04']),
                tenure('Petrie', 'ZZP', '1992-04-19', 'day', '1994-05-05', 'offseason', ew=['1994-05-05', '1994-11-04']),
                tenure('Whitsitt', 'ZZP', '1994-07-13', 'day', '2003-06-30', 'day')]
        for ts in (copy.deepcopy(jobs), copy.deepcopy(jobs[2:] + jobs[:2])):
            CR.date_handovers(ts, vacant=por)
            by = {(t['person'], t['team']): t for t in ts}
            self.assertEqual(by[('Petrie', 'ZZP')]['end'], '1994-05-18')
            self.assertEqual((by[('Reynolds', 'ZZS')]['end'], by[('Petrie', 'ZZS')]['start']), ('1994-05-18', '1994-05-19'))

    def test_a_vacancy_waits_for_the_man_who_fills_it(self):
        # John Nash: in Philadelphia to June 17, 1990, in Washington from the 18th. The days since Bob Ferry left on the 12th are nobody's
        ts = [tenure('Ferry', 'ZZW', '1979-07-01', 'day', '1990-06-12', 'day'), tenure('Nash', 'ZZW', '1990-06-18', 'day', '1996-04-30', 'day'),
              tenure('Nash', 'ZZP', '1986-06-18', 'day', '1990-06-17', 'day')]
        CR.date_handovers(ts, vacant=[])
        self.assertEqual((ts[1]['start'], ts[1]['start_precision']), ('1990-06-18', 'day'))
        gap = next(s for s in CR.segments_for('ZZW', ts, vacant=[]) if s['from'] <= '1990-06-14' <= s['to'])
        self.assertEqual((gap['people'], gap['vacancy']), ([], True))

    def test_only_the_days_filled_in_are_flagged(self):
        # Bob Myers: his last seven weeks are an estimate, not the eleven years before them
        ts = [tenure('Myers', 'ZZG', '2012-04-24', 'day', '2023-05-28', 'offseason', ew=['2023-05-28', '2023-05-28']), tenure('Dunleavy', 'ZZG', '2023-06-16', 'day', None, 'active')]
        CR.date_handovers(ts, vacant=[])
        flags = {s['from']: s.get('flag') for s in CR.segments_for('ZZG', ts, vacant=[]) if s['people'][0]['person'] == 'Myers'}
        self.assertEqual(flags, {'2012-04-24': None, '2023-05-29': 'handover date estimated'})

    def test_the_listed_gaps_have_sources_and_fall_in_the_offseason(self):
        for v in facts.VACANT:
            self.assertTrue(v['source'].startswith('https://') and v['says'] and '04-15' < v['from'][5:] <= v['to'][5:] < '10-01', v)

    def test_a_last_seen_day_moves_an_undated_end(self):
        t = tenure('Pat Williams', 'PHI', '1980-10-10', 'game', '1986-04-13', 'offseason', ew=['1986-04-13', '1986-10-30'])
        T.apply_dates(t)
        self.assertGreaterEqual(t['end'], '1986-06-17')          # the day he dealt for Hinson and Robinson's trade partners


if __name__ == '__main__':
    unittest.main(verbosity=1)
