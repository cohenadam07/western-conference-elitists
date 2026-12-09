"""A comp card names a player the way his own card does (Dec 2026, item 2h).

add_comps() copies names before the accent pass, so until Dec 2026 "Audric Estime" stood on 8 comp cards in 2026
while his own card said "Audric Estimé". keep_accented_names() now fixes the comps and weakness comps too.

    python3 pipeline/football/tests_accents.py
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build  # noqa: E402

ESTIME = '00-0039353'


def season(name):
    return {'players': [
        {'id': ESTIME, 'name': name, 'comps': [], 'wcomps': []},
        {'id': 'A', 'name': 'Some Back', 'comps': [{'id': ESTIME, 'name': 'Audric Estime', 'score': 90, 'team': 'DEN'}],
         'wcomps': [{'id': ESTIME, 'name': 'Audric Estime', 'score': 80, 'team': 'DEN'},
                    {'id': 'B', 'name': 'Plain Name', 'score': 70, 'team': 'NO'}]},
    ]}


class CompNames(unittest.TestCase):
    def test_comps_take_the_archive_spelling(self):
        with tempfile.TemporaryDirectory() as d:
            arch = os.path.join(d, 'football-savant-data.json')
            json.dump({'data': {'2025': season('Audric Estimé')}}, open(arch, 'w'))
            out = {'data': {'2026': season('Audric Estime')}}
            n, nc = build.keep_accented_names(out, arch)
        ps = out['data']['2026']['players']
        self.assertEqual(ps[0]['name'], 'Audric Estimé')
        self.assertEqual(ps[1]['comps'][0]['name'], 'Audric Estimé')
        self.assertEqual(ps[1]['wcomps'][0]['name'], 'Audric Estimé')
        self.assertEqual(ps[1]['wcomps'][1]['name'], 'Plain Name')
        self.assertEqual((n, nc), (1, 2))

    def test_comps_take_the_card_spelling_with_no_archive(self):
        out = {'data': {'2026': season('Audric Estimé')}}
        n, nc = build.keep_accented_names(out, None)
        self.assertEqual([c['name'] for c in out['data']['2026']['players'][1]['wcomps']], ['Audric Estimé', 'Plain Name'])
        self.assertEqual((n, nc), (0, 2))

    def test_nothing_to_fix_changes_nothing(self):
        out = {'data': {'2026': season('Audric Estime')}}
        before = json.dumps(out, sort_keys=True)
        self.assertEqual(build.keep_accented_names(out, None), (0, 0))
        self.assertEqual(json.dumps(out, sort_keys=True), before)


if __name__ == '__main__':
    unittest.main(verbosity=1)
