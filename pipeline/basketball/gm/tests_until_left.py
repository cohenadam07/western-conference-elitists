"""
tests_until_left.py — what a move brought until the player left (2.0.0; grade.held, grade.expected), on the built state.

A second calculation by a different route: grade.py takes a player's production from the move on and subtracts the same
from the day his hold ended. Here his seasons are added up directly, team by team, from the day he arrived to the day
he left. Then the hand-checked trades, the rules a reader is told, and at-the-time values that never pass the whole
ten seasons' projection.

    python3 tests_until_left.py      # after grade.py
"""
import collections, json, os, unittest

import grade as G

D = json.load(open(os.path.join(G.OUT, 'gm_decisions.json')))
K = {k: v for k, v in json.load(open(os.path.join(G.OUT, 'decision_kept_streams.json'))).items()}
S = json.load(open(os.path.join(G.OUT, 'decision_streams.json')))
OUT_KINDS = {'waive', 'release', 'lapsed (inferred)'}


def direct(aid, start, k0):
    """{season: value} from event k0 (on day start) until he left, walking the ledger forward: each played season's value
    times the minutes' share of the teams that held him in it. None where he is still held, was in his draft rights, or
    came back to a team in a season he left it (his minutes there cannot be split between his two stays;
    grade.py gives them to the second)."""
    ev = [e for _, _, e in G.EV[aid]]
    if G.rights_window(aid, start):
        return None
    holder, stints = ev[k0]['to'], []
    since, end = start, None
    for k in range(k0 + 1, len(ev)):
        e = ev[k]
        if e['from'] == holder and (e['kind'] in OUT_KINDS or G.signed_and_traded(aid, k)):
            end = e['date']
            break
        if e['to'] != holder:
            stints.append((holder, since, e['date']))
            holder, since = e['to'], e['date']
    if end is None or holder in G.NON_TEAM:
        return None
    stints.append((holder, since, end))
    if any(e['date'] >= end and e['date'] < f'{G.season_of(end)}-07-01' and e['to'] in {t for t, _, _ in stints} for e in ev[k + 1:]):
        return None
    out = collections.Counter()
    vid = G.vid_of(aid)
    for y in range(G.season_of(start), G.season_of(end) + 1):
        lo, hi = f'{y - 1}-07-01', f'{y}-07-01'
        teams = [t for t, a, b in stints if a < hi and b >= lo]
        arrivals = collections.Counter(e['to'] for e in ev if lo <= e['date'] < hi and e['to'] not in G.NON_TEAM and e['kind'] not in ('re-sign',))
        if any(arrivals[t] > 1 for t in teams) or len(set(teams)) != len(teams):
            return None
        if y == G.season_of(start) and any(e['to'] in teams and lo <= e['date'] < start for e in ev[:k0]):
            return None
        v = G.VAL.get((vid, y))
        if v is not None:
            out[y] = v * sum(G.SHARE.get((vid, y), {}).get(t, 0.0) for t in teams)
    return out


def trade(date, team):
    return next(d for d in D if 'trade' in d['type'] and d['agreed'] == date and d['team'] == team)


def total(stream, y0):
    return sum(v * 1.05 ** (y0 - y) for y, v in stream if y0 <= y < y0 + 10)


class Holds(unittest.TestCase):
    def test_this_season_has_a_team(self):
        """B472: a man who has played this season has a team, even where the season totals do not have him yet; without
        one, his games were credited to the team he left in the summer."""
        none = [r['name'] for r in G.ROWS if r['y'] == G.NOW_SEASON and (r['id'], r['y']) in G.VAL and not G.SHARE.get((r['id'], r['y']))]
        self.assertEqual(none, [])

    def test_second_calculation(self):
        n, off = 0, []
        for aid, ev in G.EV.items():
            if not aid.startswith('player:'):
                continue
            for k, (d, _, e) in enumerate(ev):
                if e['kind'] not in ('trade', 'sign', 'claim') or e['to'] in G.NON_TEAM or d < '1980-07-01':
                    continue
                b = direct(aid, d, k)
                if b is None:
                    continue
                a = dict(G.held(aid, k))
                n += 1
                gap = max((abs(a.get(y, 0) - b.get(y, 0)) for y in set(a) | set(b)), default=0)
                if gap > 0.01:
                    off.append((aid, d, e['kind'], round(gap, 1)))
        print(f'{n} holds added up a second way, {len(off)} differ')
        self.assertGreater(n, 6000)
        self.assertEqual(off, [], f'{len(off)}: {off[:8]}')

    def test_kawhi_2018(self):
        """One season of Leonard (then he left for the Clippers) and one of Green, against three of DeRozan (then a
        sign-and-trade to Chicago), Poeltl for as long as he was held, and a late first."""
        d = trade('2018-07-18', 'TOR')
        V = lambda br, y: G.VAL.get((G.vid_of('player:' + br), y), 0.0)
        st = dict(K[d['decision_id']])
        poeltl, pick = dict(G.held('player:poeltja01', next(k for k, x in enumerate(G.EV['player:poeltja01']) if x[0] == '2018-07-18'))), \
            [a for a in d['out'] if a.startswith('pick:')]
        self.assertEqual(len(pick), 1)
        p = dict(G.held(pick[0], next(k for k, x in enumerate(G.EV[pick[0]]) if x[0] == '2018-07-18')))
        self.assertAlmostEqual(st[2019], V('leonaka01', 2019) + V('greenda02', 2019) - V('derozde01', 2019) - poeltl[2019], delta=0.1)
        for y in (2020, 2021):
            self.assertAlmostEqual(st[y], -V('derozde01', y) - poeltl[y] - p.get(y, 0), delta=0.1)
        self.assertAlmostEqual(st[2022], -poeltl[2022] - p.get(2022, 0), delta=0.1)      # DeRozan in Chicago, Leonard a Clipper: neither side's
        self.assertAlmostEqual(d['turned_out'], total(st.items(), 2019), delta=0.1)
        self.assertAlmostEqual(d['turned_out'], -trade('2018-07-18', 'SAS')['turned_out'], delta=0.11)

    def test_davis_2019(self):
        """The Lakers count every Davis season to the end of his hold, through his trades to Dallas and Washington."""
        k = next(k for k, x in enumerate(G.EV['player:davisan02']) if x[0] >= '2019-07-01')
        h = dict(G.held('player:davisan02', k))
        for y in range(2020, 2027):
            self.assertAlmostEqual(h[y], G.VAL[(G.vid_of('player:davisan02'), y)], delta=0.01)

    def test_lebron_2010(self):
        """Miami's sign-and-trade: four seasons, then he left; Cleveland's roster is not charged for a man it had lost."""
        k = next(k for k, x in enumerate(G.EV['player:jamesle01']) if x[0] == '2010-07-10')
        self.assertTrue(G.signed_and_traded('player:jamesle01', k))
        self.assertEqual([y for y, v in G.held('player:jamesle01', k) if abs(v) > 0.01], [2011, 2012, 2013, 2014])
        c = trade('2010-07-10', 'CLE')
        self.assertLess(c['turned_out'], -1000)                                          # the grade still shows what he was worth
        self.assertGreater(sum(v for _, v in S.get(c['decision_id'], [])), -100)         # the books do not charge him twice

    def test_keeping_a_man_he_drafted(self):
        """B493: a man still on the team that drafted him was graded, when it kept him, at what was left of his draft slot. Every such
        deal's stream is his own seasons from the one it starts in, up to the one he left in (his part of that one is in the grade)."""
        n, off = 0, []
        for d in D:
            ev = G.EV.get(d.get('asset'), [])
            k = max((k for k, x in enumerate(ev) if x[0] <= d['agreed']), default=None)
            if d['type'] not in ('extension', 're-signing') or d.get('first_deal') or k is None or not G.in_rights(d['asset'], k):
                continue
            left = next((x[0] for m, x in enumerate(ev) if m > k and (x[2]['kind'] in OUT_KINDS or G.signed_and_traded(d['asset'], m))), '9999-07-01')
            st, y0 = dict(K[d['decision_id']]), G.season_of(d['agreed'])
            first = G.extension_starts(d['asset'], d['team'], d['agreed'])[0] if d['type'] == 'extension' else y0
            for y in range(max(first, y0 + 1), min(G.season_of(left), G.NOW_SEASON)):
                n += 1
                if abs(st.get(y, 0) - (G.VAL.get((G.vid_of(d['asset']), y)) or 0)) > 0.01:
                    off.append((d['player'], d['agreed'], y))
        print(f'{n} seasons of men kept by the team that drafted them, {len(off)} differ')
        self.assertGreater(n, 200)
        self.assertEqual(off, [], f'{len(off)}: {off[:8]}')

    def test_curry_2021(self):
        """His 2021 extension ran from 2022-23 and counted for nothing: it is his seasons from then."""
        d = next(d for d in D if d['type'] == 'extension' and d.get('player') == 'Stephen Curry' and d['agreed'][:4] == '2021')
        V = lambda y: G.VAL[(G.vid_of('player:curryst01'), y)]
        st = dict(K[d['decision_id']])
        self.assertEqual(min(st), 2023)
        for y in range(2023, G.NOW_SEASON):
            self.assertAlmostEqual(st[y], V(y), delta=0.01)
        self.assertGreater(d['turned_out'], 600)

    def test_sides_mirror(self):
        by = collections.defaultdict(float)
        for d in D:
            if 'trade' in d['type']:
                by[d['tx']] += d['turned_out']
        self.assertEqual([t for t, v in by.items() if abs(v) > 0.5], [])

    def test_departures_shown_not_added(self):
        gone = [d for d in D if d['type'] in ('left in free agency', 'waiver', 'release')]
        self.assertFalse(any(d['additive'] and d['turned_out'] for d in gone))
        self.assertFalse(any(S.get(d['decision_id']) for d in gone))

    def test_at_the_time_never_past_the_projection(self):
        """A season ahead counts at the chance he is still there: never more than the projection, all of it this season."""
        n = 0
        for d in D:
            if d['type'] != 'signing' or not '2005-07-01' <= d['agreed'] or n >= 400:
                continue
            s, _, _ = G.pv(d['asset'], d['agreed'])
            e, _, _ = G.expected(d['asset'], d['team'], d['agreed'])
            y0 = G.season_of(d['agreed'])
            for y, v in s.items():
                self.assertLessEqual(abs(e[y]), abs(v) + 1e-9)
            self.assertAlmostEqual(e.get(y0, 0), s.get(y0, 0), places=6)
            n += 1
        self.assertEqual(n, 400)

    def test_control_versions_read_nothing_later(self):
        CM = G._cm()
        self.assertIsNone(CM.version('2008-01-01')['known'])
        self.assertIsNotNone(CM.version('2010-01-01')['known'])
        self.assertIs(CM.version('2018-07-18'), CM._V[2018])
        self.assertIs(CM.version('2018-02-01'), CM._V[2017])


if __name__ == '__main__':
    unittest.main()
