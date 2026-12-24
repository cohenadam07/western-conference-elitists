"""publish_tracking.sh with no internet: it waits and goes on, instead of quitting (Dec 23 2026: the Mac was
offline at 4:30 and 10:30am, both runs quit at once, and the day's tracking tables came in the afternoon).

Runs the real script in a throwaway home folder with stand-ins for git, curl and sleep. The stand-in git stops
the script right after the fetch (its checkout fails), so nothing is exported or pushed.

    python3 -W ignore pipeline/basketball/tests_tracking_offline.py
"""
import os
import subprocess
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'publish_tracking.sh')

GIT = '''#!/bin/bash
case "$*" in
  *fetch*) echo x >> "$T/fetches"
           [ "$(wc -l < "$T/fetches")" -gt "$FAILS" ] || { echo "fatal: $WHY" >&2; exit 128; };;
  *checkout*) [ -d "$HOME/Basketball-Savant/logs/.publish.lock" ] && echo held >> "$T/lock"; exit 1;;
esac
'''


class Offline(unittest.TestCase):
    def run_script(self, fails, online, wait='63000', lock=False):
        with tempfile.TemporaryDirectory() as t:
            bin_ = os.path.join(t, 'bin')
            logs = os.path.join(t, 'Basketball-Savant', 'logs')
            os.makedirs(bin_)
            os.makedirs(logs)
            os.makedirs(os.path.join(t, 'western-conference-elitists', '.worktrees', 'savant-bot'))
            if lock:
                os.mkdir(os.path.join(logs, '.publish.lock'))
            for name, body in (('git', GIT), ('curl', f'#!/bin/bash\nexit {0 if online else 6}\n'),
                               ('sleep', '#!/bin/bash\necho "$1" >> "$T/sleeps"\n')):
                with open(os.path.join(bin_, name), 'w') as f:
                    f.write(body)
                os.chmod(os.path.join(bin_, name), 0o755)
            env = dict(os.environ, HOME=t, T=t, PATH=bin_ + os.pathsep + os.environ['PATH'], FAILS=str(fails),
                       WHY='Could not resolve host: github.com' if not online else 'Authentication failed', TRACKING_WAIT_S=wait)
            rc = subprocess.run(['bash', SCRIPT], env=env, timeout=30).returncode

            def lines(name):
                p = os.path.join(t, name)
                return open(p).read().split('\n')[:-1] if os.path.exists(p) else []
            return rc, open(os.path.join(logs, 'tracking.log')).read(), len(lines('fetches')), lines('sleeps'), lines('lock')

    def test_online_goes_straight_on(self):
        _, log, fetches, sleeps, held = self.run_script(0, True)
        self.assertEqual((fetches, sleeps, held), (1, [], ['held']))
        self.assertNotIn('offline', log)

    def test_offline_waits_then_goes_on(self):
        _, log, fetches, sleeps, held = self.run_script(90, False)   # an hour and a half offline
        self.assertEqual((fetches, sleeps, held), (91, ['60'] * 90, ['held']))
        self.assertEqual(log.count('offline; waiting'), 1)           # said once, not once a minute
        self.assertIn('online again', log)
        self.assertNotIn('fetch failed', log)

    def test_never_online_gives_up_and_says_so(self):
        rc, log, _, _, held = self.run_script(10**6, False, wait='0')
        self.assertEqual((rc, held), (1, []))
        self.assertIn('still offline', log)
        self.assertIn('Could not resolve host', log)

    def test_another_failure_is_not_waited_out(self):
        rc, log, fetches, _, held = self.run_script(10**6, True)
        self.assertEqual((rc, fetches, held), (1, 5, []))
        self.assertIn('Authentication failed', log)
        self.assertNotIn('offline', log)

    def test_a_run_in_progress_is_left_alone(self):
        rc, log, _, _, held = self.run_script(3, False, lock=True)
        self.assertEqual((rc, held), (0, []))
        self.assertIn('another run is in progress; skipping', log)


if __name__ == '__main__':
    unittest.main()
