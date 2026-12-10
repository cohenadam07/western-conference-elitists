"""The in-season model reads a season's numbers on that season's own footing (B91).

instream-1.0 fed the model raw per-100 rates, raw true shooting and raw possessions, against a target (the valuer) that
is on an era footing, so ordinary 2020s shooting and three-point volume read as better players: summed over everyone
who had played by Dec 1, its "this season" was x1.26-1.47 of what they went on to produce in 2022-23 to 2025-26.
instream-1.1 subtracts the league's rate so far (the same games, before the same date), pulls true shooting toward
the league's, and counts possessions at the league's pace. 1.0's files and inputs are kept: frozen grades name them.

    python3 tests_b91.py        (the last class needs the player-game tables and out/: the Mac's checkout or the cloud's)
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import proj  # noqa: E402
import instream  # noqa: E402
from instream import NUM, RATES, STD_NAMES  # noqa: E402

Y = 2015                                     # a finished season, so share is its dates so far over all its dates


def game(**v):
    base = dict(min=30, poss=60, pts=12, ast=3, tov=2, oreb=1, dreb=4, stl=1, blk=1, fga=10, fta=3, fg3a=3, usg=20.0, plus_minus=2)
    base.update(v)
    return tuple(base[k] for k in NUM)


def table(players, dates):
    """{Y: (by, dates)} as instream.Seasons holds it: per player his dates and each NUM column, in file order."""
    by = {}
    for pid, games in players.items():
        ds = tuple(d for d, _ in games)
        by[pid] = (ds, tuple(tuple(g[i] for _, g in games) for i in range(len(NUM))))
    return {Y: (by, sorted(dates))}


DATES = ['2014-11-01', '2014-11-03', '2014-11-05', '2014-11-07']


def era(scale_rates=1.0, pace=1.0):
    """Three identical players, every game the same line: each is exactly the league. scale_rates moves every
    counting stat (an era that shoots more), pace every possession count (a faster era, the same minutes)."""
    g = game()
    g = dict(zip(NUM, g))
    for k in RATES:
        g[k] = g[k] * scale_rates
    g['poss'] = g['poss'] * pace
    line = tuple(g[k] for k in NUM)
    return table({p: [(d, line) for d in DATES] for p in (1, 2, 3)}, DATES)


def feats(x):
    return dict(zip(STD_NAMES, x))


class Footing(unittest.TestCase):
    def setUp(self):
        instream._LEAGUE.clear()

    def test_a_league_average_player_reads_the_same_in_any_era(self):
        a = feats(instream.std(era(), 1, Y, '2014-12-01'))
        b = feats(instream.std(era(scale_rates=1.3, pace=1.1), 1, Y, '2014-12-01'))
        for k in ('pts100', 'ast100', 'fga100', 'fg3a100', 'ts', 'poss_k'):
            self.assertAlmostEqual(a[k], b[k], places=9, msg=k)
        for k in ('pts100', 'ast100', 'tov100', 'oreb100', 'dreb100', 'stl100', 'blk100', 'fga100', 'fta100', 'fg3a100', 'ts'):
            self.assertAlmostEqual(a[k], 0.0, places=9, msg=k)
        # and instream-1.0's raw inputs do not: the same player reads as a better shooter in the higher-scoring era
        a0 = feats(instream.std(era(), 1, Y, '2014-12-01', footing=False))
        b0 = feats(instream.std(era(scale_rates=1.3, pace=1.1), 1, Y, '2014-12-01', footing=False))
        self.assertGreater(b0['fg3a100'], a0['fg3a100'])
        self.assertGreater(b0['poss_k'], a0['poss_k'])

    def test_a_better_player_reads_above_zero_by_the_gap(self):
        t = table({1: [(d, game(pts=20)) for d in DATES], 2: [(d, game()) for d in DATES], 3: [(d, game()) for d in DATES]}, DATES)
        x = feats(instream.std(t, 1, Y, '2014-12-01'))
        league_pts100 = 100 * (20 + 12 + 12) / (3 * 60)
        self.assertAlmostEqual(x['pts100'], 100 * 20 / 60 - league_pts100, places=9)
        self.assertGreater(x['ts'], 0)
        self.assertAlmostEqual(feats(instream.std(t, 2, Y, '2014-12-01'))['pts100'], 100 * 12 / 60 - league_pts100, places=9)

    def test_the_league_is_point_in_time(self):
        t = era()
        before = instream.std(t, 1, Y, '2014-11-04')                        # two games each so far
        later = dict(zip(NUM, game()))
        later['fg3a'] = 30                                                   # a later game the league shoots a lot more in
        by, dates = t[Y]
        by[2] = (by[2][0] + ('2014-11-09',), tuple(c + (later[k],) for c, k in zip(by[2][1], NUM)))
        t = {Y: (by, sorted(dates + ['2014-11-09']))}
        instream._LEAGUE.clear()
        self.assertEqual(instream.league(t, Y, '2014-11-04')['fg3a'], 3 * 2 * 3)
        again = instream.std(t, 1, Y, '2014-11-04')
        # the inputs that read the league are unchanged; only the share (one more date in the season) and its products move
        keep = [i for i, k in enumerate(STD_NAMES) if k != 'share' and not k.endswith('xshare')]
        self.assertEqual([before[i] for i in keep], [again[i] for i in keep])
        self.assertNotEqual(before[0], again[0])

    def test_footing_off_is_instream_1_0(self):
        # instream-1.0's inputs, as that version computed them (kept so its frozen grades can be reproduced)
        t = table({1: [(d, game(pts=20, fga=14, fta=5)) for d in DATES[:3]], 2: [(d, game()) for d in DATES]}, DATES)
        x = feats(instream.std(t, 1, Y, '2014-12-01', footing=False))
        pts, fga, fta, poss = 60, 42, 15, 180
        self.assertEqual(x['pts100'], 100 * pts / poss)
        self.assertEqual(x['ts'], (pts + 0.54 * 2 * 100 * 0.44) / (2 * (fga + 0.44 * fta) + 2 * 100 * 0.44))
        self.assertEqual(x['poss_k'], poss / 1000)
        self.assertEqual(x['pm100'], 100 * 6 / poss)
        self.assertEqual(x['pts100xshare'], x['pts100'] * x['share'])

    def test_a_player_with_no_games_yet(self):
        x = instream.std(era(), 9, Y, '2014-12-01')
        self.assertEqual(x[1:], [0.0] * (len(STD_NAMES) - 1))


class Files(unittest.TestCase):
    def test_every_season_has_a_1_1_model_and_1_0_is_kept(self):
        for T in range(2001, proj.LAST_COMPLETE + 1):
            new = json.load(open(instream.model_path(T)))
            self.assertEqual((new['version'], new['footing']), (f'instream-1.1@{T}', True), T)
            self.assertEqual(new['features'][-len(STD_NAMES):], STD_NAMES)
            old = json.load(open(instream.model_path(T, 'instream-1.0')))
            self.assertEqual(old['version'], f'instream-1.0@{T}', T)       # never rewritten (gm_refit.py)
            self.assertNotIn('footing', old)


@unittest.skipUnless(len(instream.load()) and os.path.exists(os.path.join(HERE, 'out', 'model_seasons.json')),
                     'needs the player-game tables and out/model_seasons.json')
class Level(unittest.TestCase):
    """Out of sample, the stored model for the season before against what players produced (about a minute a season)."""

    def test_the_last_three_seasons_are_at_their_level(self):
        for y in range(proj.LAST_COMPLETE - 2, proj.LAST_COMPLETE + 1):
            r = instream.level(y, cuts=('12-01',))['cuts']['12-01']['ratio']
            self.assertTrue(0.90 <= r <= 1.15, f'{y}: x{r}')


if __name__ == '__main__':
    unittest.main()
