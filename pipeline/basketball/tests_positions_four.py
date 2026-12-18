"""Four position labels (Dec 2026): Guard, Wing, Forward, Center from the position estimate.

    python3 -W ignore pipeline/basketball/tests_positions_four.py

Hand-checked cases come from Basketball Reference's 2025-26 play-by-play table (seed/ext-br/), the
same numbers the card's Position estimate panel shows. The second calculation below is written
apart from position_labels.py and has to agree with it on every player-season in the seed.
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

import position_labels as PL   # noqa: E402
import position_check as PC     # noqa: E402

SEED_2526 = json.load(open(os.path.join(PL.SEED, '2025-26.json')))


def seed_pe(pid):
    b = SEED_2526[str(pid)]
    return [float(b[f'pct_{i}']) for i in range(1, 6)]


# The second calculation lives in position_check.py, written apart from position_labels.py, so the
# refresh gate and these tests run the same code.
second_opinion = PC.second_opinion


class HandChecked(unittest.TestCase):
    # (name, NBA id, BR 2025-26 shares PG/SG/SF/PF/C, label). Average slot worked by hand.
    CASES = [
        ('Pascal Siakam', 1627783, 'Forward'),       # 6 SF 83 PF 11 C -> 4.05
        ('Paolo Banchero', 1631094, 'Forward'),      # 95 PF 5 C -> 4.05
        ('Nikola Jokic', 203999, 'Center'),          # 100 C -> 5.0
        ('Kevin Durant', 201142, 'Wing'),            # 32 SG 60 SF 8 PF -> 2.76
        ('Draymond Green', 203110, 'Forward'),       # 6 SF 51 PF 43 C -> 4.37
        ('Victor Wembanyama', 1641705, 'Center'),    # 100 C -> 5.0
        ('Mikal Bridges', 1628969, 'Wing'),          # 8 SG 65 SF 27 PF -> 3.19
    ]

    def test_cases(self):
        for name, pid, want in self.CASES:
            self.assertIn(str(pid), SEED_2526, name)
            self.assertEqual(PL.classify4(seed_pe(pid)), want, name)

    def test_edges(self):
        self.assertEqual(PL.classify4([0, 0, 50, 50, 0]), 'Forward')    # exactly 3.5
        self.assertEqual(PL.classify4([0, 0, 0, 50, 50]), 'Center')     # exactly 4.5
        self.assertEqual(PL.classify4([0, 60, 40, 0, 0]), 'Guard')      # exactly 60 guard
        # an SG/SF combo keeps the label he has, as with three labels (Pierce 2003-04, Carter 1999-00)
        self.assertEqual(PL.classify4([0, 54, 46, 0, 0], 'Wing'), 'Wing')
        self.assertEqual(PL.classify4([0, 48, 49, 3, 0], 'Guard'), 'Guard')


class SecondCalculation(unittest.TestCase):
    def test_agrees_on_every_seed_row(self):
        n = 0
        for rows in PL.history().values():
            for pe, _mp in rows.values():
                for today in (None, 'Guard', 'Wing', 'Big'):
                    three = PL.classify(pe, today) or PL.combo_label(pe, today)
                    self.assertEqual(PL.classify4(pe, today), second_opinion(pe, three), (pe, today))
                n += 1
        self.assertGreater(n, 14000)

    def test_only_wings_and_bigs_are_recut(self):
        allowed = {'Guard': {'Guard'}, 'Wing': {'Wing', 'Forward'}, 'Big': {'Forward', 'Center'}}
        archive = json.load(open(os.path.join(ROOT, 'public', 'savant-data.json')))
        hist = PL.history()
        for season, blk in archive['data'].items():
            for p in blk['players']:
                q = dict(p)
                shown = p.get('pos3') or p['pos']      # the three-label answer, kept on the row
                own = hist.get(q['id']) if isinstance(q.get('id'), int) else None
                lab = PL.label_row(q, own, season, four=True)['pos']
                if shown == 'Wing' and season < '1996-97':
                    continue   # BR season position decides; checked in BeforeTheEstimate
                self.assertIn(lab, allowed[shown], f"{p['name']} {season} {shown}->{lab}")


class Totals(unittest.TestCase):
    """Every qualified player-season since 1996-97 gets one of the four labels, and every season
    keeps a real pool in each."""

    @classmethod
    def setUpClass(cls):
        cls.archive = json.load(open(os.path.join(ROOT, 'public', 'savant-data.json')))
        cls.hist = PL.history()

    def test_pools(self):
        counts = {}
        for season, blk in self.archive['data'].items():
            for p in blk['players']:
                q = dict(p)
                own = self.hist.get(q['id']) if isinstance(q.get('id'), int) else None
                lab = PL.label_row(q, own, season, four=True)['pos']
                self.assertIn(lab, PL.LABELS4, f"{q['name']} {season}")
                if q.get('qualified'):
                    counts.setdefault(season, {}).setdefault(lab, 0)
                    counts[season][lab] += 1
        self.assertGreaterEqual(len(counts), 46)    # 1979-80 to 2025-26
        for season, c in counts.items():
            for lab in PL.LABELS4:
                self.assertGreaterEqual(c.get(lab, 0), 30, f'{season} {lab}')
        tot = {lab: sum(c.get(lab, 0) for c in counts.values()) for lab in PL.LABELS4}
        n = sum(tot.values())
        for lab, share in tot.items():
            self.assertTrue(10 <= 100 * share / n <= 50, f'{lab} {100 * share / n:.1f}%')


class BeforeTheEstimate(unittest.TestCase):
    """1979-80 to 1995-96: Basketball Reference's season position (seed/br-season-pos.json)."""

    def test_every_old_row_has_one_and_it_agrees_with_three_labels(self):
        archive = json.load(open(os.path.join(ROOT, 'public', 'savant-data.json')))
        three = {'PG': 'Guard', 'SG': 'Guard', 'SF': 'Wing', 'PF': 'Wing', 'C': 'Big'}
        n = 0
        for season, blk in archive['data'].items():
            if season >= '1996-97':
                continue
            for p in blk['players']:
                pos = PL.br_season_pos(season, p.get('br_id'))
                self.assertIsNotNone(pos, f"{p['name']} {season}")
                self.assertEqual(three[pos.split('-')[0]], p.get('pos0') or p['pos'], f"{p['name']} {season}")
                n += 1
        self.assertEqual(n, 5981)

    def test_cases(self):
        # BR 1985-86 Celtics: Bird SF, McHale PF
        for br_id, want in (('birdla01', 'Wing'), ('mchalke01', 'Forward')):
            p = dict(id=0, br_id=br_id, pos='Wing')
            PL.label_row(p, None, '1985-86', four=True)
            self.assertEqual(p['pos'], want, br_id)


class Switch(unittest.TestCase):
    def test_on_by_default_and_three_on_request(self):
        if os.environ.get('WCE_FOUR_POSITIONS') == '0':
            self.skipTest('turned off in this shell')
        self.assertTrue(PL.FOUR)
        p = dict(id=1627783, pos='Wing')
        PL.label_row(p, {'2025-26': (seed_pe(1627783), 2057.0)}, '2025-26')
        self.assertEqual(p['pos'], 'Forward')
        self.assertEqual(p['pos3'], 'Wing')
        p = dict(id=1627783, pos='Wing')
        PL.label_row(p, {'2025-26': (seed_pe(1627783), 2057.0)}, '2025-26', four=False)
        self.assertEqual(p['pos'], 'Wing')
        self.assertNotIn('pos3', p)

    def test_rerun_is_stable(self):
        p = dict(id=1627783, pos='Wing')
        h = {'2025-26': (seed_pe(1627783), 2057.0)}
        PL.label_row(p, h, '2025-26', four=True)
        first = dict(p)
        PL.label_row(p, h, '2025-26', four=True)
        self.assertEqual(p, first)
        self.assertEqual(p['pos'], 'Forward')
        self.assertEqual(p['pos0'], 'Wing')

    def test_without_estimate(self):
        f = PL.label_without_estimate
        self.assertEqual(f('Wing', 'SF'), 'Wing')
        self.assertEqual(f('Wing', 'PF-C'), 'Forward')
        self.assertEqual(f('Big', 'C'), 'Center')
        self.assertEqual(f('Guard', 'SG-SF'), 'Guard')
        self.assertEqual(f('Big', None), 'Center')
        self.assertEqual(f('Guard', None), 'Guard')
        self.assertEqual(f('Wing', None), 'Wing')     # three labels can't split a three from a four


class RefreshGate(unittest.TestCase):
    """position_check.label_and_check is the step refresh_current.py runs on the season in progress:
    run it on the real 2026-27 rows and the estimates the card shows, then break the labeller and
    the gate has to stop it."""

    @classmethod
    def setUpClass(cls):
        cur = json.load(open(os.path.join(ROOT, 'public', 'savant-current.json')))
        cls.season = cur['seasons'][0]
        cls.rows = cur['data'][cls.season]['players']
        cls.panels = json.load(open(os.path.join(ROOT, 'public', 'savant-ext', 'panels', f'{cls.season}.json')))['players']

    def fresh(self):
        out = []
        for r in self.rows:
            p = json.loads(json.dumps(r))
            p['pos'] = p.get('pos0') or p.get('pos3') or p['pos']   # the career string, as the engine hands it over
            for k in ('pos0', 'pos3', 'posx'):
                p.pop(k, None)
            pe = (self.panels.get(str(p['id'])) or {}).get('pe')
            if pe:
                p['pe'] = pe
            out.append(p)
        return out

    def test_passes_on_the_real_season(self):
        rows = self.fresh()
        moved, bad = PC.label_and_check(self.season, rows)
        self.assertEqual(bad, [])
        self.assertGreater(sum(1 for p in rows if p.get('pe')), 250)
        # and it lands where the published file is
        want = {r['id']: r['pos'] for r in self.rows}
        self.assertEqual({p['id']: p['pos'] for p in rows}, want)

    def test_a_broken_cut_is_stopped(self):
        old = PL.CENTER_AVG
        try:
            PL.CENTER_AVG = 4.2         # a labeller bug: too many centers
            moved, bad = PC.label_and_check(self.season, self.fresh())
        finally:
            PL.CENTER_AVG = old
        self.assertTrue(any('the second calculation says Forward' in b for b in bad), bad[:3])

    def test_old_and_crossing_labels_are_stopped(self):
        rows = self.fresh()
        moved, bad = PC.label_and_check(self.season, rows)
        self.assertEqual(bad, [])
        g = next(p for p in rows if p['pos'] == 'Guard')
        c = next(p for p in rows if p['pos'] == 'Center')
        g['pos'], c['pos'] = 'Wing', 'Big'
        bad = PC.check_season(self.season, rows, {})
        self.assertTrue(any('Guard became Wing' in b for b in bad), bad)
        self.assertTrue(any("label 'Big'" in b for b in bad), bad)

    def test_a_lopsided_pool_is_stopped(self):
        rows = [dict(id=i, name=f'p{i}', qualified=True, pos='Center', pos3='Big') for i in range(200)]
        bad = PC.check_season('2030-31', rows, {})
        self.assertTrue(any('Center is 100.0%' in b for b in bad), bad)
        self.assertTrue(any('Guard is 0.0%' in b for b in bad), bad)

    def test_the_refresh_runs_the_gate(self):
        src = open(os.path.join(HERE, 'refresh_current.py')).read()
        self.assertIn('PC.label_and_check(season, players)', src)
        self.assertIn('refusing to write the season', src)
        self.assertNotIn('PL.apply_season(', src)


if __name__ == '__main__':
    unittest.main(verbosity=1)
