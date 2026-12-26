"""test_reported_terms.py: options and guarantees Basketball-Reference leaves out (B456), and the starts that date an extension (B457).

    python3 test_reported_terms.py"""
import json
import os
import unittest

import reported_terms as R

HERE = os.path.dirname(os.path.abspath(__file__))
EXT = 'https://www.hoopsrumors.com/2026/07/2026-27-nba-contract-extension-tracker.html'


def man(name, br, tail):
    return f'<li><strong><a href="https://www.basketball-reference.com/players/{br[0]}/{br}.html">{name}</a></strong>{tail}</li>'


def the_list(player, team='', mutual='<li>None</li>', summer='2026/27'):
    pad = lambda n, k: ''.join(man(f'Player {k}{chr(97 + i)}', f'player{k}0{i}', f' (28) &#8212; $1,000,00{i} (Lakers)') for i in range(n))
    return f'<p>players after the {summer} season</p><h3>Unrestricted Free Agents</h3><ul><li>Someone, no option</li></ul>' \
           f'<h3>Player Options</h3><ul>{player}{pad(6, "p")}</ul><h3>Team Options</h3><ul>{team}{pad(6, "t")}</ul><h3>Mutual Options</h3><ul>{mutual}</ul><hr/>'


def deal(name, br, pay, start='2026-27', kind='veteran', options=None, total=None):
    return {'player': name, 'br_id': br, 'team': 'XXX', 'type': kind, 'guaranteed_remaining': total,
            'seasons': [{'season': R.plus(start, k), 'cap_hit': v, 'option': (options or {}).get(R.plus(start, k)), 'guarantee': None, 'dead_money': False, 'two_way': False,
                         'verification': 'two_source', 'detail': None} for k, v in enumerate(pay)]}


def tracker(*rows):
    pad = ''.join(man(f'Pad {chr(97 + i)}', f'padpa0{i}', ' (Bulls): Two years, $20,000,000 (story). Starts in 2027/28.') for i in range(R.FEWEST))
    return f'<ul>{"".join(rows)}{pad}</ul>'


class Reading(unittest.TestCase):
    def test_a_list(self):
        page = the_list(man('Kevin Durant', 'duranke01', ' (39) &#8212; $46,097,561 (Rockets)'))
        rows = [r for r in R.parse_list(page, '2027-28') if r['player'] == 'Kevin Durant']
        self.assertEqual([(r['br_id'], r['option'], r['figure']) for r in rows], [('duranke01', 'player', 46_097_561)])

    def test_it_stops_at_what_it_cannot_read(self):
        ok = the_list('')
        with self.assertRaises(ValueError):
            R.parse_list(ok, '2028-29')                                              # last year's page
        with self.assertRaises(ValueError):
            R.parse_list(ok.replace('Team Options', 'Club Options'), '2027-28')      # a section gone
        with self.assertRaises(ValueError):
            R.parse_list(the_list(man('A B', 'bab01', ' (31), about $4 million (Rockets)')), '2027-28')

    def test_a_tracker(self):
        page = tracker(man('Devin Booker', 'bookede01', ' (Suns): Two years, maximum salary (story). Projected value of $144,943,632. Starts in 2028/29. Includes second-year player option.'),
                       man('Jonathan Isaac', 'isaacjo01', ' (Magic): Four years, $59,000,000 (story). Starts in 2025/26. Second year of extension partially guaranteed ($8MM); third and fourth years non-guaranteed.'),
                       man('Aaron Gordon', 'gordoaa01', ' (Nuggets): Three years, $103,608,840 (story). Starts in 2026/27. Includes third-year player option. Note: Gordon exercised his $22,841,455 player option for 2025/26 as part of the extension agreement.'))
        t = R.parse_tracker(page)
        self.assertEqual((t['bookede01']['start'], t['bookede01']['years'], t['bookede01']['options']), ('2028-29', 2, {'2029-30': 'player'}))
        self.assertEqual(t['isaacjo01']['guarantee'], {'2026-27': ('partially guaranteed', 8_000_000), '2027-28': ('not guaranteed', 0), '2028-29': ('not guaranteed', 0)})
        self.assertEqual(t['gordoaa01']['options'], {'2028-29': 'player'})

    def test_a_term_nobody_taught_it(self):
        with self.assertRaises(ValueError):
            R.parse_tracker(tracker(man('A B', 'bab01', ' (Suns): Two years, $9,000,000 (story). Starts in 2027/28. Guarantee depends on games played.')))


class Applying(unittest.TestCase):
    def go(self, contracts, lists=(), ext=None, deals=()):
        return R.apply(contracts, {'2027-28': ('L', [dict(x, team='') for x in lists])} if lists else {}, [(EXT, ext)] if ext else [], list(deals), '2026-27')

    def test_an_option_the_notes_leave_out(self):
        c = deal('Kevin Durant', 'duranke01', [43_902_439, 46_097_561])
        rep = self.go([c], [{'br_id': 'duranke01', 'player': 'Kevin Durant', 'option': 'player', 'figure': 46_097_561}])
        self.assertEqual(c['seasons'][1]['option'], 'player')
        self.assertEqual((len(rep['added']), rep['held'], rep['salary_differs']), (1, [], []))

    def test_it_never_overrules_basketball_reference(self):
        c = deal('A B', 'bab01', [10, 11], options={'2027-28': 'team'})
        rep = self.go([c], [{'br_id': 'bab01', 'player': 'A B', 'option': 'player', 'figure': 11}])
        self.assertEqual((c['seasons'][1]['option'], len(rep['held'])), ('team', 1))

    def test_dead_money_and_rookie_deals_are_left_alone(self):
        dead, rookie = deal('Bradley Beal', 'bealbr01', [19_381_066, 19_381_066]), deal('R K', 'kr01', [5, 6], kind='rookie_scale')
        for s in dead['seasons']:
            s['dead_money'] = True
        rep = self.go([dead, rookie], [{'br_id': b, 'player': n, 'option': 'player', 'figure': 6} for b, n in (('bealbr01', 'Bradley Beal'), ('kr01', 'R K'))])
        self.assertEqual([s['option'] for c in (dead, rookie) for s in c['seasons']], [None] * 4)
        self.assertEqual(len(rep['not_ours']), 2)

    def test_an_extension_settles_the_option_before_it(self):
        c = deal('Donovan Mitchell', 'mitchdo01', [50, 54, 60, 64, 68], options={'2027-28': 'player'})
        rep = self.go([c], ext={'mitchdo01': {'player': 'Donovan Mitchell', 'start': '2027-28', 'years': 4, 'options': {'2030-31': 'player'}, 'guarantee': {}}})
        self.assertEqual([s['option'] for s in c['seasons']], [None, None, None, None, 'player'])
        self.assertEqual(len(rep['settled']), 1)
        self.assertEqual(rep['extensions'], [{'br_id': 'mitchdo01', 'player': 'Donovan Mitchell', 'signed_in': '2026-27', 'start': '2027-28', 'years': 4}])

    def test_a_guarantee_in_dollars(self):
        c = deal('A B', 'bab01', [10_000_000, 11_000_000])
        self.go([c], deals=[{'player': 'A B', 'br_id': 'bab01', 'guaranteed': {'2027-28': 5_000_000}, 'source': 'S'}])
        self.assertEqual((c['seasons'][1]['guarantee'], c['seasons'][1]['guaranteed']), ('partially guaranteed ($5,000,000)', 5_000_000))

    def test_the_second_check(self):
        """Basketball-Reference's own total of guaranteed money, against our seasons before and after the terms."""
        match = deal('A B', 'bab01', [10_000_000, 11_000_000], total=21_000_000)       # it does not know of the option: its total has both seasons
        short = deal('Jalen Suggs', 'suggsja01', [32_400_000, 29_550_000, 26_850_000, 26_700_000], total=88_800_000)
        used = deal('R K', 'kr01', [5_000_000, 6_000_000, 9_000_000], kind='rookie_scale', options={'2027-28': 'team', '2028-29': 'team'}, total=11_000_000)
        rep = self.go([match, short, used], [{'br_id': 'bab01', 'player': 'A B', 'option': 'player', 'figure': 11_000_000}])
        self.assertEqual([(x['player'], x['ours'] - x['basketball_reference']) for x in rep['guarantee_gap']], [('Jalen Suggs', 26_700_000)])


class TheFile(unittest.TestCase):
    def test_every_entry_is_whole(self):
        for d in json.load(open(os.path.join(HERE, 'data', 'reported_terms.json')))['deals']:
            self.assertTrue(d['source'].startswith('https://') and d['fact'] and d['br_id'] and d['guaranteed'], d['player'])
            self.assertTrue(all(isinstance(v, int) and v >= 0 for v in d['guaranteed'].values()), d['player'])


if __name__ == '__main__':
    unittest.main()
