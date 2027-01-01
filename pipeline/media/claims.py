"""
claims.py: turns one take into a yes-or-no claim, the chance it had on the day, and how it came out.

Every take is filed as a claim before its result is looked up. The kinds, and the standing readings of loose talk:

  beats    "in" on a player: he gives more than GM Savant's forecast that day over the next three full seasons (a draft pick: his first five, a
           pick stashed overseas: ten). "Out" is the same line from the other side (side: below). x: 1 is the forecast, .5 half of it ("he's done")
  top      a season among the N most valuable in the league within `n` seasons. "Star" is the top 30 (one a team), "superstar" the top 10
  more     every man in `a` gives more than every man in `b` over the same seasons
  ppg      points a game: at least `pts` in season `y`, or the scoring title (`lead`)
  gone     he never plays another NBA season
  best     the best of a draft class over `n` seasons; or one man over the whole class (`who` from outside it)
  duo      the two named are the two most valuable over the next `n` seasons
  champ3   one of the three most valuable men on a title team within 12 seasons of the draft
  title    the team wins the title in any of the listed seasons (side: no)
  final    the teams reach the Finals
  wins     at least (or under) `w` wins; the chance comes from the sportsbooks' preseason total
  seed     a top-`n` place in its conference, from every team's preseason total
  series   a playoff series (or an exact score), from the two teams' regular seasons and the games already played
  trade    GM Savant's grade of that deal for that team comes out above (or below) zero
  fact     something no model of ours prices (a signing, a sale, a TV deal): it counts as right or wrong and carries no heat

Chances use only what was known that day (price.py, teams.py). `line` is the chance on later days, until the claim settles at 1 or 0.
"""
import datetime, functools, glob, gzip, json, math, os
import numpy as np
import base
import price as P
import teams as T

TODAY = os.environ.get('MEDIA_TODAY') or datetime.date.today().isoformat()
EAST = set('ATL BOS BKN CHA CHI CLE DET IND MIA MIL NYK ORL PHI TOR WAS'.split())
RUNS = 4000


# ---- who he is
@functools.lru_cache(None)
def slots():
    return {(pid if isinstance(pid, int) else name): (y, ov) for y, d in base.drafts().items() for _, ov, _, pid, name in d['picks']}


@functools.lru_cache(None)
def man(name, near):
    """(id, draft) for a name; men not in the league yet are found in the draft lists."""
    s = slots()
    ids = {i for i, n in P.NAME.items() if base.norm(n) == base.norm(name) and any(abs(k - near) <= 8 for k in P.BY[i])}
    if len(ids) == 1:
        i = ids.pop()
        return i, s.get(i)
    k = [d for n, d in s.items() if isinstance(n, str) and base.norm(n) == base.norm(name)]
    if len(ids) == 0 and len(k) == 1:
        return 'none:' + name, k[0]
    raise SystemExit(f'{name} ({near}): {len(ids)} players and {len(k)} unsigned picks of that name')


def first_season(pid, draft, day):
    T0 = P.origin(day) + 1
    return max(T0, draft[0] + 1) if draft and not any(y <= P.origin(day) for y in P.BY.get(pid, {})) else T0


def paths(pid, draft, day, first, n):
    """(given, rest): what he really gave in the window's seasons finished by `day`, and the look-alikes' next seasons for the others."""
    T0 = P.origin(day)
    done = [P.actual(pid, y) for y in range(first, min(T0, first + n - 1) + 1)]
    left = n - len(done)
    if not left:
        return done, np.zeros((1, 0)), None
    lead = max(0, first - (T0 + 1)) if any(y <= T0 for y in P.BY.get(pid, {})) else 0
    past = any(y <= T0 for y in P.BY.get(pid, {}))
    if not past and draft and T0 >= draft[0] + 1:             # drafted, not seen yet (stashed overseas): a pick's path, later years first
        skip = T0 - draft[0]
        f, who = P.futures(pid, day, min(P.K, left + skip), draft)
        return done, f[:, skip:skip + left], who
    f, who = P.futures(pid, day, lead + left, draft)
    return done, f[:, lead:lead + left], who


def draw(rest, rng):
    return rest[rng.integers(0, len(rest), RUNS)]


def checkpoints(day, last):
    """The day itself, then July 1 and January 15 of every year until the last season is over (or today)."""
    out, stop = [day], min(TODAY, f'{last}-07-01' if last != 2020 else '2020-10-15')
    for y in range(int(day[:4]), last + 1):
        for d in (f'{y}-01-15', f'{y}-07-01' if y != 2020 else '2020-10-15'):
            if day < d < stop:
                out.append(d)
    return out


def over_day(y):
    return P.END[y] if y <= P.LAST else None


# ---- player claims: prob(day) -> (chance, decided?)
def _window(c, day, n):
    pid, draft = man(c['who'], int(day[:4]))
    return pid, draft, first_season(pid, draft, day), n


def beats(c, day):
    n = c.get('n', 3)
    pid, draft, first, n = _window(c, day, n)
    f = P.forecast(pid, day, draft)
    at = first - f['first']
    line = c.get('x', 1) * sum(v or 0 for v in f['v'][at:at + n])

    def prob(d):
        done, rest, who = paths(pid, draft, d, first, n)
        p = float((sum(done) + rest.sum(1) > line).mean())
        return (p if c.get('side') != 'below' else 1 - p), who
    got = [P.actual(pid, y) for y in range(first, first + n)]
    info = {'who': [pid], 'seasons': [first, first + n - 1], 'line': round(line, 1), 'forecast': [round(v or 0, 1) for v in f['v'][at:at + n]],
            'got': [None if g is None else round(g, 1) for g in got]}
    return prob, first + n - 1, info


def top(c, day):
    pid, draft, first, n = _window(c, day, c.get('n', 3))
    bar = P.bar(c['rank'], P.origin(day))

    def prob(d):
        done, rest, who = paths(pid, draft, d, first, n)
        hit = any((P.rank_in(pid, first + i)[0] or 999) <= c['rank'] for i in range(len(done)))
        p = 1.0 if hit else float((rest.max(1) >= bar).mean()) if rest.shape[1] else 0.0
        return (p if c.get('side') != 'no' else 1 - p), who
    ranks = [P.rank_in(pid, y)[0] if y <= P.LAST else None for y in range(first, first + n)]
    return prob, first + n - 1, {'who': [pid], 'seasons': [first, first + n - 1], 'bar': round(bar, 1), 'rank': c['rank'], 'ranks': ranks,
                                 'got': [None if P.actual(pid, y) is None else round(P.actual(pid, y), 1) for y in range(first, first + n)]}


def more(c, day):
    n = c.get('n', 3)
    men = [(x,) + man(x, int(day[:4])) for x in c['a'] + c['b']]
    first = max(first_season(pid, dr, day) for _, pid, dr in men)
    k = len(c['a'])

    def prob(d):
        rng, tot, who = np.random.default_rng(7), [], None
        for i, (_, pid, dr) in enumerate(men):
            done, rest, w = paths(pid, dr, d, first, n)
            tot.append(sum(done) + draw(rest, rng).sum(1))
            who = w if i == 0 else who
        t = np.array(tot)
        return float((t[:k].min(0) > t[k:].max(0)).mean()), who
    got = {x: [None if P.actual(pid, y) is None else round(P.actual(pid, y), 1) for y in range(first, first + n)] for x, pid, _ in men}
    return prob, first + n - 1, {'who': [m[1] for m in men], 'seasons': [first, first + n - 1], 'totals': {x: round(sum(v or 0 for v in g), 1) for x, g in got.items()}}


@functools.lru_cache(None)
def points():
    """{id: {season: points a game}} from NBA Savant's season lines."""
    out = {}
    for f in ('savant-data.json', 'savant-current.json'):
        for s, x in json.load(open(os.path.join(base.REPO, 'public', f)))['data'].items():
            for p in x['players']:
                v = (p.get('line') or {}).get('ppg')
                if v is not None:
                    out.setdefault(p['id'], {})[int(s[:4]) + 1] = (v, bool(p.get('qualified')))
    return out


@functools.lru_cache(None)
def _scorers(t, k):
    """Every season that ended by t - k: (points a game, age, change k seasons later, None when he was out of the league; id, season, forecast)."""
    out = []
    for pid, bp in P.BY.items():
        for y in bp:
            a = points().get(pid, {}).get(y)
            if a and y + k <= t and a[1] and P.three(pid, y) is not None:
                b = points().get(pid, {}).get(y + k)
                out.append((a[0], int(bp[y]['age'] or 26), None if b is None else b[0] - a[0], pid, y, P.three(pid, y)))
    return out


def scoring(pid, draft, d, k, n=250):
    """Points a game he may average `k` seasons on: the change the 250 men most like him (points, age, GM Savant's forecast) really had. A rookie takes the picks near his."""
    t = P.origin(d)
    past = [z for z in P.BY.get(pid, {}) if z <= t and points().get(pid, {}).get(z)]
    if not past:
        y = t + k
        f, who = P.futures(pid, d, k, draft)
        return np.array([(points().get(w[0], {}).get(w[1] + y - draft[0]) or (0,))[0] for w in who]), [(w[0], w[1], 0, w[3]) for w in who]
    z = max(past)
    me, age, val, rows = points()[pid][z][0], int(P.BY[pid][z]['age'] or 26), P.three(pid, z), _scorers(t, k + t - z)
    near = sorted((r for r in rows if r[3] != pid), key=lambda r: abs(r[0] - me) + abs(r[1] - age) + abs(r[5] - val) / 20)[:n]
    return np.array([0 if r[2] is None else me + r[2] for r in near]), [(r[3], r[4], r[1]) for r in near]


def ppg(c, day):
    """At least `pts` a game in season `y`; lead: the scoring title, against the mark that led each of the last ten seasons."""
    pid, draft = man(c['who'], int(day[:4]))
    pts, y, T0 = points(), c['y'], P.origin(day)
    lead = lambda k: max(v[k][0] for v in pts.values() if k in v and v[k][1])
    bars = [lead(k) for k in range(T0 - 9, T0 + 1)] if c.get('lead') else [c['pts']]

    def prob(d):
        if P.origin(d) >= y:
            return float(pts.get(pid, {}).get(y, (0, 0))[0] >= (lead(y) if c.get('lead') else c['pts'])), None
        v, who = scoring(pid, draft, d, y - P.origin(d))
        return float(np.mean([(v >= b).mean() for b in bars])), who
    return prob, y, {'who': [pid], 'seasons': [y, y], 'bar': round(float(np.median(bars)), 1), 'got': [pts.get(pid, {}).get(y, (None,))[0] if y <= P.LAST else None]}


def gone(c, day):
    pid, draft = man(c['who'], int(day[:4]))
    first = P.origin(day) + 1

    def prob(d):
        if any(P.BY[pid].get(y) for y in range(first, P.origin(d) + 1)) or (P.in_season(d) or 0) >= first and P.BY[pid].get(P.in_season(d)):
            return 0.0, None
        f, who = P.futures(pid, d, 3, draft)
        m = P.BY
        return float(np.mean([not any(m[w[0]].get(w[1] + k) for k in (1, 2, 3)) for w in who])), who
    return prob, first, {'who': [pid], 'seasons': [first, first], 'got': [round(P.actual(pid, first) or 0, 1)]}


@functools.lru_cache(None)
def class_sums(y, n):
    """{id or name: value over his first n seasons} for a draft class."""
    return {(pid if isinstance(pid, int) else name): sum(P.BY.get(pid, {}).get(y + k, {}).get('valuer', 0.0) for k in range(1, n + 1))
            for _, _, _, pid, name in base.drafts()[y]['picks']}


def best(c, day):
    """`who` is the best of his own class, or (class: y) better than all of a class he is not in."""
    n, pid, draft = c.get('n', 5), *man(c['who'], int(day[:4]))
    T0, y = P.origin(day), c.get('class') or draft[0]
    own = draft and draft[0] == y

    def prob(d):
        if P.origin(d) >= y + n:
            s = class_sums(y, n)
            me = sum(P.actual(pid, y + k) or 0 for k in range(1, n + 1))
            return float(me >= max(v for k, v in s.items() if k != pid)), None
        past = [z for z in base.drafts() if T0 - n - 25 <= z <= T0 - n]
        if own:
            hit = [(p, z) for z in past for _, ov, _, p, nm in base.drafts()[z]['picks'] if abs(ov - draft[1]) <= 1]
            return float(np.mean([p in class_sums(z, n) and class_sums(z, n)[p] >= max(class_sums(z, n).values()) for p, z in hit])), None
        done, rest, who = paths(pid, draft, d, y + 1, n)
        rng = np.random.default_rng(7)
        top1 = np.array([max(class_sums(z, n).values()) for z in past])
        return float((sum(done) + draw(rest, rng).sum(1) > top1[rng.integers(0, len(top1), RUNS)]).mean()), who
    s = class_sums(y, n)
    order = sorted(((round(v, 1), P.NAME.get(k, k)) for k, v in s.items()), reverse=True)
    return prob, y + n, {'who': [pid], 'seasons': [y + 1, y + n], 'class_top': order[:4], 'got_sum': round(sum(P.actual(pid, y + k) or 0 for k in range(1, n + 1)), 1)}


def worst_class(c, day):
    """A class is the weakest since another year, over five seasons. Before it has played, each of those classes is as likely as the next."""
    ys, n = range(c['since'] + 1, c['y'] + 1), 5
    tot = {y: round(sum(v for v in class_sums(y, n).values())) for y in ys if y + n <= P.LAST}
    last = c['y'] + n

    def prob(d):
        return (1 / len(ys) if P.origin(d) < last else float(min(tot, key=tot.get) == c['y'])), None
    return prob, last, {'seasons': [c['y'] + 1, last], 'classes': tot, 'two': True}


def duo(c, day):
    n, first = c.get('n', 5), P.origin(day) + 1
    men = [man(x, int(day[:4]))[0] for x in c['who']]

    def prob(d):
        T0 = P.origin(d)
        pool = sorted((p for p, bp in P.BY.items() if T0 in bp), key=lambda p: -P.BY[p][T0]['valuer'])[:150]
        pool += [m for m in men if m not in pool]
        f = {p: P.forecast(p, d) for p in pool}
        pool = sorted((p for p in pool if f[p]), key=lambda p: -(sum(v or 0 for v in f[p]['v'][:max(1, first + n - 1 - T0)]) + sum(P.actual(p, y) or 0 for y in range(first, T0 + 1))))[:60]
        rng, t = np.random.default_rng(7), []
        for p in pool:
            done, rest, _ = paths(p, None, d, first, n)
            t.append(sum(done) + draw(rest, rng).sum(1))
        t = np.array(t)
        idx = [pool.index(m) for m in men]
        o = np.sort(np.delete(t, idx, 0), 0)[-1]
        return float((t[idx].min(0) > o).mean()), None
    tot = {}
    for p, bp in P.BY.items():
        tot[p] = sum(bp.get(y, {}).get('valuer', 0) for y in range(first, first + n))
    order = [(round(v, 1), P.NAME[p]) for p, v in sorted(tot.items(), key=lambda kv: -kv[1])[:5]]
    return prob, first + n - 1, {'who': men, 'seasons': [first, first + n - 1], 'order': order}


@functools.lru_cache(None)
def top3(y):
    """The three most valuable men on the champion of season y."""
    t = T.champion(y)
    t = None if t is None else T.team_codes.canon(t)
    s = sorted(((r['valuer'], r['id']) for r in P.ROWS if r['y'] == y and T.team_codes.canon(r['team'] or '') == t), key=lambda v: -v[0])
    return tuple(i for _, i in s[:3])


def champ3(c, day, n=12):
    pid, (yd, slot) = man(c['who'], int(day[:4]))
    T0 = P.origin(day)
    near = [(p, z) for z, d in base.drafts().items() if z + n <= T0 for _, ov, _, p, nm in d['picks'] if abs(ov - slot) <= (2 if slot <= 10 else 4)]
    p0 = float(np.mean([any(p in top3(y) for y in range(z + 1, z + n + 1)) for p, z in near]))
    won = [y for y in range(yd + 1, yd + n + 1) if y <= P.LAST and pid in top3(y)]

    def prob(d):
        t = P.origin(d)
        return (1.0 if any(y <= t for y in won) else p0 if t <= T0 else 0.0 if t >= yd + n else None), None
    return prob, yd + n, {'who': [pid], 'seasons': [yd + 1, yd + n], 'won': won, 'like': len(near), 'two': True}


# ---- team claims
def _final_rate():
    """Finals trips against title chances on the same day, seasons before: P(Finals | title chance), fitted once on 1999 to the season before."""
    @functools.lru_cache(None)
    def fit(y):
        from sklearn.linear_model import LogisticRegression
        X, Y = [], []
        for s in range(2000, y):
            fin = {t for a, b, w, l, h in T.played(s)[-1:] for t in (a, b)} if T.played(s) else set()
            last = max(T.games(s), key=lambda g: g[0])
            fin = {T.team_codes.canon(last[1]), T.team_codes.canon(last[2])}
            for d in (f'{s - 1}-10-20', f'{s}-02-10'):
                for (t, yy) in T.seasons():
                    if yy == s:
                        v = T.title(t, s, d)
                        if v is not None:
                            X.append([math.log(max(v, 1e-4))]); Y.append(t in fin)
        m = LogisticRegression(C=100).fit(X, Y)
        return m
    return fit


_final = _final_rate()


def finals_chance(team, y, day):
    v = T.title(team, y, day)
    return float(_final(min(y, P.LAST)).predict_proba([[math.log(max(v, 1e-4))]])[0, 1])


def finalists(y):
    last = max(T.games(y), key=lambda g: g[0])
    return {T.team_codes.canon(last[1]), T.team_codes.canon(last[2])}


def season_days(y):
    return [f'{y - 1}-10-25', f'{y}-02-05', f'{y}-04-20']


def title(c, day):
    """Any title in the listed seasons (side no: none of them)."""
    ys, team = c['y'], c['team']

    def prob(d):
        t = P.origin(d) if d < TODAY else P.LAST
        out = 1.0
        for y in ys:
            if y <= P.LAST and d >= f'{y}-06-30' or (y == 2020 and d >= '2020-10-12'):
                v = float(T.champion(y) == team)
            else:
                v = T.title(team, y, d) or 0.0
            out *= 1 - v
        return (1 - out if c.get('side') != 'no' else out), None
    won = [y for y in ys if y <= P.LAST and T.champion(y) == team]
    return prob, ys[-1], {'team': team, 'seasons': [ys[0], ys[-1]], 'won': won, 'champions': {y: T.champion(y) for y in ys if y <= P.LAST}}


def final(c, day):
    """All of `teams` reach the Finals (a pair from two conferences multiplies); `any`: the Finals pair comes from this list."""
    y = c['y']

    def prob(d):
        if y <= P.LAST and d >= f'{y}-06-30':
            f = finalists(y)
            return float(f <= set(c['any']) if c.get('any') else set(c['teams']) <= f), None
        if c.get('any'):
            e = sum(finals_chance(t, y, d) for t in c['any'] if t in EAST)
            w = sum(finals_chance(t, y, d) for t in c['any'] if t not in EAST)
            return min(e, 1) * min(w, 1), None
        v = [finals_chance(t, y, d) for t in c['teams']]
        return float(np.prod(v)) * (T.title(c['champ'], y, d) / finals_chance(c['champ'], y, d) if c.get('champ') else 1), None
    return prob, y, {'seasons': [y, y], 'finalists': sorted(finalists(y)) if y <= P.LAST else None, 'champion': T.champion(y) if y <= P.LAST else None, 'two': True}


def wins(c, day):
    """`w`: at least that many wins. side under: fewer. `book`: the number was the sportsbook's own line that day, so the chance is even."""
    y, legs = c['y'], c.get('legs') or [[c['team'], c['w'], c.get('side', 'over')]]
    p0 = 1.0
    for t, w, side in legs:
        p = .5 if c.get('book') else T.over(t, y, w)
        p0 *= 1 if p is None else p if side == 'over' else 1 - p
    p0 = c.get('odds', p0)                                     # his own post gave the sportsbook's price for the pair
    rec = {t: (T.seasons()[(t, y)]['w'], T.seasons()[(t, y)]['l']) for t, _, _ in legs if (t, y) in T.seasons()} if y <= P.LAST else {}
    ok = [(rec[t][0] >= w) == (side == 'over') for t, w, side in legs] if rec else None

    def prob(d):
        return (float(all(ok)) if ok and d >= P.END[y] else p0), None
    return prob, y, {'team': legs[0][0], 'legs': legs, 'seasons': [y, y], 'record': rec, 'hit': ok, 'line': {t: T.line(t, y) for t, _, _ in legs}, 'two': True}


def seed(c, day):
    """Top n of the conference (side no: not). Every team's total plus a miss like past ones, RUNS times."""
    y, n, team = c['y'], c['n'], c['team']
    conf = [t for (t, yy) in T.seasons() if yy == y and (t in EAST) == (team in EAST)]
    rng, m = np.random.default_rng(7), T.miss(y)
    sim = {t: T.line(t, y) + m[rng.integers(0, len(m), RUNS)] + rng.random(RUNS) * .01 for t in conf}
    p0 = float(np.mean(sum(sim[t] > sim[team] for t in conf if t != team) < n))
    order = sorted(conf, key=lambda t: -T.seasons()[(t, y)]['w'] / (T.seasons()[(t, y)]['w'] + T.seasons()[(t, y)]['l']))
    place = order.index(team) + 1                             # level teams share the better place; a tie across the line stops the build
    pct = lambda t: T.seasons()[(t, y)]['w'] / (T.seasons()[(t, y)]['w'] + T.seasons()[(t, y)]['l'])
    place, ties = 1 + sum(pct(t) > pct(team) for t in conf), sum(pct(t) == pct(team) for t in conf)
    if place <= n < place + ties - 1:
        raise SystemExit(f'{team} {y}: tied across place {n}')
    flip = c.get('side') == 'no'

    def prob(d):
        p = float(place <= n) if d >= P.END[y] else p0
        return (1 - p if flip else p), None
    return prob, y, {'team': team, 'seasons': [y, y], 'place': place, 'ties': ties, 'record': {team: (T.seasons()[(team, y)]['w'], T.seasons()[(team, y)]['l'])}, 'line': {team: T.line(team, y)}, 'two': True}


def _score(y, a, b):
    """[(date, a won)] of their series."""
    return sorted((d, p > q) for d, t, o, h, p, q, k in T.games(y) if k not in ('RS', 'PI') and T.team_codes.canon(t) == a and T.team_codes.canon(o) == b)


def series(c, day):
    """a beats b. exact: [won, lost]. Chance after every game; `legs` is a parlay of several series before they start."""
    y = c['y']
    legs = c.get('legs') or [[c['a'], c['b']]]

    def one(a, b, d, exact):
        g = _score(y, a, b)
        home = [h for dd, t, o, h, p, q, k in sorted(T.games(y)) if k not in ('RS', 'PI') and T.team_codes.canon(t) == a and T.team_codes.canon(o) == b]
        full = 'HHAAHAH' if home[0] else 'AAHHAHA'
        if y == 2020:
            edge = 0                                             # neutral floor in Orlando
        k = [w for dd, w in g if dd < d]
        won, lost = sum(k), len(k) - sum(k)
        m = T.margins(y)
        gap = m[a] - m[b]
        phi = lambda z: 0.5 * (1 + math.erf(z / math.sqrt(2)))
        st, res = {(won, lost): 1.0}, {}
        if 4 in (won, lost):
            res = {(won, lost): 1.0}
        else:
            for h in full[len(k):]:
                e = 0 if y == 2020 else (T.EDGE if h == 'H' else -T.EDGE)
                p, nx = phi((gap + e) / T.SD), {}
                for (x, z), q in st.items():
                    for s, r in (((x + 1, z), p), ((x, z + 1), 1 - p)):
                        (res if 4 in s else nx)[s] = (res if 4 in s else nx).get(s, 0) + q * r
                st = nx
        return sum(v for s, v in res.items() if (list(s) == exact if exact else s[0] == 4))

    def prob(d):
        return float(np.prod([one(a, b, d, c.get('exact')) for a, b in legs])), None
    days = sorted({dd for a, b in legs for dd, _ in _score(y, a, b) if dd >= day})
    nxt = [(datetime.date.fromisoformat(d) + datetime.timedelta(1)).isoformat() for d in days]
    res = {f'{a}-{b}': [sum(w for _, w in _score(y, a, b)), sum(not w for _, w in _score(y, a, b))] for a, b in legs}
    return prob, y, {'seasons': [y, y], 'team': legs[0][0], 'result': res, 'days': nxt}


@functools.lru_cache(None)
def deals():
    """GM Savant's published decisions: {(season, id, team): row}."""
    out = {}
    for f in glob.glob(os.path.join(base.REPO, 'public', 'gms', 'data', 'gm_decisions', '*.json.gz')):
        d = json.load(gzip.open(f))
        for r in d['rows']:
            x = dict(zip(d['columns'], r))
            out[(x['decision_id'])] = {**x, 'season': d['season']}
    return out


def trade(c, day):
    """The deal comes out above zero for the team (side bad: below). The chance: how often past deals graded about the same that day ended that way."""
    x = deals()[c['id']]
    at, now = x['at_time'], x['turned_out']
    before = [(v['at_time'], v['turned_out']) for v in deals().values() if v['type'] in ('trade', 'sign-and-trade') and v['at_time'] is not None and v['turned_out'] is not None
              and v['agreed'] and int(v['agreed'][:4]) <= max(int(day[:4]) - 5, 2001)]
    a, b = np.array(before).T
    near = np.argsort(np.abs(a - at), kind='stable')[:200]
    p = float((b[near] > 0).mean())
    bad = c.get('side') == 'bad'
    done = int(x['agreed'][:4]) + 7 <= int(TODAY[:4])             # seven years on, the picks and players in it have mostly played out

    def prob(d):
        v = p if d <= max(day, x['agreed']) or not done else float(now > 0)
        return (1 - v if bad else v), None
    return prob, int(x['agreed'][:4]) + 7, {'deal': x['label'], 'team': x['team'], 'agreed': x['agreed'], 'at_time': round(at, 1), 'turned_out': round(now, 1), 'like': len(near), 'two': True, 'done': done,
                                            'seasons': [int(x['agreed'][:4]) + 1, int(x['agreed'][:4]) + 7]}


def streak(c, day):
    """Nobody wins `w` in a row in one regular season for ten years."""
    first = P.in_season(day) or P.origin(day) + 1
    runs = {}
    for y in range(first + 1, min(P.LAST, first + 10) + 1):
        g = {}
        for d, t, o, h, p, q, k in T.games(y):
            if k == 'RS' and p is not None:
                g.setdefault(t, []).append((d, p > q))
        long = 0
        for t, v in g.items():
            n = 0
            for _, w in sorted(v):
                n = n + 1 if w else 0
                if n > long:
                    long, who = n, t
        runs[y] = (long, who)
    hit = [y for y, (n, t) in runs.items() if n >= c['w']]
    return None, first + 10, {'runs': runs, 'result': not hit}


KINDS = {'beats': beats, 'top': top, 'more': more, 'ppg': ppg, 'gone': gone, 'best': best, 'worst_class': worst_class, 'duo': duo, 'champ3': champ3,
         'title': title, 'final': final, 'wins': wins, 'seed': seed, 'series': series, 'trade': trade}


def grade(take):
    """{chance, heat, result (right, wrong, open), settled, line: [[day, chance]], info}. A `fact` has result and proof, no chance."""
    c, day = take['claim'], take['day']
    k = c['kind']
    if k == 'fact':
        return {'chance': None, 'heat': None, 'result': {True: 'right', False: 'wrong', None: 'open'}[c['came_true']], 'settled': c.get('settled'), 'line': [], 'info': {}}
    if k == 'streak':
        _, last, info = streak(c, day)
        return {'chance': None, 'heat': None, 'result': 'right' if info['result'] else 'wrong', 'settled': over_day(last), 'line': [], 'info': info}
    prob, last, info = KINDS[k](c, day)
    if k == 'series':
        days = [day] + info.pop('days')
    elif k == 'title':
        days = [day] + [d for y in range(c['y'][0], c['y'][-1] + 1) for d in season_days(y) + [f'{y}-07-01' if y != 2020 else '2020-10-15'] if day < d <= TODAY]
    elif info.pop('two', False):
        end = over_day(last) if k in ('wins', 'seed') else (f'{last}-07-01' if last <= P.LAST else None)
        if k == 'champ3' and info['won']:
            end = f"{info['won'][0]}-07-01"
        days = [day] + ([end] if end and (k != 'trade' or info['done']) else [])
    else:
        days = checkpoints(day, last) + ([f'{last}-07-01' if last != 2020 else '2020-10-15'] if last <= P.LAST else [TODAY])
    line, who = [], None
    for d in dict.fromkeys(days):
        v, w = prob(d)
        if v is None:
            continue
        who = who or w
        line.append([d, round(v, 4)])
        if d != day and v in (0.0, 1.0):
            break
    p0, pn = line[0][1], line[-1][1]
    shut = len(line) > 1 and pn in (0.0, 1.0)
    if k in ('beats', 'more', 'top', 'best', 'duo', 'ppg', 'gone') and not shut and last <= P.LAST:
        raise SystemExit(f"{take['id']}: the seasons are over and the claim is not settled")
    if who:
        info['like'] = [[P.NAME.get(w[0], w[3] if len(w) > 3 else w[0]), w[1]] for w in who[:40]]
        info['n_like'] = len(who)
    return {'chance': round(p0, 3), 'heat': round(100 * (1 - p0)), 'result': ('right' if pn == 1 else 'wrong') if shut else 'open', 'settled': line[-1][0] if shut else None,
            'now': None if shut else round(pn, 3), 'line': [[d, round(v, 3)] for d, v in line], 'info': info}
