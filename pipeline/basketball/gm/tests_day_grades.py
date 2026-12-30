"""
tests_day_grades.py: GMs ranked "at the time", on what our models projected the day of each move and nothing that came after
(day_grades.py; Adam, Dec 29 2026). The toy cases need no data; the rest read a finished build.

    python3 tests_day_grades.py          # after gm5.py
"""
import collections, json, math, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, 'out')
import day_grades as DG  # noqa: E402

load = lambda f: json.load(open(os.path.join(OUT, f)))
D = {d['decision_id']: d for d in load('gm_decisions.json')}
J = load('day_grades.json')
G, META = J['grades'], J['meta']
S = load('gm_spells.json')
PICK = lambda name, year: next(d for d in D.values() if d['type'] == 'draft' and d['player'] == name and d['agreed'][:4] == str(year))


class Missed(unittest.TestCase):
    """Adam's rule for a draft with no boards: "The later after your pick a player who turned out really good goes, the less it should hurt you"."""

    def test_by_hand(self):
        # the 1st pick gave 1,000. The 2nd gave 3,000: 2,000 more, no other team passed. The 10th gave 4,000: 3,000 more, but eight more teams passed
        p, who = DG.missed(1, 1000, [(2, 3000, 'next'), (10, 4000, 'later')])
        self.assertEqual((p, who), (2000, 'next'))
        self.assertAlmostEqual(DG.missed(1, 1000, [(10, 4000, 'later')])[0], 3000 * math.exp(-8 / DG.FADE), places=6)
        self.assertEqual(DG.missed(1, 3000, [(2, 3000, 'same'), (3, 10, 'worse')]), (0.0, None))
        self.assertEqual(DG.missed(5, 0, [(4, 3000, 'taken before him')]), (0.0, None))

    def test_the_later_he_went_the_less_it_hurts(self):
        x = [DG.missed(1, 500, [(s, 2500, 'him')])[0] for s in range(2, 61)]
        self.assertTrue(all(a > b > 0 for a, b in zip(x, x[1:])))

    def test_real_ones(self):
        self.assertEqual(META['missed'][PICK('Sam Bowie', 1984)['decision_id']], 'Michael Jordan')
        old = {i: g for i, g in G.items() if g[2] == 'slot and who was left'}
        self.assertEqual(D[min(old, key=lambda i: old[i][0])]['player'], 'Sam Bowie')
        for name, y in (('LeBron James', 2003), ('Dirk Nowitzki', 1998), ('Michael Jordan', 1984)):       # nobody better was left
            i = PICK(name, y)['decision_id']
            self.assertNotIn(i, META['missed'])
            self.assertGreater(G[i][0], 0)
        self.assertGreater(G[PICK('Michael Olowokandi', 1998)['decision_id']][0], G[PICK('Darko Miličić', 2003)['decision_id']][0])     # Carter went 5th, Wade 5th: Wade gave more

    def test_the_fade_is_what_the_boards_show(self):
        """Where there are boards: how often a man who turned out better was ranked above the one taken, by how much later he went."""
        year = collections.defaultdict(list)
        for d in D.values():
            if d['type'] == 'draft' and 2010 <= int(d['agreed'][:4]) <= 2021 and d.get('consensus_rank'):
                year[d['agreed'][:4]].append(d)
        n, h = collections.Counter(), collections.Counter()
        for ds in year.values():
            for a in ds:
                for b in ds:
                    k = b['slot'] - a['slot']
                    if k > 0 and max(0, b['outcome']) > max(0, a['outcome']):
                        n[k] += 1
                        h[k] += b['consensus_rank'] < a['consensus_rank']
        share = lambda lo, hi: sum(h[k] for k in range(lo, hi)) / sum(n[k] for k in range(lo, hi))
        near, at = share(1, 4), lambda lo, hi: sum(n[k] * math.exp(-(k - 1) / DG.FADE) for k in range(lo, hi)) / sum(n[k] for k in range(lo, hi))
        self.assertGreater(near, 0.3)
        for lo, hi in ((4, 9), (9, 15), (15, 25), (25, 40)):
            self.assertAlmostEqual(share(lo, hi), near * at(lo, hi) / at(1, 4), delta=0.09, msg=f'{lo} to {hi} picks later')


class NoResults(unittest.TestCase):
    def test_what_became_of_a_player_changes_nothing_but_a_draft_without_boards(self):
        """The grades that read a result are the drafts with no boards, and only those."""
        ds = [dict(d) for d in D.values()]
        a, _ = DG.picks(ds)
        for d in ds:
            if d['type'] == 'draft':
                d['outcome'], d['turned_out'] = -(d['outcome'] or 0), 0
        b, _ = DG.picks(ds)
        self.assertTrue(all(a[i] == b[i] for i in a if a[i][1] == 'boards'))
        self.assertGreater(sum(1 for i in a if a[i][1] == 'boards'), 1000)
        self.assertTrue(any(a[i] != b[i] for i in a if a[i][1] != 'boards'))
        src = open(os.path.join(HERE, 'day_grades.py')).read().split('import collections', 1)[1]
        for word in ("'turned_out'", 'produced', 'grade_turned_out', 'realized'):
            self.assertNotIn(word, src)


class Adds(unittest.TestCase):
    def test_a_trade_is_its_grade_after_pay(self):
        """A second calculation: trade_pay.py's own grade on the day, wherever every salary is on file."""
        T, n = load('trade_pay.json')['trades'], 0
        for i, p in T.items():
            if 'note' not in p and p['at_time'] is not None and D[i]['type'] == 'trade':
                self.assertAlmostEqual(G[i][0], p['at_time'], delta=0.11, msg=i)
                n += 1
        self.assertGreater(n, 1900)

    def test_the_average_deal_and_pick_is_nought(self):
        for kind in ('signing', 're-signing', 'extension'):
            v = [g[0] for i, g in G.items() if D[i]['type'] == kind]
            self.assertLess(abs(sum(v) / len(v)), 0.05, kind)
        for basis in ('boards', 'slot and who was left'):
            v = [g[0] for i, g in G.items() if g[2] == basis]
            self.assertLess(abs(sum(v) / len(v)), 8, basis)
        self.assertTrue(0.05 < META['shrink'] < 0.4 and 0.15 < META['old_draft_scale'] < 0.45, META)

    def test_a_job_is_the_sum_of_its_moves(self):
        """A second calculation, from the credit file: every ranked job's points and titles."""
        T = {t['tenure_id']: t['person_id'] for t in load('gm_tenures.json')}
        by = collections.defaultdict(list)
        for i, g in G.items():
            for p in D[i]['credit']['people']:
                by[(T.get(p['tenure_id'], p['tenure_id']), D[i]['team'])].append((D[i]['agreed'], p['weight'], g))
        for s in S:
            mine = [(w, g) for day, w, g in by[(s['person_id'], s['team'])] if s['start'] <= day <= (s['end'] or '9999')]
            who, o = f"{s['person']} {s['team']} {s['start']}", s['on_the_day']
            self.assertAlmostEqual(o['points'], sum(w * g[0] for w, g in mine if g[0] is not None), delta=0.3, msg=who)
            self.assertAlmostEqual(o['titles'], sum(w * g[1] for w, g in mine if g[0] is not None), delta=0.001, msg=who)
            self.assertAlmostEqual(o['points'], sum(o['by'].values()), delta=0.21, msg=who)
            self.assertAlmostEqual(o['not_projected'], sum(w for w, g in mine if g[0] is None), delta=0.02, msg=who)

    def test_who_is_ranked(self):
        self.assertTrue(all(s['on_the_day']['ranked'] for s in S if s['active'] and s['ranked'] and s['on_the_day']['moves']))
        self.assertGreater(sum(s['on_the_day']['ranked'] for s in S), 200)
        for s in S:
            if s['end'] and s['end'] < '1985':       # no projection sees a trade that early
                self.assertFalse(s['on_the_day']['ranked'] and s['on_the_day']['by']['trades'], s['person'])


if __name__ == '__main__':
    unittest.main()
