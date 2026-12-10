"""B95: GM Savant's state is never left off the gm-state release (state_release.sh).

    python3 pipeline/basketball/gm/tests_state_release.py

On Dec 10 2026 at 00:52Z `gh release upload gm-state gm-state.enc --clobber` got HTTP 502 after deleting the old
asset; the run reported success and the release had no state. These tests drive state_release.sh against a fake `gh`
that keeps assets in a folder and fails on request, the way GitHub did:

    FAKE_GH_FAIL="gm-state.enc=after-delete*3"   upload of that asset deletes the old one, then fails, 3 times
                 "gm-state.enc=before-delete*1"  fails without touching the old one, once
                 "gm-state-next.enc=short*3"     "succeeds" but stores a truncated file
"""
import json
import os
import shutil
import stat
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, 'state_release.sh')

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, re, shutil, sys
D = os.environ['FAKE_GH_DIR']; A = os.path.join(D, 'assets'); S = os.path.join(D, 'state.json')
os.makedirs(A, exist_ok=True)
st = json.load(open(S)) if os.path.exists(S) else {'clock': 0, 'created': {}, 'fails': {}}
def save(): json.dump(st, open(S, 'w'))
def tick():
    st['clock'] += 1; n = st['clock']
    return f'2026-12-10T{n // 3600:02}:{n // 60 % 60:02}:{n % 60:02}Z'
for spec in filter(None, os.environ.get('FAKE_GH_FAIL', '').split(',')):
    name, rest = spec.split('='); mode, times = rest.split('*')
    st['fails'].setdefault(name, [mode, int(times)])
a = sys.argv[1:]
open(os.path.join(D, 'calls.log'), 'a').write(' '.join(a) + '\n')
if a[:2] == ['release', 'upload']:
    src = a[3]; name = os.path.basename(src); f = st['fails'].get(name)
    if f and f[1] > 0:
        f[1] -= 1
        if f[0] == 'after-delete' and os.path.exists(os.path.join(A, name)):
            os.remove(os.path.join(A, name)); st['created'].pop(name, None)
        if f[0] in ('after-delete', 'before-delete'):
            save(); print('HTTP 502: Bad Gateway', file=sys.stderr); sys.exit(1)
        if f[0] == 'short':
            open(os.path.join(A, name), 'wb').write(open(src, 'rb').read()[:-1]); st['created'][name] = tick(); save(); sys.exit(0)
    shutil.copy(src, os.path.join(A, name)); st['created'][name] = tick(); save(); sys.exit(0)
if a[:2] == ['release', 'delete-asset']:
    name = a[3]
    if os.path.exists(os.path.join(A, name)): os.remove(os.path.join(A, name)); st['created'].pop(name, None)
    save(); sys.exit(0)
if a[:2] == ['release', 'view']:
    q = a[a.index('--jq') + 1] if '--jq' in a else ''
    names = re.findall(r'\.name == "([^"]+)"', q)
    for n in sorted(os.listdir(A)):
        if names and n not in names: continue
        if '.size' in q: print(os.path.getsize(os.path.join(A, n)))
        elif '"\\(.createdAt)' in q: print(f"{st['created'][n]} {n}")
        elif '.createdAt' in q: print(st['created'][n])
    save(); sys.exit(0)
if a[:2] == ['release', 'download']:
    name = a[a.index('-p') + 1]; out = a[a.index('-D') + 1]
    if not os.path.exists(os.path.join(A, name)):
        print(f'no assets match the file pattern', file=sys.stderr); sys.exit(1)
    shutil.copy(os.path.join(A, name), os.path.join(out, name)); sys.exit(0)
print('fake gh: unexpected', a, file=sys.stderr); sys.exit(2)
'''


class Release(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='b95-')
        self.bin = os.path.join(self.d, 'bin'); os.makedirs(self.bin)
        gh = os.path.join(self.bin, 'gh')
        open(gh, 'w').write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)
        self.gh = os.path.join(self.d, 'gh'); os.makedirs(self.gh)
        self.new = os.path.join(self.d, 'new.enc'); open(self.new, 'wb').write(b'NEW STATE ' * 100)
        self.old = os.path.join(self.d, 'old.enc'); open(self.old, 'wb').write(b'old state ' * 90)

    def tearDown(self):
        assert self.d.startswith(tempfile.gettempdir()) and '/b95-' in self.d
        shutil.rmtree(self.d)

    def sh(self, script, fail=''):
        env = dict(os.environ, PATH=self.bin + os.pathsep + os.environ['PATH'], FAKE_GH_DIR=self.gh,
                   FAKE_GH_FAIL=fail, STATE_RETRY_WAITS='0 0')
        return subprocess.run(['bash', '-c', f'. "{HELPER}"; {script}'], env=env, capture_output=True, text=True)

    def assets(self):
        a = os.path.join(self.gh, 'assets')
        return {n: open(os.path.join(a, n), 'rb').read() for n in os.listdir(a)} if os.path.isdir(a) else {}

    def seed_old(self):
        """Yesterday's state, up the old way: gm-state.enc only."""
        r = self.sh(f'cp "{self.old}" "{self.d}/gm-state.enc" && gh release upload gm-state "{self.d}/gm-state.enc" --clobber')
        self.assertEqual(r.returncode, 0, r.stderr)

    def download(self):
        out = os.path.join(self.d, 'dl'); shutil.rmtree(out, ignore_errors=True)
        r = self.sh(f'state_download gm-state.enc "{out}"')
        p = os.path.join(out, 'gm-state.enc')
        return r, (open(p, 'rb').read() if os.path.exists(p) else None)

    # ---------------------------------------------------------------- uploads
    def test_both_copies_up(self):
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        new = open(self.new, 'rb').read()
        self.assertEqual(self.assets(), {'gm-state.enc': new, 'gm-state-next.enc': new})
        self.assertEqual(self.download()[1], new)

    def test_b95_502_after_delete_fails_red_and_the_spare_holds_it(self):
        """The Dec 10 failure, every try: the run fails, the release still has the new state, the next run reads it."""
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc', fail='gm-state.enc=after-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('::error::the new state is up only as gm-state-next.enc', r.stdout)
        self.assertEqual(set(self.assets()), {'gm-state-next.enc'})
        dr, got = self.download()
        self.assertEqual(dr.returncode, 0, dr.stdout + dr.stderr)
        self.assertEqual(got, open(self.new, 'rb').read())
        self.assertIn('::warning::starting from gm-state-next.enc', dr.stdout)

    def test_502_before_delete_the_newer_spare_wins(self):
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc', fail='gm-state.enc=before-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.assets()['gm-state.enc'], open(self.old, 'rb').read())     # yesterday's, untouched
        self.assertEqual(self.download()[1], open(self.new, 'rb').read())               # but the spare is newer

    def test_spare_fails_main_never_touched(self):
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc', fail='gm-state-next.enc=after-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('gm-state.enc was left as it was', r.stdout)
        self.assertEqual(self.assets(), {'gm-state.enc': open(self.old, 'rb').read()})
        calls = open(os.path.join(self.gh, 'calls.log')).read()
        self.assertEqual(sum(1 for l in calls.splitlines() if l.startswith('release upload') and l.split()[3].endswith('/gm-state.enc')), 1)  # the seed only

    def test_one_502_then_fine(self):
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc', fail='gm-state.enc=after-delete*1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('uploading gm-state.enc failed (try 1)', r.stdout)
        self.assertEqual(self.assets()['gm-state.enc'], open(self.new, 'rb').read())

    def test_listed_at_the_wrong_size_is_not_up(self):
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc', fail='gm-state.enc=short*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('lists it at', r.stdout)
        self.assertIn('took down gm-state.enc', r.stdout)
        self.assertEqual(set(self.assets()), {'gm-state-next.enc'})
        self.assertEqual(self.download()[1], open(self.new, 'rb').read())   # the spare, which did go up whole

    def test_a_short_spare_is_taken_down_and_yesterdays_kept(self):
        self.seed_old()
        r = self.sh(f'state_upload "{self.new}" gm-state.enc', fail='gm-state-next.enc=short*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.assets(), {'gm-state.enc': open(self.old, 'rb').read()})
        self.assertEqual(self.download()[1], open(self.old, 'rb').read())

    def test_empty_file_uploads_nothing(self):
        self.seed_old()
        empty = os.path.join(self.d, 'empty.enc'); open(empty, 'wb').close()
        r = self.sh(f'state_upload "{empty}" gm-state.enc')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.assets(), {'gm-state.enc': open(self.old, 'rb').read()})

    def test_the_mac_bundle_too(self):
        r = self.sh(f'state_upload "{self.new}" gm-mac.enc')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(set(self.assets()), {'gm-mac.enc', 'gm-mac-next.enc'})

    # ---------------------------------------------------------------- downloads
    def test_neither_is_a_failure(self):
        r, got = self.download()
        self.assertNotEqual(r.returncode, 0)
        self.assertIsNone(got)
        self.assertIn('has neither gm-state.enc nor gm-state-next.enc', r.stdout)

    def test_the_old_release_still_reads(self):
        """A release from before this change (gm-state.enc only) downloads as before, with no warning."""
        self.seed_old()
        r, got = self.download()
        self.assertEqual(got, open(self.old, 'rb').read())
        self.assertNotIn('::warning::', r.stdout)

    # ---------------------------------------------------------------- planted: the code this replaces
    def test_planted_the_old_line_reports_success_with_no_state(self):
        """main's last lines (pack && gh release upload --clobber; exit $rc) on the Dec 10 failure: exit 0, no state."""
        self.seed_old()
        r = self.sh(f'cp "{self.new}" "{self.d}/gm-state.enc"; rc=0; '
                    f'true && gh release upload gm-state "{self.d}/gm-state.enc" --clobber; exit $rc',
                    fail='gm-state.enc=after-delete*1')
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.assets(), {})


class Callers(unittest.TestCase):
    """Every move of the state goes through the helper, and a failed upload fails the run."""

    def src(self, name):
        return open(os.path.join(HERE, name)).read()

    def test_cloud_run(self):
        s = self.src('gm_cloud_run.sh')
        self.assertNotIn('release upload', s)
        self.assertNotIn('release download', s)
        self.assertIn('state_download gm-state.enc "$RUNNER_TEMP" ||', s)
        tail = s.rstrip().splitlines()[-2:]
        self.assertEqual(tail, ['state_upload "$RUNNER_TEMP/gm-state.enc" gm-state.enc || exit 1', 'exit $rc'])

    def test_mac_pull(self):
        s = self.src('mac_pull.sh')
        self.assertNotIn('release upload', s)
        self.assertNotIn('release download', s)
        self.assertIn('state_upload "$T/gm-mac.enc" gm-mac.enc || rc=1', s)
        self.assertIn('state_upload "$T/gm-state.enc" gm-state.enc || rc=1', s)
        self.assertIn('state_download gm-state.enc "$T0"', s)

    def test_shell_syntax(self):
        for n in ('state_release.sh', 'gm_cloud_run.sh', 'mac_pull.sh'):
            r = subprocess.run(['bash', '-n', os.path.join(HERE, n)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f'{n}: {r.stderr}')


if __name__ == '__main__':
    unittest.main(verbosity=1)
