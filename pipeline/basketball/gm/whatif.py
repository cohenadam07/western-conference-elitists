"""whatif.py — a GM's score with some of his moves taken out, or with only some of them (Adam, Dec 23, 2026).

A move taken out, in plain words:
  a trade                    he keeps what he sent and never gets what came back
  a draft pick               he takes what the slot usually brings instead
  a signing, a claim         the place goes to a freely available player (replacement level, zero points)
  a re-signing, an extension the player leaves when the deal before it ended, for nothing
  a release, a man let walk  he stays, and plays as he did where he went next
Later moves that used what it brought go with it: an extension of a man he never got, the pick a trade brought in, a trade that
sent him on. A trade falls only if what is missing was half or more of what he sent, by its worth that day; otherwise it stands
without that piece (Cole Aldrich went along in the James Harden trade: without him it still happens). What the team would have
done instead is not guessed. Coaches are not here: they are never in the ranking.

The sums. The conserved streams (grade.py, checked by conserve.py) say what each move brought a team, season by season; every
season's add up, with the moves no one decided, to what the team's players produced. GM Value Added is margin while he was in
charge plus what he left less what he inherited, so a move's part of it is its stream over his seasons, at his share, and its
stream after them as "left" counts it: 5% a year from the day he left. A re-signing or an extension moves nothing in the
conserved books (the points belong to the move that brought the man), so what it kept counts only while that move stands. A pick
counts without its luck (pickluck.py), as in the score. Titles do not add up move by move, so they are read off the team's own
curve each season at the strength it would have had with all the points taken out together (titlecurve.py, gm5.counted_at). What
he inherited does not change.

    python3 whatif.py        # after gm5.py and titles_dec.py -> out/whatif_report.txt; build_page.py writes the page's files (gms/whatif/)
"""
import collections, copy, functools, json, os, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
K = '0.05'
GRID = list(range(-1200, 2601, 100))      # value points taken out of a season: the title curve is read at these, straight lines between
RETAIN = ('re-signing', 'extension')
TRADES = ('trade', 'sign-and-trade')
LET_GO = ('waiver', 'release', 'left in free agency')
SAME_DEAL = 400                            # days: a drafted man's first contract is part of drafting him


@functools.lru_cache(None)
def load(f):
    return json.load(open(os.path.join(OUT, f)))


def days(a, b):
    import datetime as dt
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


# ---------------------------------------------------------------- which moves hang on which
MAIN = 0.5                                 # the part of what he sent, by its worth that day, without which a trade does not happen (to the same hundred-thousandth as page/whatif.js, so a trade 49.97% paid for with a man falls in neither)


def links(decs, became):
    """For each move, {asset it used: the moves in the same job it stands on (their places in decs)}. decs in date order.
    became: {pick asset: the player it became}."""
    have, needs = {}, []                   # have: asset -> the moves his having it stands on now
    for i, d in enumerate(decs):
        t, need = d['type'], {}
        if t in TRADES:
            for a in d.get('out') or []:
                if a in have:
                    need[a] = have.pop(a)
            for a in d.get('in') or []:
                if a.startswith(('player:', 'pick:', 'swap:')):
                    k = have.get(a, [None])[0]
                    if k is not None and decs[k]['type'] == 'draft':      # he made the pick, the trade that brought it went through later
                        needs[k][a] = [i]                                 # (Desmond Bane, 2020): both must stand
                        have[a] = [k, i]
                    else:
                        have[a] = [i]
        else:
            a = f"player:{d['player_br']}" if t == 'draft' else d['asset']
            if t == 'draft':
                for x in [x for x in have if became.get(x) == d['player_br']]:
                    need[x] = have.pop(x)
            if a in have:
                need[a] = have[a]
            have[a] = [i]                  # (let go: had he stayed, a later move to bring him back would not have been needed)
        needs.append(need)
    return needs


def fall(on, moves):
    """The moves out when these are taken out: they and all that hang on them. moves: each with n (what it cannot do without) and,
    for a trade, p ([the moves that brought a piece he sent, its part of what he sent, the piece's seasons])."""
    out, more = set(on), True
    while more:
        more = False
        for i, m in enumerate(moves):
            if i not in out and (any(j in out for j in m['n']) or sum(w for js, w, *_ in m.get('p', ()) if any(j in out for j in js)) >= MAIN - 1e-5):
                out.add(i)
                more = True
    return out


# ---------------------------------------------------------------- one job
class Job:
    """One spell: its moves with their streams, and what a season's points taken out do to his points and titles."""

    def __init__(self, r, book, decs, S, KP, became):
        import gm5, grade as GR, titlecurve as TC
        self.r, self.team = r, r['team']
        segs, team = [tuple(x) for x in book['segs']], r['team']
        start, end = segs[0][0], segs[-1][1]
        y0, y1, now = GR.season_of(start), min(GR.season_of(end), GR.NOW_SEASON), GR.NOW_SEASON
        self.moves = decs = sorted(decs, key=lambda d: d['agreed'])
        # points: each season's weight on a move's stream
        P = collections.Counter()
        T = collections.defaultdict(lambda: np.zeros(len(GRID)))
        self.R = collections.defaultdict(lambda: np.zeros(3))                      # a played season's titles for the lists (given_up, shared): what a point is worth, the least and the most
        g = np.array(GRID, float)
        for y in range(y0, y1 + 1):
            dates = gm5.season_games(team, y)
            mine = [d for d in dates if d >= start]
            if not mine:
                continue
            share = sum(gm5.weight_on(segs, d) for d in mine) / len(mine)          # of the games since he came: his moves count from then
            done = gm5.played_share(team, y)
            if y <= TC.LAST_PLAYED:
                P[y] += share
                T[y] += share * -np.array([gm5.titles_moved(team, y, TC.delta_played(team, y, p)) for p in GRID])
                c = TC.realized(team, y)
                if c and c['E'] > 0:
                    n = gm5.counted_at(c, c['E'])
                    self.R[y] += share * np.array([max(0.0, c['slope']) * n / c['E'], 0.0 if c['won'] else n - 1, n])
            elif r['active']:
                P[y] += gm5.weight_on(segs, GR.TODAY)                              # so far in the margin, the rest in what he leaves
                T[y] += share * done * -np.array([TC.delta_projected(team, y, p, today=True)[0] for p in GRID])
            else:
                P[y] += share * done
        # what he left is on the books as it turned out; the score counts half of it as it looked that day, so each season
        # of it is scaled to what the score counts (gm5.THEN). P1, T1 and R1 are the same with nothing scaled: his score in hindsight, the page's first view
        cp, ct = book.get('counts', (1.0, 1.0))
        P1, T1, R1 = P.copy(), collections.defaultdict(lambda: np.zeros(len(GRID)), {y: v.copy() for y, v in T.items()}), collections.defaultdict(lambda: np.zeros(3), {y: v.copy() for y, v in self.R.items()})
        for by, day, w in book['left']:
            yl = GR.season_of(day)
            lv = gm5.LEAGUE_AVG[max(z for z in gm5.LEAGUE_AVG if z <= TC.LAST_PLAYED)]
            for y in range(yl, yl + 10):
                rest = 1 - gm5.played_share(team, yl, None if day >= GR.TODAY else day) if y == yl else 1.0
                disc = w * GR.w(y, yl)
                if not (r['active'] and y == now):
                    P[y] += disc * rest * cp
                    P1[y] += disc * rest
                L = by.get(str(y), 0.0)
                if y <= TC.LAST_PLAYED:
                    c, tot = TC.realized(team, y), gm5.TEAMVAL.get((team, y), 0.0)
                    if not c or tot <= 0:
                        continue
                    E = np.array([gm5.counted_at(c, c['E'] - TC.delta_played(team, y, p)) for p in GRID])     # the titles that season counts for
                    q = g * rest
                    n = gm5.counted_at(c, c['E'])
                    r_ = disc * rest * np.array([n / tot, 0.0 if c['won'] else n - 1, n])
                    self.R[y] += ct * r_
                    R1[y] += r_
                else:
                    c = TC.projected(team, y, today=True)
                    if not c:
                        continue
                    tot = c['held'] + max(0.0, lv - c['mean_held'])
                    if tot <= 0:
                        continue
                    q = g * rest
                    E = np.array([c['chance'] - TC.delta_projected(team, y, p, today=True)[0] for p in GRID])
                own = L / tot
                left = np.clip((L - q) / np.maximum(tot - q, 1.0), 0.0, max(1.0, own))
                left[np.array(GRID) == 0] = own
                base = own * float(np.interp(0, g, E))
                T[y] += disc * ct * (left * E - base)
                T1[y] += disc * (left * E - base)
        self.P, self.T = P, T
        self.full = (P1, T1, R1)
        self.same = abs(cp - 1) < 1e-9 and abs(ct - 1) < 1e-9
        # the title chance in each season he ran the team, with points taken out: what the page draws
        self.C = {}
        for y in range(y0, y1 + 1):
            if y <= TC.LAST_PLAYED:
                c = TC.realized(team, y)
                if c and P.get(y):
                    self.C[y] = [c['E'] - TC.delta_played(team, y, p) for p in GRID]
            elif r['active'] and not (TC.HELD_BACK and y == TC.NOW_SEASON) and TC.projected(team, y, today=True):
                c = TC.projected(team, y, today=True)
                self.C[y] = [c['chance'] - TC.delta_projected(team, y, p, today=True)[0] for p in GRID]
        self.m = []
        for d, need in zip(decs, links(decs, became)):
            kept = d['type'] in RETAIN + LET_GO
            mine = lambda st: {int(y): v for y, v in (st or {}).items() if P.get(int(y))}
            v, tv = streams(d)
            m = {'k': kept, 'v': mine(v), 'tv': mine(tv), 'n': sorted({j for js in need.values() for j in js})}
            if d['type'] in TRADES and need:
                worth, seasons = pieces(GR, d)
                tot = sum(worth.values())
                m['n'], m['p'] = [], [(js, worth.get(a, 0.0) / tot if tot else 1 / len(worth), *(mine(x) for x in seasons.get(a, ({}, {})))) for a, js in need.items()]
                m['sent'] = list(need)
            self.m.append(m)

    def hindsight(self):
        """The same job with what he left counted whole, as it turned out: the page's In hindsight."""
        j = copy.copy(self)
        for k in ('passed_on', 'deals', 'bad_deals'):
            j.__dict__.pop(k, None)
        j.P, j.T, j.R = self.full
        return j

    def score(self, out):
        """(points, titles) given up when these moves (fall() already applied) are out."""
        by, bt = collections.Counter(), collections.Counter()
        for i, m in enumerate(self.m):
            if i in out:
                if m['k'] and any(j in out for j in m['n']):
                    continue                    # the move that brought him is out: his seasons are gone with it
                by.update(m['v']), bt.update(m['tv'])
            else:
                for js, _, st, tt in m.get('p', ()):
                    if any(j in out for j in js):                # the trade stands without this piece: he no longer gives it up
                        by.subtract(st), bt.subtract(tt)
        return self.given_up(by, bt)

    def given_up(self, by, bt, done=False, shared=False):
        """(points, titles) with these seasons' points out, bt's for the title chances. done: only what has been played. shared (the lists of best and
        worst moves): every point of a played season moves its title at one rate, from an average team's chance to this one's, whether it came or went, never by
        more than the season counts for, and none is lost in a season that was won. Each man taken out by himself off the curve would have cost the 2020 Lakers
        more than half of that title five times over, Alex Caruso as much as Anthony Davis."""
        import gm5, grade as GR
        f = lambda y: 1.0 if not done or y < GR.NOW_SEASON else gm5.played_share(self.team, y) if y == GR.NOW_SEASON else 0.0
        if shared:
            curve = lambda y, v: -min(max(v * self.R[y][0], self.R[y][1]), self.R[y][2])
        else:
            curve = lambda y, v: float(np.interp(v, GRID, self.T[y]))
        return -sum(v * self.P[y] * f(y) for y, v in by.items()), sum((curve(y, v) if y in self.R else float(np.interp(v, GRID, self.T[y]))) * f(y) for y, v in bt.items() if y in self.T)

    @functools.cached_property
    def passed_on(self):
        """{move: ({season: what to add to its stream}, the same for titles)}: a man or a pick it brought that this GM traded on counts, from that day, at what
        he was worth then and not at what he became elsewhere (Immanuel Quickley's Toronto seasons are the OG Anunoby trade's to
        answer for, not his drafting's). Of a drafted man, only the part of him that is not luck (pickluck.py)."""
        import beyondpay as BP, gm5, grade as GR
        out = collections.defaultdict(lambda: (collections.Counter(), collections.Counter()))
        for k, m in enumerate(self.m):
            d = self.moves[k]
            if not m.get('p'):
                continue
            sent = pieces(GR, d)[1]
            for (js, *_), a in zip(m['p'], m['sent']):
                if not sent.get(a) or sent[a] == ({}, {}):       # signed and traded: he left on a new deal, not by this trade
                    continue
                then, went = BP.then(a, d), BP.sent_on(a, d)
                brought = set(js)
                while any(self.moves[j]['type'] in RETAIN and set(self.m[j]['n']) - brought for j in brought):       # kept since: the move that
                    brought |= {i for j in brought if self.moves[j]['type'] in RETAIN for i in self.m[j]['n']}       # brought him too
                if any(self.moves[j]['type'] == 'draft' for j in brought):   # drafted by him in a trade that went through later: the
                    brought = {j for j in brought if self.moves[j]['type'] not in TRADES}                            # draft carries him
                for j in brought:
                    q = 1 - gm5.pick_luck().get(self.moves[j]['decision_id'], {}).get('same', 0.0) if self.moves[j]['type'] == 'draft' else 1.0
                    for was, w, x in zip(then, went, out[j]):
                        for y in set(was) | set(w):
                            if self.P.get(y) and (self.moves[j]['type'] not in RETAIN or y in self.m[j]['v']):      # a kept man counts while that deal runs
                                x[y] += q * (was.get(y, 0.0) - w.get(y, 0.0))
        return out

    def brought(self, i):
        """A move's own stream for the lists, points and titles: its seasons, with a man it brought and sent on at what he was worth that day."""
        return tuple(add([(1, x), (1, y)]) for x, y in zip((self.m[i]['v'], self.m[i]['tv']), self.passed_on.get(i, ({}, {}))))

    @functools.cached_property
    def deals(self):
        """{new deal with a man he had: (the moves that brought him, its own seasons in points, in titles)}: from its first season to the next
        new deal, or until he was gone. A first contract that goes with the pick is not one."""
        own = [i for i, d in enumerate(self.moves) if d['type'] in RETAIN and not same_deal(self, i)]
        heads, last = {}, {}
        for i in own:
            up, seen = list(self.m[i]['n']), set()
            while up:
                k = up.pop()
                if k in own:
                    last[k] = i                                 # the deal this one took over from
                elif self.moves[k]['type'] in RETAIN:
                    up += self.m[k]['n']                        # his first contract: part of the pick
                    continue
                seen |= heads.get(k, {k})
            heads[i] = seen
        return {i: (heads[i], *(add([(1, a), (-1, b)]) for a, b in zip(self.brought(i), self.brought(last[i]) if i in last else ({}, {})))) for i in own}

    @functools.cached_property
    def bad_deals(self):
        """The new deals that have cost the team more than the man gave: each is a move of its own. It was free not to offer them, so they are
        not held against the move that brought him (Denver drafted Gary Harris 19th; what went wrong was the $84 million four years later)."""
        return {i for i, (_, p, t) in self.deals.items() if self.worth(p, t, True) < 0}

    def worth(self, p, t, done):
        x = self.given_up(p, t, done, True)
        return -x[0] - load('gm_titles_meta.json')['lambda'] * x[1]

    def alone(self, *moves, done=False):
        """(points, titles) one move (or two that were one deal) brought by itself: what its players gave until they left for nothing or were traded on, what those
        traded on were worth that day, less what those it sent went on to give. A new deal with a man he had is part of the move that brought him while it was worth
        its pay, and a move of its own where it was not."""
        parts = []
        for i in moves:
            parts.append((1, self.deals[i][1:] if i in self.deals else self.brought(i)))
        for k in self.bad_deals:
            up = self.deals[k][0] & set(moves)
            if up:
                q = min(1 - gm5_luck(self.moves[j]) for j in up)
                parts.append((-q, self.deals[k][1:]))
        p, t = self.given_up(add([(g, x[0]) for g, x in parts]), add([(g, x[1]) for g, x in parts]), done, True)
        return -p, -t

    def kept(self, asset, done=False):
        """The same for keeping a man he took over: every new deal worth its pay, together."""
        x = [v[1:] for i, v in self.deals.items() if self.moves[i]['asset'] == asset and i not in self.bad_deals]
        p, t = self.given_up(add([(1, v[0]) for v in x]), add([(1, v[1]) for v in x]), done, True)
        return -p, -t


def add(parts):
    out = collections.Counter()
    for g, st in parts:
        for y, v in st.items():
            out[y] += g * v
    return dict(out)


def gm5_luck(d):
    """The part of a pick that was luck and is out of his score already (pickluck.py)."""
    import gm5
    return gm5.pick_luck().get(d['decision_id'], {}).get('same', 0.0) if d['type'] == 'draft' else 0.0


WORTH = {}                                 # out/whatif_worth.json: {decision id: {'at': its grade that day, 'w': {asset: worth}}}. A day's worth does not
                                           # change, so each is worked out once; it is again where the trade's own grade that day was redone


@functools.lru_cache(None)
def _streams(did):
    import beyondpay as BP, gm5, grade as GR
    d = DEC[did]
    luck, out = gm5.pick_luck().get(did, {}), []
    for title in (False, True):
        st = collections.Counter(BP.stream(d, title) or {})
        if d['type'] not in LET_GO:
            st.subtract(BP.undecided(d, title))
        if d['type'] == 'draft':                                # his luck in the pick is out of the score already (pickluck.py), so it is not given up again
            for y in st:
                st[y] *= 1 - luck.get('same', 0.0)
            for y, v in luck.get('lottery', ()):
                if int(y) <= int(d['date'][:4]) + 4:      # as long as the slot is counted (beyondpay.slot)
                    st[int(y)] -= v
        out.append(dict(st))
    return tuple(out)


DEC = {}


def streams(d):
    """A move's seasons beyond pay: (points, the points its title chances are read at). beyondpay.py"""
    DEC[d['decision_id']] = d
    return _streams(d['decision_id'])


def pieces(GR, d):
    """({asset he sent: its worth that day, never under zero}, {asset: (what his giving it up counts for, by season; the same for titles)})."""
    import beyondpay as BP
    y0, seasons, sent = GR.season_of(d['agreed']), {}, []
    for e in GR.BYTX.get(d['tx'], []):
        if e['kind'] in ('trade', 'sale') and e['from'] == d['team'] and e['asset'] in d['out']:
            at = GR.pos_of(e['asset'], d['tx'], e['kind'], e['from'], e['to'], e['date'])
            snt = GR.signed_and_traded(e['asset'], at) if at is not None and e['asset'].startswith('player:') else False
            seasons[e['asset']] = ({}, {}) if snt else tuple(BP.lost(e['asset'], at, e['from'], title=t) for t in (False, True))
            sent.append((e['asset'], e['from'], snt))
    if len(sent) == 1:
        return {sent[0][0]: 1.0}, seasons
    got = WORTH.get(d['decision_id'])
    if not got or got['at'] != d['at_time'] or set(got['w']) != set(seasons):
        got = WORTH[d['decision_id']] = {'at': d['at_time'], 'w': {
            a: round(max(0.0, sum(v * GR.w(y, y0) for y, v in GR.expected(a, frm, d['agreed'], snt)[0].items() if y0 <= y < y0 + GR.HORIZON)), 1) for a, frm, snt in sent}}
    return got['w'], seasons


@functools.lru_cache(None)
def by_team():
    by = collections.defaultdict(list)
    for d in load('gm_decisions.json'):
        if not d['type'].startswith('coach'):
            by[d['team']].append(d)
    return by


def jobs(ids=None):
    import gm5
    if not WORTH and os.path.exists(os.path.join(OUT, 'whatif_worth.json')):
        WORTH.update(load('whatif_worth.json'))
    rows, books = load('gm_spells.json'), {(b['person_id'], b['team'], b['start']): b for b in load('gm_left.json')}
    S, KP = load('decision_streams.json'), load('decision_kept_streams.json')
    became = {k: v['became'] for k, v in load('ledger_assets.json').items() if v.get('became')}
    by = by_team()
    for r in rows:
        if not r['ranked'] or (ids and r['person_id'] not in ids):
            continue
        end = r['end'] or '9999'
        mine = [d for d in by[r['team']] if r['start'] <= d['agreed'] <= end
                and any(gm5.TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == r['person_id'] and p['weight'] for p in d['credit']['people'])]
        yield Job(r, books[(r['person_id'], r['team'], r['start'])], mine, S, KP, became)


def same_deal(j, i):
    """A drafted man's first contract: part of drafting him, or of trading for him that summer, not a move of its own on the page."""
    import grade as GR
    m = j.moves[i]
    if m.get('first_deal'):
        return True
    drafted = m['type'] == 're-signing' and next((d for d, _, e in GR.EV.get(m['asset'], []) if e['kind'] == 'drafted'), None)
    return bool(drafted) and 0 <= days(drafted, m['agreed']) < SAME_DEAL


def page_job(j, lam, label):
    """What the page needs for one job. label(decision) -> (a few words, the whole of it), or None where the page does not list it."""
    P = {str(y): round(v, 4) for y, v in j.P.items() if v}
    moves = []
    for i, d in enumerate(j.moves):
        f = lambda st: [[y, round(x, 1)] for y, x in sorted(st.items()) if abs(x) >= 0.05]
        m, v, u = j.m[i], f(j.m[i]['v']), f(j.m[i]['tv'])
        say, full = label(d) or ('', '')
        moves.append({'d': d['agreed'], 't': d['type'], 'l': say, **({'f': full} if full != say else {}), 'n': m['n'], 'v': v, **({'u': u} if u != v else {}), **({'k': 1} if m['k'] else {}), **({'p': [[k, round(w, 6), f(st), *([f(tt)] if f(tt) != f(st) else [])] for k, w, st, tt in m['p']]} if m.get('p') else {}),
                      **({'h': 2} if same_deal(j, i) else {'h': 1} if not say or not (v or u) else {})})    # h: not listed; 2, goes with the move that brought him
    f = lambda T: {str(y): [round(float(x), 5) for x in v] for y, v in sorted(T.items())}
    h = j.hindsight()
    return {'P': P, 'T': f(j.T), **({} if j.same else {'P1': {str(y): round(v, 4) for y, v in h.P.items() if v}, 'T1': f(h.T)}), 'C': f(j.C), 'lam': lam, 'moves': moves, 'top': top(h, lam, moves), 'views': views(j, h, lam, moves)}


SHOWN = 3                                  # moves listed on each side at the top of a GM's page


def top(j, lam, moves):
    """{'best': [[place in moves, points and titles so far, then what the forecast adds to each]], 'worst': [...]}: the moves that did most
    for his team, each by itself (Job.alone). Listed by what has been played: until Dec 24, 2026 the forecast of the years ahead was in it, so
    Trae Young's trade out of Atlanta was its GM's worst move on ten seasons not yet played. Counted with all that hangs on them, the best three were often links of one chain: the pick, the trade that brought the pick and
    the trade that sent the player on (Presti's Serge Ibaka). A man is listed once for what he gave: new deals worth their pay go with the move that
    brought him or, for a man already there, together under the one that did most. A new deal that was not is a move of its own (Job.bad_deals). A man drafted for him in a trade is one deal with it: what he gave is the draft's in the books and what was
    sent for him is the trade's (Kawhi Leonard for George Hill)."""
    rows = ranked(j, lam, [m.get('h') for m in moves])
    row = lambda x: [x[1], round(x[2], 1), round(x[3], 4), round(x[4] - x[2], 1), round(x[5] - x[3], 4)]
    return {'best': [row(x) for x in rows if x[0] > 0][:SHOWN], 'worst': [row(x) for x in rows[::-1] if x[0] < 0][:SHOWN]}


def views(j, h, lam, moves):
    """{view: [best, worst]}, places in moves (None: no move of his helped, or hurt): the one move each way of ranking GMs puts first and last
    (Adam, Dec 30, 2026: "best and worst moves by that grading system").
      turned_out  the first of each side of the list at the top of his page
      at_time     its grade on the day (day_grades.py) by his share of the credit: what the rank adds up
      both        half of each. A trade from before there are projections has only the second half, so that counts whole"""
    import gm5
    hidden = [m.get('h') for m in moves]
    deal = with_trade(j, hidden)
    aged = {x[1]: x[0] for x in ranked(h, lam, hidden)}
    day, blind = collections.Counter(), set()
    for i, d in enumerate(j.moves):
        g, k = gm5.day_grades().get(d['decision_id']), deal.get(i, i)
        if not g or not moves[k]['l']:                    # (a pick's first contract has no grade of its own; a new deal a year later does)
            continue
        if g[0] is None:
            blind.add(k)
        else:
            day[k] += sum(p['weight'] for p in d['credit']['people'] if gm5.TID.get(p['tenure_id'], {}).get('person_id', p['tenure_id']) == j.r['person_id']) * (g[0] + lam * g[1])
    both = {k: (aged.get(k, 0.0) + (aged.get(k, 0.0) if k in blind else day.get(k, 0.0))) / 2 for k in set(aged) | set(day)}

    def ends(x):
        o = sorted(x, key=lambda k: (-x[k], k))
        return [o[0] if o and x[o[0]] > 0 else None, o[-1] if o and x[o[-1]] < 0 else None]
    return {'turned_out': ends(aged), 'at_time': ends(day), 'both': ends(both)}


def with_trade(j, hidden):
    """{a draft pick: the trade that is one deal with it}: a man drafted for him in a trade (Kawhi Leonard for George Hill)."""
    return {k: i for k, d in enumerate(j.moves) if d['type'] == 'draft' for i in j.m[k]['n']
            if j.moves[i]['type'] in TRADES and f"player:{d['player_br']}" in j.moves[i]['in'] and not hidden[i]}


def ranked(j, lam, hidden):
    """[(worth so far, place in moves, points and titles so far, points and titles with the forecast)], best first."""
    got = {f"player:{d['player_br']}" if d['type'] == 'draft' else a for d in j.moves if d['type'] not in RETAIN + LET_GO for a in (d['in'] if d['type'] in TRADES else [d.get('asset')])}
    deal = with_trade(j, hidden)
    rows, kept = [], {}
    for i, d in enumerate(j.moves):
        if i in deal or hidden[i] or d['type'] in RETAIN and i not in j.deals:
            continue
        if i in j.deals and i not in j.bad_deals:
            if d['asset'] not in got:
                kept.setdefault(d['asset'], []).append(i)
            continue
        one = (i, *(k for k, x in deal.items() if x == i))
        rows.append((i, *j.alone(*one, done=True), *j.alone(*one)))
    for a, x in kept.items():
        most = max(x, key=lambda i: j.worth(*j.deals[i][1:], True))
        rows.append((most, *j.kept(a, done=True), *j.kept(a)))
    return sorted(((p + lam * t, i, p, t, pa, ta) for i, p, t, pa, ta in rows), key=lambda x: (-x[0], x[1]))


def _pages(args):
    label, key, lam, ids = args
    out = {}
    for j in jobs(ids):
        out.setdefault(j.r['person_id'], {'grid': GRID, 'jobs': {}})['jobs'][key[(j.r['person_id'], j.r['team'], j.r['start'])]] = page_job(j, lam, lambda d: label.get(d['decision_id']))
    return out, WORTH


def pages(label, key):
    """{person: {'grid': GRID, 'jobs': {'TEAM|start': ...}}} for build_page.py. label: {decision id: (a few words, the whole of it)}; key(spell): the
    page's own name for the job. Each GM is worked out apart from the others, so four at a time give the same numbers."""
    import multiprocessing as mp
    import grade  # noqa: F401  (read once, before the copies are made)
    import gm5  # noqa: F401
    rows, lam = load('gm_spells.json'), load('gm_titles_meta.json')['lambda']
    for f in ('gm_left.json', 'decision_streams.json', 'decision_kept_streams.json', 'ledger_assets.json'):
        load(f)
    by_team()
    names = {(r['person_id'], r['team'], r['start']): key(r) for r in rows}
    who = sorted({r['person_id'] for r in rows if r['ranked']}, key=lambda p: -sum(r['n_decisions'] for r in rows if r['person_id'] == p))
    n, out = min(4, os.cpu_count() or 1), {}
    with mp.get_context('fork').Pool(n) as pool:
        for part, worth in pool.imap(_pages, [(label, names, lam, {p}) for p in who]):
            out.update(part)
            WORTH.update(worth)
    json.dump(WORTH, open(os.path.join(OUT, 'whatif_worth.json'), 'w'), sort_keys=True)
    return dict(sorted(out.items()))


if __name__ == '__main__':
    rows = []
    for j in jobs(set(sys.argv[1:]) or None):
        p, t = j.score(set(range(len(j.moves))))
        rows.append(f"{j.r['person'][:24]:24} {j.team} {j.r['start'][:4]}  {len(j.moves):4} moves  as he is {j.r['gm_value_added'][K]:+8.0f} points {j.r['titles_added']:+.2f} titles; with none of them {j.r['gm_value_added'][K] + p:+8.0f} and {j.r['titles_added'] + t:+.2f}")
    open(os.path.join(OUT, 'whatif_report.txt'), 'w').write('\n'.join(rows) + '\n')
    print('\n'.join(rows[:12]))
