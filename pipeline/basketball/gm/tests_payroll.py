"""
tests_payroll.py: payroll in a GM's score. The rules on hand-worked team-seasons; whose contracts they were ("A new GM should obviously not be
charged for the contracts he's handed", Adam, Dec 24, 2026) on front offices read by hand from the salary file; then every season's charges added
up from the payroll file, the caps and the price list, without payroll.py or gm5.py.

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
        out[2027][t] = v['known_salary'] if v['team_salary'] is None else v['team_salary']      # a signing whose pay is not out yet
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
        """The two payrolls and the cap typed in, checked against the files, then the charge by hand. -> how many fifths of the cap that is; the price
        of a fifth is the Value tab's, and moves when that is refitted, so it is held to a range here (four to six wins)."""
        T = self.B[y]
        self.assertEqual((T[team][0], T[team][1]), (spent, cap))
        self.assertAlmostEqual(sum(s for s, _ in T.values()) / 30, average, delta=1)
        fifths = (spent - average) / cap / 0.2
        by_hand = fifths * fifth(y)
        self.assertTrue(4 < fifth(y) / WIN < 6, y)
        self.assertAlmostEqual(self.P.charge(team, y), by_hand, delta=0.05)
        return fifths

    def test_golden_state_2023(self):                  # the highest payroll there had been: $40.0 million over, 32% of the cap, about eight wins
        self.assertAlmostEqual(self.hand('GSW', 2023, 189443946, 149414330, 123655000), 1.62, delta=0.005)

    def test_new_york_2006(self):                      # Isiah Thomas's Knicks: twice the average for 23 wins: 126% of the cap over
        self.assertAlmostEqual(self.hand('NYK', 2006, 125647471, 63107786, 49500000), 6.32, delta=0.005)

    def test_a_small_payroll_is_credited(self):         # Charlotte's second season: 60% of the cap under
        self.assertAlmostEqual(self.hand('CHA', 2006, 33334807, 63107786, 49500000), -3.01, delta=0.005)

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

    def test_a_signing_with_no_salary_reported(self):
        """Gary Trent Jr. signed with Portland on Dec 25, 2026 and no source gave his pay, so the file has no total: the payroll is what is on file,
        the least it can be, and the build goes on. Portland's by hand: $191,634,163 of contracts and $268,032 owed to waived men."""
        import tempfile
        P, S = self.P, self.P.SAL
        now = json.load(open(os.path.join(DATA, 'team_payroll_2026_27.json')))
        now['teams']['POR'].update(complete=False, team_salary=None, known_salary=191902195)
        keep = S.DATA
        with tempfile.TemporaryDirectory() as d:
            for f in ('team_payroll_history.json', 'cap_projections.json'):
                os.symlink(os.path.abspath(os.path.join(DATA, f)), os.path.join(d, f))
            json.dump(now, open(os.path.join(d, 'team_payroll_2026_27.json'), 'w'))
            try:
                S.DATA = d
                self.assertAlmostEqual(P._payrolls()[('POR', 2027)], (191634163 + 268032) / 164961000, places=9)
            finally:
                S.DATA = keep

    def test_salaries_the_league_took_off_the_books(self):
        """B515: Teletovic, Asik and Mozgov were paid and not counted. With them the Bucks and Magic read as taxpayers, which they were not."""
        T = json.load(open(os.path.join(DATA, 'team_payroll_history.json')))['teams']
        for k in ('2018-19|MIL', '2019-20|MIL', '2019-20|ORL'):
            self.assertFalse(T[k]['reported_taxpayer'], k)
            self.assertEqual(T[k]['tax_owed'], 0, k)
        self.assertEqual((T['2019-20|CHI']['team_salary'], T['2021-22|ORL']['team_salary']), (112583742, 118641210))


class Handed(unittest.TestCase):
    """What a team already owed on a new GM's first day: the men, the last season of each deal and the dollars typed in from the salary file."""
    @classmethod
    def setUpClass(cls):
        import gm5
        cls.G, cls.P = gm5, gm5.PR

    def owes(self, team, day, y, by_hand):
        """by_hand: {player: dollars} owed for season y as `day` began."""
        P = self.P
        for br, d in by_hand.items():
            self.assertAlmostEqual(P.LIVE.get(br, {}).get(y, d), d, delta=1, msg=br)
        self.assertAlmostEqual(P.owed(team, day)[y] * P.cap(y), sum(by_hand.values()), delta=2, msg=(team, day, y))

    def test_horst_2017(self):
        """Giannis Antetokounmpo's 2016 extension was John Hammond's. The $228 million one signed in December 2020 is Horst's."""
        self.owes('MIL', '2017-06-16', 2020, {'antetgi01': 25842697, 'dellama01': 9607500, 'hensojo01': 9732396, 'makerth01': 3569643, 'waived: Larry Sanders': 1865547, 'waived: Spencer Hawes': 2007058})
        self.owes('MIL', '2017-06-16', 2022, {'waived: Larry Sanders': 1865547})
        D = self.P.deals('antetgi01')[0]
        self.assertLess(D[2018], '2017-06-16')
        self.assertGreater(min(v for k, v in D.items() if k >= 2021), '2020-11-01')

    def test_dunleavy_2023(self):
        """Curry, Thompson, Wiggins and Poole were signed by Bob Myers. Draymond Green's deal that July is Dunleavy's."""
        self.owes('GSW', '2023-06-16', 2024, {'curryst01': 51915615, 'thompkl01': 43219440, 'wiggian01': 24330357, 'poolejo01': 27455357, 'looneke01': 7500000, 'paytoga02': 8715000,
                                              'kuminjo01': 6012840, 'moodymo01': 3918480, 'baldwpa01': 2337720})

    def test_a_deal_signed_early_is_its_signer_s(self):
        """Signed a year or more before the pay began, so a GM who came in between was handed it."""
        for br, y, day in (('stoudam01', 2007, '2005-10-03'), ('anthoca01', 2008, '2006-07-12'), ('griffbl01', 2014, '2012-07-10'), ('holidjr01', 2014, '2012-10-31'),
                           ('wiggian01', 2019, '2017-10-11'), ('embiijo01', 2019, '2017-10-10'), ('loveke01', 2020, '2018-07-24'), ('youngth01', 2017, '2015-07-09'), ('siakapa01', 2021, '2019-10-21'), ('murrade01', 2021, '2019-10-21')):
            self.assertEqual(self.P.deals(br)[0].get(y), day, br)

    def test_early_deals_are_sourced(self):
        for x in json.load(open(os.path.join(HERE, 'extensions_signed.json')))['extensions']:
            self.assertTrue(x['source'].startswith('https://'), x['br_id'])
            self.assertLess(x['signed'], f"{x['first_season'] - 1}-07-01", x['br_id'])

    def test_a_league_owes_nothing_above_its_average(self):
        for day in ('2012-04-24', '2023-06-16'):
            y0 = self.G.GR.season_of(day)
            T = sorted({t for t, y in self.G.ADJ if y == y0})
            rows = [self.P.owed_above(t, day) for t in T]
            for y in range(y0, y0 + 4):
                self.assertAlmostEqual(sum(r[y] for r in rows), 0, places=6)

    def test_against_the_contract_feed(self):
        """Another account of the same deals: the contract file's own years left on every man held on 26 days since 2013, when it is whole. It counts a
        player's option he later turned down for a new deal; those seasons were never paid on the old one."""
        P, G, both, one = self.P, self.G, 0.0, 0.0
        days = [f'{y}-{md}' for y in range(2013, 2026) for md in ('01-10', '06-10')]
        H = G.holdings([(d, t) for d in days for t in G.TEAMS_NOW])
        for (d, t), A in H.items():
            before, y0 = G.shift(d, -1), G.GR.season_of(d)
            for a in A:
                c = a.startswith('player:') and not G.GR.rights_window(a, d) and P.TP.contract(a, t, before)
                if not c or y0 not in P.LIVE.get(a[7:], {}):
                    continue
                feed, mine, (D, read) = y0 + c - 1, P.through(a, t, d), P.deals(a[7:])
                feed = min(feed, min((y - 1 for y, day in D.items() if y > mine and day >= d and y not in read), default=feed))
                for y in range(y0 + 1, max(feed, mine) + 1):
                    v = P.LIVE[a[7:]].get(y, 0) / P.cap(y)
                    both += v if y <= min(feed, mine) else 0
                    one += v if y > min(feed, mine) else 0
        print(f'later seasons of pay both agree were owed: {both / (both + one):.1%}')
        self.assertGreater(both / (both + one), 0.95)

    def test_the_share_past_a_deal_beyond_the_next_pay(self):
        """payroll.beyond, measured again: every man held on nine July 1sts, the seasons past the deal he was on, what his team got and what it got
        beyond his pay, by what he was projected to give that season."""
        G, got = self.G, {}
        for (d, t), A in G.holdings([(f'{y}-07-01', t) for y in range(2005, 2022, 2) for t in G.TEAMS_NOW]).items():
            for a in A:
                if a.startswith('player:'):
                    end, full = G.paid_through(a, d, t), G.asset_seasons(a, d)[0]
                    n = dict(G.realized_beyond(a, d, t))
                    for y, v in G.realized_seasons(a, d, t):
                        if full and end < y < G.GR.NOW_SEASON:
                            p = full.get(y, 0)
                            x = got.setdefault('stars' if p > 200 else 'the rest', [0, 0.0, 0.0, 0.0])
                            x[0], x[1], x[2], x[3] = x[0] + 1, x[1] + v, x[2] + n.get(y, 0.0), x[3] + v * (0.25 if p <= 200 else (50 + 0.55 * (p - 200)) / p)
        for k, (n, v, net, rule) in got.items():
            print(f'beyond his pay, {k}: {n} seasons, {net / v:.3f} of his points, {rule / v:.3f} by the rule')
            self.assertAlmostEqual(net / v, rule / v, delta=0.03, msg=k)


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.B = books()
        cls.S = load('gm_spells.json')
    

    def whole(self, team, y):
        T = self.B[y]
        return (T[team][0] - sum(s for s, _ in T.values()) / 30) / T[team][1] / 0.2 * fifth(y)

    def test_every_job_adds_up(self):
        for s in self.S:
            by = s['payroll_by_season']
            self.assertAlmostEqual(sum(by.values()), s['payroll'], delta=0.06 * max(1, len(by)))
            self.assertTrue(all(int(y) >= 2006 for y in by), s['person'])

    def test_a_season_is_charged_once(self):
        """Whoever signed for it, a team's season carries its whole charge between them, no more and no less. (After a man's last season his number is
        5% a year smaller, taken back out here.) What a club signed while a source says nobody had the job (facts.VACANT) is nobody's: that part is
        what it owed as the next man came less what it owed as the last one left."""
        import facts
        import gm5
        got = collections.Counter()
        for v in facts.VACANT:
            come = gm5.shift(v['to'], 1)
            if gm5.GR.season_of(come) >= min(self.B):
                for sign, day in ((1, come), (-1, v['from'])):
                    for y, x in gm5.PR.owed_above(v['team'], day).items():
                        got[(GR_team(v['team'], y), y)] += sign * x
                print('nobody\'s,', v['team'], v['from'], {y: round(x, 1) for (t, y), x in got.items() if t == GR_team(v['team'], y) and abs(x) > 0.5})
        for s in self.S:
            last = season(s['end']) if s['end'] else max(self.B)
            for y, v in s['payroll_by_season'].items():
                got[(GR_team(s['team'], int(y)), int(y))] += v * 1.05 ** max(0, int(y) - last)
        for y, T in self.B.items():
            if y < max(self.B):
                for t in T:
                    self.assertAlmostEqual(got[(t, y)], self.whole(t, y), delta=0.5, msg=(t, y))

    def test_seasons_to_come(self):
        """What each team owes today for the seasons ahead, against the league: the men who signed it carry it, and the league's adds to nothing."""
        import gm5
        now, by = max(self.B), collections.Counter()
        for s in self.S:
            last = season(s['end']) if s['end'] else now
            for y, v in s['payroll_by_season'].items():
                if int(y) > now:
                    by[(s['team'], int(y))] += v * 1.05 ** max(0, int(y) - last)
        for y in range(now + 1, now + 6):
            self.assertAlmostEqual(sum(v for (t, k), v in by.items() if k == y), 0, delta=12, msg=y)
            for t in gm5.TEAMS_NOW:
                self.assertAlmostEqual(by[(t, y)], gm5.PR.owed_above(t, gm5.GR.TODAY)[y], delta=0.5, msg=(t, y))

    def test_the_first_season_of_a_new_gm(self):
        """Mike Dunleavy's first Warriors: the whole charge less what Myers had signed, both against the league, worked out here from the files."""
        import gm5
        P, y, day = gm5.PR, 2024, '2023-06-16'
        s = next(s for s in self.S if s['person'] == 'Mike Dunleavy' and s['team'] == 'GSW')
        owed = {t: sum(v for v in [P.owed(t, day)[y]]) for t in gm5.TEAMS_NOW}
        mine = (owed['GSW'] - sum(owed.values()) / 30) / 0.2 * fifth(y)
        self.assertAlmostEqual(s['payroll_by_season'][str(y)], self.whole('GSW', y) - mine, delta=0.2)

    def test_a_handed_payroll_is_not_the_new_gm_s(self):
        """Jon Horst's first Bucks had one of the smaller payrolls of new money: Hammond's deals ran $11 million above the average owed that June."""
        S = {(s['person'], s['team']): s for s in self.S}
        horst, before = S[('Jon Horst', 'MIL')], [s for s in self.S if s['team'] == 'MIL' and s['end'] and '2017-01-01' < s['end'] < '2017-07-01']
        self.assertTrue(any(v for s in before for y, v in s['payroll_by_season'].items() if int(y) >= 2018), 'nothing charged to the GM who signed them')
        self.assertLess(horst['payroll_by_season']['2018'], self.whole('MIL', 2018))


def season(day):
    return min(int(day[:4]) + (day[5:] >= '07-01'), 2027)


def GR_team(team, y):
    import salary_slots as SAL
    return SAL._team(team, y)


if __name__ == '__main__':
    unittest.main()
