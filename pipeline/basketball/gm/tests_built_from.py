"""tests_built_from.py: the checks after a refresh read what the refresh read (B663).
    python3 -W ignore pipeline/basketball/gm/tests_built_from.py
A small repository goes through Dec 31, 2026: the refresh starts, Basketball Savant publishes, the refresh is replayed on it."""
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FLOW = os.path.join(HERE, '..', '..', '..', '.github', 'workflows', 'gm-savant-cloud.yml')


class BuiltFrom(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = os.path.join(t.name, 'site')
        self.mark = os.path.join(t.name, 'mark')
        os.makedirs(self.dir)
        self.sh('git init -q -b main . && git config user.name t && git config user.email t@example.com && git config commit.gpgsign false')
        self.write(court='old', page='old', ledger='old', both='old', gone='old')
        self.sh('git add -A && git commit -qm start')

    def sh(self, line):
        r = subprocess.run(['bash', '-c', f'set -euo pipefail\n. "{HERE}/built_from.sh"\n{line}'], cwd=self.dir, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def write(self, **files):
        for f, v in files.items():
            with open(os.path.join(self.dir, f), 'w') as h:
                h.write(v)

    def read(self):
        return {f: open(os.path.join(self.dir, f)).read() for f in sorted(os.listdir(self.dir)) if f != '.git'}

    def night(self):
        self.sh(f'built_from_mark "{self.mark}"')
        self.write(court='new', both='theirs', added='new')                     # Basketball Savant, meanwhile
        self.sh('git rm -q gone && git add -A && git commit -qm nba')
        self.write(page='built', both='built')                                  # the refresh's commit, replayed on it
        self.sh('git add -A && git commit -qm gm')
        self.write(ledger='working')                                            # and the working files it leaves changed

    def test_the_checks_see_the_builds_numbers_and_main_is_put_back(self):
        self.night()
        before = self.read()
        out = self.sh(f'built_from_take "{self.mark}"; for f in court page both ledger added; do printf "%s " "$(cat $f)"; done; built_from_give')
        self.assertIn('1 files as the build read them', out)
        self.assertIn('old built built working new', out)
        self.assertEqual(self.read(), before)
        self.assertEqual(self.sh('git status --porcelain').split(), ['M', 'ledger'])

    def test_main_did_not_move(self):
        self.sh(f'built_from_mark "{self.mark}"')
        self.assertIn('has not moved', self.sh(f'built_from_take "{self.mark}"; built_from_give'))          # nothing to commit
        self.write(page='built')
        self.sh('git commit -qam gm')
        self.assertIn('0 files', self.sh(f'built_from_take "{self.mark}"; built_from_give'))
        self.assertEqual(self.read()['page'], 'built')

    def test_no_record_is_a_failure(self):
        self.sh(f'! built_from_take "{self.mark}"')

    def test_the_job_uses_it(self):
        with open(FLOW) as f:
            step = f.read().split('Bug-squash checks on what was built')[1]
        self.assertLess(step.index('trap built_from_give EXIT'), step.index('built_from_take'))
        self.assertLess(step.index('built_from_take'), step.index('/tests_'))
        with open(os.path.join(HERE, 'gm_cloud_run.sh')) as f:
            run = f.read()
        self.assertLess(run.index('built_from_mark'), run.index('gm_update.py ${1'))


if __name__ == '__main__':
    unittest.main()
