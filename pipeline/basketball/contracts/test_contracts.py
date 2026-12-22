"""test_contracts.py — the contract build's own rules.

    python3 -m unittest test_contracts -v          (from pipeline/basketball/contracts)

The ESPN dead-money rule (espn_dead_money.py) on Kevin Porter Jr., complete.py on every player without a salary that day, and the extension dates (build_tab.extension_signed).
The tests that load build_contracts and build_tab need GM Savant's working files (gm_path.py) and are skipped without them.
"""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(HERE, '..', '..'))
import espn_dead_money  # noqa: E402
from cba_engine import Engine  # noqa: E402
import gm_path  # noqa: E402

try:
    gm_path.out()
    HAVE_GM = True
except SystemExit:
    HAVE_GM = False
SEASON = '2026-27'
ESPN = {'source': 'ESPN', 'value': 5390700, 'url': 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/teams/19/roster'}
BR = {'source': 'Basketball-Reference', 'value': 5390700, 'url': 'https://www.basketball-reference.com/contracts/MIL.html'}


def row(team, hit, sources, dead=False, tag='reported', season=SEASON):
    return {'season': season, 'team': team, 'cap_hit': hit, 'cash': None, 'option': None, 'guarantee': None, 'dead_money': dead,
            'two_way': False, 'verification': tag, 'marker': None, 'sources': copy.deepcopy(sources), 'detail': {}}


def contract(player, nba_id, seasons, events=(), br_id=None):
    return {'player': player, 'nba_id': nba_id, 'br_id': br_id, 'team': seasons[0]['team'], 'events': list(events), 'seasons': seasons}


def porter(orl=None):
    """Kevin Porter Jr. as Basketball-Reference and ESPN listed him on Nov 29, 2026, and the rest of Orlando's payroll
    ($218,125,070 that day: $210,125,070 in contracts and $8,000,000 in dead money)."""
    return [contract('Kevin Porter Jr.', 1629645, [row('MIL', 5390700, [BR], dead=True)], [{'kind': 'waived', 'date': '2026-10-19'}], 'porteke02'),
            contract('Kevin Porter Jr.', 1629645, [orl or row('ORL', 5390700, [ESPN])]),
            contract('the rest of Orlando', 1, [row('ORL', 210125070, [BR], tag='two_source')]),
            contract('Orlando, dead money', 2, [row('ORL', 8000000, [BR], dead=True)])]


class EspnDeadMoney(unittest.TestCase):
    def test_porter_is_not_available_and_listed(self):
        cs = porter()
        found = espn_dead_money.apply(cs)
        self.assertEqual([(f['player'], f['team'], f['espn'], f['owed_by'], f['owed'], f['waived']) for f in found],
                         [('Kevin Porter Jr.', 'ORL', 5390700, 'MIL', 5390700, '2026-10-19')])
        r = cs[1]['seasons'][0]
        self.assertEqual((r['cap_hit'], r['verification'], r['sources'], r['tax_figure']), (None, 'not_available', [], None))
        self.assertEqual(r['detail']['espn_dead_money']['url'], ESPN['url'])
        self.assertEqual(cs[0]['seasons'][0]['cap_hit'], 5390700)                       # Milwaukee still owes it

    def test_orlando_stays_at_the_first_apron(self):
        E = Engine()
        hit = lambda cs: sum(s['cap_hit'] or 0 for c in cs for s in c['seasons'] if s['team'] == 'ORL')
        before, cs = porter(), porter()
        espn_dead_money.apply(cs)
        self.assertEqual((hit(before), E.team_line(SEASON, hit(before)).value), (223515770, 'second apron'))
        self.assertEqual((hit(cs), E.team_line(SEASON, hit(cs)).value), (218125070, 'first apron'))

    def test_a_second_source_for_the_team_is_kept(self):
        cs = porter(row('ORL', 5390700, [ESPN, {**BR, 'url': 'https://www.basketball-reference.com/contracts/ORL.html'}], tag='two_source'))
        self.assertEqual(espn_dead_money.apply(cs), [])
        self.assertEqual(cs[1]['seasons'][0]['cap_hit'], 5390700)

    def test_another_amount_season_or_player_is_kept(self):
        for r, who in ((row('ORL', 2449421, [{**ESPN, 'value': 2449421}]), None),
                       (row('ORL', 5390700, [ESPN], season='2027-28'), None),
                       (row('ORL', 5390700, [ESPN]), 99)):
            cs = porter(r)
            if who:
                cs[1].update(nba_id=who, player='Kevin Porter')
            self.assertEqual(espn_dead_money.apply(cs), [])

    def test_the_same_teams_own_dead_money_and_a_hand_check_are_kept(self):
        self.assertEqual(espn_dead_money.apply(porter(row('MIL', 5390700, [ESPN]))), [])
        self.assertEqual(espn_dead_money.apply(porter(row('ORL', 5390700, [ESPN], tag='hand_checked'))), [])

    @unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
    def test_team_payroll_leaves_it_out(self):
        import build_contracts as B
        cs = porter()
        espn_dead_money.apply(cs)
        t = B.team_payroll(cs)
        # with him listed and no salary, Orlando has no total and no line at all (Adam, Nov 29 2026)
        self.assertEqual((t['ORL']['team_salary'], t['ORL']['team_salary_team_level'], t['ORL']['line'], t['ORL']['vs']), (None, None, 'incomplete', None))
        self.assertEqual((t['ORL']['known_salary'], t['ORL']['missing_cap_hit']), (218125070, ['Kevin Porter Jr.']))
        self.assertTrue(t['MIL']['complete'])
        self.assertEqual(t['MIL']['dead_money'], 5390700)


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class ExtensionSigned(unittest.TestCase):
    U = 'https://www.hoopsrumors.com/{0}/07/{0}-{1}-nba-contract-extension-tracker.html'

    def check(self, want, events, years, tracker):
        import build_tab as T
        self.assertEqual(T.extension_signed(events, {'years': years, 'url': self.U.format(tracker, str(tracker + 1)[2:])}), want)

    def test_an_earlier_extension_is_not_this_one(self):
        self.check(None, [{'kind': 'extension', 'years': 5, 'date': '2021-08-06'}], 4, 2025)             # Gilgeous-Alexander
        self.check(None, [{'kind': 'extension', 'years': 4, 'date': '2022-07-06'}], 2, 2025)             # Booker

    def test_the_tracked_extension_is_found_whatever_the_order(self):
        ev = [{'kind': 'extension', 'date': '2026-10-16'}, {'kind': 'extension', 'years': 4, 'date': '2023-10-10'}]
        self.check('2026-10-16', ev, 2, 2026)                                                           # Pritchard
        self.check('2026-10-16', ev[::-1], 2, 2026)
        self.check('2025-07-14', [{'kind': 'contract', 'years': 3, 'date': '2025-07-14'}, {'kind': 'contract', 'years': 4, 'date': '2023-07-06'}], 3, 2025)

    def test_a_signing_of_another_length_or_no_note_gives_no_date(self):
        self.check(None, [{'kind': 'contract', 'years': 2, 'date': '2026-07-10'}], 4, 2026)
        self.check(None, [], 5, 2026)
        self.check(None, [{'kind': 'extension', 'date': None}], 5, 2026)

import complete as K  # noqa: E402


def mv(d, kind, team, contract=None, source='NBA.com'):
    return {'date': d, 'kind': kind, 'team': team, 'contract': contract, 'source': source}


class Complete(unittest.TestCase):
    """complete.py on the five players with no salary on Nov 29, 2026, and on a source dropping a contract we knew."""
    S = (K.day('2026-10-20'), K.day('2027-04-11'))

    def ctx(self, moves=(), **kw):
        base = {'E': Engine(), 'today': '2026-11-29', 'season_days': self.S, 'moves_fresh': True, 'moves': lambda c: list(moves),
                'yos': lambda c: 4, 'espn_exp': lambda c: None, 'games': lambda t: ['2026-10-30', '2026-11-01', '2026-11-02', '2026-11-27', '2026-11-29', '2026-12-01'],
                'minimum': lambda c: None, 'league': lambda c, t: None, 'two_way_pay': lambda s: 600000, 'answers': {}, 'cba_url': 'https://x/cba.pdf',
                'prev_incomplete': [], 'prev_as_of': '2026-11-25', 'prev_missing': set()}
        return {**base, **kw}

    def blank(self, team, nba_id=7):
        r = row(team, None, [], tag='not_available')
        c = contract('A Player', nba_id, [r])
        return {**c, 'type': 'not stated', 'espn_id': '1'}

    def known(self, team, hit=2125647, nba_id=7):
        r = {**row(team, hit, [{**BR, 'value': hit}]), 'as_of': '2026-11-25'}
        return {**contract('A Player', nba_id, [r], br_id='play01'), 'type': 'veteran'}

    def test_a_ten_day_is_the_cba_minimum(self):                                   # Lovering (MEM), one year of service
        c = self.blank('MEM')
        rep = K.run([c], [], self.ctx([mv('2026-11-27', 'sign', 'MEM', '10-day')], yos=lambda c: 1))
        s = c['seasons'][0]
        self.assertEqual((s['cap_hit'], s['verification'], c.get('ended'), rep['teams']), (125581, 'rule_supported', None, {}))

    def test_a_served_ten_day_still_counts_and_is_kept(self):                      # Wesley (LAC): Oct 29 to Nov 7
        c = self.blank('LAC')
        K.run([c], [], self.ctx([mv('2026-10-29', 'sign', 'LAC', '10-day')]))
        self.assertEqual((c['seasons'][0]['cap_hit'], c['ended']), (140771, '2026-11-07'))
        later = []
        K.run(later, [c], self.ctx([mv('2026-10-29', 'sign', 'LAC', '10-day')]))
        self.assertEqual([x['seasons'][0]['cap_hit'] for x in later], [140771])

    def test_a_ten_day_is_worked_out_again_each_run_so_it_ends(self):
        m, yos = [mv('2026-11-27', 'sign', 'MEM', '10-day')], lambda c: 1
        first = self.blank('MEM')
        K.run([first], [], self.ctx(m, yos=yos))
        listed = [self.blank('MEM')]                                                # ESPN still lists him two weeks later
        rep = K.run(listed, [first], self.ctx(m, yos=yos, today='2026-12-12'))
        self.assertEqual((listed[0]['ended'], listed[0]['seasons'][0]['cap_hit'], rep['carried']), ('2026-12-06', 125581, []))
        gone = []                                                                   # or no one does
        K.run(gone, [first], self.ctx(m, yos=yos, today='2026-12-12'))
        self.assertEqual((gone[0]['ended'], gone[0]['seasons'][0]['cap_hit']), ('2026-12-06', 125581))

    def test_a_ten_day_runs_to_the_third_game(self):
        self.assertEqual(K.ten_day_days('2026-11-01', ['2026-11-02', '2026-11-03', '2026-11-04']), 10)
        self.assertEqual(K.ten_day_days('2026-11-01', ['2026-11-02', '2026-11-09', '2026-11-13']), 13)
        self.assertIsNone(K.ten_day_days('2026-11-01', ['2026-11-02', '2026-11-09']))

    def test_an_exhibit_10_kept_is_the_minimum(self):                              # Bradley: NYK Exhibit 10, claimed by UTA
        m = [mv('2026-09-30', 'sign', 'NYK', 'exhibit-10'), mv('2026-10-15', 'waive', 'NYK'), mv('2026-10-17', 'claim', 'UTA')]
        c = self.blank('UTA')
        K.run([c], [], self.ctx(m, yos=lambda c: 8, espn_exp=lambda c: 9))
        self.assertEqual((c['seasons'][0]['cap_hit'], c['seasons'][0]['cash']), (2449421, None))     # 8 years by our count, 9 by
        c = self.blank('UTA')                                                       # ESPN's: one cap hit, two paychecks
        K.run([c], [], self.ctx(m, yos=lambda c: 8))
        self.assertEqual(c['seasons'][0]['cash'], 3506659)
        c = self.blank('NYK')                                                       # waived before the season: nothing
        self.assertIn('NYK', K.run([c], [], self.ctx(m))['teams'])

    def test_rest_of_season_alone_is_not_a_minimum(self):                          # Porter (ORL)
        c = self.blank('ORL')
        rep = K.run([c], [], self.ctx([mv('2026-11-25', 'sign', 'ORL', 'rest-of-season')], yos=lambda c: 6))
        self.assertIsNone(c['seasons'][0]['cap_hit'])
        e = rep['teams']['ORL'][0]
        self.assertEqual((e['since'], e['days'], rep['status']), ('2026-11-25', 4, 'failure'))
        # a source calling it the minimum settles it: prorated from the signing day (Plumlee, Nov 11: 152 of 174 days)
        K.run([c], [], self.ctx([mv('2026-11-11', 'sign', 'ORL', 'rest-of-season')], yos=lambda c: 6,
                                minimum=lambda c: {'date': '2026-11-11', 'years': 1, 'source': 'Basketball-Reference'}))
        self.assertEqual(c['seasons'][0]['cap_hit'], 2139724)

    def test_service_counts_that_disagree_fill_nothing(self):
        c = self.blank('MEM')
        rep = K.run([c], [], self.ctx([mv('2026-11-27', 'sign', 'MEM', '10-day')], yos=lambda c: 1, espn_exp=lambda c: 0))
        self.assertIsNone(c['seasons'][0]['cap_hit'])
        self.assertEqual(rep['status'], 'warning')                                  # two days: amber, not red

    def test_a_two_way_counts_nothing(self):
        c = self.blank('MEM')
        rep = K.run([c], [], self.ctx([mv('2026-11-05', 'sign', 'MEM', 'two-way')]))
        self.assertEqual((c['seasons'][0]['two_way'], c['seasons'][0]['cap_hit'], rep['teams']), (True, 0, {}))

    def filled(self, team='UTA', hit=2449421):
        """A contract the CBA gave the figure of (Bradley: an Exhibit 10 kept past opening night)."""
        c = self.known(team, hit)
        c['seasons'][0].update(verification='rule_supported', figure_basis='CBA minimum scale', sources=[{'source': '2023 CBA', 'value': hit, 'url': 'https://x'}],
                               detail={'rule_supported': {'evidence': 'Exhibit 10 contract kept past opening night'}})
        return c

    def test_a_figure_the_cba_gave_is_never_carried_once_no_source_lists_him(self):     # Bradley, the night of Nov 30
        on = [mv('2026-10-17', 'claim', 'UTA')]
        for moves in (on, []):
            cs = []
            rep = K.run(cs, [self.filled()], self.ctx(moves, today='2026-11-30'))
            e = rep['teams']['UTA'][0]
            self.assertEqual((cs, rep['carried'], e['kind'], e['short']), ([], [], 'left', 'no longer listed, what he is still owed not yet reported'))
        # the next day NBA.com has the waiver: the same entry, now saying so, and its days still count
        rep = K.run([], [], self.ctx(on + [mv('2026-11-30', 'waive', 'UTA')], today='2026-12-01', prev_incomplete=[e]))
        self.assertEqual([(x['short'], x['days']) for x in rep['teams']['UTA']], [('waived Nov 30, what he is still owed not yet reported', 1)])
        # the waiver already on record
        rep = K.run([], [self.filled()], self.ctx(on + [mv('2026-11-30', 'waive', 'UTA')], today='2026-12-01'))
        self.assertTrue(rep['teams']['UTA'][0]['short'].startswith('waived Nov 30'))
        # claimed or traded: his contract went with him; listed again: worked out again, as before
        for k in ('claim', 'trade'):
            rep = K.run([], [], self.ctx(on + [mv('2026-12-01', k, 'BOS')], today='2026-12-01', prev_incomplete=[dict(e)]))
            self.assertEqual((rep['teams'], len(rep['left'])), ({}, 1))
        listed = [self.blank('UTA')]
        m = [mv('2026-09-30', 'sign', 'NYK', 'exhibit-10')] + on
        K.run(listed, [self.filled()], self.ctx(m, yos=lambda c: 8))
        self.assertEqual(listed[0]['seasons'][0]['cap_hit'], 2449421)

    def test_a_ten_day_no_one_lists_is_worked_out_from_its_signing_or_not_at_all(self):
        p = {**self.filled('MEM', 125581), 'type': '10-day', 'last_day': '2026-12-06'}
        cs = []
        rep = K.run(cs, [p], self.ctx([mv('2026-11-27', 'sign', 'MEM', '10-day')], yos=lambda c: 1, today='2026-12-12'))
        self.assertEqual((cs[0]['seasons'][0]['cap_hit'], cs[0]['ended'], rep['carried'], rep['teams']), (125581, '2026-12-06', [], {}))
        rep = K.run([], [p], self.ctx(today='2026-12-12'))
        self.assertEqual(rep['teams']['MEM'][0]['short'], '10-day contract, what it paid not settled yet')

    def test_a_dropped_contract_is_carried_forward(self):
        for cs in ([], [self.blank('CHI')]):
            rep = K.run(cs, [self.known('CHI')], self.ctx())
            s = cs[0]['seasons'][0]
            self.assertEqual((s['cap_hit'], s['verification'], s['detail']['carried_forward']['last_seen']), (2125647, 'reported', '2026-11-25'))
            self.assertEqual((len(rep['carried']), rep['teams']), (1, {}))
            again = []                                                              # and still says the day it was last really seen
            K.run(again, cs, self.ctx(prev_as_of='2026-11-29', today='2026-12-02'))
            self.assertEqual(again[0]['seasons'][0]['detail']['carried_forward']['last_seen'], '2026-11-25')

    def test_never_carried_once_waived_traded_resigned_or_unknowable(self):        # Robinson (CHI): waived Nov 23
        m = [mv('2026-11-13', 'sign', 'CHI', 'rest-of-season'), mv('2026-11-23', 'waive', 'CHI')]
        for cs in ([], [self.blank('CHI')]):
            rep = K.run(cs, [self.known('CHI')], self.ctx(m))
            self.assertEqual((len(rep['carried']), rep['teams']['CHI'][0]['kind']), (0, 'left'))
        for m in ([mv('2026-11-28', 'trade', 'BOS')], [mv('2026-11-27', 'sign', 'CHI', 'contract')]):
            self.assertEqual(K.run([], [self.known('CHI')], self.ctx(m))['carried'], [])
        self.assertEqual(K.run([], [self.known('CHI')], self.ctx(moves_fresh=False))['carried'], [])

    def test_a_waived_charge_stays_open_until_settled(self):
        e = {'player': 'A Player', 'nba_id': 7, 'br_id': 'play01', 'team': 'CHI', 'kind': 'left', 'reason': 'waived', 'since': '2026-11-29', 'days': 0}
        rep = K.run([], [], self.ctx(prev_incomplete=[e], today='2026-12-02'))
        self.assertEqual((rep['teams']['CHI'][0]['days'], rep['status']), (3, 'failure'))
        dead = contract('A Player', 7, [row('CHI', 168926, [BR], dead=True)], br_id='play01')      # Basketball-Reference lists it
        self.assertEqual(K.run([dead], [], self.ctx(prev_incomplete=[e]))['teams'], {})

    def test_an_entry_under_another_mans_id_goes_once_his_own_salary_is_listed(self):
        # Drew Peterson (CHI) was entered under Darryn Peterson's id on Dec 13, 2026, and kept Chicago incomplete (B452)
        e = {'player': 'A Player', 'nba_id': 99, 'br_id': None, 'team': 'CHI', 'kind': 'left', 'reason': 'now with UTA', 'short': 'waived Jul 1'}
        now = self.known('CHI', nba_id=7)
        self.assertEqual(K.run([now], [], self.ctx(prev_incomplete=[dict(e)]))['teams'], {})
        self.assertEqual(list(K.run([], [], self.ctx(prev_incomplete=[dict(e)]))['teams']), ['CHI'])
        a = {'CHI|play01': {'figure': 168926, 'reference': 'a report', 'url': 'https://x', 'dead_money': True}}
        cs = [{**self.blank('CHI'), 'br_id': 'play01'}]                                             # or Adam answers
        self.assertEqual(K.run(cs, [], self.ctx([mv('2026-11-23', 'waive', 'CHI')], answers=a))['teams'], {})
        self.assertEqual((cs[0]['seasons'][0]['verification'], cs[0]['seasons'][0]['dead_money']), ('hand_checked', True))

    def test_the_league_list_comes_first(self):
        c = self.blank('SAC')
        K.run([c], [self.known('SAC')], self.ctx(league=lambda c, t: {'source': 'Basketball-Reference', 'value': 1970799, 'url': 'https://x'}))
        self.assertEqual((c['seasons'][0]['cap_hit'], c['seasons'][0]['verification']), (1970799, 'reported'))

    def test_the_dead_money_guard_is_not_undone(self):
        cs = porter()
        for c in cs:
            c.update(type='not stated', espn_id='1')
            for s in c['seasons']:
                s['as_of'] = '2026-11-29'
        espn_dead_money.apply(cs)
        K.run(cs, [], self.ctx([mv('2026-11-25', 'sign', 'ORL', 'rest-of-season')], yos=lambda c: 6))
        self.assertIsNone(cs[1]['seasons'][0]['cap_hit'])


class Waivers(unittest.TestCase):
    """A standard deal waived after opening night that no source lists (Dalen Terry, OKC: signed Nov 4, waived Nov 8)."""
    T = [mv('2026-10-17', 'waive', 'GSW'), mv('2026-11-04', 'sign', 'OKC', 'rest-of-season'), mv('2026-11-08', 'waive', 'OKC')]

    def test_terry_is_found_and_a_camp_cut_is_not(self):
        self.assertEqual(K.unlisted_waivers(self.T, '2026-10-20'), [{'team': 'OKC', 'date': '2026-11-08', 'contract': 'rest-of-season', 'signed': '2026-11-04'}])

    def test_two_ways_ten_days_claims_and_returns_are_left_out(self):
        for c in ('two-way', '10-day', 'exhibit-10'):
            self.assertEqual(K.unlisted_waivers([mv('2026-10-21', 'sign', 'OKC', c), mv('2026-11-08', 'waive', 'OKC')], '2026-10-20'), [])
        self.assertEqual(K.unlisted_waivers(self.T + [mv('2026-11-10', 'claim', 'UTA')], '2026-10-20'), [])
        self.assertEqual(K.unlisted_waivers(self.T + [mv('2026-11-12', 'sign', 'OKC', 'contract')], '2026-10-20'), [])

    def test_his_team_is_incomplete_from_the_day_he_was_waived_until_a_source_or_adam_says(self):
        c = Complete()
        w = [{'player': 'Dalen Terry', 'nba_id': 9, 'br_id': 'terryda01', **K.unlisted_waivers(self.T, '2026-10-20')[0]}]
        e = K.run([], [], c.ctx(waivers=w))['teams']['OKC'][0]
        self.assertEqual((e['since'], e['days'], e['short']), ('2026-11-08', 21, 'waived Nov 8, what he is still owed not yet reported'))
        dead = contract('Dalen Terry', 9, [row('OKC', 68000, [BR], dead=True)], br_id='terryda01')
        self.assertEqual(K.run([dead], [], c.ctx(waivers=w))['teams'], {})
        cs = []
        a = {'OKC|terryda01': {'figure': 68000, 'reference': 'a report', 'url': 'https://x'}}
        self.assertEqual(K.run(cs, [], c.ctx(waivers=w, answers=a))['teams'], {})
        self.assertEqual((cs[0]['seasons'][0]['cap_hit'], cs[0]['seasons'][0]['dead_money']), (68000, True))


@unittest.skipUnless(HAVE_GM, "GM Savant's working files are not on this machine")
class AtLeast(unittest.TestCase):
    """With a salary to come a sentence stands only if it holds at the floor and at anything above it."""
    def said(self, floor, salary=10_000_000):
        import build_tab as T
        line = {'team': 'ORL', 'team_name': 'Orlando Magic', 'incomplete': True, 'at_least': floor, 'hard_cap': None,
                'at_least_line': Engine().team_line(SEASON, floor).value, 'missing': [{'player': 'x'}]}
        return T.apron_sentences({'events': [], 'type': 'veteran', 'seasons': []}, salary, line)

    def test_what_the_floor_settles_is_said_and_the_rest_waits_in_one_line(self):
        out = self.said(218125070)                              # over the first apron whatever Porter makes; the second is open
        text = ' '.join(x['text'] for x in out)
        self.assertIn('no more than he earns', text)
        self.assertIn('over the tax line', text)
        self.assertEqual([x['text'] for x in out if x.get('pending')], ["Not settled yet: whether his salary can be combined with others in a trade."])
        out = self.said(164314297)                              # $646,703 under the cap
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0]['pending'] and 'against the cap' in out[0]['text'])
        self.assertNotIn('Not settled', ' '.join(x['text'] for x in self.said(230000000)))


class Moves(unittest.TestCase):
    def test_two_sources_of_one_move_are_one(self):
        m = K.merge_moves([mv('2026-11-23', 'sign', 'SAC', 'rest-of-season')], [mv('2026-11-23', 'sign', 'SAC', 'contract', 'Basketball-Reference')])
        self.assertEqual([(x['contract'], x['source']) for x in m], [('rest-of-season', 'NBA.com and Basketball-Reference')])

    def test_waived_then_signed_back(self):
        m = [mv('2026-10-17', 'waive', 'CHI'), mv('2026-11-13', 'sign', 'CHI', 'rest-of-season')]
        self.assertEqual(K.standing(m, 'CHI')['status'], 'on')
        self.assertEqual(K.standing(m + [mv('2026-11-23', 'waive', 'CHI')], 'CHI')['status'], 'left')
        self.assertEqual(K.standing([mv('2026-11-23', 'trade', 'BOS')], 'CHI')['status'], 'left')



import datetime as dt  # noqa: E402
import json  # noqa: E402
import plistlib  # noqa: E402
import schedule as S  # noqa: E402

at = dt.datetime.fromisoformat


class Schedule(unittest.TestCase):
    def test_once_a_night_whatever_wakes_it(self):
        self.assertEqual(S.decide(at('2026-12-01T22:40:05'), '2026-11-30T22:48:44')[0], S.RUN)
        for t in ('2026-12-02T00:40', '2026-12-02T09:40', '2026-12-02T18:40', '2026-12-02T22:39'):
            self.assertEqual(S.decide(at(t), '2026-12-01T22:55:00')[0], S.NOT_DUE, t)
        last, ran = '2026-12-01T22:55:00', []
        for k in range(1, 8):                                                       # and it stays at 10:40, never earlier
            for h in (0, 3, 6, 9, 12, 15, 18, 22):
                t = dt.datetime(2026, 12, 1 + k, h, 40)
                if S.decide(t, last)[0] == S.RUN:
                    ran.append(t.strftime('%H:%M'))
                    last = (t + dt.timedelta(minutes=15)).isoformat()
        self.assertEqual(ran, ['22:40'] * 7)

    def test_a_night_slept_through_runs_late_or_waits(self):
        missed = '2026-12-01T22:55:00'                                              # Dec 2 was missed
        for t, what in (('2026-12-02T23:30', S.RUN), ('2026-12-03T08:00', S.RUN), ('2026-12-03T10:40', S.RUN),
                        ('2026-12-03T10:41', S.WAIT), ('2026-12-03T20:00', S.WAIT), ('2026-12-03T22:40', S.RUN)):
            self.assertEqual(S.decide(at(t), missed)[0], what, t)
        self.assertEqual(S.decide(at('2026-12-03T22:40'), '2026-12-03T08:20:00')[0], S.RUN)     # a late run never skips the next night
        self.assertEqual(S.decide(at('2026-12-03T09:40'), '2026-12-03T08:20:00')[0], S.NOT_DUE)

    def test_the_busy_windows_run_every_three_hours_and_end(self):
        self.assertEqual([len(S.slots(dt.date(2027, 2, d))) for d in (3, 4, 11, 12)], [1, 8, 8, 1])
        self.assertEqual([len(S.slots(dt.date(2027, *x))) for x in ((6, 29), (6, 30), (7, 10), (7, 11))], [1, 8, 8, 1])
        self.assertEqual(S.decide(at('2027-02-05T09:40'), '2027-02-05T06:55:00')[0], S.RUN)
        self.assertEqual(S.decide(at('2027-02-05T11:30'), '2027-02-05T06:55:00')[0], S.WAIT)    # the next is an hour off
        self.assertTrue(all('22:40' in [x.strftime('%H:%M') for x in S.slots(dt.date(2027, 2, d))] for d in range(1, 15)))

    def test_windows_are_dated_and_sourced_and_the_draft_waits_for_the_league(self):
        for w in S.CONFIG['windows']:
            self.assertTrue(w['source'].startswith('https://') and w['note'], w['name'])
            self.assertEqual(bool(w['start']), bool(w['end']), w['name'])
            if w['start']:
                self.assertLessEqual(dt.date.fromisoformat(w['start']), dt.date.fromisoformat(w['end']))
        d = json.load(open(os.path.join(HERE, 'data', 'calendar_2026_27.json')))['trade_deadline']['date']
        w = S.CONFIG['windows'][0]
        self.assertEqual((w['end'], (dt.date.fromisoformat(w['end']) - dt.date.fromisoformat(w['start'])).days), (d, 7))
        none = {**S.CONFIG, 'windows': [{**x, 'start': None, 'end': None} if x['name'] == 'the draft' else x for x in S.CONFIG['windows']]}
        self.assertEqual((S.unset(dt.date(2027, 4, 14), none), S.unset(dt.date(2027, 4, 15), none)), ([], ['the draft']))

    def test_every_time_is_clear_of_the_other_mac_jobs(self):
        m = lambda t: int(t[:2]) * 60 + int(t[3:])
        for t in S.CONFIG['extra_times'] + [S.CONFIG['nightly']]:
            for o in S.CONFIG['other_jobs']:
                for x in o['times']:
                    before, after = m(t) + S.CONFIG['run_minutes'] <= m(x), m(x) + o['minutes'] <= m(t)
                    self.assertTrue(before or after, f"{t} against {o['job']} {x}")

    def test_the_plist_wakes_at_the_same_times(self):
        p = plistlib.load(open(os.path.join(HERE, 'launchd', 'com.wcehoops.contracts-refresh.plist'), 'rb'))
        got = sorted('%02d:%02d' % (x['Hour'], x['Minute']) for x in p['StartCalendarInterval'])
        self.assertEqual(got, sorted(S.CONFIG['extra_times'] + [S.CONFIG['nightly']]))
        self.assertFalse(p['RunAtLoad'])


if __name__ == '__main__':
    unittest.main()
