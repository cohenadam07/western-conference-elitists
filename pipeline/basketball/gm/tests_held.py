"""Tests for the second-source step (gm_update.second_source) and Basketball-Reference's blank lines (ledger.blank_line),
on the exact lines held from Dec 1 to Dec 9, 2026 (B71). Each fails on the code before the fix: there was no
second_source, a head-coach line could never be confirmed, and a blank line could never be confirmed or kept out.

    python3 -W ignore pipeline/basketball/gm/tests_held.py
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import ledger                      # noqa: E402
from gm_update import second_source   # noqa: E402

BR = 'https://www.basketball-reference.com/leagues/NBA_2027_transactions.html'
# The three lines as Basketball-Reference published them (the page saved Dec 9 2026 14:25), with the fields
# pagefacts.tx_rows_from_page takes from them: no names and no teams (it reads neither a /coaches/ link nor a team
# link carrying data-attr-from/to).
TRADE = {'season_end': 2027, 'date': '2026-12-03', 'approx': False, 'n': 0, 'source': BR, 'names': [], 'teams': [],
         'html': 'The  traded  to the  for .  2032 2nd-rd pick is a swap 2033 2nd-rd pick is NOP own Phoenix received a trade exception',
         'text': 'The traded to the for . 2032 2nd-rd pick is a swap 2033 2nd-rd pick is NOP own Phoenix received a trade exception'}
FIRED = {'season_end': 2027, 'date': '2026-11-28', 'approx': False, 'n': 0, 'source': BR, 'names': [], 'teams': [],
         'html': 'The <a data-attr-from="WAS" href="/teams/WAS/2027.html">Washington Wizards</a> fired <a href="/coaches/keefebr01c.html">Brian Keefe</a> as Head Coach.',
         'text': 'The Washington Wizards fired Brian Keefe as Head Coach.'}
HIRED = {'season_end': 2027, 'date': '2026-11-28', 'approx': False, 'n': 1, 'source': BR, 'names': [], 'teams': [],
         'html': 'The <a data-attr-to="WAS" href="/teams/WAS/2027.html">Washington Wizards</a> hired <a href="/coaches/caporad99c.html">Adam Caporn</a> as Head Coach. Interim',
         'text': 'The Washington Wizards hired Adam Caporn as Head Coach. Interim'}
PRESS = [{'agreed': '2026-12-03', 'official': '2026-12-03', 'completes_br': '2026-12-03', 'legs': [], 'sources': ['x'], 'says': 'x'}]
MOVES = [('2026-11-28', 'WAS', 'keefebr01c', 'fired', 'u', 'n'), ('2026-11-28', 'WAS', 'caporad99c', 'interim', 'u', 'n')]


def facts_row(p):
    """The same line as the cloud reads it: parsed facts carry no markup."""
    return {k: v for k, v in p.items() if k != 'html'}


class BlankLine(unittest.TestCase):
    def test_the_dec_3_line_is_blank(self):
        self.assertTrue(ledger.blank_line(TRADE['text']))
        self.assertTrue(ledger.blank_line(TRADE['html']))             # before the spaces are collapsed too

    def test_whole_lines_are_not(self):
        for t in ['The Utah Jazz signed Cam Thomas.', FIRED['text'], HIRED['text'],
                  'The Phoenix Suns traded Jalen Green and cash to the New Orleans Pelicans for Dejounte Murray.',
                  'The Sacramento Kings waived Mason Plumlee.', 'The Boston Celtics claimed Jordan Walsh off waivers from the Hawks.']:
            self.assertFalse(ledger.blank_line(t), t)

    def test_only_a_line_with_every_name_missing(self):
        # missing only the team, it still names the player and confirms by him (2023-09-28, 2025-04-10 on the page)
        for t in ['The waived Devin Cannady.', 'The converted Jericho Sims from a two-way contract to a regular contract.',
                  'The signed Jamal Cain to an Exhibit 10 contract.']:
            self.assertFalse(ledger.blank_line(t), t)
        for t in ['The traded and to the for and . Atlanta received a trade exception Charlotte received a trade exception',
                  'The traded to the for . Trade rescinded December 1, 1980']:
            self.assertTrue(ledger.blank_line(t), t)

    def test_it_stays_in_the_paragraphs(self):
        # a transaction's id is its place in the paragraphs: the build keeps every one (blank lines book nothing)
        parsed = ledger.parse(TRADE)
        self.assertEqual(parsed['legs'], [])
        import inspect
        self.assertIn("P = [parse(p) for p in paragraphs()]", inspect.getsource(ledger.build))


class SecondSource(unittest.TestCase):
    def test_blank_line_waits_for_a_hand_entry(self):
        self.assertIsNone(second_source(TRADE, [], [], [], [], []))
        # only an entry completing this very line: not a later one, an earlier one, or one that completes nothing
        # (most press entries have no completes_br)
        for other in ('2026-12-04', '2026-12-02', '2026-08-29'):
            self.assertIsNone(second_source(TRADE, [], [], [], [{**PRESS[0], 'completes_br': other}], []), other)
        no_br = {k: v for k, v in PRESS[0].items() if k != 'completes_br'}
        self.assertIsNone(second_source(TRADE, [], [], [], [no_br], []))

    def test_blank_line_completed_by_press_trades(self):
        self.assertEqual(second_source(TRADE, [], [], [], PRESS, []), 'press (facts.PRESS_TRADES)')

    def test_blank_line_not_confirmed_by_anything_else(self):
        espn = [{'date': '2026-12-03', 'text': 'Traded G Jalen Green to New Orleans'}]
        news = [{'title': 'Suns trade Jalen Green to Pelicans', 'published': '2026-12-03T20:00:00Z'}]
        self.assertIsNone(second_source(TRADE, espn, [], news, [], []))

    def test_coach_lines_confirmed_by_the_hand_table(self):
        for p in (FIRED, HIRED, facts_row(FIRED), facts_row(HIRED)):
            self.assertEqual(second_source(p, [], [], [], [], MOVES), 'hand-entered source (coach_moves.MOVES)', p['text'])

    def test_coach_lines_need_the_same_team_and_date(self):
        other_team = [(d, 'SAC', c, k, u, n) for d, t, c, k, u, n in MOVES]
        too_far = [('2026-12-09', t, c, k, u, n) for d, t, c, k, u, n in MOVES]
        other_coach = [(d, t, 'brownmi99c', k, u, n) for d, t, c, k, u, n in MOVES]
        for moves in ([], other_team, too_far, other_coach):
            self.assertIsNone(second_source(FIRED, [], [], [], [], moves))

    def test_coach_line_confirmed_by_espn_naming_him(self):
        espn = [{'date': '2026-11-28', 'text': 'Fired head coach Brian Keefe.'}]
        self.assertEqual(second_source(FIRED, espn, [], [], [], []), 'ESPN')
        self.assertIsNone(second_source(FIRED, [{**espn[0], 'date': '2026-12-08'}], [], [], [], []))

    def test_player_lines_as_before(self):
        p = {**facts_row(FIRED), 'text': 'The Utah Jazz signed Cam Thomas.', 'names': ['Cam Thomas'], 'teams': ['UTA'], 'date': '2026-11-30'}
        self.assertEqual(second_source(p, [{'date': '2026-11-30', 'text': 'Signed G Cam Thomas'}], [], [], [], []), 'ESPN')
        nba = [{'TRANSACTION_DATE': '2026-11-29T00:00:00', 'TRANSACTION_DESCRIPTION': 'Utah Jazz signed Cam Thomas'}]
        self.assertEqual(second_source(p, [], nba, [], [], []), 'NBA.com')
        self.assertIsNone(second_source(p, [], [], [], [], MOVES))


class RealTables(unittest.TestCase):
    """The hand entries that release the three held lines are in the real tables, each with its sources."""
    def test_the_trade_is_completed(self):
        import facts
        t = [t for t in facts.PRESS_TRADES if t.get('completes_br') == '2026-12-03']
        self.assertEqual(len(t), 1)
        self.assertGreaterEqual(len(t[0]['sources']), 2)
        self.assertEqual(second_source(TRADE, [], [], [], facts.PRESS_TRADES, []), 'press (facts.PRESS_TRADES)')
        # and it is this entry that does it: without it, the real table confirms nothing
        rest = [x for x in facts.PRESS_TRADES if x is not t[0]]
        self.assertIsNone(second_source(TRADE, [], [], [], rest, []))
        # nor does the real table confirm a blank line on any other day
        self.assertIsNone(second_source({**TRADE, 'date': '2026-12-20'}, [], [], [], facts.PRESS_TRADES, []))

    def test_washington_is_in_the_table(self):
        import coach_moves
        for p in (FIRED, HIRED):
            self.assertEqual(second_source(p, [], [], [], [], coach_moves.MOVES), 'hand-entered source (coach_moves.MOVES)')
        # and only at Washington: the same coach named by another team's line is not confirmed by these rows
        chi = {**FIRED, 'date': '2026-11-30', 'text': 'The Chicago Bulls hired Brian Keefe as Head Coach.',
               'html': 'The <a href="/teams/CHI/2027.html">Chicago Bulls</a> hired <a href="/coaches/keefebr01c.html">Brian Keefe</a> as Head Coach.'}
        self.assertIsNone(second_source(chi, [], [], [], [], coach_moves.MOVES))


if __name__ == '__main__':
    unittest.main(verbosity=1)
