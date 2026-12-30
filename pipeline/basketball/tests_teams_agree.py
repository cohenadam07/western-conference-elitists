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


class TradeList(unittest.TestCase):
    """The Davis trade as Hoops Rumors listed it on Dec 30 2026, agreed and not official, above the Dec 16 trade, which was (B647)."""
    P = '<a href="https://www.basketball-reference.com/players/{}/{}.html?utm_medium=linker" target="_blank">{}</a>'
    PAGE = ('<p>As we did with <a href="https://x/2026-nba-offseason-trades.html">2026\u2019s offseason trades</a>, we\u2019ll keep track.</p><hr />'
            '<p><strong><a target="_blank" href="https://x/davis.html"><em>TBD</em></a></strong></p>\n<ul>\n<li><em><strong>Warriors</strong> to acquire <strong>'
            + P.format('d', 'davisan02', 'Anthony Davis') + '</strong>.</em></li>\n<li><em><strong>Wizards</strong> to acquire ' + P.format('g', 'greendr01', 'Draymond Green')
            + ' and the Warriors\u2019 2032 first-round pick.</em></li>\n</ul>\n<p><strong><a href="https://x/dunn.html">December 16</a></strong></p>\n<ul><li><strong>Nuggets</strong> acquire '
            + P.format('d', 'dunnkr01', 'Kris Dunn') + '.</li><li><strong>Clippers</strong> acquire ' + P.format('g', 'gordoaa01', 'Aaron Gordon') + '.</li></ul>')
    AT = 'https://www.hoopsrumors.com/2026/11/2026-27-in-season-nba-trades.html'
    BR = {203076: 'davisan02', 1627739: 'dunnkr01', 3: 'someone01'}

    def diff(self, i, team, where='gm', says='XXX'):
        return {'nba_id': i, 'player': str(i), 'team': team, 'where': where, 'says': says}

    def test_reads_official_and_agreed(self):
        import trade_list as L
        t = L.read(self.PAGE, self.AT)
        self.assertEqual([(x['day'], x['official'], x['url']) for x in t], [('TBD', False, 'https://x/davis.html'), ('December 16', True, 'https://x/dunn.html')])
        self.assertEqual(t[0]['to'], {'GSW': {'davisan02'}, 'WAS': {'greendr01'}})
        dated = self.PAGE.replace('<em>TBD</em>', 'December 29')                # agreed trades have also been listed under a day, in italics
        self.assertFalse(L.read(dated, self.AT)[0]['official'])

    def test_a_page_it_cannot_read_is_an_error_not_an_empty_list(self):
        import trade_list as L
        with self.assertRaises(ValueError):
            L.read('<p>Just a moment...</p>', self.AT)

    def test_agreed_never_red_and_the_count_starts_the_day_it_is_official(self):
        import trade_list as L
        t = L.read(self.PAGE, self.AT)
        d = T.dated(L.explain([self.diff(203076, 'GSW')], t, self.BR), [], '2026-12-30')
        later = T.dated(L.explain([self.diff(203076, 'GSW')], t, self.BR), d, '2027-01-09')
        self.assertEqual((later[0]['since'], T.verdict(later, OK, '2027-01-09')[0]), ('2026-12-30', 2))
        self.assertIn('agreed, not official', T.verdict(later, OK, '2027-01-09')[1])
        now = [{**x, 'official': True} for x in t]
        done = T.dated(L.explain([self.diff(203076, 'GSW')], now, self.BR), later, '2027-01-10')
        rc, line = T.verdict(done, OK, '2027-01-10')
        self.assertEqual((done[0]['since'], rc), ('2027-01-10', 2))
        self.assertIn('Official and not in GM Savant: https://x/davis.html', line)
        self.assertEqual(T.verdict(done, OK, '2027-01-13')[0], 1)

    def test_only_his_own_trade_to_that_team_excuses_him(self):
        import trade_list as L
        t = L.read(self.PAGE, self.AT)
        d = L.explain([self.diff(203076, 'LAL'), self.diff(3, 'GSW'), self.diff(1627739, 'DEN'), self.diff(99, 'GSW')], t, self.BR)
        self.assertEqual([x.get('trade') for x in d], [None, None, 'official', None])
        self.assertEqual(T.verdict(T.dated(d[:1], [], '2026-12-30'), OK, '2027-01-02')[0], 1)


class Picks(unittest.TestCase):
    """How many picks each team got, the list against GM Savant (B653). The sentences are the list's own."""

    def test_counts_by_year_and_round(self):
        import trade_list as L
        for text, want in (
            ('Miles Bridges, either the Hornets\u2019, Jazz\u2019s, Timberwolves\u2019 (top-five protected), or Cavaliers\u2019 2029 first-round pick (whichever is least favorable), and either the '
             'Celtics\u2019 or Magic\u2019s 2027 second-round pick (whichever is least favorable).', {(2029, 1): 1, (2027, 2): 1}),
            ('Dejounte Murray, the Pelicans\u2019 2033 second-round pick, and the right to swap either the Rockets\u2019 or Suns\u2019 2032 second-round pick (whichever is least favorable) for either the '
             'Pelicans\u2019 2032 second-round pick or the most favorable of the Grizzlies\u2019, Sixers\u2019, or Jazz\u2019s 2032 second-round pick (whichever is least favorable).', {(2033, 2): 1, (2032, 2): 1}),
            ('the right to swap their 2028 first-round pick for the Timberwolves\u2019 2028 first-round pick, the right to swap their 2029 first-round pick for the Timberwolves\u2019 2029 first-round pick '
             '(6-30 protected), and a 2030 first-round pick swap (from Timberwolves).', {(2028, 1): 1, (2029, 1): 1, (2030, 1): 1}),
            ('Paul George, a 2028 first-round pick or pick swap (details below) and the Sixers\u2019 2031 first-round pick', {(2028, 1): 1, (2031, 1): 1}),
            ('Duop Reath and the Hawks\u2019 2027 second-round pick. Note: The Hawks\u2019 2027 second-round pick was previously traded to the Trail Blazers.', {(2027, 2): 1}),
            ('the draft rights to Bruce Thornton (No. 31 pick), the No. 35 pick in the 2026 draft, and cash ($2.5MM).', {}),
            ('Rob Dillingham; and either the Timberwolves\u2019 or Warriors\u2019 2031 pick (whichever is most favorable)', {(2031, 0): 1})):
            self.assertEqual(dict(L.picks(text)), want, text)

    def test_the_lists_address_says_the_year(self):
        import trade_list as L
        season, summer = '/2025/11/2025-26-in-season-nba-trades.html', '/2026/06/2026-nba-offseason-trades.html'
        self.assertEqual([L.day_of('December 15', season), L.day_of('February 5', season), L.day_of('July 13', summer), L.day_of('June 24', summer)],
                         ['2025-12-15', '2026-02-05', '2026-07-13', '2026-06-24'])

    @staticmethod
    def trade(date, official=True, **got):
        import collections
        return {'date': date, 'official': official, 'url': f'https://x/{date}', 'to': {}, 'picks': {t: collections.Counter(c) for t, c in got.items()}}

    @staticmethod
    def ev(date, asset, frm, to, kind='trade'):
        return {'date': date, 'asset': asset, 'from': frm, 'to': to, 'kind': kind}

    def gaps(self, trades, events):
        import trade_list as L
        return [(g['date'], g['team'], g['missing'], g['extra'], g['no_trade']) for g in L.pick_gaps(trades, events)]

    def test_july_13_a_first_round_pick_left_out(self):
        """GM Savant had Phoenix getting Miles Bridges and a 2027 second; the list also has a 2029 first."""
        ev = [self.ev('2026-07-13', 'player:bridgmi02', 'CHO', 'PHO'), self.ev('2026-07-13', 'pick:2027:2:NOP', 'CHO', 'PHO'), self.ev('2026-07-13', 'pick:2033:1:PHO', 'PHO', 'CHO')]
        t = [self.trade('2026-07-13', PHX={(2029, 1): 1, (2027, 2): 1}, CHA={(2033, 1): 1})]
        self.assertEqual(self.gaps(t, ev), [('2026-07-13', 'PHX', [[2029, 1]], [], False)])
        self.assertEqual(self.gaps(t, ev + [self.ev('2026-07-13', 'pick:2029:1:CLE', 'CHO', 'PHO')]), [])

    def test_a_pick_too_many_and_a_trade_not_on_file(self):
        ev = [self.ev('2026-07-06', 'pick:2033:2:HOU', 'CHO', 'HOU'), self.ev('2026-07-06', 'player:finnedo01', 'HOU', 'CHO')]
        t = [self.trade('2026-07-06', HOU={}, CHA={}), self.trade('2026-12-30', GSW={}, WAS={(2032, 1): 1}), self.trade(None, official=False, BOS={(2030, 1): 1})]
        self.assertEqual(self.gaps(t, ev), [('2026-07-06', 'HOU', [], [[2033, 2]], False), ('2026-12-30', 'GSW', [], [], True), ('2026-12-30', 'WAS', [[2032, 1]], [], True)])

    def test_what_is_the_same_trade_told_another_way(self):
        ev = [self.ev('2026-06-23', 'pick:2032:2:SAC', 'SAC', 'CLE'),                                                                           # dated a day apart on draft night
              self.ev('2026-07-19', 'pick:2031:2:ATL', 'ATL', 'OKC'), self.ev('2026-07-19', 'swap:2031:2:HOU/ATL:tx', 'ATL', 'OKC'),             # "either Houston's or Atlanta's"
              self.ev('2026-02-05', 'swap:2031:2:MIN/CHI:tx', 'MIN', 'CHI'),                                                                    # its round left out
              self.ev('2026-08-20', 'player:manntr01', 'CHO', 'WAS'), self.ev('2026-08-20', 'pick:2027:2:CHO', 'LAC', 'WAS'),                  # kept as two trades
              self.ev('2026-07-01', 'pick:2030:1:LAL', 'LAL', 'UTA', 'sign'), self.ev('1981-10-01', 'pick:?:None:NYK:tx', 'NYK', 'UTA')]
        t = [self.trade('2026-06-24', CLE={(2032, 2): 1}), self.trade('2026-07-19', OKC={(2031, 2): 1}), self.trade('2026-02-05', CHI={(2031, 0): 1}), self.trade('2026-08-20', WAS={(2027, 2): 1})]
        self.assertEqual(self.gaps(t, ev), [])

    def test_amber_then_red_and_first_in_the_line(self):
        import trade_list as L
        g = T.dated_gaps(L.pick_gaps([self.trade('2026-07-13', PHX={(2029, 1): 1})], [self.ev('2026-07-13', 'player:bridgmi02', 'CHO', 'PHO')]), [], '2026-12-31')
        rc, line = T.verdict([], OK, '2026-12-31', g)
        self.assertEqual(rc, 2)
        self.assertTrue(line.startswith("GM Savant's picks differ from Hoops Rumors' trade list (1): 2026-07-13 PHX lacks 2029 first https://x/2026-07-13. every player"), line)
        self.assertEqual(T.verdict([], OK, '2027-01-03', T.dated_gaps(g, g, '2027-01-03'))[0], 1)
        self.assertEqual(T.verdict([], OK, '2027-01-03', [])[0], 0)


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
