"""The jobs send a warning as a warning (Dec 2026, reply 18): a run that waits on a source is amber in the Control
Room, a run that broke stays red. Runs each job's own check-in code with the control-room.sh call replaced by an echo,
so it tests what the workflow and the Mac job would send. Every case marked "old" fails on the code before the change.

    python3 tools/control-room/warnings_test.py
"""
import datetime as dt
import json
import os
import re
import subprocess
import tempfile
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def step(workflow, name, contains=None):
    with open(os.path.join(ROOT, '.github', 'workflows', workflow)) as f:
        d = yaml.safe_load(f)
    for job in d['jobs'].values():
        for s in job['steps']:
            if s.get('name') == name and (contains is None or contains in s.get('run', '')):
                return s
    raise AssertionError(f'{workflow}: no step {name!r}')


def run_checkin(script, exprs, env=None):
    """Run a check-in step's script with its ${{ }} expressions filled in; -> the state and detail it sends."""
    for k, v in exprs.items():
        script = script.replace('${{ ' + k + ' }}', v)
    assert '${{' not in script, script
    script = script.replace('bash .github/scripts/control-room.sh', 'echo SENT')
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, 'pipeline/basketball/gm/out'))
        open(os.path.join(d, 'pipeline/basketball/gm/out/control_detail.txt'), 'w').write('3 transaction(s) waiting for a second source')
        out = subprocess.run(['bash', '-c', script], cwd=d, capture_output=True, text=True, env={**os.environ, **(env or {})}).stdout
    line = next(l for l in out.splitlines() if l.startswith('SENT'))
    parts = line.split(' ', 3)
    return [parts[2], parts[3] if len(parts) > 3 else '']


class GMRefresh(unittest.TestCase):
    """gm-savant-cloud.yml: gm_update.py exits 2 for a warning (unconfirmed over 48 hours, executive pages behind)."""
    def setUp(self):
        self.script = step('gm-savant-cloud.yml', 'Control Room check-in')['run']

    def checkin(self, status, rc, warned):
        with tempfile.TemporaryDirectory() as t:
            if warned:
                open(os.path.join(t, 'gm-warning.txt'), 'w').write('3 transaction(s) unconfirmed for more than 48 hours')
            return run_checkin(self.script, {'job.status': status, 'steps.refresh.outputs.rc': rc}, env={'RUNNER_TEMP': t})

    def test_exit_2_is_a_warning(self):                       # old: failure
        state, detail = self.checkin('success', '2', warned=True)
        self.assertEqual(state, 'warning')
        self.assertIn('waiting for a second source', detail)

    def test_an_exit_2_gm_update_did_not_write_is_a_failure(self):
        # python3 with a missing script, argparse with a bad flag, a bash syntax error: all exit 2
        state, detail = self.checkin('success', '2', warned=False)
        self.assertEqual(state, 'failure')
        self.assertIn("without gm_update.py's warning", detail)

    def test_a_clean_run_and_a_broken_run_are_unchanged(self):
        self.assertEqual(self.checkin('success', '0', warned=False)[0], 'success')
        self.assertEqual(self.checkin('failure', '1', warned=False)[0], 'failure')
        self.assertEqual(self.checkin('failure', '', warned=False)[0], 'failure')         # the refresh never ran
        self.assertEqual(self.checkin('cancelled', '', warned=False)[0], 'cancelled')

    def test_exit_2_never_hides_a_later_failure(self):
        # the refresh exited 2 (and passed), but a later step failed: red, not amber
        self.assertEqual(self.checkin('failure', '2', warned=True)[0], 'failure')

    def test_gm_update_writes_its_warning_where_the_workflow_looks(self):
        run = step('gm-savant-cloud.yml', 'Refresh')['run']
        self.assertIn('export GM_WARNING_FILE="$RUNNER_TEMP/gm-warning.txt"; rm -f "$GM_WARNING_FILE"', run)
        src = open(os.path.join(ROOT, 'pipeline', 'basketball', 'gm', 'gm_update.py')).read()
        i = src.index("os.environ.get('GM_WARNING_FILE')")
        self.assertLess(i, src.index('sys.exit(2)', i))

    def test_the_refresh_step_passes_on_exit_2(self):
        run = step('gm-savant-cloud.yml', 'Refresh')['run']
        self.assertIn('[ $rc -eq 0 ] || [ $rc -eq 2 ]', run)


class GMFreshness(unittest.TestCase):
    """gm-savant-freshness.yml: what waits on a second source is amber; a stopped refresh is red."""
    def check(self, **beat):
        s = step('gm-savant-freshness.yml', 'Check the refresh has landed')
        py = re.search(r"python3 - <<'PY'\n(.*?)\n\s*PY\s*$", s['run'], re.S).group(1)
        py = '\n'.join(l[10:] if l.startswith(' ' * 10) else l for l in py.splitlines())
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'data'))
            now = dt.datetime.now(dt.timezone.utc)
            b = {'last_ok': (now - dt.timedelta(hours=beat.pop('age_h', 5))).isoformat(), 'games_through': None, 'held': 0,
                 'unconfirmed_over_48h': []}
            b.update(beat)
            json.dump(b, open(os.path.join(d, 'data', 'gm-refresh.json'), 'w'))
            gho = os.path.join(d, 'gho')
            open(gho, 'w').close()
            r = subprocess.run(['python3', '-c', py], cwd=d, capture_output=True, text=True, env={**os.environ, 'GITHUB_OUTPUT': gho})
            outputs = dict(l.split('=', 1) for l in open(gho).read().splitlines() if '=' in l)
        job = 'success' if r.returncode == 0 else 'failure'
        ci = step('gm-savant-freshness.yml', 'Control Room check-in')
        env = {k: v.replace('${{ steps.landed.outputs.warning }}', outputs.get('warning', '')) for k, v in ci.get('env', {}).items()
               if 'secrets.' not in v}
        return r.returncode, run_checkin(ci['run'], {'job.status': job}, env)

    def test_waiting_on_a_second_source_is_amber(self):       # old: exit 1, failure
        rc, (state, detail) = self.check(unconfirmed_over_48h=[{'key': 'x'}] * 3)
        self.assertEqual((rc, state), (0, 'warning'))
        self.assertIn('3 transaction(s) waiting on a second source', detail)

    def test_a_front_office_change_waiting_is_amber(self):    # old: exit 1, failure
        rc, (state, _) = self.check(front_office_over_48h=1)
        self.assertEqual((rc, state), (0, 'warning'))

    def test_a_stopped_refresh_stays_red_even_with_a_wait(self):
        rc, (state, _) = self.check(age_h=40, unconfirmed_over_48h=[{'key': 'x'}])
        self.assertEqual((rc, state), (1, 'failure'))

    def test_all_clear_is_green(self):
        rc, (state, _) = self.check()
        self.assertEqual((rc, state), (0, 'success'))


class CollegeMacPull(unittest.TestCase):
    """pipeline/college/mac_pull.sh: its exit trap decides the light from the run's log."""
    def trap(self, log, rc=0):
        src = open(os.path.join(ROOT, 'pipeline/college/mac_pull.sh')).read()
        body = re.search(r"^trap '(.*)' EXIT$", src, re.M).group(1)
        with tempfile.TemporaryDirectory() as d:
            runlog = os.path.join(d, 'run.log')
            open(runlog, 'w').write(log)
            script = f'checkin() {{ echo "SENT x $1 $2"; }}; RUNLOG={runlog}; (exit {rc}); {body.replace("sleep 0.2; ", "")}'
            out = subprocess.run(['bash', '-c', script], capture_output=True, text=True).stdout
        return out.split(' ', 3)[2:4]

    def test_waiting_on_t_rank_is_amber(self):                # old: failure
        state, detail = self.trap('=== ages\nages push failed: waiting on T-Rank birthdates (none listed for 2026-27 yet); 5,100 of 5,100 players without an age; cbb-bundles keeps its last ages\narchive pull ok\n')
        self.assertEqual(state, 'warning')
        self.assertIn('waiting on T-Rank birthdates', detail)

    def test_a_real_failure_beside_a_wait_stays_red(self):
        state, detail = self.trap('ages push failed: waiting on T-Rank birthdates\narchive pull failed\n')
        self.assertEqual((state, detail), ('failure', 'archive pull failed\n'))

    def test_a_refusal_that_is_not_a_wait_stays_red(self):
        state, _ = self.trap('ages push failed: 1,200 ages of 5,100 players, under half; cbb-bundles keeps its last ages\n')
        self.assertEqual(state, 'failure')

    def test_a_clean_run_and_a_crash(self):
        self.assertEqual(self.trap('cloud is fine\n')[0], 'success')
        self.assertEqual(self.trap('ok\n', rc=1)[0], 'failure')


class DataRoomHealth(unittest.TestCase):
    """dataroom-health.yml (B256): one light for its two jobs."""
    def sent(self, *results):
        s = step('dataroom-health.yml', 'Control Room check-in')
        self.assertIn('needs.*.result', s['env']['RESULTS'])
        return run_checkin(s['run'], {}, env={'RESULTS': ' '.join(results)})[0]

    def test_red_when_either_job_failed(self):
        self.assertEqual(self.sent('failure', 'success'), 'failure')
        self.assertEqual(self.sent('success', 'failure'), 'failure')
        self.assertEqual(self.sent('cancelled', 'failure'), 'failure')

    def test_green_only_when_both_passed(self):
        self.assertEqual(self.sent('success', 'success'), 'success')
        for other in ('cancelled', 'skipped'):
            self.assertEqual(self.sent('success', other), 'cancelled')
            self.assertEqual(self.sent(other, 'success'), 'cancelled')


class CheckInScript(unittest.TestCase):
    def test_the_usage_names_warning(self):                   # old: start|success|failure|cancelled
        self.assertIn('<start|success|warning|waiting|failure|cancelled>', open(os.path.join(ROOT, '.github/scripts/control-room.sh')).read())

    def test_the_feed_accepts_every_state_the_script_names(self):
        feed = open(os.path.join(ROOT, 'api/_status.js')).read()
        states = re.search(r"const STATES = new Set\(\[([^\]]*)\]\)", feed).group(1)
        for st in ('start', 'success', 'warning', 'waiting', 'failure', 'cancelled'):
            self.assertIn(f"'{st}'", states)


if __name__ == '__main__':
    unittest.main(verbosity=1)
