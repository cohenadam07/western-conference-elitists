"""
tests_pickledger.py — every first and second a team owns or owes in the next seven drafts (pickledger.py).

    python3 tests_pickledger.py           the rules, on made-up trades (no data needed)
    python3 tests_pickledger.py built     also the built cards (public/gms) and all thirty books (out/pick_ledgers.json): all 420
                                          picks placed once, both sides of every trade agreeing, the totals again, and
                                          hand-checked picks. A team between GMs is checked with the rest (vacancy.py)
"""
import collections, glob, gzip, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pickledger as P  # noqa: E402
import vacancy  # noqa: E402

BUILT = 'built' in sys.argv[1:]
PUB = os.path.join(HERE, '..', '..', '..', 'public', 'gms')


class Terms(unittest.TestCase):
    def test_plain_words(self):
        for note, year, team, want in (
                ('PHI own 2027 1st-rd pick is top-8 protected', 2027, 'PHI', ['top-8 protected']),
                ('2029 first-rd pick is unprotected', 2029, 'NYK', ['unprotected']),
                ('pick is protected 31-45', 2028, 'CHI', ['protected 31 to 45']),
                ('2028 2nd-rd pick is less favorable of HOU, IND and MIA', 2028, 'HOU', ['the less favorable of HOU, IND and MIA']),
                ('2030 2nd-rd pick is more favorable', 2030, 'ATL', ['the more favorable of two the source does not name']),
                ('conditional', 2032, 'MIA', ['conditional, the source does not say on what']),
                ('', 2032, 'MIA', [])):
            self.assertEqual(P.terms(note, year, team), want, note)

    def test_another_years_protection_is_not_this_picks(self):
        # the line on Milwaukee's 2027 first explains a 2023 pick: its "top-14 protected" belongs to that one
        self.assertEqual(P.terms('MIL own 2023 top-14 protected 1st-rd pick was DEN own', 2027, 'MIL'), [])

    def test_the_last_choice_between_picks_stands(self):
        a = {'year': 2029, 'notes_dated': [['2023-01-01', '2029 1st-rd pick is less favorable of AAA and BBB'], ['2024-01-01', '2029 1st-rd pick is more favorable of AAA and CCC']]}
        self.assertEqual(P.all_terms(a, 'AAA')[0], ['the more favorable of AAA and CCC'])


class Frozen(unittest.TestCase):
    def test_a_seconds_right_is_told_in_draft_slots(self):
        """swaps.json counts a second's slots from 1 to 30: Houston's 2031 second, if it lands 31st to 55th (it read "in the top 25")."""
        a = {'round': 2, 'teams': ['HOU', 'ATL'], 'take': {'team': 'HOU', 'only_top': 25}, 'give': 'ATL'}
        self.assertEqual(P.swap_terms(a), ['takes HOU (only if in the top 55), gives ATL'])
        self.assertEqual(P.swap_terms(dict(a, round=1)), ['takes HOU (only if in the top 25), gives ATL'])

    def test_the_rule(self):
        over = {(2025, 'AAA'): True, (2025, 'BBB'): False, (2024, 'CCC'): True}
        self.assertEqual(P.frozen('AAA', 2032, over), {'season': '2024-25', 'again': 0, 'clear': 0})
        self.assertIsNone(P.frozen('AAA', 2031, over))                          # only the first seven drafts on
        self.assertIsNone(P.frozen('BBB', 2032, over))
        self.assertIsNone(P.frozen('CCC', 2031, over))                          # the rule began with 2024-25
        self.assertEqual(P.frozen('AAA', 2032, over | {(2026, 'AAA'): False, (2027, 'AAA'): True}), {'season': '2024-25', 'again': 1, 'clear': 1})
        self.assertIsNone(P.frozen('AAA', 2032, over | {(y, 'AAA'): False for y in (2026, 2027, 2028)}))              # under it three of four: free again
        self.assertIn('one more of the next 2 seasons', P.freeze_words({'season': '2024-25', 'again': 1, 'clear': 1}, 300, 170))
        self.assertIn('about 130 points', P.freeze_words({'season': '2024-25', 'again': 1, 'clear': 1}, 300, 170))
        self.assertIn('moved to the end', P.freeze_words({'season': '2024-25', 'again': 2, 'clear': 0}, 300, 170))


class Rules(unittest.TestCase):
    """Teams AAA, BBB, CCC and the 2030 draft alone. AAA's first went to BBB; BBB may swap seconds with CCC; the league took CCC's first."""
    def setUp(self):
        self.assets = {f'pick:2030:{r}:{t}': {'kind': 'pick', 'year': 2030, 'round': r, 'original_owner': t, 'notes_dated': []} for r in (1, 2) for t in ('AAA', 'BBB', 'CCC')}
        self.assets['swap:2030:2:CCC:BBB'] = {'kind': 'swap', 'year': 2030, 'round': 2}
        self.assets['pick:2030:1:AAA']['notes_dated'] = [['2028-02-01', '2030 1st-rd pick is top-4 protected']]
        ev = lambda a, f, t: {'asset': a, 'date': '2028-02-01', 'from': f, 'to': t, 'kind': 'trade', 'tx': 'tx:1'}
        L = [ev('pick:2030:1:AAA', 'AAA', 'BBB'), ev('player:x', 'BBB', 'AAA'), ev('swap:2030:2:CCC:BBB', 'CCC', 'BBB')]
        self.events = {e['asset']: [(e['date'], 0, e)] for e in L}
        self.bytx = {'tx:1': L}
        self.held = {'AAA': ['pick:2030:2:AAA'], 'BBB': ['pick:2030:1:AAA', 'pick:2030:1:BBB', 'pick:2030:2:BBB', 'swap:2030:2:CCC:BBB'], 'CCC': ['pick:2030:2:CCC']}
        self.taken = [{'year': 2030, 'round': 1, 'original_owner': 'CCC', 'holder': 'CCC', 'date': '2029-01-01', 'why': 'a ruling', 'source': 'https://example.org'}]

    def build(self, held=None, taken=None):
        vals = {a: 10.0 * int(a[10] == '1') + 1 for a in self.assets if a.startswith('pick')}
        return P.build(self.assets, self.events, self.bytx, held or self.held, vals, lambda a: a, lambda a, d: 1, self.taken if taken is None else taken, ['AAA', 'BBB', 'CCC'], 2030, '2029-06-01', years=1)

    def test_every_kind(self):
        R = self.build()
        self.assertEqual({t: [(r['kind'], r['round'], r['team']) for r in v['rows']] for t, v in R.items()}, {
            'AAA': [('owed', 1, 'BBB'), ('own', 2, 'AAA')],
            'BBB': [('own', 1, 'BBB'), ('from', 1, 'AAA'), ('own', 2, 'BBB'), ('swap', 2, 'CCC')],
            'CCC': [('taken', 1, 'CCC'), ('own', 2, 'CCC'), ('swap against', 2, 'BBB')]})
        owed, got = R['AAA']['rows'][0], R['BBB']['rows'][1]
        self.assertEqual((owed['terms'], got['terms'], owed['deal'], got['deal']), (['top-4 protected'], ['top-4 protected'], ['player:x'], ['player:x']))
        self.assertEqual([(R[t]['held'], R[t]['rank']) for t in ('AAA', 'BBB', 'CCC')], [(1.0, 2), (23.0, 1), (1.0, 2)])

    def test_a_pick_nobody_holds_stops_the_build(self):
        with self.assertRaises(SystemExit):
            self.build(taken=[])
        with self.assertRaises(SystemExit):
            self.build(held={**self.held, 'AAA': []})


class Vacancies(unittest.TestCase):
    """A team between GMs is fine; a card missing for any other reason is not (vacancy.py, B643)."""
    A, B, C = ({'team': t, 'who': w, 'end': e, 'active': not e} for t, w, e in (('A', 'Ann', None), ('B', 'Bo', None), ('B', 'Old', '2020-06-30')))
    BO_LEFT = {'team': 'B', 'who': 'Bo', 'end': '2026-12-21', 'active': False}
    NAMED = [{'team': 'B', 'since': '2026-12-22', 'left': 'Bo'}]

    def test_every_job_filled_or_named_as_open(self):
        self.assertEqual(vacancy.problems({'A', 'B'}, [self.A, self.B, self.C], []), [])
        self.assertEqual(vacancy.problems({'A', 'B'}, [self.A, self.BO_LEFT, self.C], self.NAMED), [])

    def test_any_other_missing_card_fails(self):
        for spells, named, says in (
                ([self.A, self.C], [], 'B: nobody in office, and no open vacancy is named'),                       # Bo's card is lost
                ([self.A, self.BO_LEFT, self.C], [], 'B: nobody in office'),                                       # gone, and credit.py did not say so
                ([self.BO_LEFT, self.C], self.NAMED, 'A: nobody in office'),                                       # another team's card, lost the same night
                ([self.A, self.C], self.NAMED, 'B: Bo should be the last card, to 2026-12-21'),                    # the man who left lost his card too
                ([self.A, self.B, self.C], self.NAMED, 'B: named as vacant, and a card is in office'),             # hired, and still called vacant
                ([self.A, dict(self.BO_LEFT, end='2026-12-20')], self.NAMED, 'B: Bo should be the last card')):    # the days do not meet
            got = vacancy.problems({'A', 'B'}, spells, named)
            self.assertEqual(len(got), 1, got)
            self.assertTrue(got[0].startswith(says), got)


class OpenJob(unittest.TestCase):
    """Whose page a team's picks are on while nobody has the job (Adam, Dec 30, 2026)."""
    NAMED = [{'team': 'MIL', 'since': '2026-12-22', 'left': 'A'}]

    def test_the_last_one_out_until_the_next_is_named(self):
        left = lambda team, end, active=False, named=self.NAMED: vacancy.just_left(team, end, active, named)
        self.assertTrue(left('MIL', '2026-12-21'))
        self.assertFalse(left('MIL', '2026-12-21', named=[]))                  # a successor is named: credit.py lists no vacancy, and the picks go to the new card
        self.assertFalse(left('MIL', '2017-05-23'))                            # an earlier GM of the same team
        self.assertFalse(left('BOS', '2026-12-21'))                            # someone else who left that day, and was replaced
        self.assertFalse(left('MIL', None, active=True))


@unittest.skipUnless(BUILT, 'needs the built cards')
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # every team's books, a team between GMs too; the cards must carry the same ones (test_the_cards_carry_the_same_books)
        books = json.load(open(os.path.join(HERE, 'out', 'pick_ledgers.json')))
        cls.L = {t: b['pick_ledger'] for t, b in books.items()}
        cls.owned = {t: b['picks_owned'] for t, b in books.items()}
        cls.all = [(t, r) for t, v in cls.L.items() for r in v['rows']]

    def test_the_cards_carry_the_same_books(self):
        cards = [json.load(gzip.open(f)) for f in sorted(glob.glob(os.path.join(PUB, 'g', '*.json.gz')))]
        spells = [dict(s, who=g['name']) for g in cards for s in g['spells']]
        named = json.load(gzip.open(os.path.join(PUB, 'index.json.gz')))['meta']['open_vacancies']
        self.assertEqual(vacancy.problems(set(self.L), spells, named), [])
        for s in spells:                                                     # in office, or the last one out of a job still open (Adam, Dec 30, 2026)
            left = vacancy.just_left(s['team'], s['end'], s['active'], named)
            self.assertEqual(s.get('pick_ledger'), self.L[s['team']] if s['active'] or left else None, (s['who'], s['team']))
        self.assertEqual({s['team'] for s in spells if s.get('pick_ledger')}, set(self.L))            # so every team's picks show on somebody's page
        for s in spells:
            if s['active']:
                self.assertEqual(s['picks_owned'], self.owned[s['team']], (s['who'], s['team']))

    def pick(self, team, year, rnd, whose, *kinds):
        L = [r for r in self.L[team]['rows'] if (r['year'], r['round'], r['team']) == (year, rnd, whose) and r['kind'] in kinds]
        self.assertEqual(len(L), 1, (team, year, rnd, whose, kinds))
        return L[0]

    def test_420_picks_each_once(self):
        self.assertEqual(len(self.L), 30)
        held = [r['id'] for _, r in self.all if r['kind'] in ('own', 'from')]
        gone = {r['id'] for _, r in self.all if r['kind'] == 'taken'}
        self.assertEqual((len(held), len(set(held) | gone)), (len(set(held)), 420))
        self.assertFalse(set(held) & gone)
        self.assertEqual(set(collections.Counter((r['year'], r['round']) for i, r in {r['id']: r for _, r in self.all if not r['kind'].startswith('swap')}.items()).values()), {30})

    def test_both_sides_agree(self):
        got = {r['id']: (t, r['team'], r['value'], tuple(r['terms'])) for t, r in self.all if r['kind'] == 'from'}
        sent = {r['id']: (r['team'], t, r['value'], tuple(r['terms'])) for t, r in self.all if r['kind'] == 'owed'}
        self.assertEqual(got, sent)
        a = sorted((t, r['team'], r['year'], r['round']) for t, r in self.all if r['kind'] == 'swap')
        self.assertEqual(a, sorted((r['team'], t, r['year'], r['round']) for t, r in self.all if r['kind'] == 'swap against'))
        self.assertAlmostEqual(sum(r['value'] or 0 for _, r in self.all if r['kind'].startswith('swap')), 0, delta=0.01)      # one team's gain is the other's loss
        self.assertTrue(all((r['value'] or 0) >= 0 for _, r in self.all if r['kind'] == 'swap'))

    def test_a_teams_own_fourteen(self):
        for t, v in self.L.items():
            own = [(r['year'], r['round']) for r in v['rows'] if r['kind'] in ('own', 'owed') or (r['kind'] == 'taken' and r['team'] == t)]
            self.assertEqual((len(own), len(set(own))), (14, 14), t)

    def test_totals_again_from_the_roster_list(self):
        # a second calculation: picks_owned, the list the cards already carried, made by build_page.picks_owned
        for t, v in self.L.items():
            vals = sorted(r['value'] for r in v['rows'] if r['kind'] in ('own', 'from') and r['value'])
            other = sorted(p['value'] for p in self.owned[t] if p['value'] > 0)
            self.assertEqual(len(vals), len(other), t)
            for a, b in zip(vals, other):
                self.assertLess(abs(a - b), 0.11, t)
            swaps = sum(r['value'] or 0 for r in v['rows'] if r['kind'].startswith('swap'))
            self.assertAlmostEqual(sum(vals) + swaps, v['held'], delta=0.05)
            self.assertEqual(v['rank'], 1 + sum(o['held'] > v['held'] for o in self.L.values()))

    def test_hand_checked(self):
        # each is read from how the pick moved, so a later trade does not break it; a draft already held drops out
        first = min(r['year'] for _, r in self.all)

        def went(year, whose, day, frm, to):
            if year >= first:
                L = [r for _, r in self.all if r['id'] == f'pick:{year}:1:{whose}' and r['kind'] in ('own', 'from')]
                self.assertEqual(len(L), 1, (year, whose))
                self.assertIn([day, frm, to], L[0]['path'])
                return L[0]
        # Feb 10, 2022, Harden to Philadelphia: Brooklyn gets a first, top-8 protected, that came to be the 2028 one (B445)
        r = went(2028, 'PHI', '2022-02-10', 'PHI', 'BKN')
        if r and len(r['path']) == 1:
            self.assertEqual(r['terms'][0], 'top-8 protected')
        # July 6, 2024, Mikal Bridges to New York: its 2027, 2029 and 2031 firsts, and a swap in 2028
        for y in (2027, 2029, 2031):
            went(y, 'NYK', '2024-07-06', 'NYK', 'BKN')
        if first <= 2028:
            self.assertTrue([r for _, r in self.all if r['kind'] == 'swap' and (r['year'], r['round'], r['team']) == (2028, 1, 'NYK')])
        # Sept 27, 2023, Damian Lillard to Milwaukee: its 2029 first to Portland
        went(2029, 'MIL', '2023-09-27', 'MIL', 'POR')
        # Sept 2, 2026, the league's ruling: the Clippers' own 2030 to 2033 firsts, and Indiana's 2029, which they held
        for y in range(max(first, 2030), 2034):
            self.assertIn('nba', self.pick('LAC', y, 1, 'LAC', 'taken')['source'])
        if first <= 2029:
            self.pick('LAC', 2029, 1, 'IND', 'taken')
            self.assertEqual(self.pick('IND', 2029, 1, 'IND', 'taken')['holder'], 'LAC')


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]])
