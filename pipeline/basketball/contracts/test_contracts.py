"""test_contracts.py — the contract build's own rules.

    python3 -m unittest test_contracts -v          (from pipeline/basketball/contracts)

The ESPN dead-money rule (espn_dead_money.py) on Kevin Porter Jr., and the extension dates (build_tab.extension_signed).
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
        self.assertEqual((t['ORL']['team_salary'], t['ORL']['team_salary_team_level'], t['ORL']['line']), (218125070, 218125070, 'first apron'))
        self.assertEqual(t['ORL']['missing_cap_hit'], ['Kevin Porter Jr.'])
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


if __name__ == '__main__':
    unittest.main()
