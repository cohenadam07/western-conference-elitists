"""
tests_pickluck.py: luck in the draft taken out of a GM's score, half of what he took over and left counted as it looked, and half of
each season's title counted as won. The rules by hand first, then the built state (out/) worked out a second way.

    python3 tests_pickluck.py          # after pickluck.py and gm5.py
"""
import collections
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.environ.get('GM_OUT') or os.path.join(HERE, 'out')
load = lambda f: json.load(open(os.path.join(OUT, f)))
RATE = '0.05'


class ByHand(unittest.TestCase):
    def test_how_sure_a_first_pick_is(self):
        import pickluck as PL
        self.assertAlmostEqual(PL.certain([(0, 0)] * 5 + [(1, 3), (2, 0)]), 5.5 / 6)          # five of five, half a miss short of always
        self.assertAlmostEqual(PL.certain([(0, 0)] * 4 + [(0, 1)]), 4.5 / 6)                  # one of the five went another way
        self.assertEqual(PL.same_pick({}, 0, 0, 0, sure=0.9), 0.9)

    def test_the_part_his_team_had(self):
        import pickluck as PL
        # half of 2001 before a trade; 2002 for another team; a season worth 3 points is too small to divide by and carries the last share
        self.assertEqual(PL.held_share({2000: 100, 2001: 80, 2002: 90}, {2000: 100, 2001: 40}, [2000, 2001, 2002]), {2000: 1.0, 2001: 0.5, 2002: 0.0})
        self.assertEqual(PL.held_share({2000: 100, 2001: 3}, {2000: 50, 2001: 3}, [2000, 2001]), {2000: 0.5, 2001: 0.5})

    def test_titles_a_season_counts_for(self):
        import gm5 as G
        won, lost = {'E': 0.4, 'won': 1}, {'E': 0.4, 'won': 0}
        self.assertAlmostEqual(G.counted_at(won, 0.4), 0.7)                                   # half of 0.4, half of 1
        self.assertAlmostEqual(G.counted_at(won, 0.2), 0.35)                                  # half the chance: half the title too
        self.assertAlmostEqual(G.counted_at(won, 0.6), 0.7)                                   # it cannot win the title twice, so nothing is left to add
        self.assertAlmostEqual(G.counted_at(lost, 0.4), 0.2)
        self.assertAlmostEqual(G.counted_at(lost, 0.55), 0.4)                                 # 0.15 of the 0.6 it lost, a quarter of a title: 0.275 + 0.125
        self.assertAlmostEqual(G.counted_at(lost, 0.1), 0.05)


class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.S, cls.L = load('gm_spells.json'), load('gm_pick_luck.json')
        cls.D = {d['decision_id']: d for d in load('gm_decisions.json') if d['type'] == 'draft'}

    def of(self, name, year):
        return next(((d, self.L[i]) for i, d in self.D.items() if d.get('player') == name and d['date'][:4] == str(year)))

    def test_the_sum(self):
        n = 0
        for s in self.S:
            who, k = f"{s['person']} {s['team']} {s['start']}", RATE
            half = lambda x: (s[f'{x}_at_time'][k] + s[f'{x}_turned_out'][k]) / 2
            self.assertAlmostEqual(s['gm_value_added'][k], s['produced_margin_adj'] + half('left') - half('inherited') - s['pick_luck'][k] - s['payroll'], delta=0.21, msg=who)
            t = lambda x: (s[f'titles_{x}_at_time'] + s[f'titles_{x}_turned_out']) / 2
            self.assertAlmostEqual(s['titles_added'], s['titles_produced_above_average'] + t('left') - t('inherited') - s['titles_pick_luck'], delta=0.0004, msg=who)
            n += bool(s['pick_luck'][k])
        self.assertGreater(n, 200)

    def test_the_boards_counted_again(self):
        """How often the man every board had first went first, from the board file and the draft list, not pickluck.py's own count."""
        first = {int(d['date'][:4]): d for d in self.D.values() if d.get('slot') == 1}
        B = load('boards.json')
        agreed = [(y, first[int(y)]['player_br'] == min(b['consensus'], key=lambda c: c['rank'])['br']) for y, b in B.items()
                  if int(y) in first and b.get('consensus') and b['n_sources'] > 1 and not first[int(y)].get('boards_split')]
        want = round((sum(ok for _, ok in agreed) + 0.5) / (len(agreed) + 1), 3)
        print('first picks every board agreed on', agreed, want)
        self.assertGreaterEqual(len(agreed), 5)
        for who, y in (('Victor Wembanyama', 2023), ('LeBron James', 2003), ('Tim Duncan', 1997)):
            self.assertEqual(self.of(who, y)[1]['same'], want, who)
        for who, y in (('Anthony Bennett', 2013), ('Greg Oden', 2007), ('David Robinson', 1987)):
            self.assertNotIn('sure', self.of(who, y)[1], who)

    def test_wembanyama_by_hand(self):
        """What an obvious pick brought: 92% of what he gave above what a first pick usually brings, season by season."""
        import grade as GR
        d, x = self.of('Victor Wembanyama', 2023)
        slot = dict(GR.slot_seasons(2023, 1, d['date']))
        for y in (2024, 2025, 2026):
            v = GR.VAL[(GR.vid_of('player:' + d['player_br']), y)]
            self.assertAlmostEqual(dict(map(tuple, x['pick']))[y], x['same'] * (v - slot[y]), delta=0.35 + abs(v) * 0.001, msg=str(y))

    def test_it_ends_when_he_leaves_for_nothing(self):
        """LeBron James left Cleveland in July 2010: seven seasons, none after. Anthony Davis was traded in 2019 and the rest of his deal still counts."""
        lj = dict(map(tuple, self.of('LeBron James', 2003)[1]['pick']))
        self.assertEqual([y for y, v in lj.items() if v], list(range(2004, 2011)))
        self.assertGreater(dict(map(tuple, self.of('Anthony Davis', 2012)[1]['pick']))[2020], 100)

    def test_wright(self):
        """Every pick San Antonio made under Brian Wright, added up here."""
        s = next(s for s in self.S if s['person'] == 'Brian Wright' and s['team'] == 'SAS')
        self.assertFalse(s['shared'])
        by = collections.Counter()
        import gm5
        for i, x in self.L.items():
            d = self.D[i]
            if d['team'] == 'SAS' and d['date'] >= s['start']:
                deal = max(int(d['date'][:4]) + 4, gm5.PR.through('player:' + d['player_br'], 'SAS', gm5.GR.TODAY))
                for end, k in ((deal, 'pick'), (int(d['date'][:4]) + 4, 'lottery')):
                    past = max(end, 2027)                                      # past his deal, only what he is likely to give beyond his next pay
                    for y, v in [p for p in x[k] if p[0] <= past] + [p for p in x[k + '_beyond'] if p[0] > past] + [(y, -v) for y, v in x[k + '_pay'] if y <= past]:
                        by[y] += v
        now = 2027
        total = sum(v / 1.05 ** max(0, y - now) for y, v in by.items())
        print('Wright: luck in the draft', round(total, 1), 'built', s['pick_luck'][RATE])
        self.assertAlmostEqual(total, s['pick_luck'][RATE], delta=1.0)

    def test_beyond_the_next_pay(self):
        """Victor Wembanyama's seasons past his deal, by hand: 30% of the points up to 200, 68% of those above, less the same for the usual first pick."""
        import gm5
        from titles_dec import career_seasons
        i = next(i for i, d in self.D.items() if d.get('player') == 'Victor Wembanyama' and d['date'] < '2024')
        x, d = self.L[i], self.D[i]
        him, slot = career_seasons(d['player_br'], 2023), dict(gm5.GR.slot_seasons(2023, 1, d['date']))
        rule = lambda v: 0.30 * min(v, 200) + 0.68 * max(v - 200, 0)
        gross, net = dict(map(tuple, x['pick'])), dict(map(tuple, x['pick_beyond']))
        for y in range(2033, 2037):
            if him.get(y, 0) > 0 and abs(gross[y]) > 1:
                self.assertAlmostEqual(net[y] / gross[y], (rule(him[y]) - rule(slot[y])) / (him[y] - slot[y]), delta=0.01, msg=y)

    def test_a_lucky_pick_is_paid_too(self):
        """LeBron James, by hand. Cleveland paid him $13,041,250 in 2007-08 on a cap of $55,630,000, which buys 23.4% of what a whole cap does (714 points when
        this was written, by the Value tab's price); the man usually taken first is worth less than that, so the difference comes off the luck. In his rookie seasons he cost what any first pick does."""
        import grade as GR
        d, x = self.of('LeBron James', 2003)
        pay = dict(map(tuple, x['pick_pay']))
        self.assertEqual(sorted(pay), list(range(2008, 2014)))
        slot = dict(GR.slot_seasons(2003, 1, d['date']))[2008]
        price = json.load(open(os.path.join(OUT, 'pay_buys.json')))['2006-2011']
        cap20 = next(v for s, v in price if s == 0.2) / 0.2
        self.assertTrue(4 < cap20 / 5 / 31.7 < 6)
        self.assertAlmostEqual(pay[2008], x['same'] * (13041250 / 55630000 * cap20 - slot), delta=1.0)
        self.assertEqual([pay[y] for y in (2011, 2012, 2013)], [0, 0, 0])                    # gone in 2010
        # paying a man more than he gave is the GM's own call: Ja Morant's luck is never worse for it than what he gave
        d, x = self.of('Ja Morant', 2019)
        v = {y: GR.VAL.get((GR.vid_of('player:' + d['player_br']), y), 0.0) for y in range(2024, 2027)}
        s = dict(GR.slot_seasons(2019, 2, d['date']))
        for y in v:
            self.assertLessEqual(dict(map(tuple, x['pick_pay']))[y], x['same'] * (max(0, v[y]) - s[y]) + 0.02, y)

    def test_a_bust_anyone_would_have_taken_is_forgiven(self):
        d, x = self.of('Greg Oden', 2007)
        self.assertLess(sum(v for _, v in x['pick']), -50)
        self.assertGreater(sum(v for _, v in self.of('LeBron James', 2003)[1]['pick']), 2000)


if __name__ == '__main__':
    unittest.main()
