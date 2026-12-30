"""
tests_season_ranks.py — each season's value created and its place among the teams that year (season_ranks.py).

    python3 tests_season_ranks.py           the rules, on a made-up league (no data needed)
    python3 tests_season_ranks.py built     also the built cards (public/gms): every rank again by other code, the totals,
                                            and hand-checked seasons
"""
import collections, glob, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import season_ranks as S  # noqa: E402

BUILT = 'built' in sys.argv[1:]
PUB = os.path.join(HERE, '..', '..', '..', 'public', 'gms')
load = lambda f: json.load(gzip.open(os.path.join(PUB, f)))


class Rules(unittest.TestCase):
    """Three teams; 2001 is finished, 2002 is under way on Dec 20, 2001."""
    BOOKS = {('A', '2000-07-01'): 100, ('A', '2001-07-01'): 150, ('A', '2001-12-20'): 130, ('B', '2000-07-01'): 500, ('B', '2001-07-01'): 460,
             ('B', '2001-12-20'): 470, ('C', '2000-07-01'): 0, ('C', '2001-07-01'): 40, ('C', '2001-12-20'): 40}
    FLOOR = {('A', 2001): -10, ('B', 2001): 80, ('C', 2001): -70, ('A', 2002): 5, ('B', 2002): 0, ('C', 2002): 0}

    def build(self, books=None, payroll=None):
        return S.build(books or self.BOOKS, self.FLOOR, 2002, '2001-12-20', lambda y: y < 2002, payroll)

    def test_by_hand(self):
        R = self.build()
        self.assertEqual([(R[(t, 2001)]['value'], R[(t, 2001)]['rank']) for t in 'ABC'], [(40, 1), (40, 1), (-30, 3)])      # -10+50, 80-40, -70+40; a tie shares the place
        self.assertEqual([(R[(t, 2001)]['floor_rank'], R[(t, 2001)]['books_rank']) for t in 'ABC'], [(2, 1), (1, 3), (3, 2)])

    def test_payroll_comes_off(self):
        R = self.build(payroll={('A', 2001): 25, ('B', 2001): -5, ('C', 2001): -20})
        self.assertEqual([(R[(t, 2001)]['value'], R[(t, 2001)]['rank'], R[(t, 2001)]['payroll']) for t in 'ABC'], [(15, 2, 25), (45, 1, -5), (-10, 3, -20)])

    def test_the_season_under_way_is_read_to_today(self):
        R = self.build()
        self.assertEqual((R[('A', 2002)]['value'], R[('A', 2002)]['closed'], R[('A', 2002)]['so_far']), (-15, 130, True))
        self.assertFalse(R[('A', 2001)]['so_far'])
        self.assertEqual(S.edges(2002, 2002, '2002-08-01', lambda y: True), ('2001-07-01', '2002-07-01'))                  # over, and the next not begun

    def test_missing_books_stop_the_build(self):
        with self.assertRaises(SystemExit):
            self.build({k: v for k, v in self.BOOKS.items() if k != ('C', '2001-07-01')})

    def test_a_part_season_carries_its_share(self):
        self.assertEqual([(r['season'], r['share'], r['value']) for r in S.card(self.build(), 'A', [(2001, 0.40049, 82), (2002, 1.0, 28)])], [(2001, 0.4, 40), (2002, 1.0, -15)])


CODE = {'BKN': 'BRK', 'CHA': 'CHO', 'PHX': 'PHO'}               # the page's team codes, and the files'
PAGE = {v: k for k, v in CODE.items()}


@unittest.skipUnless(BUILT, 'needs the built cards')
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cards = [load(f'g/{os.path.basename(f)}') for f in sorted(glob.glob(os.path.join(PUB, 'g', '*.json.gz')))]
        cls.spells = [(g, s) for g in cls.cards for s in g['spells']]
        cls.rows, cls.books = {}, {}
        for g, s in cls.spells:
            for r in s['season_ranks']:
                cls.rows.setdefault((s['team'], r['season']), []).append(r)
            for p in s['portfolio']:
                cls.books.setdefault((s['team'], p['date']), p['value'])
        cls.today = max(d for _, d in cls.books)
        # a July 1 when a source says nobody had the job (facts.VACANT: Portland, 1994) is on no GM's chart: what the club held that day, asset by
        # asset from the holdings themselves
        import facts
        import gm5
        gaps = [(f"{v['from'][:4]}-07-01", v['team'], v['from'], v['to']) for v in facts.VACANT]
        # and a team between GMs today (credit.py names it; tests_pickledger.py checks that it is a real vacancy, B643): today, and
        # any July 1 since he left
        for v in load('index.json.gz')['meta']['open_vacancies']:
            t = CODE.get(v['team'], v['team'])
            gaps += [(d, t, v['since'], cls.today) for d in {f"{y}-07-01" for y in range(int(v['since'][:4]), int(cls.today[:4]) + 1)} | {cls.today}]
        for d, team, since, to in gaps:
            t = PAGE.get(team, team)
            if since <= d <= to and (t, d) not in cls.books:
                H = gm5.held(gm5.holdings([(d, team)])[(d, team)], d, team)
                each = {a: sum(x / 1.05 ** (y - gm5.GR.season_of(d)) for y, x in gm5.beyond(gm5.weighted(a, d, team)[0], a, d, team)) for a in H}
                cls.books[(t, d)] = sum(x for a, x in each.items() if x > 0.5 or x < -0.5 and a.startswith('owe:'))      # the chart lists no asset under zero but a debt

    def test_every_tenure_has_its_seasons(self):
        for g, s in self.spells:
            self.assertTrue(s['season_ranks'] or s['seasons'] < 0.1, f"{g['name']} {s['team']}")

    def test_two_gms_of_one_season_see_the_same_row(self):
        for k, L in self.rows.items():
            self.assertEqual(len({json.dumps({x: v for x, v in r.items() if x != 'share'}, sort_keys=True) for r in L}), 1, k)

    def test_again_from_the_published_tables(self):
        # a second calculation: the floor from the Data Room's gm_seasons (a tenure's production over its share), less the payroll on the
        # row (worked out again in test_payroll_again), the books from the portfolio charts on the cards, and the places by sorting
        floor = {}
        for f in glob.glob(os.path.join(PUB, 'data', 'gm_seasons', '*.json.gz')):
            d = json.load(gzip.open(f))
            for r in (dict(zip(d['columns'], x)) for x in d['rows']):
                k = (r['team'], int(d['season'][:4]) + 1)
                if r['share'] > floor.get(k, (0, 0.05))[1]:
                    floor[k] = (r['produced_margin'] / r['share'], r['share'])
        self.assertEqual(set(floor), set(self.rows))
        by = collections.defaultdict(list)
        for (t, y), (f, _) in floor.items():
            r = self.rows[(t, y)][0]
            v = f - r['payroll'] + self.books[(t, self.today if r['so_far'] else f'{y}-07-01')] - self.books[(t, f'{y - 1}-07-01')]
            self.assertLess(abs(v - r['value']), 1.6, (t, y))                                    # both tables are rounded
            by[y].append((v, t, r))
        for y, L in by.items():
            self.assertTrue(all(r['of'] == len(L) for _, _, r in L), y)
            for v, t, r in L:
                above = sum(o - v > 3.2 for o, _, _ in L), sum(o - v > -3.2 for o, _, _ in L)          # the place, give or take teams within rounding
                self.assertTrue(above[0] < r['rank'] <= above[1], (t, y, r['rank'], above))
        self.assertEqual([len(by[y]) for y in (1980, 1990, 1996, 2005, 2026)], [22, 27, 29, 30, 30])

    def test_totals(self):
        # a season's floor points add to zero over a league that played the same number of games each (2019-20's restart did not: 63 to
        # 75 games, and only the games-weighted sum is zero there; nor has a season under way), and a franchise's books telescope: every season's change adds to last less first
        F, P = collections.defaultdict(list), collections.defaultdict(list)
        under = {y: L[0]['so_far'] for (_, y), L in self.rows.items()}
        T = collections.defaultdict(list)
        for (t, y), L in self.rows.items():
            F[y].append(L[0]['floor'])
            P[y].append(L[0]['payroll'])
            T[t].append(L[0])
        for y, L in F.items():
            if y != 2020 and not under[y]:
                self.assertLess(abs(sum(L) / len(L)), 0.5, y)
                # and so do its payrolls. Until 2004-05 there were 29 teams, and what they owed for 2005-06 on is read against the 30 who then
                # paid (Charlotte's first front office was handed nothing), which moves every team alike and no place
                self.assertLess(abs(sum(P[y])), (0.06 if y >= 2005 else 16) * len(P[y]), y)
        for t, L in T.items():
            L.sort(key=lambda r: r['season'])
            if [r['season'] for r in L] == list(range(L[0]['season'], L[0]['season'] + len(L))):
                self.assertLess(abs(sum(r['books'] for r in L) - (L[-1]['closed'] - L[0]['opened'])), 0.1 * len(L) + 0.1, t)

    def test_payroll_again(self):
        """A season's payroll from the raw files by other code: what it paid above the average of the 30, less what was owed for it on the July 1
        before, and what the seasons after it owed at its end more than at its start, 5% a year."""
        import gm5
        from tests_payroll import GR_team, books, fifth
        PR, B = gm5.PR, books()
        now = max(B)
        for y in (2012, 2019, 2024, now):
            teams = sorted(CODE.get(t, t) for t, k in self.rows if k == y)
            days = (f'{y - 1}-07-01', self.today if y == now else f'{y}-07-01')
            owed = [{t: PR.owed(t, d) for t in teams} for d in days]
            for t in teams:
                part = gm5.played_share(t, y, days[1]) if y == now else 1
                pay, cap = B[y][GR_team(t, y)]
                spent = (pay - sum(v for v, _ in B[y].values()) / 30) / cap / 0.2 * fifth(y)
                above = lambda o, k: (o[t][k] - sum(x[k] for x in o.values()) / 30) / 0.2 * fifth(min(k, now))
                a = sum(above(owed[0], k) / 1.05 ** (k - y) for k in range(y, y + 16))
                b = sum(above(owed[1], k) / 1.05 ** (k - y - (y < now)) for k in range(y + 1, y + 16)) if y < now else above(owed[1], y) * (1 - part) + sum(above(owed[1], k) / 1.05 ** (k - y) for k in range(y + 1, y + 16))
                self.assertAlmostEqual(self.rows[(PAGE.get(t, t), y)][0]['payroll'], spent * part + b - a, delta=0.6, msg=(t, y))

    def test_places_run_from_first_to_last(self):
        by = collections.defaultdict(list)
        for (t, y), L in self.rows.items():
            by[y].append((L[0]['rank'], -L[0]['value'], L[0]['of']))
        for y, L in by.items():
            L.sort()
            self.assertEqual(L[0][0], 1)
            self.assertEqual([v for _, v, _ in L], sorted(v for _, v, _ in L), y)
            self.assertLessEqual(L[-1][0], L[-1][2])

    def test_hand_checked(self):
        R = lambda t, y: self.rows[(t, y)][0]
        # the best floor of its season: 1995-96 Bulls (72-10), 2007-08 Celtics (66-16), 2024-25 Thunder (68-14)
        self.assertEqual([R(*k)['floor_rank'] for k in (('CHI', 1996), ('BOS', 2008), ('OKC', 2025))], [1, 1, 1])
        # Dallas 2024-25 traded Luka Doncic: in the bottom third, for the books far more than the floor, even with Cooper Flagg, picked first that
        # June (on the rating of Dec 23, 2026 his pick alone is worth 1,536: 22nd of 30 with him; bottom five on the rating before). 4.8 times
        # the floor, 5 before a man's points past his deal counted only beyond his next pay
        d = R('DAL', 2025)
        self.assertTrue(d['rank'] >= 21 and d['books_rank'] >= 21 and d['floor_rank'] < 25 and d['books'] < 4 * d['floor'] < 0)
        # champions spending their players' best years: the Celtics' books shrank in 2007-08, first on the floor and not in all
        b = R('BOS', 2008)
        self.assertTrue(b['books'] < 0 and b['books_rank'] > 10 and b['rank'] > 1)
        # Oklahoma City 2023-24, second on the floor and in the top ten on the books (fifth now; the place moves when a
        # star's worth past his deal is measured again), level with Golden State at the top once payroll counts: it added less to what it owes
        # than most did (worked out again in test_payroll_again); its printed figures added by hand. The two are 2 to 12 points apart of
        # nearly 1,500 (Golden State ahead since B650: the top-55 protected Charlotte second it held that summer had counted as a full one),
        # so nobody else may pass it, and which of them is first is left to the ranks worked out again above
        o, g = R('OKC', 2024), R('GSW', 2024)
        self.assertEqual((sorted((o['rank'], g['rank'])), o['floor_rank'], o['books_rank'] <= 10), ([1, 2], 2, True))
        self.assertLess(abs(o['value'] - g['value']), 40)
        self.assertAlmostEqual(o['floor'] + o['closed'] - o['opened'] - o['payroll'], o['value'], delta=0.21)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
