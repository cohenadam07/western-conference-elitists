"""tests_espn_year.py: GM Savant reads ESPN's transactions across New Year (B625, Dec 30 2026).

    python3 -W ignore pipeline/basketball/gm/tests_espn_year.py

ESPN files transactions by calendar year. The default range ended at a typed 2026, so from Jan 1, 2027 the new year's page
would never have been read, and every new trade would have waited for a second source. No network: the pages are made here."""
import datetime as dt
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import espn_tx  # noqa: E402


def page(url, **_):
    y = int(url.split('season=')[1][:4])
    t = lambda d, x: {'date': d + 'T08:00Z', 'team': {'abbreviation': 'GS', 'displayName': 'Golden State Warriors'}, 'description': x}  # noqa: E731
    lines = {2026: [t('2026-12-30', 'December trade.'), t('2026-12-31', 'On both pages.')], 2027: [t('2026-12-31', 'On both pages.'), t('2027-01-02', 'January trade.')]}
    return 200, json.dumps({'transactions': lines.get(y, [])}).encode()


class Year(unittest.TestCase):
    def test_which_pages_can_change(self):
        self.assertEqual(espn_tx.years('2026-12-30'), [2026])
        self.assertEqual(espn_tx.years('2027-01-02'), [2026, 2027])
        self.assertEqual(espn_tx.years('2027-02-11'), [2027])

    def read_on(self, day):
        """The script as the refresh runs it, with the clock on `day`."""
        class D(dt.date):
            @classmethod
            def today(cls):
                return cls.fromisoformat(day)
        src = open(os.path.join(HERE, 'espn_tx.py')).read()
        with tempfile.TemporaryDirectory() as tmp, mock.patch('fetch.get', page), mock.patch.object(dt, 'date', D), mock.patch.object(sys, 'argv', ['espn_tx.py']):
            exec(compile(src, 'espn_tx.py', 'exec'), {'__name__': '__main__', '__file__': os.path.join(tmp, 'espn_tx.py')})
            return [r['text'] for r in json.load(open(os.path.join(tmp, 'out', 'espn_tx.json')))]

    def test_the_script_reads_the_new_year(self):
        self.assertEqual(self.read_on('2027-01-02'), ['December trade.', 'On both pages.', 'January trade.'])

    def test_and_changes_nothing_before_it(self):
        self.assertEqual(self.read_on('2026-12-30'), ['December trade.', 'On both pages.'])

    def test_the_refresh_asks_for_those_pages(self):
        import gm_update
        import pagefacts
        for day, want in (('2026-12-30', [2026]), ('2027-01-02', [2026, 2027])):
            asked = []
            with mock.patch.object(pagefacts, 'ONLY', True), mock.patch.object(gm_update, 'scoreboard', lambda t: None), \
                    mock.patch.object(gm_update, 'get', lambda u, **k: asked.append(u) or (200, b'{}')), mock.patch.object(gm_update.subprocess, 'run', lambda *a, **k: mock.Mock(stdout='', stderr='', returncode=0)):
                gm_update.refresh_sources(day, False)
            self.assertEqual(asked, [espn_tx.url(y) for y in want])



class Missing(unittest.TestCase):
    """B671: a year ESPN does not give keeps what the last good run read, and says so."""
    def run_on(self, pages, before):
        line = lambda y, i: {'date': f'{y}-07-26', 'team': 'GS', 'team_name': 'Golden State Warriors', 'text': f'{y} line {i}', 'source': espn_tx.url(y)}  # noqa: E731
        asked = []

        def get(url, **_):
            asked.append(int(url.split('season=')[1][:4]))
            c, n = pages[asked[-1]]
            rows = [{'date': f'{asked[-1]}-07-26T07:00Z', 'team': {'abbreviation': 'GS', 'displayName': 'Golden State Warriors'}, 'description': f'{asked[-1]} line {i}'} for i in range(n)]
            return c, json.dumps({'transactions': rows}).encode()
        with tempfile.TemporaryDirectory() as tmp, mock.patch('fetch.get', get), mock.patch('time.sleep'), mock.patch.object(sys, 'argv', ['espn_tx.py', '2001', '2003']), \
                mock.patch('builtins.print') as said:
            os.makedirs(os.path.join(tmp, 'out'))
            f = os.path.join(tmp, 'out', 'espn_tx.json')
            if before:
                json.dump([line(y, i) for y, n in before.items() for i in range(n)], open(f, 'w'))
            exec(compile(open(os.path.join(HERE, 'espn_tx.py')).read(), 'espn_tx.py', 'exec'), {'__name__': '__main__', '__file__': os.path.join(tmp, 'espn_tx.py')})
            got = [r['source'][-15:-11] for r in json.load(open(f))]
        return {y: got.count(str(y)) for y in (2001, 2002, 2003)}, asked, [c.args[0] for c in said.call_args_list if str(c.args[0]).startswith('::warning::')]

    def test_a_page_that_fails_keeps_its_lines(self):
        for code, asks in ((500, 3), (-1, 3), (403, 1)):          # down or slow: asked three times; refused: once
            got, asked, warned = self.run_on({2001: (200, 10), 2002: (code, 0), 2003: (200, 12)}, {2001: 10, 2002: 10, 2003: 10})
            self.assertEqual((got, asked.count(2002), len(warned)), ({2001: 10, 2002: 10, 2003: 12}, asks, 1), code)

    def test_a_page_cut_short_keeps_its_lines(self):
        self.assertEqual(self.run_on({2001: (200, 10), 2002: (200, 0), 2003: (200, 10)}, {2001: 10, 2002: 10, 2003: 10})[0][2002], 10)

    def test_an_older_year_with_nothing_on_file_stops_the_run(self):
        with self.assertRaises(SystemExit):
            self.run_on({2001: (200, 10), 2002: (500, 0), 2003: (200, 10)}, None)

    def test_new_years_day_before_the_page_is_up(self):
        got, _, warned = self.run_on({2001: (200, 10), 2002: (200, 10), 2003: (404, 0)}, {2001: 10, 2002: 10})
        self.assertEqual((got[2003], len(warned)), (0, 1))

    def test_new_years_day_with_the_page_up_and_empty(self):
        """B672: what ESPN really sent on Jan 1, 2027, 03:40 UTC. Every refresh stopped on it."""
        empty = b'{"status":"success","requestedYear":{"year":2027,"displayName":"2027"},"count":0,"pageIndex":0,"pageSize":25,"pageCount":0}'
        with mock.patch.object(espn_tx, 'get', lambda u, **k: (200, empty)):
            self.assertEqual(espn_tx.year(2027), [])
        with mock.patch.object(espn_tx, 'get', lambda u, **k: (200, b'{"status":"success","pageCount":1}')), self.assertRaises(KeyError):
            espn_tx.year(2027)                                 # anything else without a list is still a failure


if __name__ == '__main__':
    unittest.main()
