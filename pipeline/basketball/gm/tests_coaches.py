"""
tests_coaches.py: a coach's wins are counted once, in his own hire, and never as a forecast (B461).

On the built state (out/), against sums made here from Coaching Savant's pages, not grade.py's own.

    python3 tests_coaches.py
"""
import collections
import json
import os
import sys
import unittest

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ.get('GM_OUT') or os.path.join(HERE, 'out')
import grade as GR  # noqa: E402

D = [d for d in json.load(open(os.path.join(OUT, 'gm_decisions.json'))) if d['type'] in ('coach hire', 'coach firing')]
HIRES, FIRINGS = [[d for d in D if d['type'] == t] for t in ('coach hire', 'coach firing')]
MV = GR.coach_moves_loaded()[0]
PAGES = GR.coach_pages()


def spells():
    """(the spell, its first season, did another man coach the team earlier that season, [(season, wins above talent, games / 82)])"""
    last = collections.defaultdict(list)
    for m in MV:
        last[m['team']].append(m)
    for m in MV:
        if m['coach'] not in PAGES:
            continue
        y0 = int(m['seasons'][0][:4]) + 1
        mid = any(x is not m and x['last'] < m['first'] and m['seasons'][0] in x['seasons'] for x in last[m['team']])
        rows = [(int(s[:4]) + 1, *PAGES[m['coach']][1][(m['team'], int(s[:4]) + 1)]) for s in m['seasons'] if (m['team'], int(s[:4]) + 1) in PAGES[m['coach']][1]]
        yield m, y0, mid, rows


class Coaches(unittest.TestCase):
    def test_wins_are_counted_once(self):
        self.assertGreater(len(FIRINGS), 200)
        for d in FIRINGS:
            self.assertEqual((d['at_time'], d['turned_out'], d['turned_out_note']), (None, None, GR.FIRING_NOTE), d['coach'])
        for d in HIRES:
            self.assertIsNone(d['at_time'], d['coach'])

    def test_every_hire_added_up_again(self):
        S = list(spells())
        first = [(v, g) for m, y0, mid, rows in S if mid for y, v, g in rows if y == y0 and g > 0]
        rate = sum(v for v, g in first) / sum(g for v, g in first)
        print(f'takeovers during a season: {len(first)}, {rate:.2f} wins per 82 games against talent')
        self.assertLess(rate, -2)
        by = {(d['team'], d['coach_id'], d['agreed']): d for d in HIRES}
        n = 0
        for m, y0, mid, rows in S:
            d = by.get((m['team'], m['coach'], m['hire']['date'])) if m['hire'] else None
            if not d or d['turned_out'] is None:
                continue
            k = sum(g for y, v, g in rows)
            want = k / (k + 15) * sum((v - (rate * g if mid and y == y0 else 0)) * 1.05 ** (y0 - y) for y, v, g in rows if y < y0 + 10) * 31.7
            self.assertAlmostEqual(d['turned_out'], want, delta=1.0, msg=f"{d['coach']} {d['team']} {d['agreed']}")
            n += 1
        self.assertGreater(n, 240)

    def test_hand_checked(self):
        """Milwaukee under Jon Horst, from the coaches' own pages: times 31.7 points a win, and the share his time there keeps."""
        BUD, GRI = 391 / 82, 43 / 82                                 # Budenholzer's five regular seasons in Milwaukee; Griffin's 43 games
        t = {(d['coach'], d['agreed'][:4]): d for d in HIRES if d['team'] == 'MIL'}
        self.assertFalse(t['Mike Budenholzer', '2018']['took_over_midseason'])
        self.assertTrue(t['Doc Rivers', '2024']['took_over_midseason'])
        # Their wins above talent per 82 on the pages: 16.75, 14.75, 6.77, 7.38, 9.04 and 5.0; 16.71, 14.63, 6.68, 7.32, 8.91 and 4.82 once
        # Coaching Savant counts points and possessions from the same games (B470). Any other number is a change nobody has checked.
        bud, gri = {5.0: (1536.2, 83.1), 4.82: (1524.4, 80.1)}[next(
            s['exp']['w_talent'] for p, _ in PAGES.values() if p['name'] == 'Adrian Griffin' for s in p['seasons'] if s['team'] == 'MIL')]
        self.assertAlmostEqual(t['Mike Budenholzer', '2018']['turned_out'], bud * BUD / (BUD + 15), delta=2)
        self.assertAlmostEqual(t['Adrian Griffin', '2023']['turned_out'], gri * GRI / (GRI + 15), delta=1)

    def test_how_much_lasts(self):
        """The 15 seasons: a one-way random-effects split of wins above talent into what differs from spell to spell and what
        differs from season to season within one. Remeasured on every build; far off 15, the share kept should be set again."""
        S = list(spells())
        first = [(v, g) for m, y0, mid, rows in S if mid for y, v, g in rows if y == y0 and g > 0]
        rate = sum(v for v, g in first) / sum(g for v, g in first)
        G = [(np.array([(v - (rate * g if mid and y == y0 else 0)) / g for y, v, g in rows if g > 0]), np.array([g for y, v, g in rows if g > 0])) for m, y0, mid, rows in S]
        G = [(x, w) for x, w in G if len(x)]
        N = sum(w.sum() for x, w in G)
        mean = [np.average(x, weights=w) for x, w in G]
        mu = sum(w.sum() * a for (x, w), a in zip(G, mean)) / N
        noise = sum((w * (x - a) ** 2).sum() for (x, w), a in zip(G, mean)) / sum(len(x) - 1 for x, w in G)
        lasts = (sum(w.sum() * (a - mu) ** 2 for (x, w), a in zip(G, mean)) - (len(G) - 1) * noise) / (N - sum(w.sum() ** 2 for x, w in G) / N)
        print(f'{len(G)} spells: a season swings {noise ** 0.5:.1f} wins, spells differ by {max(lasts, 0) ** 0.5:.1f}; the share kept is n / (n + {noise / max(lasts, 0.01):.0f})')
        self.assertGreater(noise / max(lasts, 0.01), 7)

    def test_a_few_good_seasons_never_outweigh(self):
        """No hire of under three seasons may move his GM's line by more than about 6 wins."""
        for d in HIRES:
            m = next((m for m in MV if m['coach'] == d['coach_id'] and m['team'] == d['team'] and m['hire'] and m['hire']['date'] == d['agreed']), None)
            if m and d['turned_out'] is not None and len(m['seasons']) < 3:
                self.assertLess(abs(d['turned_out']), 200, f"{d['coach']} {d['team']}")

    def test_his_record_does_not_predict(self):
        """Why no hire has a grade at the time: his wins above talent before the job, against his wins above talent in it. If this
        ever fails, his record has begun to say something and the at-the-time grade should be thought over again."""
        X = []
        S = list(spells())
        first = [(v, g) for m, y0, mid, rows in S if mid for y, v, g in rows if y == y0 and g > 0]
        rate = sum(v for v, g in first) / sum(g for v, g in first)
        for m, y0, mid, rows in S:
            past = [x for (t, y), x in PAGES[m['coach']][1].items() if y < y0]
            n, g = sum(x[1] for x in past), sum(r[2] for r in rows)
            if n and g > 0.2:
                here = sum(v - (rate * k if mid and y == y0 else 0) for y, v, k in rows) / g
                X.append((sum(x[0] for x in past) / (n + 3), here, min(g, 3), m['coach']))
        ids, rng = sorted({x[3] for x in X}), np.random.default_rng(7)

        def slope(L):
            x, y, w = (np.array([r[i] for r in L]) for i in range(3))
            xm, ym = np.average(x, weights=w), np.average(y, weights=w)
            return (w * (x - xm) * (y - ym)).sum() / (w * (x - xm) ** 2).sum()
        by = collections.defaultdict(list)
        for x in X:
            by[x[3]].append(x)
        lo, hi = np.percentile([slope([x for i in rng.integers(0, len(ids), len(ids)) for x in by[ids[i]]]) for _ in range(1000)], [2.5, 97.5])
        err = sum(w * (y - x) ** 2 for x, y, w, _ in X) / sum(w * y ** 2 for x, y, w, _ in X)
        print(f'{len(X)} new jobs: slope {slope(X):.2f}, 95% {lo:.2f} to {hi:.2f}; projecting from the record misses by {err:.2f} times as much as projecting zero')
        self.assertLess(lo, 0)
        self.assertGreater(err, 1)


if __name__ == '__main__':
    unittest.main()
