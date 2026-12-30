"""tests_teams_agree.py: the check that every player is on the same team everywhere (B626), and the cloud step that runs it.

    python3 -W ignore pipeline/basketball/tests_teams_agree.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import teams_agree as T  # noqa: E402

ROOT = T.ROOT
OK = {'cards': 497, 'contracts': 529, 'gm': 450}


def con(i, team, dead=False, **more):
    return {'nba_id': i, 'seasons': [{'season': '2026-27', 'team': team, 'dead_money': dead}, {'season': '2027-28', 'team': team, 'dead_money': dead}], **more}


class Compare(unittest.TestCase):
    NOW = {203076: ('Anthony Davis', 'GSW'), 1: ('Paid By Two', 'POR'), 2: ('No Contract', 'UTA')}

    def test_davis_the_morning_after(self):
        """Dec 30 2026: the card had moved, the contract and GM Savant had not."""
        ev = [{'asset': 'player:davisan02', 'date': '2026-02-05', 'kind': 'trade', 'from': 'DAL', 'to': 'WAS'}]
        d, n = T.compare(self.NOW, {'cards': {203076: {'GSW'}}, 'contracts': T.on_contracts([con(203076, 'WAS')], '2026-27'), 'gm': T.on_ledger(ev, {'davisan02': 203076})})
        self.assertEqual([(x['where'], x['team'], x['says']) for x in d], [('contracts', 'GSW', 'WAS'), ('gm', 'GSW', 'WAS')])
        self.assertEqual(n, {'cards': 1, 'contracts': 1, 'gm': 1})

    def test_what_is_not_a_difference(self):
        c = T.on_contracts([con(1, 'MIL', dead=True), con(1, 'POR'), con(203076, 'WAS', ended='2026-12-01'), con(203076, 'GSW')], '2026-27')
        d, n = T.compare(self.NOW, {'contracts': c})
        self.assertEqual((d, n), ([], {'contracts': 2}))                    # the man with no contract is not counted as agreeing

    def test_the_ledger_takes_the_last_move_and_only_a_team(self):
        ev = [{'asset': 'player:a', 'date': '2026-12-11', 'to': 'BRK'}, {'asset': 'player:a', 'date': '2026-07-01', 'to': 'CHO'}, {'asset': 'player:b', 'date': '2026-12-01', 'to': 'POOL'},
              {'asset': 'pick:2032', 'date': '2026-12-01', 'to': 'WAS'}]
        self.assertEqual(T.on_ledger(ev, {'a': 1, 'b': 2}), {1: {'BKN'}})

    def test_amber_then_red_and_the_count_restarts(self):
        d = [{'nba_id': 203076, 'player': 'Anthony Davis', 'team': 'GSW', 'where': 'contracts', 'says': 'WAS'}]
        day1 = T.dated(d, [], '2026-12-30')
        self.assertEqual(T.verdict(day1, OK, '2026-12-30')[0], 2)
        self.assertEqual(T.verdict(T.dated(d, day1, '2027-01-01'), OK, '2027-01-01')[0], 2)
        rc, line = T.verdict(T.dated(d, day1, '2027-01-02'), OK, '2027-01-02')
        self.assertEqual((rc, line), (1, '1 differ: Anthony Davis is on GSW, contract says WAS (3d)'))
        self.assertEqual(T.dated([{**d[0], 'team': 'MIA'}], day1, '2027-01-02')[0]['since'], '2027-01-02')

    def test_too_few_compared_is_red_not_green(self):
        self.assertEqual(T.verdict([], {**OK, 'gm': 3}, '2026-12-30')[0], 1)
        self.assertEqual(T.verdict([], OK, '2026-12-30')[0], 0)

    def test_the_published_files_can_be_read(self):
        """The shapes of the real files: at least 400 of the rostered men have a card and a contract to compare."""
        L = lambda *p: json.load(open(os.path.join(ROOT, *p)))  # noqa: E731
        proj, cur = L('public', 'savant-proj.json'), L('pipeline', 'basketball', 'contracts', 'data', 'contracts_current.json')
        now = {int(i): (p['name'], p['team']) for i, p in proj['players'].items() if p.get('team')}
        cards = L('public', 'savant-current.json')['data'][proj['season']]['players']
        _, n = T.compare(now, {'cards': {int(p['id']): {p['team']} for p in cards if p.get('team')}, 'contracts': T.on_contracts(cur['contracts'], proj['season'])})
        self.assertGreater(min(n.values()), T.FEWEST)


class Step(unittest.TestCase):
    """follow_trades.sh against a real git remote, with the two Python steps and the check-in stood in for."""

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = t.name
        self.site, self.other = os.path.join(self.t, 'site'), os.path.join(self.t, 'other')
        self.git(self.t, 'init', '-q', '--bare', '-b', 'main', 'origin.git')
        self.git(self.t, 'clone', '-q', 'origin.git', 'site')
        ct = 'pipeline/basketball/contracts'
        with open(os.path.join(ROOT, ct, 'follow_trades.sh')) as f:
            self.put(ct + '/follow_trades.sh', f.read())
        self.put(ct + '/data/contracts_current.json', 'WAS\n')
        self.put('public/contracts/meta.json', '{}')
        self.put('.github/scripts/control-room.sh', f'echo "$1|$2|$3" >> {self.t}/light\n')
        self.git(self.site, 'checkout', '-q', '-B', 'main')
        self.save(self.site)
        self.git(self.t, 'clone', '-q', '-b', 'main', 'origin.git', 'other')

    def git(self, cwd, *a):
        return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', *a], cwd=cwd, check=True, capture_output=True, text=True).stdout

    def put(self, f, text, root=None):
        f = os.path.join(root or self.site, f)
        os.makedirs(os.path.dirname(f), exist_ok=True)
        open(f, 'w').write(text)

    def save(self, cwd):
        self.git(cwd, 'add', '-A')
        self.git(cwd, 'commit', '-q', '-m', 'x')
        self.git(cwd, 'push', '-q', 'origin', 'HEAD:main')

    def run_step(self, follow, agree, meanwhile=''):
        w = "import os,sys\nopen(os.environ['{}'],'w').write('{}')\n{}\nsys.exit({})\n"
        move = "open('pipeline/basketball/contracts/data/contracts_current.json','w').write('GSW\\n')" if follow != 1 else ''
        self.put('pipeline/basketball/contracts/follow_trades.py', w.format('FOLLOW_DETAIL', 'moved Davis', move + '\n' + meanwhile, follow))
        self.put('pipeline/basketball/teams_agree.py', w.format('TEAMS_DETAIL', 'all agree', '', agree))
        self.save(self.site)
        env = {**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.com', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.com'}
        r = subprocess.run(['bash', 'pipeline/basketball/contracts/follow_trades.sh'], cwd=self.site, env=env, capture_output=True, text=True)
        light = open(os.path.join(self.t, 'light')).read().strip()
        on_main = self.git(self.t, '--git-dir=origin.git', 'show', 'main:pipeline/basketball/contracts/data/contracts_current.json').strip()
        return r.returncode, light.split('|')[1], on_main, light

    def test_a_move_is_pushed_and_green(self):
        self.assertEqual(self.run_step(0, 0)[:3], (0, 'success', 'GSW'))
        self.assertIn('moved Davis', self.git(self.t, '--git-dir=origin.git', 'log', '-1', '--format=%s', 'main'))

    def test_waiting_is_amber_and_a_failure_red(self):
        self.assertEqual(self.run_step(2, 0)[:2], (0, 'warning'))

    def test_a_check_that_fails_is_red(self):
        self.assertEqual(self.run_step(1, 2)[:3], (1, 'failure', 'WAS'))

    def test_the_macs_newer_contracts_win(self):
        push = (f"import subprocess as s; o={self.other!r}; s.run(['git','pull','-q'],cwd=o); "
                "open(o+'/pipeline/basketball/contracts/data/contracts_current.json','w').write('MAC\\n'); "
                "s.run(['git','-c','user.name=m','-c','user.email=m@example.com','commit','-qam','mac'],cwd=o); s.run(['git','push','-q'],cwd=o)")
        rc, state, main, light = self.run_step(0, 0, push)
        self.assertEqual((rc, state, main), (0, 'warning', 'MAC'))
        self.assertIn('not pushed', light)

    def test_a_merge_meanwhile_does_not_bring_the_whole_history(self):
        """GitHub checks out the newest commit alone. Main then took a merged PR whose branch started further back, and the
        step spent 7 of its 15 minutes fetching every commit behind it (Dec 30, 2026, B646)."""
        w = "import os\nopen(os.environ['{}'],'w').write('{}')\n{}\n"
        self.put('pipeline/basketball/contracts/follow_trades.py', w.format('FOLLOW_DETAIL', 'moved Davis', "open('pipeline/basketball/contracts/data/contracts_current.json','w').write('GSW\\n')"))
        self.put('pipeline/basketball/teams_agree.py', w.format('TEAMS_DETAIL', 'all agree', ''))
        self.put('gm_state.txt', 'old')
        self.save(self.site)
        for i in range(6):
            self.put(f'old{i}', str(i))
            self.save(self.site)
        self.git(self.other, 'pull', '-q')
        self.git(self.other, 'checkout', '-q', '-b', 'pr', 'HEAD~4')
        self.put('pr.txt', 'merged', self.other)
        self.git(self.other, 'add', '-A')
        self.git(self.other, 'commit', '-q', '-m', 'pr')
        self.git(self.t, 'clone', '-q', '--depth', '1', f'file://{self.t}/origin.git', 'cloud')
        self.site = os.path.join(self.t, 'cloud')
        self.put('gm_state.txt', 'changed by the refresh')      # GM Savant leaves tracked files changed
        self.git(self.other, 'checkout', '-q', 'main')
        self.git(self.other, 'merge', '-q', '--no-ff', '-m', 'merge the PR', 'pr')
        self.git(self.other, 'push', '-q', 'origin', 'main')
        env = {**os.environ, 'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@example.com', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@example.com'}
        r = subprocess.run(['bash', 'pipeline/basketball/contracts/follow_trades.sh'], cwd=self.site, env=env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertLessEqual(int(self.git(self.site, 'rev-list', '--count', 'HEAD')), 3)      # main's newest and the move
        origin = lambda *a: self.git(self.t, '--git-dir=origin.git', *a).strip()
        self.assertEqual((origin('show', 'main:pipeline/basketball/contracts/data/contracts_current.json'), origin('show', 'main:pr.txt')), ('GSW', 'merged'))
        self.assertEqual(origin('log', '-1', '--format=%s', 'main~1'), 'merge the PR')       # nothing on main was replaced
        self.assertEqual((origin('show', 'main:gm_state.txt'), open(os.path.join(self.site, 'gm_state.txt')).read()), ('old', 'changed by the refresh'))


if __name__ == '__main__':
    unittest.main()
