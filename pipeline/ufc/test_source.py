#!/usr/bin/env python3
"""UFC Savant's sources (Dec 10 2026): cards from ESPN, a stop at any bot check, the freshness alarm. Offline.

    python3 pipeline/ufc/test_source.py        (the UFC refresh runs it before it fetches anything)

The rule these hold: WCE never answers or gets around a site's bot check, and never presents itself as a browser.
"""
import ast, glob, gzip, json, os, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import espn       # noqa: E402
import freshness  # noqa: E402
import headshots  # noqa: E402
import scrape     # noqa: E402

NOW = datetime(2026, 12, 10, 17, 0, tzinfo=timezone.utc)
CORE = espn.CORE


def fake_espn(events, athletes):
    """A fetch that answers from dicts, the way sports.core.api.espn.com shapes its replies."""
    pages = {f'{CORE}/events': {'items': [{'$ref': f'{CORE}/events/{e["id"]}?lang=en'} for e in events]}}
    for e in events:
        pages[f'{CORE}/events/{e["id"]}'] = e
    for aid, a in athletes.items():
        pages[f'https://sports.core.api.espn.com/v2/sports/mma/athletes/{aid}'] = a
    calls = []

    def fetch(url):
        calls.append(url)
        return pages[url.replace('http://', 'https://').split('?')[0]]
    fetch.calls = calls
    return fetch


def bout(cid, n, wc, a, b):
    ref = lambda x: {'$ref': f'http://sports.core.api.espn.com/v2/sports/mma/athletes/{x}?lang=en'}
    return {'id': cid, 'matchNumber': n, 'type': {'text': wc},
            'venue': {'address': {'city': 'Las Vegas', 'state': 'NV'}},
            'competitors': [{'id': a, 'order': 1, 'athlete': ref(a)}, {'id': b, 'order': 2, 'athlete': ref(b)}]}


EVENTS = [
    {'id': '1', 'name': 'UFC Fight Night: Past vs. Card', 'date': '2026-12-05T15:00Z', 'competitions': [bout('11', 1, 'Middleweight', 'a1', 'a2')]},
    {'id': '2', 'name': 'UFC 335: Oliveira vs. Lopes', 'date': '2026-12-12T22:00Z',
     'competitions': [bout('22', 2, 'Heavyweight', 'a3', 'a4'), bout('21', 1, 'Lightweight', 'a5', 'a6')]},
]
ATHLETES = {'a1': {'id': 'a1', 'fullName': 'Israel Adesanya'}, 'a2': {'id': 'a2', 'fullName': 'Roman Kopylov'},
            'a3': {'id': 'a3', 'fullName': 'Alex Pereira'}, 'a4': {'id': 'a4', 'fullName': 'Sergei Pavlovich'},
            'a5': {'id': 'a5', 'fullName': 'Charles Oliveira'}, 'a6': {'id': 'a6', 'fullName': 'Bruno Silva'}}
NAMES = {'alex pereira': ['e5549c82bfb5582d'], 'charles oliveira': ['07225ba28ae309b6'],
         'bruno silva': ['aaaa000000000001', 'aaaa000000000002']}       # two fighters by that name on file


class Cards(unittest.TestCase):
    def test_a_future_card_when_espn_lists_one(self):
        cs, last = espn.cards(now=NOW, fetch=fake_espn(EVENTS, ATHLETES), names=NAMES)
        self.assertGreaterEqual(len(cs), 1)
        self.assertTrue(all(c['date'] >= '2026-12-10' for c in cs))
        self.assertEqual(cs[0]['name'], 'UFC 335: Oliveira vs. Lopes')
        self.assertEqual(cs[0]['location'], 'Las Vegas, NV')
        self.assertEqual(last, {'id': 'espn:1', 'name': 'UFC Fight Night: Past vs. Card', 'date': '2026-12-05'})

    def test_main_event_first_and_names_resolved_only_when_unique(self):
        cs, _ = espn.cards(now=NOW, fetch=fake_espn(EVENTS, ATHLETES), names=NAMES)
        main, co = cs[0]['bouts']
        self.assertEqual(main['wc'], 'Lightweight')
        self.assertEqual([f['name'] for f in main['f']], ['Charles Oliveira', 'Bruno Silva'])
        self.assertEqual(main['f'][0]['id'], '07225ba28ae309b6')
        self.assertIsNone(main['f'][1]['id'])                       # two Bruno Silvas: no guess
        self.assertEqual(co['f'][0]['id'], 'e5549c82bfb5582d')
        self.assertIsNone(co['f'][1]['id'])                         # not on file: listed by name only

    def test_no_future_card_listed_means_none(self):
        cs, last = espn.cards(now=NOW, fetch=fake_espn(EVENTS[:1], ATHLETES), names=NAMES)
        self.assertEqual(cs, [])
        self.assertEqual(last['date'], '2026-12-05')

    def test_a_failed_read_keeps_the_last_good_list_marked_stale(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'upcoming.json')
            good = espn.write_upcoming(p, got=espn.cards(now=NOW, fetch=fake_espn(EVENTS, ATHLETES), names=NAMES), now=NOW)
            self.assertFalse(good['stale'])
            kept = espn.write_upcoming(p, error='source blocked: HTTP 403', now=NOW + timedelta(days=2))
            self.assertTrue(kept['stale'])
            self.assertEqual(kept['cards'], good['cards'])
            self.assertEqual(kept['confirmed'], good['confirmed'])
            self.assertEqual(kept['reason'], 'source blocked: HTTP 403')

    def test_the_accents_and_punctuation_do_not_matter(self):
        self.assertEqual(espn.norm('Jiří Procházka'), espn.norm('Jiri Prochazka'))
        self.assertEqual(espn.norm("Ma'Ra-Kai"), espn.norm('Ma Ra Kai'))


class Response:
    def __init__(self, status, text, kind='text/html'):
        self.status_code, self.text, self.headers = status, text, {'content-type': kind}

    def json(self):
        return json.loads(self.text)


CHALLENGE = '<html><title>Checking your browser…</title><script>var nonce="9f2c",target=new Array(4+1)</script>'


def no_post(*a, **k):
    raise AssertionError(f'a POST was made: {a}')


class NeverAnswerABotCheck(unittest.TestCase):
    def test_ufcstats_challenge_stops_without_a_post(self):
        with mock.patch('requests.Session.get', return_value=Response(200, CHALLENGE)), \
             mock.patch('requests.Session.post', side_effect=no_post), mock.patch('requests.post', side_effect=no_post):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.Session().get('http://ufcstats.com/statistics/events/completed?page=all')

    def test_a_403_stops_too(self):
        with mock.patch('requests.Session.get', return_value=Response(403, 'Access Denied')):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.Session().get('http://ufcstats.com/event-details/x')

    def test_espn_block_or_html_stops(self):
        for r in (Response(403, '<HTML>Access Denied</HTML>'), Response(200, CHALLENGE), Response(429, '')):
            with mock.patch('requests.get', return_value=r), mock.patch('requests.post', side_effect=no_post):
                with self.assertRaises(espn.SourceBlocked):
                    espn.get_json(f'{CORE}/events')

    def test_a_block_stops_the_whole_map(self):
        seen = []

        def fn(k):
            seen.append(k)
            raise scrape.SourceBlocked('bot check')
        with mock.patch.object(scrape, 'WORKERS', 1):
            with self.assertRaises(scrape.SourceBlocked):
                scrape.pmap(fn, [str(i) for i in range(50)], 'events')
        self.assertLess(len(seen), 50)

    def test_a_blocked_run_writes_the_status_and_still_reads_the_cards(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'UFC_SOURCE_STATUS': os.path.join(d, 's.json')}), \
             mock.patch.object(scrape, 'event_list', side_effect=scrape.SourceBlocked('http://ufcstats.com/...: HTTP 200, a bot check')), \
             mock.patch.object(scrape, 'load', return_value={}), mock.patch.object(sys, 'argv', ['scrape.py']), \
             mock.patch('espn.main') as cards:
            scrape.main()
            st = json.load(open(os.path.join(d, 's.json')))
            self.assertTrue(st['blocked'])
            self.assertIn('bot check', st['reason'])
            cards.assert_called_once_with(['cards'])

    def test_no_code_path_posts_or_solves(self):
        """No POST, no proof-of-work hashing, no challenge endpoint, in any UFC source file."""
        for f in sorted(glob.glob(os.path.join(HERE, '*.py'))):
            if os.path.basename(f).startswith('test_'):
                continue
            tree = ast.parse(open(f).read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute):
                    self.assertNotIn(node.attr, ('post', 'solve'), f'{os.path.basename(f)}:{node.lineno}')
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    mods = [a.name for a in node.names] + [getattr(node, 'module', None) or '']
                    self.assertNotIn('hashlib', mods, os.path.basename(f))
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotIn('/__c', node.value, f'{os.path.basename(f)}:{node.lineno}')
                    self.assertNotIn('Mozilla', node.value, f'{os.path.basename(f)}:{node.lineno}: a browser\'s name')

    def test_we_say_who_we_are(self):
        for ua in (scrape.UA, espn.UA, headshots.S.headers['User-Agent']):
            self.assertIn('WCE', ua)
            for browser in ('Mozilla', 'Chrome', 'Safari', 'AppleWebKit', 'Gecko'):
                self.assertNotIn(browser, ua)
        with mock.patch('requests.get', return_value=Response(200, '{}', 'application/json')) as g, \
             mock.patch.object(espn, 'PAUSE', 0):
            espn.get_json(f'{CORE}/events')
            self.assertEqual(g.call_args.kwargs['headers']['User-Agent'], espn.UA)


class Headshots(unittest.TestCase):
    def run_with(self, response, have):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'headshots.json')
            json.dump(have, open(path, 'w'))
            fighters = {f'p{i}': {'name': f'Fighter {i}'} for i in range(6)}
            with mock.patch.object(headshots, 'PATH', path), mock.patch.object(sys, 'argv', ['headshots.py']), \
                 mock.patch.object(headshots, 'load', side_effect=lambda n: fighters if n == 'fighters' else {}), \
                 mock.patch.object(headshots.S, 'get', return_value=response), mock.patch('requests.post', side_effect=no_post):
                headshots.main()
            return json.load(open(path))

    def test_a_refusal_stops_and_records_nothing(self):
        got = self.run_with(Response(403, '<HTML>Access Denied</HTML>'), {'old': '123'})
        self.assertEqual(got, {'old': '123'})          # not six fighters marked "no headshot"

    def test_a_server_error_is_asked_again_next_run(self):
        self.assertEqual(self.run_with(Response(500, ''), {}), {})


class Freshness(unittest.TestCase):
    up = {'confirmed': '2026-12-10T13:00Z', 'espn_last_event': {'name': 'UFC Fight Night: Adesanya vs Kopylov', 'date': '2026-12-05'}}

    def test_a_card_five_days_old_not_on_file_is_red(self):
        ok, msg = freshness.judge('2026-11-21', self.up, NOW)
        self.assertFalse(ok)
        self.assertIn('Adesanya vs Kopylov', msg)

    def test_on_file_is_green(self):
        self.assertTrue(freshness.judge('2026-12-05', self.up, NOW)[0])
        self.assertTrue(freshness.judge('2026-12-06', self.up, NOW)[0])     # ufcstats' local date can be a day on

    def test_inside_four_days_is_green(self):
        self.assertTrue(freshness.judge('2026-11-21', self.up, datetime(2026, 12, 8, 12, tzinfo=timezone.utc))[0])

    def test_espn_not_read_for_eight_days_is_red(self):
        ok, msg = freshness.judge('2026-12-05', dict(self.up, confirmed='2026-12-01T13:00Z'), NOW)
        self.assertFalse(ok)
        self.assertIn('ESPN last read', msg)

    def test_never_read_is_red(self):
        self.assertFalse(freshness.judge('2026-12-05', {'cards': []}, NOW)[0])

    def test_the_committed_files_parse(self):
        on_file = freshness.newest_on_file(os.path.join(HERE, 'raw', 'events.jsonl.gz'))
        self.assertRegex(on_file, r'^\d{4}-\d\d-\d\d$')


if __name__ == '__main__':
    unittest.main(verbosity=1)
