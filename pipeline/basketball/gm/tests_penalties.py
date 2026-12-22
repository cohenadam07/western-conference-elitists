"""
tests_penalties.py — the league rulings' own grades (penalties.py), on the built state.

    python3 tests_penalties.py      # after grade.py; about 15 seconds
"""
import json, os, unittest

import grade as GR
import penalties as P

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = {p['team']: p for p in P.graded()}
FORFEITS = json.load(open(os.path.join(HERE, 'forfeits.json')))['forfeits']


class Penalties(unittest.TestCase):
    def test_every_pick_is_off_the_books_that_day(self):
        """The two hand files say the same thing, and the ledger did it (so GM Value Added falls by the picks)."""
        rulings = {(r['team'], r['date'], y, o) for r in P.RULINGS for y, o in r['picks']}
        self.assertEqual(rulings, {(f['holder'], f['date'], f['year'], f['original_owner']) for f in FORFEITS})
        for team, day, y, o in rulings:
            if day <= GR.TODAY:
                last = GR.EV[f'pick:{y}:1:{o}'][-1][2]
                self.assertEqual((last['kind'], last['from'], last['date']), ('forfeited', team, day), (y, o))

    def test_picks_second_calculation(self):
        """Each pick again from the pick curve itself: under contract through the fourth season, then never worth more
        than the slot's whole ten seasons, and never less than those four."""
        for p in OUT.values():
            y0 = GR.season_of(p['date'])
            for x in p['picks']:
                by = GR.SN.pick_value(x['year'], 1, x['owner'], p['date'], None)['by_season']
                disc = [v * 1.05 ** (y0 - x['year'] - k) for k, v in enumerate(by, 1)]
                self.assertGreater(x['value'], sum(disc[:4]) - 0.2, x)
                self.assertLess(x['value'], sum(disc), x)

    def test_gm_value_added_loses_the_same_picks(self):
        """What the team held that morning, as GM Value Added counts it (gm5.weighted), was worth the bill's picks."""
        import gm5
        for p in OUT.values():
            y0 = GR.season_of(p['date'])
            for x in p['picks']:
                held = sum(v / 1.05 ** (y - y0) for y, v in gm5.weighted(f"pick:{x['year']}:1:{x['owner']}", p['date'], p['team'])[0])
                self.assertAlmostEqual(held / x['value'], 1, delta=0.03, msg=x)

    def test_the_bill_adds_up(self):
        for p in OUT.values():
            self.assertAlmostEqual(-p['grade'], sum(x['value'] for x in p['picks']) + sum(x['value'] for x in p['dead_cap']), delta=0.2)
            self.assertLess(p['grade'], 0)

    def test_the_league_s_numbers(self):
        """From the announcements: five firsts and $30 million; two firsts, $15 million, and $64 million on the cap."""
        lac = next(r for r in P.RULINGS if r['team'] == 'LAC')
        mil = next(r for r in P.RULINGS if r['team'] == 'MIL')
        self.assertEqual(([y for y, _ in lac['picks']], lac['fine']), ([2029, 2030, 2031, 2032, 2033], 30_000_000))
        self.assertEqual(([y for y, _ in mil['picks']], mil['fine']), ([2031, 2032], 15_000_000))
        self.assertEqual(15_200_000 + sum(v for _, v in mil['dead_cap']), 64_000_000)

    @unittest.skipIf('MIL' not in OUT, 'before the ruling')
    def test_trent_ends_this_season(self):
        """Barred from Milwaukee after 2026-27: his later seasons there count nothing from the ruling on."""
        w = P.CM.on_the_day('player:trentga02', 'MIL', GR.TODAY)
        self.assertGreater(w[2027], 0)
        self.assertEqual([v for y, v in w.items() if y >= 2028 and v], [])
        before = P.CM.on_the_day('player:trentga02', 'MIL', '2026-12-18')
        self.assertGreater(before[2028], 0)


if __name__ == '__main__':
    unittest.main()
