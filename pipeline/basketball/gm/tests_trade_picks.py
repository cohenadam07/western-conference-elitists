"""tests_trade_picks.py — the picks in a trade are the ones that moved (B649, Dec 30, 2026).

Basketball-Reference left the picks out of three of June and July 2026's trades, named the wrong team's in one, invented one, and lists its
notes in another order than its sentence. facts.TRADE_PICKS holds the picks of those trades, ledger.notes_to_givers sorts out the notes.

    python3 -W ignore tests_trade_picks.py           the rules, on made-up trades (no data needed)
    python3 -W ignore tests_trade_picks.py built     also the trades in the built ledger, by hand (out/)
"""
import collections, copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, 'out')
BUILT = 'built' in sys.argv[1:]

import facts  # noqa: E402
import ledger as L  # noqa: E402


def pick(y, r, note):
    return {'kind': 'pick', 'year': y, 'round': r, 'became': None, 'note': note}


def player(name):
    return {'kind': 'player', 'id': name.lower().replace(' ', ''), 'name': name}


def trade(date, *legs):
    return {'kind': 'trade', 'date': date, 'text': '', 'legs': [{'from': f, 'to': t, 'items': list(i)} for f, t, i in legs]}


class Rules(unittest.TestCase):
    def test_notes_go_to_the_givers_who_held_the_picks(self):
        """The Fox trade as the page has it: Denver's second listed first, but San Antonio held it."""
        p = trade('2025-02-03', ('CHI', 'SAC', [pick(2028, 2, 'DEN own')]), ('SAS', 'SAC', [pick(2028, 2, 'CHI own conditional')]))
        out = L.notes_to_givers(p, {'pick:2028:2:DEN': 'SAS'})             # Chicago's own had never moved
        self.assertEqual([lg['items'][0]['note'] for lg in p['legs']], ['CHI own conditional', 'DEN own'])
        self.assertEqual(len(out), 1)

    def test_the_listed_order_stands_when_nothing_is_gained(self):
        for holder in ({'pick:2028:2:DEN': 'CHI', 'pick:2028:2:CHI': 'SAS'}, {'pick:2028:2:DEN': 'UTA', 'pick:2028:2:CHI': 'UTA'}):
            p = trade('2025-02-03', ('CHI', 'SAC', [pick(2028, 2, 'DEN own')]), ('SAS', 'SAC', [pick(2028, 2, 'CHI own')]))
            was = copy.deepcopy(p)
            self.assertEqual(L.notes_to_givers(p, holder), [])
            self.assertEqual(p, was)

    def test_other_years_other_rounds_and_sourced_picks_are_left_alone(self):
        p = trade('2025-02-03', ('CHI', 'SAC', [pick(2028, 2, 'DEN own'), pick(2029, 2, 'SAS own')]), ('SAS', 'SAC', [pick(2028, 1, 'CHI own'), dict(pick(2028, 2, 'CHI own'), whole=True)]))
        self.assertEqual(L.notes_to_givers(p, {'pick:2028:2:DEN': 'SAS'}), [])

    def test_sourced_picks_take_the_place_of_the_listed_ones(self):
        """The Joe trade: Dallas's 2031 second out, Detroit's own in; the player and a leg the page lacks are kept and added."""
        p, done = trade('2026-07-06', ('DET', 'OKC', [pick(2030, 2, 'MIN own'), pick(2031, 2, 'DAL own')]), ('OKC', 'DET', [player('Isaiah Joe')])), []
        L.set_picks(p, done)
        self.assertEqual(len(done), 1)
        self.assertEqual([(i['year'], i['note']) for i in p['legs'][0]['items']], [(2030, 'MIN own'), (2031, 'DET own')])
        self.assertEqual([i['name'] for i in p['legs'][1]['items']], ['Isaiah Joe'])
        other = trade('2026-07-06', ('DET', 'OKC', [pick(2031, 2, 'DAL own')]), ('OKC', 'DET', [player('Someone Else')]))
        L.set_picks(other, done)
        self.assertEqual((len(done), other['legs'][0]['items'][0]['note']), (1, 'DAL own'))

    def test_a_trade_from_the_players_only_file_waits_for_its_picks(self):
        """B694: Anthony Davis to Golden State came from NBA.com's file without the 2032 first that went the other way, and was graded for good."""
        davis = lambda: trade('2026-12-31', ('WAS', 'GSW', [player('Anthony Davis')]), ('GSW', 'WAS', [player('Draymond Green'), player('Moses Moody'), player('Kristaps Porzi\u0146\u0123is')]))
        p, other, done = davis(), trade('2026-12-31', ('WAS', 'GSW', [player('Someone Else')]), ('GSW', 'WAS', [player('Another Man')])), []
        L.feed_picks([p, other], done)
        self.assertEqual((p['picks_open'], other['picks_open'], len(done)), (False, True, 1))
        self.assertEqual([(i['year'], i['round'], i['note']) for i in p['legs'][1]['items'] if i['kind'] == 'pick'], [(2032, 1, 'GSW own; unprotected')])
        self.assertEqual(len(p['legs'][1]['items']), 4)
        self.assertEqual(L.hand_number(p), L.hand_number(davis()))         # its page address stays

    def test_a_hand_entry_keeps_its_number(self):
        """B652: numbered by its day, teams and players, whatever is added before it, and whatever its picks are corrected to."""
        a = trade('2026-09-08', ('NOP', 'MEM', [player('Micah Peavy'), pick(None, 2, 'NOP own')]), ('MEM', 'NOP', [player('Taj Gibson')]))
        b = trade('2026-09-08', ('MEM', 'NOP', [player('Taj Gibson')]), ('NOP', 'MEM', [pick(2031, 2, 'TOR own'), player('Micah Peavy')]))
        self.assertEqual(L.hand_number(a), L.hand_number(b))
        self.assertNotEqual(L.hand_number(a), L.hand_number(dict(a, date='2026-09-09')))
        self.assertNotEqual(L.hand_number(a), L.hand_number(trade('2026-09-08', ('NOP', 'MEM', [player('Micah Peavy')]))))

    def test_every_entry_says_where_it_is_from(self):
        for t in facts.TRADE_PICKS:
            self.assertTrue(len(t['sources']) >= 2 and all(u.startswith('https://') for u in t['sources']) and t['says'] and t['legs'], t['date'])
            for frm, to, items in t['legs']:
                self.assertTrue(frm != to and all(i[0] in ('pick', 'swap', 'right') and 2026 < i[1] < 2034 and i[2] in (1, 2) for i in items))


# read by hand from Hoops Rumors' trade lists and the teams' releases (Dec 30, 2026): {(day, giver, receiver): the picks}
BY_HAND = {
    ('2025-02-03', 'CHI', 'SAC'): ['2028:2:CHI'],
    ('2026-06-23', 'OKC', 'MEM'): ['2030:2:MIA', '2033:2:OKC'],
    ('2026-06-23', 'DET', 'MEM'): ['2029:2:DET', '2031:2:DAL', '2032:2:DET'],
    ('2026-06-24', 'HOU', 'NYK'): ['2029:2:SAC'],
    ('2026-07-06', 'HOU', 'CHO'): ['2027:2:MEM', '2028:2:HOU', '2033:2:HOU'],
    ('2026-07-06', 'CHO', 'HOU'): [],
    ('2026-07-06', 'DET', 'OKC'): ['2030:2:MIN', '2031:2:DET'],
    ('2024-02-08', 'POR', 'BOS'): ['2027:2:POR'],                      # Dalano Banton: left out by the source (B654)
    ('2026-07-13', 'CHO', 'PHO'): ['2027:2:BOS', '2029:1:MIN'],        # Miles Bridges: the first left out (B653)
    ('2026-07-13', 'PHO', 'CHO'): ['2033:1:PHO'],
    ('2026-07-28', 'PHI', 'LAC'): ['2027:2:GSW'],                      # Johni Broome: left out (B653)
    ('2026-07-08', 'DAL', 'MEM'): ['2029:2:HOU', '2030:1:GSW'],
    ('2026-07-08', 'DAL', 'WAS'): ['2033:2:DAL'],
    ('2026-07-08', 'DET', 'LAC'): ['2030:2:DET'],
    ('2026-07-08', 'DET', 'MIL'): ['2027:2:DAL', '2027:2:MIL'],
    ('2026-07-08', 'MEM', 'DET'): ['2029:2:DET', '2031:2:DAL', '2032:2:DET'],
    ('2026-07-08', 'WAS', 'MEM'): ['2029:2:LAL', '2032:2:WAS/MEM', '2033:2:WAS'],
    ('2026-07-19', 'ATL', 'DAL'): ['2027:2:ATL'],
    ('2026-07-19', 'DAL', 'OKC'): ['2027:2:CHI'],
    ('2026-07-19', 'ATL', 'OKC'): ['2031:2:ATL', '2031:2:HOU/ATL', '2032:2:ATL'],
    ('2026-09-08', 'NOP', 'MEM'): ['2031:2:TOR', '2032:2:NOP/MEM'],
    ('2026-12-31', 'GSW', 'WAS'): ['2032:1:GSW'],                      # Anthony Davis: NBA.com's file has the players only (B694)
}

# who may end up with each traded 2027 pick, read from Hoops Rumors' two lists (https://www.hoopsrumors.com/2026/09/traded-first-round-picks-for-2027-nba-draft.html and
# facts.SECONDS_2027) on Dec 30, 2026: our books must have it with one of them, and every pick that is not here with its own team (B654)
LIST_DAY = '2026-12-30'
LIST_2027 = {
    '1:ATL': 'SAS', '1:CLE': 'MEM UTA PHO', '1:DAL': 'CHO', '1:DEN': 'OKC LAC TOR', '1:LAL': 'MEM', '1:MIA': 'CHO', '1:MIL': 'NOP ATL', '1:MIN': 'MEM UTA PHO', '1:NYK': 'BRK NOP', '1:PHO': 'HOU',
    '1:SAS': 'SAC OKC', '2:ATL': 'DAL', '2:BOS': 'UTA PHO', '2:BRK': 'WAS MIL', '2:CHI': 'OKC', '2:CHO': 'SAC OKC', '2:CLE': 'CHI', '2:DAL': 'WAS MIL', '2:DEN': 'UTA', '2:GSW': 'PHI WAS',
    '2:HOU': 'PHI NOP NYK SAS MIA WAS', '2:IND': 'PHI NOP NYK SAS MIA WAS', '2:LAC': 'UTA', '2:LAL': 'NOP MEM', '2:MEM': 'CHO', '2:MIA': 'PHI NOP NYK SAS MIA WAS', '2:MIN': 'POR', '2:NOP': 'CHO POR HOU',
    '2:OKC': 'PHI NOP NYK SAS MIA WAS', '2:ORL': 'UTA PHO', '2:PHO': 'PHI WAS', '2:POR': 'CHO POR HOU', '2:UTA': 'IND', '2:WAS': 'NYK',
}


@unittest.skipUnless(BUILT, 'needs the built ledger (python3 tests_trade_picks.py built)')
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load = lambda f: json.load(open(os.path.join(OUT, f)))
        cls.E, cls.A = load('ledger_events.json'), load('ledger_assets.json')
        # the San Antonio-Sacramento leg of the Fox trade holds older picks too: only its 2028 second is checked, below
        cls.went = collections.defaultdict(list)
        for e in cls.E:
            if e['kind'] == 'trade' and e['asset'].startswith(('pick:', 'swap:')):
                cls.went[(e['date'], e['from'], e['to'])].append(':'.join(e['asset'].split(':')[1:4]))

    def test_the_picks_that_moved(self):
        last = max(d for d, _, _ in self.went)             # books as of an earlier day have only the trades made by then
        for k, want in BY_HAND.items():
            if k[0] > last:
                continue
            self.assertEqual(sorted(self.went.get(k, [])), want, k)
        self.assertIn('2028:2:DEN', self.went[('2025-02-03', 'SAS', 'SAC')])

    def test_hand_entries_are_numbered_by_what_they_are(self):
        """B652: no trade of ours carries a running number, which moved (and its saved grade and links with it) as the source's pages grew."""
        ours = [t['tx'] for t in json.load(open(os.path.join(OUT, 'ledger_trades.json'))) if t['agreed_basis'] == 'press']
        self.assertGreaterEqual(len(ours), 11)
        self.assertEqual([t for t in ours if not t.split(':')[2].startswith('h')], [])

    def test_no_grade_is_kept_while_the_picks_are_not_known(self):
        """B694: a trade from NBA.com's players-only file has its picks in facts.TRADE_PICKS, or is marked and its grades are not stored."""
        T = json.load(open(os.path.join(OUT, 'ledger_trades.json')))
        told = {(t['date'], f) for t in facts.TRADE_PICKS for f, _, _ in t['legs']} | {t['date'] for t in facts.TRADE_PICKS if not t['legs']}
        feed = [t for t in T if L.NBA_FEED in (t['source'] or '')]
        self.assertEqual([t['tx'] for t in feed if not t.get('picks_open') and t['date'] not in told and not any((t['date'], lg['from']) in told for lg in t['legs'])], [])
        waiting = {t['tx'] for t in feed if t.get('picks_open')}
        ids = {d['decision_id'] for d in json.load(open(os.path.join(OUT, 'gm_decisions.json'))) if d.get('tx') in waiting}
        for f in ('frozen_at_time.json', 'frozen_titles_at_time.json'):
            if os.path.exists(os.path.join(OUT, f)):
                self.assertEqual(sorted(ids & set(json.load(open(os.path.join(OUT, f))))), [], f)

    def test_who_held_them_before(self):
        """The second reading: each giver held what it gave, on moves booked from other trades. One gap is left, the Lakers' 2029
        second, which our books last have in Portland."""
        gap = {(e['date'], e['asset']) for e in self.E if e['kind'] == 'repair' and any(e['date'] == d for d, _, _ in BY_HAND)}
        ours = {(d, 'pick:' + a) for (d, _, _), v in BY_HAND.items() for a in v if '/' not in a}
        self.assertEqual(gap & ours, {('2026-07-08', 'pick:2029:2:LAL'), ('2026-07-06', 'pick:2028:2:HOU')})

    def test_every_2027_pick_is_with_a_team_that_may_get_it(self):
        """B654: seven 2027 seconds sat with, or came from, the wrong team, because the source did not say whose they were. All sixty picks of
        that draft against Hoops Rumors' lists; and no group of picks is booked twice to one of the teams that share it."""
        at = {}
        for e in self.E:
            if e['asset'].startswith('pick:2027:') and e['date'] <= LIST_DAY:
                at[e['asset'][10:]] = e['to']
        teams = {t for v in LIST_2027.values() for t in v.split()} | {k[2:] for k in LIST_2027}
        off = {}
        for r in '12':
            for t in teams:
                k = f'{r}:{t}'
                if at.get(k, t) not in LIST_2027.get(k, t).split():
                    off[k] = at.get(k, t)
        self.assertEqual(off, {})
        for a, b, one, other in (('BOS', 'ORL', 'UTA', 'PHO'), ('BRK', 'DAL', 'WAS', 'MIL'), ('NOP', 'POR', 'CHO', 'HOU')):
            self.assertEqual({at[f'2:{a}'], at[f'2:{b}']}, {one, other}, (a, b))
        self.assertEqual(sorted(at[f'2:{t}'] for t in ('OKC', 'HOU', 'IND', 'MIA')), ['MIA', 'NOP', 'NYK', 'PHI'])      # the best to the worst of the four, one each

    def test_no_note_with_another_giver(self):
        """From 2024-25 on, no trade has a team giving a pick our books put in another giver's hands in that very trade."""
        at, bad = {}, []
        by = collections.defaultdict(list)
        for e in self.E:
            if e['kind'] == 'trade' and e['date'] >= '2024-07-01' and e['asset'].startswith('pick:'):
                by[e['tx']].append(e)
        fix = {(e['tx'], e['asset']): e['from'] for e in self.E if e['kind'] == 'repair'}
        for tx, ev in by.items():
            for e in ev:
                held = fix.get((tx, e['asset']))
                if held and held != e['from'] and any(x['from'] == held and x['asset'].split(':')[1:3] == e['asset'].split(':')[1:3] for x in ev):
                    bad.append((tx, e['asset'], e['from'], held))
        self.assertEqual(bad, [])

    def test_a_top_55_protected_second_is_a_long_shot(self):
        """Detroit's 2030 second to the Clippers goes only at 56 to 60 (B650): worth a fraction of the same pick with no protection."""
        import snapshots as SN
        a = self.A['pick:2030:2:DET']
        self.assertEqual(SN.protection(a, '2026-07-08'), 55)
        p, u = SN.pick_value(2030, 2, 'DET', '2026-07-08', 55), SN.pick_value(2030, 2, 'DET', '2026-07-08')
        d = SN.slot_dist(2030, '2026-07-08', 2)['DET']
        self.assertAlmostEqual(p['p_convey'], float(d[56:].sum()), places=3)                 # by hand, from the chances
        self.assertLess(p['expected_v10'], .25 * u['expected_v10'])
        self.assertEqual(SN.protection(self.A['pick:2022:2:p=martity01'], '2023-01-01'), None)   # Golden State's protection, not Toronto's

    def test_a_second_that_rolls_over_a_year_is_not_a_long_shot(self):
        """"Top-35 protected in 2017 & unprotected in 2018" goes over either way: priced as a plain second. The same words with no later year are a protection."""
        import snapshots as SN
        a = lambda r, note: {'year': 2017, 'round': r, 'original_owner': 'MEM', 'notes': [note], 'notes_dated': [['2016-08-30', note]]}
        self.assertIsNone(SN.protection(a(2, '2017 2nd-rd pick is top-35 protected in 2017 & unprotected in 2018'), '2016-08-31'))
        self.assertEqual(SN.protection(a(2, '2017 2nd-rd pick is top-35 protected'), '2016-08-31'), 35)
        self.assertEqual(SN.protection(a(1, '2017 1st-rd pick is top-10 protected in 2017 & unprotected in 2018'), '2016-08-31'), 10)

    def test_the_protected_firsts_of_2027_are_priced_with_their_protection(self):
        """B651: the source leaves out that five firsts still to come are protected, or how far. From Hoops Rumors' list of the traded 2027 firsts:
        {whose: (the best slot that goes, the day it was traded)}. Less than the same pick with no protection, by the chance it does not go."""
        import snapshots as SN
        for t, (first, day) in {'LAL': (5, '2023-02-09'), 'DAL': (3, '2024-02-08'), 'DEN': (6, '2022-06-23'), 'SAS': (17, '2025-06-25'), 'MIA': (15, '2024-01-23')}.items():
            a = dict(self.A[f'pick:2027:1:{t}'], id=f'pick:2027:1:{t}')
            lad = SN.terms_as_of(a, day)
            self.assertEqual(lad[0][2027], (first, 30), t)
            v, plain = SN.ladder_value(lad, t, day), SN.pick_value(2027, 1, t, day)
            self.assertLess(v['expected_v10'], plain['expected_v10'], t)
            self.assertAlmostEqual(v['p_by_year'][2027], float(SN.slot_dist(2027, day, 1)[t][first:31].sum()), delta=.06, msg=t)       # by hand, from the chances
        early = dict(self.A['pick:2027:1:SAS'], id='pick:2027:1:SAS')
        self.assertIsNone(SN.terms_as_of(early, '2025-02-03'))                  # San Antonio to Sacramento: the whole pick; the protection began in June

    def test_the_warriors_first_is_protected(self):
        """Top-20 protected in 2030, a second if it does not go: less than the same pick unprotected, more than a second."""
        import snapshots as SN
        a, day = self.A['pick:2030:1:GSW'], '2026-07-08'
        v = SN.ladder_value(SN.terms_as_of(a, day), 'GSW', day)
        self.assertLess(v['expected_v10'], .8 * SN.pick_value(2030, 1, 'GSW', day)['expected_v10'])
        self.assertGreater(v['expected_v10'], SN.pick_value(2030, 2, 'GSW', day)['expected_v10'])


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]] + [a for a in sys.argv[1:] if a != 'built'])
