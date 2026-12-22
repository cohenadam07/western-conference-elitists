"""
tests_ownpicks.py — each team's own picks (ownpicks.py), picks that never conveyed, 'a swap' notes (ledger.py), and the
draft grade against the slot and the next five (consensus.field, grade.drafts).

    python3 tests_ownpicks.py           the rules, on small made-up ledgers (no data needed)
    python3 tests_ownpicks.py built     also hand-checked cases in the built ledger and grades (out/)
"""
import json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, 'out')
import ownpicks as OP  # noqa: E402

BUILT = 'built' in sys.argv[1:]
load = lambda f: json.load(open(os.path.join(OUT, f)))


def ev(aid, d, frm, to, kind='trade'):
    return {'asset': aid, 'date': d, 'from': frm, 'to': to, 'kind': kind}


class Rules(unittest.TestCase):
    """Two teams, AAA and BBB. 2020's draft is over; 2021's is next."""
    def setUp(self):
        self.assets = {'pick:2020:1:AAA': {'kind': 'pick', 'year': 2020, 'round': 1, 'overall': 5},
                       'pick:2020:1:p=x01': {'kind': 'pick', 'year': 2020, 'round': 1, 'overall': 9},
                       'pick:2023:1:BBB': {'kind': 'pick', 'year': 2023, 'round': 1, 'original_owner': 'BBB'}}
        self.events = [ev('pick:2020:1:p=x01', '2018-02-01', 'BBB', 'AAA'), ev('pick:2020:1:AAA', '2020-06-20', 'AAA', 'DRAFT', 'conveyed'),
                       ev('pick:2020:1:p=x01', '2020-06-20', 'AAA', 'DRAFT', 'conveyed'), ev('pick:2023:1:BBB', '2020-12-01', 'BBB', 'AAA')]
        self.wiki = {'2020': {'picks': {'5': {'team': 'AAA', 'from': None}, '9': {'team': 'AAA', 'from': 'BBB'}}}}
        self.days = {y: f'{y}-06-20' for y in range(2010, 2021)}
        self.rows, self.new = OP.build(self.assets, self.events, self.wiki, self.days, ['AAA', 'BBB'], 2021)

    def test_held_until_traded_and_not_after(self):
        self.assertIn('pick:2020:1:p=x01', OP.held_on(self.rows, '2018-02-01', 'BBB'))        # the morning of the trade
        self.assertNotIn('pick:2020:1:p=x01', OP.held_on(self.rows, '2018-02-02', 'BBB'))
        self.assertIn('pick:2023:1:BBB', OP.held_on(self.rows, '2020-12-01', 'BBB'))
        self.assertNotIn('pick:2023:1:BBB', OP.held_on(self.rows, '2020-12-02', 'BBB'))

    def test_seven_drafts_ahead(self):
        self.assertNotIn('pick:2020:1:AAA', OP.held_on(self.rows, '2013-06-20', 'AAA'))       # 2013's draft not yet held
        self.assertIn('pick:2020:1:AAA', OP.held_on(self.rows, '2013-06-21', 'AAA'))
        now = [a for a in OP.held_on(self.rows, '2021-01-01', 'AAA')]
        self.assertEqual(sorted({int(a.split(':')[1]) for a in now}), list(range(2021, 2028)))
        self.assertEqual(len(now), 14)

    def test_an_untraded_pick_gets_an_asset_and_a_traded_one_does_not(self):
        self.assertIn('pick:2023:1:AAA', self.new)
        self.assertNotIn('pick:2023:1:BBB', self.new)

    def test_a_claim_that_never_conveyed_is_not_a_second_pick(self):
        self.assets['pick:2020:1:BBB'] = {'kind': 'pick', 'year': 2020, 'round': 1, 'resolved': 'never conveyed'}
        rows, _ = OP.build(self.assets, self.events + [ev('pick:2020:1:BBB', '2019-01-01', 'BBB', 'AAA')], self.wiki, self.days, ['AAA', 'BBB'], 2021)
        self.assertEqual([r['asset'] for r in rows if r['year'] == 2020 and r['team'] == 'BBB'], ['pick:2020:1:p=x01'])

    def test_the_gate_catches_a_pick_with_no_holder_or_two(self):
        A = dict(self.assets, **self.new)
        held = {t: OP.held_on(self.rows, '2021-01-01', t) for t in ('AAA', 'BBB')}
        held['AAA'].append('pick:2023:1:BBB')                                                 # the trade gave it to AAA
        self.assertEqual(OP.off_books(A, held, ['AAA', 'BBB'], 2021), [])
        two = dict(held, BBB=held['BBB'] + ['pick:2023:1:BBB'])
        self.assertEqual(OP.off_books(A, two, ['AAA', 'BBB'], 2021), [(2023, 1, 'BBB', ['AAA', 'BBB'])])
        none = dict(held, AAA=[a for a in held['AAA'] if a != 'pick:2023:1:BBB'])
        self.assertEqual(OP.off_books(A, none, ['AAA', 'BBB'], 2021), [(2023, 1, 'BBB', [])])
        A['pick:2023:1:BBB'] = dict(A['pick:2023:1:BBB'], resolved='forfeited')               # taken away: no holder is right
        self.assertEqual(OP.off_books(A, none, ['AAA', 'BBB'], 2021), [])
        self.assertEqual(OP.off_books(A, held, ['AAA', 'BBB'], 2021), [(2023, 1, 'BBB', ['AAA'])])


class Swaps(unittest.TestCase):
    def test_a_swap_is_a_right_not_a_pick(self):
        import ledger
        def trade(note):
            p = {'kind': 'trade', 'text': '', 'legs': [{'from': 'MIL', 'to': 'POR', 'items': [{'kind': 'pick', 'year': 2028, 'round': 1, 'note': note}]}]}
            ledger.swaps_in(p)
            return p['legs'][0]['items'][0]['kind']
        self.assertEqual(trade('a swap'), 'swap')
        self.assertEqual(trade('MIL own'), 'pick')
        self.assertEqual(trade('swap, not exercised'), 'pick')          # Basketball-Reference's note on another pick of the trade
        self.assertEqual(trade('WAS own swap option with MIL pick (least favorable of POR, MIL picks)'), 'pick')


@unittest.skipUnless(BUILT, 'needs the built ledger (python3 tests_ownpicks.py built)')
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import gm5
        cls.G = gm5

    def firsts(self, day, team, years):
        H = self.G.holdings([(day, team)])[(day, team)]
        lab = lambda a: (self.G.GR.A[a]['year'], self.G.OWN_OF[a]['team'] if a in self.G.OWN_OF else None)
        return sorted(lab(a) for a in H if a.startswith('pick:') and self.G.GR.A[a].get('round') == 1 and self.G.GR.A[a]['year'] in years)

    def test_opening_day_1979(self):
        # the GMs in charge the day the books open inherit their own picks, like everyone after them
        teams = sorted({r['team'] for r in self.G.OWN if r['year'] == 1980})
        self.assertGreaterEqual(len(teams), 20)
        for t in teams:
            self.assertGreaterEqual(len(self.G.ownpicks.held_on(self.G.OWN, '1979-07-01', t)), 5, t)

    def test_own_picks_are_worth_the_same_both_ways(self):
        # an own pick no move has touched is what it was expected to bring that day, whatever slot it became
        G = self.G
        for a in G.holdings([('2003-04-08', 'CHI')])[('2003-04-08', 'CHI')]:
            if G.own_unmoved(a, '2003-04-08'):
                self.assertEqual(G.realized_seasons(a, '2003-04-08', 'CHI'), G.weighted(a, '2003-04-08', 'CHI')[0])

    def test_brooklyn_2013(self):
        # Nets-Celtics, official July 12, 2013: Brooklyn's own 2014, 2016 and 2018 firsts go to Boston (and a 2017 swap)
        self.assertEqual(self.firsts('2013-07-12', 'BRK', (2014, 2016, 2018)), [(2014, 'BRK'), (2016, 'BRK'), (2018, 'BRK')])
        self.assertEqual(self.firsts('2013-07-13', 'BRK', (2014, 2016, 2018)), [])
        self.assertLessEqual({(2014, 'BRK'), (2016, 'BRK'), (2018, 'BRK')}, set(self.firsts('2013-07-13', 'BOS', (2014, 2016, 2018))))

    def test_new_york_2024(self):
        # the Mikal Bridges trade, official July 6, 2024: New York's own 2027, 2029 and 2031 firsts go to Brooklyn; 2028 is a swap
        self.assertEqual(self.firsts('2024-07-06', 'NYK', (2027, 2028, 2029, 2030, 2031)), [(y, 'NYK') for y in (2027, 2028, 2029, 2030, 2031)])
        self.assertEqual(self.firsts('2024-07-07', 'NYK', (2027, 2028, 2029, 2030, 2031)), [(2028, 'NYK'), (2030, 'NYK')])

    def test_milwaukee_2023(self):
        # the Damian Lillard trade, Sept 27, 2023: Milwaukee's 2029 first goes to Portland; 2028 and 2030 are swaps and stay
        self.assertEqual(self.firsts('2023-09-28', 'MIL', (2028, 2029, 2030)), [(2028, 'MIL'), (2030, 'MIL')])

    def test_houston_2024(self):
        # June 26, 2024: Houston gets the two best of Dallas's, Phoenix's and its own 2029 firsts, Brooklyn the worst (as Houston's own)
        self.assertEqual(self.firsts('2024-06-26', 'BRK', (2029,)), [(2029, 'BRK'), (2029, 'DAL'), (2029, 'PHO')])
        self.assertEqual(self.firsts('2024-06-27', 'BRK', (2029,)), [(2029, 'BRK'), (2029, 'HOU')])
        self.assertEqual(self.firsts('2024-06-27', 'HOU', (2029,)), [(2029, 'DAL'), (2029, 'PHO')])

    def test_clippers_2026(self):
        # the league's ruling of Sept 2, 2026 took five firsts: their own 2030 to 2033, and Indiana's 2029 (their own 2029 is tied to Philadelphia's swap)
        y = range(2029, 2034)
        self.assertEqual(self.firsts('2026-09-02', 'LAC', y), [(2029, 'IND')] + [(k, 'LAC') for k in y])
        self.assertEqual(self.firsts('2026-09-03', 'LAC', y), [(2029, 'LAC')])

    def test_no_pick_from_a_past_draft_is_still_held(self):
        last = self.G.NEXT_DRAFT - 1
        holder = {e['asset']: e['to'] for _, _, e in self.G.EVS}
        old = [a for a, h in holder.items() if a.startswith('pick:') and h not in self.G.GR.NON_TEAM and (self.G.GR.A[a].get('year') or 9999) <= last]
        self.assertEqual(old, [])

    def test_every_future_pick_has_one_holder(self):
        self.G.picks_gate()

    def test_a_second_count_of_every_future_pick(self):
        # other code, straight from the events: a pick is with whoever last received it, or with its own team if it never moved
        G, last = self.G, {}
        for e in load('ledger_events.json'):
            last[e['asset']] = e['to']
        want = {(y, r, t): last.get(f'pick:{y}:{r}:{t}', t) for y in range(G.NEXT_DRAFT, G.NEXT_DRAFT + 7) for r in (1, 2) for t in G.TEAMS_NOW}
        H = G.holdings([(G.GR.TODAY, t) for t in G.TEAMS_NOW])
        got = {}
        for (_, t), hs in H.items():
            for a in hs:
                if a.startswith('pick:') and G.GR.A[a].get('year') and G.GR.A[a].get('round') in (1, 2):
                    got[(G.GR.A[a]['year'], G.GR.A[a]['round'], a.split(':')[3])] = t
        self.assertEqual(got, {k: v for k, v in want.items() if v != 'RETIRED'})

    def test_what_is_left_is_what_is_inherited(self):
        SP = load('gm_spells.json')
        by = {}
        for r in SP:
            for side in ('inherited', 'left'):
                for d, w in r['valued_on_at_time'][side]:
                    by.setdefault((r['team'], d), {}).setdefault(side, 0.0)
                    by[(r['team'], d)][side] += w
        off = [(k, v) for k, v in by.items() if len(v) == 2 and abs(v['inherited'] - v['left']) > 0.01]
        self.assertEqual(off, [])

    def test_draft_grades(self):
        D = {(d['date'][:4], d['slot']): d for d in load('gm_decisions.json') if d['type'] == 'draft'}
        for k, d in D.items():
            if d['turned_out'] is not None:
                self.assertAlmostEqual(d['turned_out'], d['outcome'] - d['slot_expected'], delta=0.11, msg=str(k))
                if d.get('field'):
                    self.assertAlmostEqual(d['turned_out_field'], d['outcome'] - sum(f['outcome'] for f in d['field']) / len(d['field']), delta=0.2, msg=str(k))
                    self.assertNotIn(d['player_br'], [f['br'] for f in d['field']])
        ibaka = D[('2008', 24)]
        self.assertEqual([f['player'] for f in ibaka['field']][:2], ['DeAndre Jordan', 'Nicolas Batum'])
        self.assertGreater(ibaka['turned_out'], 400)                    # -545 against DeAndre Jordan alone
        self.assertLess(D[('2003', 2)]['turned_out'], -500)             # Darko Milicic
        self.assertLess(D[('2013', 1)]['turned_out'], -500)             # Anthony Bennett (+0.5 against the best available alone)
        self.assertIsNone(D[('2026', 1)]['turned_out'])                 # too early, and so is his field
        self.assertIsNone(D[('2026', 1)]['turned_out_field'])


if __name__ == '__main__':
    unittest.main(argv=[a for a in sys.argv if a != 'built'], verbosity=1, warnings='ignore')
