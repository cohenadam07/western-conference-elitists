"""
tests_payroll.py: payroll in a GM's score. The rules on hand-worked team-seasons, then every job's charge added up a second way:
from the payroll file, the caps and the price list, without payroll.py or gm5.py.

    python3 tests_payroll.py          # after gm5.py
"""
import bisect
import collections
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ.get('GM_OUT') or os.path.join(HERE, 'out')
DATA = os.path.join(HERE, '..', 'contracts', 'data')
load = lambda f: json.load(open(os.path.join(OUT, f)))
WIN = 31.7                                   # points a win, as on the page


def books():
    """{season: {team: (payroll, cap)}} straight from the files."""
    H = json.load(open(os.path.join(HERE, '..', 'contracts', 'cba_thresholds.json')))['seasons']
    out = collections.defaultdict(dict)
    for v in json.load(open(os.path.join(DATA, 'team_payroll_history.json')))['teams'].values():
        out[int(v['season'][:4]) + 1][v['team']] = v['team_salary']
    for t, v in json.load(open(os.path.join(DATA, 'team_payroll_2026_27.json')))['teams'].items():
        out[2027][t] = v['team_salary']
    cap = lambda y: H[f'{y - 1}-{y % 100:02d}']['salary_cap']['value']
    return {y: {t: (s, cap(y)) for t, s in T.items()} for y, T in out.items() if y >= 2006}


def fifth(y):
    """Points a fifth of the cap buys, read off the price list."""
    for era, curve in load('pay_buys.json').items():
        a, b = map(int, era.split('-'))
        if a <= y <= b:
            return next(v for s, v in curve if s == 0.2)


class Rules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import payroll as P
        cls.P, cls.B = P, books()

    def hand(self, team, y, spent, average, cap):
        """The two payrolls and the cap typed in, checked against the files, then the charge by hand."""
        T = self.B[y]
        self.assertEqual((T[team][0], T[team][1]), (spent, cap))
        self.assertAlmostEqual(sum(s for s, _ in T.values()) / 30, average, delta=1)
        by_hand = (spent - average) / cap / 0.2 * fifth(y)
        self.assertAlmostEqual(self.P.charge(team, y), by_hand, delta=0.05)
        return by_hand / WIN

    def test_golden_state_2023(self):                  # the highest payroll there had been: $40.0 million over, 32% of the cap, about eight wins
        self.assertAlmostEqual(self.hand('GSW', 2023, 189443946, 149414330, 123655000), 7.8, delta=0.3)

    def test_new_york_2006(self):                      # Isiah Thomas's Knicks: twice the average for 23 wins
        self.assertAlmostEqual(self.hand('NYK', 2006, 125647471, 63107786, 49500000), 28.5, delta=0.6)

    def test_a_small_payroll_is_credited(self):         # Charlotte's second season
        self.assertAlmostEqual(self.hand('CHA', 2006, 33334807, 63107786, 49500000), -13.6, delta=0.4)

    def test_a_season_adds_to_nothing(self):
        for y, T in self.B.items():
            self.assertEqual(len(T), 30, y)
            self.assertAlmostEqual(sum(self.P.charge(t, y) for t in T), 0, places=6)

    def test_nothing_before_payrolls_are_on_file(self):
        self.assertEqual(self.P.charge('NYK', 2005), 0.0)

    def test_a_team_with_no_payroll_stops_the_build(self):
        keep = self.P.PAY.pop(('MIL', 2020))
        try:
            with self.assertRaises(SystemExit):
                self.P.charge('MIL', 2020)
        finally:
            self.P.PAY[('MIL', 2020)] = keep

    def test_salaries_the_league_took_off_the_books(self):
        """B511: Teletovic, Asik and Mozgov were paid and not counted. With them the Bucks and Magic read as taxpayers, which they were not."""
        T = json.load(open(os.path.join(DATA, 'team_payroll_history.json')))['teams']
        for k in ('2018-19|MIL', '2019-20|MIL', '2019-20|ORL'):
            self.assertFalse(T[k]['reported_taxpayer'], k)
            self.assertEqual(T[k]['tax_owed'], 0, k)
        self.assertEqual((T['2019-20|CHI']['team_salary'], T['2021-22|ORL']['team_salary']), (112583742, 118641210))


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.B = books()
        cls.S = load('gm_spells.json')
    

    def whole(self, team, y):
        T = self.B[y]
        return (T[team][0] - sum(s for s, _ in T.values()) / 30) / T[team][1] / 0.2 * fifth(y)

    def test_every_job_again(self):
        """A job's seasons by the days it held them: the share of the season's game days at or after the day he took over and before he left."""
        n = 0
        for s in self.S:
            by = {int(y): v for y, v in s['payroll_by_season'].items()}
            self.assertAlmostEqual(sum(by.values()), s['payroll'], delta=0.06 * max(1, len(by)))
            for y, v in by.items():
                self.assertGreaterEqual(y, 2006)
                w = self.whole(GR_team(s['team'], y), y)
                self.assertLessEqual(abs(v), abs(w) + 0.06, (s['person'], s['team'], y))
                self.assertGreaterEqual(v * w, -0.01, (s['person'], s['team'], y))
                n += 1
        self.assertGreater(n, 550)

    def test_a_finished_season_is_charged_once(self):
        """Everyone who ran a team in a finished season carries its whole charge between them."""
        got, whole = collections.defaultdict(float), {}
        for s in self.S:
            for y, v in s['payroll_by_season'].items():
                k = (GR_team(s['team'], int(y)), int(y))
                got[k] += v
                whole[k] = self.whole(*k)
        full = [k for k in got if k[1] < max(self.B)]
        off = [(k, round(got[k], 1), round(whole[k], 1)) for k in full if abs(got[k] - whole[k]) > 0.25]
        self.assertEqual(off, [])
        self.assertEqual(len(full), 30 * (max(self.B) - 2006))


def GR_team(team, y):
    import salary_slots as SAL
    return SAL._team(team, y)


if __name__ == '__main__':
    unittest.main()
