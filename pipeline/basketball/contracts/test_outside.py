"""test_outside.py — the nightly Fanspo check (B449) and the runs a trade or signing starts (B454).

    python3 test_outside.py"""
import datetime as dt
import json
import os
import unittest
from unittest import mock

import moves as M
import outside_check as O

HERE = os.path.dirname(os.path.abspath(__file__))
S = '2026-27'


def page(players, rows=''):
    state = {f'nba_TeamPayrollPlayer:{i}': {'playerId': str(p), 'capHit': v, 'payrollType': t} for i, (p, v, t) in enumerate(players)}
    data = json.dumps({'props': {'pageProps': {'apolloState': state}}})
    return f'<script id="__NEXT_DATA__" type="application/json">{data}</script><table>{rows}</table>'


def row(pid, *later):
    cells = ''.join(f'<td class="x"><span>{v}</span></td>' for v in ('name', 'how', 'strip', 'now') + later)
    return f'<tr data-testid="payroll-row-{pid}" class="r">{cells}</tr>'


def contract(pid, amounts, team='CHA', br='x', dead=False):
    return {'player': f'P{pid}', 'nba_id': pid, 'br_id': br, 'seasons': [
        {'season': f'{2026 + k}-{27 + k}', 'team': team, 'cap_hit': v, 'dead_money': dead, 'two_way': False} for k, v in enumerate(amounts)]}


class Reading(unittest.TestCase):
    def test_this_season_to_the_dollar_and_later_ones_as_shown(self):
        got = O.parse(page([(1, 26_811_594, 'activeRoster'), (2, 678_882, 'twoWay'), (3, 5_000_000, 'deadCap')],
                           row(1, '$24.7M', '$22.5M<b>PO</b>', '—')), S)
        self.assertEqual(got, {(1, False): {S: (26_811_594, True), '2027-28': (24_700_000, False), '2028-29': (22_500_000, False)},
                               (3, True): {S: (5_000_000, True)}})

    def test_a_page_that_is_not_the_payroll_is_not_read(self):
        with self.assertRaises(O.Empty):
            O.parse('<html>Just a moment...</html>', S)
        self.assertEqual(O.parse(page([]), S), {})

    def test_a_cap_hold_is_not_dead_money(self):
        got = O.parse(page([(1, 2_449_421, 'capHold'), (2, 1_792_640, 'restOfSeason')]), S)
        self.assertEqual(got, {(2, False): {S: (1_792_640, True)}})

    def test_a_refusal_ends_the_check(self):
        err = O.urllib.error.HTTPError('u', 403, 'no', {}, None)
        with mock.patch.object(O.urllib.request, 'urlopen', side_effect=err) as u, self.assertRaises(O.NotChecked):
            O.read('CHA', '/nonexistent', 1)
        self.assertEqual(u.call_count, 1)                # a refusal is not asked again


class Comparing(unittest.TestCase):
    THEIRS = {'CHA': {(1, False): {S: (26_811_594, True), '2027-28': (24_700_000, False)}}}

    def rep(self, amounts, last=None, known=(), day='2026-12-22'):
        return O.with_history(O.compare([contract(1, amounts)], self.THEIRS, S), last, {'gaps': list(known)}, day)

    def test_the_same_contract(self):
        r = self.rep([26_811_594, 24_666_667])
        self.assertEqual((r['same'], r['compared'], r['gaps'], r['same_split'], r['open']), (2, 2, [], ['x'], []))
        self.assertEqual(O.light(r)[0], 'success')

    def test_a_guessed_split_turns_the_light_amber(self):
        r = self.rep([22_839_506, 24_666_667])
        self.assertEqual((r['same_split'], r['open']), ([], ['P1']))
        self.assertEqual(O.light(r)[0], 'warning')
        self.assertEqual((r['gaps'][0]['we_are'], r['gaps'][0]['apart']), ('lower', 'over 5%'))

    def test_their_figure_is_never_kept(self):
        self.assertNotIn('26811594', json.dumps(self.rep([22_839_506, 24_666_667])))
        self.assertNotIn('24700000', json.dumps(self.rep([22_839_506, 20_000_000])))

    def test_an_explanation_holds_only_for_the_figure_it_explains(self):
        k = {'nba_id': 1, 'ours': {S: 22_839_506}, 'why': 'a reason', 'state': 'waiting for a published figure'}
        self.assertEqual(self.rep([22_839_506, 24_666_667], known=[k])['open'], [])
        self.assertEqual(self.rep([22_000_000, 24_666_667], known=[k])['open'], ['P1'])

    def test_how_long_a_gap_has_been_open(self):
        a = self.rep([22_839_506, 24_666_667])
        self.assertEqual(self.rep([22_839_506, 24_666_667], last=a, day='2026-12-30')['gaps'][0]['since'], '2026-12-22')
        self.assertEqual(self.rep([22_000_000, 24_666_667], last=a, day='2026-12-30')['gaps'][0]['since'], '2026-12-30')

    def test_a_team_not_read_keeps_its_gaps(self):
        a = self.rep([22_839_506, 24_666_667])
        r = O.with_history(O.carry({**O.compare([contract(1, [22_839_506])], {}, S), 'teams_not_read': ['CHA']}, a), a, {'gaps': []}, '2026-12-30')
        self.assertEqual((r['open'], r['gaps'][0]['since']), (['P1'], '2026-12-22'))

    def test_a_player_we_do_not_have(self):
        r = O.compare([], self.THEIRS, S)
        self.assertEqual([(x['nba_id'], x['season']) for x in r['not_on_ours']], [(1, S), (1, '2027-28')])

    def test_a_season_our_deal_stops_short_of(self):
        r = self.rep([26_811_594])
        self.assertEqual(([x['season'] for x in r['not_on_ours']], r['open']), (['2027-28'], ['P1']))

    def test_a_player_only_we_list(self):                 # Nicolas Batum's option, turned down in June, was on our Clippers
        cs = [contract(1, [26_811_594, 24_666_667]), contract(2, [5_881_680], br='y')]
        r = O.with_history(O.compare(cs, self.THEIRS, S), None, {'gaps': []}, '2026-12-22')
        self.assertEqual(([x['player'] for x in r['only_on_ours']], r['open']), (['P2'], ['P2']))
        k = {'gaps': [], 'listed': [{'nba_id': 2, 'team': 'CHA', 'season': S, 'why': 'a reason'}]}
        self.assertEqual(O.with_history(O.compare(cs, self.THEIRS, S), None, k, '2026-12-22')['open'], [])

    def test_a_10_day_that_ended_is_compared_whichever_list_it_is_on(self):
        their = {'CHA': {(1, True): {S: (150_000, True)}}}
        r = O.compare([contract(1, [150_000])], their, S)
        self.assertEqual((r['same'], r['compared'], r['only_on_ours'], r['not_on_ours']), (1, 1, [], []))

    def test_a_split_we_call_an_estimate_is_already_answered(self):
        c = contract(1, [22_839_506, 24_666_667])
        c['seasons'][0]['detail'] = {'split_estimated': True}
        r = O.with_history(O.compare([c], self.THEIRS, S), None, {'gaps': []}, '2026-12-22')
        self.assertEqual((r['open'], r['gaps'][0]['state'], O.light(r)[0]), ([], 'estimate', 'success'))


class Moves(unittest.TestCase):
    TODAY = dt.date(2026, 12, 22)

    def tx(self, *items):
        return {'transactions': [{'date': f'{d}T08:00Z', 'team': {'abbreviation': 'LAC'}, 'description': t} for d, t in items]}

    def test_only_what_changes_a_contract(self):
        got = M.lines(self.tx(('2026-12-21', 'Signed G A B to a 10-day contract. Waived F C D.'), ('2026-12-21', 'Named X Y head coach.'),
                              ('2026-12-20', 'Signed head coach X Y to an extension.'), ('2026-11-01', 'Waived F Old One.')), self.TODAY)
        self.assertEqual(got, {'2026-12-21|LAC|Signed G A B to a 10-day contract', '2026-12-21|LAC|Waived F C D'})

    def test_a_new_trade_starts_a_run_and_an_old_one_does_not(self):
        old, new = ('2026-12-20', 'Waived F C D.'), ('2026-12-22', 'Acquired F A G from Denver.')
        last = {'moves_seen': sorted(M.lines(self.tx(old), self.TODAY))}
        self.assertEqual(M.since_last(last, self.TODAY, lambda y: self.tx(old)), [])
        self.assertEqual(M.since_last(last, self.TODAY, lambda y: self.tx(new, old)), ['2026-12-22|LAC|Acquired F A G from Denver'])

    def test_no_list_or_no_page_starts_nothing(self):
        def down(y):
            raise OSError('down')
        self.assertEqual(M.since_last({}, self.TODAY, lambda y: self.tx(('2026-12-22', 'Waived F C D.'))), [])
        self.assertEqual(M.since_last({'moves_seen': []}, self.TODAY, down), [])

    def test_the_refresh_reads_new_pages(self):
        with open(os.path.join(HERE, 'refresh.py')) as f:
            src = f.read()
        self.assertLessEqual(float(src.split("PAGE_AGE_H = '")[1].split("'")[0]), 2.5)      # under the three hours between wakes


if __name__ == '__main__':
    unittest.main()
