"""
tests_title_now.py: one title chance a team for the season under way, the Value tab's (public/contract-value/own.json), on every GM
Savant page. Adam, Dec 27, 2026: 42% for Boston "does not pass my smell test"; GM Savant said 16% the same day.

    python3 tests_title_now.py [built]      # after titles.py and titles_ref.py; built: the page files too, after build_page.py
"""
import copy, glob, gzip, json, os, sys, unittest

import titlecurve as TC
import team_codes

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, '..', '..', '..', 'public')
OWN = json.load(open(os.path.join(PUB, 'contract-value', 'own.json')))
LIVE = OWN.get('season') == TC.label(TC.NOW_SEASON) and not any(OWN.get(k) for k in ('hold', 'wait')) and OWN.get('left') and TC.NOW_SEASON > TC.LAST_PLAYED
Y = TC.NOW_SEASON


def sample():
    """Thirty teams worked by hand: one at 40% that loses 5 points of chance for each point a game, the others level."""
    ts = [team_codes.canon(t) for t in TC._TODAY_REF['teams']]
    rest = round(0.6 / (len(ts) - 1), 6)
    flat = lambda v, d: [round(v - d * k, 6) for k in range(-4, 18, 2)]
    return {'season': TC.label(Y), 'left': 700, 'from': -4.0, 'step': 2.0,
            'teams': {t: {'odds': 0.4 if t == ts[0] else rest, 'good': 6.0 if t == ts[0] else 0.0, 'without': {'': flat(0.4, 0.02) if t == ts[0] else flat(rest, 0)}} for t in ts}}, ts[0]


class File(unittest.TestCase):
    """What titlecurve.under_way makes of the Value tab's file."""
    def test_by_hand(self):
        d, top = sample()
        got, held = TC.under_way(d)
        self.assertFalse(held)
        u = got[next(t for t in got if team_codes.canon(t) == top)]
        self.assertEqual(u['chance'], 0.4)
        self.assertAlmostEqual(u['x'], 6 - 6 / len(got))                   # against the average team, his own six points in it

    def test_held_back_or_too_early(self):
        """A failed check on the Value tab: no number here either. Before 10 games, or with the schedule done: our own curve."""
        d, _ = sample()
        self.assertEqual(TC.under_way({'season': TC.label(Y), 'hold': 'a check failed'}), (None, True))
        self.assertEqual(TC.under_way({**d, 'wait': 'fewer than 10 games'}), (None, False))
        self.assertEqual(TC.under_way({**d, 'left': 0}), (None, False))
        self.assertEqual(TC.under_way({**d, 'season': TC.label(Y - 1)}), (None, False))
        self.assertEqual(TC.under_way({}), (None, False))

    def test_a_bad_file_stops_the_build(self):
        d, top = sample()
        for wrong in ('team', 'sum', 'grid'):
            x = copy.deepcopy(d)
            if wrong == 'team':
                x['teams'].pop(top)
            elif wrong == 'sum':
                x['teams'][top]['odds'] = 0.6
            else:
                x['teams'][top]['without'][''] = [0.1] * 11
            with self.assertRaises(SystemExit, msg=wrong):
                TC.under_way(x)


@unittest.skipUnless(LIVE, 'the Value tab has no title chance today')
class Now(unittest.TestCase):
    def test_every_team_has_the_value_tabs_chance(self):
        got = {team_codes.canon(t): TC.projected(t, Y, today=True)['chance'] for t in TC._TODAY_REF['teams']}
        self.assertEqual(got, {team_codes.canon(t): v['odds'] for t, v in OWN['teams'].items()})
        self.assertAlmostEqual(sum(got.values()), 1, places=2)

    def test_points_taken_away(self):
        """Two points a game taken from each team, read straight off the file's own column for two."""
        k = round((2 - OWN['from']) / OWN['step'])
        own = {team_codes.canon(t): v for t, v in OWN['teams'].items()}
        for t in TC._TODAY_REF['teams']:
            v = own[team_codes.canon(t)]
            self.assertAlmostEqual(TC.delta_projected(t, Y, 2 * TC.ADJ, today=True)[0], v['odds'] - v['without'][''][k], places=9)

    def test_the_seasons_after_are_the_curves(self):
        self.assertAlmostEqual(sum(TC.projected(t, Y + 1, today=True)['chance'] for t in TC._TODAY_REF['teams']), 1, places=6)


class Built(unittest.TestCase):
    def test_the_pages(self):
        want = {team_codes.canon(t): v['odds'] for t, v in OWN['teams'].items()} if LIVE else {}
        n = 0
        for f in glob.glob(os.path.join(PUB, 'gms', 'g', '*.json.gz')):
            for s in json.loads(gzip.open(f).read())['spells']:
                c = (s.get('title_chances') or {}).get(str(Y))
                if OWN.get('hold'):
                    self.assertIsNone(c, (f, s['team']))
                elif c is not None and LIVE:
                    n += 1
                    self.assertAlmostEqual(c, want[s['team']], places=3, msg=(f, s['team']))
        if LIVE:
            self.assertGreaterEqual(n, 30)


if __name__ == '__main__':
    built = 'built' in sys.argv
    if not built:
        del Built
    unittest.main(argv=sys.argv[:1])
