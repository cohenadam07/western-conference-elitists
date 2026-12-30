"""tests_pay_class.py — sign-and-trades by evidence, picks priced by class, and trades after pay (Dec 22, 2026).

    python3 -W ignore tests_pay_class.py          (needs the built out/)
"""
import gzip, json, math, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
import classes  # noqa: E402
import context  # noqa: E402
import grade as G  # noqa: E402
import pay_buys  # noqa: E402
import trade_pay as P  # noqa: E402

D = {d['decision_id']: d for d in json.load(open(os.path.join(HERE, 'out', 'gm_decisions.json')))}
PAY = json.load(open(os.path.join(HERE, 'out', 'trade_pay.json')))['trades']


def moved(br, day):
    aid = f'player:{br}'
    return aid, next(k for k, x in enumerate(G.EV[aid]) if x[0] == day and x[2]['kind'] == 'trade')


def by_hand(y, share):
    """What pay of this share of the cap buys, read off the table between its two nearest rows."""
    pts = json.load(open(os.path.join(HERE, 'out', 'pay_buys.json')))[next(f'{a}-{b}' for a, b in pay_buys.ERAS if a <= y <= b)]
    if share <= pts[0][0]:
        return pts[0][1]
    k = next((n for n in range(1, len(pts)) if share <= pts[n][0]), len(pts) - 1)
    (a, p), (b, q) = pts[k - 1], pts[k]
    return p + (q - p) * (share - a) / (b - a)


class SignAndTrades(unittest.TestCase):
    def test_players_traded_under_contract_are_ordinary_trades(self):
        """B440: a jump in pay between two seasons had been read as a new deal."""
        for br, day in (('leonaka01', '2018-07-18'), ('anthoca01', '2018-07-25'), ('holidjr01', '2013-07-12'), ('holidjr01', '2020-11-23'),
                        ('horfoal01', '2020-12-08'), ('middlkh01', '2013-07-31'), ('oladivi01', '2017-07-06'), ('greenja05', '2025-07-06'), ('brogdma01', '2023-10-01')):
            self.assertFalse(G.signed_and_traded(*moved(br, day)), (br, day))

    def test_free_agents_signed_to_be_sent_on(self):
        for br, day in (('jamesle01', '2010-07-10'), ('boshch01', '2010-07-10'), ('nashst01', '2012-07-11'), ('butleji01', '2019-07-06'),
                        ('fournev01', '2021-08-17'), ('mcgratr01', '2000-08-03'), ('derozde01', '2024-07-08')):
            self.assertTrue(G.signed_and_traded(*moved(br, day)), (br, day))

    def test_every_listed_one_is_in_the_ledger(self):
        for r in json.load(open(os.path.join(HERE, 'sign_and_trades.json')))['deals']:
            self.assertTrue(any(x[0][:4] == str(r['year']) and x[2]['from'] == r['from'] and x[2]['to'] == r['to'] for x in G.EV[r['id']]), r)


    def test_published_ones_the_dates_would_miss(self):
        """Made in season (February 2008), or in the winter after the lockout (January 1999)."""
        for br, day in (('vanhoke01', '2008-02-19'), ('mckieaa01', '2008-02-01'), ('pippesc01', '1999-01-22'), ('kerrst01', '1999-01-21'), ('dampier01', '2004-08-24')):
            self.assertTrue(G.signed_and_traded(*moved(br, day)), (br, day))


class PickClasses(unittest.TestCase):
    F = json.load(open(classes.FILE))

    def test_better_than_one_price_out_of_sample(self):
        t = self.F['test']
        self.assertLess(t['class'], t['slot'])
        self.assertGreater(t['choice_r'], 0.1)

    def test_point_in_time(self):
        P_ = classes.players()
        for y, d in self.F['drafts'].items():
            self.assertEqual(d['fitted_on'], sum(x['y'] < int(y) for x in P_), y)
        self.assertEqual(min(self.F['drafts']), '2014')
        self.assertEqual(classes.class_factor(2013, 1), 1.0)

    def test_no_season_played_after_the_draft_is_read(self):
        """The drafts of November 2020 and July 2021 fell after June 30: with every later season deleted, the same values."""
        for y in (2020, 2021):
            rows = [x for x in classes.players() if x['y'] < y]
            a = [classes.known(G, x, G.DRAFT_DATE[y]) for x in rows]
            kept = {k: G.VAL.pop(k) for k in list(G.VAL) if k[1] > y}
            try:
                self.assertEqual(a, [classes.known(G, x, G.DRAFT_DATE[y]) for x in rows], y)
            finally:
                G.VAL.update(kept)

    def test_every_first_rounder_is_in_the_ledger(self):
        slots = {tuple(G.A[a]['drafted'][:2]) for a in G.DRAFT_DAY}
        self.assertEqual([x['name'] for x in classes.players() if (x['y'], x['pick']) not in slots], [])

    def test_as_it_turned_out_uses_the_usual_slot(self):
        """Zion Williamson gave more than a No. 1 pick usually does: his class being strong does not turn that into a minus."""
        d = next(d for d in D.values() if d['type'] == 'draft' and d['player_br'] == 'willizi01')
        self.assertAlmostEqual(d['turned_out'], d['outcome'] - d['slot_ordinary'], delta=0.11)
        self.assertGreater(d['turned_out'], 0)

    def test_never_worth_less_than_the_next_pick(self):
        for y, d in self.F['drafts'].items():
            self.assertTrue(all(a >= b - 0.11 for a, b in zip(d['class_value'], d['class_value'][1:])), y)

    def test_wembanyama_and_risacher(self):
        """The case Adam gave: the first pick of 2023 was worth more than the first pick of 2024."""
        a, b = self.F['drafts']['2023'], self.F['drafts']['2024']
        self.assertGreater(a['class_value'][0], 1.4 * b['class_value'][0])
        self.assertGreater(a['own_value']['1'], 2 * b['own_value']['1'])

    def test_a_pick_prices_the_draft_grade(self):
        """By hand, from the file: at the time = (his value - the class value of the slot) / the ordinary slot, on ten seasons."""
        n = 0
        for d in D.values():
            if d['type'] == 'draft' and d['agreed'] >= '2014' and d['slot'] <= 30:
                x = self.F['drafts'][d['agreed'][:4]]; k = d['slot']
                want = (x['own_value'][str(k)] - x['class_value'][k - 1]) / max(25, x['ordinary'][k - 1]) * d['slot_ordinary']
                self.assertAlmostEqual(d['at_time'], want, delta=1.0, msg=d['player'])
                n += 1
        self.assertGreater(n, 380)


class FirstContracts(unittest.TestCase):
    """B481 (Adam, Dec 23, 2026: "why are we grading draft picks double?"): a pick is graded once."""
    R = [d for d in D.values() if d['type'] == 're-signing']

    def of(self, br, day):
        return next(d for d in self.R if d['asset'] == f'player:{br}' and d['agreed'] == day)

    def test_by_hand(self):
        for br, day, why in (('flaggco01', '2025-07-02', G.WITH_PICK), ('wembavi01', '2023-07-01', G.WITH_PICK), ('holmgch01', '2022-07-01', G.WITH_PICK),
                             ('jokicni01', '2015-07-12', G.WITH_PICK)):                  # Jokic: a year in Serbia first
            d = self.of(br, day)
            self.assertEqual((d['at_time'], d['turned_out'], d['at_time_note']), (None, None, why), br)
        self.assertGreater(self.of('jokicni01', '2018-07-09')['turned_out'], 0)          # his second contract is a re-signing

    def test_every_one_a_second_way(self):
        """From each man's draft, his signings and his first NBA season: the first signing by the team that held his rights, before he played."""
        want = set()
        for a, ev in G.EV.items():
            if not a.startswith('player:'):
                continue
            days, first = [e['date'] for _, _, e in ev if e['kind'] == 'drafted'], None
            if not days:
                continue
            for _, _, e in ev:
                if e['date'] >= days[-1] and e['kind'] in ('sign', 're-sign', 'claim', 'waive', 'release'):
                    first = e                                             # cut before he signed (Carl Henry, 1984): taking him back is a new decision
                    break
            played = [y for (v, y), x in G.VAL.items() if v == G.vid_of(a) and x is not None and y > int(days[-1][:4])] if first and first['kind'] == 're-sign' else []
            if first and first['kind'] == 're-sign' and not any(y < G.season_of(first['date']) for y in played):
                want.add((a, first['date']))
        got = {(d['asset'], d['agreed']) for d in self.R if d.get('first_deal')}
        self.assertEqual(got, want)
        self.assertGreater(len(got), 700)

    def test_in_no_total(self):
        import gm5, habits
        for d in self.R:
            if d.get('first_deal'):
                self.assertEqual((gm5.skill_of(d), dict(habits.counts(d, G.A)), d['additive']), ([], {}, False))
        self.assertEqual([d['player'] for d in self.R if d.get('first_deal') and d.get('titles_turned_out')], [])


class AfterPay(unittest.TestCase):
    def test_contracts_as_signed_that_day(self):
        """Not run on into a later deal (first five), and carried through an extension already signed (last two)."""
        for br, frm, day, n in (('paulch01', 'NOP', '2011-12-14', 2), ('irvinky01', 'BRK', '2023-02-06', 1), ('siakapa01', 'TOR', '2024-01-17', 1), ('hardeja01', 'PHI', '2023-11-01', 1),
                                ('leonaka01', 'SAS', '2018-07-18', 1), ('davisan02', 'LAL', '2025-02-02', 4), ('jacksja02', 'MEM', '2026-02-03', 5)):
            self.assertEqual(P.contract(f'player:{br}', frm, day), n, (br, day))

    def test_a_man_who_never_signed_does_not_hide_the_trade(self):
        for day, team in (('2023-02-09', 'BRK'), ('2025-02-06', 'MIL')):          # Juan Pablo Vaulet's rights in Kevin Durant's trade; Mathias Lessort's and Hugo Besson's
            self.assertTrue([1 for d in D.values() if d['type'] == 'trade' and d['agreed'] == day and d['team'] == team and 'note' not in PAY[d['decision_id']]], (day, team))

    def test_two_sides_add_up_to_zero(self):
        tx = {}
        for i, p in PAY.items():
            if i in D:
                tx.setdefault(D[i]['tx'], []).append(p)
        sides = {}
        for d in D.values():
            if d['type'] == 'trade' and d['agreed'] >= '2005-07-01':
                sides[d['tx']] = sides.get(d['tx'], 0) + 1
        n = 0
        for t, L in tx.items():
            if len(L) == sides[t] > 1 and all('note' not in p for p in L):
                self.assertLess(abs(sum(p['turned_out'] for p in L)), 1, t)
                self.assertLess(abs(sum(p['at_time'] or 0 for p in L)), 1, t)
                n += 1
        self.assertGreater(n, 800)

    def test_the_cost_by_a_second_route(self):
        """Value less after-pay value is the points his pay buys: refigured from the salary file alone, for every player a
        trade sent out who had one full season left before it began."""
        sal, cap = {}, {}
        for r in json.load(open(os.path.join(HERE, '..', 'contracts', 'data', 'salaries_history.json')))['rows']:
            if r['cap_hit']:
                sal.setdefault((r['br_id'], int(r['season'][:4]) + 1), {})[r['team']] = r['cap_hit']
        th = json.load(open(os.path.join(HERE, '..', 'contracts', 'cba_thresholds.json')))['seasons']
        n = 0
        for i, p in PAY.items():
            d = D.get(i)
            if not d or 'note' in p or d['agreed'][5:7] not in ('07', '08') or d['agreed'] >= '2025-07' or p['at_time'] is None:
                continue
            for aid, sg, at, _ in p['parts']:
                if not aid.startswith('player:') or G.rights_window(aid, d['agreed']):
                    continue
                y = G.season_of(d['agreed'])
                e = next(e for e in G.BYTX[d['tx']] if e['asset'] == aid)
                if P.contract(aid, e['from'], d['agreed']) != 1 or len(sal.get((aid[7:], y), {})) != 1:
                    continue
                s = f'{y - 1}-{str(y)[2:]}'
                c = th[s]['salary_cap']['value']
                cost = [by_hand(y, next(iter(sal[(aid[7:], y)].values())) / c)]
                worth = G.pv(aid, d['agreed'])[0].get(y, 0.0)
                self.assertTrue(any(abs(worth - at - q) < 1 for q in cost), (d['date'], aid, worth, at, cost))
                n += 1
        self.assertGreater(n, 100)

    def test_a_man_paid_what_he_is_worth_counts_nothing(self):
        """Era by era, players of every price: what they gave, less what pay equal to their worth buys, averages out to nothing."""
        S = pay_buys.seasons()
        for a, b in pay_buys.ERAS:
            for lo, hi in ((0.05, 0.12), (0.12, 0.25), (0.25, 0.60)):
                gap = [v - by_hand(y, w) for y, w, v, _ in S if a <= y <= b and lo <= w < hi]
                self.assertGreater(len(gap), 40)
                self.assertLess(abs(sum(gap) / len(gap)), 8, (a, lo))           # a quarter of a win

    def test_the_worth_is_the_value_tabs(self):
        """pay_buys.py's worth of a season against title_price.share, the Value tab's own function."""
        import title_price as T
        W, n, used = {(y, name): w for y, w, _, name in pay_buys.seasons()}, 0, set()
        court = {s: json.load(open(os.path.join(HERE, '..', '..', '..', 'public', 'contract-value', 'court', s + '.json'))) for s in ('2005-06', '2015-16', '2025-26')}
        for r in json.load(open(os.path.join(HERE, 'out', 'model_seasons.json'))):
            if r['y'] in (2006, 2016, 2026) and r['gp'] and r['min'] / r['gp'] > 34:
                want = T.share(r['season'], r['rating'], r['min'] / r['gp'], min(82, 82 * r['gp'] / r['team_games']),
                               usage=court[r['season']][str(r['id'])][5])
                used.add(round(court[r['season']][str(r['id'])][5], 2))
                self.assertAlmostEqual(W[(r['y'], r['name'])], want, places=6)
                n += 1
        self.assertGreater(n, 60)
        self.assertGreater(len(used), 50)                                    # the usage is there, not a column of zeros

    def test_who_carries_the_offense_is_on_file(self):
        """Every season priced has its man's usage in the Value tab's file: none falls back on the average."""
        rows = [r for r in json.load(open(os.path.join(HERE, 'out', 'model_seasons.json'))) if 2006 <= r['y'] <= 2026 and r['gp']]
        have = {s: pay_buys.carries(s) for s in {r['season'] for r in rows}}
        self.assertEqual([(r['name'], r['y']) for r in rows if str(r['id']) not in have[r['season']]], [])

    def test_more_pay_buys_more_and_the_minimum_nothing(self):
        for e, pts in P.BUYS.items():
            v = [p for _, p in pts]
            self.assertEqual(v, sorted(v))
            y = int(e[:4])
            self.assertEqual([P.bought(y, P.minimum(y, k)) for k in range(3)], [0, 0, 0])              # a one-year minimum counts as two years' service at most
            self.assertTrue(15 < P.bought(y, 0.02) < 30, e)                                            # $3 million is more than the minimum: about two thirds of a win
            self.assertGreater(P.bought(int(e[:4]), 0.35), 3 * P.bought(int(e[:4]), 0.10))


class ThePriceOfADeal(unittest.TestCase):
    def test_no_deal_sets_its_own_price(self):
        """B500: what the market would have paid Jalen Brunson in 2022 comes from every deal but his. His fit again by hand gives the grade on file,
        and the same with his own pay doubled."""
        import contextlib, io
        os.environ['GM_OUT'] = os.path.join(HERE, 'out')
        sys.path.insert(0, os.path.join(HERE, '..', 'contracts'))
        import gm_model as GM
        with contextlib.redirect_stdout(io.StringIO()):
            import build_tab as T
        cs, m = GM.build(T), json.load(open(os.path.join(HERE, 'out', 'market_model.json')))
        c = next(x for x in cs if x['br_id'] == 'brunsja01' and x['team'] == 'NYK')
        filed = next(x for x in json.load(open(os.path.join(HERE, 'out', 'contract_grades.json')))['contracts'] if (x['br_id'], x['team'], x['signed']) == ('brunsja01', 'NYK', c['date']))
        GM.CARRY = m['carry_kept']
        GM.SHAPE = m['price_shape'] if m['price_shape'] != 'straight' else None
        for times in (1, 2):
            for r in c['rows']:
                r['share'] *= times
            rest = [p for p in GM.fit_rows(cs, True) if p[0]['summer'] <= c['summer'] and p[0] is not c]
            got = GM.Tobit(m['position_kept'], m['ridge_lambda']).fit(rest).predict([(c, r) for r in c['rows']])
            for v, r, x in zip(got, c['rows'], filed['seasons']):
                self.assertAlmostEqual(v * r['cap'], x['predicted_pay'], delta=2, msg=x['season'])


    def test_who_carried_the_offense_by_hand(self):
        """B508: the usage behind a deal, worked out again from the season totals: three seasons finished before he signed, none after. Jamal Murray
        signed in September 2024, a year before his extension starts: the season in between is not in it."""
        rows = json.load(open(os.path.join(HERE, 'out', 'model_seasons.json')))
        ids = {r['br_id']: r['id'] for r in rows if r['br_id']}
        filed = {(c['br_id'], c['signed']): c for c in json.load(open(os.path.join(HERE, 'out', 'contract_grades.json')))['contracts']}
        n = 0
        for (br, day), last in ((('murraja01', '2024-09-11'), 2024), (('brunsja01', '2022-07-12'), 2022), (('goberru01', '2020-12-20'), 2020), (('cunnica01', '2024-07-10'), 2024)):
            top = bottom = 0.0
            for back, weight in enumerate((1, 0.6, 0.36)):
                for r in (x for x in rows if x['id'] == ids[br] and x['y'] == last - back):
                    same = [x for x in rows if x['y'] == r['y'] and x['pos'] == r['pos']]
                    top += weight * r['poss'] * (r['usg'] - sum(x['usg'] * x['poss'] for x in same) / sum(x['poss'] for x in same))
                    bottom += weight * r['poss']
            self.assertAlmostEqual(filed[(br, day)]['carry'], top / (bottom + 1000), delta=0.01, msg=br)
            n += 1
        self.assertEqual(n, 4)
        self.assertGreater(filed[('cunnica01', '2024-07-10')]['carry'], 4)
        self.assertLess(filed[('goberru01', '2020-12-20')]['carry'], 0)


class SeasonsLeft(unittest.TestCase):
    def test_seasons_left_on_an_extension(self):
        """Traded with an extension signed: Denver sent out Aaron Gordon in December 2026 with three seasons left, and the file had none."""
        for br, team, day, left in (('gordoaa01', 'DEN', '2026-12-16', 3), ('smartma01', 'BOS', '2023-06-23', 4), ('doncilu01', 'DAL', '2025-02-02', 3), ('lillada01', 'POR', '2023-09-27', 4)):
            self.assertEqual(P.contract(f'player:{br}', team, day), left, br)


class WhatTheJobCameWith(unittest.TestCase):
    def test_oklahoma_city_by_hand(self):
        """The market and worth ranks counted from the lists; the stars counted again from the decision log."""
        m = context.M
        with gzip.open(os.path.join(HERE, '..', '..', '..', 'public', 'gms', 'g', 'prestsa99x.json.gz')) as f:
            x = json.load(f)['spells'][0]['context']
        self.assertEqual(x['market_rank'], sorted(m['tv_homes'].values(), reverse=True).index(m['tv_homes']['OKC']) + 1)
        self.assertEqual(x['worth_rank'], sorted(m['worth'].values(), reverse=True).index(m['worth']['OKC']) + 1)
        n = [d for d in D.values() if d['type'] == 'signing' and d['team'] == 'OKC' and (d['at_time'] or 0) >= 300 and '1997-06-07' <= d['agreed'] < '2007-06-07']
        self.assertEqual((x['stars_before'], x['stars_from'], x['stars_to']), (len(n), 1998, 2007))

    def test_every_team_has_a_figure(self):
        self.assertEqual(len(context.M['worth']), 30)
        self.assertEqual(sorted(set(context.M['worth']) - set(context.M['tv_homes'])), ['TOR'])


if __name__ == '__main__':
    unittest.main()
