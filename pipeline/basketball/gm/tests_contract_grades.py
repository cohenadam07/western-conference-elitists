"""
tests_contract_grades.py: extensions and running contracts graded on every season they cover (B457).

The rules on made-up seasons, the night's gate, and hand-checked deals in the grades on file. Seconds; no network.

    python3 tests_contract_grades.py
"""
import gzip
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
C = os.path.join(HERE, '..', 'contracts')
sys.path[:0] = [HERE, C]
# gm_model asks where GM Savant's working files are as it loads. They are not in git and no test here reads them, so on a
# machine without them (Bug checks) it is pointed at an empty ledger.
try:
    import gm_path
    gm_path.out()
except SystemExit:
    os.environ['GM_OUT'] = tempfile.mkdtemp()
    with open(os.path.join(os.environ['GM_OUT'], 'ledger_events.json'), 'w') as f:
        f.write('[]')
import contract_grades as CG  # noqa: E402
import gm_model as GM  # noqa: E402
import salary_slots as SAL  # noqa: E402

FEED = os.path.join(C, 'data', 'gm_feed')
GRADES = json.load(open(os.path.join(FEED, 'contract_grades.json')))
BY = {(c['br_id'], c['signed']): c for c in GRADES['contracts']}


class Rules(unittest.TestCase):
    def test_an_option_goes_the_way_of_the_side_that_holds_it(self):
        g = lambda v, how, dollars=None: GM.counted(v, {'open': how, 'guaranteed': dollars}, 100_000)
        self.assertEqual([g(50, 'team'), g(-50, 'team')], [50, 0])                 # a team keeps a good season and drops a bad one
        self.assertEqual([g(50, 'player'), g(-50, 'player')], [0, -50])            # a player leaves a cheap one and takes a rich one
        self.assertEqual([g(50, 'mutual'), g(-50, 'mutual')], [0, 0])
        self.assertEqual([g(-90, 'guarantee', 5_000_000), g(-30, 'guarantee', 5_000_000), g(-90, 'guarantee')], [-50, -30, 0])      # waived: only what was guaranteed is owed
        self.assertEqual([g(50, None), g(-50, None)], [50, -50])

    def test_a_star_costs_more_per_point(self):
        """The bend: flat below about 8% of the cap, steeper up to 25%, level after; and the choice of it on file is the one that missed least."""
        was, GM.SHAPE = GM.SHAPE, 'star'
        try:
            lo, hi = GM.STAR
            self.assertEqual([GM.bend(-20), GM.bend(lo), GM.bend(hi), GM.bend(hi + 200)], [0, 0, (hi - lo) / 100, (hi - lo) / 100])
            self.assertAlmostEqual(GM.bend(lo + 50), 0.5)
        finally:
            GM.SHAPE = was
        m = json.load(open(os.path.join(FEED, 'market_model.json')))
        self.assertEqual(m['price_shape'], GM.shape_kept(m['price_shape_oos_rmse']))
        self.assertLessEqual(m['price_shape_oos_rmse'][m['price_shape']], min(m['price_shape_oos_rmse'].values()) + GM.LEVEL)
        self.assertEqual([GM.shape_kept({'straight': a, 'square': b, 'star': 0.0480}) for a, b in ((0.0486, 0.0479), (0.0486, 0.0477), (0.0470, 0.0479))], ['star', 'square', 'straight'])
        by = {}                                    # a dollar buys the same points whoever is paid it: one price a summer and season
        for c in GRADES['contracts']:
            for r in c['seasons']:
                by.setdefault((c['signed'][:4] if c['signed'][5:] >= '06-15' else None, r['season']), set()).add(r['price_per_point'])
        self.assertLess(max(len(v) for k, v in by.items() if k[0]), 4)

    def test_the_model_is_picked_on_the_deals_it_grades(self):
        """B484: max deals and extensions counted in the test, the model's max held to what the player could get, and the better of the two kept."""
        m = json.load(open(os.path.join(FEED, 'market_model.json')))
        self.assertEqual(m['chosen'], min(m['chosen_on_oos_rmse'], key=m['chosen_on_oos_rmse'].get))
        self.assertEqual(GRADES['model'], m['chosen'])

    def test_who_carries_the_offense_counts_only_if_it_helps(self):
        """B508: counted when the next summers' pay is missed by less with it. A man's usage before he signed is all it may read."""
        m = json.load(open(os.path.join(FEED, 'market_model.json')))
        self.assertEqual(m['carry_kept'], m['carry_oos_rmse']['with'] < m['carry_oos_rmse']['without'])
        rows = [{'y': y, 'usg': u, 'poss': p, 'pos': 'Guard'} for y, u, p in ((2021, 30, 1000), (2022, 24, 2000), (2023, 28, 3000), (2024, 99, 3000))]
        usual = {(y, 'Guard'): 20 for y in range(2020, 2025)}
        want = (8 * 3000 + 4 * 2000 * 0.6 + 10 * 1000 * 0.36) / (3000 + 2000 * 0.6 + 1000 * 0.36 + 1000)
        self.assertAlmostEqual(GM.carried(rows, '2023-07-06', usual), want)
        self.assertAlmostEqual(GM.carried(rows, '2024-02-10', usual), want)           # in season: that season isn't finished
        self.assertEqual(GM.carried([], '2023-07-06', usual), 0)

    def test_as_it_turned_out_by_hand(self):
        """The grade as it turned out is its seasons': the grade, what he gave over the projection, and the load he carried over the one he was paid for."""
        for c in GRADES['contracts']:
            done = [r for r in c['seasons'] if r['realized'] is not None]
            self.assertTrue(all('load_after' in r for r in done) and not any('load_after' in r for r in c['seasons'] if r not in done), c['player'])
            if done:
                self.assertAlmostEqual(c['grade_turned_out'], sum(r['grade'] + r['realized'] - r['projected'] + r['load_after'] for r in done), delta=0.06, msg=c['player'])
        all_ = [r['load_after'] for c in GRADES['contracts'] for r in c['seasons'] if r['realized'] is not None]
        self.assertLess(abs(sum(all_) / len(all_)), 5)                               # no tilt: what one man adds another loses
        of = lambda br, day: next(c for c in GRADES['contracts'] if (c['br_id'], c['signed']) == (br, day))
        self.assertGreater(sum(r['load_after'] for r in of('gilgesh01', '2021-08-06')['seasons'] if r['realized'] is not None), 200)
        self.assertLess(sum(r['load_after'] for r in of('embiijo01', '2021-08-17')['seasons'] if r['realized'] is not None), -150)

    def test_the_value_tab_learns_from_finished_seasons_only(self):
        """B489: the list holds seasons to come too; NBA Savant's fit reads none of them, and no deal is lost that has a finished one."""
        sys.path.insert(0, os.path.join(C, '..', 'contract_value'))
        import forecast
        D = forecast.past_deals()
        self.assertFalse([1 for c in D for r in c['seasons'] if r.get('to_come') or r['season'] > GM.M.LAST_DONE])
        self.assertEqual(len(D), sum(any(not r.get('to_come') for r in c['seasons']) for c in GRADES['contracts']))
        self.assertEqual(sum(len(c['seasons']) for c in D), sum(not r.get('to_come') for c in GRADES['contracts'] for r in c['seasons']))

    def test_what_is_still_open(self):
        now = GM.M.nxt(GM.M.LAST_DONE)
        later = GM.M.nxt(now)
        self.assertIsNone(GM.still_open({'season': now, 'option': 'team', 'guarantee': None}))      # this season's option was used
        self.assertEqual(GM.still_open({'season': later, 'option': 'player', 'guarantee': None}), 'player')
        self.assertEqual(GM.still_open({'season': later, 'option': None, 'guarantee': 'partially guaranteed ($5,000,000)'}), 'guarantee')
        self.assertIsNone(GM.still_open({'season': later, 'option': None, 'guarantee': 'guaranteed'}))

    def test_caps_to_come(self):
        proj = json.load(open(os.path.join(C, 'data', 'cap_projections.json')))['seasons']
        s = max(proj)
        self.assertEqual(GM.cap_ahead(s), GM.M.cap(s) or proj[s]['salary_cap'])
        a, b = GM.cap_ahead(s), GM.cap_ahead(GM.M.nxt(s))
        self.assertTrue(1.0 < b / a <= 1.10, b / a)                                # never more than the cap may rise in a year


class Gate(unittest.TestCase):
    deal = lambda self, i, g=10.0, done=2: {'br_id': f'p{i}', 'team': 'X', 'signed': '2024-07-06', 'grade_turned_out': g, 'seasons_done': done}

    def test_the_same_grades_pass(self):
        old = [self.deal(i) for i in range(100)]
        self.assertEqual(CG.gate(old + [self.deal(200, None, 0)], old), [])

    def test_a_missing_input_stops_it(self):
        old = [self.deal(i) for i in range(100)]
        self.assertIn('lost their grade', CG.gate(old[:97], old)[0])
        self.assertIn('moved more than', CG.gate([self.deal(i, 10 if i > 4 else 90) for i in range(100)], old)[0])

    def test_a_season_that_finished_is_not_a_move(self):
        self.assertEqual(CG.gate([self.deal(i, 90, 3) for i in range(100)], [self.deal(i) for i in range(100)]), [])


class OnFile(unittest.TestCase):
    def test_hand_checked_deals(self):
        """First season, length and total as reported (Hoops Rumors' extension trackers)."""
        for br, day, start, years, pay in (('poeltja01', '2025-07-07', 2027, 3, 84_084_000), ('bridgmi01', '2025-08-01', 2026, 4, 150_000_000),
                                           ('duranke01', '2025-10-19', 2026, 2, 90_000_000), ('mitchdo01', '2026-07-08', 2027, 4, 275_968_000),
                                           ('mcdanja02', '2026-10-19', 2029, 1, 40_000_000), ('bookede01', '2025-07-10', 2028, 2, None)):      # his maximum moves with the cap
            seasons = [f'{y}-{str(y + 1)[2:]}' for y in range(start, start + years)]
            c = BY[(br, day)]
            self.assertEqual([s['season'] for s in c['seasons']], seasons, br)
            if pay:
                self.assertLess(abs(sum(s['pay'] for s in c['seasons']) - pay), 1000, br)

    def test_nothing_that_has_not_started_has_turned_out(self):
        last = GM.M.LAST_DONE
        n = 0
        for c in GRADES['contracts']:
            done = [s for s in c['seasons'] if s['season'] <= last]
            self.assertEqual(c['grade_turned_out'] is None, not c['seasons_done'], c['player'])
            self.assertLessEqual(c['seasons_done'], len(done), c['player'])
            self.assertTrue(all(s.get('to_come') for s in c['seasons'] if s['season'] > last), c['player'])
            self.assertLess(abs(sum(s['grade'] for s in c['seasons']) - c['grade']), 0.06 * len(c['seasons']) + 0.1, c['player'])
            n += any(s.get('to_come') for s in c['seasons'])
        self.assertGreater(n, 200)

    def test_an_extension_starts_when_it_was_said_to(self):
        rows = {(r['br_id'], r['date'], r['season']): r['seasons_under_contract'] for r in json.load(gzip.open(os.path.join(FEED, 'control.json.gz')))['rows']}
        self.assertEqual(rows[('bookede01', '2025-07-10', '2028-29')], 2)           # the feed had 2026-27, on the contract he already had
        self.assertEqual(rows[('bookede01', '2022-07-06', '2024-25')], 4)
        self.assertEqual(SAL.extension_start('player:bookede01', 'PHO', '2025-07-10'), 2029)
        self.assertEqual(SAL.extension_start('player:poeltja01', 'TOR', '2025-07-07'), 2028)
        self.assertIsNone(SAL.extension_start('player:nobody99', 'TOR', '2025-07-07'))

    def test_maximum_extensions_with_no_jump(self):
        """B499: these began a season or two too early, because the raise into a maximum extension looks like any other. By hand, from the reports."""
        for br, team, day, start, years in (('curryst01', 'GSW', '2024-08-29', 2027, 1), ('curryst01', 'GSW', '2021-08-06', 2023, 4), ('embiijo01', 'PHI', '2024-09-19', 2027, 3),
                                            ('antetgi01', 'MIL', '2023-10-23', 2026, 3), ('lillada01', 'POR', '2022-07-09', 2026, 2), ('townska01', 'MIN', '2022-07-07', 2025, 4)):
            self.assertEqual(SAL.extension_start(f'player:{br}', team, day), start, br)
            self.assertEqual(SAL._data()['terms'][(br, SAL._label(SAL._y(day)))], (start, years))

    def test_every_reported_extension_was_paid(self):
        """The trackers against the salary files, which come from elsewhere: each season of an extension has a salary on file, on any team."""
        T, paid = SAL._data()['terms'], {(b, int(x[:4]) + 1) for b, x, _ in SAL._data()['sal']}
        for c in json.load(open(os.path.join(SAL.DATA, 'contracts_current.json')))['contracts']:
            paid |= {(c['br_id'], int(x['season'][:4]) + 1) for x in c['seasons'] or [] if x['cap_hit']}
        missing = [(br, y) for (br, _), (y0, n) in sorted(T.items()) for y in range(y0, y0 + n) if (br, y) not in paid]
        self.assertGreater(len(T), 180)
        print(len(T), 'extensions as reported,', sum(n for _, n in T.values()), 'seasons; with no salary on file:', missing)
        self.assertLess(len(missing), 0.05 * sum(n for _, n in T.values()))



class Positions(unittest.TestCase):
    def test_every_position_counts_and_an_unknown_one_stops_it(self):
        """B612: the price was still asked whether a man was a Big, a position the data split into Forward and Center, so neither could count."""
        row = {'proj': 300, 'k': 1}
        c = lambda pos: {'age': 27, 'length': 3, 'carry': 0, 'summer': '2020-21', 'pos': pos}
        base = [tuple(GM.design([(c(p), row)], True, ['2020-21'])[0][0]) for p in GM.POS]
        self.assertEqual(len(set(base)), len(GM.POS))
        with self.assertRaises(ValueError):
            GM.design([(c('Big'), row)], True, ['2020-21'])
        self.assertEqual({r['pos'] for r in GRADES['contracts'] if r.get('pos')} - set(GM.POS), set())

if __name__ == '__main__':
    unittest.main()
