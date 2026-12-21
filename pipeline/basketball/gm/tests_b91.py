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

    def test_a_game_on_the_date_itself_is_not_in_the_league(self):
        """The league's totals take the games before the date, as the player's own do: not that night's (review of #142)."""
        t = era()
        on = dict(zip(NUM, game()))
        on['fg3a'] = 30
        by, dates = t[Y]
        by[2] = (by[2][0] + ('2014-11-09',), tuple(c + (on[k],) for c, k in zip(by[2][1], NUM)))
        t = {Y: (by, sorted(dates + ['2014-11-09']))}
        self.assertEqual(instream.league(t, Y, '2014-11-09')['fg3a'], 3 * 4 * 3)
        self.assertEqual(instream.league(t, Y, '2014-11-10')['fg3a'], 3 * 4 * 3 + 30)

    def test_the_cache_never_answers_for_another_table(self):
        """An entry kept under a table's id is used only for that table: a new table that reuses a freed id recomputes."""
        a, b = era(), era(scale_rates=2.0)
        instream._LEAGUE[(id(b), Y, '2014-12-01')] = (a, instream.league(a, Y, '2014-12-01'))
        self.assertEqual(instream.league(b, Y, '2014-12-01')['fg3a'], 3 * 4 * 6)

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


class SeasonLength(unittest.TestCase):
    """A season in progress is measured against a whole season using only the dates before the decision (review of #142)."""

    def test_dates_after_the_decision_do_not_count(self):
        live = proj.LAST_COMPLETE + 1
        self.assertEqual(instream.full_dates(170, live, 164, before=100), 164)
        self.assertEqual(instream.full_dates(170, live, 164, before=166), 166)
        self.assertEqual(instream.full_dates(170, live, 164), 170)                 # without it, as before
        self.assertEqual(instream.full_dates(170, proj.LAST_COMPLETE, 164, before=100), 170)

    @unittest.skipUnless(os.path.exists(os.path.join(HERE, 'out', 'games.json')), 'needs out/games.json')
    def test_a_missing_table_for_last_season_falls_back_to_its_games(self):
        """Without the last finished season's player-game table, the whole-season count comes from games.json: a date
        after the data still reads as a part of the season, not its end (B90 coming back with no error)."""
        live = proj.LAST_COMPLETE + 1
        n_last = instream.dates_last_complete()
        self.assertGreater(n_last, 150)
        t = {live: ({}, ['2026-10-21', '2026-10-22', '2026-10-23'])}
        self.assertAlmostEqual(instream.share_of(t, live, '2026-12-01'), 3 / n_last)


@unittest.skipUnless(os.path.exists(os.path.join(HERE, 'out', 'games.json')) and os.path.exists(os.path.join(HERE, 'out', 'model_seasons.json')),
                     'needs out/: the Mac checkout or the cloud state')
class ProjectFooting(unittest.TestCase):
    def test_a_model_with_no_footing_key_gets_1_0s_inputs(self):
        """instream-1.0's files carry no 'footing' key; a model read through project() without it gets 1.0's raw inputs."""
        import snapshots as S
        live = max(S.SEASON_END)
        PGD = instream.shared()
        if live <= proj.LAST_COMPLETE or live not in PGD:
            self.skipTest('no season in progress with a player-game table')
        pid = next(p for p, seasons in S.BY.items() if isinstance(p, int) and proj.LAST_COMPLETE in seasons and p in PGD[live][0])
        as_of = PGD[live][1][-1]
        old = json.load(open(instream.model_path(proj.LAST_COMPLETE, 'instream-1.0')))
        keep = S.imodel
        try:
            S.imodel = lambda T: old
            snap = S.project(pid, as_of)
        finally:
            S.imodel = keep
        raw = instream.std(PGD, pid, live, as_of, footing=False)
        self.assertEqual(snap['model'], old['version'])
        self.assertEqual([snap['inputs'][k] for k in STD_NAMES], [round(v, 3) for v in raw])


@unittest.skipUnless(os.path.exists(os.path.join(HERE, 'out', 'gm_decisions.json')) and os.path.exists(os.path.join(HERE, 'out', 'model_seasons.json')),
                     'needs out/: the Mac checkout or the cloud state')
class RegradeBatch(unittest.TestCase):
    """A batch with 'agreed_from' covers a decision by its own date; a stored grade the previous run did not have is
    'unknown', so it is computed again rather than kept (review of #142: 69 such ids on the Mac, 34 on proj-1.0@2026)."""

    def test_it(self):
        import grade as GR
        batch = {'agreed_from': '2026-10-20'}
        self.assertTrue(GR.batch_covers(batch, 'no-such-id', '2026-12-01'))
        self.assertFalse(GR.batch_covers(batch, 'no-such-id', '2026-10-19'))
        self.assertIsNone(GR.batch_covers(batch, 'no-such-id'))                # not in the previous run: unknown
        self.assertTrue(GR.batch_covers({'all': True}, 'no-such-id'))
        self.assertIs(GR.batch_covers({'ids': ['a']}, 'b'), False)
        keep_p, keep_b = GR.PENDING, GR.BATCHES
        try:
            GR.PENDING, GR.BATCHES = ['t'], {'t': batch}
            self.assertTrue(GR.maybe_due('no-such-id'))                         # left out of FROZ, computed again
            self.assertEqual(GR.regrade_due('no-such-id', '2026-12-01'), 't')
            self.assertIsNone(GR.regrade_due('no-such-id', '2026-10-01'))
            d = {'agreed': '2026-10-01', 'date': '2026-10-25'}
            self.assertEqual(GR.decision_date(d), '2026-10-01')
        finally:
            GR.PENDING, GR.BATCHES = keep_p, keep_b

    def test_a_grade_owed_a_batch_is_regraded_when_its_decision_is_back(self):
        """A stored grade whose decision was not in the run the batch was applied in is owed it, by its own date, on
        the night it is back, under its id or the id it moved to (regrade_applied.json 'points_owed')."""
        import grade as GR
        keep = GR.PENDING, GR.BATCHES, GR.OWED, GR._OWED_ANY
        try:
            GR.PENDING, GR.BATCHES = [], {'t': {'agreed_from': '2026-10-20'}}
            GR.OWED = {'t': {'gone'}}
            GR._OWED_ANY = GR.owed_ids({'gone'}, {'gone': 'new'})
            self.assertEqual(GR.regrade_due('gone', '2026-12-01'), 't')
            self.assertIsNone(GR.regrade_due('gone', '2026-10-01'))           # back, but before the batch's date
            self.assertIsNone(GR.regrade_due('other', '2026-12-01'))          # never owed: the batch is applied
            self.assertTrue(GR.maybe_due('new'))                              # computed again, not kept from FROZ
            self.assertEqual(GR.owed_ids({'gone'}, {'gone': 'new', 'x': 'y'}), {'gone', 'new'})
        finally:
            GR.PENDING, GR.BATCHES, GR.OWED, GR._OWED_ANY = keep


class RefitGate(unittest.TestCase):
    """gm_refit.level_problems fails closed: a reading it cannot make is a problem, not a pass (review of #142)."""

    def cuts(self, **c):
        return {'model': 'instream-1.1@2027', 'cuts': {k: {'players': p, 'ratio': r} for k, (p, r) in c.items()}}

    def test_it(self):
        import gm_refit as R
        self.assertEqual(R.level_problems(self.cuts(a=(300, 1.02), b=(310, 0.95)), 2027, 'x'), [])
        self.assertEqual(len(R.level_problems(self.cuts(a=(300, 1.30)), 2027, 'x')), 1)
        self.assertEqual(len(R.level_problems(self.cuts(a=(0, None), b=(300, 1.0)), 2027, 'x')), 1)
        self.assertIn('not measured', R.level_problems(self.cuts(a=(0, None)), 2027, 'x')[0])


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
