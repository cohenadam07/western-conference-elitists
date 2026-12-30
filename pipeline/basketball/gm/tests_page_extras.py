"""
tests_page_extras.py: what the page shows beside the grades (page_extras.py and build_page.py; Adam's walkthrough, Dec 29 2026).
Known men and trades by hand, each list added up again, and the build refusing data that is not whole.

    python3 tests_page_extras.py          # after build_page.py (reads out/ and public/gms)
"""
import collections, copy, glob, gzip, json, math, os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('GM_FACTS_ONLY', '1')
import page_extras as PX  # noqa: E402
import day_grades as DG  # noqa: E402
import draftstyle as DS  # noqa: E402

GR, GMS = PX.GR, os.path.abspath(os.path.join(HERE, '..', '..', '..', 'public', 'gms'))
read = lambda f: json.loads(gzip.open(f + '.gz').read() if os.path.exists(f + '.gz') else open(f).read())
D = json.load(open(os.path.join(HERE, 'out', 'gm_decisions.json')))
IDX = read(os.path.join(GMS, 'index.json'))
CARDS = {os.path.basename(f).split('.')[0]: read(f[:-3] if f.endswith('.gz') else f) for f in glob.glob(os.path.join(GMS, 'g', '*.json*'))}
PRESTI = CARDS['prestsa99x']['spells'][0]
LAM = IDX['meta']['titles']['lambda']
PLAYED = int(IDX['meta']['titles']['seasons'][-7:-3]) + 1        # the last finished season
year = lambda d: int(d['date'][:4])


class Honours(unittest.TestCase):
    def test_known_men(self):
        did = lambda br, team, day: {k: y for k, y, *_ in PX.highlights(f'player:{br}', team, day)}
        sga = did('gilgesh01', 'OKC', '2019-07-10')
        self.assertIn(2025, sga['title']); self.assertIn(2025, sga['mvp']); self.assertIn(2025, sga['fmvp'])
        self.assertEqual(min(sga['as']), 2023); self.assertEqual(min(sga['allnba']), 2023)
        self.assertTrue(next(x for x in PX.highlights('player:gilgesh01', 'OKC', '2019-07-10') if x[0] == 'as')[2:])          # his first
        self.assertEqual(did('adamsst01', 'OKC', '2013-06-27')['conf'], [2014, 2016])
        self.assertNotIn('as', did('hardeja01', 'OKC', '2009-06-25'))                 # an All-Star only after he left
        self.assertEqual(did('hardeja01', 'OKC', '2009-06-25')['finals'], [2012])
        self.assertEqual(did('gasolpa01', 'LAL', '2008-02-01')['title'], [2009, 2010])

    def test_a_hole_in_the_honours_stops_the_build(self):
        last = max(int(s['y']) for s in PRESTI['rosters']) - 1
        self.assertEqual(PX.check_honors(PX.HONORS, last), [])
        H = copy.deepcopy(PX.HONORS); H[next(p for p, by in H.items() if 'mvp' in by.get(last, ()))].pop(last)
        self.assertEqual([b[0] for b in PX.check_honors(H, last)], [last])

    def test_a_title_is_only_for_a_team_that_won_it(self):
        won = {(t, y) for (t, y), r in PX.RUN.items() if r == 'title'}
        self.assertEqual(collections.Counter(y for _, y in won).most_common(1)[0][1], 1)
        for c in CARDS.values():
            for d in c['decisions']:
                for a in d.get('in') or []:
                    for k, ys, *_ in a.get('did') or []:
                        if k == 'title':
                            self.assertTrue({(d['team'], y) for y in ys} <= won, d['label'])


class Pieces(unittest.TestCase):
    def test_the_pieces_add_up_to_the_grade(self):
        n = 0
        for d in D:
            if d['type'] in ('trade', 'sign-and-trade') and d['turned_out'] is not None:
                v = PX.piece_values(d)
                if v is not None:
                    self.assertAlmostEqual(sum(v.values()), d['turned_out'], delta=1); n += 1
        self.assertGreater(n, 4000)

    def test_as_the_page_adds_them(self):
        n = 0
        for c in CARDS.values():
            for d in c['decisions']:
                L = [a for a in (d.get('in') or []) + (d.get('out') or []) if a['kind'] in ('player', 'pick', 'swap')]
                if d['type'] == 'trade' and d['turned_out'] is not None and L and all('v' in a for a in L):
                    got = sum(a.get('v', 0) for a in d['in']) - sum(a.get('v', 0) for a in d['out'])
                    self.assertAlmostEqual(got, d['turned_out'], delta=1.5, msg=d['label']); n += 1
        self.assertGreater(n, 3000)


class Draft(unittest.TestCase):
    def test_positions_are_the_ones_in_the_data(self):                # B608: "Big" was gone from the data, and no forward or center could fill a need
        self.assertEqual(set(DS.POS), {r['pos'] for r in GR.ROWS if r.get('pos')})
        style = json.load(open(os.path.join(HERE, 'out', 'gm_draft_style.json')))
        self.assertEqual({v.get('need') for v in style.values() if v.get('need')} - set(DS.POS), set())

    def test_who_was_still_there(self):
        n = 0
        for c in CARDS.values():
            for s in c['spells']:
                L = ((s.get('detail') or {}).get('drafting') or {}).get('passed_on') or []
                self.assertEqual(L, sorted(L, key=lambda x: -x['counts']))
                for x in L:
                    self.assertAlmostEqual(x['counts'], x['by'] * math.exp(-(x['their_slot'] - x['slot'] - 1) / DG.FADE), delta=0.2); n += 1
        self.assertGreater(n, 300)
        bay = [x for x in CARDS['bayloel01x']['spells'][0]['detail']['drafting']['passed_on'] if x['took'] == 'Michael Olowokandi']
        self.assertTrue(bay and bay[0]['counts'] < bay[0]['by'] or bay[0]['their_slot'] == 2)

    def test_a_class_by_hand(self):
        P = lambda t, y, v: {'type': 'draft', 'team': t, 'date': f'{y}-06-26', 'turned_out': v}
        L = [P('AAA', 2000, 100), P('AAA', 2000, -20), P('BBB', 2000, 90), P('CCC', 2001, 10), P('AAA', 2002, 500), P('BBB', 2002, None)]
        self.assertEqual(PX.draft_classes(L), {('AAA', 2000): [80, 2, 2, 2, 3], ('BBB', 2000): [90, 1, 2, 1, 3], ('CCC', 2001): [10, 1, 1, 3, 3]})      # 2002 is too early for everyone

    def test_his_classes_add_up(self):
        S = collections.defaultdict(float)
        for d in CARDS['prestsa99x']['decisions']:
            if d['type'] == 'draft' and d['turned_out'] is not None:
                S[str(year(d))] += d['turned_out']
        for y, c in PRESTI['draft_classes'].items():
            self.assertAlmostEqual(c[0], S[y], delta=0.6)
        self.assertGreater(len(PRESTI['draft_classes']), 15)

    def test_shares_by_hand(self):
        mine = [(2000, {'pos': 'Guard', 'age': 19})] * 3 + [(2001, {'pos': 'Center', 'age': 22})] * 2
        every = {2000: [{'pos': 'Guard', 'age': 19}, {'pos': 'Center', 'age': 25}], 2001: [{'pos': 'Wing', 'age': 20}]}
        m = PX.draft_mix(mine, every)
        self.assertEqual(m['pos'], [['Guard', 0.6, 0.3], ['Wing', 0, 0.4], ['Forward', 0, 0], ['Center', 0.4, 0.3]])
        self.assertEqual(m['age'][0], ['19 or under', 0.6, 0.3]); self.assertEqual(m['age'][4], ['23 or over', 0, 0.3])
        self.assertIsNone(PX.draft_mix(mine[:4], every))


class Titles(unittest.TestCase):
    def test_the_columns_are_the_titles_expected_and_won(self):
        n = 0
        for c in CARDS.values():
            for s in c['spells']:
                T = s.get('title_seasons')
                if T and s.get('titles_expected') is not None:
                    self.assertAlmostEqual(sum(q * sh for y, q, _, sh in T if y <= PLAYED), s['titles_expected'], delta=0.02, msg=c['name'])
                    self.assertAlmostEqual(sum(sh for _, _, won, sh in T if won), s['titles_won'], delta=0.02, msg=c['name']); n += 1
        self.assertGreater(n, 250)
        self.assertEqual([y for y, _, won, _ in PRESTI['title_seasons'] if won], [2025])


class Report(unittest.TestCase):
    def test_its_rank_is_the_page_s(self):
        B = sorted(IDX['boards']['all'], key=lambda r: -(r['turned_out'][0] + LAM * r['turned_out'][1]))
        at = {(r['file'], r['team'], r['start']): i + 1 for i, r in enumerate(B)}
        n = 0
        for f, c in CARDS.items():
            for s in c['spells']:
                k = (f, s['team'], s['start'])
                if k in at:
                    said = re.search(r': (\d+)\w\w of (\d+) GM jobs', s['report_parts'][0][1])
                    self.assertEqual((int(said[1]), int(said[2])), (at[k], len(B)), c['name']); n += 1
        self.assertEqual(n, len(B))

    def test_no_part_is_empty_or_unfinished(self):
        for c in CARDS.values():
            for s in c['spells']:
                for h, t in s['report_parts']:
                    self.assertTrue(h and t.endswith('.') and not re.search(r'\bNone\b|\bnan\b|\{|\}|  ', t), (c['name'], h, t))


class Words(unittest.TestCase):
    def test_names_not_codes(self):
        import ledger_trees as LT
        self.assertEqual(LT.even('top-3 protected) ('), 'top-3 protected')
        self.assertEqual(LT.even('own (top-3 protected)'), 'own (top-3 protected)')
        self.assertEqual(LT.even('top-10 protected (becomes two'), 'top-10 protected becomes two')
        for c in CARDS.values():
            for s in c['spells']:
                for h, t in s['report_parts']:
                    self.assertNotRegex(t, r'\.\.|-0\.00', c['name'])
                    self.assertNotRegex(t, r'\b(NJN|SEA|VAN|KCK|SDC|NOH|NOK|WSB|CHH|OKC|BKN|NOP|MEM|SAC|LAC)\b', c['name'])
                for a in s['left_list'] + s['inherited_list']:
                    self.assertEqual(a['label'].count('('), a['label'].count(')'), a['label'])


class Labels(unittest.TestCase):
    def test_no_blank_year_or_round(self):
        """A pick whose year or round the source never gave says so: never "None 1st" or "round-None"."""
        def walk(o):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == 'label' and isinstance(v, str):
                        yield v
                    else:
                        yield from walk(v)
            elif isinstance(o, list):
                for v in o:
                    yield v if isinstance(v, str) else ''
                    if not isinstance(v, str):
                        yield from walk(v)
        for a in json.load(gzip.open(os.path.join(GMS, 'web.json.gz')))['assets']:
            self.assertNotRegex(a[0], r'\bNone\b|\bnan\b')
        for c in CARDS.values():
            for v in walk({'spells': c['spells'], 'decisions': [{k: v for k, v in d.items() if k != 'models'} for d in c['decisions']]}):
                self.assertNotRegex(v, r'\bround-None|\bNone\b|\bnan\b', c['name'])
            for d in c['decisions']:
                for x in d.get('low_confidence') or []:
                    self.assertNotRegex(x, r'\b(player|pick|swap):|pending the Contract|ledger', c['name'])


class Books(unittest.TestCase):
    def test_rosters_are_the_books(self):
        for c in CARDS.values():
            for s in c['spells']:
                P = {p['date']: p['value'] for p in s.get('portfolio') or []}
                for r in s.get('rosters') or []:
                    self.assertAlmostEqual(sum(r['mix'].values()), r['value'], delta=1)
                    self.assertAlmostEqual(P[r['date']], r['value'], delta=2, msg=(c['name'], r['date']))
                    self.assertEqual([a[2] for a in r['list']], sorted((a[2] for a in r['list']), reverse=True))
        o = next(r for r in PRESTI['rosters'] if r['y'] == 2012)
        self.assertTrue({'Kevin Durant', 'Russell Westbrook', 'James Harden', 'Serge Ibaka'} <= {a[1] for a in o['list'][:5]})

    def test_payroll_against_the_lines(self):
        B = {b['season']: b for b in PX.books('GSW', range(2015, 2025))}
        self.assertTrue(B['2022-23']['pay'] > B['2022-23']['tax'] > B['2022-23']['cap'])           # the Warriors' record tax bill
        self.assertGreater(B['2022-23']['bill'], 150e6)
        self.assertEqual((B['2022-23']['cap'], B['2022-23']['tax']), (123655000, 150267000))        # the league's announced lines

    def test_luck_has_every_ranked_job(self):
        n = len(IDX['boards']['all'])
        self.assertEqual(set(IDX['luck']), {'playoff', 'lottery', 'obvious', 'missed', 'grades'})
        for k, xs in IDX['luck'].items():
            self.assertEqual(xs, sorted(xs)); self.assertTrue(0.8 * n <= len(xs) <= n, (k, len(xs), n))

    def test_style_a_second_way(self):
        """Oklahoma City's age in 2024-25, by minutes, added up straight from the seasons."""
        L = [(r['age'], r['min'] * GR.SHARE[(r['id'], 2025)].get('OKC', 0)) for r in GR.ROWS if r['y'] == 2025 and (r['id'], 2025) in GR.SHARE and r.get('age') and r['min']]
        age = sum(a * m for a, m in L) / sum(m for _, m in L)
        import habits
        self.assertAlmostEqual(PX.team_styles(habits.arrivals(GR.E, GR.A))[('OKC', 2025)]['age'], age, places=6)
        self.assertTrue(24 < age < 26)                                                             # the youngest champion in decades
        for s in (s for c in CARDS.values() for s in c['spells']):
            for k, h in (s.get('roster_style') or {}).items():
                self.assertTrue(0 <= h['pct'] <= 100 and h['n'] >= 2, (k, h))


if __name__ == '__main__':
    unittest.main()
