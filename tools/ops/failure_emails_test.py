"""The causes of the Dec 24 to 27 2026 failure emails, each held here so it can't come back.

    python3 -W ignore tools/ops/failure_emails_test.py        (npm run check:ops, and the Bug checks workflow)

Runs the workflows' own scripts, cut out of the .yml files, in throwaway folders. No network. Needs git and pyyaml.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import types
import unittest

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
WF = os.path.join(ROOT, '.github', 'workflows')
GM = os.path.join(ROOT, 'pipeline', 'basketball', 'gm')


def workflow(name):
    with open(os.path.join(WF, name), encoding='utf-8') as f:
        return yaml.safe_load(f)


def step(name, job, title):
    return next(s for s in workflow(name)['jobs'][job]['steps'] if s.get('name') == title)


def bash(script, cwd, **env):
    # as GitHub runs a step: bash -e
    return subprocess.run(['bash', '-e', '-c', script], cwd=cwd, env=dict(os.environ, **env), capture_output=True, text=True, timeout=60)


def write(root, path, text):
    p = os.path.join(root, path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w') as f:
        f.write(text)


class NbaRefreshLight(unittest.TestCase):
    """20 red runs for one stale NBA.com table: a warning is amber and green, an alarm is still red."""
    def run_steps(self, warnings='', alarms='', status='success'):
        with tempfile.TemporaryDirectory() as t:
            write(t, '.github/scripts/control-room.sh', 'printf "%s|" "$@" > "$RUNNER_TEMP/said"\n')
            if warnings:
                write(t, 'savant-warnings.txt', warnings)
            if alarms:
                write(t, 'savant-alarms.txt', alarms)
            f = 'basketball-savant-cloud.yml'
            rc = bash(step(f, 'refresh', 'Alarms')['run'], t, RUNNER_TEMP=t).returncode
            status = 'failure' if rc else status
            r = bash(step(f, 'refresh', 'Control Room check-in')['run'].replace('${{ job.status }}', status), t, RUNNER_TEMP=t)
            self.assertEqual(r.returncode, 0, r.stderr)
            with open(os.path.join(t, 'said')) as g:
                return rc, g.read().split('|')[1:3]

    def test_nothing_to_say(self):
        self.assertEqual(self.run_steps(), (0, ['success', '']))

    def test_a_warning_is_amber_and_the_run_green(self):
        self.assertEqual(self.run_steps(warnings='stale table\nstale table\n'), (0, ['warning', 'stale table']))

    def test_an_alarm_is_red_whatever_else(self):
        self.assertEqual(self.run_steps(warnings='stale table\n', alarms='no NBA id\n'), (1, ['failure', '']))

    def test_a_failed_refresh_is_red_with_a_warning(self):
        self.assertEqual(self.run_steps(warnings='stale table\n', status='failure'), (0, ['failure', '']))

    def test_the_refresh_names_both_files(self):
        with open(os.path.join(ROOT, 'pipeline', 'basketball', 'cloud_run.sh')) as f:
            s = f.read()
        for name in ('ALARMS', 'WARNINGS'):
            self.assertIn(f'export SAVANT_{name}="$RUNNER_TEMP/savant-{name.lower()}.txt"', s)


class GmChecksReadWhatTheBuildRead(unittest.TestCase):
    """The checks step asked Basketball-Reference for the season in progress while the build used the saved facts."""
    PAGE = ('<table id="totals_stats"><tr><td data-append-csv="dybanaj01" data-stat="name_display">AJ Dybantsa</td>'
            '<td data-stat="team_name_abbr">WAS</td><td data-stat="mp">900</td></tr></table>').encode()

    def test_every_step_of_the_job_reads_facts_only(self):
        self.assertEqual(workflow('gm-savant-cloud.yml')['jobs']['refresh']['env']['GM_FACTS_ONLY'], '1')

    def rows(self, page, only):
        """pagefacts.totals_rows(2027) with one player saved at 850 minutes and Basketball-Reference answering `page`."""
        asked = []
        old = {k: sys.modules.get(k) for k in ('br_more', 'pagefacts')}
        with tempfile.TemporaryDirectory() as t:
            env = {k: os.environ.get(k) for k in ('GM_FACTS', 'GM_FACTS_ONLY')}
            os.environ['GM_FACTS'], os.environ['GM_FACTS_ONLY'] = t, only
            sys.path.insert(0, GM)
            try:
                sys.modules.pop('pagefacts', None)
                sys.modules['br_more'] = types.SimpleNamespace(totals=lambda y: asked.append(y) or page)
                import pagefacts
                pagefacts.save('totals_2027', [['dybanaj01', 'WAS', 850, 'AJ Dybantsa']])
                return pagefacts.totals_rows(2027), asked
            finally:
                sys.path.remove(GM)
                for k, v in env.items():
                    os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
                for k, v in old.items():
                    sys.modules.pop(k, None) if v is None else sys.modules.__setitem__(k, v)

    def test_facts_only_never_asks(self):
        self.assertEqual(self.rows(self.PAGE, '1'), ([['dybanaj01', 'WAS', 850, 'AJ Dybantsa']], []))

    def test_without_it_the_minutes_are_the_pages(self):         # the bug: other minutes than the build's
        self.assertEqual(self.rows(self.PAGE, '')[0], [['dybanaj01', 'WAS', 900, 'AJ Dybantsa']])

    def test_a_page_with_no_table_is_not_an_empty_season(self):
        self.assertEqual(self.rows(b'<html>Just a moment...</html>', '')[0], [['dybanaj01', 'WAS', 850, 'AJ Dybantsa']])


class GmFreshness(unittest.TestCase):
    """Red on Dec 25: nobody plays on Dec 24, so one night behind looked like two."""
    def red(self, gm, through, prev=None):
        script = step('gm-savant-freshness.yml', 'check', 'Check the refresh has landed')['run']
        import datetime as dt
        beat = {'through': through, **({'prev_through': prev} if prev else {})}
        with tempfile.TemporaryDirectory() as t:
            write(t, 'data/gm-refresh.json', json.dumps({'last_ok': dt.datetime.now(dt.timezone.utc).isoformat(), 'games_through': gm, 'held': 0, 'unconfirmed_over_48h': []}))
            write(t, 'data/savant-refresh.json', json.dumps(beat))
            r = bash(script, t, GITHUB_OUTPUT=os.path.join(t, 'o'))
            self.assertNotIn('Traceback', r.stderr)
            return r.returncode == 1

    def test_the_real_day(self):
        self.assertFalse(self.red('2026-12-23', '2026-12-25', '2026-12-23'))

    def test_a_day_with_games_missed_is_red(self):
        self.assertTrue(self.red('2026-12-22', '2026-12-25', '2026-12-23'))
        self.assertTrue(self.red('2026-12-25', '2026-12-27', '2026-12-26'))

    def test_without_the_field_it_is_the_calendar(self):
        self.assertTrue(self.red('2026-12-23', '2026-12-25'))
        self.assertFalse(self.red('2026-12-24', '2026-12-25'))

    def test_prev_through(self):
        with open(os.path.join(ROOT, 'pipeline', 'basketball', 'cloud_publish.py')) as f:
            src = f.read()
        ns = {}
        exec(re.search(r'def prev_through\(.*?\n\n\n', src, re.S).group(0), ns)
        days = ['2026-12-25', '2026-12-23', '2026-12-22', '2026-12-25']
        self.assertEqual(ns['prev_through'](days, '2026-12-25'), '2026-12-23')
        self.assertIsNone(ns['prev_through'](days[:1], '2026-12-25'))
        self.assertIsNone(ns['prev_through'](days, None))


class CommitSteps(unittest.TestCase):
    """The injuries job committed one file, left the other changed, and git refused to rebase."""
    def test_no_workflow_rebases_over_unstaged_changes(self):
        bad = []
        for f in sorted(os.listdir(WF)):
            with open(os.path.join(WF, f), encoding='utf-8') as g:
                bad += [f'{f}:{i}' for i, l in enumerate(g, 1) if re.search(r'^\s*[^#]*git pull\b.*--rebase', l.split('#')[0]) and '--autostash' not in l]
        self.assertEqual(bad, [], 'git pull --rebase without --autostash')

    def injuries(self, new_players):
        git = lambda d, *a: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', *a], cwd=d, check=True, capture_output=True, text=True).stdout
        F, S = 'public/football-injuries/current.json', 'data/football-sleeper-injuries.json'
        with tempfile.TemporaryDirectory() as t:
            up, a, b = (os.path.join(t, x) for x in ('up', 'a', 'b'))
            git(t, 'init', '-q', '--bare', '-b', 'main', up)
            git(t, 'clone', '-q', up, a)
            write(a, F, json.dumps({'generated_at': 1, 'players': [1]}))
            write(a, S, '{"day": 1}')
            git(a, 'add', '.'); git(a, 'commit', '-qm', 'one'); git(a, 'push', '-q', 'origin', 'HEAD:main')
            git(t, 'clone', '-q', up, b)
            write(a, 'other', 'x')                                     # main moves on meanwhile
            git(a, 'add', '.'); git(a, 'commit', '-qm', 'two'); git(a, 'push', '-q', 'origin', 'HEAD:main')
            write(b, F, json.dumps({'generated_at': 2, 'players': new_players}))
            write(b, S, '{"day": 2}')
            r = bash(step('football-injuries.yml', 'injuries', 'Commit if a status changed')['run'], b, STARTED_BY='')
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads(git(up, 'show', f'main:{S}'))['day'], json.loads(git(up, 'show', f'main:{F}'))['players'], git(up, 'show', 'main:other')

    def test_only_the_sleeper_file_changed(self):
        self.assertEqual(self.injuries([1]), (2, [1], 'x'))

    def test_a_status_changed(self):
        self.assertEqual(self.injuries([1, 2]), (2, [1, 2], 'x'))


class SalaryAge(unittest.TestCase):
    """B642, Dec 29 2026: one late salary refresh sent three failure emails a day. Its age is the NBA salary check's; the
    freshness checks say whether the connector's copy holds what the site shows."""
    TABLES = ('nba.salaries', 'nba.team_payroll', 'nba.cap_thresholds')

    def fresh(self, copy, as_of='2026-12-26', games='2026-12-29', meta=True):
        with tempfile.TemporaryDirectory() as t:
            write(t, 'savant-current.json', json.dumps({'seasons': ['2026-27'], 'through': games}))
            tables = {k: {'seasons': {'2026-27': {'through': copy}}} for k in self.TABLES}
            tables['nba.shots'] = {'seasons': {'2026-27': {'through': copy}}}
            write(t, 'dataroom/parquet.json', json.dumps({'tables': tables}))
            if meta:
                write(t, 'contracts/meta.json', json.dumps({'as_of': as_of}))
            out = os.path.join(t, 'out.json')
            subprocess.run(['node', os.path.join(ROOT, 'tools', 'savant-mcp', 'freshness.mjs'), '--local', t, '--hosted', t, '--only', 'nba',
                            '--today', '2026-12-30', '--out', out], capture_output=True, text=True, timeout=60)
            with open(out) as f:
                got = {r['name'].split()[1]: r['ok'] for r in json.load(f)['results'] if '(Parquet)' in r['name']}
            self.assertEqual(set(got), {*self.TABLES, 'nba.shots'})
            return {got[k] for k in self.TABLES}, got['nba.shots']

    def test_a_late_salary_refresh_is_not_a_stale_copy(self):
        self.assertEqual(self.fresh('2026-12-26'), ({True}, False))          # a table of games is still judged by the games

    def test_a_copy_behind_the_site_is_red(self):
        self.assertEqual(self.fresh('2026-12-24')[0], {False})
        self.assertEqual(self.fresh('2026-12-26', as_of='2026-12-29')[0], {False})

    def test_salaries_read_today_wait_for_the_next_refresh(self):
        self.assertEqual(self.fresh('2026-12-26', as_of='2026-12-30')[0], {True})

    def test_no_date_is_red(self):
        self.assertEqual(self.fresh(None)[0], {False})
        self.assertEqual(self.fresh('2026-12-26', as_of=None)[0], {False})
        self.assertEqual(self.fresh('2026-12-26', meta=False)[0], {False})

    def test_the_salary_check_still_goes_red_when_the_refresh_is_late(self):
        self.assertEqual(step('contracts-outside-check.yml', next(iter(workflow('contracts-outside-check.yml')['jobs'])), 'The salaries are fresh')['run'],
                         'python3 pipeline/basketball/contracts/outside_check.py --age')


if __name__ == '__main__':
    unittest.main()
