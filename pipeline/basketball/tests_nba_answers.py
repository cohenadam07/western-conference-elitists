"""A pull that NBA.com does not answer must stop and say so (Dec 29 2026, a VPN). The tables here are made up.

    python3 -W ignore pipeline/basketball/tests_nba_answers.py
"""
import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nba_answers as NA  # noqa: E402


def quiet(f, *a, **k):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            r = f(*a, **k)
        except SystemExit as e:
            r = e
    return r, out.getvalue()


class First(unittest.TestCase):
    def test_no_answer(self):
        def ask():
            raise TimeoutError()
        waits = []
        r, _ = quiet(NA.answers, ask, sleep=waits.append)
        self.assertEqual((r, len(waits)), (False, 2))

    def test_an_empty_table_is_no_answer(self):
        self.assertFalse(quiet(NA.answers, lambda: [], sleep=lambda s: None)[0])

    def test_one_slow_try_is_forgiven(self):
        left = [TimeoutError(), ['a game']]

        def ask():
            x = left.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        self.assertTrue(quiet(NA.answers, ask, sleep=lambda s: None)[0])


class PartWay(unittest.TestCase):
    def run_of(self, *stale):
        w = NA.Watch()
        return quiet(lambda: [w.after(s) for s in stale])

    def test_four_in_a_row_stops_it(self):
        r, out = self.run_of(1, 2, 3, 4)
        self.assertIsInstance(r, SystemExit)
        self.assertEqual(r.code, NA.EXIT)
        self.assertTrue(out.strip().endswith(NA.WHY))

    def test_a_few_slow_tables_do_not(self):
        self.assertEqual(len(self.run_of(0, 1, 2, 3, 3, 4, 5, 6, 6)[0]), 9)

    def test_a_step_that_forgives_errors_cannot_swallow_it(self):
        def step():
            try:
                NA.stop()
            except Exception:  # noqa
                return 'swallowed'
        self.assertIsInstance(quiet(step)[0], SystemExit)


class TheJob(unittest.TestCase):
    """The real lines of publish_tracking.sh, with a stand-in for the export."""

    def job(self, code, says):
        sh = open(os.path.join(HERE, 'publish_tracking.sh')).read()
        m = re.search(r'^PYTHONPATH=.*export_tracking\.py.*?^\[ \$rc -eq 0 \][^\n]*\n', sh, re.S | re.M)
        d = tempfile.mkdtemp()
        os.makedirs(os.path.join(d, 'pipeline/basketball'))
        with open(os.path.join(d, 'pipeline/basketball/export_tracking.py'), 'w') as f:
            f.write(f'print({says!r})\nraise SystemExit({code})\n')
        r = subprocess.run(['bash', '-c', 'set -uo pipefail\n' + m.group(0) + 'echo went on'], capture_output=True, text=True,
                           env=dict(os.environ, WT=d, PY=sys.executable, OUT=d))
        return r.returncode, r.stdout.strip().splitlines()[-1]

    def test_it_publishes_nothing_and_the_last_line_says_why(self):
        self.assertEqual(self.job(4, NA.WHY), (1, NA.WHY))

    def test_any_other_failure_still_stops_it(self):
        self.assertEqual(self.job(1, 'x'), (1, 'export failed'))

    def test_a_good_export_goes_on(self):
        self.assertEqual(self.job(0, 'x'), (0, 'went on'))

    def test_the_export_asks_before_it_starts(self):
        t = open(os.path.join(HERE, 'export_tracking.py')).read()
        self.assertLess(t.index('NA.answers('), t.index('rc = R.main('))
        self.assertEqual(t.count('watch.after(len(E.STALE_USED))'), 2)


if __name__ == '__main__':
    unittest.main()
