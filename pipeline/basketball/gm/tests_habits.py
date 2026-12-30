"""
tests_habits.py — habits.py: how often a GM does each thing against the league of his own seasons, and how each player
reached the team that holds him.

    python3 tests_habits.py           the rules, on small made-up spells (no data needed)
    python3 tests_habits.py built     also hand-checked arrivals, and every habit worked out a second time from the
                                      published tables (public/gms/data) by separate code
"""
import collections, glob, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import habits as HB  # noqa: E402

BUILT = 'built' in sys.argv[1:]
PUB = os.path.join(HERE, '..', '..', '..', 'public', 'gms')
read = lambda f: json.loads(gzip.open(f).read())


def ev(a, date, frm, to, kind):
    return {'asset': 'player:' + a, 'date': date, 'from': frm, 'to': to, 'kind': kind}


class Rules(unittest.TestCase):
    def test_a_rate_is_a_season_and_the_norm_is_his_own_seasons(self):
        S = {'A': {'shares': {2001: 1.0, 2002: 1.0}, 'counts': {2001: {'trades': 6}, 2002: {'trades': 2}}},
             'B': {'shares': {2001: 1.0, 2002: 0.5}, 'counts': {2001: {'trades': 2}}},
             'C': {'shares': {2001: 1.0, 2002: 1.5}, 'counts': {2002: {'trades': 1}}}}
        out, n = HB.habits(S)
        self.assertEqual((n, sorted(out)), (2, ['A', 'C']))                                 # B: a season and a half in charge
        self.assertEqual(out['A']['trades'], {'rate': 4.0, 'league': 1.83, 'n': 8, 'pct': 100})   # league 8/3 in 2001, 3/3 in 2002
        self.assertEqual(out['C']['trades']['league'], 1.67)                                # (8/3 x 1 + 1 x 1.5) / 2.5
        self.assertEqual(out['C']['trades']['pct'], 0)

    def test_firsts_are_counted_in_trades_only(self):
        A = {'pick:2030:1:AAA': {'round': 1}, 'pick:2030:2:AAA': {'round': 2}}
        t = {'type': 'trade', 'out': ['pick:2030:1:AAA', 'pick:2030:2:AAA'], 'in': ['player:x']}
        self.assertEqual({k: v for k, v in HB.counts(t, A).items() if v}, {'trades': 1, 'firsts_out': 1})
        self.assertEqual(dict(HB.counts({'type': 'draft', 'in': ['pick:2030:1:AAA']}, A)), {})

    def test_how_a_player_arrived(self):
        E = [ev('a', '2020-06-20', 'DRAFT', 'AAA', 'drafted'), ev('a', '2020-07-06', 'AAA', 'BBB', 'trade'), ev('a', '2024-07-06', 'POOL', 'BBB', 're-sign'),
             ev('b', '2020-06-20', 'DRAFT', 'AAA', 'drafted'), ev('b', '2021-02-01', 'AAA', 'BBB', 'trade'),
             ev('c', '2020-07-01', 'POOL', 'BBB', 'sign'), ev('c', '2021-01-01', 'BBB', 'POOL', 'waive')]
        arr = HB.arrivals(E, {})
        self.assertEqual(HB.arrival(arr, 'player:a', 'BBB', '2025-01-01'), ('drafted', '2020-07-06'))   # a draft-night trade; re-signing him is not an arrival
        self.assertEqual(HB.arrival(arr, 'player:b', 'BBB', '2025-01-01'), ('trade', '2021-02-01'))
        self.assertEqual(HB.arrival(arr, 'player:c', 'BBB', '2020-12-31'), ('signed', '2020-07-01'))
        self.assertIsNone(HB.arrival(arr, 'player:c', 'BBB', '2021-02-01'))                             # waived


@unittest.skipUnless(BUILT, 'needs the built files (python3 tests_habits.py built)')
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = {os.path.basename(f)[:-8]: read(f) for f in glob.glob(os.path.join(PUB, 'g', '*.json.gz'))}
        cls.idx = read(os.path.join(PUB, 'index.json.gz'))

    def rows(self, table):
        for f in sorted(glob.glob(os.path.join(PUB, 'data', table, '*.json.gz'))):
            d = read(f)
            for r in d['rows']:
                yield int(os.path.basename(f)[:4]) + 1, dict(zip(d['columns'], r))

    def test_arrivals_by_hand(self):
        okc = {a['label']: (a['how'], a['since']) for a in next(s for s in self.g['prestsa99x']['spells'] if s['active'])['left_list'] if a['kind'] == 'player'}
        self.assertEqual(okc['Shai Gilgeous-Alexander'], ('trade', '2019-07-10'))        # the Paul George trade
        self.assertEqual(okc['Chet Holmgren'], ('drafted', '2022-06-23'))
        self.assertEqual(okc['Jalen Williams'], ('drafted', '2022-06-23'))               # the Clippers' pick, used by Oklahoma City

    def test_the_mix_adds_up_to_the_book(self):
        for f, g in self.g.items():
            for s in g['spells']:
                if s.get('built') and s['portfolio'] and s['active']:
                    self.assertAlmostEqual(sum(s['built'].values()), s['portfolio'][-1]['value'], delta=2.0, msg=f)

    def test_title_chances_match_the_season_table(self):
        T = {(r['person_id'], r['team'], y): r['title_chance'] for y, r in self.rows('gm_seasons')}
        n = 0
        for g in self.g.values():
            for s in g['spells']:
                for y, v in s['title_chances'].items():
                    self.assertAlmostEqual(v, T[(g['id'], s['team'], int(y))], delta=0.0001)
                    n += 1
        self.assertGreater(n, 1200)

    def test_every_habit_a_second_way(self):
        # from the two published tables alone: who is credited is read back from the text of `credited`
        last = int(self.idx['meta']['habits']['through'][:4]) + 1
        TYPE = {'trade': 'trades', 'sign-and-trade': 'trades', 'signing': 'signings', 'waiver': 'signings', 'release': 'signings', 'waiver claim': 'signings',
                're-signing': 'kept', 'extension': 'kept', 'left in free agency': 'let_go'}
        share, name, did = {}, {}, collections.Counter()
        for y, r in self.rows('gm_seasons'):
            if y <= last:
                share[(r['person_id'], r['team'], y)] = r['share']
            name[(r['person'], r['team'])] = r['person_id']
        for y, r in self.rows('gm_decisions'):
            for p in (r['credited'] or '').split(' | '):
                if ':' in p and r['type'] in TYPE and not (r['at_time_note'] or '').startswith('no grade of its own'):        # a pick's first contract (B481)
                    who, w = p.rsplit(':', 1)
                    y_ = int(r['agreed'][:4]) + (r['agreed'][5:7] >= '07')
                    did[(name.get((who, r['team'])), r['team'], y_, TYPE[r['type']])] += float(w)
        n = 0
        for h in ('trades', 'signings', 'kept', 'let_go'):
            num, den = collections.Counter(), collections.Counter()
            for (p, t, y), s in share.items():
                num[y] += did[(p, t, y, h)]
                den[y] += s
            for g in self.g.values():
                for s in g['spells']:
                    if not s.get('habits') or sum(x['team'] == s['team'] for x in g['spells']) > 1:
                        continue                                     # the table does not tell two spells with one team apart
                    ys = [(y, w) for (p, t, y), w in share.items() if p == g['id'] and t == s['team']]
                    w_ = sum(w for _, w in ys)
                    self.assertAlmostEqual(s['habits'][h]['rate'], sum(did[(g['id'], s['team'], y, h)] for y, _ in ys) / w_, delta=0.06 + 0.02 * s['habits'][h]['rate'], msg=f"{g['name']} {s['team']} {h}")
                    self.assertAlmostEqual(s['habits'][h]['league'], sum(w * num[y] / den[y] for y, w in ys) / w_, delta=0.25, msg=f"{g['name']} {s['team']} {h} league")
                    n += 1
        self.assertGreater(n, 600)

    def test_the_pool(self):
        P = [s['habits'] for g in self.g.values() for s in g['spells'] if s.get('habits')]
        self.assertEqual(len(P), self.idx['meta']['habits']['spells'])
        for h in self.idx['meta']['habits']['kinds']:
            xs = sorted(x[h]['pct'] for x in P)
            self.assertEqual((xs[0], xs[-1] >= 97), (0, True))
            self.assertEqual(xs, sorted(xs))


if __name__ == '__main__':
    unittest.main(argv=[a for a in sys.argv if a != 'built'], verbosity=1, warnings='ignore')
