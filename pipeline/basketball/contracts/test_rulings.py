"""B243: a league ruling that strikes seasons from a contract (Gary Trent Jr., MIL, Dec 19 2026).
    python3 test_rulings.py
The salaries are Basketball-Reference's, as listed Dec 21, 2026; the other players' rows are made up."""
import json
import os
import unittest

import rulings

HERE = os.path.dirname(os.path.abspath(__file__))
R = rulings.load()
TRENT = next(r for r in R if r['br_id'] == 'trentga02')
OLD = {'2026-27': 15200000, '2027-28': 16400000, '2028-29': 16400000, '2029-30': 16000000}


def deal(seasons, br='trentga02', team='MIL', signed='2026-07-15', dead=False):
    return {'player': 'x', 'nba_id': 1, 'id_matched_by': 't', 'br_id': br, 'team': team, 'type': 'dead money' if dead else 'veteran',
            'date_signed': signed, 'years': 4, 'total_value_reported': 64000000,
            'events': [{'kind': 'contract', 'years': 4, 'total_reported': 64000000, 'date': signed}],
            'seasons': [{'season': s, 'team': team, 'cap_hit': v, 'dead_money': dead, 'two_way': False, 'detail': {}} for s, v in seasons.items()]}


def split(cs, br='trentga02', team='MIL'):
    out = {False: {}, True: {}}
    for c in cs:
        if c['br_id'] == br and c['team'] == team:
            for s in c['seasons']:
                assert s['season'] not in out[s['dead_money']], 'a season twice'
                out[s['dead_money']][s['season']] = s['cap_hit']
    return out[False], out[True]


class Rulings(unittest.TestCase):
    STRUCK = {k: v for k, v in OLD.items() if k > '2026-27'}

    def test_the_file_adds_up_to_the_original_deal(self):
        self.assertEqual(TRENT['total'] + sum(TRENT['counts'].values()), TRENT['original']['total'])
        self.assertEqual(sum(TRENT['counts'].values()), 48800000)

    def test_the_old_deal_is_split(self):
        cs = [deal(OLD), deal({'2026-27': 5}, br='other')]
        rulings.apply(cs, '2026-12-21', '2026-27')
        self.assertEqual(split(cs), ({'2026-27': 15200000}, self.STRUCK))
        his = next(c for c in cs if c['br_id'] == 'trentga02' and c['type'] == 'veteran')
        self.assertEqual((his['years'], his['total_value_reported'], his['guaranteed_remaining'], his['events'][0]['years']), (1, 15200000, 15200000, 1))
        self.assertEqual(split(cs, br='other'), ({'2026-27': 5}, {}))

    def test_it_holds_whatever_a_source_lists_later(self):
        for listed in ([deal({'2026-27': 15200000})],                                      # the amended deal alone
                       [deal({'2026-27': 15200000}), deal(self.STRUCK, dead=True)],         # and dead money of its own
                       [deal({'2026-27': 15200000}), deal({'2027-28': 1}, dead=True)]):
            rulings.apply(listed, '2026-12-21', '2026-27')
            self.assertEqual(split(listed), ({'2026-27': 15200000}, self.STRUCK))

    def test_next_season_the_cap_charge_stays_and_a_new_team_is_left_alone(self):
        cs = [deal({'2027-28': 9000000}, team='LAL', signed='2027-07-06')]                  # a made-up next deal
        rulings.apply(cs, '2027-11-01', '2027-28')
        self.assertEqual(split(cs, team='LAL'), ({'2027-28': 9000000}, {}))
        self.assertEqual(split(cs), ({}, self.STRUCK))

    def test_it_ends_with_the_last_struck_season(self):
        cs = []
        rulings.apply(cs, '2030-11-01', '2030-31')
        self.assertEqual(cs, [])

    def test_the_published_files(self):
        cur = json.load(open(os.path.join(HERE, 'data', 'contracts_current.json')))
        live, dead = split(cur['contracts'])
        if cur['season'] == '2026-27':
            self.assertEqual({**live, **dead}['2026-27'], 15200000)       # his season, or what Milwaukee pays since it let him go (B661)
            dead.pop('2026-27', None)
        self.assertEqual(dead, {s: v for s, v in self.STRUCK.items() if s >= cur['season']})
        out = json.load(open(os.path.join(HERE, 'data', 'gm_feed', 'cap_outlook.json')))['teams']['MIL']
        for row in out:
            want = sum(s['cap_hit'] or 0 for c in cur['contracts'] for s in c['seasons'] if c['team'] == 'MIL' and s['season'] == row['season'] and s['dead_money'])
            self.assertEqual(row['dead_money'], want, row['season'])


if __name__ == '__main__':
    unittest.main()
