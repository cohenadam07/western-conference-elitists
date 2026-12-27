"""
tests_whatif.py — the What if tab: a GM's score with moves taken out (whatif.py), and the season in progress (B476), on the built state.

A second calculation by a different route: whatif.py adds up the conserved streams. Here a move taken out is worked out from the
season totals: what each player it brought gave this team (his Savant value times his share of minutes here), less the points his salary
bought for the days he was here and what he was still owed once waived, less the slot's average for a draft pick, less the same for the players sent out until the contract they left
on ended, and by the chance they would have stayed after it. The titles: counted again from the box of each playoff game. Then hand-checked cases, the rules on made-up moves, and the
page's own arithmetic (page/whatif.js) against Python's on the files built.

    python3 tests_whatif.py      # after build_page.py
"""
import collections, datetime as dt, gzip, json, os, subprocess, tempfile, unittest, unittest.mock

import grade as G
import beyondpay as B
import gm5
import playoff_share as PS
import trade_pay as TP
import whatif as W

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, '..', '..', '..', 'public', 'gms')
LAST = G.NOW_SEASON - 1
SPELLS = json.load(open(os.path.join(G.OUT, 'gm_spells.json')))
LUCK = json.load(open(os.path.join(G.OUT, 'gm_pick_luck.json')))
WHO = ('Pat Riley', 'Sean Marks', 'Zach Kleiman', 'Rafael Stone', 'Leon Rose', 'Koby Altman', 'Onsi Saleh', 'Rob Pelinka', 'Brad Stevens')
JOBS = [j for j in W.jobs({r['person_id'] for r in SPELLS if r['active'] and r['person'] in WHO}) if j.r['active']]
REAL = ('player:', 'pick:', 'swap:')


def job(who):
    return next(j for j in JOBS if j.r['person'] == who)


def move(j, **kw):
    return next(i for i, m in enumerate(j.moves) if all(m.get(k) == v for k, v in kw.items()))


def gone(j, out):
    """{season: points that go}, as whatif.py has them."""
    by = collections.Counter()
    for i, m in enumerate(j.m):
        if i in out:
            if not (m['k'] and any(k in out for k in m['n'])):
                by.update({y: v for y, v in m['v'].items()})
        else:
            for ks, _, st, _ in m.get('p', ()):
                if any(k in out for k in ks):
                    by.update({y: -v for y, v in st.items()})
    return by


def here(aid, team, day):
    """What he gave this team from that season on, from the season totals."""
    vid = G.vid_of(aid)
    out = {y: G.VAL[(vid, y)] * G.SHARE.get((vid, y), {}).get(team, 0.0) for y in range(G.season_of(day), LAST + 1) if (vid, y) in G.VAL}
    left, how = next(((d, e['kind']) for d, _, e in G.EV[aid] if d >= day and e['from'] == team and e['to'] != team), ('9999-01-01', ''))
    out = less_pay(aid, out, team, day, left)
    return less_owed(aid, out, team, left) if how in ('waive', 'release') else out


def buys(y, paid):
    """The points a share of the cap buys that season, read off the table by hand."""
    pts = TP.BUYS[next(f'{a}-{b}' for a, b in TP.ERAS if a <= y <= b)]
    k = 1
    while k < len(pts) - 1 and pts[k][0] < paid:
        k += 1
    (x0, v0), (x1, v1) = pts[k - 1], pts[k]
    return v0 if paid <= x0 else v0 + (v1 - v0) * (paid - x0) / (x1 - x0)


def of_season(y, a, b):
    """The share of a season between two days."""
    p, q = (dt.date.fromisoformat(x) for x in TP.SEASON_DAYS[y])
    clip = lambda d: min(q, max(p, dt.date.fromisoformat(d)))
    return max(0.0, (clip(b) - clip(a)).days / (q - p).days)


def less_pay(aid, by, team, day, until):
    """by, less the points that his salary buys, for the share of each season between two days."""
    out = dict(by)
    for (br, y), v in TP.SALARY.items():
        if br == aid[7:] and 2006 <= y <= LAST and G.season_of(day) <= y <= G.season_of(until):
            out[y] = out.get(y, 0.0) - buys(y, v.get(TP.SAL._team(team, y), max(v.values())) / TP.cap(y)) * of_season(y, day, until)
    return out


def less_owed(aid, by, team, gone):
    """by, less what a team that waived him that day still had on its books for him, from the payrolls of the seasons played."""
    out, back = dict(by), next((G.season_of(d) for d, _, e in G.EV[aid] if d > gone and e['to'] == team), 9999)
    for (br, season, t), pay in TP.SAL._data()['sal'].items():
        y = int(season[:4]) + 1
        if br == aid[7:] and t == TP.SAL._team(team, y) and max(2006, G.season_of(gone)) <= y <= LAST and y < back:
            out[y] = out.get(y, 0.0) - buys(y, pay / TP.cap(y)) * of_season(y, gone, '9999-01-01')
    return out


def sent_off(aid, at, team):
    """What giving him up in this trade cost, from the seasons he then had: less his pay, whole while the contract he left on ran, then by the
    chance that day that his team would still have had him, and nothing after it if those seasons were not worth their pay."""
    day, end = G.EV[aid][at][0], G.hold_ends(aid, at)
    y0, to = G.season_of(day), G.EV[aid][at][2]['to']
    by = less_pay(aid, dict(G.held(aid, at)), to, day, G.EV[aid][end][0] if end is not None else '9999-01-01')
    if end is not None and G.EV[aid][end][2]['kind'] in ('waive', 'release'):
        by = less_owed(aid, by, G.EV[aid][end][2]['from'], G.EV[aid][end][0])
    kept, L = G._cm().on_the_day(aid, team, day), TP.contract(aid, team, day) or 0
    later = {y: v * kept.get(y, 0) for y, v in by.items() if y >= y0 + L}
    worth = sum(v / 1.05 ** (y - y0) for y, v in B.lost(aid, at, team).items() if y >= y0 + L)       # with the seasons to come, which are not in the totals
    return {**{y: v for y, v in by.items() if y < y0 + L}, **(later if worth > 0 else {})}


def by_hand(j, i, out):
    """The same from the season totals, or None where a stay cannot be told apart in them (two stays with one team, or a trade in
    the chain that also sent players other moves brought)."""
    onward = {a for k, m in enumerate(j.m) if k not in out and m.get('p') for a in j.moves[k]['out']}
    first, team, want, seen = j.moves[i], j.team, collections.Counter(), set()
    if first['type'] not in ('draft', 'signing', 'waiver claim', 'trade') or min(out) < i:
        return None
    if first['type'] == 'trade' and any(not a.startswith('player:') for a in first['in'] + first['out']):
        return None
    drafted = {f"player:{j.moves[k]['player_br']}" for k in out if j.moves[k]['type'] == 'draft'}
    sent = {a for k in out if k != i and j.moves[k]['type'] in W.TRADES for a in j.moves[k]['out']}
    for k in sorted(out):
        d = j.moves[k]
        if d['type'] in W.TRADES:
            if k == i:
                for e in G.BYTX[d['tx']]:
                    if e['from'] == team and e['asset'] in d['out']:
                        at = G.pos_of(e['asset'], d['tx'], e['kind'], e['from'], e['to'], e['date'])
                        if not G.signed_and_traded(e['asset'], at):
                            want.update({y: -v for y, v in sent_off(e['asset'], at, team).items()})
            elif sum(any(x in out for x in ks) for ks, *_ in j.m[k].get('p', ())) < sum(a.startswith(REAL) for a in d['out']):
                return None
            got = [a for a in d['in'] if a.startswith(REAL)]
            if onward & set(got):                                 # a piece it brought went on in a trade that stands
                return None
            for a in got:
                if not a.startswith('player:') and a not in sent and f"player:{(G.A[a].get('became') or '').replace('player:', '')}" not in drafted:
                    e = next(e for e in G.BYTX[d['tx']] if e['to'] == team and e['asset'] == a)
                    held, (Y, ov) = dict(G.held(a, G.pos_of(a, d['tx'], e['kind'], e['from'], e['to'], e['date']))), (G.A[a].get('year'), G.A[a].get('overall'))
                    if a.startswith('pick:') and Y and Y < 2005:
                        held = {y: v for y, v in held.items() if y <= Y + 4}
                    if held and a.startswith('pick:') and Y >= 2005:                 # a pick: its four rookie seasons, less the slot's pay
                        cost = TP.pick_costs(Y + 1, ov or TP.slot_like(held, G.TODAY), 1 if (ov or TP.slot_like(held, G.TODAY)) <= 30 else 2)
                        held = {y: v - cost[y] for y, v in held.items() if y in cost}
                    want.update(held)
        else:
            got = [f"player:{d['player_br']}"] if d['type'] == 'draft' else [d['asset']] if d['type'] in ('signing', 'waiver claim') else []
        for a in got:
            if a.startswith('player:') and a not in seen:
                seen.add(a)
                if sum(e['to'] == team and e['from'] != team for _, _, e in G.EV.get(a, [])) > 1:
                    return None
                want.update(here(a, team, d['agreed']))
    if first['type'] == 'draft':
        Y, ov, _ = rw = G.rights_window(f"player:{first['player_br']}", first['date'])
        cost = TP.pick_costs(Y + 1, ov, 1 if ov <= 30 else 2) if Y >= 2005 else None
        want.update({y: -(v - cost[y] if cost else v) for y, v in G.slot_held(*rw) if (y in cost if cost else y <= Y + 4)})
    for k in out:                                                 # luck in the draft is out of the score already, so taking the pick out does not take it again
        if j.moves[k]['type'] == 'draft':
            if len(out) > 1:
                return None
            luck, aid = LUCK.get(j.moves[k]['decision_id'], {}), f"player:{first['player_br']}"
            want = luckless(want, luck, int(first['date'][:4]))
            at = next((n for n, (d, _, e) in enumerate(G.EV[aid]) if d >= first['date'] and e['from'] == team and e['to'] != team), None)
            if aid in onward and at is not None:                  # the trade that sent him on gave up the whole of him, luck and all
                want = {y: want.get(y, 0) - luck.get('same', 0.0) * v for D in (sent_off(aid, at, team),) for y in set(want) | set(D) for v in (D.get(y, 0.0),)}
    return want


def luckless(want, luck, Y):
    lot = {y: v for y, v in luck.get('lottery', ()) if y <= Y + 4}
    return {y: want.get(y, 0) * (1 - luck.get('same', 0.0)) - lot.get(y, 0) for y in set(want) | set(lot)}


class SecondCalculation(unittest.TestCase):
    def test_a_move_taken_out_from_the_season_totals(self):
        n, off = 0, []
        for j in JOBS:
            for i in range(len(j.moves)):
                out = W.fall({i}, j.m)
                want = by_hand(j, i, out)
                if want is None:
                    continue
                by = gone(j, out)
                n += 1
                gap = max([abs(by[y] - want[y]) for y in set(by) | set(want) if y <= LAST and j.P.get(y)] or [0])
                if gap > 1:
                    off.append((round(gap, 1), j.r['person'], j.moves[i]['type'], j.moves[i]['agreed'], j.moves[i].get('player') or j.moves[i].get('text', '')[:80]))
        print(f'{n} moves taken out, {len(off)} off by more than a point', off[:12])
        self.assertGreater(n, 600)
        self.assertEqual(off, [])

    def test_nothing_out_changes_nothing(self):
        for j in JOBS:
            self.assertEqual(j.score(set()), (0, 0))


class ByHand(unittest.TestCase):
    def test_bane(self):
        """Memphis without Desmond Bane: his four seasons to 2023-24 and 2024-25 go; the 2025 trade that sent him on falls too."""
        j = job('Zach Kleiman')
        i = move(j, type='draft', player='Desmond Bane')
        out = W.fall({i}, j.m)
        kinds = {(j.moves[k]['type'], j.moves[k]['agreed'][:4]) for k in out}
        self.assertIn(('extension', '2023'), kinds)
        self.assertIn(('trade', '2025'), kinds)
        self.assertNotIn(('trade', '2020'), kinds)              # the draft-night trade stands: he takes the slot's average with that pick

    def test_the_draft_night_trade_takes_the_pick_with_it(self):
        j = job('Zach Kleiman')
        i = move(j, type='draft', player='Desmond Bane')
        brought = [k for k, m in enumerate(j.moves) if m['type'] == 'trade' and j.moves[i]['agreed'][:7] <= m['agreed'][:7] <= '2020-12' and f"player:{j.moves[i]['player_br']}" in m['in']]
        self.assertEqual(len(brought), 1)
        self.assertIn(i, W.fall(set(brought), j.m))

    def test_wade(self):
        """Riley without Wade gives up two titles and about 38 wins beyond Wade's pay (his luck in that lottery is out already).
        By hand, his 13 seasons there gave 1,734 points beyond what his salaries buy (Dec 27's price), 2004 and 2005 whole. The average
        No. 5 pick's four rookie seasons take off 274, and the 17.9% of the pick that was luck the rest: 1,199."""
        j = job('Pat Riley')
        p, t = j.score(W.fall({move(j, type='draft', player='Dwyane Wade')}, j.m))
        self.assertAlmostEqual(p, -1199, delta=60)
        self.assertAlmostEqual(t, -1.92, delta=0.2)


class BestAndWorst(unittest.TestCase):
    """The three best and worst at the top of a GM's page: each by itself, and a man listed once."""
    @staticmethod
    def top(j):
        t = W.top(j, W.load('gm_titles_meta.json')['lambda'], [{'h': 1} if W.same_deal(j, i) else {} for i in range(len(j.moves))])
        return {k: [j.moves[x[0]] for x in v] for k, v in t.items()}, t

    def test_riley(self):
        best, _ = self.top(job('Pat Riley'))
        self.assertEqual({m.get('player') or ('LeBron James' if 'player:jamesle01' in m.get('in', ()) else '') for m in best['best'][:2]}, {'Dwyane Wade', 'LeBron James'})

    def test_the_anunoby_trade(self):
        """Adam, Dec 24, 2026: "It directly led to winning a championship." OG Anunoby played 17 of New York's 19 playoff games in 2026,
        Immanuel Quickley none of Toronto's 7, so the title counts for the trade, and it is on neither list of worst moves."""
        self.assertEqual(PS.share(G.vid_of('player:quickim01'), 2026), 0)
        self.assertGreater(PS.share(G.vid_of('player:anunoog01'), 2026), 1)
        j = job('Leon Rose')
        i = next(k for k, d in enumerate(j.moves) if d['type'] == 'trade' and 'player:anunoog01' in d['in'])
        p, t = j.alone(i, done=True)
        self.assertGreater(t, 0.1)
        self.assertGreater(p + W.load('gm_titles_meta.json')['lambda'] * t, 0)
        self.assertNotIn(i, [x[0] for x in self.top(j)[1]['worst']])

    def test_the_young_trade(self):
        """Adam, the same day: "His contract is one of the worst now." Giving up Trae Young costs Atlanta what he gave beyond his pay on the deal
        he left on, and nothing for the four-year one he then signed in Washington, which is not worth its pay."""
        a = 'player:youngtr01'
        at = next(k for k, (_, _, e) in enumerate(G.EV[a]) if e['kind'] == 'trade' and e['from'] == 'ATL' and e['to'] == 'WAS')
        went = B.lost(a, at, 'ATL')
        self.assertLess(went[2026], 0)
        self.assertEqual([y for y in went if y > 2027], [])
        self.assertNotIn('player:youngtr01', [x for m in self.top(job('Onsi Saleh'))[0]['worst'] for x in m.get('out', ())])

    def test_odom(self):
        """Miami gave up Lamar Odom in 2004 on a deal through 2009, and won the title in 2006 with what it got: nothing for that one. In the others
        only what he gave beyond his pay counts, for titles too, and after that deal by the chance he would have stayed."""
        a, vid = 'player:odomla01', G.vid_of('player:odomla01')
        at = next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == 'MIA' and x[2]['kind'] == 'trade')
        L, kept = TP.contract(a, 'MIA', G.EV[a][at][0]), G._cm().on_the_day(a, 'MIA', G.EV[a][at][0])
        won, pts = B.lost(a, at, 'MIA', title=True), B.full(a, at)
        self.assertIn(2005 + L - 1, (2008, 2009))
        self.assertNotIn(2006, won)
        for y in (2007, 2011):
            self.assertAlmostEqual(won[y], max(0, pts[y]) * PS.share(vid, y) * (kept[y] if y == 2011 else 1), delta=0.1)
        self.assertLess(won[2011], 0.6 * G.VAL[(vid, 2011)] * PS.share(vid, 2011) * kept[2011])

    def test_holiday_to_portland(self):
        """Boston sent out Jrue Holiday in 2025 on $32.4 million: that is what a good starter costs, and he did not start for a title team there.
        Until Dec 24, 2026 the title half forgot the pay, and this was Brad Stevens's worst trade."""
        a = 'player:holidjr01'
        at = next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == 'BOS' and x[2]['kind'] == 'trade')
        pts = B.full(a, at)
        for y, v in B.lost(a, at, 'BOS', title=True).items():
            if y <= LAST:
                self.assertLessEqual(v, max(0, pts[y]) * B.run(a, y) + 0.1)
        self.assertNotIn(a, [x for m in self.top(job('Brad Stevens'))[0]['worst'] for x in m.get('out', ())])

    def test_a_title_won_cannot_be_lost(self):
        """Norris Cole, Miami's pick in 2011, gave less than nothing in two seasons that ended in titles. No move is charged for a title that was won."""
        j = job('Pat Riley')
        i = move(j, type='draft', player='Norris Cole')
        for y in (2012, 2013):
            self.assertLess(j.m[i]['tv'].get(y, 0), 0)
            self.assertEqual(j.given_up({}, {y: j.m[i]['tv'][y]}, shared=True)[1], 0)

    def test_a_title_season_has_one_rate(self):
        """Lakers, 2020: a point brings the same part of the title whoever gave it, and no man more than the season counts for (0.57: half a title won,
        half its chance of 13%). Off the curve, each taken out by himself, Alex Caruso had cost them as much of it as Anthony Davis."""
        import titlecurve as TC
        j, c = job('Rob Pelinka'), TC.realized('LAL', 2020)
        vals = {p: G.VAL[(G.vid_of(f'player:{p}'), 2020)] * PS.share(G.vid_of(f'player:{p}'), 2020) for p in ('davisan02', 'jamesle01', 'carusal01', 'greenda02')}
        t = {p: -j.given_up({}, {2020: v}, shared=True)[1] for p, v in vals.items()}
        self.assertAlmostEqual(c['E'], 0.13, delta=0.02)
        worth = (1 + c['E']) / 2
        self.assertAlmostEqual(t['greenda02'] / t['carusal01'], vals['greenda02'] / vals['carusal01'], delta=0.001)
        self.assertAlmostEqual(t['carusal01'], vals['carusal01'] * c['slope'] * worth / c['E'], delta=0.001)
        self.assertAlmostEqual(t['davisan02'], worth, delta=0.001)
        self.assertEqual(t['davisan02'], t['jamesle01'])

    def test_let_go_for_the_minimum(self):
        """Garrison Mathews left Houston and signed for the minimum: any team could have had him, so letting him go cost nothing. Alex Caruso left
        the Lakers for $37 million over four years: that did."""
        gone = lambda a, t: next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == t and x[2]['kind'] in ('waive', 'release', 'lapsed (inferred)'))
        self.assertGreater(sum(B.lost('player:carusal01', gone('player:carusal01', 'LAL'), 'LAL', free=True).values()), 100)
        n = 0
        for a, ev in G.EV.items():
            for at, (day, _, e) in enumerate(ev[:-1]):
                to = ev[at + 1][2]['to']
                y = G.season_of(ev[at + 1][0])
                pay = TP.pay_share(a[7:], y, to) if a.startswith('player:') else None
                if e['kind'] == 'lapsed (inferred)' and day >= '2006-01-01' and pay and pay <= 0.025 and to != e['from'] and ev[at + 1][0][:4] == day[:4]:
                    self.assertEqual(B.lost(a, at, e['from'], free=True), {}, (a, day))
                    n += 1
        self.assertGreater(n, 100)

    def test_what_a_waived_man_is_still_owed(self):
        """Milwaukee waived Damian Lillard in July 2025 and still has him on its books through 2029-30, $22.5 million then $21.3 million a season
        (Hoops Rumors, Dec 2026: Portland's pay takes some off). Each of those seasons counts against the trade that brought him."""
        a = 'player:lillada01'
        end = next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == 'MIL' and x[2]['kind'] in ('waive', 'release'))
        due = B.waived(a, end)
        self.assertEqual(sorted(due), [2026, 2027, 2028, 2029, 2030])
        self.assertAlmostEqual(TP.owed_after('lillada01', 2027, 'MIL') * TP.cap(2027), 21311053, delta=2)
        self.assertAlmostEqual(due[2026], buys(2026, 22516603 / TP.cap(2026)), delta=1)

    def test_a_bad_new_deal_is_its_own_move(self):
        """Memphis drafted Ja Morant second; the extension that cost more than he gave is a move of its own, not held against the pick."""
        j = job('Zach Kleiman')
        i, k = move(j, type='draft', player='Ja Morant') if any(m.get('player') == 'Ja Morant' and m['type'] == 'draft' for m in j.moves) else None, move(j, type='extension', asset='player:moranja01')
        self.assertIn(k, j.bad_deals)
        if i is not None:
            own, ext = j.alone(i, done=True)[0], j.alone(k, done=True)[0]
            self.assertLess(ext, 0)
            q = 1 - LUCK.get(j.moves[i]['decision_id'], {}).get('same', 0)
            whole = -j.given_up(*j.brought(i), done=True, shared=True)[0]
            self.assertAlmostEqual(own, whole - q * ext, delta=1)

    def test_a_star_who_walked(self):
        """Dallas let Jalen Brunson go on June 30, 2022: his first season elsewhere is the one that began that fall. From there on his Knicks
        seasons less their pay, by the chance he would have stayed. (Until Dec 24, 2026 a deal that ran out in June counted as if no one had signed him.)"""
        a = 'player:brunsja01'
        at = next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == 'DAL' and x[0] == '2022-06-30')
        cost, pts, kept = B.lost(a, at, 'DAL', free=True), B.full(a, at), G._cm().on_the_day(a, 'DAL', '2022-06-30')
        self.assertAlmostEqual(cost[2023], pts[2023], delta=0.1)
        self.assertAlmostEqual(cost[2024], pts[2024] * kept[2024] / kept[2023], delta=0.1)
        self.assertGreater(sum(v for y, v in cost.items() if y <= LAST), 150)                 # by hand, before that chance: 18, 166, 40 and -35 points beyond his pay

    def test_the_share_beyond_new_pay(self):
        """BEYOND, measured again: regulars (60 points or more in a season, about two wins) who left since July 2005, past the contract they left on."""
        raw = net = n = 0
        for a, ev in G.EV.items():
            for at, (day, _, e) in enumerate(ev):
                free = e['kind'] in ('lapsed (inferred)', 'release', 'waive')
                if not a.startswith('player:') or day < '2005-07-01' or not (free or e['kind'] == 'trade') or e['from'] in G.NON_TEAM or G.in_rights(a, at) or G.signed_and_traded(a, at):
                    continue
                y0 = G.season_of(day) + (free and not G.SN.in_season(day) and day[5:7] < '07')
                if free and (at + 1 >= len(ev) or ev[at + 1][2]['to'] == e['from'] or G.season_of(ev[at + 1][0]) > y0 + 1):
                    continue
                first, kept = y0 + (0 if free else TP.contract(a, e['from'], day) or 0), G._cm().on_the_day(a, e['from'], day)
                held = {y: v for y, v in dict(G.held(a, at)).items() if first <= y <= LAST}
                if max(held.values(), default=0) < 60:
                    continue
                cost, k1 = B.lost(a, at, e['from'], free=free), kept.get(min(held)) or 1.0
                raw += sum(v * (min(1.0, kept.get(y, 0) / k1) if free else kept.get(y, 0)) for y, v in held.items())
                net += sum(cost.get(y, 0) for y in held)
                n += 1
        self.assertGreater(n, 350)
        self.assertAlmostEqual(net / raw, B.BEYOND, delta=0.04)

    def test_by_itself(self):
        """Immanuel Quickley for New York: what he gave until the trade to Toronto (December 2023), then what he was worth that day beyond
        his pay, less the slot's average. What he became in Toronto is the trade's to answer for."""
        j = job('Leon Rose')
        i, k = move(j, type='draft', player='Immanuel Quickley'), next(k for k, d in enumerate(j.moves) if d['type'] == 'trade' and 'player:quickim01' in d['out'])
        a = 'player:quickim01'
        went = B.lost(a, next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == 'NYK' and x[2]['kind'] == 'trade'), 'NYK')
        then = B.then(a, j.moves[k])[0]
        q = 1 - LUCK.get(j.moves[i]['decision_id'], {}).get('same', 0)
        want = sum(j.P.get(y, 0) * (j.m[i]['v'].get(y, 0) + q * (then.get(y, 0) - went.get(y, 0))) for y in range(2021, 2040))
        self.assertAlmostEqual(j.alone(i)[0], want, delta=1)

    def test_one_deal(self):
        """Quickley was drafted for New York in a trade: the page lists the two as one move, at the sum of both."""
        j = job('Leon Rose')
        i = move(j, type='draft', player='Immanuel Quickley')
        k = next(k for k, d in enumerate(j.moves) if d['type'] == 'trade' and 'player:quickim01' in d['in'])
        with unittest.mock.patch.object(W, 'SHOWN', 999):
            rows = {x[0]: x[1] for side in self.top(j)[1].values() for x in side}
        self.assertNotIn(i, rows)
        self.assertAlmostEqual(rows[k], j.alone(i, done=True)[0] + j.alone(k, done=True)[0], delta=0.2)

    def test_kept_all_along(self):
        """A man still there counts all he gave: nothing is added or taken for a trade that never came. His extension is part of it
        while it is worth its pay, and a move of its own when it is not (15 points short on Dec 27, 2026, with Houston's title chance at 12%)."""
        j = job('Rafael Stone')
        i = move(j, type='draft', player='Alperen Şengün')
        self.assertNotIn(i, {k for k, v in j.passed_on.items() if v})
        whole = lambda st: sum(v * j.P.get(y, 0) for y, v in st.items())  # noqa: E731
        apart = sum(whole(j.deals[k][1]) * (1 - W.gm5_luck(j.moves[i])) for k in j.bad_deals if i in j.deals[k][0])
        self.assertAlmostEqual(j.alone(i)[0], whole(j.m[i]['v']) - apart, delta=0.01)

    def test_a_man_is_listed_once(self):
        """Once for what he gave; a new deal that cost more than he gave is a move of its own beside it (Jalen Green in Houston)."""
        for j in JOBS:
            rows = [(k, m) for side in self.top(j)[1].values() for k, m in ((x[0], j.moves[x[0]]) for x in side) if m['type'] not in W.TRADES + W.LET_GO]
            who = [f"player:{m['player_br']}" if m['type'] == 'draft' else m['asset'] for k, m in rows if k not in j.bad_deals]
            self.assertEqual(len(who), len(set(who)), j.r['person'])
            self.assertTrue(all(j.moves[k]['type'] in W.RETAIN for k in j.bad_deals), j.r['person'])


class PlayoffMinutes(unittest.TestCase):
    """playoff_share.py against ESPN's own playoff and season minutes (read Dec 24, 2026)."""

    def test_against_espn(self):
        for who, y, po, games, rs, season in (('anunoog01', 2026, 586, 19, 2224, 82), ('barrerj01', 2026, 271, 7, 1726, 82), ('jamesle01', 2012, 983, 23, 2326, 66)):
            self.assertAlmostEqual(PS.share(G.vid_of(f'player:{who}'), y), (po / games) / (rs / season), delta=0.01, msg=who)

    def test_who_has_a_share(self):
        for y, rows in PS.table().items():
            made = sum(m for _, m in rows.values())
            self.assertGreater(made, 150, y)                       # sixteen teams, ten men or more
            self.assertLess(made, len(rows), y)
            self.assertTrue(all(v >= 0 for v, _ in rows.values()), y)


class Rules(unittest.TestCase):
    M = lambda self, n=(), p=(): {'n': list(n), 'p': [(ks, w, {}) for ks, w in p]}

    def test_a_throw_in_does_not_undo_a_trade(self):
        ms = [self.M(), self.M(), self.M(p=[([0], 0.04), ([1], 0.93)]), self.M(n=[2])]
        self.assertEqual(W.fall({0}, ms), {0})
        self.assertEqual(W.fall({1}, ms), {1, 2, 3})

    def test_two_halves(self):
        ms = [self.M(), self.M(), self.M(p=[([0], 0.3), ([1], 0.3)])]
        self.assertEqual(W.fall({0}, ms), {0})
        self.assertEqual(W.fall({0, 1}, ms), {0, 1, 2})

    def test_links(self):
        t = lambda i, o: {'type': 'trade', 'in': i, 'out': o}
        ds = [{'type': 'signing', 'asset': 'player:a'}, t(['pick:x'], ['player:a']), {'type': 'draft', 'player_br': 'b'}, {'type': 'extension', 'asset': 'player:b'},
              {'type': 'draft', 'player_br': 'c'}, t(['player:c'], ['player:z']), {'type': 're-signing', 'asset': 'player:c'}]
        self.assertEqual(W.links(ds, {'pick:x': 'b'}), [{}, {'player:a': [0]}, {'pick:x': [1]}, {'player:b': [2]}, {'player:c': [5]}, {}, {'player:c': [4, 5]}])


class Page(unittest.TestCase):
    def test_the_pages_arithmetic_is_pythons(self):
        """page/whatif.js, run by node on the files built, against Job.score: every move alone, and all of them."""
        lam = json.load(open(os.path.join(G.OUT, 'gm_titles_meta.json')))['lambda']
        idx = json.loads(gzip.open(os.path.join(PUB, 'index.json.gz')).read())
        files = {b['id']: b['file'] for b in idx['boards']['active']}
        js = open(os.path.join(HERE, 'page', 'whatif.js')).read()
        run = js + '''
const fs = require('fs'), z = require('zlib'), out = {};
for (const [f, key] of JSON.parse(process.argv[2])) {
  const D = JSON.parse(z.gunzipSync(fs.readFileSync(f)));
  const k = Object.keys(D.jobs).find((x) => x.startsWith(key)), d = D.jobs[k];
  WI = { d: { ...d, grid: D.grid }, only: false, on: new Set() };
  out[f] = d.moves.map((m, i) => { const o = wiDown(new Set([i])), r = wiSum(o); return [o.size, r.pts, r.tit]; });
  const r = wiSum(new Set(d.moves.map((m, i) => i))); out[f].push([d.moves.length, r.pts, r.tit]);
  WI.only = true; out[f].push([wiOut().size, 0, 0]);
}
console.log(JSON.stringify(out));'''
        with tempfile.NamedTemporaryFile('w', suffix='.js', delete=False) as f:
            f.write(run)
        import team_codes
        want = {os.path.join(PUB, 'whatif', files[j.r['person_id']] + '.json.gz'): j for j in JOBS}
        got = json.loads(subprocess.run(['node', f.name, json.dumps([[p, team_codes.canon(j.team) + '|'] for p, j in want.items()])], check=True, capture_output=True, text=True).stdout)
        os.unlink(f.name)
        for p, j in want.items():
            for i, (n, pts, tit) in enumerate(got[p][:-1]):
                out = W.fall({i}, j.m) if i < len(j.moves) else set(range(len(j.moves)))
                a, b = j.score(out)
                self.assertEqual(n, len(out), (j.r['person'], i))
                self.assertLess(abs(pts - a) + lam * abs(tit - b), 6 + 0.002 * abs(a + lam * b), (j.r['person'], i, pts, a, tit, b))      # rounding in the file


class SeasonInProgress(unittest.TestCase):
    """B476: the season under way counted as a whole one while the games to come were also in what he leaves."""

    def test_the_part_played(self):
        self.assertEqual(gm5.played_share('BOS', LAST), 1)
        for t in ('BOS', 'LAL', 'MIA'):
            n = sum(d <= G.TODAY for d in gm5.season_games(t, G.NOW_SEASON))
            self.assertAlmostEqual(gm5.played_share(t, G.NOW_SEASON), min(1, n / 82), places=6)

    def test_nobody_is_credited_with_more_than_the_games_played(self):
        for r in SPELLS:
            if r['active'] and r['ranked'] and r['start'] >= f'{LAST}-07-01':        # his whole job is this season
                full = abs(gm5.ADJ.get((r['team'], G.NOW_SEASON), 0) * gm5.ADJ_TO_VALUE)
                self.assertLessEqual(abs(r['produced_margin_adj']), full * gm5.played_share(r['team'], G.NOW_SEASON) + 1, r['person'])


if __name__ == '__main__':
    unittest.main(verbosity=1)
