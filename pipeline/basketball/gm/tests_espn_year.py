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
                    mock.patch.object(gm_update, 'get', lambda u, **k: asked.append(u) or (200, b'{}')), mock.patch.object(gm_update.subprocess, 'run', lambda *a, **k: None):
                gm_update.refresh_sources(day, False)
            self.assertEqual(asked, [espn_tx.url(y) for y in want])


if __name__ == '__main__':
    unittest.main()
