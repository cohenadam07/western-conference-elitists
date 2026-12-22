"""
tests_web.py built — the trade web (public/gms/web.json), counted again from the ledger by other code.

    python3 tests_web.py built      # after build_page.py; about 10 seconds
"""
import collections, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
W = json.load(gzip.open(os.path.join(HERE, '..', '..', '..', 'public', 'gms', 'web.json.gz')))
S, A, T = W['stays'], W['assets'], W['trades']
N = range(len(S['in']))
CODE = {'BRK': 'BKN', 'CHO': 'CHA', 'PHO': 'PHX'}
E = json.load(open(os.path.join(OUT, 'ledger_events.json')))
KIND = {k: v.get('kind') for k, v in json.load(open(os.path.join(OUT, 'ledger_assets.json'))).items()}
PIECES = [e for e in E if e['kind'] == 'trade' and KIND.get(e['asset']) in ('player', 'pick', 'swap')]


class Web(unittest.TestCase):
    def test_moves_by_team(self):
        """Every team's pieces in and out of every trade, from the raw events: a piece it both got and sent in one trade is none."""
        raw = collections.Counter()
        for e in PIECES:
            raw[(e['tx'], CODE.get(e['to'], e['to']), e['asset'])] += 1
            raw[(e['tx'], CODE.get(e['from'], e['from']), e['asset'])] -= 1
        want_in, want_out = collections.Counter(), collections.Counter()
        for (tx, team, _), n in raw.items():
            want_in[(tx, team)] += n > 0
            want_out[(tx, team)] += n < 0
        got_in = collections.Counter((T[S['t0'][i]][0], S['team'][i]) for i in N if S['t0'][i] >= 0)
        got_out = collections.Counter((T[S['t1'][i]][0], S['team'][i]) for i in N if S['t1'][i] >= 0)
        self.assertEqual(got_in, +want_in)
        self.assertEqual(got_out, +want_out)
        self.assertEqual(sum(got_in.values()), W['moves'])
        self.assertEqual({t[0] for t in T}, {tx for tx, _ in +want_in})

    def test_a_stay_has_one_way_in_and_one_way_out(self):
        for i in N:
            self.assertEqual((S['t0'][i] >= 0) + bool(S['came'][i]), 1, i)
            self.assertEqual((S['t1'][i] >= 0) + bool(S['went'][i]), 1, i)
            if S['from'][i] and S['to'][i]:
                self.assertLessEqual(S['from'][i], S['to'][i])
            if S['t0'][i] >= 0:
                self.assertEqual(S['from'][i], T[S['t0'][i]][1])

    def test_every_piece_has_its_own_address(self):
        self.assertEqual(len({str(x[2] or x[3]) for x in A}), len(A))

    def test_one_web(self):
        """The joined trades again, walked outward from the biggest group instead of merged."""
        by = collections.defaultdict(set)
        for i in N:
            for a in (S['in'][i], S['out'][i]):
                by[a] |= {t for t in (S['t0'][i], S['t1'][i]) if t >= 0}
        near = collections.defaultdict(set)
        for ts in by.values():
            for t in ts:
                near[t] |= ts
        left, best = set(range(len(T))), 0
        while left:
            todo, seen = [left.pop()], set()
            while todo:
                t = todo.pop()
                if t not in seen:
                    seen.add(t)
                    todo += near[t] - seen
            left -= seen
            best = max(best, len(seen))
        self.assertEqual(best, W['joined'])

    def test_chains_are_the_longest(self):
        """Forward in time: the most trades behind each piece a team has today, by a pass over its stays in date order."""
        for team in W['names']:
            mine = [i for i in N if S['team'][i] == team]
            deep = {}                                     # trade -> longest run of pieces sent into it
            for _ in range(60):
                was = dict(deep)
                for i in mine:
                    if S['t1'][i] >= 0:
                        deep[S['t1'][i]] = max(deep.get(S['t1'][i], 0), 1 + deep.get(S['t0'][i], 0))
                if was == deep:
                    break
            want = max((deep.get(S['t0'][i], 0) for i in mine if S['went'][i] == 'here' and S['t0'][i] >= 0), default=0)
            c = W['chains'].get(team, [])
            self.assertEqual(max(0, len(c) - 1), want, team)
            for a, b in zip(c, c[1:]):
                self.assertEqual(S['t1'][a], S['t0'][b])
                self.assertEqual(S['team'][a], S['team'][b])

    def test_points_second_calculation(self):
        import grade as GR
        rows = {(r['id'], r['y']): r['valuer'] if r['y'] < GR.NOW_SEASON else r['value'] * GR.ERA_LAST for r in json.load(open(os.path.join(OUT, 'model_seasons.json')))}
        back, n = {v: k for k, v in CODE.items()}, 0
        for i in list(N)[::9]:
            pid = A[S['out'][i]][2]
            if S['pts'][i] is None or not isinstance(pid, int) or S['in'][i] != S['out'][i] or not S['from'][i]:
                continue
            y0, y1 = GR.season_of(S['from'][i]), GR.season_of(S['to'][i] or GR.TODAY)
            if (pid, y0) in GR.SHARE or (pid, y1) in GR.SHARE:
                want = sum(rows.get((pid, y), 0) * GR.SHARE.get((pid, y), {}).get(back.get(S['team'][i], S['team'][i]), 0) for y in range(y0, y1 + 1))
                self.assertAlmostEqual(S['pts'][i], want, delta=0.11, msg=A[S['out'][i]][0])
                n += 1
        self.assertGreater(n, 300)

    def test_by_hand(self):
        """Trevor Ariza was traded 11 times; Garnett came to Boston in July 2007 and left for Brooklyn in July 2013, and
        Harden went from Oklahoma City to Houston in October 2012 for five pieces."""
        name = lambda n: {a for a, x in enumerate(A) if x[0] == n}
        ariza = name('Trevor Ariza')
        self.assertEqual(sum(S['t1'][i] >= 0 and S['out'][i] in ariza for i in N), 11)
        kg = [i for i in N if S['out'][i] in name('Kevin Garnett') and S['team'][i] == 'BOS']
        self.assertEqual([(S['from'][i][:7], S['to'][i][:7]) for i in kg], [('2007-07', '2013-07')])
        t = next(S['t1'][i] for i in N if S['out'][i] in name('James Harden') and S['team'][i] == 'OKC')
        self.assertEqual((T[t][1][:7], sum(S['t0'][i] == t and S['team'][i] == 'OKC' for i in N), sum(S['t0'][i] == t and S['team'][i] == 'HOU' for i in N)), ('2012-10', 5, 4))


if __name__ == '__main__':
    if sys.argv[1:2] != ['built']:
        sys.exit('tests_web.py built')
    unittest.main(argv=sys.argv[:1])
