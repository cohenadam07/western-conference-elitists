"""tests_page_refresh.py — the all-or-nothing re-read of saved Basketball-Reference pages (B30, B67, B83).

    python3 -m unittest tests_page_refresh -v      (from pipeline/basketball; no network: a fake site serves the pages)

On the code before the fix there is no refresh at all: a saved executive or coach page is returned from disk forever,
which is how Washington's and Sacramento's December 2026 coaching changes and three weeks of executive games never
arrived. FrozenBefore shows that; the rest pin the refresh's rules.
"""
import io
import os
import shutil
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix='page-refresh-')
_ENV = {k: os.environ.get(k) for k in ('GM_CACHE', 'GM_BR_HOLD', 'CT_BR_HOLD', 'BCS_BR_CACHE', 'BCS_OUT', 'WCE_BR_LOCK')}
os.environ['GM_CACHE'] = os.path.join(TMP, 'cache_gm')
os.environ['GM_BR_HOLD'] = os.path.join(TMP, 'gm-br-hold')
os.environ['CT_BR_HOLD'] = os.path.join(TMP, 'contracts-br-hold')
os.environ['BCS_BR_CACHE'] = os.path.join(TMP, 'coaches')
os.environ['BCS_OUT'] = os.path.join(TMP, 'bcs')
os.environ['WCE_BR_LOCK'] = os.path.join(TMP, 'br-jobs.lock')
for d in ('gm', 'coaching', ''):
    sys.path.insert(0, os.path.join(HERE, d))
import fetch                       # noqa: E402  (gm/fetch.py)
import br_execs as E               # noqa: E402
import br_coaches as C             # noqa: E402
import page_refresh                # noqa: E402

SEASON_END_YEAR = page_refresh.season_end_year
page_refresh.season_end_year = lambda today=None: 2027    # the fixtures are the 2026-27 season

BR = 'https://www.basketball-reference.com'
PAD = '<!-- ' + 'x' * 6000 + ' -->'


def exec_index(people):
    rows = ''.join(f'<tr><th><a href="/executives/{i}x.html">{n}</a></th><td>{yrs}</td></tr>' for i, n, yrs in people)
    return f'<html><body><table>{rows}</table>{PAD}</body></html>'


def exec_page(seasons):
    rows = ''.join(f'<tr><th data-stat="season">{s}</th><td data-stat="team_id">{t}</td><td data-stat="lg_id">NBA</td>'
                   f'<td data-stat="g">{g}</td><td data-stat="wins">{w}</td><td data-stat="losses">{g - w}</td></tr>'
                   for s, t, g, w in seasons)
    return f'<html><body><table><tbody>{rows}</tbody></table><div id="meta">Born: May 1, 1970</div>{PAD}</body></html>'


def coach_index(people):
    rows = ''.join(f'<tr><th data-stat="coach"><a href="/coaches/{s}.html">{n}</a></th><td data-stat="season_min">{a}</td>'
                   f'<td data-stat="season_max">{b}</td></tr>' for s, n, a, b in people)
    return f'<html><body><table id="coaches"><tbody>{rows}</tbody></table>{PAD}</body></html>'


def coach_page(rows):
    tr = ''.join(f'<tr><th data-stat="season">{s}</th><td data-stat="team_id">{t}</td><td data-stat="lg_id">NBA</td>'
                 f'<td data-stat="g">{w + l}</td><td data-stat="wins">{w}</td><td data-stat="losses">{l}</td></tr>'
                 for s, t, w, l in rows)
    return f'<html><body><table id="coach-stats"><tbody>{tr}</tbody></table>{PAD}</body></html>'


class Site:
    """A fake Basketball-Reference: url -> (status, body)."""

    def __init__(self, pages):
        self.pages, self.asked = dict(pages), []

    def __call__(self, req, timeout=None, context=None):
        url = req.full_url if hasattr(req, 'full_url') else req
        self.asked.append(url)
        code, body = self.pages.get(url, (404, 'not found'))
        if code != 200:
            raise urllib.error.HTTPError(url, code, 'x', {}, io.BytesIO(body.encode()))
        return _Resp(body)


class _Resp:
    def __init__(self, body):
        self.body, self.status = body.encode(), 200

    def read(self):
        return self.body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def fill(cache, pages):
    """Saved pages, as the fetch leaves them (gm/fetch.py's names for the executives, the slug for coaches)."""
    os.makedirs(cache, exist_ok=True)
    for name, body in pages.items():
        open(os.path.join(cache, name), 'w', encoding='utf-8').write(body)


def read(p):
    with open(p, encoding='utf-8') as f:
        return f.read()


def write(p, text):
    with open(p, 'w', encoding='utf-8') as f:
        f.write(text)


def snapshot(d):
    return {f: open(os.path.join(d, f), 'rb').read() for f in sorted(os.listdir(d))} if os.path.isdir(d) else {}


class Base(unittest.TestCase):
    def setUp(self):
        # never the real caches or hold files: if fetch or br_coaches had been imported before this module set its
        # environment, their paths would be the real ones, and these deletions must not run on them
        for p in (fetch.CACHE, C.CACHE, *fetch.BR_HOLDS):
            assert os.path.realpath(p).startswith(os.path.realpath(TMP)), f'{p} is not under the test folder'
        for d in (fetch.CACHE, C.CACHE, fetch.CACHE + '.before', fetch.CACHE + '.fresh', C.CACHE + '.before', C.CACHE + '.fresh'):
            shutil.rmtree(d, ignore_errors=True)
        for h in fetch.BR_HOLDS:
            if os.path.exists(h):
                os.remove(h)
        self._open, self._sleep = urllib.request.urlopen, time.sleep
        time.sleep = lambda s: None
        self.log = []

    def tearDown(self):
        urllib.request.urlopen, time.sleep = self._open, self._sleep

    def serve(self, pages):
        site = Site(pages)
        urllib.request.urlopen = site
        return site


# ------------------------------------------------------------------ executives
OLD_E = {'ajones': [('2025-26', 'WAS', 82, 18), ('2026-27', 'WAS', 4, 1)], 'bsmith': [('1999-00', 'BOS', 82, 40)]}
NEW_E = {'ajones': [('2025-26', 'WAS', 82, 18), ('2026-27', 'WAS', 23, 5)], 'bsmith': [('1999-00', 'BOS', 82, 40)],
         'cnew': [('2026-27', 'SAC', 22, 9)]}
IDX_OLD = [('ajones', 'Al Jones', 'WAS 2024-27'), ('bsmith', 'Bo Smith', 'BOS 1998-2000')]
IDX_NEW = IDX_OLD + [('cnew', 'Cy New', 'SAC 2026-27')]


def e_url(i):
    return f'{BR}/executives/{i}x.html'


def saved_execs():
    names = {os.path.basename(fetch.path_of(BR + '/executives/')): exec_index(IDX_OLD)}
    for i, s in OLD_E.items():
        names[os.path.basename(fetch.path_of(e_url(i)))] = exec_page(s)
    fill(fetch.CACHE, names)


def site_execs(**over):
    pages = {BR + '/executives/': (200, exec_index(IDX_NEW))}
    pages.update({e_url(i): (200, exec_page(s)) for i, s in NEW_E.items()})
    pages.update(over)
    return pages


class FrozenBefore(Base):
    def test_fetch_returns_the_saved_page_forever(self):
        """The bug itself: the fetch the executives (and coaches) use returns a saved page without asking."""
        saved_execs()
        site = self.serve(site_execs())
        c, b = fetch.get(e_url('ajones'))
        self.assertEqual((c, b.decode()), (200, exec_page(OLD_E['ajones'])))
        self.assertEqual(site.asked, [])


class Executives(Base):
    def test_refresh_swaps_every_page_in(self):
        saved_execs()
        before = snapshot(fetch.CACHE)
        site = self.serve(site_execs())
        self.assertEqual(E.refresh(), 0)
        self.assertEqual(len(site.asked), 4)                       # the index and the three pages
        self.assertEqual(E.saved_page(fetch.CACHE, e_url('ajones'))['seasons'][-1]['g'], 23)
        self.assertEqual(E.saved_page(fetch.CACHE, e_url('cnew'))['seasons'][0]['team'], 'SAC')
        self.assertEqual(snapshot(fetch.CACHE + '.before'), {k: v for k, v in before.items()})   # the back-out
        self.assertFalse(os.path.exists(fetch.CACHE + '.fresh'))
        self.assertTrue(all(os.path.exists(fetch.path_of(e_url(i)) + '.url') for i in NEW_E))

    def test_any_failure_leaves_the_cache_as_it_was(self):
        cases = {
            'a page not there': {e_url('bsmith'): (500, 'oops')},
            'a short page': {e_url('bsmith'): (200, '<html>tiny</html>')},
            'a rate-limit page': {e_url('bsmith'): (200, '<html>Rate limited. Too many requests.' + PAD + '</html>')},
            'a page cut short': {e_url('bsmith'): (200, exec_page(NEW_E['bsmith'])[:-20])},
            'a page with fewer seasons': {e_url('ajones'): (200, exec_page(NEW_E['ajones'][1:]))},
            'an index that lost someone': {BR + '/executives/': (200, exec_index(IDX_NEW[1:]))},
        }
        for why, over in cases.items():
            with self.subTest(why):
                self.setUp()
                saved_execs()
                before = snapshot(fetch.CACHE)
                self.serve(site_execs(**over))
                self.assertEqual(E.refresh(), 1, why)
                self.assertEqual(snapshot(fetch.CACHE), before, why)
                self.assertFalse(os.path.exists(fetch.CACHE + '.before'), why)

    def test_refused_writes_the_hold_and_stops(self):
        saved_execs()
        before = snapshot(fetch.CACHE)
        site = self.serve(site_execs(**{e_url('ajones'): (429, 'slow down')}))
        self.assertEqual(E.refresh(), 3)
        self.assertEqual(snapshot(fetch.CACHE), before)
        self.assertTrue(os.path.exists(fetch.BR_HOLD))
        self.assertNotIn(e_url('cnew'), site.asked[site.asked.index(e_url('ajones')) + 1:])   # nothing asked after a 429

    def test_held_asks_nothing(self):
        saved_execs()
        open(fetch.BR_HOLDS[1], 'w').write('the Contract tab is pulling')
        site = self.serve(site_execs())
        self.assertEqual(E.refresh(), 3)
        self.assertEqual(site.asked, [])

    def test_active_reads_this_season_and_last_and_anyone_new(self):
        saved_execs()
        site = self.serve(site_execs())
        self.assertEqual(E.refresh(active=True), 0)
        self.assertEqual(sorted(site.asked), sorted([BR + '/executives/', e_url('ajones'), e_url('cnew')]))
        self.assertEqual(E.saved_page(fetch.CACHE, e_url('bsmith'))['seasons'][0]['team'], 'BOS')   # untouched, kept

    def test_a_page_the_site_never_had_is_skipped_as_the_fetch_does(self):
        saved_execs()
        self.serve(site_execs(**{e_url('cnew'): (404, 'gone')}))
        self.assertEqual(E.refresh(), 0)
        self.assertFalse(os.path.exists(fetch.path_of(e_url('cnew'))))

    def test_a_saved_page_that_now_404s_is_a_failure(self):
        saved_execs()
        before = snapshot(fetch.CACHE)
        self.serve(site_execs(**{e_url('bsmith'): (404, 'gone')}))
        self.assertEqual(E.refresh(), 1)
        self.assertEqual(snapshot(fetch.CACHE), before)

    def test_stops_asking_after_five_problems(self):
        many = [(f'p{k:02d}', f'P {k}', 'NYK 2026-27') for k in range(12)]
        fill(fetch.CACHE, {os.path.basename(fetch.path_of(BR + '/executives/')): exec_index(many)})
        site = self.serve({BR + '/executives/': (200, exec_index(many))})      # every page 404s... but none was saved
        self.assertEqual(E.refresh(), 0)                                        # (so none is a problem)
        fill(fetch.CACHE, {os.path.basename(fetch.path_of(e_url(i))): exec_page([('2026-27', 'NYK', 3, 1)]) for i, _, _ in many})
        site = self.serve({BR + '/executives/': (200, exec_index(many))})
        self.assertEqual(E.refresh(), 1)
        self.assertEqual(len(site.asked), 1 + 5)


# ------------------------------------------------------------------ coaches (B83)
OLD_C = {'keefebr01c': [('2025-26', 'WAS', 18, 64), ('2026-27', 'WAS', 3, 9)], 'oldtim01c': [('1990-91', 'BOS', 50, 32)],
         'lastyr01c': [('2025-26', 'UTA', 17, 65)]}
NEW_C = {'keefebr01c': [('2025-26', 'WAS', 18, 64), ('2026-27', 'WAS', 5, 15)], 'oldtim01c': [('1990-91', 'BOS', 50, 32)],
         'lastyr01c': [('2025-26', 'UTA', 17, 65)],
         'caporad01c': [('2026-27', 'WAS', 1, 2)]}
CI_OLD = [('keefebr01c', 'Brian Keefe', 2024, 2027), ('oldtim01c', 'Old Timer', 1991, 1991), ('lastyr01c', 'Last Year', 2020, 2026)]
CI_NEW = CI_OLD + [('caporad01c', 'Adam Caporn', 2027, 2027)]


def c_url(s):
    return f'{BR}/coaches/{s}.html'


def saved_coaches():
    fill(C.CACHE, dict({'index.html': coach_index(CI_OLD)}, **{s + '.html': coach_page(r) for s, r in OLD_C.items()}))


def site_coaches(**over):
    pages = {BR + '/coaches/': (200, coach_index(CI_NEW))}
    pages.update({c_url(s): (200, coach_page(r)) for s, r in NEW_C.items()})
    pages.update(over)
    return pages


class Coaches(Base):
    def test_refresh_brings_the_firing_and_the_new_man(self):
        saved_coaches()
        self.serve(site_coaches())
        self.assertEqual(C.refresh(log=self.log.append), 0)
        rows = {s: C.parse_coach(open(os.path.join(C.CACHE, s + '.html')).read(), s)['rows'] for s in NEW_C}
        self.assertEqual((rows['keefebr01c'][-1]['w'], rows['keefebr01c'][-1]['l']), (5, 15))
        self.assertEqual(rows['caporad01c'][0]['team'], 'WAS')
        self.assertTrue(os.path.exists(os.path.join(C.CACHE + '.before', 'keefebr01c.html')))

    def test_fetch_all_still_never_rereads(self):
        """The one-time crawl is left as it was: it only adds pages (the refresh is the way to read them again)."""
        saved_coaches()
        old = time.time() - 3 * 86400                               # the index is read again after a day; pages never
        os.utime(os.path.join(C.CACHE, 'index.html'), (old, old))
        site = self.serve(site_coaches())
        C.fetch_all(log=self.log.append)
        self.assertNotIn(c_url('keefebr01c'), site.asked)
        self.assertIn(c_url('caporad01c'), site.asked)

    def test_any_failure_leaves_the_cache_as_it_was(self):
        cases = {
            'a page not there': {c_url('oldtim01c'): (500, 'oops')},
            'a short page': {c_url('oldtim01c'): (200, '<html>tiny</html>')},
            'fewer rows': {c_url('keefebr01c'): (200, coach_page(NEW_C['keefebr01c'][1:]))},
            'an index that lost someone': {BR + '/coaches/': (200, coach_index(CI_NEW[1:]))},
        }
        for why, over in cases.items():
            with self.subTest(why):
                self.setUp()
                saved_coaches()
                before = snapshot(C.CACHE)
                self.serve(site_coaches(**over))
                self.assertEqual(C.refresh(log=self.log.append), 1, why)
                self.assertEqual(snapshot(C.CACHE), before, why)

    def test_refused_writes_the_hold_both_jobs_read(self):
        saved_coaches()
        before = snapshot(C.CACHE)
        self.serve(site_coaches(**{c_url('keefebr01c'): (403, 'no')}))
        self.assertEqual(C.refresh(log=self.log.append), 3)
        self.assertEqual(snapshot(C.CACHE), before)
        self.assertTrue(fetch.br_hold())

    def test_active_reads_this_season_and_last_and_anyone_new(self):
        saved_coaches()
        site = self.serve(site_coaches())
        self.assertEqual(C.refresh(active=True, log=self.log.append), 0)
        self.assertEqual(sorted(site.asked), sorted([BR + '/coaches/', c_url('keefebr01c'), c_url('lastyr01c'), c_url('caporad01c')]))

    def test_a_429_on_the_last_page_is_held(self):
        """A 429 counts as a refusal wherever it lands, the last page wanted included: exit 3, the hold written."""
        saved_coaches()
        before = snapshot(C.CACHE)
        self.serve(site_coaches(**{c_url('caporad01c'): (429, 'slow down')}))
        self.assertEqual(C.refresh(log=self.log.append), 3)
        self.assertEqual(snapshot(C.CACHE), before)
        self.assertTrue(fetch.br_hold())

    def test_the_old_fetch_asks_nothing_while_held(self):
        saved_coaches()
        os.remove(os.path.join(C.CACHE, 'oldtim01c.html'))
        fetch.hold_br(429, BR + '/x')
        site = self.serve(site_coaches())
        with self.assertRaises(C.Held):
            C.fetch_all(log=self.log.append)
        self.assertEqual(site.asked, [])

    def test_fetch_teams_never_rereads(self):
        """The one-time crawl of team pages is left as it was; the season in progress's are refresh_teams'."""
        fill(C.CACHE, {'team_WAS_2027.html': 'old', 'team_BOS_2001.html': 'old'})
        site = self.serve({f'{BR}/teams/WAS/2027.html': (200, team_page(('keefebr01c', 'Brian Keefe', 3, 9)))})
        C.fetch_teams(TWO_ON_WAS, log=self.log.append)
        self.assertEqual(site.asked, [])


def team_page(*coaches):
    line = ', '.join(f'<a href="/coaches/{s}.html">{n}</a> ({w}-{l})' for s, n, w, l in coaches)
    return f'<html><body><p><strong>Coach:</strong> {line}</p>{PAD}</body></html>'


TWO = [('2026-27', 'WAS', 3, 9), ('2000-01', 'BOS', 50, 32)]
TWO_ON_WAS = [dict(slug=k, rows=[dict(season=s, team=t, lg='NBA', role='Head Coach', g=w + l) for s, t, w, l in TWO]) for k in 'ab']


class TeamPages(Base):
    """refresh_teams: the season in progress's team pages with two head coaches, all or nothing (B83's other half: the
    module said they were re-pulled when a day old; they never were)."""

    def saved(self):
        fill(C.CACHE, {'team_WAS_2027.html': team_page(('keefebr01c', 'Brian Keefe', 3, 9)),
                       'team_BOS_2001.html': team_page(('a', 'A', 30, 20), ('b', 'B', 20, 12))})

    def test_this_seasons_pages_are_read_again_and_swapped_in(self):
        self.saved()
        new = team_page(('keefebr01c', 'Brian Keefe', 5, 15), ('caporad01c', 'Adam Caporn', 1, 2))
        site = self.serve({f'{BR}/teams/WAS/2027.html': (200, new), f'{BR}/teams/BOS/2001.html': (200, 'never asked')})
        self.assertEqual(C.refresh_teams(TWO_ON_WAS, log=self.log.append), 0)
        self.assertEqual(site.asked, [f'{BR}/teams/WAS/2027.html'])
        self.assertEqual(len(C.parse_team_season(read(os.path.join(C.CACHE, 'team_WAS_2027.html')))), 2)

    def test_a_failure_or_a_refusal_changes_nothing(self):
        for why, (code, body), rc in (('short', (200, '<html></html>'), 1),
                                      ('a coach fewer', (200, team_page()), 1),
                                      ('refused', (429, 'no'), 3)):
            with self.subTest(why):
                self.setUp()
                self.saved()
                before = snapshot(C.CACHE)
                self.serve({f'{BR}/teams/WAS/2027.html': (code, body)})
                self.assertEqual(C.refresh_teams(TWO_ON_WAS, log=self.log.append), rc)
                self.assertEqual(snapshot(C.CACHE), before)
                self.assertEqual(bool(fetch.br_hold()), rc == 3)

    def test_held_asks_nothing(self):
        self.saved()
        fetch.hold_br(403, BR + '/x')
        site = self.serve({})
        self.assertEqual(C.refresh_teams(TWO_ON_WAS, log=self.log.append), 3)
        self.assertEqual(site.asked, [])


class MacLock(unittest.TestCase):
    """page_refresh.br_lock: the same lock as gm/mac_lock.sh, so a refresh never runs beside the GM pull or the
    Contract tab's refresh."""

    def setUp(self):
        self.path = os.environ['WCE_BR_LOCK']
        shutil.rmtree(self.path, ignore_errors=True)

    def test_taken_and_released(self):
        with page_refresh.br_lock('t') as p:
            self.assertTrue(os.path.isdir(p))
            self.assertEqual(int(read(os.path.join(p, 'pid')).split()[0]), os.getpid())
        self.assertFalse(os.path.exists(self.path))

    def test_a_live_holder_refuses(self):
        os.mkdir(self.path)
        write(os.path.join(self.path, 'pid'), f'{os.getppid()} gm-pull 2026-12-09 06:10:00\n')
        with self.assertRaises(page_refresh.Locked):
            with page_refresh.br_lock('t'):
                pass
        self.assertTrue(os.path.isdir(self.path))                   # the other job's lock is left alone
        shutil.rmtree(self.path)

    def test_a_dead_holder_is_taken_over(self):
        import subprocess
        p = subprocess.Popen([sys.executable, '-c', 'pass'])
        p.wait()
        os.mkdir(self.path)
        write(os.path.join(self.path, 'pid'), f'{p.pid} gone 2026-12-09\n')
        with page_refresh.br_lock('t'):
            self.assertEqual(int(read(os.path.join(self.path, 'pid')).split()[0]), os.getpid())

    def test_the_shell_lock_sees_it(self):
        """mac_lock.sh, run while the refresh holds the lock, does not start."""
        import subprocess
        sh = os.path.join(HERE, 'gm', 'mac_lock.sh')
        with page_refresh.br_lock('t'):
            r = subprocess.run(['bash', '-c', f'source "{sh}"; mac_lock test 0'], capture_output=True, text=True,
                               env=dict(os.environ, WCE_BR_LOCK=self.path))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)


class BehindCheck(unittest.TestCase):
    """registry.br_behind: a known move the site has not caught up with is named (Sacramento, Dec 9 2026)."""

    def setUp(self):
        import registry
        self.R = registry
        self.logs = {'2025-26': [dict(team='SAC', date='2026-03-01')],
                     '2026-27': [dict(team='SAC', date=d) for d in ('2026-10-21', '2026-12-02', '2026-12-06')]
                     + [dict(team='WAS', date=d) for d in ('2026-10-21', '2026-11-28', '2026-11-30')]}
        self.moves = ([('2026-12-03', 'SAC', 'woodsmi01c', 'interim', 'u', 'n'), ('2026-12-03', 'SAC', 'chrisdo01c', 'fired', 'u', 'n'),
                       ('2026-11-29', 'WAS', 'keefebr01c', 'fired', 'u', 'n'), ('2026-11-29', 'WAS', 'caporad99c', 'interim', 'u', 'n'),
                       ('2025-01-05', 'SAC', 'someone', 'fired', 'u', 'n')],
                      ('fired', 'mutual'), ('hired', 'interim'))

    def ten(self, *rows):
        return [dict(season='2026-27', team=t, coach=c, first=a, last=b) for t, c, a, b in rows]

    def test_the_site_behind_is_named(self):
        t = self.ten(('SAC', 'chrisdo01c', '2026-10-21', '2026-12-06'), ('WAS', 'keefebr01c', '2026-10-21', '2026-11-28'),
                     ('WAS', 'caporad99c', '2026-11-30', '2026-11-30'))
        got = {(b['team'], b['coach'], b['games_after']) for b in self.R.br_behind(t, self.logs, self.moves)}
        self.assertEqual(got, {('SAC', 'woodsmi01c', 1), ('SAC', 'chrisdo01c', 1)})

    def test_caught_up_is_quiet(self):
        t = self.ten(('SAC', 'chrisdo01c', '2026-10-21', '2026-12-02'), ('SAC', 'woodsmi01c', '2026-12-06', '2026-12-06'),
                     ('WAS', 'keefebr01c', '2026-10-21', '2026-11-28'), ('WAS', 'caporad99c', '2026-11-30', '2026-11-30'))
        self.assertEqual(self.R.br_behind(t, self.logs, self.moves), [])

    def test_no_game_since_the_move_is_quiet(self):
        logs = {'2026-27': [dict(team='SAC', date=d) for d in ('2026-10-21', '2026-12-02')]}
        t = self.ten(('SAC', 'chrisdo01c', '2026-10-21', '2026-12-02'))
        self.assertEqual(self.R.br_behind(t, logs, self.moves), [])

    def test_a_game_on_the_move_date_coached_by_the_new_man_is_quiet(self):
        logs = {'2026-27': [dict(team='SAC', date=d) for d in ('2026-10-21', '2026-12-02', '2026-12-03')]}
        t = self.ten(('SAC', 'chrisdo01c', '2026-10-21', '2026-12-02'), ('SAC', 'woodsmi01c', '2026-12-03', '2026-12-03'))
        self.assertEqual(self.R.br_behind(t, logs, self.moves), [])

    def test_the_sites_team_codes_are_mapped(self):
        """The moves use BRK, CHO and PHO; the registry BKN, CHA and PHX."""
        logs = {'2026-27': [dict(team='BKN', date=d) for d in ('2026-10-21', '2026-12-06')]}
        moves = ([('2026-12-03', 'BRK', 'newguy01c', 'interim', 'u', 'n')], ('fired',), ('hired', 'interim'))
        t = self.ten(('BKN', 'fernajo99c', '2026-10-21', '2026-12-06'))
        self.assertEqual([(b['team'], b['coach']) for b in self.R.br_behind(t, logs, moves)], [('BKN', 'newguy01c')])

    def test_a_departure_announced_before_his_last_game_is_quiet(self):
        """Clifford, Apr 3 2024: said he would leave at the season's end, and coached to it ('transition')."""
        logs = {'2026-27': [dict(team='ORL', date=d) for d in ('2026-10-21', '2027-04-05', '2027-04-12')]}
        moves = ([('2027-04-03', 'ORL', 'cliffst99c', 'transition', 'u', 'n'), ('2027-03-01', 'ORL', 'cliffst99c', 'leave', 'u', 'n')],
                 ('transition', 'leave', 'fired'), ('hired', 'interim'))
        t = self.ten(('ORL', 'cliffst99c', '2026-10-21', '2027-04-12'))
        self.assertEqual(self.R.br_behind(t, logs, moves), [])

    def test_the_real_moves_load(self):
        moves, depart, hire = self.R.known_moves()
        self.assertIn('interim', hire)
        self.assertIn('fired', depart)
        self.assertTrue(any(m[1] == 'SAC' and m[2] == 'woodsmi01c' for m in moves))


class Helpers(unittest.TestCase):
    def test_page_problem(self):
        from page_refresh import page_problem
        good = '<html>' + 'x' * 6000 + '</html>'
        self.assertIsNone(page_problem(good, 5000))
        self.assertIsNone(page_problem(good.encode(), 5000))
        self.assertEqual(page_problem(None, 5000), 'not fetched')
        self.assertIn('bytes', page_problem('<html></html>', 5000))
        self.assertEqual(page_problem('<html>Too Many Requests' + 'x' * 6000 + '</html>', 5000), 'a rate-limit page')
        self.assertIn('cut short', page_problem(good[:-7], 5000))

    def test_season_end_year(self):
        season_end_year = SEASON_END_YEAR
        self.assertEqual(season_end_year(time.strptime('2026-12-09', '%Y-%m-%d')), 2027)
        self.assertEqual(season_end_year(time.strptime('2027-04-01', '%Y-%m-%d')), 2027)
        self.assertEqual(season_end_year(time.strptime('2027-07-01', '%Y-%m-%d')), 2028)



def tearDownModule():
    """Leave nothing behind for another test module in the same run: the environment, the patched season, the folder."""
    page_refresh.season_end_year = SEASON_END_YEAR
    for k, v in _ENV.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    shutil.rmtree(TMP, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
