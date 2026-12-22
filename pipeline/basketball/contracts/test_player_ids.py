"""test_player_ids.py: a salary finds its man's NBA id, and never a namesake's (B375). No network, no GM Savant files.

    python3 pipeline/basketball/contracts/test_player_ids.py
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import player_ids as P  # noqa: E402

ROWS = json.load(open(os.path.join(HERE, 'data', 'salaries_history.json')))['rows']
TH = json.load(open(os.path.join(HERE, 'cba_thresholds.json')))['seasons']
TODAY = {'BRK': 'BKN', 'NJN': 'BKN', 'CHO': 'CHA', 'CHH': 'CHA', 'PHO': 'PHX', 'NOH': 'NOP', 'NOK': 'NOP', 'SEA': 'OKC', 'VAN': 'MEM', 'WSB': 'WAS'}
TEAMS = P.season_teams(lambda t: TODAY.get(t, t))                  # who played where, by NBA id: our own record

# names as NBA.com lists them, and the seasons and teams of Basketball-Reference's totals for the same men
NAMES = [(202710, 'Jimmy Butler III'), (2747, 'JR Smith'), (201600, 'Omer Asik'), (2229, 'Mike James'), (1628455, 'Mike James'),
         (77484, 'Wes Matthews'), (202083, 'Wesley Matthews'), (78299, 'Jeff Taylor'), (203106, 'Jeffery Taylor'), (2436, 'Flip Murray')]
BUTLER = {'2011-12': {'CHI'}, '2016-17': {'CHI'}, '2017-18': {'MIN'}, '2018-19': {'MIN', 'PHI'}, '2023-24': {'MIA'}, '2024-25': {'MIA', 'GSW'}}
TAYLOR = {'2012-13': {'CHA'}, '2013-14': {'CHA'}, '2014-15': {'CHA'}}


class Names(unittest.TestCase):
    def setUp(self):
        self.m = P.Matcher(NAMES, TEAMS)

    def find(self, b, name, played, m=None):
        return (m or self.m).find(b, name, played)[0]

    def test_suffix_dots_and_accents(self):
        self.assertEqual(self.find('butleji01', 'Jimmy Butler', BUTLER), 202710)
        self.assertEqual(self.find('smithjr01', 'J.R. Smith', {'2004-05': {'NOP'}, '2006-07': {'DEN'}, '2015-16': {'CLE'}}), 2747)
        self.assertEqual(self.find('asikom01', 'Ömer Aşık', {'2010-11': {'CHI'}, '2012-13': {'HOU'}}), 201600)
        self.assertEqual(P.base("Johnny O'Bryant III"), P.base('Johnny OBryant'))

    def test_two_men_with_one_name_are_told_apart_by_team_and_season(self):
        self.assertEqual(self.find('jamesmi01', 'Mike James', {'2002-03': {'MIA'}, '2005-06': {'TOR'}}), 2229)
        self.assertEqual(self.find('jamesmi02', 'Mike James', {'2017-18': {'PHX', 'NOP'}, '2020-21': {'BKN'}}), 1628455)

    def test_two_that_fit_leave_no_id(self):
        # made-up ids and seasons: two men of one name on one team in one season
        m = P.Matcher([(1, 'Sam Example'), (2, 'Sam Example Jr.')], {'2001-02': {'1': 'BOS', '2': 'BOS'}})
        i, how = m.find('examps01', 'Sam Example', {'2001-02': {'BOS'}})
        self.assertIsNone(i)
        self.assertIn('two men fit', how)

    def test_a_father_never_lends_his_id(self):
        # Wesley Matthews' first season: "Wes Matthews" on NBA.com is his father, who last played in 1990
        self.assertIsNone(self.find('name:wes matthews', 'Wes Matthews', {'2009-10': {'UTA'}}))

    def test_an_exact_name_with_another_mans_seasons_is_refused(self):
        # Jeff Taylor, Charlotte 2012-15, had the id of the Jeff Taylor of the 1980s
        m = P.Matcher(NAMES, {**TEAMS, '1996-97': {**TEAMS['1996-97']}}, exact=lambda b, n: 78299 if n == 'Jeff Taylor' else None)
        self.assertEqual(self.find('tayloje03', 'Jeff Taylor', TAYLOR, m), 203106)

    def test_another_first_name_needs_every_season(self):
        s = {k: {t} for k, t in self.m.teams[2436].items()}
        self.assertEqual(self.find('murraro01', 'Ronald Murray', s), 2436)
        self.assertIsNone(self.find('murraro01', 'Ronald Murray', {k: v for k, v in list(s.items())[1:]}))


class Namesakes(unittest.TestCase):
    """A row filed under a man who never played for that team, beside a man of his name who did."""
    # seasons and teams from Basketball-Reference's totals; figures from Patricia Bender's lists
    PLAYED = {'willijo02': {('1991-92', 'WAS'), ('1992-93', 'LAC'), ('1993-94', 'LAC')}, 'williho01': {('1992-93', 'CLE'), ('1993-94', 'CLE'), ('1995-96', 'PHX'), ('1998-99', 'DAL')},
              'robincl01': {('1988-89', 'PHI'), ('1991-92', 'LAL')}, 'robincl02': {('1990-91', 'POR'), ('1992-93', 'POR')},
              'kingbe01': {('1990-91', 'WAS')}, 'kingal01': {('1991-92', 'WAS')}, 'grantga01': {('1995-96', 'NYK')}, 'grantgr01': {('1995-96', 'PHI')}}
    NAMES = {'willijo02': 'John Williams', 'williho01': 'Hot Rod Williams', 'robincl01': 'Cliff Robinson', 'robincl02': 'Clifford Robinson',
             'kingbe01': 'Bernard King', 'kingal01': 'Albert King', 'grantga01': 'Gary Grant', 'grantgr01': 'Greg Grant'}

    def whose(self, *rows, **more):
        rows = [{'br_id': b, 'player': n, 'season': s, 'team': t, 'cap_hit': v, **more} for b, n, s, t, v in rows]
        return [(r['season'], r['team'], b) for r, b in P.namesakes_rows(rows, self.PLAYED, self.NAMES)]

    def test_hot_rod_williams_printed_as_john(self):
        self.assertEqual(self.whose(('willijo02', 'John Williams', '1993-94', 'CLE', 3786000), ('willijo02', 'John Williams', '1993-94', 'LAC', 1100000),
                                    ('willijo02', 'John Williams', '1995-96', 'PHX', 4151000), ('name:john williams', 'john williams', '1998-99', 'DAL', 1750000)),
                         [('1993-94', 'CLE', 'williho01'), ('1995-96', 'PHX', 'williho01'), ('1998-99', 'DAL', 'williho01')])

    def test_clifford_robinson_printed_as_cliff(self):
        self.assertEqual(self.whose(('robincl01', 'Cliff Robinson', '1992-93', 'POR', 1665000)), [('1992-93', 'POR', 'robincl02')])
        self.assertEqual(self.whose(('robincl01', 'Cliff Robinson', '1988-89', 'PHI', 775000)), [])

    def test_whose_row_stays(self):
        king = ('kingbe01', 'Bernard King', '1991-92', 'WAS', 2525000)                      # hurt all season, his brother on the team
        grant = ('grantga01', 'Gary Grant', '1995-96', 'PHI', 225000)                       # the list's own words: another first name
        gone = ('willijo02', 'John Williams', '1996-97', 'WAS', 1)                          # made up: no namesake there
        self.assertEqual(self.whose(king, grant, gone), [])
        self.assertEqual(self.whose(('willijo02', 'John Williams', '1993-94', 'CLE', 1), dead_money=True), [])       # made up
        self.assertEqual(self.whose(('willijo02', 'John Williams', '1993-94', 'CLE', 1), ('williho01', 'Hot Rod Williams', '1993-94', 'CLE', 2)), [])


class OnFile(unittest.TestCase):
    """The committed history itself."""

    def ids(self, b):
        return {r['nba_id'] for r in ROWS if r['br_id'] == b}

    def test_five_hand_checked_men(self):
        # ids and teams read from NBA.com's own game logs (nba.player_games), Dec 22 2026
        self.assertEqual(self.ids('butleji01'), {202710})
        self.assertEqual({r['cap_hit'] for r in ROWS if r['nba_id'] == 202710 and r['season'] == '2023-24'}, {45183960})
        self.assertEqual(self.ids('smithjr01'), {2747})
        self.assertEqual((self.ids('jamesmi01'), self.ids('jamesmi02')), ({2229}, {1628455}))
        self.assertEqual(self.ids('asikom01'), {201600})
        self.assertEqual(self.ids('tayloje03'), {203106})

    def test_the_older_charles_smiths_salary_is_his(self):
        self.assertEqual([(r['br_id'], r['nba_id']) for r in ROWS if (r['season'], r['team'], r['cap_hit']) == ('1997-98', 'SAS', 3957143)],
                         [('smithch01', 293)])

    def test_the_two_john_williamses_and_the_two_cliff_robinsons(self):
        has = lambda b: {(r['season'], r['team'], r['cap_hit'], r['nba_id']) for r in ROWS if r['br_id'] == b}
        for x in (('1993-94', 'CLE', 3786000, 73), ('1995-96', 'PHX', 4151000, 73), ('1996-97', 'PHX', 4151000, 73),
                  ('1997-98', 'PHX', 4550000, 73), ('1998-99', 'DAL', 1750000, 73)):
            self.assertIn(x, has('williho01'))
        self.assertEqual({t for _, t, _, _ in has('willijo02')}, {'WAS', 'LAC'})
        for x in (('1990-91', 'POR', 250000, 361), ('1991-92', 'POR', 474000, 361), ('1992-93', 'POR', 1665000, 361)):
            self.assertIn(x, has('robincl02'))
        self.assertNotIn('POR', {t for _, t, _, _ in has('robincl01')})
        self.assertIn(('1986-87', 'NYK', 375000), {x[:3] for x in has('hendege01')})
        self.assertEqual(has('jetereu01'), {('2010-11', 'SAC', 473604, 200817)})

    def test_a_team_counts_the_men_whose_salaries_it_now_has(self):
        t = json.load(open(os.path.join(HERE, 'data', 'team_payroll_history.json')))['teams']
        for k in ('1990-91|POR', '1991-92|POR', '1995-96|PHX', '1998-99|DAL', '2010-11|SAC'):
            self.assertEqual((t[k]['coverage'], t[k]['roster_share_with_salary']), ('complete', 1.0), k)

    # on the team's books that season without a game for it; how each was checked (Basketball-Reference's transactions)
    NO_GAMES = {(1628385, '2017-18', 'SAC'): 'drafted 20th in 2017, signed July 6, injured all season',
                (1641747, '2024-25', 'DEN'): 'drafted 22nd in 2024, signed July 9, injured all season',
                (1626187, '2018-19', 'HOU'): 'signed Apr 7, 2019', (1629244, '2019-20', 'MIL'): 'two-way contract signed July 26, 2019',
                (2427, '2004-05', 'TOR'): 'traded to Toronto Dec 16, 2003, under contract',
                (101238, '2006-07', 'LAC'): 'signed with the Clippers Oct 1, 2005', (202962, '2013-14', 'CHI'): 'signed Apr 14, 2014',
                (202130, '2013-14', 'HOU'): 'signed July 19, 2013'}

    def test_every_id_given_played_for_the_team_that_paid_him(self):
        """A second proof, on NBA.com's game logs (test_player_ids_games.json), which the matching never reads."""
        games = json.load(open(os.path.join(HERE, 'test_player_ids_games.json')))['games']
        played = {(int(i), s, t) for i, g in games.items() for s, t, n in g if n}
        mine = [r for r in ROWS if str(r['nba_id']) in games]
        left = {(r['nba_id'], r['season'], r['team']) for r in mine if not r.get('dead_money')} - played
        self.assertEqual({r['nba_id'] for r in mine}, {int(i) for i in games})
        self.assertEqual(left - set(self.NO_GAMES), set())

    def test_no_new_salary_over_the_minimum_without_an_id(self):
        known = json.load(open(os.path.join(HERE, 'data', 'unlinked_salaries.json')))['keys']
        low = lambda s: ((TH.get(s, {}).get('minimum_scale') or {}).get('yos') or {}).get('0')
        self.assertEqual(P.new_unlinked(ROWS, low, known), [])
        found = P.unlinked(ROWS, low)
        self.assertEqual({k: v['seasons'] for k, v in known.items()}, found)            # and nothing listed that is linked
        lost = [dict(r, nba_id=None) if r['br_id'] == 'butleji01' else r for r in ROWS]  # the failure case
        self.assertEqual(len(P.new_unlinked(lost, low, known)), 15)


if __name__ == '__main__':
    unittest.main()
