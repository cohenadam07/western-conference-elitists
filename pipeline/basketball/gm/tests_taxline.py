"""tests_taxline.py — the luxury tax and apron line, against published figures and a second calculation.

    python3 -W ignore tests_taxline.py          (needs the built out/, and taxline.py run)
"""
import json, os, unittest

import numpy as np

import apron_cost as AC
import taxline as T

HERE = os.path.dirname(os.path.abspath(__file__))
O = json.load(open(os.path.join(HERE, 'out', 'taxline.json')))
D = {d['decision_id']: d for d in json.load(open(os.path.join(HERE, 'out', 'gm_decisions.json')))}
TOT = json.load(open(os.path.join(T.CONTRACTS, 'data', 'published_tax_totals.json')))
SBC = 'https://sportsbusinessclassroom.com/nba-{}-luxury-tax-tracker/'
# published payrolls for the tax and bills, to the dollar (SBC, read Dec 21, 2026): season -> (tax line, {team: (payroll, repeater, bill)})
PUBLISHED = {
    2023: (150_267_000, {'GSW': (188371492, 1, 163153075), 'LAC': (191189228, 0, 140302811), 'MIL': (180006727, 0, 83893840), 'BOS': (176732455, 0, 69978184), 'DAL': (173385738, 0, 56695268),
                         'PHO': (172516841, 0, 53436904), 'LAL': (167477836, 0, 35935217), 'DEN': (160688004, 0, 17302510), 'BRK': (158370057, 0, 12930350)}),
    2025: (170_814_000, {'PHO': (214371340, 0, 152262705), 'MIN': (202359194, 0, 90407672), 'BOS': (193098445, 0, 52558669), 'NYK': (188877650, 0, 38034863), 'LAL': (188260871, 1, 53477202),
                         'MIL': (181791983, 1, 29378941), 'DEN': (182574315, 0, 20356788), 'GSW': (176887433, 1, 15409941), 'DAL': (174243724, 0, 5144586), 'MIA': (173599367, 0, 4178051)}),
    2026: (187_895_000, {'CLE': (212345289, 0, 68671517), 'GSW': (204744987, 1, 65671178), 'HOU': (194689411, 0, 7071764), 'LAC': (190116914, 1, 6665742), 'LAL': (195302470, 1, 22653028),
                         'MIN': (193821377, 0, 5986721), 'NYK': (207423230, 0, 44436592)})}
SLICE = {2023: 5_000_000, 2025: 5_168_000, 2026: 5_685_000}


def by_hand(y, over, repeater):
    """The bill, written out here from the rate tables rather than the code under test."""
    if y <= 2025:
        rate = [2.5, 2.75, 3.5, 4.25] if repeater else [1.5, 1.75, 2.5, 3.25]
    else:
        rate = [3.0, 3.25, 5.5, 6.75] if repeater else [1.0, 1.25, 3.5, 4.75]
    b, k = 0.0, 0
    while over > 0:
        b += min(over, SLICE[y]) * (rate[k] if k < 4 else rate[3] + .5 * (k - 3))
        over, k = over - SLICE[y], k + 1
    return b


def find(day, team, *who):
    r = [d['decision_id'] for d in D.values() if d['agreed'] == day and d['team'] == team and all(w in str(d.get('text')) + str(d.get('asset')) + str(d.get('in')) for w in who)]
    assert len(r) == 1, (day, team, who, r)
    return r[0]


class Bills(unittest.TestCase):
    def test_published_payrolls_give_the_published_bills_by_hand(self):
        for y, (tl, t) in PUBLISHED.items():
            for k, (pay, rep, b) in t.items():
                self.assertAlmostEqual(by_hand(y, pay - tl, rep), b, delta=2_500, msg=(y, k))

    def test_a_bill_run_backwards_is_the_published_payroll(self):
        for y, (tl, t) in PUBLISHED.items():
            for k, (pay, rep, b) in t.items():
                self.assertAlmostEqual(T.over_from(y, b, rep), pay - tl, delta=1_500, msg=(y, k))
                self.assertAlmostEqual(T.tax(y, T.over_from(y, b, rep), rep), b, delta=2)

    def test_each_season_adds_up_to_the_leagues_total(self):
        n = 0
        for s, v in TOT['season_totals']['by_season'].items():
            if s in O['league']['tax_by_season']:
                n += 1
                self.assertAlmostEqual(O['league']['tax_by_season'][s], v, delta=150_000, msg=s)
        self.assertEqual(n, 17)

    def test_a_team_off_the_list_paid_nothing(self):
        for t, y in (('LAL', 2006), ('PHI', 2006), ('POR', 2007), ('SAS', 2014)):
            self.assertEqual(T.bill(t, y)['tax'], 0)
        self.assertIsNone(T.bill('GSW', max(T.BILLED) + 1))


class Aprons(unittest.TestCase):
    def test_who_finished_over_the_second(self):
        teams = {k[8:] for k in T.PAY if k.startswith('2024-25')}
        for y, want in ((2024, {'BOS', 'GSW', 'LAC', 'PHX'}), (2025, {'BOS', 'MIN', 'PHX'}), (2026, {'CLE'})):
            self.assertEqual({t for t in teams if (T.apron(t, y) or {}).get('over') == 'second'}, want)

    def test_the_published_payrolls_say_the_same(self):
        for y in (2025, 2026):
            for t, (pay, *_) in PUBLISHED[y][1].items():
                want = 'second' if pay > T.line(y, 'second_apron') else 'first' if pay > T.line(y, 'first_apron') else None
                self.assertEqual(T.apron(t, y)['over'], want, (y, t))

    def test_frozen_picks(self):
        self.assertEqual([T.apron(t, y)['frozen_pick'] for t, y in (('MIN', 2025), ('CLE', 2026), ('BOS', 2024), ('NYK', 2026))], [2032, 2033, None, None])

    def test_no_apron_before_the_rules(self):
        self.assertIsNone(T.apron('GSW', 2023))


class Moves(unittest.TestCase):
    def near(self, i, v, tol):
        m = O['moves'][i]
        self.assertAlmostEqual(m['tax'], v, delta=tol)
        self.assertTrue(m['low'] <= m['tax'] <= m['high'])

    def test_by_hand_from_the_published_payroll(self):
        """Durant and Irving's trades (Brooklyn, 2023) and Ball's (Cleveland, 2026), from SBC's payrolls and the hand table above."""
        for i, y, t in ((find('2023-02-09', 'BRK', 'Kevin Durant'), 2023, 'BRK'), (find('2023-02-06', 'BRK', 'Irving'), 2023, 'BRK'), (find('2023-02-06', 'DAL', 'Irving'), 2023, 'DAL'),
                        (find('2026-02-05', 'CLE', 'Lonzo Ball'), 2026, 'CLE')):
            tl, p = PUBLISHED[y][0], PUBLISHED[y][1][t]
            m = O['moves'][i]
            want = by_hand(y, p[0] - tl, p[1]) - by_hand(y, p[0] - tl - m['payroll'], p[1])
            self.near(i, want, 1_600_000 if y == 2026 else 60_000)

    def test_every_move_of_those_seasons(self):
        n = 0
        for i, m in O['moves'].items():
            y = int((m.get('season') or '0')[:4]) + 1
            if not m.get('tax') or y not in PUBLISHED:
                continue
            p = PUBLISHED[y][1].get(T.SAL._team(D[i]['team'], y))
            if not p:
                continue
            own = p[0] - PUBLISHED[y][0]
            want, n = by_hand(y, own, p[1]) - by_hand(y, own - m['payroll'], p[1]), n + 1
            self.assertTrue(m['low'] - 60_000 <= want <= m['high'] + 60_000, (i, m, want))
        self.assertGreater(n, 80)

    def test_the_whole_bill_when_the_player_is_all_of_it(self):
        """Leonard, 2021-22: $39.3M on the books, more than the Clippers were over the line, so the bill was his."""
        m = O['moves'][find('2021-08-12', 'LAC', 'leonaka01')]
        self.assertEqual(m['tax'], T.PAY['2021-22|LAC']['tax_bill'])

    def test_not_known_is_said(self):
        self.assertIn('two contracts', O['moves'][find('2023-02-09', 'LAC', 'John Wall')]['note'])          # Houston's $47M buyout is not what the Clippers sent
        self.assertTrue(all('note' in m or m['season'] != '2020-21' for m in O['moves'].values()))
        self.assertFalse([m for m in O['moves'].values() if 'tax' in m and int(m['season'][:4]) + 1 not in T.BILLED])
        self.assertFalse([m for m in O['moves'].values() if m.get('basis') == 'our payroll' and m['tax'] and int(m['season'][:4]) + 1 < T.OWN_FROM])

    def test_a_repeat_payer_who_got_under_the_line(self):
        """Denver paid in 2022-23, 2023-24 and 2024-25, then not in 2025-26: the bill it avoided was at the repeat payer's rate (B444)."""
        self.assertTrue(T.repeats('DEN', 2026))
        self.assertFalse(T.repeats('CLE', 2026))
        self.assertEqual([y for y in range(2015, 2020) if T.repeats('MIA', y)], [2015, 2016])
        self.near(find('2025-07-08', 'DEN', 'johnsca02'), -64.3e6, 1e6)
        # for every payer the payroll table's own mark must agree
        for k, r in T.PAY.items():
            y = int(k[:4]) + 1
            if y >= 2015 and y in T.BILLED and r.get('tax_bill'):
                self.assertEqual(T.repeats(k[8:], y), bool(r.get('repeater')), k)

    def test_an_extension_is_not_that_seasons_bill(self):
        """Westbrook signed on Sept 29, 2017 for pay that began in 2018-19. A drafted player's first deal does count (Kuminga, 2021)."""
        self.assertIn('extension', O['moves'][find('2017-09-29', 'OKC', 'westbru01')]['note'])
        self.assertGreater(O['moves'][find('2021-08-03', 'GSW', 'kuminjo01')]['tax'], 0)

    def test_a_free_agent_signed_and_traded_sheds_nothing(self):
        self.assertEqual(O['moves'][find('2021-08-06', 'BRK', 'Dinwiddie')]['payroll'], 0)

    def test_our_own_payroll_gives_the_same_answer(self):
        """Moves of payers since 2011-12, worked from our payroll instead of the bill: nine in ten inside the range."""
        ok = []
        for i, m in O['moves'].items():
            if m.get('tax') and m['basis'] != 'our payroll' and int(m['season'][:4]) + 1 >= T.OWN_FROM:
                y = int(m['season'][:4]) + 1
                r = T.PAY[f"{m['season']}|{T.SAL._team(D[i]['team'], y)}"]
                own = r['tax_team_salary'] - T.line(y, 'tax_level')
                v = [T.tax(y, own + e, r['repeater']) - T.tax(y, own + e - m['payroll'], r['repeater']) for e in (-T.OWN_ERR, 0, T.OWN_ERR)]
                ok.append(min(v) - 1 <= m['tax'] <= max(v) + 1)
        self.assertGreater(len(ok), 400)
        self.assertGreater(np.mean(ok), .9)


class Cards(unittest.TestCase):
    def card(self, p):
        return next(c for k, c in O['spells'].items() if k.startswith(p))

    def test_golden_state_under_one_front_office(self):
        """Myers: six bills from published figures, each times his share."""
        c = self.card('myersbo99x|GSW')
        self.assertEqual([s['season'] for s in c['seasons'] if s['tax']], ['2015-16', '2017-18', '2018-19', '2020-21', '2021-22', '2022-23'])
        self.assertAlmostEqual(c['tax_paid'], sum(T.REP[s['season']]['bills'].get('GSW', 0) * s['share'] for s in c['seasons']), delta=5)
        self.assertEqual(c['titles_taxed'], ['2017-18', '2021-22'])
        self.assertIn('2014-15', c['titles_untaxed'])

    def test_no_more_than_the_league_paid(self):
        """Shares of one team-season never pass one, so the cards together cannot pass the league's bills."""
        by = {}
        for k, c in O['spells'].items():
            for s in c['seasons']:
                by[(k.split('|')[1], s['season'])] = by.get((k.split('|')[1], s['season']), 0) + s['share']
        self.assertLessEqual(max(by.values()), 1.02)
        self.assertLessEqual(sum(c['tax_paid'] for c in O['spells'].values()), 1.001 * sum(O['league']['tax_by_season'].values()))

    def test_words(self):
        for c in O['spells'].values():
            t = ' '.join(c['text'])
            self.assertTrue(c['text'])
            self.assertNotIn('—', t)
            self.assertEqual('No luxury tax' in t, not c['tax_paid'])
            self.assertEqual('about' in c['text'][0], bool(c['tax_paid'] and c['estimated']))

    def test_what_the_lost_tools_were_worth(self):
        """apron_cost.py by hand: two teams under the aprons in 2018-19; one full mid-level signing (+90), one minimum, one with cap space, one by a
        team over the first apron; one sign-and-trade in 2018, its other side not counted."""
        lines = {'2018-19': {'mle_taxpayer': {'value': 5_000_000}, 'mle_non_taxpayer': {'value': 8_600_000}}}
        st = {('BOS', 2019): 'over the tax', ('MIA', 2019): 'over the cap', ('OKC', 2019): 'over the first apron', ('CHI', 2019): 'under the cap'}
        sg = lambda p, t, v, pay: ({'type': 'signing', 'asset': 'player:' + p, 'team': t, 'date': '2018-07-10', 'at_time': v},
                                   {'kind': 'signing', 'br_id': p, 'team': t, 'signed': '2018-07-10', 'seasons': [{'pay': pay}]})
        S = [sg('a', 'BOS', 90, 8_500_000), sg('b', 'BOS', 40, 1_500_000), sg('c', 'MIA', 400, 20_000_000), sg('d', 'OKC', 70, 5_000_000)]
        tr = [{'type': 'trade', 'tx': 'x', 'team': t, 'date': '2018-07-06', 'at_time': v, 'in': i} for t, v, i in (('MIA', 720, ['player:e']), ('LAC', -50, ['pick:z']))]
        r = AC.cost([d for d, _ in S] + tr, [c for _, c in S], st, lines, [{'id': 'player:e', 'year': 2018}], 2019)
        self.assertEqual(r['mid_level'], 45.0)                                                             # 90 over two team-seasons
        self.assertAlmostEqual(r['sign_and_trade'], 720 / (30 * 9))
        self.assertAlmostEqual(r['total'], r['mid_level'] + r['sign_and_trade'])

    def test_never_in_gm_value_added(self):
        for f in ('gm5.py', 'grade.py', 'credit.py', 'gm5_detail.py', 'titles.py', 'titles_dec.py', 'trade_pay.py'):
            self.assertNotIn('taxline', open(os.path.join(HERE, f)).read(), f)
            self.assertNotIn('apron_cost', open(os.path.join(HERE, f)).read(), f)


if __name__ == '__main__':
    unittest.main()
