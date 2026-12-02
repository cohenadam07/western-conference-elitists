#!/usr/bin/env python3
"""
Tests for scrape.py's reading of ufcstats.com and its guard on the upcoming cards.

    python3 pipeline/ufc/test_scrape.py        (needs requests and beautifulsoup4, as scrape.py does)

No network: the site is a fake session serving small pages written to match what ufcstats.com
served on Dec 2 2026 (and, for the old markups, what scrape.py read before). The guard tests
replay the Dec 1 2026 run, which read a challenge page as "no upcoming cards" and overwrote the
Nov 24 list of three.
"""
import hashlib, json, os, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scrape  # noqa: E402
from bs4 import BeautifulSoup  # noqa: E402


# ------------------------------------------------------------------ pages
def challenge_page(target_js):
    return ('<!doctype html><html><head><title>Loading…</title></head><body><p>Checking your browser…</p>'
            '<script>(function(){function sha256(m){return m}\n'
            f'var nonce="6ae22108eb2550f8",\n    {target_js};\n'
            'xhr.open(\'POST\',"/__c",true);})();</script></body></html>')

NEW_CHALLENGE = challenge_page('target="00"')                                  # Dec 2026
OLD_CHALLENGE = challenge_page('target=new Array(3+1).join("0")')              # until late Nov 2026
ODD_CHALLENGE = challenge_page('target=difficulty(2)')                         # one we have not seen

def fight_row(attr, fid, a, b, wc):
    return (f'<tr class="b-fight-details__table-row b-fight-details__table-row__hover" {attr}="{fid}">'
            '<td>win</td>'
            f'<td><p><a href="/fighter-details/{a[0]}">{a[1]}</a></p><p><a href="/fighter-details/{b[0]}">{b[1]}</a></p></td>'
            '<td></td><td></td><td></td><td></td>'
            f'<td><p>{wc}</p></td></tr>')

def event_html(attr, prefix=''):
    rows = (fight_row(attr, f'{prefix}/fight-details/1f70326f4341ebfe', ('009341ed974bad72', 'Jiri Prochazka'), ('b4b496ec2197ee3e', 'Navajo Stirling'), 'Light Heavyweight')
            + fight_row(attr, f'{prefix}/fight-details/31241b65fa0fe5a4', ('aaaaaaaaaaaaaaaa', 'A One'), ('bbbbbbbbbbbbbbbb', 'B Two'), 'Lightweight'))
    return ('<html><span class="b-content__title-highlight">UFC Fight Night: Adesanya vs. Magomedov</span>'
            '<ul><li class="b-list__box-list-item">Date: December 05, 2026</li>'
            '<li class="b-list__box-list-item">Location: Riyadh, Riyadh, Saudi Arabia</li></ul>'
            f'<table><tbody>{rows}</tbody></table></html>')

def round_cells():
    return '<td><p>Jiri Prochazka</p><p>Navajo Stirling</p></td>' + ''.join(
        f'<td><p>{x}</p><p>{y}</p></td>' for x, y in
        [('0', '1'), ('11 of 25', '26 of 51'), ('44%', '50%'), ('11 of 25', '27 of 53'), ('0 of 0', '0 of 0'),
         ('---', '---'), ('0', '0'), ('0', '0'), ('0:18', '0:00')])

NEW_ROUNDS = ('<table class="b-fight-details__table js-fight-table"><thead><tr><th>Fighter</th><th>KD</th></tr></thead>'
              + ''.join(f'<tbody class="b-fight-details__table-row_type_head"><tr><th colspan="10">Round {r}</th></tr></tbody>'
                        f'<tbody><tr class="b-fight-details__table-row">{round_cells()}</tr></tbody>' for r in (1, 2))
              + '</table>')
OLD_ROUNDS = ('<table><thead><tr><th>Fighter</th></tr></thead><tbody>'
              + ''.join(f'<thead><tr><th colspan="10">Round {r}</th></tr></thead><tr>{round_cells()}</tr>' for r in (1, 2))
              + '</tbody></table>')


class Resp:
    def __init__(self, status, text='', url=''):
        self.status_code, self.text, self.url = status, text, url


class FakeSite:
    """A requests.Session stand-in: GETs answered from a script, POSTs recorded."""
    def __init__(self, gets, post_status=204):
        self.gets, self.post_status, self.got, self.posts = list(gets), post_status, [], []
        self.headers = {}

    def get(self, url, timeout=None):
        self.got.append(url)
        return self.gets.pop(0)

    def post(self, url, data=None, timeout=None, allow_redirects=True):
        self.posts.append((url, data, allow_redirects))
        return Resp(self.post_status)


def session(*gets, post_status=204):
    s = scrape.Session()
    s.s = FakeSite(gets, post_status)
    return s

PAGE = 'https://www.ufcstats.com:443/statistics/events/upcoming?page=all'


# ------------------------------------------------------------------ the challenge
class Challenge(unittest.TestCase):
    def test_reads_both_markups(self):
        self.assertEqual(scrape.challenge(NEW_CHALLENGE), ('6ae22108eb2550f8', '00'))
        self.assertEqual(scrape.challenge(OLD_CHALLENGE), ('6ae22108eb2550f8', '000'))
        self.assertIsNone(scrape.challenge(ODD_CHALLENGE))

    def test_answer_meets_the_target(self):
        n = scrape.pow_answer('6ae22108eb2550f8', '00')
        self.assertTrue(hashlib.sha256(f'6ae22108eb2550f8:{n}'.encode()).hexdigest().startswith('00'))

    def test_answers_and_returns_the_real_page(self):
        s = session(Resp(200, NEW_CHALLENGE, PAGE), Resp(200, '<table>events</table>', PAGE))
        self.assertEqual(s.get('http://ufcstats.com/statistics/events/upcoming?page=all'), '<table>events</table>')
        (url, data, redirects), = s.s.posts
        # posted to the page's own origin, not to http://ufcstats.com (a redirect would make it a GET)
        self.assertEqual(url, 'https://www.ufcstats.com:443/__c')
        self.assertFalse(redirects)
        self.assertEqual(data['nonce'], '6ae22108eb2550f8')

    def test_an_unknown_challenge_is_an_error_not_a_page(self):
        # Dec 1 2026: the challenge page went to the parsers as if it were the event list
        s = session(Resp(200, ODD_CHALLENGE, PAGE))
        with self.assertRaisesRegex(RuntimeError, 'markup this scraper does not know'):
            s.get('http://ufcstats.com/statistics/events/upcoming?page=all')

    def test_a_challenge_that_keeps_coming_back_is_an_error(self):
        s = session(*[Resp(200, NEW_CHALLENGE, PAGE)] * 4)
        with self.assertRaisesRegex(RuntimeError, 'still the challenge page'):
            s.get('http://ufcstats.com/x')
        self.assertEqual(len(s.s.posts), 2)

    def test_a_refused_answer_is_an_error(self):
        s = session(Resp(200, NEW_CHALLENGE, PAGE), post_status=400)
        with self.assertRaisesRegex(RuntimeError, 'refused'):
            s.get('http://ufcstats.com/x')


class Blocks(unittest.TestCase):
    """A 403 or 429 stops at once: one request, no retry, no workaround."""
    def test_403_and_429_stop_without_retrying(self):
        for code in (403, 429):
            s = session(Resp(code), Resp(200, 'never reached'))
            with mock.patch.object(scrape.time, 'sleep') as slept:
                with self.assertRaises(scrape.Blocked):
                    s.get('http://ufcstats.com/x')
            self.assertEqual(len(s.s.got), 1, code)
            slept.assert_not_called()

    def test_a_403_on_the_answer_is_a_block(self):
        s = session(Resp(200, NEW_CHALLENGE, PAGE), post_status=403)
        with self.assertRaises(scrape.Blocked):
            s.get('http://ufcstats.com/x')

    def test_a_server_error_is_retried(self):
        s = session(Resp(503), Resp(200, 'ok', PAGE))
        with mock.patch.object(scrape.time, 'sleep'):
            self.assertEqual(s.get('http://ufcstats.com/x'), 'ok')


# ------------------------------------------------------------------ pages
class Pages(unittest.TestCase):
    def event(self, html):
        with mock.patch.object(scrape, 'S', mock.Mock(get=lambda url: html)):
            return scrape.event_page('a1bf037613180253')

    def test_event_rows_with_data_href_and_data_link(self):
        for html in (event_html('data-href'), event_html('data-link', 'http://ufcstats.com')):
            ev = self.event(html)
            self.assertEqual(ev['fights'], ['1f70326f4341ebfe', '31241b65fa0fe5a4'])
            self.assertEqual(ev['date'], '2026-12-05')
            self.assertEqual(ev['location'], 'Riyadh, Riyadh, Saudi Arabia')
            self.assertEqual(ev['bouts'][0]['f'], [{'id': '009341ed974bad72', 'name': 'Jiri Prochazka'},
                                                   {'id': 'b4b496ec2197ee3e', 'name': 'Navajo Stirling'}])
            self.assertEqual(ev['bouts'][0]['wc'], 'Light Heavyweight')

    def test_rounds_in_both_markups(self):
        for html in (NEW_ROUNDS, OLD_ROUNDS):
            rounds = scrape._rounds(BeautifulSoup(html, 'html.parser').table, 'tot')
            self.assertEqual([r for r, _ in rounds], [1, 2])
            self.assertEqual(rounds[0][1][1]['kd'], 1)
            self.assertEqual((rounds[0][1][0]['ss'], rounds[0][1][0]['ssa']), (11, 25))

    def test_pages_without_fights_most_fail_a_stray_is_dropped(self):
        with self.assertRaisesRegex(RuntimeError, 'markup has changed'):
            scrape.drop_unparsed({'a': {'fights': []}, 'b': {'fights': []}, 'c': {'fights': ['x']}}, 'events', scrape.NO_FIGHTS, 'listed no fights')
        got = {'a': {'fights': []}, 'b': {'fights': ['x']}, 'c': {'fights': ['y']}}
        scrape.drop_unparsed(got, 'events', scrape.NO_FIGHTS, 'listed no fights')
        self.assertEqual(sorted(got), ['b', 'c'])

    def test_fights_with_stats_but_no_rounds(self):
        ok = {'stats': True, 'f': [{'rounds': [{'r': 1}]}, {'rounds': [{'r': 1}]}]}
        bad = {'stats': True, 'f': [{'rounds': []}, {'rounds': []}]}
        none = {'stats': False, 'f': [{}, {}]}
        with self.assertRaises(RuntimeError):
            scrape.drop_unparsed({'a': bad, 'b': bad, 'c': ok}, 'fights', scrape.NO_ROUNDS, 'had stats but no rounds')
        got = {'a': bad, 'b': ok, 'c': none}
        scrape.drop_unparsed(got, 'fights', scrape.NO_ROUNDS, 'had stats but no rounds')
        self.assertEqual(sorted(got), ['b', 'c'])

    def test_an_events_index_far_shorter_than_the_store_fails_the_run(self):
        store = {f'{i:016x}': {'id': f'{i:016x}', 'date': '2020-01-01', 'fights': []} for i in range(10)}
        with mock.patch.object(scrape, 'load', lambda name: dict(store) if name == 'events' else {}), \
             mock.patch.object(scrape, 'event_list', lambda upcoming=False: []), \
             mock.patch.object(scrape, 'save') as saved, \
             mock.patch.object(sys, 'argv', ['scrape.py']):
            with self.assertRaisesRegex(RuntimeError, 'events index listed 0'):
                scrape.main()
        saved.assert_not_called()


# ------------------------------------------------------------------ the upcoming guard
def card(cid, date, bouts=2, name=None):
    return {'id': cid, 'name': name or f'Card {cid}', 'date': date, 'location': 'Somewhere',
            'bouts': [{'id': f'{cid}{i}', 'f': [], 'wc': 'Lightweight'} for i in range(bouts)]}

# what was on main before the Dec 1 2026 run
NOV24 = {'generated': '2026-11-24T00:39Z', 'cards': [
    card('a1', '2026-12-05', 12, 'UFC Fight Night: Adesanya vs. Magomedov'),
    card('b2', '2026-12-12', 6, 'UFC 335: Oliveira vs. Lopes'),
    card('c3', '2027-01-16', 13, 'UFC Fight Night: Rodriguez vs. Garcia')]}
DEC1, NOW = '2026-12-01', '2026-12-01T03:40Z'


class UpcomingGuard(unittest.TestCase):
    def test_the_dec_1_run_keeps_the_nov_24_list(self):
        doc = scrape.upcoming_doc([], NOV24, NOW, DEC1)
        self.assertTrue(doc['stale'])
        self.assertEqual([c['date'] for c in doc['cards']], ['2026-12-05', '2026-12-12', '2027-01-16'])
        self.assertEqual(doc['confirmed'], '2026-11-24T00:39Z')
        self.assertEqual(doc['generated'], '2026-11-24T00:39Z')     # "listed as of" stays true downstream
        self.assertEqual(doc['checked'], NOW)
        self.assertEqual(doc['reason'], 'no upcoming cards were read')

    def test_a_good_read_replaces_the_list(self):
        new = NOV24['cards'][1:] + [card('d4', '2027-01-23')]
        doc = scrape.upcoming_doc(new, NOV24, '2026-12-07T13:00Z', '2026-12-07')
        self.assertEqual(doc, {'generated': '2026-12-07T13:00Z', 'confirmed': '2026-12-07T13:00Z', 'cards': new})

    def test_cards_already_fought_are_not_missed_and_not_kept(self):
        # Dec 7: the Dec 5 card has happened, so a read of two is the whole list
        self.assertIsNone(scrape.judge_upcoming(NOV24['cards'][1:], NOV24, '2026-12-07'))
        doc = scrape.upcoming_doc([], NOV24, '2026-12-07T13:00Z', '2026-12-07')
        self.assertEqual([c['id'] for c in doc['cards']], ['b2', 'c3'])

    def test_a_short_read_is_refused_one_cancellation_is_not(self):
        self.assertEqual(scrape.judge_upcoming(NOV24['cards'][:1], NOV24, DEC1),
                         '1 card(s) read where the last good list still has 3 to come')
        self.assertIsNone(scrape.judge_upcoming(NOV24['cards'][:2], NOV24, DEC1))

    def test_cards_without_bouts_are_refused(self):
        self.assertEqual(scrape.judge_upcoming([card('a1', '2026-12-05', 0), card('b2', '2026-12-12', 0)], NOV24, DEC1),
                         '2 card(s) read, none with a bout')
        emptied = [card('a1', '2026-12-05', 0, 'UFC Fight Night: Adesanya vs. Magomedov')] + NOV24['cards'][1:]
        self.assertEqual(scrape.judge_upcoming(emptied, NOV24, DEC1), 'UFC Fight Night: Adesanya vs. Magomedov lost all its bouts')
        # a card that is new to the list may be announced before its bouts
        self.assertIsNone(scrape.judge_upcoming(NOV24['cards'] + [card('d4', '2027-01-23', 0)], NOV24, DEC1))

    def test_a_failed_or_blocked_read_keeps_the_list(self):
        doc = scrape.upcoming_doc(None, NOV24, NOW, DEC1, error='http://ufcstats.com/x: HTTP 429')
        self.assertTrue(doc['stale'])
        self.assertEqual(len(doc['cards']), 3)
        self.assertEqual(doc['reason'], 'ufcstats.com could not be read (http://ufcstats.com/x: HTTP 429)')

    def test_stale_twice_keeps_the_first_confirmation_and_recovers_clean(self):
        once = scrape.upcoming_doc([], NOV24, NOW, DEC1)
        twice = scrape.upcoming_doc([], once, '2026-12-02T13:00Z', '2026-12-02')
        self.assertEqual((twice['confirmed'], twice['generated'], twice['checked']), ('2026-11-24T00:39Z', '2026-11-24T00:39Z', '2026-12-02T13:00Z'))
        back = scrape.upcoming_doc(NOV24['cards'], twice, '2026-12-03T13:00Z', '2026-12-03')
        self.assertNotIn('stale', back)
        self.assertEqual(back['confirmed'], '2026-12-03T13:00Z')

    def test_no_previous_list(self):
        doc = scrape.upcoming_doc([], None, NOW, DEC1)
        self.assertEqual((doc['stale'], doc['cards'], doc['confirmed']), (True, [], None))


# upcoming() reads today's date itself, so the file tests use cards that stay in the future
LATER = {'generated': '2026-11-24T00:39Z', 'cards': [card('a1', '2099-12-05'), card('b2', '2099-12-12'), card('c3', '2100-01-16')]}


class UpcomingFile(unittest.TestCase):
    """upcoming() against a real file: what the Dec 1 run would have written, and the other cases."""
    def run_upcoming(self, prev, read):
        with tempfile.TemporaryDirectory() as raw:
            path = os.path.join(raw, 'upcoming.json')
            if prev is not None:
                with open(path, 'w') as fh:
                    json.dump(prev, fh)
            with mock.patch.object(scrape, 'RAW', raw), mock.patch.object(scrape, 'read_upcoming', read):
                scrape.upcoming()
            with open(path) as fh:
                return json.load(fh)

    def test_empty_read_leaves_the_cards_in_place(self):
        doc = self.run_upcoming(LATER, lambda: [])
        self.assertTrue(doc['stale'])
        self.assertEqual(doc['cards'], LATER['cards'])
        self.assertEqual(doc['confirmed'], '2026-11-24T00:39Z')

    def test_a_block_leaves_the_cards_in_place(self):
        def blocked():
            raise scrape.Blocked('http://ufcstats.com/statistics/events/upcoming?page=all: HTTP 403')
        doc = self.run_upcoming(LATER, blocked)
        self.assertTrue(doc['stale'])
        self.assertIn('HTTP 403', doc['reason'])

    def test_a_good_read_is_written(self):
        new = [card('d4', '2099-12-05'), card('e5', '2099-12-12'), card('f6', '2100-01-16')]
        doc = self.run_upcoming(LATER, lambda: new)
        self.assertNotIn('stale', doc)
        self.assertEqual(doc['cards'], new)

    def test_read_upcoming_takes_three_and_fails_on_any_card(self):
        listed = [{'id': f'{i:016x}', 'name': f'E{i}', 'date': f'2027-0{i + 1}-01', 'location': ''} for i in range(5)]
        pages = {e['id']: {'date': e['date'], 'location': 'L', 'bouts': [{'id': 'x', 'f': [], 'wc': ''}]} for e in listed}
        with mock.patch.object(scrape, 'event_list', lambda upcoming=False: listed), \
             mock.patch.object(scrape, 'event_page', lambda eid: pages[eid]):
            self.assertEqual([c['name'] for c in scrape.read_upcoming()], ['E0', 'E1', 'E2'])

        def flaky(eid):
            if eid == listed[1]['id']:
                raise RuntimeError('timeout')
            return pages[eid]
        with mock.patch.object(scrape, 'event_list', lambda upcoming=False: listed), \
             mock.patch.object(scrape, 'event_page', flaky):
            with self.assertRaises(RuntimeError):     # a card silently skipped would be a short list
                scrape.read_upcoming()


if __name__ == '__main__':
    unittest.main(verbosity=1)
