"""B95: GM Savant's state is never left off the gm-state release (state_release.sh).

    python3 pipeline/basketball/gm/tests_state_release.py

On Dec 10 2026 at 00:52Z `gh release upload gm-state gm-state.enc --clobber` got HTTP 502 after deleting the old
asset; the run reported success and the release had no state. These tests drive state_release.sh against a fake `gh`
that keeps assets in a folder and fails on request, the way GitHub did:

    FAKE_GH_FAIL="gm-state.enc=after-delete*3"   upload of that asset deletes the old one, then fails, 3 times
                 "gm-state.enc=before-delete*1"  fails without touching the old one, once
                 "gm-state-next.enc=short*3"     "succeeds" but stores a truncated file
                 "gm-state.enc=stored-502*1"     stores it whole, then answers 502 (short-502: truncated, then 502)
                 "gm-state.enc=other-502*1"      another writer's file lands whole instead, then 502
                 "gm-state-next.enc=beside*1"    stored whole, while a person puts a whole file up as the other name
                 "gm-state.enc=vanish*1"         a download finds it deleted (a run replacing it meanwhile)
                 "gm-state.enc=dlfail*1"         a download fails, nothing changed (garbled: arrives with a byte extra)
                 "del:gm-state.enc=fail*1"       delete-asset fails
                 "view=fail*3+4"                 the asset list can't be read 3 times, after 4 good reads
                 "runs=fail*1"                   `gh run list` fails (FAKE_GH_LIVE_RUNS: how many cloud runs are live)
    FAKE_GH_FROZEN=1                             the clock doesn't move: two uploads made "at the same second"

Like GitHub, the fake keeps each asset's label (the uploader's "<name> sha256:<hex>") and the digest of what it
stored, and answers `gh release view --jq` by running the helper's own query through jq, the way gh does. It refuses
an upload over an existing asset without --clobber, as gh does. After every call it records which copies the release
holds whole (history.jsonl), so a test can check every moment of a night, not only its end.

The specs are reset for every shell the tests start (FAKE_GH_RUN), so each night of a test fails its own way.
"""
import hashlib
import json
import os
import random
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
HELPER = os.path.join(HERE, 'state_release.sh')

FAKE_GH = r'''#!/usr/bin/env python3
import atexit, hashlib, json, os, re, shutil, subprocess, sys
D = os.environ['FAKE_GH_DIR']; A = os.path.join(D, 'assets'); S = os.path.join(D, 'state.json')
os.makedirs(A, exist_ok=True)
st = json.load(open(S)) if os.path.exists(S) else {'clock': 0, 'created': {}, 'state': {}, 'label': {}, 'nodigest': [],
                                                    'fails': {}, 'spec': None}
def save(): json.dump(st, open(S, 'w'))
def tick():
    if not os.environ.get('FAKE_GH_FROZEN'): st['clock'] += 1
    n = st['clock']
    return f'2026-12-10T{n // 3600:02}:{n // 60 % 60:02}:{n % 60:02}Z'
spec = os.environ.get('FAKE_GH_RUN', '') + '|' + os.environ.get('FAKE_GH_FAIL', '')
if spec != st['spec']:
    st['spec'] = spec; st['fails'] = {}
    for s in filter(None, spec.split('|', 1)[1].split(',')):
        name, rest = s.split('='); mode, times = rest.split('*'); skip = 0
        if '+' in times: times, skip = times.split('+')
        st['fails'][name] = [mode, int(times), int(skip)]
def failing(name):
    f = st['fails'].get(name)
    if not f: return None
    if f[2] > 0: f[2] -= 1; return None
    if f[1] > 0: f[1] -= 1; return f[0]
    return None
def gone(name):
    if os.path.exists(os.path.join(A, name)): os.remove(os.path.join(A, name))
    for k in ('created', 'state', 'label'): st[k].pop(name, None)
    if name in st['nodigest']: st['nodigest'].remove(name)     # a new upload gets a digest
def sha(n): return hashlib.sha256(open(os.path.join(A, n), 'rb').read()).hexdigest()
@atexit.register
def history():                  # the copies that hold what their uploader sent, after this call: {name: first 9 bytes}
    held = {n: open(os.path.join(A, n), 'rb').read(9).decode('latin1') for n in sorted(os.listdir(A))
            if st['state'].get(n, 'uploaded') == 'uploaded' and st['label'].get(n, '') in ('', f'{n} sha256:{sha(n)}')}
    open(os.path.join(D, 'history.jsonl'), 'a').write(json.dumps(held) + '\n')
a = sys.argv[1:]
open(os.path.join(D, 'calls.log'), 'a').write(' '.join(a) + '\n')
if a[:2] == ['release', 'upload']:
    src, _, label = a[3].partition('#'); name = os.path.basename(src)
    if os.path.exists(os.path.join(A, name)) and '--clobber' not in a:
        save(); print(f'asset under the same name already exists: [{name}]', file=sys.stderr); sys.exit(1)
    mode = failing(name)
    if mode == 'after-delete': gone(name)
    if mode in ('after-delete', 'before-delete'):
        save(); print('HTTP 502: Bad Gateway', file=sys.stderr); sys.exit(1)
    data = open(src, 'rb').read()
    if mode == 'other-502':     # another writer's upload lands whole meanwhile, and this one gets 502
        data = b'OTHER RUN ' * 100; label = f'{name} sha256:' + hashlib.sha256(data).hexdigest()
    if mode == 'beside':        # while this one goes up, a person puts a whole file up as the other name
        o = name.replace('-next.enc', '.enc') if name.endswith('-next.enc') else name[:-4] + '-next.enc'
        gone(o); od = b'A PERSON  ' * 100
        open(os.path.join(A, o), 'wb').write(od)
        st['created'][o] = tick(); st['state'][o] = 'uploaded'; st['label'][o] = f'{o} sha256:' + hashlib.sha256(od).hexdigest()
    gone(name)
    open(os.path.join(A, name), 'wb').write(data[:-1] if mode in ('short', 'short-502') else data)
    st['created'][name] = tick(); st['state'][name] = 'uploaded'; st['label'][name] = label; save()
    if mode in ('stored-502', 'short-502', 'other-502'): print('HTTP 502: Bad Gateway', file=sys.stderr); sys.exit(1)
    sys.exit(0)
if a[:2] == ['release', 'delete-asset']:
    name = a[3]
    if failing('del:' + name): save(); print('HTTP 502: Bad Gateway', file=sys.stderr); sys.exit(1)
    gone(name); save(); sys.exit(0)
if a[:2] == ['release', 'view']:
    if failing('view'):
        save(); print('HTTP 502: Bad Gateway', file=sys.stderr); sys.exit(1)
    assets = [{'name': n, 'label': st['label'].get(n, ''), 'size': os.path.getsize(os.path.join(A, n)),
               'createdAt': st['created'].get(n, '2026-12-10T00:00:00Z'), 'state': st['state'].get(n, 'uploaded'),
               'digest': None if n in st['nodigest'] else 'sha256:' + sha(n)} for n in sorted(os.listdir(A))]
    q = a[a.index('--jq') + 1]          # the helper's own query, through jq as gh runs it
    out = subprocess.run(['jq', '-r', q], input=json.dumps({'assets': assets}), capture_output=True, text=True)
    if out.returncode: print('fake gh: jq failed:', out.stderr, file=sys.stderr); sys.exit(2)
    sys.stdout.write(out.stdout); save(); sys.exit(0)
if a[:2] == ['release', 'download']:
    name = a[a.index('-p') + 1]; out = a[a.index('-D') + 1]; mode = failing(name)
    if mode == 'vanish': gone(name)
    if mode == 'garbled' and os.path.exists(os.path.join(A, name)):
        shutil.copy(os.path.join(A, name), os.path.join(out, name)); open(os.path.join(out, name), 'ab').write(b'x')
        save(); sys.exit(0)
    if mode or not os.path.exists(os.path.join(A, name)):
        save(); print('no assets match the file pattern', file=sys.stderr); sys.exit(1)
    shutil.copy(os.path.join(A, name), os.path.join(out, name)); save(); sys.exit(0)
if a[:2] == ['run', 'list']:
    if failing('runs'): save(); print('HTTP 502', file=sys.stderr); sys.exit(1)
    print(os.environ.get('FAKE_GH_LIVE_RUNS', '0')); save(); sys.exit(0)
print('fake gh: unexpected', a, file=sys.stderr); sys.exit(2)
'''


class Fake(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix='b95-')
        self.bin = os.path.join(self.d, 'bin'); os.makedirs(self.bin)
        gh = os.path.join(self.bin, 'gh')
        open(gh, 'w').write(FAKE_GH)
        os.chmod(gh, os.stat(gh).st_mode | stat.S_IEXEC)
        self.gh = os.path.join(self.d, 'gh'); os.makedirs(self.gh)
        self.new = self.bundle('new.enc', b'NEW STATE ' * 100)
        self.old = self.bundle('old.enc', b'old state ' * 90)

    def tearDown(self):
        assert self.d.startswith(tempfile.gettempdir()) and '/b95-' in self.d
        shutil.rmtree(self.d)

    def bundle(self, name, data):
        p = os.path.join(self.d, name); open(p, 'wb').write(data)
        return p

    def env(self, fail='', **extra):
        self.runs = getattr(self, 'runs', 0) + 1
        return dict(os.environ, PATH=self.bin + os.pathsep + os.environ['PATH'], FAKE_GH_DIR=self.gh,
                    FAKE_GH_FAIL=fail, FAKE_GH_RUN=str(self.runs), STATE_RETRY_WAITS='0 0', **extra)

    def sh(self, script, fail='', **extra):
        return subprocess.run(['bash', '-c', f'. "{HELPER}"; {script}'], env=self.env(fail, **extra),
                              capture_output=True, text=True)

    def assets(self):
        a = os.path.join(self.gh, 'assets')
        return {n: open(os.path.join(a, n), 'rb').read() for n in os.listdir(a)} if os.path.isdir(a) else {}

    def fake_state(self):
        return json.load(open(os.path.join(self.gh, 'state.json')))

    def whole(self):
        """The copies the release holds whole: no label, or a label naming what is stored."""
        st = self.fake_state()
        return {n: v for n, v in self.assets().items()
                if st['label'].get(n, '') in ('', f'{n} sha256:' + hashlib.sha256(v).hexdigest())}

    def history(self, since=0):
        p = os.path.join(self.gh, 'history.jsonl')
        lines = open(p).read().splitlines() if os.path.exists(p) else []
        return [json.loads(l) for l in lines[since:]], len(lines)

    def calls(self, verb):
        p = os.path.join(self.gh, 'calls.log')
        return [l for l in open(p).read().splitlines() if l.startswith(verb)] if os.path.exists(p) else []

    def upload(self, path, fail='', asset='gm-state.enc'):
        return self.sh(f'state_upload "{path}" {asset}', fail)

    def seed_old(self):
        """Yesterday's state, up the old way: gm-state.enc only, no label (as step 0 of the sitting puts it back)."""
        r = self.sh(f'cp "{self.old}" "{self.d}/gm-state.enc" && gh release upload gm-state "{self.d}/gm-state.enc" --clobber')
        self.assertEqual(r.returncode, 0, r.stderr)

    def download(self, fail='', **extra):
        out = os.path.join(self.d, 'dl'); shutil.rmtree(out, ignore_errors=True)
        r = self.sh(f'state_download gm-state.enc "{out}"', fail, **extra)
        p = os.path.join(out, 'gm-state.enc')
        return r, (open(p, 'rb').read() if os.path.exists(p) else None)

    def read(self, p):
        return open(p, 'rb').read()

    def night(self, n, fail='', size=100):
        p = self.bundle(f'night{n}.enc', (f'NIGHT {n:03} '.encode()) * size)
        return self.upload(p, fail), self.read(p)


class Uploads(Fake):
    def test_both_copies_up(self):
        self.seed_old()
        r = self.upload(self.new)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        new = self.read(self.new)
        self.assertEqual(self.assets(), {'gm-state.enc': new, 'gm-state-next.enc': new})
        self.assertEqual(self.fake_state()['label']['gm-state.enc'], 'gm-state.enc sha256:' + hashlib.sha256(new).hexdigest())
        self.assertEqual(self.download()[1], new)

    def test_b95_502_after_delete_fails_red_and_the_spare_holds_it(self):
        """The Dec 10 failure, every try: the run fails, the release still has the new state, the next run reads it."""
        self.seed_old()
        r = self.upload(self.new, 'gm-state.enc=after-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('::error::the new state is up only as gm-state-next.enc', r.stdout)
        self.assertEqual(set(self.assets()), {'gm-state-next.enc'})
        dr, got = self.download()
        self.assertEqual(dr.returncode, 0, dr.stdout + dr.stderr)
        self.assertEqual(got, self.read(self.new))
        self.assertIn('::warning::starting from gm-state-next.enc', dr.stdout)

    def test_502_before_delete_the_newer_spare_wins(self):
        self.seed_old()
        r = self.upload(self.new, 'gm-state.enc=before-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.assets()['gm-state.enc'], self.read(self.old))     # yesterday's, untouched
        self.assertEqual(self.download()[1], self.read(self.new))               # but the spare is newer

    def test_first_copy_fails_the_newest_never_written_over(self):
        self.seed_old()
        r = self.upload(self.new, 'gm-state-next.enc=after-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('gm-state.enc, the newest whole copy before this upload, was not written over', r.stdout)
        self.assertEqual(self.assets(), {'gm-state.enc': self.read(self.old)})
        self.assertEqual(len([c for c in self.calls('release upload') if c.split()[3].split('#')[0].endswith('/gm-state.enc')]), 1)

    def test_one_502_then_fine(self):
        self.seed_old()
        r = self.upload(self.new, 'gm-state.enc=after-delete*1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('uploading gm-state.enc returned an error (try 1)', r.stdout)
        self.assertEqual(self.assets()['gm-state.enc'], self.read(self.new))

    def test_a_502_after_github_stored_it_whole_counts_as_up(self):
        self.seed_old()
        r = self.upload(self.new, 'gm-state-next.enc=stored-502*3,gm-state.enc=stored-502*3')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(len(self.calls('release upload')), 1 + 2)          # the seed, then one try each
        self.assertEqual(self.download()[1], self.read(self.new))

    def test_a_whole_copy_is_not_sent_again_when_the_list_cannot_be_read(self):
        """Third review: the spare went up whole, then three reads of the list failed, so the next try sent it again;
        that --clobber deleted it and failed, and tonight's state was gone. Now the list is read again first."""
        self.night(1)
        r, d2 = self.night(2, 'gm-state-next.enc=after-delete*2+1,view=fail*3+1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('the list is read again before any new upload (try 1)', r.stdout)
        self.assertEqual(self.assets(), {'gm-state.enc': d2, 'gm-state-next.enc': d2})
        self.assertEqual(len([c for c in self.calls('release upload') if '/gm-state-next.enc#' in c]), 1 + 1)

    def test_an_upload_never_writes_over_another_writers_whole_copy(self):
        """A copy that turns up whole, made since this upload began, holding another file: never sent over again."""
        self.night(1)
        r, _ = self.night(2, 'gm-state-next.enc=other-502*1')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('gm-state-next.enc is whole but holds another upload', r.stdout)
        self.assertEqual(self.assets()['gm-state-next.enc'], b'OTHER RUN ' * 100)
        self.assertEqual(len([c for c in self.calls('release upload') if '/gm-state-next.enc#' in c]), 1 + 1)
        self.assertEqual(self.calls('release delete-asset'), [])

    def test_a_whole_copy_put_up_while_the_first_went_up_is_never_written_over(self):
        """Fourth review: the second copy used to be sent without a fresh look, so a copy a person put up while the
        first went up (minutes, on 502s) was deleted by --clobber, and the run ended green."""
        self.night(1)
        r, d2 = self.night(2, 'gm-state-next.enc=beside*1')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('::error::gm-state.enc was put up whole by another upload', r.stdout)
        self.assertEqual(self.assets(), {'gm-state-next.enc': d2, 'gm-state.enc': b'A PERSON  ' * 100})
        self.assertEqual(self.calls('release delete-asset'), [])

    def test_one_502_before_delete_then_fine(self):
        """Fourth review: the copy listed after a 502 that touched nothing is the one from before, so it is sent again."""
        self.night(1)
        r, d2 = self.night(2, 'gm-state-next.enc=before-delete*1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.assets(), {'gm-state.enc': d2, 'gm-state-next.enc': d2})

    def test_a_short_copy_is_not_up_and_is_taken_down(self):
        self.seed_old()
        r = self.upload(self.new, 'gm-state.enc=short*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("doesn't list gm-state.enc whole", r.stdout)
        self.assertIn('took down gm-state.enc (not whole)', r.stdout)
        self.assertEqual(set(self.assets()), {'gm-state-next.enc'})
        self.assertEqual(self.download()[1], self.read(self.new))   # the spare, which did go up whole

    def test_a_short_spare_is_taken_down_and_yesterdays_kept(self):
        self.seed_old()
        r = self.upload(self.new, 'gm-state-next.enc=short*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.assets(), {'gm-state.enc': self.read(self.old)})
        self.assertEqual(self.download()[1], self.read(self.old))

    def test_empty_file_uploads_nothing(self):
        self.seed_old()
        r = self.upload(self.bundle('empty.enc', b''))
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.assets(), {'gm-state.enc': self.read(self.old)})

    def test_the_mac_bundle_too(self):
        r = self.upload(self.new, asset='gm-mac.enc')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(set(self.assets()), {'gm-mac.enc', 'gm-mac-next.enc'})


class FailedNights(Fake):
    """Reviews of earlier versions (Dec 10): ways a copy could be lost, or an older or broken one read."""

    def test_two_bad_nights_never_leave_the_release_empty(self):
        for third in ('gm-state.enc=after-delete*3', 'gm-state-next.enc=after-delete*3'):
            with self.subTest(third=third):
                shutil.rmtree(self.gh); os.makedirs(self.gh)
                r1, d1 = self.night(1); self.assertEqual(r1.returncode, 0, r1.stdout)
                r2, d2 = self.night(2, 'gm-state.enc=after-delete*3')
                self.assertEqual(self.assets(), {'gm-state-next.enc': d2})           # the spare is the only copy
                r3, d3 = self.night(3, third)
                self.assertNotEqual(r3.returncode, 0)
                self.assertTrue(self.assets(), 'the release was left with no state')
                want = d2 if third.startswith('gm-state.enc') else d3                # main goes up first now
                self.assertEqual(self.download()[1], want)

    def test_a_failed_night_never_sends_the_next_run_to_an_older_state(self):
        self.night(1)
        r2, d2 = self.night(2, 'gm-state.enc=before-delete*3')                       # main keeps night 1, spare night 2
        r3, d3 = self.night(3, 'gm-state.enc=after-delete*3')                        # night 3 writes over night 1 first
        self.assertEqual(self.assets(), {'gm-state-next.enc': d2})
        self.assertEqual(self.download()[1], d2)

    def test_a_transient_download_failure_never_reads_the_older_copy(self):
        """Second review: the newest copy failing once sent the download to the older one, in the same pass."""
        r1, d1 = self.night(1)
        r2, d2 = self.night(2, 'gm-state.enc=before-delete*3')                       # main night 1, spare night 2
        r, got = self.download('gm-state-next.enc=dlfail*1')
        self.assertEqual((r.returncode, got), (0, d2), r.stdout)
        r, got = self.download('gm-state-next.enc=dlfail*3')
        self.assertEqual((r.returncode, got), (3, None), r.stdout)                   # fails; never night 1
        r, got = self.download('gm-state-next.enc=garbled*1')
        self.assertEqual((r.returncode, got), (0, d2), r.stdout)

    def test_a_broken_copy_is_never_read_even_when_it_stays(self):
        """Second review: a broken copy the cleanup could not take down was trusted, and outlived the whole one."""
        self.night(1)
        r2, d2 = self.night(2, 'gm-state.enc=short*3,del:gm-state.enc=fail*1')     # main broken and kept, spare whole
        self.assertIn('is not whole and could not be taken down', r2.stdout)
        self.assertEqual(len(self.assets()['gm-state.enc']), len(d2) - 1)
        self.assertEqual(self.download()[1], d2)
        r3, d3 = self.night(3, 'gm-state-next.enc=after-delete*3')                  # over the broken copy first
        self.assertEqual(self.whole(), {'gm-state.enc': d3})
        self.assertEqual(self.download()[1], d3)

    def test_a_copy_the_release_had_is_never_deleted(self):
        self.night(1, size=90)
        r, d2 = self.night(2, 'gm-state-next.enc=before-delete*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(len(self.assets()), 2)
        self.assertEqual(self.calls('release delete-asset'), [])

    def test_an_unreadable_release_is_never_touched(self):
        r1, d1 = self.night(1)
        before = len(self.calls('release upload'))
        r, _ = self.night(2, 'view=fail*3')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('could not read the gm-state release, so nothing was uploaded', r.stdout)
        self.assertEqual(len(self.calls('release upload')), before)
        self.assertEqual(self.assets(), {'gm-state.enc': d1, 'gm-state-next.enc': d1})

    def test_the_cleanup_deletes_nothing_it_cannot_see_and_the_broken_copy_is_not_read(self):
        r1, d1 = self.night(1)
        # reads: 1 the list, 2-4 after each upload try, 5-7 the cleanup (3 tries): those fail
        r, _ = self.night(2, 'gm-state-next.enc=short*3,view=fail*3+4')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('could not read the release to check gm-state-next.enc', r.stdout)
        self.assertEqual(self.calls('release delete-asset'), [])
        self.assertEqual(self.download()[1], d1)               # the broken spare is newer, but never read

    def test_no_warning_once_a_night_goes_up_whole_again(self):
        self.night(1)
        self.night(2, 'gm-state.enc=after-delete*3')
        self.assertIn('::warning::', self.download()[0].stdout)
        r3, d3 = self.night(3)
        self.assertEqual(r3.returncode, 0, r3.stdout)
        dr, got = self.download()
        self.assertEqual(got, d3)
        self.assertNotIn('::warning::', dr.stdout)

    def test_forty_nights_of_random_failures(self):
        """Whatever fails, every night, in uploads, deletes, list reads and downloads: the release always holds a
        whole copy; the newest whole night never goes backwards; a download returns exactly that night or fails
        (never an older or broken one); a clean upload leaves both copies on tonight's state."""
        rng = random.Random(20261210)
        up = ['', '', '', 'after-delete*{}', 'before-delete*{}', 'short*{}', 'stored-502*{}', 'short-502*{}']
        down = ['', '', 'dlfail*{}', 'garbled*{}']        # not vanish: here nobody puts a newer copy back (its own test)
        self.night(0)
        newest_before = 0
        _, seen = self.history()
        high = 0
        for n in range(1, 41):
            fail = [f'{name}={m.format(rng.randint(1, 3))}' for name in ('gm-state.enc', 'gm-state-next.enc')
                    for m in [rng.choice(up)] if m]
            fail += [f'del:{name}=fail*{rng.randint(1, 2)}' for name in ('gm-state.enc', 'gm-state-next.enc')
                     if rng.random() < .15]
            if rng.random() < .15: fail.append(f'view=fail*{rng.randint(1, 3)}+{rng.randint(0, 6)}')
            fail = ','.join(fail)
            r, data = self.night(n, fail, size=rng.randint(80, 120))
            moments, seen = self.history(seen)
            for k, held in enumerate(moments):            # after every call of the night, not only at its end
                self.assertTrue(held, f'night {n} ({fail}), call {k + 1}: no whole copy')
                top = max(int(v[6:9]) for v in held.values())
                self.assertGreaterEqual(top, high, f'night {n} ({fail}), call {k + 1}: the newest whole copy went back')
                high = top
            whole = self.whole()
            self.assertTrue(whole, f'night {n} ({fail}): no whole copy left')
            newest = max(int(v[6:9]) for v in whole.values())
            self.assertGreaterEqual(newest, newest_before, f'night {n} ({fail})')
            if r.returncode == 0:
                self.assertEqual(self.assets(), {'gm-state.enc': data, 'gm-state-next.enc': data}, f'night {n} ({fail})')
            dfail = ','.join(f'{name}={m.format(rng.randint(1, 3))}' for name in ('gm-state.enc', 'gm-state-next.enc')
                             for m in [rng.choice(down)] if m)
            dr, got = self.download(dfail)
            if dr.returncode == 0:
                self.assertEqual(int(got[6:9]), newest, f'night {n} ({fail} / {dfail}): read an older night')
                self.assertIn(got, whole.values(), f'night {n} ({fail} / {dfail}): read a broken copy')
            else:
                self.assertIsNone(got)
                self.assertTrue(dfail, f'night {n} ({fail}): a download with nothing failing failed: {dr.stdout}')
            newest_before = newest


class Downloads(Fake):
    def test_neither_is_a_failure(self):
        r, got = self.download()
        self.assertEqual(r.returncode, 1)
        self.assertIsNone(got)
        self.assertIn('has no whole gm-state.enc or gm-state-next.enc', r.stdout)

    def test_an_unreadable_release_is_its_own_failure(self):
        self.seed_old()
        r, got = self.download('view=fail*3')
        self.assertEqual(r.returncode, 2)
        self.assertIsNone(got)

    def test_the_old_release_still_reads(self):
        """A release from before this change (gm-state.enc only, no label) downloads as before, with no warning."""
        self.seed_old()
        r, got = self.download()
        self.assertEqual(got, self.read(self.old))
        self.assertNotIn('::warning::', r.stdout)

    def test_a_copy_with_no_digest_is_checked_by_size(self):
        self.seed_old()
        st = self.fake_state(); st['nodigest'] = ['gm-state.enc']
        json.dump(st, open(os.path.join(self.gh, 'state.json'), 'w'))
        self.assertEqual(self.download()[1], self.read(self.old))
        r, got = self.download('gm-state.enc=garbled*3')
        self.assertEqual((r.returncode, got), (3, None))

    def test_a_labelled_copy_listed_with_no_digest_is_never_trusted(self):
        """Third review: a labelled copy GitHub lists with no digest counted as whole and was read by size alone,
        which a short copy passes (the size listed is the size stored). Now nothing can check it, so it isn't whole:
        never read, never the newest, and the next upload writes over it first."""
        r1, d1 = self.night(1)
        sent = b'NIGHT 002 ' * 100
        open(os.path.join(self.gh, 'assets', 'gm-state-next.enc'), 'wb').write(sent[:-1])          # stored short
        st = self.fake_state()
        st['label']['gm-state-next.enc'] = 'gm-state-next.enc sha256:' + hashlib.sha256(sent).hexdigest()
        st['created']['gm-state-next.enc'] = '2026-12-11T00:00:00Z'; st['nodigest'] = ['gm-state-next.enc']
        json.dump(st, open(os.path.join(self.gh, 'state.json'), 'w'))
        r, got = self.download()
        self.assertEqual((r.returncode, got), (0, d1), r.stdout)
        r3, d3 = self.night(3)
        self.assertEqual(r3.returncode, 0, r3.stdout + r3.stderr)
        self.assertEqual(self.assets(), {'gm-state.enc': d3, 'gm-state-next.enc': d3})
        first = [c for c in self.calls('release upload')][-2]
        self.assertIn('/gm-state-next.enc#', first)                     # the unverifiable copy went first

    def test_a_copy_that_vanishes_mid_download_is_found_again(self):
        """The Mac's sync reading while the cloud replaces the copies."""
        self.upload(self.new)
        r, got = self.download('gm-state.enc=vanish*1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(got, self.read(self.new))

    def test_it_reads_the_list_again(self):
        self.upload(self.new)
        r, got = self.download('gm-state.enc=dlfail*1,gm-state-next.enc=dlfail*1')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(got, self.read(self.new))
        self.assertEqual(len(self.calls('release view')), 4 + 2)   # the upload's (list, 2 checks, 1 between), then 2 lists

    def test_a_copy_still_uploading_is_not_read(self):
        self.seed_old()
        a = os.path.join(self.gh, 'assets'); shutil.copy(self.new, os.path.join(a, 'gm-state-next.enc'))
        st = self.fake_state()
        st['created']['gm-state-next.enc'] = '2026-12-11T00:00:00Z'; st['state']['gm-state-next.enc'] = 'starter'
        json.dump(st, open(os.path.join(self.gh, 'state.json'), 'w'))
        self.assertEqual(self.download()[1], self.read(self.old))

    def test_a_tie_goes_to_the_asset_in_any_locale(self):
        self.sh(f'state_upload "{self.new}" gm-state.enc', FAKE_GH_FROZEN='1')           # both copies at the same second
        other = bytes(reversed(self.read(self.new)))
        open(os.path.join(self.gh, 'assets', 'gm-state-next.enc'), 'wb').write(other)   # same size, other bytes,
        st = self.fake_state(); st['label']['gm-state-next.enc'] = ''                   # and whole (no label)
        json.dump(st, open(os.path.join(self.gh, 'state.json'), 'w'))
        for loc in ('C', 'en_US.UTF-8'):
            r, got = self.download(LC_ALL=loc, LANG=loc)
            self.assertEqual(got, self.read(self.new), loc)

    def test_a_place_it_cannot_go_is_a_failure(self):
        self.upload(self.new)
        blocker = self.bundle('blocker', b'a file, not a folder')
        r = self.sh(f'state_download gm-state.enc "{blocker}"')
        self.assertEqual(r.returncode, 4, r.stdout + r.stderr)


class SecondWriter(Fake):
    """Third review: a cloud run that started before mac_pull.sh --seed put its older state over the seed half an hour
    later, and both runs showed green. A run now uploads with the note its download left, and nothing goes up if the
    newest whole copy is no longer the one it started from."""

    def start(self):
        out = os.path.join(self.d, 'run'); shutil.rmtree(out, ignore_errors=True)
        r = self.sh(f'state_download gm-state.enc "{out}"')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return out

    def finish(self, out, path, fail=''):
        return self.sh(f'state_upload "{path}" gm-state.enc "{out}/gm-state.enc.from"', fail)

    def test_a_run_with_nothing_in_between_goes_up(self):
        self.night(1)
        r = self.finish(self.start(), self.new)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.assets(), {'gm-state.enc': self.read(self.new), 'gm-state-next.enc': self.read(self.new)})

    def test_a_seed_meanwhile_is_never_written_over(self):
        self.night(1)
        out = self.start()
        rs, seed = self.night(2)                          # mac_pull.sh --seed while the run works
        self.assertEqual(rs.returncode, 0, rs.stdout)
        before = len(self.calls('release upload'))
        r = self.finish(out, self.new)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('::error::state_release: the state on the release changed while this run worked', r.stdout)
        self.assertEqual(len(self.calls('release upload')), before)
        self.assertEqual(self.assets(), {'gm-state.enc': seed, 'gm-state-next.enc': seed})

    def test_the_check_before_the_push(self):
        """Fourth review: the cloud run asks before pushing the page, so a refused upload never leaves main ahead."""
        self.night(1)
        out = self.start()
        self.assertEqual(self.sh(f'state_unchanged gm-state.enc "{out}/gm-state.enc.from"').returncode, 0)
        self.night(2)                                     # a --seed meanwhile
        r = self.sh(f'state_unchanged gm-state.enc "{out}/gm-state.enc.from"')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('the state on the release changed while this run worked', r.stdout)
        self.assertEqual(self.sh(f'state_unchanged gm-state.enc "{self.d}/nowhere"').returncode, 1)
        self.assertEqual(self.sh(f'state_unchanged gm-state.enc "{out}/gm-state.enc.from"', 'view=fail*3').returncode, 1)

    def test_after_a_failed_night_the_spare_it_started_from_still_matches(self):
        self.night(1)
        self.night(2, 'gm-state.enc=after-delete*3')     # only the spare holds night 2
        r = self.finish(self.start(), self.new)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_an_old_copy_with_no_digest_is_matched_by_time_name_and_size(self):
        self.seed_old()
        st = self.fake_state(); st['nodigest'] = ['gm-state.enc']
        json.dump(st, open(os.path.join(self.gh, 'state.json'), 'w'))
        out = self.start()
        self.assertEqual(open(os.path.join(out, 'gm-state.enc.from')).read().split()[1:], ['gm-state.enc', str(len(self.read(self.old)))])
        r = self.finish(out, self.new)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_no_note_nothing_goes_up(self):
        self.night(1)
        r = self.finish(os.path.join(self.d, 'nowhere'), self.new)
        self.assertEqual(r.returncode, 1)
        self.assertIn("can't tell which state it started from", r.stdout)
        self.assertEqual(len(self.calls('release upload')), 2)       # night 1's only

    def test_a_release_emptied_meanwhile_gets_the_runs_state(self):
        """Never a release with no state: if every whole copy went meanwhile, the run's state goes up."""
        self.night(1)
        out = self.start()
        for n in list(self.assets()):
            self.sh(f'gh release delete-asset gm-state {n} --yes')
        r = self.finish(out, self.new)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('holds no whole gm-state.enc or gm-state-next.enc now', r.stdout)
        self.assertEqual(self.download()[1], self.read(self.new))


class Planted(Fake):
    def test_the_old_line_reports_success_with_no_state(self):
        """main's last lines (pack && gh release upload --clobber; exit $rc) on the Dec 10 failure: exit 0, no state."""
        self.seed_old()
        r = self.sh(f'cp "{self.new}" "{self.d}/gm-state.enc"; rc=0; '
                    f'true && gh release upload gm-state "{self.d}/gm-state.enc" --clobber; exit $rc',
                    'gm-state.enc=after-delete*1')
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.assets(), {})

    def test_the_first_version_could_empty_the_release(self):
        """This fix's first version (spare always first), on the first review's sequence: night 2's main fails after
        its delete, night 3's spare fails after its delete. It left nothing; the version here leaves night 2."""
        first = r"""
_v1_put() { gh release upload gm-state "$1" --clobber; }
v1_upload() { local d; d=$(mktemp -d); cp "$1" "$d/gm-state-next.enc"; cp "$1" "$d/gm-state.enc"
  _v1_put "$d/gm-state-next.enc" || return 1; _v1_put "$d/gm-state.enc" || return 1; }"""
        n1, n2, n3 = (self.bundle(f'n{i}.enc', f'NIGHT {i:03} '.encode() * 100) for i in (1, 2, 3))
        for script, fail in ((f'v1_upload "{n1}"', ''), (f'v1_upload "{n2}"', 'gm-state.enc=after-delete*1'),
                             (f'v1_upload "{n3}"', 'gm-state-next.enc=after-delete*1')):
            subprocess.run(['bash', '-c', first + '\n' + script], env=self.env(fail), capture_output=True)
        self.assertEqual(self.assets(), {})


class Callers(Fake):
    """Every move of the state goes through the helper, a failed upload fails the run, and --seed never races a run."""

    def src(self, name):
        return open(os.path.join(HERE, name)).read()

    def test_cloud_run(self):
        s = self.src('gm_cloud_run.sh')
        self.assertNotIn('release upload', s)
        self.assertNotIn('release download', s)
        self.assertIn('state_download gm-state.enc "$RUNNER_TEMP"; r=$?', s)
        self.assertLess(s.index('state_unchanged gm-state.enc "$RUNNER_TEMP/gm-state.enc.from"'), s.index('git push -q origin HEAD:main'))
        tail = s.rstrip().splitlines()[-2:]
        self.assertEqual(tail, ['state_upload "$RUNNER_TEMP/gm-state.enc" gm-state.enc "$RUNNER_TEMP/gm-state.enc.from" || exit 1',
                                'exit $rc'])

    def cloud_start(self, fail=''):
        rt = os.path.join(self.d, 'runner'); os.makedirs(rt, exist_ok=True)
        return subprocess.run(['bash', os.path.join(HERE, 'gm_cloud_run.sh')], cwd=HERE, capture_output=True, text=True,
                              env=self.env(fail, GM_DRY_RUN='1', GM_STATE_KEY='not-the-key', RUNNER_TEMP=rt))

    def test_cloud_run_stops_red_with_no_state(self):
        r = self.cloud_start()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('::error::no whole gm-state.enc or gm-state-next.enc (state_download 1)', r.stdout)

    def test_cloud_run_stops_red_when_the_release_cannot_be_read(self):
        self.seed_old()
        r = self.cloud_start('view=fail*3')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('::error::could not read the gm-state release', r.stdout)

    def test_cloud_run_stops_red_when_the_newest_copy_will_not_download(self):
        self.seed_old()
        r = self.cloud_start('gm-state.enc=dlfail*3')
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn('::error::the newest whole gm-state copy would not download', r.stdout)

    def test_seed_waits_for_the_cloud(self):
        """Second review: mac_pull.sh --seed and a cloud run could both write gm-state.enc and lose it."""
        self.assertEqual(self.sh('state_cloud_idle', FAKE_GH_LIVE_RUNS='0').returncode, 0)
        self.assertEqual(self.sh('state_cloud_idle', FAKE_GH_LIVE_RUNS='1').returncode, 1)
        self.assertEqual(self.sh('state_cloud_idle', 'runs=fail*1', FAKE_GH_LIVE_RUNS='0').returncode, 1)
        s = self.src('mac_pull.sh')
        seed = s[s.index('if [ "${1:-}" = "--seed" ]'):]
        self.assertLess(seed.index('state_cloud_idle'), seed.index('state_upload "$T/gm-state.enc" gm-state.enc'))

    def test_mac_pull(self):
        s = self.src('mac_pull.sh')
        self.assertNotIn('release upload', s)
        self.assertNotIn('release download', s)
        self.assertIn('state_upload "$T/gm-mac.enc" gm-mac.enc || rc=1', s)
        self.assertIn('state_upload "$T/gm-state.enc" gm-state.enc || rc=1', s)
        self.assertIn('state_download gm-state.enc "$T0"', s)

    def test_the_checks_read_what_the_page_read(self):
        """B505: the refresh reads the Mac's parsed facts only (GM_FACTS_ONLY). The checks after it did not say so, and read
        tonight's totals page from the web by themselves: with the Mac offline on Dec 24 2026 two of them failed on a right page."""
        s = open(os.path.join(HERE, '..', '..', '..', '.github', 'workflows', 'gm-savant-cloud.yml')).read()
        step = s[s.index('- name: Bug-squash checks on what was built'):]
        step = step[:step.index('\n      - name:', 10)]
        self.assertIn('export GM_FACTS_ONLY=1', self.src('gm_cloud_run.sh'))
        self.assertLess(step.index('export GM_FACTS_ONLY=1'), step.index('python3 '))
        for only, want in (('1', []), ('0', [2027])):                 # and that setting is what keeps a check off the web
            r = subprocess.run([sys.executable, '-c', 'import sys, types\nasked = []\nsys.modules["br_more"] = types.SimpleNamespace(totals=asked.append)\nimport pagefacts\n'
                                'pagefacts.totals_rows(2027)\nprint(asked)'], capture_output=True, text=True, cwd=HERE,
                               env={**os.environ, 'GM_FACTS_ONLY': only})
            self.assertEqual(r.stdout.strip(), str(want), r.stderr)

    def test_shell_syntax(self):
        for n in ('state_release.sh', 'gm_cloud_run.sh', 'mac_pull.sh'):
            r = subprocess.run(['bash', '-n', os.path.join(HERE, n)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f'{n}: {r.stderr}')


if __name__ == '__main__':
    unittest.main(verbosity=1)
