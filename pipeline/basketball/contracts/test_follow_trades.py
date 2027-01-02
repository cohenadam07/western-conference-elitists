"""test_follow_trades.py: a traded player's contract follows him without Basketball-Reference (B624).

    python3 -W ignore pipeline/basketball/contracts/test_follow_trades.py

Davis to Golden State for Green, Porzingis and Moody (reported Dec 29 2026), on the contracts this repo publishes. The
salaries and the payroll sums below are worked out by hand from the Dec 26 file, not by the code under test. ESPN's page
page had no line for this trade when this was written (Dec 30, 10:30 UTC): the lines follow its published Dec 2026 trades,
and class RealLines holds real ones, copied from the page that day."""
import copy
import gzip
import json
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import follow_trades as F  # noqa: E402
import trades  # noqa: E402

URL = 'https://site.api.espn.com/x'
SINCE = '2026-07-01'


def line(day, team, text):
    return {'date': day, 'team': team, 'text': text, 'url': URL}


DAVIS = [line('2026-12-30', 'GSW', 'Acquired F Anthony Davis from Washington Wizards for F Draymond Green, C Kristaps Porzingis, G Moses Moody and a 2032 first-round pick.')]
MEN = {'Anthony Davis': ('WAS', 'GSW'), 'Draymond Green': ('GSW', 'WAS'), 'Kristaps Porziņģis': ('GSW', 'WAS'), 'Moses Moody': ('GSW', 'WAS')}


def second(where):
    n = {F.namematch.norm(k): v for k, v in where.items()}
    return lambda name: n.get(F.namematch.norm(name), set())


def contract(player, team, hit, espn_id, br_id, dead=False, **more):
    return {'player': player, 'br_id': br_id, 'nba_id': int(espn_id) + 1000, 'espn_id': espn_id, 'team': team, 'events': [], 'type': 'veteran',
            'seasons': [{'season': s, 'team': team, 'cap_hit': hit, 'dead_money': dead, 'two_way': False, 'option': None, 'guarantee': None} for s in ('2026-27', '2027-28')], **more}


class Evidence(unittest.TestCase):
    def ask(self, espn={'GSW'}, tx=DAVIS, two={'GSW'}, name='Anthony Davis', frm='WAS'):
        return F.evidence(name, frm, espn, tx, lambda n: two, SINCE)

    def test_all_three_agree(self):
        t, why = self.ask()
        self.assertEqual((t['from'], t['to'], t['date'], why), ('WAS', 'GSW', '2026-12-30', None))

    def test_the_other_side_of_the_same_line(self):
        self.assertEqual(self.ask({'WAS'}, DAVIS, {'WAS'}, 'Kristaps Porziņģis', 'GSW')[0]['to'], 'WAS')

    def test_each_fact_alone_holds_him(self):
        self.assertIn('no trade', self.ask(tx=[])[1])                          # reported, not yet done
        self.assertIn('Sleeper has him on WAS', self.ask(two={'WAS'})[1])
        self.assertIn('could not be read', self.ask(two=None)[1])
        self.assertEqual(self.ask(espn={'WAS'}), (None, None))                 # ESPN has not moved him: nothing to ask
        self.assertEqual(self.ask(espn=set()), (None, None))                   # waived, on no roster
        self.assertIn('ESPN lists him on', self.ask(espn={'GSW', 'MIA'})[1])

    def test_sleeper_is_asked_only_after_the_first_two(self):
        def never(_):
            raise AssertionError('asked')
        F.evidence('Anthony Davis', 'WAS', {'GSW'}, [], never, SINCE)
        F.evidence('Anthony Davis', 'WAS', {'WAS'}, DAVIS, never, SINCE)

    def test_a_waiver_then_a_signing_is_not_a_trade(self):
        for text in ('Signed F Anthony Davis.', 'Claimed F Anthony Davis off waivers from Washington Wizards.', 'Acquired F Anthony Davis off waivers from Washington.'):
            self.assertIsNone(self.ask(tx=[line('2026-12-30', 'GSW', text)])[0], text)

    def test_a_trade_and_a_waiver_in_one_line(self):
        t = line('2026-12-30', 'GSW', 'Acquired G A B from Washington Wizards. Waived F Anthony Davis.')
        self.assertIsNone(self.ask(tx=[t])[0])

    def test_last_season_and_another_trade_do_not_count(self):
        self.assertIsNone(self.ask(tx=[{**DAVIS[0], 'date': '2026-02-05'}])[0])
        self.assertIsNone(self.ask(tx=[line('2026-12-30', 'GSW', 'Acquired F Anthony Davis from Dallas Mavericks for a pick.')])[0])

    def test_names(self):
        self.assertFalse(F.names_him('Acquired G Jalen Greene from Phoenix', 'Jalen Green'))
        self.assertTrue(F.names_him('Acquired F Michael Porter Jr., G Terance Mann from Brooklyn', 'Michael Porter Jr.'))
        self.assertTrue(F.names_him("Acquired C Day'Ron Sharpe and G C.J. McCollum", 'CJ McCollum'))
        self.assertTrue(F.names_him('Acquired G Shai Gilgeous-Alexander', 'Shai Gilgeous-Alexander'))

    def test_the_two_los_angeles_teams(self):
        self.assertEqual(F.teams_in('Acquired G Kris Dunn from the L.A. Clippers'), {'LAC'})
        self.assertEqual(len(F.NAMES), 30)


# copied from ESPN's 2026 transactions page, Dec 30 2026
REAL = [line('2026-12-17', 'DEN', 'Acquired G Kriss Dunn and Fs Rui Hachimura and Derrick Jones Jr. from the L.A. Clippers in exchange for Fs Aaron Gordon and Zeke Nnaji and draft consideration.'),
        line('2026-12-03', 'NOP', 'Acquired G Jalen Green from Phoenix Suns for G Dejounte Murray, a future second-round pick and a second-round pick swap.'),
        line('2026-11-08', 'SAC', 'Traded G Nique Clifford to the Oklahoma City Thunder.'),
        line('2026-08-29', 'MIN', 'Acquired Fs John Konchar and Cody Williams from Utah in exchange for SG Josh Green and cash considerations. Waived F John Konchar.'),
        line('2026-08-20', 'DEN', 'Acquired draft considerations from Cleveland Guardians for G Peyton Watson.'),
        line('2026-07-19', 'ATL', 'Acquired G Ryan Nembhard from Dallas and G Luguentz Dort from Oklahoma City in a three-team trade that sent F Zaccharie Risacher to Dallas. '
                                  'Dallas received draft consideration from Atlanta, while Oklahoma City received draft considerations from Atlanta and Dallas.'),
        line('2026-07-10', 'MIN', 'Acquired Gs LaMelo Ball and Josh Green from Charlotte in exchange for F Naz Reid and draft considerations. Re-signed Gs Jaylen Clark and Ayo Dosunmo to a contract.')]
WENT = [('Kris Dunn', 'LAC', 'DEN'), ('Derrick Jones Jr.', 'LAC', 'DEN'), ('Aaron Gordon', 'DEN', 'LAC'), ('Zeke Nnaji', 'DEN', 'LAC'), ('Jalen Green', 'PHX', 'NOP'),
        ('Dejounte Murray', 'NOP', 'PHX'), ('Nique Clifford', 'SAC', 'OKC'), ('Cody Williams', 'UTA', 'MIN'), ('Josh Green', 'MIN', 'UTA'), ('Josh Green', 'CHA', 'MIN'),
        ('Peyton Watson', 'DEN', 'CLE'), ('Luguentz Dort', 'OKC', 'ATL'), ('Zaccharie Risacher', 'ATL', 'DAL'), ('LaMelo Ball', 'CHA', 'MIN'), ('Naz Reid', 'MIN', 'CHA')]


class RealLines(unittest.TestCase):
    def test_every_man_moves_the_way_he_went_and_never_back(self):
        for name, frm, to in WENT:
            self.assertTrue(F.trade_line(name, frm, to, REAL, SINCE), f'{name} {frm} to {to}')
            self.assertIsNone(F.trade_line(name, to, frm, REAL, SINCE), f'{name} {to} to {frm}')

    def test_an_old_trade_does_not_vouch_for_the_way_back(self):
        t, why = F.evidence('Jalen Green', 'NOP', {'PHX'}, REAL, lambda n: {'PHX'}, SINCE)
        self.assertIsNone(t)
        self.assertIn('no trade from NOP', why)

    def test_a_signing_after_the_trade_holds_him(self):
        later = REAL + [line('2026-12-20', 'NOP', 'Waived G Jalen Green.')]
        t, why = F.evidence('Jalen Green', 'PHX', {'NOP'}, later, lambda n: {'NOP'}, SINCE)
        self.assertIsNone(t)
        self.assertIn('signed or waived since', why)

    def test_one_wrong_letter_in_a_first_name_and_no_more(self):
        self.assertTrue(F.names_him('G Garry Harris', 'Gary Harris'))
        for text in ('G Kriss Dunne', 'G Krisss Dunn', 'G Ryan Dunn', 'G Jaylin Williams'):
            self.assertFalse(F.names_him(text, 'Kris Dunn') or F.names_him(text, 'Jalen Williams'), text)


class Moves(unittest.TestCase):
    def setUp(self):
        self.cur = {'contracts': [contract('Anthony Davis', 'WAS', 58, '1', 'a'), contract('Draymond Green', 'GSW', 27, '2', 'g'),
                                  contract('Someone Waived', 'WAS', 5, '3', 'w', dead=True), contract('Stays Put', 'GSW', 9, '4', 's')], 'last_trades': {}}
        self.espn = {'1': {'name': 'Anthony Davis', 'team': 'GSW'}, '2': {'name': 'Draymond Green', 'team': 'WAS'},
                     '3': {'name': 'Someone Waived', 'team': 'MIA'}, '4': {'name': 'Stays Put', 'team': 'GSW'}}
        self.second = second({'Anthony Davis': {'GSW'}, 'Draymond Green': {'WAS'}})

    def test_moves_two_and_leaves_dead_money(self):
        moves, waiting = F.plan(self.cur['contracts'], self.espn, DAVIS, self.second, SINCE)
        self.assertEqual({(m['player'], m['from'], m['to']) for m in moves}, {('Anthony Davis', 'WAS', 'GSW'), ('Draymond Green', 'GSW', 'WAS')})
        self.assertEqual(waiting, [])
        new = F.apply(self.cur, moves)
        self.assertEqual(self.cur['contracts'][0]['team'], 'WAS')                   # the file read is not touched
        self.assertEqual(F.faults(self.cur, new, moves), [])
        self.assertEqual(F.payrolls(new['contracts']), {'GSW': 67, 'WAS': 32})      # by hand: 9 + 58, and 5 dead + 27
        self.assertEqual({s['team'] for s in new['contracts'][0]['seasons']}, {'GSW'})
        self.assertEqual(new['last_trades']['a'], {'from': 'WAS', 'to': 'GSW', 'date': '2026-12-30'})
        again = F.plan(new['contracts'], self.espn, DAVIS, self.second, SINCE)
        self.assertEqual(again, ([], []))                                           # a second run finds nothing to do

    def test_a_contract_already_on_the_new_team_is_not_joined_by_another(self):
        self.cur['contracts'].append(contract('Anthony Davis', 'GSW', 58, '1', None) | {'nba_id': 1001})
        moves, waiting = F.plan(self.cur['contracts'], self.espn, DAVIS, self.second, SINCE)
        self.assertNotIn('Anthony Davis', [m['player'] for m in moves])
        self.assertIn('already has', next(w['why'] for w in waiting if w['player'] == 'Anthony Davis'))

    def test_a_signing_is_not_called_a_waiting_trade(self):
        tx = [line('2026-12-25', 'WAS', 'Waived F Anthony Davis.'), line('2026-12-28', 'GSW', 'Signed F Anthony Davis.')]
        _, waiting = F.plan(self.cur['contracts'], self.espn, tx, self.second, SINCE)
        self.assertEqual({w['player']: w['kind'] for w in waiting}, {'Anthony Davis': 'new deal', 'Draymond Green': 'trade'})

    def test_the_checks_catch_each_kind_of_damage(self):
        moves, _ = F.plan(self.cur['contracts'], self.espn, DAVIS, self.second, SINCE)
        good = F.apply(self.cur, moves)
        for harm in (lambda c: c[0]['seasons'][0].update(cap_hit=59), lambda c: c[3].update(team='WAS'), lambda c: c.pop(),
                     lambda c: c[0]['seasons'][0].update(team='WAS'), lambda c: c[0]['seasons'][1].update(option='player')):
            bad = copy.deepcopy(good)
            harm(bad['contracts'])
            self.assertTrue(F.faults(self.cur, bad, moves))


def put_back(cur):
    """The Dec 30 refresh (B660) left Porzingis a second row with no figure, and the four men without ESPN's id: as on Dec 26."""
    cur['contracts'] = [c for c in cur['contracts'] if not (c['player'] == 'Kristaps Porzingis' and not c.get('br_id') and all(s['cap_hit'] is None for s in c['seasons']))]
    ids = {'Anthony Davis': '6583', 'Draymond Green': '6589', 'Kristaps Porzi\u0146\u0123is': '3102531', 'Moses Moody': '4432171'}
    for c in cur['contracts']:
        if c['player'] in MEN and F.current_team(c):
            c['espn_id'] = c.get('espn_id') or ids[c['player']]


class RealFile(unittest.TestCase):
    """The published contracts. Rebuilt on the Dec 26 teams, so it still runs once the site has made the trade."""

    def test_the_davis_trade(self):
        cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))
        put_back(cur)
        mine = {}
        for n, c in enumerate(cur['contracts']):
            if c['player'] in MEN and F.current_team(c):
                mine[c['player']] = n
                for s in c['seasons']:
                    s['team'] = MEN[c['player']][0]
                c['team'] = MEN[c['player']][0]
        self.assertEqual(set(mine), set(MEN))
        espn = {str(cur['contracts'][n]['espn_id']): {'name': p, 'team': MEN[p][1]} for p, n in mine.items()}
        moves, waiting = F.plan(cur['contracts'], espn, DAVIS, second({p: {t[1]} for p, t in MEN.items()}), SINCE)
        self.assertEqual(({m['player'] for m in moves}, waiting), (set(MEN), []))
        new = F.apply(cur, moves)
        self.assertEqual(F.faults(cur, new, moves), [])
        hit = {p: cur['contracts'][n]['seasons'][0]['cap_hit'] for p, n in mine.items()}
        out = hit['Draymond Green'] + hit['Kristaps Porziņģis'] + hit['Moses Moody']
        a, b = F.payrolls(cur['contracts']), F.payrolls(new['contracts'])
        self.assertEqual(b['GSW'] - a['GSW'], hit['Anthony Davis'] - out)
        self.assertEqual(b['WAS'] - a['WAS'], out - hit['Anthony Davis'])
        self.assertEqual(sum(a.values()), sum(b.values()))
        self.assertEqual(trades.counted_twice(new['contracts'], '2026-27', new['last_trades']), [])


HOOK = """import os, sys
_out = os.open({log!r}, os.O_CREAT | os.O_APPEND | os.O_WRONLY)
sys.addaudithook(lambda e, a: os.write(_out, (os.path.abspath(a[0]) + chr(10)).encode()) if e == 'open' and isinstance(a[0], str) else None)
"""


class WholeRun(unittest.TestCase):
    """main() on a copy of this checkout's files, with the sources stood in for and GM Savant's working files left almost
    empty: the real build of the tab, the pages it leaves alone, and a build that fails."""
    CHILD = """
import json, sys
sys.path[:0] = [{here!r}, {up!r}]
import follow_trades as F
men = json.loads({men!r})
cur = json.load(open(F.DATA + '/contracts_current.json'))
F.read_espn = lambda: {{str(c['espn_id']): {{'name': c['player'], 'team': men.get(c['player'], F.current_team(c))}} for c in cur['contracts'] if F.current_team(c) and c.get('espn_id')}}
F.read_tx = lambda a, b: json.loads({tx!r})
by = {{F.namematch.norm(k): {{v}} for k, v in men.items()}}
F.sleeper_reader = lambda: (lambda n: by.get(F.namematch.norm(n), set()))
F.main()
"""

    def setUp(self):
        import shutil
        import subprocess
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root, src = os.path.join(self.tmp.name, 'site'), F.ROOT
        # GitHub starts from the files in git and nothing else: no out/ folder, no file somebody's own run left behind (B634)
        want = ['pipeline/basketball/contracts', 'public/contracts', 'pipeline/basketball/*.py', 'pipeline/*.py', 'research/contract-tab/module0/*.py',
                'public/savant-current.json', 'public/basketball-savant.html']
        for f in subprocess.run(['git', 'ls-files', '--', *want], cwd=src, capture_output=True, text=True, check=True).stdout.split('\n'):
            if f:
                os.makedirs(os.path.dirname(os.path.join(self.root, f)), exist_ok=True)
                shutil.copy(os.path.join(src, f), os.path.join(self.root, f))
        gm = os.path.join(self.tmp.name, 'gm')
        os.makedirs(gm)
        for f, d in (('ledger_events.json', []), ('ledger_assets.json', {}), ('games.json', {'2025-26': {'ATL': ['2025-10-21', '2026-04-12']}, '2026-27': {'ATL': ['2026-10-20', '2026-12-29']}})):
            json.dump(d, open(os.path.join(gm, f), 'w'))
        os.makedirs(os.path.join(gm, 'facts'))                # the season totals, as far as the published pages tell them: who played where
        rows, pages = {}, os.path.join(self.root, 'public', 'contracts', 'p')
        for f in os.listdir(pages):
            d = json.load(open(os.path.join(pages, f)))
            for season, team in d.get('played') or []:
                rows.setdefault(int(season[:4]) + 1, []).append([d['br_id'], team])
        for y, r in rows.items():
            with gzip.open(os.path.join(gm, 'facts', f'totals_{y}.json.gz'), 'wt') as g:
                json.dump(r, g)
        # every file any Python of the run opens, or asks for, goes on a list
        hook, home = os.path.join(self.tmp.name, 'hook'), os.path.join(self.tmp.name, 'home')
        os.makedirs(hook)
        os.makedirs(home)
        self.opened = os.path.join(self.tmp.name, 'opened')
        with open(os.path.join(hook, 'sitecustomize.py'), 'w') as f:
            f.write(HOOK.format(log=self.opened))
        self.gm = gm
        self.env = {**os.environ, 'GM_OUT': gm, 'CT_MIN_FREE_GB': '1', 'FOLLOW_DETAIL': os.path.join(self.tmp.name, 'detail'), 'HOME': home, 'PYTHONPATH': hook}
        self.cur = os.path.join(self.root, 'pipeline', 'basketball', 'contracts', 'data', 'contracts_current.json')
        cur = json.load(open(self.cur))                       # the teams as they were on Dec 26
        put_back(cur)
        for c in cur['contracts']:
            if c['player'] in MEN and F.current_team(c):
                c['team'] = MEN[c['player']][0]
                for s in c['seasons']:
                    s['team'] = MEN[c['player']][0]
        json.dump(cur, open(self.cur, 'w'), indent=1)
        # and both payrolls whole again. Only these two kinds of gap are put back: Porzingis's (B660), and a man GSW or WAS waived since
        # whose pay no source gives yet (Vukcevic, Dec 31 2026, B695). Any other gap leaves a total out and fails the test, as it should
        inc = os.path.join(os.path.dirname(self.cur), 'incomplete.json')
        d = json.load(open(inc))
        known = lambda t, e: e['player'] == 'Kristaps Porzingis' or t in ('GSW', 'WAS') and e['kind'] == 'left' and e['reason'].startswith('waived ') and 'no source says what' in e['reason']  # noqa: E731
        d['teams'] = {t: left for t, v in d['teams'].items() if (left := [e for e in v if not known(t, e)])}
        json.dump(d, open(inc, 'w'), indent=1)

    def run_it(self):
        import subprocess
        here = os.path.dirname(os.path.dirname(self.cur))
        code = self.CHILD.format(here=here, up=os.path.dirname(here), men=json.dumps({p: t[1] for p, t in MEN.items()}), tx=json.dumps(DAVIS))
        r = subprocess.run([sys.executable, '-W', 'ignore', '-c', code], env=self.env, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr[-800:])
        return open(self.env['FOLLOW_DETAIL']).read()

    def files(self):
        out = {}
        for d in ('public/contracts', 'pipeline/basketball/contracts/data'):
            for a, _, fs in os.walk(os.path.join(self.root, d)):
                out.update({os.path.relpath(os.path.join(a, f), self.root): open(os.path.join(a, f), 'rb').read() for f in fs})
        return out

    def test_every_file_it_opens_is_one_github_has(self):
        """B634, found the same day: GM Savant's first live run stopped on a file the stored state leaves out. This step opens
        what is in git, what it wrote itself, and these GM Savant files. A new one must be in the state (state_bundle.py) first."""
        sys.path.insert(0, os.path.join(F.ROOT, 'pipeline', 'basketball', 'gm'))
        import state_bundle
        self.assertIn('Anthony Davis WAS to GSW', self.run_it())
        opened = {os.path.realpath(x) for x in open(self.opened).read().split('\n') if x}
        gm, home = os.path.realpath(self.gm) + os.sep, os.path.realpath(self.env['HOME']) + os.sep
        used = {re.sub(r'totals_\d{4}', 'totals_Y', x[len(gm):]) for x in opened if x.startswith(gm)}
        self.assertEqual(used, {'ledger_events.json', 'ledger_assets.json', 'games.json', 'facts/totals_Y.json.gz'})
        self.assertFalse(used & state_bundle.LEAVE_OUT)
        self.assertFalse({x for x in opened if x.startswith(home)})
        self.assertFalse({x for x in opened if x.startswith(os.path.realpath(F.ROOT) + os.sep)}, 'read from this checkout, not the copy')

    def test_a_missing_season_of_totals_stops_it(self):
        before = self.files()
        os.remove(os.path.join(self.gm, 'facts', 'totals_2020.json.gz'))
        self.assertIn('lost a season they had', self.run_it())
        self.assertEqual(self.files(), before)

    def test_the_site_follows_and_nobody_else_moves(self):
        before = self.files()
        self.assertIn('Anthony Davis WAS to GSW', self.run_it())
        after = self.files()
        page = json.loads(after['public/contracts/p/203076.json'])
        self.assertEqual((page['current']['team'], page['team_line']['team'], page['current']['salary']), ('GSW', 'GSW', 58456566))
        self.assertIn('2026-12-30', page['apron'][0]['text'] + json.dumps(page['apron']))       # acquired by trade: when he can be combined
        pay = json.loads(after['pipeline/basketball/contracts/data/team_payroll_2026_27.json'])['teams']
        # by hand from the Dec 26 file: GSW 220,838,431 and WAS 194,462,525, less what left and plus what came
        hit = {c['player']: c['seasons'][0]['cap_hit'] for c in json.load(open(self.cur))['contracts'] if c['player'] in MEN and F.current_team(c)}
        out = sum(v for p, v in hit.items() if p != 'Anthony Davis')
        was = F.payrolls(json.loads(before[os.path.relpath(self.cur, self.root)])['contracts'])
        self.assertEqual(pay['GSW']['team_salary'], was['GSW'] - out + hit['Anthony Davis'])
        self.assertEqual(pay['WAS']['team_salary'], was['WAS'] + out - hit['Anthony Davis'])
        changed = [f for f in after if f.startswith('public/contracts/p/') and after[f] != before.get(f)]
        for f in changed:
            d = json.loads(after[f])
            self.assertTrue({(d.get('current') or {}).get('team')} & {'GSW', 'WAS'} or {y['team'] for y in d['years']} & {'GSW', 'WAS'}, f)
        self.assertLess(len(changed), 80)
        self.assertEqual({f for f in after if f.startswith('public/contracts/s/') and after[f] != before[f]}, set())

    def test_a_build_that_fails_leaves_every_file_as_it_was(self):
        before = self.files()
        tab = os.path.join(os.path.dirname(os.path.dirname(self.cur)), 'build_tab.py')
        src = open(tab).read()
        open(tab, 'w').write(src.replace('    dataroom()\n    inc = ', "    sys.exit('made to fail')\n    inc = "))
        self.assertNotEqual(open(tab).read(), src)
        self.assertIn('made to fail', self.run_it())
        self.assertEqual(self.files(), before)

    def test_a_changed_figure_stops_it(self):
        before = self.files()
        tab = os.path.join(os.path.dirname(os.path.dirname(self.cur)), 'build_tab.py')
        src = open(tab).read()
        open(tab, 'w').write(src.replace("'salary': None if s['two_way'] else s['cap_hit']", "'salary': None if s['two_way'] else (s['cap_hit'] or 0) + 1"))
        self.assertNotEqual(open(tab).read(), src)
        self.assertIn('changed a figure', self.run_it())
        self.assertEqual(self.files(), before)


class MacRefresh(unittest.TestCase):
    def test_only_the_rows_espn_moved_are_asked_about(self):
        on = {'Anthony Davis': {'GSW'}, 'Stays Put': {'GSW'}}
        got, waiting = F.reported([('a', 'Anthony Davis', 'WAS'), ('s', 'Stays Put', 'GSW')], lambda n: on.get(n, set()), DAVIS, second({'Anthony Davis': {'GSW'}}))
        self.assertEqual((set(got), waiting), ({'a'}, []))
        self.assertEqual(trades.placed('WAS', got['a'], {'GSW'}, {'WAS'})[0], 'GSW')       # the B104 rule then moves the row

    def test_the_build_adds_what_the_ledger_lacks_and_survives_a_dead_source(self):
        """build_contracts.add_reported_trades, the hook itself: only rows ESPN moved are asked about, a trade the ledger has is left
        alone, and a source that cannot be read adds nothing."""
        import tempfile
        with tempfile.TemporaryDirectory() as gm:
            for f, d in (('ledger_events.json', []), ('games.json', {'2025-26': {'ATL': ['2026-04-12']}})):
                json.dump(d, open(os.path.join(gm, f), 'w'))
            old = os.environ.get('GM_OUT')
            os.environ['GM_OUT'] = gm
            try:
                import build_contracts as B
            finally:
                os.environ.pop('GM_OUT') if old is None else os.environ.update(GM_OUT=old)
        on = {'Anthony Davis': {'GSW'}, 'Known Already': {'NOP'}, 'Stays Put': {'GSW'}, 'Moses Moody': {'WAS'}}
        listed = [('a', 'Anthony Davis', 'WAS', 58), ('k', 'Known Already', 'BKN', 9), ('s', 'Stays Put', 'GSW', 9), ('m', 'Moses Moody', 'GSW', 12)]
        asked = []

        def read(rows, _):
            asked.extend(r[0] for r in rows)
            return {'a': {'from': 'WAS', 'to': 'GSW', 'date': '2026-12-30', 'source': URL}}, ['Moses Moody (GSW): no trade yet']
        B.LAST_TRADE.clear()
        B.LAST_TRADE['k'] = {'from': 'BKN', 'to': 'NOP', 'date': '2026-12-11'}
        self.assertEqual(B.add_reported_trades(listed, lambda n: on[n], read), [listed[3]])
        self.assertEqual((asked, B.LAST_TRADE['a']['to'], B.LAST_TRADE['k']['date']), (['a', 'm'], 'GSW', '2026-12-11'))

        def dead(*_):
            raise OSError('down')
        B.LAST_TRADE.clear()
        self.assertEqual(len(B.add_reported_trades(listed[:1], lambda n: on[n], dead)), 1)
        self.assertEqual(B.LAST_TRADE, {})

    def test_an_unconfirmed_trade_counts_once_where_he_was(self):
        w = [('a', 'Anthony Davis', 'WAS', 58456566)]
        self.assertIn('held on WAS', trades.same_contract('Anthony Davis', 'GSW', 58456566, w))
        self.assertIsNone(trades.same_contract('Anthony Davis', 'GSW', 3000000, w))        # a new deal after a waiver
        self.assertIsNone(trades.same_contract('Someone Else', 'GSW', 58456566, w))

    def test_espn_without_a_salary_does_not_make_a_second_contract(self):               # B660: Porzingis, Dec 30 2026
        w = [('porzikr01', 'Kristaps Porzi\u0146\u0123is', 'GSW', 19512195)]
        self.assertIn('held on GSW', trades.same_contract('Kristaps Porzingis', 'WAS', None, w))
        self.assertIsNone(trades.same_contract('Kristaps Porzingis', 'WAS', None, w, lambda br: True))      # waived: a new deal
        self.assertIsNone(trades.same_contract('Kristaps Porzingis', 'GSW', None, w))

    def test_a_held_player_keeps_his_espn_id(self):
        rows = [{'player': 'Kristaps Porzi\u0146\u0123is', 'team': 'GSW', 'br_id': 'porzikr01', 'espn_id': None}, {'player': 'Moses Moody', 'team': 'GSW', 'br_id': 'moodymo01', 'espn_id': None}]
        trades.keep_espn_id(rows, 'Kristaps Porzingis', 'WAS', '3102531')
        self.assertEqual([r['espn_id'] for r in rows], ['3102531', None])


class NeverWaivedByGuess(unittest.TestCase):
    """B660: Washington's payroll said Porzingis was "waived Jun 30" and lost its total. June 30 was his Golden State extension;
    Washington never had him. A waiver is only ever written when a dated record has one."""

    def run_(self, moves, contracts, prev_incomplete=()):
        import complete as K
        import datetime as dt
        return K.run(contracts, [], {'E': None, 'today': '2026-12-30', 'season_days': (dt.date(2026, 10, 20), dt.date(2027, 4, 11)), 'moves_fresh': True,
                                     'moves': lambda c: moves, 'yos': lambda c: 10, 'espn_exp': lambda c: None, 'games': lambda t: [], 'minimum': lambda c: None,
                                     'league': lambda c, t: None, 'two_way_pay': lambda s: 0, 'answers': {}, 'cba_url': '', 'prev_incomplete': list(prev_incomplete),
                                     'prev_as_of': '2026-12-26', 'prev_missing': set()})

    def man(self):
        return {'player': 'Kristaps Porzingis', 'nba_id': 204001, 'br_id': None, 'espn_id': '3102531', 'team': 'WAS', 'type': 'not stated', 'events': [],
                'seasons': [{'season': '2026-27', 'team': 'WAS', 'cap_hit': None, 'dead_money': False, 'two_way': False, 'verification': 'not_available',
                             'sources': [], 'detail': {}, 'as_of': '2026-12-30'}]}
    GSW = [{'date': '2026-06-30', 'kind': 'sign', 'team': 'GSW', 'contract': 'contract', 'source': 'Basketball-Reference'}]

    def test_a_team_he_was_never_on_does_not_owe_him(self):
        e = self.run_(self.GSW, [self.man()])['teams']['WAS'][0]
        self.assertEqual(e['kind'], 'unlisted')
        self.assertNotIn('waived', e['short'] + e['reason'])

    def test_a_real_waiver_still_says_so(self):
        m = [{**self.GSW[0], 'team': 'WAS'}, {'date': '2026-12-01', 'kind': 'waive', 'team': 'WAS', 'contract': None, 'source': 'NBA.com'}]
        e = self.run_(m, [self.man()])['teams']['WAS'][0]
        self.assertEqual((e['kind'], e['short']), ('left', 'waived Dec 1, what he is still owed not yet reported'))

    def test_leaving_without_a_waiver_is_not_called_one(self):
        m = [{**self.GSW[0], 'team': 'WAS'}, {**self.GSW[0], 'date': '2026-07-10'}]
        e = self.run_(m, [self.man()])['teams']['WAS'][0]
        self.assertEqual(e['kind'], 'left')
        self.assertNotIn('waived', e['short'] + e['reason'])

    def test_the_wrong_entry_already_published_goes(self):
        wrong = {'player': 'Kristaps Porzingis', 'nba_id': 204001, 'br_id': None, 'team': 'WAS', 'kind': 'left', 'since': '2026-12-30',
                 'short': 'waived Jun 30, what he is still owed not yet reported', 'reason': 'now with GSW 2026-06-30, and no source says what WAS still owes him'}
        self.assertEqual(self.run_(self.GSW, [], [wrong])['teams'], {})
        waived = self.GSW + [{'date': '2026-12-01', 'kind': 'waive', 'team': 'WAS', 'contract': None, 'source': 'NBA.com'}]
        self.assertEqual(list(self.run_(waived, [], [wrong])['teams']), ['WAS'])         # a waiver on record keeps it open


class Sources(unittest.TestCase):
    def test_a_season_is_on_two_calendar_pages(self):
        asked = []
        F.read_tx('2026-07-01', '2027-01-02', lambda u: asked.append(u) or {'transactions': [{'date': '2027-01-02T08:00Z', 'team': {'abbreviation': 'GS'}, 'description': 'x'}]})
        self.assertEqual([u.split('season=')[1][:4] for u in asked], ['2026', '2027'])

    def test_a_broken_sleeper_answer_moves_nobody(self):
        self.assertIsNone(F.sleeper_reader(lambda u: {'1': {'full_name': 'Anthony Davis', 'team': 'GSW'}})('Anthony Davis'))

        def down(_):
            raise OSError('down')
        self.assertIsNone(F.sleeper_reader(down)('Anthony Davis'))


if __name__ == '__main__':
    unittest.main()
