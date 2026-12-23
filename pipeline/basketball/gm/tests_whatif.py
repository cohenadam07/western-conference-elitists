"""
tests_whatif.py — the What if tab: a GM's score with moves taken out (whatif.py), and the season in progress (B476), on the built state.

A second calculation by a different route: whatif.py adds up the conserved streams. Here a move taken out is worked out from the
season totals: what each player it brought gave this team (his Savant value times his share of minutes here), less the slot's average
for a draft pick, less what the players sent out gave after they left. Then hand-checked cases, the rules on made-up moves, and the
page's own arithmetic (page/whatif.js) against Python's on the files built.

    python3 tests_whatif.py      # after build_page.py
"""
import collections, gzip, json, os, subprocess, tempfile, unittest

import grade as G
import gm5
import whatif as W

HERE = os.path.dirname(os.path.abspath(__file__))
PUB = os.path.join(HERE, '..', '..', '..', 'public', 'gms')
LAST = G.NOW_SEASON - 1
SPELLS = json.load(open(os.path.join(G.OUT, 'gm_spells.json')))
LUCK = json.load(open(os.path.join(G.OUT, 'gm_pick_luck.json')))
WHO = ('Pat Riley', 'Sean Marks', 'Zach Kleiman', 'Rafael Stone', 'Leon Rose', 'Koby Altman')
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
            for ks, _, st in m.get('p', ()):
                if any(k in out for k in ks):
                    by.update({y: -v for y, v in st.items()})
    return by


def here(aid, team, day):
    """What he gave this team from that season on, from the season totals."""
    vid = G.vid_of(aid)
    return {y: G.VAL[(vid, y)] * G.SHARE.get((vid, y), {}).get(team, 0.0) for y in range(G.season_of(day), LAST + 1) if (vid, y) in G.VAL}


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
                            want.update({y: -v for y, v in G.held(e['asset'], at)})
            elif sum(any(x in out for x in ks) for ks, _, _ in j.m[k].get('p', ())) < sum(a.startswith(REAL) for a in d['out']):
                return None
            got = [a for a in d['in'] if a.startswith(REAL)]
            if onward & set(got):                                 # a piece it brought went on in a trade that stands
                return None
            for a in got:
                if not a.startswith('player:') and a not in sent and f"player:{(G.A[a].get('became') or '').replace('player:', '')}" not in drafted:
                    e = next(e for e in G.BYTX[d['tx']] if e['to'] == team and e['asset'] == a)
                    want.update(dict(G.held(a, G.pos_of(a, d['tx'], e['kind'], e['from'], e['to'], e['date']))))
        else:
            got = [f"player:{d['player_br']}"] if d['type'] == 'draft' else [d['asset']] if d['type'] in ('signing', 'waiver claim') else []
        for a in got:
            if a.startswith('player:') and a not in seen:
                seen.add(a)
                if sum(e['to'] == team and e['from'] != team for _, _, e in G.EV.get(a, [])) > 1:
                    return None
                want.update(here(a, team, d['agreed']))
    if first['type'] == 'draft':
        want.update({y: -v for y, v in G.slot_held(*G.rights_window(f"player:{first['player_br']}", first['date']))})
    for k in out:                                                 # luck in the draft is out of the score already, so taking the pick out does not take it again
        for part in ('pick', 'lottery'):
            want.update({y: -v for y, v in LUCK.get(j.moves[k]['decision_id'], {}).get(part, ())})
    return want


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
        """Riley without Wade gives up more than half a title and about 85 wins (his luck in that lottery is out of the score already)."""
        j = job('Pat Riley')
        p, t = j.score(W.fall({move(j, type='draft', player='Dwyane Wade')}, j.m))
        self.assertAlmostEqual(p, -2766, delta=300)
        self.assertLess(t, -0.5)


class BestAndWorst(unittest.TestCase):
    """The three best and worst at the top of a GM's page: each by itself, and a man listed once."""
    @staticmethod
    def top(j):
        t = W.top(j, W.load('gm_titles_meta.json')['lambda'], [{'h': 1} if W.same_deal(j, i) else {} for i in range(len(j.moves))])
        return {k: [j.moves[x[0]] for x in v] for k, v in t.items()}, t

    def test_riley(self):
        best, _ = self.top(job('Pat Riley'))
        self.assertEqual(best['best'][0].get('player'), 'Dwyane Wade')
        self.assertIn('player:jamesle01', best['best'][1]['in'])
        self.assertEqual((best['worst'][0]['type'], best['worst'][0]['asset']), ('left in free agency', 'player:jamesle01'))

    def test_by_itself(self):
        """Immanuel Quickley for New York: what he gave until the trade to Toronto (December 2023), then what he was worth that day,
        less the slot's average. What he became in Toronto is the trade's to answer for, so his drafting is behind signing Jalen Brunson."""
        j = job('Leon Rose')
        i, k = move(j, type='draft', player='Immanuel Quickley'), next(k for k, d in enumerate(j.moves) if d['type'] == 'trade' and 'player:quickim01' in d['out'])
        a, day = 'player:quickim01', j.moves[k]['agreed']
        went = dict(G.held(a, next(n for n, x in enumerate(G.EV[a]) if x[2]['from'] == 'NYK' and x[2]['kind'] == 'trade')))
        then = G.expected(a, 'NYK', day)[0]
        q = 1 - LUCK.get(j.moves[i]['decision_id'], {}).get('same', 0)
        want = sum(j.P.get(y, 0) * (j.m[i]['v'].get(y, 0) + q * (then.get(y, 0) - went.get(y, 0))) for y in range(2021, 2040))
        self.assertAlmostEqual(j.alone(i)[0], want, delta=1)
        self.assertLess(sum(then.values()), sum(went.values()))
        self.assertEqual(self.top(j)[0]['best'][0].get('player'), 'Jalen Brunson')

    def test_one_deal(self):
        """Quickley was drafted for New York in a trade: the page lists the two as one move, at the sum of both."""
        j = job('Leon Rose')
        i = move(j, type='draft', player='Immanuel Quickley')
        k = next(k for k, d in enumerate(j.moves) if d['type'] == 'trade' and 'player:quickim01' in d['in'])
        rows = {x[0]: x[1] for side in self.top(j)[1].values() for x in side}
        self.assertNotIn(i, rows)
        self.assertAlmostEqual(rows[k], j.alone(i)[0] + j.alone(k)[0], delta=0.2)

    def test_kept_all_along(self):
        """A man still there counts all he gave: nothing is added or taken for a trade that never came."""
        j = job('Rafael Stone')
        i = move(j, type='draft', player='Alperen Şengün')
        self.assertNotIn(i, {k for k, v in j.passed_on.items() if v})
        self.assertAlmostEqual(j.alone(i)[0], sum(v * j.P.get(y, 0) for y, v in j.m[i]['v'].items()), delta=0.01)

    def test_a_man_is_listed_once(self):
        for j in JOBS:
            who = [m.get('player') or m.get('asset') for side in self.top(j)[0].values() for m in side if m['type'] not in W.TRADES + W.LET_GO]
            self.assertEqual(len(who), len(set(who)), j.r['person'])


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
