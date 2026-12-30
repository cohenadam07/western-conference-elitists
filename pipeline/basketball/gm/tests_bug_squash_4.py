"""Checks for the Dec 8 2026 bug squash, wave 4 (GM Savant). Offline and synthetic: each fails on the code before the fix.

    python3 -W ignore pipeline/basketball/gm/tests_bug_squash_4.py

The checks on a built out/ (hand-checked values, the credit gate on real data) are checks_bug_squash_4.py.
"""
import copy
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('GM_ASOF', '2026-12-08')

import tenures as T          # noqa: E402
import credit as CR          # noqa: E402

DAYS = [f'2026-10-{d:02d}' for d in range(21, 32)] + [f'2026-11-{d:02d}' for d in range(1, 31)]   # 41 game days


def tenure(person, team, start, sp, end, ep, sw=None, ew=None, kind='br', first='2020-21'):
    t = {'tenure_id': f'{person}:{team}:{start[:4]}', 'person_id': person, 'person': person, 'team': team, 'kind': kind,
         'start': start, 'start_precision': sp, 'end': end, 'end_precision': ep, 'first_season': first, 'sources': ['x'], 'notes': []}
    if sw:
        t['start_window'] = sw
    if ew:
        t['end_window'] = ew
    return t


class B30(unittest.TestCase):
    """Active GMs stored as finished: Basketball-Reference's counts stopped at 15-17 games on Nov 22 while the games ran on."""

    def test_the_season_follows_the_build_day(self):
        keep = os.environ.get('GM_ASOF')
        try:
            os.environ['GM_ASOF'] = '2026-02-05'
            self.assertEqual(T.current_season_year(), 2025)
            os.environ['GM_ASOF'] = '2026-12-08'
            self.assertEqual(T.current_season_year(), 2026)
        finally:
            os.environ['GM_ASOF'] = keep

    def test_a_lone_head_with_a_stale_count_runs_every_game(self):
        ts = {('OKC', '2026-27'): [{'id': 'presti', 'name': 'Sam Presti', 'g': 16}],
              ('OKC', '2025-26'): [{'id': 'presti', 'name': 'Sam Presti', 'g': 82}]}
        seg = T.segments(ts, {'2026-27': {'OKC': DAYS}, '2025-26': {'OKC': DAYS}})
        q = seg[('OKC', '2026-27')]['people'][0]
        self.assertEqual((q['a'], q['b']), (0, len(DAYS)))          # old code: (0, 16), 25 games to nobody

    def test_the_newcomer_runs_to_today_and_the_incumbent_to_his_arrival(self):
        ts = {('DAL', '2026-27'): [{'id': 'old', 'name': 'Old Hand', 'g': 10}, {'id': 'new', 'name': 'New Man', 'g': 6}],
              ('DAL', '2025-26'): [{'id': 'old', 'name': 'Old Hand', 'g': 82}]}
        seg = T.segments(ts, {'2026-27': {'DAL': DAYS}, '2025-26': {'DAL': DAYS}})
        p = {q['name']: (q['a'], q['b']) for q in seg[('DAL', '2026-27')]['people']}
        self.assertEqual(p['Old Hand'], (0, 10))
        self.assertEqual(p['New Man'], (10, len(DAYS)))

    def test_an_active_head_ends_only_on_a_dated_departure_line(self):
        ch = [('2026-27', {'a': 0, 'b': len(DAYS), 'name': 'Sam Presti'}, {'dates': DAYS})]
        t = {'person': 'Sam Presti', 'start': '2007-06-07', 'sources': ['x']}
        kept = T.place_end(copy.deepcopy(t), 'presti', 'OKC', ch, {}, [])
        self.assertIsNone(kept['end'])
        self.assertEqual(kept['end_precision'], 'active')
        line = {'team': 'OKC', 'date': '2026-11-25', 'action': 'fired', 'level': 'lead', 'source': 'y',
                'text': 'Fired president of basketball operations Sam Presti.'}
        gone = T.place_end(copy.deepcopy(t), 'presti', 'OKC', ch, {}, [line])
        self.assertEqual((gone['end'], gone['end_precision']), ('2026-11-25', 'day'))

    def test_the_staleness_light(self):
        execs = [{'id': 'p', 'seasons': [{'season': '2026-27', 'team': 'OKC', 'lg': 'NBA', 'g': 16}]}]
        lag, through, worst = T.br_lag(execs, {'2026-27': {'OKC': DAYS}}, '2026-12-08')
        self.assertEqual(through, DAYS[15])
        self.assertGreater(lag, T.STALE_DAYS)
        lag, _, _ = T.br_lag(execs, {'2026-27': {'OKC': DAYS[:17]}}, DAYS[16])
        self.assertLessEqual(lag, T.STALE_DAYS)


class B31(unittest.TestCase):
    """Offseason handovers were split 50/50 even when one date was exact."""

    def one_lead(self, ts, day):
        segs = CR.segments_for(ts[0]['team'], ts)
        s = next(s for s in segs if s['from'] <= day <= s['to'])
        return [p['person'] for p in s['people']], s

    def test_a_dated_successor_ends_the_undated_predecessor(self):
        a = tenure('Masai Ujiri', 'TOR', '2013-05-31', 'day', '2025-04-13', 'offseason', ew=['2025-04-13', '2025-10-22'])
        b = tenure('Bobby Webster', 'TOR', '2025-08-18', 'day', None, 'active')
        ts = [a, b]
        self.assertEqual(sorted(self.one_lead(copy.deepcopy(ts), '2025-09-01')[0]), ['Bobby Webster', 'Masai Ujiri'])   # the old split
        CR.date_handovers(ts)
        self.assertEqual((a['end'], a['end_precision']), ('2025-08-17', 'successor'))
        self.assertEqual(self.one_lead(ts, '2025-06-25')[0], ['Masai Ujiri'])
        self.assertEqual(self.one_lead(ts, '2025-09-01')[0], ['Bobby Webster'])

    def test_a_dated_departure_hands_the_window_to_the_successor_flagged(self):
        a = tenure('Old', 'ATL', '2010-01-01', 'day', '2017-05-05', 'day')
        b = tenure('New', 'ATL', '2017-10-18', 'offseason', None, 'active', sw=['2017-04-20', '2017-10-18'])
        ts = [a, b]
        CR.date_handovers(ts)
        self.assertEqual((b['start'], b['start_precision']), ('2017-05-06', 'estimated'))
        who, s = self.one_lead(ts, '2017-06-22')
        self.assertEqual(who, ['New'])
        self.assertEqual(s.get('flag'), 'handover date estimated')

    def test_neither_dated_the_incoming_head_has_the_summer_flagged(self):
        a = tenure('Old', 'CLE', '2010-07-01', 'day', '2017-06-18', 'offseason', ew=['2017-06-18', '2017-10-16'])
        b = tenure('New', 'CLE', '2017-10-17', 'offseason', None, 'active', sw=['2017-06-18', '2017-10-17'])
        ts = [a, b]
        CR.date_handovers(ts)
        who, s = self.one_lead(ts, '2017-08-22')             # the Kyrie Irving trade
        self.assertEqual(who, ['New'])
        self.assertEqual(s.get('flag'), 'handover date estimated')
        self.assertEqual(self.one_lead(ts, '2017-06-17')[0], ['Old'])

    def test_a_vacancy_goes_to_the_successor_unless_someone_already_covers_it(self):
        a = tenure('Gone', 'MEM', '2002-10-31', 'day', '2007-04-17', 'day')
        b = tenure('Next', 'MEM', '2007-06-18', 'day', None, 'active')
        ts = [a, b]
        CR.date_handovers(ts)
        self.assertEqual((b['start'], b.get('handover')), ('2007-04-18', 'vacancy'))
        a2 = tenure('Gone', 'TOR', '2013-05-31', 'day', '2025-06-27', 'day')
        b2 = tenure('Head', 'TOR', '2025-08-18', 'day', None, 'active')
        gm = tenure('Head', 'TOR', '2017-06-28', 'day', '2025-08-17', 'day', kind='co')
        CR.date_handovers([a2, b2], [gm])
        self.assertEqual(b2['start'], '2025-08-18')            # his GM tenure already covers the summer

    def test_an_announced_departure_takes_effect_on_its_day_or_at_the_successor(self):
        e = {'date': '2007-04-17', 'text': 'President of basketball operations Jerry West announced he will step down, effective July 1.'}
        self.assertEqual(T.effective(e), '2007-07-01')
        self.assertEqual(T.effective({'date': '2011-09-09', 'text': 'Announced the resignation of Rick Welts, effective Sept. 15.'}), '2011-09-15')
        self.assertIsNone(T.effective({'date': '2008-03-24', 'text': 'Announced the resignation of Donnie Walsh, effective at the end of the season.'}))
        a = tenure('Jerry West', 'MEM', '2002-10-31', 'day', '2007-07-01', 'announced')
        a['announced'] = '2007-04-17'
        b = tenure('Chris Wallace', 'MEM', '2007-06-18', 'day', None, 'active')
        CR.date_handovers([a, b])
        self.assertEqual((a['end'], a['end_precision']), ('2007-06-17', 'successor'))


class B32(unittest.TestCase):
    """Holes: the 1994 Rockets' title only 45% credited (nobody in charge Jan 20-Apr 29, 1994)."""

    def test_a_hole_goes_to_the_incumbent_until_his_dated_successor(self):
        a = tenure('Tod Leiweke', 'HOU', '1993-11-05', 'offseason', '1994-01-20', 'game', ew=['1994-01-20', '1994-01-21'])
        b = tenure('Bob Weinhauer', 'HOU', '1994-04-29', 'day', '1996-04-21', 'offseason', ew=['1996-04-21', '1996-11-01'])
        ts = [a, b]
        old = CR.segments_for('HOU', copy.deepcopy(ts))
        self.assertFalse(any(s['from'] <= '1994-03-01' <= s['to'] for s in old))   # old: nobody in charge on Mar 1, 1994
        CR.date_handovers(ts)
        self.assertEqual(a['end'], '1994-04-28')
        self.assertEqual(a['gap_filled'], ['1994-01-22', '1994-04-28'])
        segs = CR.segments_for('HOU', ts)
        for x, y in zip(segs, segs[1:]):
            self.assertEqual(y['from'], T.shift(x['to'], 1))

    def test_the_gate(self):
        games = {'1993-94': {'HOU': ['1994-01-25', '1994-02-01']}, '2026-27': {'HOU': ['2026-11-01']}}
        t1 = tenure('A', 'HOU', '1990-01-01', 'day', '1994-01-28', 'day')
        t2 = tenure('B', 'HOU', '1994-01-29', 'day', None, 'active')
        good = {'HOU': [{'team': 'HOU', 'from': '1990-01-01', 'to': '1994-01-28', 'people': [{'tenure_id': t1['tenure_id'], 'person': 'A', 'weight': 1.0}]},
                        {'team': 'HOU', 'from': '1994-01-29', 'to': '2026-12-08', 'people': [{'tenure_id': t2['tenure_id'], 'person': 'B', 'weight': 1.0}]}]}
        problems, rep = CR.gate(good, [t1, t2], games, '2026-12-08')
        self.assertEqual(problems, [])
        self.assertEqual(rep['in_charge_today'], '1 of 1')
        hole = copy.deepcopy(good)
        hole['HOU'][0]['to'] = '1994-01-20'
        problems, _ = CR.gate(hole, [t1, t2], games, '2026-12-08')
        self.assertTrue(any('credited to nobody' in p for p in problems), problems)
        stale = copy.deepcopy(good)
        stale['HOU'][1]['to'] = '2026-11-21'
        problems, _ = CR.gate(stale, [t1, t2], games, '2026-12-08')
        self.assertTrue(any('nobody in charge on 2026-12-08' in p for p in problems), problems)
        split = copy.deepcopy(good)
        split['HOU'][0]['people'] = [{'tenure_id': t1['tenure_id'], 'person': 'A', 'weight': 0.5}, {'tenure_id': t2['tenure_id'], 'person': 'B', 'weight': 0.5}]
        split['HOU'][0]['date_unknown'] = True
        problems, _ = CR.gate(split, [t1, t2], games, '2026-12-08')
        self.assertTrue(any('credited outside his dates' in p for p in problems), problems)   # the old 50/50 window



class Review(unittest.TestCase):
    """The independent review of B30-B32 (Dec 8 2026): three things the first fix got wrong."""

    def test_an_open_vacancy_warns_and_does_not_stop_the_night(self):
        # a dated departure, nobody named since: the league's state, not a fault in the data
        games = {'2026-27': {'DEN': ['2026-11-01', '2026-11-20']}}
        t1 = tenure('A', 'DEN', '2020-01-01', 'day', '2026-11-15', 'day')
        cr = {'DEN': [{'team': 'DEN', 'from': '2020-01-01', 'to': '2026-11-15', 'people': [{'tenure_id': t1['tenure_id'], 'person': 'A', 'weight': 1.0}]}]}
        problems, rep = CR.gate(cr, [t1], games, '2026-12-08')
        self.assertEqual(problems, [])
        self.assertEqual(len(rep['open_vacancies']), 1)
        self.assertIn('DEN: vacant since 2026-11-16 (A left); 1 game(s)', rep['open_vacancies'][0])
        self.assertEqual(rep['vacant_now'], [{'team': 'DEN', 'since': '2026-11-16', 'left': 'A'}])     # what the page's index and the checks read (B643)
        # an undated end is not a vacancy: still a problem
        t2 = tenure('A', 'DEN', '2020-01-01', 'day', '2026-11-15', 'game', ew=['2026-11-15', '2026-11-16'])
        problems, _ = CR.gate(cr, [t2], games, '2026-12-08')
        self.assertTrue(any('nobody in charge' in p for p in problems), problems)

    def test_a_vacancy_widens_the_successors_credit_not_his_start(self):
        a = tenure('Booth', 'DEN', '2022-06-01', 'day', '2025-04-08', 'day')
        b = tenure('Tenzer', 'DEN', '2025-06-23', 'day', None, 'active')
        CR.date_handovers([a, b])
        self.assertEqual(b['start'], '2025-04-09')                   # credited from the vacancy ...
        self.assertEqual(b['start_sourced'], {'start': '2025-06-23', 'precision': 'day'})   # ... his start as sourced

    def test_nobody_is_credited_at_a_new_team_while_still_in_another_job(self):
        a = tenure('Buchanan', 'POR', '2011-05-25', 'day', '2012-04-26', 'game', ew=['2012-04-26', '2012-04-26'])
        b = tenure('Olshey', 'POR', '2012-06-05', 'offseason', None, 'active', sw=['2012-04-27', '2012-06-05'])
        lac = tenure('Olshey', 'LAC', '2010-03-09', 'day', '2012-06-04', 'day')
        CR.date_handovers([a, b, lac])
        self.assertEqual(CR.lo_of(b), '2012-06-05')                  # not from Apr 27, while he ran the Clippers
        self.assertEqual((a['end'], a['gap_filled']), ('2012-06-04', ['2012-04-27', '2012-06-04']))
        segs = CR.segments_for('POR', [a, b])
        self.assertEqual(next(s for s in segs if s['from'] <= '2012-05-15' <= s['to']).get('flag'), 'handover date estimated')


    def test_a_start_known_to_the_month_waits_for_his_dated_end_elsewhere(self):
        lac = tenure('Olshey', 'LAC', '2010-03-09', 'day', '2012-06-04', 'day')
        por = tenure('Olshey', 'POR', '2012-06-01', 'month', None, 'active', sw=['2012-06-01', '2012-06-01'])
        CR.cap_two_jobs([lac, por])
        self.assertEqual((por['start'], CR.lo_of(por)), ('2012-06-05', '2012-06-05'))


class B39_B41(unittest.TestCase):
    """GM tables in BRK/CHO/PHO beside the coaching, salary and payroll tables in BKN/CHA/PHX; Whitsitt shown as "OKC" 1986-94."""

    def setUp(self):
        sys.path.insert(0, os.path.dirname(HERE))
        import team_codes
        self.TC = team_codes

    def test_one_set_of_thirty_and_the_old_codes_still_read(self):
        TC = self.TC
        self.assertEqual(len(TC.CANON), 30)
        self.assertEqual([TC.canon(c) for c in ('BRK', 'CHO', 'PHO', 'bkn', 'NJN', 'SEA', None)], ['BKN', 'CHA', 'PHX', 'BKN', 'BKN', 'OKC', None])
        self.assertTrue(all(TC.canon(c) == c for c in TC.CANON))
        self.assertTrue(all(v in TC.CANON for v in TC.ALIASES.values()))
        self.assertNotIn('CHH', TC.ALIASES)        # the 1988-2002 Hornets mean different franchises to different tables

    def test_the_gate(self):
        self.assertEqual(self.TC.check(['BKN', 'CHA', 'PHX', None]), [])
        self.assertEqual(self.TC.check(['BRK', 'CHO', 'PHO', 'OKC']), ['BRK', 'CHO', 'PHO'])

    def test_era_codes_for_display(self):
        TC = self.TC
        self.assertEqual(TC.era_span('OKC', '1986-07-01', '1994-06-30'), 'SEA')                # Bob Whitsitt
        self.assertEqual(TC.era_span('OKC', '2001-07-01', '2007-06-17'), 'SEA')                # Rick Sund
        self.assertEqual(TC.era_span('NOP', '1995-07-01', '2004-06-30'), 'CHH/NOH')            # Bob Bass
        self.assertEqual(TC.era_span('OKC', '2007-06-07', None), 'SEA/OKC')                    # Sam Presti
        self.assertEqual(TC.era_span('BRK', '2010-09-01', '2013-06-30'), 'NJN/BKN')
        self.assertEqual(TC.era_span('PHO', '2019-04-10', None), 'PHX')
        self.assertEqual(TC.pick_code('OKC', 2008), 'SEA')       # Seattle's 2008 draft (Westbrook), before the move
        self.assertEqual(TC.pick_code('OKC', 2009), 'OKC')
        self.assertEqual(TC.pick_code('BRK', 2012), 'BKN')
        self.assertEqual(TC.pick_code('PHO', None), 'PHX')


class Reply08(unittest.TestCase):
    """Reply 08 (Dec 9 2026): a successor named the day the outgoing head's exit was announced is credited from that day,
    and the outgoing head's credit ends there (before, the days both were listed were split 50/50). Fails on 55ff528aaf."""

    def seg(self, team, allt, day):
        segs = CR.resolve(CR.segments_for(team, allt), {t['tenure_id']: t for t in allt})
        return next(s for s in segs if s['from'] <= day <= s['to'])

    def test_houston_2020_stone_has_the_silas_hire_in_full(self):
        morey = tenure('Morey', 'ZZH', '2007-05-10', 'day', '2020-11-01', 'day')
        morey['announced'] = '2020-10-15'                        # announced Oct 15, left Nov 1
        stone = tenure('Stone', 'ZZH', '2020-10-15', 'day', None, 'active')
        s = self.seg('ZZH', [morey, stone], '2020-10-30')        # Silas hired Oct 30
        self.assertEqual([(p['person'], p['weight']) for p in s['people']], [('Stone', 1.0)])
        self.assertEqual((s['from'], s['to']), ('2020-10-15', '2020-11-01'))
        self.assertIn('exit announced and successor named the same day: credited to Stone from 2020-10-15', s['flag'])   # the flag stays
        self.assertEqual(self.seg('ZZH', [morey, stone], '2020-10-14')['people'][0]['person'], 'Morey')

    def test_a_same_day_handovers_day_goes_to_the_successor(self):
        kup = tenure('Kupchak', 'ZZL', '2000-04-20', 'day', '2017-02-21', 'day')
        magic = tenure('Johnson', 'ZZL', '2017-02-21', 'day', '2019-04-10', 'day')
        s = self.seg('ZZL', [kup, magic], '2017-02-21')
        self.assertEqual([(p['person'], p['weight']) for p in s['people']], [('Johnson', 1.0)])
        self.assertTrue(s.get('flag'))
        self.assertEqual(kup['end'], '2017-02-21')               # his last day stays as sourced

    def test_a_successor_named_before_the_exit_is_not_this(self):
        # Detroit 2018: Stefanski named May 24, Bower fired June 1: the hierarchy rule decides, as before
        bower = tenure('Bower', 'ZZD', '2018-05-08', 'day', '2018-06-01', 'day')
        stef = tenure('Stefanski', 'ZZD', '2018-05-24', 'day', None, 'active')
        s = self.seg('ZZD', [bower, stef], '2018-05-28')
        self.assertEqual(sorted(p['person'] for p in s['people']), ['Bower', 'Stefanski'])
        self.assertEqual(s['split'], 'hierarchy not sourced')

    def test_morey_announced_on_oct_15_left_on_nov_1(self):
        t = tenure('Daryl Morey', 'HOU', '2007-05-10', 'day', '2020-06-30', 'offseason', ew=['2020-06-30', '2020-12-21'])
        T.apply_dates(t)
        self.assertEqual((t['end'], t['end_precision'], t.get('announced')), ('2020-11-01', 'day', '2020-10-15'))


if __name__ == '__main__':
    unittest.main(verbosity=1)
