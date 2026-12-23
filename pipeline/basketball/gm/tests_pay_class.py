"""tests_pay_class.py — sign-and-trades by evidence, picks priced by class, and trades after pay (Dec 22, 2026).

    python3 -W ignore tests_pay_class.py          (needs the built out/)
"""
import gzip, json, math, os, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
import classes  # noqa: E402
import context  # noqa: E402
import grade as G  # noqa: E402
import trade_pay as P  # noqa: E402

D = {d['decision_id']: d for d in json.load(open(os.path.join(HERE, 'out', 'gm_decisions.json')))}
PAY = json.load(open(os.path.join(HERE, 'out', 'trade_pay.json')))['trades']


def moved(br, day):
    aid = f'player:{br}'
    return aid, next(k for k, x in enumerate(G.EV[aid]) if x[0] == day and x[2]['kind'] == 'trade')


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
                c, yos = th[s]['salary_cap']['value'], sum(1 for q in range(1947, y) if (G.vid_of(aid), q) in G.VAL)
                low = th[s]['minimum_scale']['yos']
                cost = [max(0, next(iter(sal[(aid[7:], y)].values())) / c - low[str(min(10, q))] / c) / P.PRICE[P.era(y)] for q in (yos, yos + 1, max(0, yos - 1))]
                worth = G.pv(aid, d['agreed'])[0].get(y, 0.0)
                self.assertTrue(any(abs(worth - at - q) < 1 for q in cost), (d['date'], aid, worth, at, cost))
                n += 1
        self.assertGreater(n, 100)

    def test_the_average_contract_is_worth_zero(self):
        for e, k in P.PRICE.items():
            t = 0.0
            for c in P.SAL._load('grades')['contracts']:
                for s in c['seasons']:
                    y = int(s['season'][:4]) + 1
                    if s['type'] == 'negotiated' and s['projected'] is not None and y <= P.LAST_SET and e[0] <= y <= e[1]:
                        t += s['projected'] - (s['pay'] / P.cap(y) - P.minimum(y, 5)) / k
            self.assertLess(abs(t), 1e-3)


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
