"""The Deploy batch watcher starts the jobs GitHub's schedule skipped (B257): .github/scripts/job_starter.py, how
deploy_batch.py uses it, and that it adds no builds. Nothing here reaches GitHub: every `gh` call is replaced.

    python3 tools/ops/job_starter_test.py
"""
import contextlib
import datetime as dt
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '.github', 'scripts'))
import deploy_batch as D  # noqa: E402
import job_starter as J  # noqa: E402

JOB = J.JOBS[J.INJURIES]


def read(*p):
    return open(os.path.join(ROOT, *p)).read()


def et(day, clock):
    """A December 2026 time in ET, as a timestamp. Dec 13 and 20 are Sundays."""
    h, m = map(int, clock.split(':'))
    return dt.datetime(2026, 12, day, h, m, tzinfo=J.ET).timestamp()


def run(t, conclusion='success', status='completed', event='schedule'):
    return {'created': t, 'status': status, 'conclusion': conclusion, 'event': event}


def quiet(f, *a, **k):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        r = f(*a, **k)
    return r, out.getvalue()


class Due(unittest.TestCase):
    def go(self, runs, now):
        return J.due(JOB, runs, now)[0]

    def test_overdue_the_sunday_nobody_saw(self):
        # GitHub's last run before that Sunday's games started at 11:29pm ET on Saturday; the next came at 10:47pm.
        self.assertTrue(self.go([run(et(12, '23:29'))], et(13, '11:00')))
        self.assertTrue(self.go([run(et(12, '23:29'))], et(13, '13:05')))

    def test_not_overdue(self):
        self.assertFalse(self.go([run(et(13, '12:50'))], et(13, '13:30')), 'ran 40 minutes ago')
        self.assertFalse(self.go([run(et(15, '12:20'))], et(15, '14:15')), 'under 2 hours on a Tuesday')
        self.assertFalse(self.go([], et(13, '13:00')), 'no runs listed is no answer, not an overdue job')

    def test_hourly_on_sunday_every_two_hours_otherwise(self):
        self.assertTrue(self.go([run(et(13, '12:50'))], et(13, '13:58')))
        self.assertFalse(self.go([run(et(16, '12:50'))], et(16, '13:58')))
        self.assertTrue(self.go([run(et(16, '12:50'))], et(16, '14:55')))

    def test_nothing_starts_in_the_hours_the_schedule_leaves_empty(self):
        for clock in ('01:30', '03:00', '05:00', '07:15'):
            self.assertFalse(self.go([run(et(14, '23:20'))], et(15, clock)), clock)
        self.assertTrue(self.go([run(et(14, '23:20'))], et(15, '07:30')), 'the 7:17am run is ten minutes late')

    def test_github_gets_the_first_chance(self):
        self.assertFalse(self.go([run(et(15, '07:20'))], et(15, '09:25')), '8 minutes after the 9:17 slot')
        self.assertTrue(self.go([run(et(15, '07:20'))], et(15, '09:28')))

    def test_one_already_queued_or_running(self):
        for status in ('queued', 'in_progress', 'waiting', 'pending', 'requested'):
            self.assertFalse(self.go([run(et(13, '12:59'), '', status), run(et(12, '23:29'))], et(13, '13:05')), status)
        self.assertFalse(self.go([run(et(13, '10:00')), run(et(13, '09:00'), '', 'queued')], et(13, '13:05')),
                         'an older one still in the queue counts too')

    def test_repeated_failure_backs_off_and_recovers(self):
        bad = [run(et(13, c), 'failure') for c in ('12:50', '11:45', '10:40')] + [run(et(12, '23:29'))]
        self.assertTrue(self.go(bad[1:], et(13, '12:50')), 'two failures: still on schedule')
        self.assertFalse(self.go(bad, et(13, '14:00')))
        self.assertFalse(self.go(bad, et(13, '18:45')))
        self.assertTrue(self.go(bad, et(13, '18:55')), 'six hours on, one more try')
        self.assertTrue(self.go([run(et(13, '14:00'))] + bad, et(13, '15:05')), 'a good run clears it')

    def test_a_job_that_always_fails_cannot_loop(self):
        runs, now, starts = [run(et(12, '23:29'))], et(13, '00:00'), 0
        while now < et(14, '00:00'):
            if self.go(runs, now):
                starts += 1
                runs.insert(0, run(now, 'failure', event='workflow_dispatch'))
            now += 300
        self.assertEqual(starts, 5, 'a whole Sunday of failures')

    def test_the_daily_cap(self):
        runs = [run(et(13, '12:00') - 60 * i, event='workflow_dispatch') for i in range(JOB['a_day'])]
        self.assertFalse(self.go(runs, et(13, '14:00')))
        self.assertTrue(self.go(runs[:-1], et(13, '14:00')))

    def test_a_full_sunday_fits_under_the_cap(self):
        runs, now, starts = [run(et(12, '23:29'))], et(13, '00:00'), []
        while now < et(14, '00:00'):
            if self.go(runs, now):
                starts.append(now)
                runs.insert(0, run(now, event='workflow_dispatch'))
            now += 300
        self.assertGreaterEqual(len(starts), 13)
        self.assertLess(len(starts), JOB['a_day'])
        self.assertGreaterEqual(min(b - a for a, b in zip(starts, starts[1:])), 3600)


class Slots(unittest.TestCase):
    def test_last_slot(self):
        at = lambda *a: dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()
        self.assertEqual(J.last_slot(JOB['crons'], at(2026, 12, 13, 15, 50)), at(2026, 12, 13, 15, 47))   # Sunday's own
        self.assertEqual(J.last_slot(JOB['crons'], at(2026, 12, 14, 4, 50)), at(2026, 12, 14, 4, 47))     # Sunday night ET
        self.assertEqual(J.last_slot(JOB['crons'], at(2026, 12, 15, 11, 0)), at(2026, 12, 15, 4, 17))     # overnight
        self.assertEqual(J.last_slot(['17 12 * * 4'], at(2026, 12, 16, 0, 0)), at(2026, 12, 10, 12, 17))  # weekly
        self.assertEqual(J.last_slot(['7,37 * * * *'], at(2026, 12, 16, 1, 5)), at(2026, 12, 16, 0, 37))
        self.assertEqual(J.last_slot(['5 0 * * 7'], at(2026, 12, 14, 0, 0)), at(2026, 12, 13, 0, 5))      # 7 is Sunday
        self.assertIsNone(J.last_slot(['0 0 1 1 *'], at(2026, 12, 14, 0, 0)))


class Look(unittest.TestCase):
    def setUp(self):
        J._asked.clear()
        self.calls = []

    def look(self, runs, now, fail_start=False, **k):
        def gh(*args):
            self.calls.append(args)
            if args[0] == 'workflow' and fail_start:
                raise RuntimeError('HTTP 403')
            return ''
        with mock.patch.object(J, 'gh', gh), mock.patch.object(J, 'recent_runs', lambda wf: runs):
            return quiet(J.look, now=now, **k)

    def test_it_starts_the_job_on_main_and_says_who_asked(self):
        started, out = self.look([run(et(12, '23:29'))], et(13, '13:00'))
        self.assertEqual(started, [J.INJURIES])
        self.assertEqual(self.calls, [('workflow', 'run', 'football-injuries.yml', '--repo', J.REPO, '--ref', 'main', '-f', 'started_by=watcher')])
        self.assertIn('13.5 h ago', out)

    def test_it_asks_once_even_if_the_new_run_is_not_listed_yet(self):
        old = [run(et(12, '23:29'))]
        self.look(old, et(13, '13:00'))
        self.look(old, et(13, '13:05'))
        self.look(old, et(13, '13:10'))
        self.assertEqual(len(self.calls), 1)

    def test_a_refused_start_is_a_warning_and_is_not_hammered(self):
        started, out = self.look([run(et(12, '23:29'))], et(13, '13:00'), fail_start=True)
        self.assertEqual(started, [])
        self.assertIn('::warning::', out)
        self.look([run(et(12, '23:29'))], et(13, '13:05'), fail_start=True)
        self.assertEqual(len(self.calls), 1)

    def test_a_dry_look_starts_nothing(self):
        self.assertIn('would start', self.look([run(et(12, '23:29'))], et(13, '13:00'), dry=True)[1])
        self.assertEqual(self.calls, [])

    def test_no_answer_from_github_starts_nothing_and_the_next_job_still_gets_its_look(self):
        def runs(wf):
            if wf == 'a.yml':
                raise subprocess.TimeoutExpired('gh', 30)
            return [run(et(12, '23:29'))]
        with mock.patch.object(J, 'recent_runs', runs), mock.patch.object(J, 'gh', lambda *a: ''):
            started, out = quiet(J.look, now=et(13, '13:00'), jobs={'a.yml': JOB, 'b.yml': JOB})
        self.assertEqual(started, ['b.yml'])
        self.assertIn("couldn't check or start a.yml", out)

    def test_reading_githubs_answer(self):
        rows = '[{"createdAt":"2026-12-13T04:29:23Z","status":"completed","conclusion":"success","event":"schedule"},' \
               '{"createdAt":"2026-12-13T16:00:00Z","status":"in_progress","conclusion":"","event":"workflow_dispatch"}]'
        with mock.patch.object(J, 'gh', lambda *a: rows):
            runs = J.recent_runs(J.INJURIES)
            self.assertEqual([r['status'] for r in runs], ['in_progress', 'completed'], 'newest first')
            self.assertEqual(J.last_github_run(J.INJURIES), dt.datetime(2026, 12, 13, 4, 29, 23, tzinfo=dt.timezone.utc).timestamp())


class Deploys(unittest.TestCase):
    """The extra runs add no builds: their news waits for a deploy that was coming anyway."""
    ours = {'t': et(13, '12:05'), 'subject': 'Football Savant: injury status (301 players flagged) [watcher]'}
    theirs = {'t': et(13, '12:05'), 'subject': 'Football Savant: injury status (301 players flagged)'}
    last = {'t': et(13, '10:00')}

    def test_a_watcher_started_run_opens_no_game_window_deploy(self):
        self.assertFalse(D.decide([self.ours], self.last, et(13, '12:10'))[0])
        self.assertTrue(D.decide([self.theirs], self.last, et(13, '12:10'))[0], 'GitHub\'s own run still does')
        self.assertTrue(D.decide([self.ours, self.theirs], self.last, et(13, '12:10'))[0])

    def test_it_ships_with_the_next_batch(self):
        self.assertTrue(D.decide([self.ours], self.last, et(13, '14:00'))[0])

    def test_githubs_run_after_ours_opens_the_lane_as_before(self):
        # It would have found the news itself; ours got there first and left it nothing to commit.
        self.assertTrue(D.decide([self.ours], self.last, et(13, '12:45'), github_ran=et(13, '12:40'))[0])
        self.assertFalse(D.decide([self.ours], self.last, et(13, '12:45'), github_ran=et(13, '11:40'))[0])

    def test_the_mark_is_the_one_the_workflow_writes(self):
        self.assertIn(D.WATCHER, read('.github', 'workflows', 'football-injuries.yml'))
        self.assertEqual(D.kind(self.ours['subject']), 'injuries')

    def test_trouble_in_the_starter_never_reaches_the_deploys(self):
        order = []
        def boom(**k):
            order.append('look')
            raise RuntimeError('no')
        with mock.patch.object(J, 'look', boom), mock.patch.object(D, 'one_pass', lambda *a: order.append('deploy') or 'waiting'), \
                mock.patch.dict(os.environ, {'WATCH_MINUTES': '0'}):
            os.environ.pop('GITHUB_OUTPUT', None)
            rc, out = quiet(D.main)
        self.assertEqual((rc, order), (0, ['deploy', 'look']))
        self.assertIn('::warning::', out)

    def test_github_is_asked_about_its_last_run_only_when_it_matters(self):
        with mock.patch.object(J, 'last_github_run', side_effect=RuntimeError('no')) as ask:
            with mock.patch.object(D, 'nfl_window', lambda now: True):
                self.assertIsNone(quiet(D.github_ran, [self.theirs])[0])
                self.assertIsNone(quiet(D.github_ran, [{'t': 0, 'subject': 'news: x'}])[0])
                self.assertEqual(ask.call_count, 0)
                self.assertIsNone(quiet(D.github_ran, [self.ours])[0], 'no answer: it waits for the batch')
                self.assertEqual(ask.call_count, 1)
            with mock.patch.object(D, 'nfl_window', lambda now: False):
                D.github_ran([self.ours])
            self.assertEqual(ask.call_count, 1)


class Workflows(unittest.TestCase):
    injuries = read('.github', 'workflows', 'football-injuries.yml')
    batch = read('.github', 'workflows', 'deploy-batch.yml')

    def test_the_schedule_here_is_the_workflows_own(self):
        for wf, job in J.JOBS.items():
            src = read('.github', 'workflows', wf)
            self.assertEqual(job['crons'], re.findall(r"^\s+- cron: '([^']+)'", src, re.M), wf)
            self.assertIn('workflow_dispatch:', src)
            for k in job['inputs']:
                self.assertRegex(src, rf'(?m)^      {k}:$', f'{wf} takes no input {k}: GitHub would refuse the start')

    def test_the_watcher_may_start_runs(self):
        self.assertRegex(self.batch, r'(?m)^  actions: write')
        step = self.batch[self.batch.index('- name: Watch and ship'):self.batch.index('- name: Start the next watcher')]
        self.assertIn('GH_TOKEN: ${{ github.token }}', step)

    def test_two_injury_runs_never_overlap(self):
        self.assertRegex(self.injuries, r'concurrency:\n  group: football-injuries\n  cancel-in-progress: false')

    def test_site_watch_is_off_and_one_line_away(self):
        self.assertEqual(list(J.JOBS), [J.INJURIES])
        line = re.search(r'^    # ("site-watch\.yml": \{.*\},)$', read('.github', 'scripts', 'job_starter.py'), re.M).group(1)
        job = eval('{' + line + '}')['site-watch.yml']   # our own source, one literal
        self.assertEqual(job['crons'], re.findall(r"^\s+- cron: '([^']+)'", read('.github', 'workflows', 'site-watch.yml'), re.M))
        self.assertTrue(J.due(job, [run(et(15, '12:00'))], et(15, '13:00'))[0])
        self.assertFalse(J.due(job, [run(et(15, '12:40'))], et(15, '13:00'))[0])

    def commit(self, started_by):
        """Run the workflow's real commit step in a throwaway repo; -> the message it pushed."""
        body = self.injuries[self.injuries.index('- name: Commit if a status changed'):self.injuries.index('# Tells the WCE Control Room')]
        script = '\n'.join(line[10:] for line in body.split('run: |\n', 1)[1].splitlines())
        with tempfile.TemporaryDirectory() as d:
            sh = lambda c, cwd: subprocess.run(['bash', '-ec', c], cwd=cwd, check=True, capture_output=True, text=True,
                                               env={**os.environ, 'STARTED_BY': started_by}).stdout
            sh('git init -q --bare -b main up.git && git clone -q up.git w 2>/dev/null', d)
            w = os.path.join(d, 'w')
            sh('git config user.name t; git config user.email t@example.com; git checkout -q -B main; mkdir -p public/football-injuries data; '
               'echo \'{"generated_at":1,"players":{}}\' > public/football-injuries/current.json; echo {} > data/football-sleeper-injuries.json; '
               'git add .; git commit -qm start; git push -q origin main; '
               'echo \'{"generated_at":2,"players":{"a":1}}\' > public/football-injuries/current.json', w)
            sh(script, w)
            return sh('git log -1 --format=%s main', os.path.join(d, 'up.git')).strip()

    def test_the_commit_says_when_the_watcher_started_the_run(self):
        self.assertEqual(self.commit('watcher'), 'Football Savant: injury status (1 players flagged) [watcher]')
        self.assertEqual(self.commit(''), 'Football Savant: injury status (1 players flagged)')


if __name__ == '__main__':
    unittest.main(verbosity=1)
