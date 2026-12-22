"""B84 (Dec 9 2026): a history build blanked the stats it cannot make. Each test fails on the code before the fix
(no ext_files.keep_published, no ext_guard.py, and build_ext.build_season wrote only what it made).

    python3 -W ignore pipeline/basketball/tests_b84.py
"""
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))

import ext_files as XFL   # noqa: E402

K = XFL.KEYS
I = {k: i for i, k in enumerate(K)}


def row(**cells):
    r = [None] * len(K)
    for k, c in cells.items():
        r[I[k]] = c
    return r


def doc(season, players, why=None, keys=None):
    d = {'schema': XFL.SCHEMA, 'season': season, 'generated': 'x', 'through': None, 'keys': keys or K,
         'windows': ['season'], 'players': {p: {'season': r} for p, r in players.items()}}
    if why:
        d['why'] = why
    return d


class KeepPublished(unittest.TestCase):
    def test_a_stat_the_build_cannot_make_keeps_its_published_values(self):
        new = doc('2025-26', {'1': row(rimfreq=[0.3, 50])})
        old = doc('2025-26', {'1': row(rimfreq=[0.2, 40], mtchc=[0.41, 800]), '2': row(mtchc=[-0.1, 300], mhunt=[None, 0, 'not_tracked'])})
        kept = XFL.keep_published(new, old, roster=['1', '2'])
        self.assertEqual(set(kept), {'mtchc', 'mhunt'})
        self.assertEqual(new['players']['1']['season'][I['mtchc']], [0.41, 800])
        self.assertEqual(new['players']['2']['season'][I['mtchc']], [-0.1, 300])       # a player the build had no row for
        self.assertEqual(new['players']['2']['season'][I['mhunt']], [None, 0, 'not_tracked'])
        self.assertEqual(new['players']['1']['season'][I['rimfreq']], [0.3, 50])        # what it made stands

    def test_a_withheld_reason_travels_with_the_stat(self):
        why = {'mhunt': "The NBA's 2023-24 isolation-defense table is missing 35 regular defenders"}
        new = doc('2023-24', {'1': row(rimfreq=[0.3, 50])})
        old = doc('2023-24', {'1': row(rimfreq=[0.3, 50])}, why=why)
        self.assertEqual(XFL.keep_published(new, old), ['mhunt'])
        self.assertEqual(XFL.withheld(new)['mhunt'], why['mhunt'])

    def test_nothing_from_another_season_or_no_file(self):
        new = doc('2025-26', {'1': row(rimfreq=[0.3, 50])})
        self.assertEqual(XFL.keep_published(new, None), [])
        self.assertEqual(XFL.keep_published(new, doc('2024-25', {'1': row(mtchc=[0.4, 9])})), [])
        self.assertIsNone(new['players']['1']['season'][I['mtchc']])

    def test_an_old_key_list_is_read_by_name(self):
        keys = list(reversed(K))
        r = [None] * len(K)
        r[keys.index('mtchc')] = [0.5, 700]
        old = doc('2025-26', {'7': r}, keys=keys)
        new = doc('2025-26', {})
        self.assertEqual(XFL.keep_published(new, old, roster=['7']), ['mtchc'])
        self.assertEqual(new['players']['7']['season'][I['mtchc']], [0.5, 700])
        self.assertEqual(sum(c is not None for c in new['players']['7']['season']), 1)   # nothing else, nowhere else

    def test_an_old_row_shorter_than_the_keys(self):
        old = doc('2025-26', {'7': [None] * (len(K) - 5)}, keys=K[:-5])
        old['players']['7']['season'][I['mtchc']] = [0.5, 700]
        new = doc('2025-26', {})
        self.assertEqual(XFL.keep_published(new, old, roster=['7']), ['mtchc'])

    def test_not_kept_a_player_off_the_roster_an_allowed_drop_or_a_live_reason(self):
        old = doc('2025-26', {'1': row(mtchc=[0.4, 800], mhunt=[0.2, 300]), '9': row(mtchc=[0.1, 100])})
        new = doc('2025-26', {'1': row(rimfreq=[0.3, 50])})
        self.assertEqual(XFL.keep_published(new, old, drop={'mhunt'}, roster=['1']), ['mtchc'])
        self.assertNotIn('9', new['players'])                                   # not brought back
        self.assertIsNone(new['players']['1']['season'][I['mhunt']])          # dropped on purpose
        live = doc('2026-27', {'1': row(rimfreq=[0.3, 50])}, why={'mhunt': 'still thin this season'})
        live['through'] = '2026-12-08'
        fin = doc('2026-27', {'1': row(rimfreq=[0.3, 50])})
        XFL.keep_published(fin, live, roster=['1'])
        self.assertNotIn('mhunt', fin.get('why', {}))                          # an in-season note is not carried

    def test_allowed_drops_reads_the_guard_list(self):
        env = {'EXT_GUARD_ALLOW': '2023-24:mhunt, 2025-26:mtchc,age:mtchc'}
        self.assertEqual(XFL.allowed_drops('2023-24', env), {'mhunt'})
        self.assertEqual(XFL.allowed_drops('2019-20', env), set())


class KeepPanels(unittest.TestCase):
    def test_a_panel_field_the_build_cannot_make_is_kept(self):
        new = {'season': '2018-19', 'players': {'1': {'pt': [1]}, '2': {'pt': [2]}}}
        old = {'season': '2018-19', 'players': {'1': {'pt': [9]}, '1626224': {'nis': 1}}}
        self.assertEqual(XFL.keep_published_panels(new, old, roster=['1', '2', '1626224']), ['nis'])
        self.assertEqual(new['players']['1626224'], {'nis': 1})              # his only panel field: still kept
        self.assertEqual(new['players']['1'], {'pt': [1]})                  # what it made stands

    def test_panels_not_kept_off_the_roster_retired_or_dropped(self):
        old = {'season': '2018-19', 'players': {'1': {'nis': 1, 'retired_field': [3]}, '8': {'nis': 1}}}
        new = {'season': '2018-19', 'players': {'1': {'pt': [1]}}}
        self.assertEqual(XFL.keep_published_panels(new, old, roster=['1']), ['nis'])
        self.assertNotIn('8', new['players'])
        self.assertNotIn('retired_field', new['players']['1'])
        new = {'season': '2018-19', 'players': {'1': {'pt': [1]}}}
        self.assertEqual(XFL.keep_published_panels(new, old, drop={'nis'}, roster=['1']), [])

    def test_not_from_another_season(self):
        new = {'season': '2018-19', 'players': {}}
        self.assertEqual(XFL.keep_published_panels(new, {'season': '2017-18', 'players': {'5': {'nis': 1}}}), [])


class BuildSeason(unittest.TestCase):
    """build_ext.build_season with no seed at all (no NBA tables): every stat the published file has is still there."""
    def test_a_seedless_build_blanks_nothing(self):
        import build_ext as B
        B.install_seed(None)            # no network: every NBA table is "not in seed"
        S = '2025-26'
        src = os.path.join(ROOT, 'public', 'savant-ext', 's', f'{S}.json')
        arch = json.load(open(os.path.join(ROOT, 'public', 'savant-data.json')))
        pub = tempfile.mkdtemp()
        try:
            os.makedirs(os.path.join(pub, 'savant-ext', 's'))
            shutil.copy(src, os.path.join(pub, 'savant-ext', 's'))
            before = json.load(open(src))
            # plant the two Mac-only stats, as they were before Dec 9, so the test does not depend on today's files
            planted = copy.deepcopy(before)
            pid = next(iter(planted['players']))
            planted['players'][pid]['season'][planted['keys'].index('mtchc')] = [0.123, 456]
            json.dump(planted, open(os.path.join(pub, 'savant-ext', 's', f'{S}.json'), 'w'))
            os.makedirs(os.path.join(pub, 'savant-ext', 'panels'))
            nis_pid = str(next(p['id'] for p in arch['data'][S]['players'] if isinstance(p.get('id'), int)))
            json.dump({'schema': XFL.SCHEMA, 'season': S, 'generated': 'x', 'players': {nis_pid: {'nis': 1}}},
                      open(os.path.join(pub, 'savant-ext', 'panels', f'{S}.json'), 'w'))
            info = B.build_season(S, arch['data'][S]['players'], None, pub, log=lambda *_: None)
            after = json.load(open(os.path.join(pub, 'savant-ext', 's', f'{S}.json')))
            import ext_guard as G
            import ext_config as XC
            # nothing goes, except what ext_config leaves out of this season on purpose, each with its reason (B401, B404)
            left_out = {k for (k, s) in XC.LEFT_OUT if s == S}
            self.assertEqual(G.valued(planted) - G.valued(after), left_out & G.valued(planted))
            self.assertEqual(after['players'][pid]['season'][after['keys'].index('mtchc')], [0.123, 456])
            self.assertIn('mtchc', info['kept'])
            panels = json.load(open(os.path.join(pub, 'savant-ext', 'panels', f'{S}.json')))['players']
            self.assertEqual(panels[nis_pid].get('nis'), 1)
        finally:
            shutil.rmtree(pub)


class Guard(unittest.TestCase):
    def setUp(self):
        self.pub = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.pub, 'savant-ext', 's'))
        self.head = {}

    def tearDown(self):
        shutil.rmtree(self.pub)

    def put(self, season, d, head):
        json.dump(d, open(os.path.join(self.pub, 'savant-ext', 's', f'{season}.json'), 'w'))
        self.head[f's/{season}.json'] = head

    def problems(self, **kw):
        import ext_guard as G
        key = lambda p: '/'.join(p.replace(os.sep, '/').split('/')[-2:])
        listing = lambda rel: [k.split('/')[1] for k in self.head if k.split('/')[0] == os.path.basename(rel)]
        return G.problems(self.pub, head=lambda p: self.head.get(key(p)), listing=listing, **kw)

    def test_a_stat_blanked_everywhere_stops_it(self):
        self.put('2025-26', doc('2025-26', {'1': row(rimfreq=[0.3, 50])}),
                 doc('2025-26', {'1': row(rimfreq=[0.3, 50], mtchc=[0.4, 800])}))
        self.assertEqual(self.problems(), ['2025-26: mtchc had values for 1 players and now has none'])

    def test_fewer_players_is_not_a_failure(self):
        self.put('2025-26', doc('2025-26', {'1': row(mtchc=[0.4, 800])}),
                 doc('2025-26', {'1': row(mtchc=[0.4, 800]), '2': row(mtchc=[0.1, 100])}))
        self.assertEqual(self.problems(), [])

    def test_allowed_by_name_and_the_live_season_skipped(self):
        self.put('2023-24', doc('2023-24', {}), doc('2023-24', {'1': row(mhunt=[0.2, 300])}))
        self.put('2026-27', doc('2026-27', {}), doc('2026-27', {'1': row(mhunt=[0.2, 300])}))
        self.assertEqual(self.problems(allow=['2023-24:mhunt'], live='2026-27'), [])
        self.assertEqual(len(self.problems(live='2026-27')), 1)

    def test_a_panel_field_dropped_for_everyone_stops_it(self):
        os.makedirs(os.path.join(self.pub, 'savant-ext', 'panels'))
        json.dump({'season': '2018-19', 'players': {'1': {'pt': [1]}}}, open(os.path.join(self.pub, 'savant-ext', 'panels', '2018-19.json'), 'w'))
        self.head['panels/2018-19.json'] = {'season': '2018-19', 'players': {'1': {'pt': [1]}, '1626224': {'nis': 1}}}
        self.assertEqual(self.problems(), ['2018-19 panels: nis was set for 1 players and now for none'])

    def test_a_panels_file_gone(self):
        self.head['panels/2018-19.json'] = {'season': '2018-19', 'players': {'1': {'pt': [1]}}}
        self.assertEqual(self.problems(), ['2018-19: the panels file is gone'])

    def test_it_fails_closed_when_git_cannot_be_read(self):
        import ext_guard as G
        def broken(_):
            raise G.GitUnreadable('no HEAD')
        with self.assertRaises(G.GitUnreadable):
            G.problems(self.pub, head=broken, listing=lambda rel: ['2025-26.json'])
        out = subprocess.run([sys.executable, os.path.join(HERE, 'ext_guard.py'), '--public', self.pub], cwd=self.pub,
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 2, out.stdout + out.stderr)
        self.assertIn('could not read HEAD', out.stdout)

    def test_a_season_file_gone(self):
        self.head['s/2019-20.json'] = doc('2019-20', {'1': row(mtchc=[0.4, 800])})
        self.assertEqual(self.problems(), ['2019-20: the season file is gone'])


if __name__ == '__main__':
    unittest.main(verbosity=1)
