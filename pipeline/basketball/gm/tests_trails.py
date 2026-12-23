"""
tests_trails.py built — the trails of the biggest moves and the front-office families, on the built pages (public/gms).

    python3 tests_trails.py built      # after build_page.py; about 15 seconds
"""
import glob, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
GMS = os.path.join(HERE, '..', '..', '..', 'public', 'gms')
PAGES = [json.load(gzip.open(f)) for f in sorted(glob.glob(os.path.join(GMS, 'g', '*.json.gz')))]
MOVES = [(g, s, m) for g in PAGES for s in g['spells'] for m in s['big_moves'] if m.get('trail')]


def walk(n):
    yield n
    for k in (n.get('trade') or {}).get('got', []):
        yield from walk(k)


class Trails(unittest.TestCase):
    def test_every_trade_and_pick_has_one(self):
        self.assertGreater(len(MOVES), 1000)
        for g, s, m in MOVES:
            self.assertEqual(len(m['trail']['got']), len(m['tree']['got']), m['label'])

    def test_every_piece_ends_somewhere(self):
        """Still here, gone with a reason, or traded; never two of them, and dates run forward."""
        for g, s, m in MOVES:
            for n in (x for r in m['trail']['got'] for x in walk(r)):
                if n['kind'] in ('player', 'pick', 'swap'):
                    ends = [bool(n.get('here')), bool(n.get('fate')), bool(n.get('trade'))]
                    if n['kind'] == 'player' or any(ends):
                        self.assertEqual(sum(ends), 1, (m['label'], n))
                if n.get('to'):
                    self.assertLessEqual(n['from'], n['to'], (m['label'], n))
                for k in (n.get('trade') or {}).get('got', []):
                    self.assertGreaterEqual(k['from'], n['trade']['date'], (m['label'], k['name']))

    def test_points_second_calculation(self):
        """A stay's points again, season by season from model_seasons.json itself, by his share of the season's minutes."""
        import grade as GR
        rows = {(r['id'], r['y']): r['valuer'] if r['y'] < GR.NOW_SEASON else r['value'] * GR.ERA_LAST for r in json.load(open(os.path.join(OUT, 'model_seasons.json')))}
        code = {'BKN': 'BRK', 'CHA': 'CHO', 'PHX': 'PHO'}
        n = 0
        for g, s, m in MOVES[::7]:
            for x in (x for r in m['trail']['got'] for x in walk(r)):
                if x['kind'] == 'player' and isinstance(x.get('player_id'), int):
                    y0, y1 = GR.season_of(x['from']), GR.season_of(x.get('to') or GR.TODAY)
                    want = sum(v * GR.SHARE.get((x['player_id'], y), {}).get(code.get(s['team'], s['team']), 0) for (p, y), v in rows.items() if p == x['player_id'] and y0 <= y <= y1)
                    if (x['player_id'], y0) in GR.SHARE or (x['player_id'], y1) in GR.SHARE:      # (a few are kept under another id)
                        self.assertAlmostEqual(x['points'], want, delta=0.11, msg=(m['label'], x['name']))
                        n += 1
        self.assertGreater(n, 300)

    def test_known_trails(self):
        """By hand: Boston's 2013 trade with Brooklyn became Jaylen Brown and Jayson Tatum, and its 2014 Rondo trade brought Jae Crowder, who went
        for Kyrie Irving; Oklahoma City's Harden trade led to Adams. (The 2015 Isaiah Thomas trade is no longer one of Danny Ainge's six biggest.)"""
        def names(team, day):
            return {x['name'] for g, s, m in MOVES if s['team'] == team and m['date'][:7] == day for r in m['trail']['got'] for x in walk(r)}
        self.assertLessEqual({'Jaylen Brown', 'Jayson Tatum', 'Kyrie Irving'}, names('BOS', '2013-07'))
        self.assertLessEqual({'Jae Crowder', 'Kyrie Irving'}, names('BOS', '2014-12'))
        self.assertTrue(any((x.get('via') or '').startswith('right to swap') for g, s, m in MOVES for r in m['trail']['got'] for x in walk(r)))
        self.assertLessEqual({'Steven Adams', 'Jeremy Lamb', 'Kevin Martin', 'Kenrich Williams'}, names('OKC', '2012-10'))


class Families(unittest.TestCase):
    def test_one_spelling_and_no_loops(self):
        idx = json.load(gzip.open(os.path.join(GMS, 'index.json.gz')))
        people = {p['name'] for p in idx['people']}
        up = {}
        for e in idx['tree']:
            self.assertIn(e['senior'], people)
            self.assertNotEqual(e['junior'], e['senior'])
            up.setdefault(e['junior'], set()).add(e['senior'])
        for n in up:
            seen, todo = set(), set(up[n])
            while todo:
                x = todo.pop()
                self.assertNotEqual(x, n, 'a loop')
                if x not in seen:
                    seen.add(x)
                    todo |= up.get(x, set())
        self.assertIn('Artūras Karnišovas', up)
        self.assertNotIn('Steve Kerr', up.get('Lon Babby', ()))


if __name__ == '__main__':
    if sys.argv[1:2] != ['built']:
        sys.exit('tests_trails.py built')
    unittest.main(argv=sys.argv[:1])
