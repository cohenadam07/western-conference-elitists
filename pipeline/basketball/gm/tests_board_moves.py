"""tests_board_moves.py: the best and worst move named under every GM on the front page, worked out a second time.

whatif.views picks them from the build's own objects. This starts from the other end: the decision log each GM's page
publishes, his share of each, and the day's grades (out/day_grades.json). Nothing here imports the build.

    python3 tests_board_moves.py [public folder]        # after build_page.py
"""
import collections, datetime as dt, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(sys.argv.pop(1) if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]) else os.path.join(HERE, '..', '..', '..', 'public'), 'gms')
VIEWS = ('turned_out', 'at_time', 'both')


def load(name):
    p = os.path.join(PUB, name)
    return json.load(gzip.open(p + '.gz', 'rt') if os.path.exists(p + '.gz') else open(p))


DAY = json.load(open(os.path.join(HERE, 'out', 'day_grades.json')))['grades']
INDEX = load('index.json')
LAM = INDEX['meta']['titles']['lambda']
ROWS = INDEX['boards']['all']
gap = lambda a, b: abs((dt.date.fromisoformat(a) - dt.date.fromisoformat(b)).days)


def log(row):
    """The moves of one job, from the page's own log (two jobs with one team are told apart by the What if tab's list)."""
    have = {(m['d'], m['t'], m.get('f') or m['l']) for m in sheet(row)['moves']}
    card = load(f"g/{row['file']}.json")
    s = next(s for s in card['spells'] if s['team'] == row['team'] and s['start'] == row['start'])
    return s, [d for d in card['decisions'] if d['team'] == row['team'] and (d['date'], d['type'], d['label']) in have]


def sheet(row):
    """The move list the What if tab uses for the same job."""
    jobs = load(f"whatif/{row['file']}.json")['jobs']
    return next(j for k, j in jobs.items() if k.split('|')[0] == row['team'] and k.split('|')[1] == row['start'])


def on_the_day(moves):
    """{decision: wins on the day, in points with titles at the ranking's rate, by his share}. A man drafted for him in a trade
    goes with the trade; a pick's own first contract goes with the pick, so it is left out."""
    trades = [d for d in moves if d['type'] in ('trade', 'sign-and-trade')]
    who = lambda d: d['label'].removeprefix('Drafted ').rsplit(' at No. ', 1)[0]
    out, blind, went = collections.Counter(), set(), {}
    for d in moves:
        g = DAY.get(d['id'])
        if not g:
            continue
        home = d['id']
        if d['type'] == 'draft':
            home = next((t['id'] for t in trades if gap(t['date'], d['date']) <= 45 and any(a.get('kind') == 'player' and who(d) == a.get('label') for a in t['in'])), home)
        went[d['id']] = home
        if g[0] is None:
            blind.add(home)
        else:
            out[home] += d['weight'] * (g[0] + LAM * g[1])
    return out, blind, went


class BoardMoves(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.jobs = [(r, *log(r), sheet(r)) for r in ROWS]

    def test_every_job_names_its_moves_in_every_view(self):
        self.assertGreater(len(self.jobs), 250)
        for r, s, moves, w in self.jobs:
            self.assertEqual(set(r['moves']), set(VIEWS), r['name'])
            have = {m['l'] for m in w['moves']}
            for v in VIEWS:
                best, worst = r['moves'][v]
                for x in (best, worst):
                    self.assertTrue(x is None or x in have, f"{r['name']}, {v}: {x} is not a move of his")
                self.assertTrue(best is None or best != worst, f"{r['name']}, {v}: one move is both")
        full = [r for r in ROWS if all(all(r['moves'][v]) for v in VIEWS)]
        self.assertGreater(len(full), .7 * len(ROWS))

    def test_how_it_aged_is_the_top_of_his_page(self):
        for r, s, moves, w in self.jobs:
            for x, side in zip(r['moves']['turned_out'], ('best', 'worst')):
                top = w['top'][side]
                self.assertEqual(x, w['moves'][top[0][0]]['l'] if top else None, r['name'])

    def named(self, w, moves, by_id, want):
        """The decisions the page's words can mean (two moves of his may read the same)."""
        ids = {}
        for d in moves:
            ids.setdefault((d['date'], d['type'], d['label']), d['id'])
        return {ids[k]: by_id[ids[k]] for m in w['moves'] if m['l'] == want for k in [(m['d'], m['t'], m.get('f') or m['l'])] if k in ids and ids[k] in by_id}

    def test_the_day_from_the_published_log(self):
        """The one named best (or worst) is the highest (lowest) grade on the day in his log."""
        off, seen = [], 0
        for r, s, moves, w in self.jobs:
            day, _, went = on_the_day(moves)
            for want, sign in zip(r['moves']['at_time'], (1, -1)):
                top = max((sign * x for x in day.values()), default=0)
                if want is None:
                    if top > .5:
                        off.append((r['name'], r['team'], None, round(top)))
                    continue
                mine = self.named(w, moves, {i: day[h] for i, h in went.items() if h in day}, want)
                seen += 1
                if not mine or max(sign * x for x in mine.values()) < top - .5:
                    off.append((r['name'], r['team'], want, [round(x) for x in mine.values()], round(top), next(d['label'] for d in moves if sign * day.get(d['id'], 0) == top)))
        self.assertEqual(off, [], f'{len(off)} of {seen}')
        self.assertGreater(seen, 400)

    def test_blended_is_half_and_half(self):
        """Among the moves at the top of either list, none beats the one named: half how it aged (his page's figure), half the day."""
        off, seen = [], 0
        for r, s, moves, w in self.jobs:
            day, blind, _ = on_the_day(moves)
            ids = {}
            for d in moves:
                ids.setdefault((d['date'], d['type'], d['label']), d['id'])
            aged = {x[0]: x[1] + LAM * x[2] for side in ('best', 'worst') for x in w['top'][side]}
            both = {}
            for i, a in aged.items():
                m = w['moves'][i]
                k = ids.get((m['d'], m['t'], m.get('f') or m['l']))
                if k:
                    both[i] = a if k in blind else (a + day.get(k, 0)) / 2
            for want, sign in zip(r['moves']['both'], (1, -1)):
                mine = [sign * x for i, x in both.items() if w['moves'][i]['l'] == want]
                rival = max((sign * x for x in both.values()), default=0)
                seen += bool(mine)
                if mine and max(mine) < rival - 1:
                    off.append((r['name'], r['team'], want, round(max(mine)), round(rival)))
        self.assertEqual(off, [])
        self.assertGreater(seen, 300)

    def test_known_ones(self):
        by = {(r['name'], r['active']): r for r in ROWS}
        self.assertIn('Derrick White', by['Brad Stevens', True]['moves']['turned_out'][0])
        self.assertNotEqual(by['Brad Stevens', True]['moves']['at_time'], by['Brad Stevens', True]['moves']['turned_out'])
        self.assertIn('Kevin Durant', by['Rafael Stone', True]['moves']['at_time'][0])


if __name__ == '__main__':
    unittest.main()
