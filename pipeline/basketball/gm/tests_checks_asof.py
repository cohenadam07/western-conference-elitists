"""checks_bug_squash_4.py's as-of day and its Control Room line (item 2b, review of #138). No GM state needed.

    python3 -m unittest tests_checks_asof
"""
import ast
import json
import os
import shutil
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = open(os.path.join(HERE, 'checks_bug_squash_4.py')).read()
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))


def build_asof():
    """The function alone (the script runs its checks on import)."""
    fn = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == 'build_asof')
    ns = {'os': os, 'json': json}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), 'checks_bug_squash_4.py', 'exec'), ns)
    return ns['build_asof']


class AsOf(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.root, 'data'))
        os.makedirs(os.path.join(self.root, 'pipeline', 'basketball', 'gm', 'out'))
        self.f = build_asof()

    def tearDown(self):
        shutil.rmtree(self.root)

    def write(self, path, obj):
        json.dump(obj, open(os.path.join(self.root, path), 'w'))

    def test_the_day_credit_was_built_for_wins_over_the_heartbeat(self):
        # a run at 00:32 UTC on Dec 10: credit.py's day is Dec 10, the heartbeat's (Eastern) Dec 9
        self.write('data/gm-refresh.json', {'asof': '2026-12-09'})
        self.write('pipeline/basketball/gm/out/credit_gate.json', {'as_of': '2026-12-10', 'open_vacancies': []})
        self.assertEqual(self.f(self.root, {}), ('2026-12-10', 'out/credit_gate.json'))

    def test_an_as_of_rebuild_names_its_day(self):
        self.write('pipeline/basketball/gm/out/credit_gate.json', {'as_of': '2026-12-10'})
        self.assertEqual(self.f(self.root, {'GM_ASOF': '2026-02-05'}), ('2026-02-05', 'GM_ASOF'))

    def test_a_build_from_before_the_field_reads_the_heartbeat(self):
        self.write('data/gm-refresh.json', {'asof': '2026-12-09'})
        self.write('pipeline/basketball/gm/out/credit_gate.json', {'open_vacancies': []})
        self.assertEqual(self.f(self.root, {}), ('2026-12-09', 'data/gm-refresh.json'))

    def test_no_day_at_all_stops(self):
        with self.assertRaises(SystemExit):
            self.f(self.root, {})

    def test_never_a_typed_day(self):
        self.assertNotIn("'2026-12-08'", SRC)


class Wiring(unittest.TestCase):
    def test_credit_records_its_day(self):
        self.assertIn("report['as_of'] = TODAY", open(os.path.join(HERE, 'credit.py')).read())

    def test_a_failed_check_is_a_failure_on_the_control_room(self):
        wf = open(os.path.join(ROOT, '.github', 'workflows', 'gm-savant-cloud.yml')).read()
        a = wf.index('- name: Bug-squash checks on what was built')
        b = wf.index('- name: Control Room check-in', a)
        step = wf[a:b]
        self.assertIn('id: checks', step)
        self.assertIn("steps.refresh.outputs.rc == '2'", step)              # runs on the usual held-transaction nights
        self.assertIn('checks_bug_squash_4.py --detail', step)
        # the check-in never turns a failed job amber: main sends exit 2 as a failure, and #134's warning state is only for a
        # run that otherwise succeeded. The failed checks lead the detail line (checks_bug_squash_4.py --detail)
        checkin = wf[b:]
        self.assertTrue('STATE=warning' not in checkin or '"$STATE" = success ]; then STATE=warning' in checkin)
        self.assertIn('bug-squash checks: ', SRC)


if __name__ == '__main__':
    unittest.main()
