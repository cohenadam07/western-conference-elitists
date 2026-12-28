"""Adjusted EPA (adjepa/): cases worked by hand, and proof that the gate stops a bad file.

    python3 pipeline/football/tests_adjepa.py
"""
import copy
import gzip
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'adjepa'))
import build  # noqa: E402
import check  # noqa: E402
import others  # noqa: E402
import plays  # noqa: E402
import season  # noqa: E402
import spec  # noqa: E402

ARCHIVE = os.path.join(HERE, '..', '..', 'public', 'football-savant-data.json')
_archive = None

# Season, man, and the parts his card lists. Manning 2013: .3893 - .0206 - .0102 - .0133 - .0173 + .0022 = .3301.
CASES = [
    (2013, '00-0010346', 'Peyton Manning', 'epadbx', 'epadb',
     {'def': -0.0206, 'line': -0.0102, 'rec': -0.0133, 'sit': -0.0173, 'wx': 0.0022}, (0.3893, 0.3301)),
    (2018, '00-0033873', 'Patrick Mahomes', 'epadbx', 'epadb',
     {'def': 0.0039, 'line': 0.0067, 'rec': -0.0532, 'sit': -0.0008, 'wx': 0.0036}, (0.3758, 0.336)),
    (2022, '00-0036945', 'Justin Fields', 'epadbx', 'epadb',
     {'def': 0.0002, 'line': 0.0083, 'play': 0.0012, 'rec': 0.0377, 'sit': 0.0083, 'wx': 0.0117}, (-0.0312, 0.0362)),
    (2024, '00-0034844', 'Saquon Barkley', 'epacarx', 'epacar',
     {'blk': -0.0051, 'def': -0.0063, 'line': -0.009, 'qb': -0.0189, 'sit': 0.0025}, (0.0988, 0.062)),
    (2025, '00-0033106', 'Jared Goff', 'epadbx', 'epadb',
     {'def': 0.0098, 'line': -0.0057, 'play': 0.0015, 'rec': -0.0508, 'sit': -0.0092, 'wx': -0.005}, (0.1767, 0.1173)),
]
# The last digit, odd or even, of each game id's md5 taken as a number: 1 is odd
HALVES = [1, 0, 0]


def past():
    with gzip.open(os.path.join(HERE, 'adjepa', 'past.json.gz'), 'rt') as f:
        return json.load(f)


def card(y, pid):
    return next(p for p in _archive_players(y) if p['id'] == pid)


def published(y=2025):
    """A finished season as the gate would see it in progress: the numbers, the same again, and its cards. The cards'
    plain EPA is put on today's nflverse values, as a refresh would have it; the archive's are older (B264)."""
    first = past()[str(y)]
    second = {k: {i: (v[0], v[1], dict(v[2])) for i, v in b.items()} for k, b in first.items()}
    men = copy.deepcopy(_archive_players(y))
    for p in men:
        for kind, (_, key, plain) in check.KEYS.items():
            if key in p['m']:
                p['m'][plain] = round(first[kind][p['id']][1], 4)
                p['m'][key] = round(p['m'][plain] + sum(p['ax'].values()), 4)
    return first, second, {'data': {str(y): {'players': men}}}


def _archive_players(y):
    global _archive
    if _archive is None:
        with open(ARCHIVE) as f:
            _archive = json.load(f)
    return _archive['data'][str(y)]['players']


class Arithmetic(unittest.TestCase):
    """Small enough to do on paper."""

    def blocks(self, keys):
        return {'DEF': (np.arange(len(keys)), np.array(keys), np.ones(len(keys)))}

    def test_two_defenses(self):
        # Four plays of +1 against A, four of -1 against B. With a spread and a noise of 1, each defense's four plays
        # count four against a pull of one toward average: 4 / (4 + 1) = 0.8.
        with mock.patch.dict(spec.SPREAD, {'toy': {'DEF': 1.0}}), mock.patch.dict(spec.NOISE, {'toy': 1.0}):
            e = season.solve(self.blocks(list('AAAABBBB')), np.array([1.] * 4 + [-1.] * 4), 'toy', {'c': {}, 'p': {}})
        self.assertAlmostEqual(e['DEF']['A'], .8, 9)
        self.assertAlmostEqual(e['DEF']['B'], -.8, 9)

    def test_opinion_from_past_seasons(self):
        # The same, but past seasons said A gives up 0.5 and were four times as sure (variance 1/4): the four plays now
        # meet a pull of four toward 0.5, and land half way: (4 * 1 + 4 * 0.5) / 8 = 0.75.
        # B, unknown and symmetric only without that opinion, is fixed here at -1 by a variance of nearly nothing.
        st = {'c': {}, 'p': {'DEF': {'A': [.5, .25], 'B': [-1., 1e-9]}}}
        with mock.patch.dict(spec.SPREAD, {'toy': {'DEF': 1.0}}), mock.patch.dict(spec.NOISE, {'toy': 1.0}), \
                mock.patch.object(spec, 'FLAT', 1e-9):
            e = season.solve(self.blocks(list('AAAABBBB')), np.array([1.] * 4 + [-1.] * 4), 'toy', st)
        self.assertAlmostEqual(e['DEF']['A'], .75, 6)
        self.assertAlmostEqual(e['DEF']['B'], -1., 6)

    def test_parts_are_measured_from_the_average_play(self):
        # Two passers, one playoff play. His part is his plays' average less the league's: (3 + 1) / 2 - 2 = 0.
        d = pd.DataFrame({'who': ['X', 'X', 'Y', 'X'], 'season': 2026, 'epa_': [1., 2., 3., 9.],
                          'season_type': ['REG', 'REG', 'REG', 'POST']})
        t = season.cards(d, pd.DataFrame({'def': [3., 1., 2., 50.]})).set_index('who')
        self.assertEqual((t.n['X'], t.raw['X'], t['def']['X'], t['def']['Y']), (2, 1.5, 0., 0.))

    def test_line_yards(self):
        # -10 yards is held at -6 and counts 1.2 times; 3 in full; 8 is 4 + half of 4; 40 stops at 7
        d = pd.DataFrame({'yards_gained': [-10, 3, 8, 40], 'season': 2026})
        v = np.array([-7.2, 3, 6, 7])
        np.testing.assert_allclose(season.outcome(d, 'lineyards'), (v - v.mean()) / v.std(ddof=1))

    def test_games_split_the_same_everywhere(self):
        g = pd.Series(['2026_01_BAL_BUF', '2025_01_DAL_PHI', '2025_01_KC_LAC'])
        self.assertEqual(list(season.half(g)), HALVES)


class OnFile(unittest.TestCase):
    """Real seasons, added up by hand from the parts on the card."""

    def test_cases(self):
        for y, pid, name, key, plain, parts, want in CASES:
            p = card(y, pid)
            with self.subTest(name=name, season=y):
                self.assertEqual(p['name'], name)
                self.assertEqual(p['ax'], parts)
                self.assertEqual((p['m'][plain], p['m'][key]), want)
                self.assertAlmostEqual(want[0] + sum(parts.values()), want[1], 4)

    def test_not_tracked_before_2013(self):
        self.assertFalse([p['id'] for p in _archive_players(2012) if 'epadbx' in p['m'] or 'epacarx' in p['m']])
        self.assertFalse(any(build.load_adjusted(2012).values()))

    def test_every_qualified_passer_and_back_has_it(self):
        for y in range(2013, 2026):
            for p in _archive_players(y):
                for pos, key, plain in (('QB', 'epadbx', 'epadb'), ('RB', 'epacarx', 'epacar')):
                    if p['pos'] == pos and plain in p['m'] and p['qualified']:
                        self.assertIn(key, p['m'], '%s %d' % (p['name'], y))


class OtherPositions(unittest.TestCase):
    """others.py on paper."""

    def charting(self, rows):
        cols = ['game_id', 'pfr_player_id'] + others.CHART
        info = pd.DataFrame({'gsis_id': ['c1', 'e1'], 'pfr_id': ['a', 'b'], 'position': ['CB', 'DE']})
        with tempfile.TemporaryDirectory() as t, mock.patch.object(plays, 'RAW', t):
            if rows is not None:
                pd.DataFrame(rows, columns=cols).to_csv(os.path.join(t, 'advw_def_2026.csv'), index=False)
            met = pd.DataFrame({'season': 2026, 'p': ['c1', 'c1', 'e1'], 'game_id': ['g1', 'g2', 'g1'], 'n': [30., 40., 20.],
                                'offense': [.1, -.2, .1], 'pressure': [.05, .05, .05], 'weather': [0., 0., 0.]})
            return others.coverage_and_rush(2026, met, info)

    def test_a_corner_and_an_end(self):
        # Game 1 only is charted. The corner: 5 targets, 3 catches, 40 yards and a touchdown are
        # 5 x -.731 + 3 x .503 + 40 x .073 + 1.515 = 2.289. He faced a passing game worth .1 a dropback, and .11 of that
        # is his to give back: -.011 a snap.
        # The end: 2 hurries, a hit and a sack are 2 x .16 + .40 + 1.63 = 2.35 over 20 snaps, .1175, which is also the
        # usual rate at his spot here, so .05 of a standard deviation easier costs him 1.8 x .1175 x .05 = .010575.
        r = self.charting([('g1', 'a', 5, 3, 40, 1, 0, 0, 0, 0), ('g1', 'b', 0, 0, 0, 0, 0, 2, 1, 1)])
        n, v, parts = r['cov']['c1']
        self.assertEqual(n, 30)
        self.assertAlmostEqual(v, 2.289, 9)
        self.assertAlmostEqual(parts['off'], -.011, 9)
        n, v, parts = r['rush']['e1']
        self.assertEqual(n, 20)
        self.assertAlmostEqual(v, 2.35, 9)
        self.assertAlmostEqual(parts['off'], -.010575, 9)

    def test_a_man_the_lineups_miss(self):
        # The end is charted with a sack in game 2, where the lineups never list him. The sack counts; his snaps do not grow.
        # The corner's targets are there because a game with none for anybody is not a charted one (B534).
        r = self.charting([('g1', 'b', 0, 0, 0, 0, 0, 0, 0, 0), ('g1', 'a', 1, 0, 0, 0, 0, 0, 0, 0),
                           ('g2', 'b', 0, 0, 0, 0, 0, 0, 0, 1), ('g2', 'a', 1, 0, 0, 0, 0, 0, 0, 0)])
        self.assertEqual(r['rush']['e1'][0], 20)
        self.assertAlmostEqual(r['rush']['e1'][1], 1.63, 9)

    def test_a_game_with_sacks_and_nothing_else_is_not_charted(self):
        # The Thanksgiving games of 2023 to 2026: the sacks are in the file, and nobody has a target, a hurry or a hit (B534).
        # The corner's 40 snaps of game 2 are not 40 snaps nobody threw at him.
        r = self.charting([('g1', 'a', 5, 3, 40, 1, 0, 0, 0, 0), ('g2', 'a', 0, 0, 0, 0, 0, 0, 0, 0),
                           ('g2', 'b', 0, 0, 0, 0, 0, 0, 0, 1)])
        self.assertEqual(r['cov']['c1'][0], 30)
        self.assertEqual(r['rush']['e1'][:2], [20, 0])

    def test_no_charting_is_not_zero(self):
        self.assertEqual(self.charting(None), {})
        self.assertEqual(self.charting([]), {'cov': {}, 'rush': {}})

    def test_a_shared_stop(self):
        # One run loses .6: a solo tackle is all his. Another loses .4: two assists get .2 each. A gain counts for nobody.
        d = pd.DataFrame({'game_id': 'g', 'play_id': [1., 2., 3.], 'epa': [-.6, -.4, .5], 'isrun': True, 'season_type': 'REG'})
        t = pd.DataFrame({'game_id': 'g', 'play_id': [1, 2, 3], **{c: None for c in others.TACKLE}}).astype(object)
        t.loc[0, 'solo_tackle_1_player_id'] = 'x'
        t.loc[1, ['assist_tackle_1_player_id', 'assist_tackle_2_player_id']] = 'x', 'y'
        t.loc[2, 'solo_tackle_1_player_id'] = 'y'
        with mock.patch.object(others.pd, 'read_parquet', return_value=t):
            r = others.stops(2026, d)
        self.assertAlmostEqual(r['x'][1], .8, 9)
        self.assertAlmostEqual(r['y'][1], .2, 9)
        self.assertAlmostEqual(r['x'][0] + r['y'][0], 2., 9)

    def test_a_receiver_against_his_position(self):
        # Two targets to receivers and one to a tight end: each part is measured from the average at the same position,
        # and a playoff target counts for nothing.
        x = pd.DataFrame({'who': ['w', 'v', 't', 'w'], 'spot': ['WR', 'WR', 'TE', 'WR'], 'season': 2026,
                          'epa_': [1., 0., .5, 9.], 'season_type': ['REG', 'REG', 'REG', 'POST']})
        r = others.route(x, pd.DataFrame({'def': [.3, .1, 5., 50.]}))
        self.assertEqual((r.n[2026, 'w'], r.total[2026, 'w']), (1, 1.))
        self.assertAlmostEqual(r['def'][2026, 'w'], .1, 9)
        self.assertAlmostEqual(r['def'][2026, 't'], 0., 9)

    def test_field_goals(self):
        # An even chance indoors: a make is worth 3 x (1 - .5) and a miss 3 x -.5. A 10 mph wind that takes one off the
        # curve leaves a .2689 chance, and gives him back 3 x (.5 - .2689) = .6932 a try. A block is left out.
        d = pd.DataFrame({'field_goal_attempt': 1, 'field_goal_result': ['made', 'missed', 'made', 'blocked'],
                          'kick_distance': 40., 'kicker_player_id': ['in', 'in', 'out', 'out'], 'season': 2016,
                          'w': [0., 0., 1., 1.], 'cold': 0., 'wet': 0., 'alt': 0., 'dome': 0., 'grass': 0.})
        full = np.zeros(17)
        full[8] = -1.
        r = others.kick(d, {'bare': np.zeros(8), 'full': full})
        self.assertEqual((r['in'][0], r['out'][0]), (2, 1))
        self.assertAlmostEqual(r['in'][1], 0., 9)
        self.assertAlmostEqual(r['in'][2]['wx'], 0., 9)
        self.assertAlmostEqual(r['out'][1], 1.5, 9)
        self.assertAlmostEqual(r['out'][2]['wx'], .6932, 4)

    def test_only_true_zeros_are_shown(self):
        # On the field and never thrown to is zero. A defender the charting never saw, or a season without it, is blank.
        rows = {'epasnx': {'other': [1, 1., {}]}, 'rsepa': {'other': [1, 1., {}]}, 'covepa': {'other': [1, 1., {}]}, 'rushepa': {}}
        wr = {'id': 'w', 'pos': 'WR', 'm': {}, 'd': {'opsnap': 50.}}
        lb = {'id': 'l', 'pos': 'LB', 'm': {}, 'd': {'dpsnap': 50., 'drsnap': 40.}}
        for p in (wr, lb):
            build.add_adjusted(p, rows)
        self.assertEqual((wr['m'], lb['m']), ({'epasnx': 0.}, {'rsepa': 0.}))
        build.add_adjusted(wr, {**rows, 'epasnx': {'w': [10, 5., {'def': -1.}]}})
        self.assertEqual((wr['m']['epasnx'], wr['axs']), (.08, {'epasnx': {'def': -.02}}))      # (5 - 1) / 50

    def test_no_stat_is_named_twice(self):
        keys = [m['key'] for m in build.METRICS]
        self.assertEqual(len(keys), len(set(keys)))


class SnapCounts(unittest.TestCase):
    """Counts come out a day or so after the plays. Late, missing or doubled ones must not move a number quietly."""
    INFO = pd.DataFrame({'gsis_id': ['g1', 'g2', 'd1'], 'pfr_id': ['a', 'b', 'c'], 'position': ['T', 'WR', 'CB']})
    ROWS = [('2026_01_X_Y', 1, 'X', 'a', 1., 0.), ('2026_01_X_Y', 1, 'X', 'b', .5, 0.), ('2026_01_X_Y', 1, 'Y', 'c', 0., .9)]

    def field(self, rows):
        d = pd.DataFrame({'game_id': ['2026_01_X_Y', '2026_02_X_Y'], 'week': [1, 2], 'posteam': 'X', 'defteam': 'Y',
                          'offense_players': np.nan, 'defense_players': np.nan})
        with tempfile.TemporaryDirectory() as t, mock.patch.object(plays, 'RAW', t):
            if rows is not None:
                pd.DataFrame(rows, columns=['game_id', 'week', 'team', 'pfr_player_id', 'offense_pct', 'defense_pct']
                             ).to_csv(os.path.join(t, 'snaps_2026.csv'), index=False)
            f = plays.on_field(d, 2026, self.INFO)
        return sorted(zip(f.row, f.p, f.g, f.w))

    def test_a_late_game_borrows_the_teams_last_one(self):
        men = [('d1', 'D', .9), ('g1', 'OL', 1.), ('g2', 'SK', .5)]
        self.assertEqual(self.field(self.ROWS), [(r, *m) for r in (0, 1) for m in men])

    def test_a_game_never_borrows_from_a_later_one(self):
        later = [('2026_02_X_Y', 2, *r[2:]) for r in self.ROWS]
        self.assertEqual({r for r, *_ in self.field(later)}, {1})

    def test_doubled_rows_count_once(self):
        self.assertEqual(self.field(self.ROWS * 2), self.field(self.ROWS))

    def test_no_counts_yet(self):
        self.assertEqual(self.field(None), [])
        self.assertEqual(self.field([]), [])

    def test_the_gate_reads_them_too(self):
        def rows(weeks, men=11):
            return [{'game_id': 'g%d' % w, 'team': 'X', 'pfr_player_id': str(i), 'offense_pct': '1', 'defense_pct': '1'}
                    for w in weeks for i in range(men)]
        played = {('g%d' % w, 'X'): w for w in range(1, 9)}
        self.assertEqual(check.snap_problems(played, rows(range(1, 8))), [])         # last week's are not out yet
        self.assertEqual(check.snap_problems({('g1', 'X'): 1}, []), [])              # opening week
        self.assertIn('missing for 8 of 8', check.snap_problems(played, [])[0])
        self.assertIn('12.0 men', check.snap_problems(played, rows(range(1, 9), 12))[0])
        self.assertEqual(check.snap_problems(played, rows(range(1, 9)) * 2), [])


class Gate(unittest.TestCase):
    def bad(self, first, second, page):
        with redirect_stdout(io.StringIO()):
            return check.problems(2025, first, second, page)

    def test_passes_what_is_right(self):
        self.assertEqual(self.bad(*published()), [])

    def test_the_calculations_differ(self):
        first, second, page = published()
        i = max(second['pass'], key=lambda i: second['pass'][i][0])
        second['pass'][i][2]['def'] += .01
        self.assertIn('the two calculations differ by 0.0100', ' '.join(self.bad(first, second, page)))

    def test_a_man_is_missing(self):
        first, second, page = published()
        second['run'].pop(next(iter(second['run'])))
        self.assertIn('1 men in one calculation and not the other', ' '.join(self.bad(first, second, page)))

    def test_the_card_does_not_add_up(self):
        first, second, page = published()
        p = next(p for p in page['data']['2025']['players'] if 'epadbx' in p['m'])
        p['m']['epadbx'] += .02
        self.assertIn('the parts do not add up', ' '.join(self.bad(first, second, page)))

    def test_the_other_positions(self):
        for kind, (key, *_) in check.MORE.items():
            with self.subTest(kind):
                first, second, page = published()
                i = max(second[kind], key=lambda i: second[kind][i][0])
                n, v, parts = second[kind][i]
                second[kind][i] = (n, v + .01 * n, parts)
                self.assertIn('%s %s: the two calculations differ by 0.0100' % (kind, i), ' '.join(self.bad(first, second, page)))
                first, second, page = published()
                p = max((p for p in page['data']['2025']['players'] if key in p['m']), key=lambda p: p['m'][key] and first[kind].get(p['id'], [0])[0])
                p['m'][key] += .01
                self.assertIn('%s: %s on the card is' % (p['id'], key), ' '.join(self.bad(first, second, page)))
                for p in page['data']['2025']['players']:
                    p['m'].pop(key, None)
                self.assertIn('%s missing for' % key, ' '.join(self.bad(first, second, page)))

    def test_the_stat_went_missing(self):
        first, second, page = published()
        for p in page['data']['2025']['players']:
            p['m'].pop('epacarx', None)
        self.assertIn('epacarx missing for', ' '.join(self.bad(first, second, page)))

    def test_a_part_that_does_not_cancel_out(self):
        first, second, page = published()
        for t in (first, second):
            for v in t['pass'].values():
                v[2]['wx'] += .01
        self.assertIn('not zero', ' '.join(self.bad(first, second, page)))

    def run_main(self, y, page, state):
        with tempfile.TemporaryDirectory() as t:
            path = os.path.join(t, 'page.json')
            with open(path, 'w') as f:
                json.dump(page, f)
            with gzip.open(os.path.join(t, 'state.json.gz'), 'wt') as f:
                json.dump(state, f)
            with gzip.open(os.path.join(t, 'past.json.gz'), 'wt') as f:
                json.dump({}, f)
            out = io.StringIO()
            with mock.patch.object(check, 'HERE', t), redirect_stdout(out):
                return check.main(y, path), out.getvalue()

    def test_a_new_season_without_its_yearly_state(self):
        # The refresh goes on and says so; the stat must not be on any card.
        page = {'data': {'2027': {'players': [{'id': 'x', 'pos': 'QB', 'm': {'epadb': .1}}]}}}
        code, said = self.run_main(2027, page, {'season': 2026})
        self.assertEqual(code, 0)
        self.assertIn('Every August', said)
        page['data']['2027']['players'][0]['m']['epadbx'] = .1
        self.assertEqual(self.run_main(2027, page, {'season': 2026})[0], 1)
        self.assertIsNone(season.load_state(2027))

    def test_the_refresh_stops_before_publishing(self):
        # refresh_current.sh runs under set -e, builds first, then checks; the workflow commits in a later step.
        with open(os.path.join(HERE, 'refresh_current.sh')) as f:
            sh = f.read()
        self.assertIn('\nset -eu\n', sh)
        self.assertLess(sh.index('adjepa/season.py'), sh.index('python3 build.py'))
        self.assertLess(sh.index('python3 build.py'), sh.index('adjepa/check.py'))
        self.assertNotIn('check.py "$Y" "$PUB/football-savant-current.json" ||', sh)


if __name__ == '__main__':
    unittest.main()
