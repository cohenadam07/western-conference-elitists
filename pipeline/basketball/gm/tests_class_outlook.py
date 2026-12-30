"""
tests_class_outlook.py — the class outlook (class_outlook.py) and the college number behind the class values (college_box.py, B480), on the built file.

A second calculation by a different route: the published class file against each class added up again here from the season tables
(player value and VORP), the straight line for classes in progress worked out by hand, and the ranks before each draft from NBA Draft
Savant's ages and CBB Savant's season files, not from prospects.json. Then hand-checked cases and what must happen when the list is
old, a class has too few college men, or a season is missing.

    python3 tests_class_outlook.py      # after build_page.py
"""
import collections, copy, gzip, json, os, re, unittest

import classes
import class_outlook as C
import college_box
import grade as G

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
BUILT = json.loads(gzip.open(os.path.join(ROOT, 'public', 'gms', 'class-outlook.json.gz')).read())
BY = {c['year']: c for c in BUILT['classes']}
LAST = G.NOW_SEASON - 1                                    # the last season that is over
PLAIN = lambda s: college_box.key(s)


def line(xs, ys, x):
    """Least squares by hand."""
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    b = sum((p - mx) * (q - my) for p, q in zip(xs, ys)) / sum((p - mx) ** 2 for p in xs)
    return my + b * (x - mx)


class Play(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.drafts = collections.defaultdict(list)
        for a in G.DRAFT_DAY:
            y = G.A[a]['drafted'][0]
            if 2000 <= y < LAST:
                cls.drafts[y].append(a)

    def test_player_value_again(self):
        """Classes with five seasons behind them: every man's seasons straight from the value table, a negative five years counted as none."""
        tot = {y: sum(max(0, sum(G.VAL.get((G.vid_of(a), s)) or 0 for s in range(y + 1, y + 6))) for a in A) for y, A in self.drafts.items() if y + 5 <= LAST}
        done = [y for y in BY if BY[y]['final']]
        self.assertEqual(sorted(done), sorted(y for y in tot if y >= 2014))
        # each is a share of the average of all the classes shown, so any two finished ones stand in the ratio of their totals
        for y in done:
            self.assertAlmostEqual((100 + BY[y]['value']) / (100 + BY[done[0]]['value']), tot[y] / tot[done[0]], delta=0.02, msg=y)

    def test_vorp_again(self):
        V = collections.defaultdict(dict)
        for f in ('savant-data.json', 'savant-current.json'):
            for s, d in json.load(open(os.path.join(ROOT, 'public', f)))['data'].items():
                for p in d['players']:
                    v = ((p['m'].get('vorp') or {}).get('season') or {}).get('v')
                    if v is not None:
                        V[PLAIN(p['name'])][int(s[:4]) + 1] = v
        def give(y, n):
            return sum(max(0, sum(V[PLAIN(G.A[a].get('name') or '')].get(s, 0) for s in range(y + 1, y + 1 + n))) for a in self.drafts[y])
        old = [y for y in self.drafts if y + 5 <= LAST]
        end = {y: give(y, 5) for y in old}
        for y in range(max(old) + 1, LAST):
            n = LAST - y
            end[y] = line([give(o, n) for o in old], [end[o] for o in old], give(y, n))
        mean = sum(end[y] for y in BY) / len(BY)
        for y, c in BY.items():
            self.assertAlmostEqual(c['vorp'], 100 * (end[y] / mean - 1), delta=0.51, msg=y)

    def test_totals_and_order(self):
        C_ = BUILT['classes']
        self.assertEqual([c['play'] for c in C_], sorted((c['play'] for c in C_), reverse=True))
        for k in ('play', 'value', 'vorp'):
            self.assertLess(abs(sum(c[k] for c in C_)), len(C_), k)                  # each is measured against their average
        self.assertEqual(sorted(BY), list(range(2014, LAST)))
        self.assertTrue(all(-100 < c['play'] < 150 for c in C_))
        self.assertGreater(BUILT['agree'], 0.8)

    def test_cases(self):
        self.assertEqual(BUILT['classes'][0]['year'], 2018)                            # Doncic, Gilgeous-Alexander, Brunson
        self.assertEqual(set(BY[2018]['best']), {'Luka Dončić', 'Shai Gilgeous-Alexander', 'Trae Young'})
        self.assertFalse(BY[2025]['final'])
        self.assertTrue(BY[2020]['final'])


class Before(unittest.TestCase):
    def test_ranks_again(self):
        """From NBA Draft Savant's ages and CBB Savant's season files."""
        D = [p for p in json.load(open(os.path.join(ROOT, 'public', 'data.json')))['players'] if p['draft_year'] >= 2014 and p['draft_pick'] <= 10]
        usual = [x['box'] for x in classes.players() if x.get('box') is not None]
        usual, tot = sum(usual) / len(usual), collections.defaultdict(list)
        for p in D:
            y = p['draft_year']
            d = json.loads(gzip.open(os.path.join(ROOT, 'public', 'cbb', 's', f'{y - 1}-{y % 100:02d}.json.gz')).read())
            i = [k for k, q in enumerate(d['players']) if PLAIN(q[1]) == PLAIN(p['name'])]
            age = (p['m'].get('age') or {}).get('v')
            if i and age:
                k = max(i, key=lambda k: d['players'][k][10])
                m = d['players'][k][10]
                tot[y].append((m * d['values']['bi']['r'][k] + 200 * usual) / (m + 200) - 0.5 * (age - 19.5))
        mean = {y: sum(v) / len(v) for y, v in tot.items() if len(v) >= 7}
        want = {y: i + 1 for i, y in enumerate(sorted(mean, key=mean.get, reverse=True))}
        got = {c['year']: c['before'] for c in BUILT['classes'] + BUILT['waiting']}
        self.assertEqual({y: b['rank'] for y, b in got.items() if 'rank' in b}, want)
        self.assertEqual({y: b['rated'] for y, b in got.items()}, {y: len(v) for y, v in tot.items()})
        self.assertTrue(all(b['of'] == len(mean) for b in got.values() if 'rank' in b))

    def test_too_few_college_men_is_not_a_rank(self):
        """2023: Wembanyama, Henderson and the Thompsons did not play college ball."""
        self.assertEqual(BY[2023]['before'], {'rated': 5})
        P, keep = classes.players(), classes.players
        for x in [x for x in P if x['y'] == 2018 and x['pick'] <= 10][:4]:
            x.pop('box', None)
        classes.players = lambda: P
        try:
            self.assertNotIn('rank', C.before()[2018])
        finally:
            classes.players = keep

    def test_wce_boards_are_the_ones_on_the_site(self):
        s = open(os.path.join(ROOT, 'src', 'data', 'content.js'), encoding='utf8').read()
        for y, rows in json.load(open(C.BOARDS))['boards'].items():
            b = s[s.index(f'PROSPECTS_{y} = ['):]
            b = b[:b.index('\n]')]
            self.assertEqual(b.count('rank: '), len(rows), y)
            for r in rows:
                part = b[re.search(rf"rank: {r['rank']},", b).start():]
                self.assertRegex(part[:400], re.escape(r['name']))
                self.assertEqual(re.search(r"grade: '([^']+)'", part).group(1), r['grade'], r['name'])
        self.assertEqual(BY[2025]['wce'][0], ['A+', ['Cooper Flagg']])


class CollegeBox(unittest.TestCase):
    P = classes.players()

    def test_file_is_what_the_code_makes(self):
        """The file is a yearly copy, and CBB Savant goes on correcting old seasons (Dec 24, 2026: 16 men moved by less than 0.2 when it
        relaunched). So a small correction there does not stop GM Savant's refresh; another set of men, or a number half a point off, does."""
        again = copy.deepcopy(self.P)
        college_box.add(again)
        apart = 0
        for a, b in zip(again, self.P):
            self.assertEqual(set(a), set(b), b['name'])
            self.assertEqual({k: v for k, v in a.items() if k not in ('box', 'box_min')}, {k: v for k, v in b.items() if k not in ('box', 'box_min')})
            if a != b:
                apart += 1
                self.assertLess(abs(a['box'] - b['box']), 0.5, b['name'])
        self.assertLess(apart, 60, 'CBB Savant changed its past seasons: run college_box.py, classes.py and the grades again')

    def test_one_scale(self):
        """The bug: on the same play, BPM from 2022 on read lower than before 2021. The number used now is one source throughout."""
        import numpy as np
        both = [x for x in self.P if x.get('bpm') is not None and x.get('box') is not None and not x.get('box_est')]
        a, b = np.polyfit([x['box'] for x in both if x['y'] <= 2020], [x['bpm'] for x in both if x['y'] <= 2020], 1)
        gap = lambda f: np.mean([x['bpm'] - a * x['box'] - b for x in both if f(x['y'])])
        self.assertLess(gap(lambda y: y >= 2022), -1)
        self.assertLess(abs(gap(lambda y: y <= 2020)), 0.05)
        self.assertTrue(all('box' in x for x in self.P if x['college']))
        self.assertEqual({x['y'] for x in self.P if x.get('box_est')} - {2012, 2013}, {2014})        # Hairston, who spent that season in the G League

    def test_a_short_season_says_little(self):
        w = {x['name']: classes.weight(x) for x in self.P}
        self.assertLess(w['James Wiseman'], 0.3)                                       # 69 minutes
        self.assertGreater(w['Cooper Flagg'], 0.8)

    def test_missing_season_is_missing(self):
        self.assertIsNone(college_box.season(2012))
        x = [{'y': 2024, 'name': 'Nobody Atall', 'college': True, 'bpm': 5.0, 'age': 20}]
        college_box.add(self.P[:200] + x)
        self.assertNotIn('box', x[0])                                                   # after 2020 it is never made from BPM


class Next(unittest.TestCase):
    N = json.load(open(C.NEXT))

    def test_an_old_list_is_not_shown(self):
        self.assertIn('players', C.upcoming(self.N['through']))
        self.assertEqual(set(C.upcoming('2027-02-06')), {'year', 'hide_after', 'line'})
        self.assertIsNone(C.upcoming('2027-06-02'))

    def test_list_holds_together(self):
        L = [p['lottery'] for p in self.N['players']]
        self.assertEqual(L, sorted(L, reverse=True))
        self.assertTrue(all(0 < v < 100 for v in L))
        self.assertLessEqual(self.N['through'], self.N['drop_after'])

    def test_in_no_grade(self):
        for f in ('grade.py', 'gm5.py', 'picks.py', 'classes.py', 'pickledger.py', 'whatif.py'):
            self.assertNotIn('class_outlook', open(os.path.join(HERE, f)).read(), f)


if __name__ == '__main__':
    unittest.main()
