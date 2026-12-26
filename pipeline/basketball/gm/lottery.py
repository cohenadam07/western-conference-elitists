"""
lottery.py — where an unconveyed pick will land: the chance of each slot given the standings as of a
date, the lottery rules that applied that year, and protections. Built fresh.

Team strength is measured, not assumed:
  ahead    a team's win% k seasons on, regressed on its latest full-season win%: w = mu + rho_k (w0 - mu) + e
  in season  record so far blended with that prior as (m x prior + wins) / (m + games); m fitted
  The rest of the season is simulated (binomial), every team at once, then the year's lottery is drawn.

Lottery rules (sources in RULES): coin flip 1980-84, equal-odds envelopes 1985-89 (all lottery slots
drawn 1985-86, top three 1987-89), weighted 11..1 of 66 in 1990-93, 1,000 combinations 1994-2018 (the
14-team ladder from Hoops Rumors; for 1994-2004's 11-13 lottery teams the top of that ladder, an
approximation), the 2019-26 ladder with four picks drawn, and the 2027 3-2-1 format (all 16 drawn).
A pick is priced on the rules known that day (rules_year).
Approximations, all flagged: playoff and play-in teams are the top 16 records league-wide (conferences
ignored); 1980-84's coin flip is between the two worst records; ties are broken at random.

    python3 lottery.py eval     # how well the slot distribution predicted each team's own first-round slot
"""
import collections, json, math, os, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
sys.path.insert(0, os.path.join(HERE, '..'))
from tenures import franchise  # noqa: E402

LADDER_1994 = [250, 199, 156, 119, 88, 63, 43, 28, 17, 11, 8, 7, 6, 5]
LADDER_2019 = [140, 140, 140, 125, 105, 90, 75, 60, 45, 30, 20, 15, 10, 5]
RULES = {
    'source_history': 'https://en.wikipedia.org/w/index.php?title=NBA_draft_lottery&oldid=1386715810',
    'source_1994_ladder': 'https://www.hoopsrumors.com/2012/04/draft-lottery.html',
    'source_2027': 'https://pr.nba.com/nba-board-of-governors-approves-new-draft-lottery-system-to-address-tanking/',
    'note_2027': 'NBA release, May 28, 2026: three balls for teams outside the playoffs and play-in, the three worst records "draft relegated" to two, '
                 'No. 9 and 10 play-in seeds two, losers of 7 vs 8 one; all 16 drawn; relegated teams no lower than No. 12; no team\'s pick first in two '
                 'consecutive drafts or in the top five in three. In effect 2027-2029 (NBA explainer); 2030 on is for a Board of Governors vote, so those years use these rules, flagged.',
}
VERSION = 'lottery-1.0'


def results():
    R = json.load(open(os.path.join(OUT, 'results.json')))
    out = {}
    for s, teams in R.items():
        y = int(s[:4]) + 1
        out[y] = {}
        for ab, games in teams.items():
            f = franchise(ab) if ab != 'CHA' else 'CHO'
            if f:
                out[y][f] = games
    return out


def record(games, as_of=None):
    g = [r[1] for r in games if as_of is None or r[0] < as_of]
    return sum(1 for w in g if w == 'W'), len(g)


def measure(R):
    """rho_k and the noise k seasons ahead; the in-season weight m."""
    years = sorted(R)
    fits = {}
    for k in range(1, 8):
        x, yv = [], []
        for y in years:
            if y + k not in R:
                continue
            for f, g in R[y].items():
                if f in R[y + k]:
                    w0, n0 = record(g); w1, n1 = record(R[y + k][f])
                    if n0 >= 40 and n1 >= 40:
                        x.append(w0 / n0); yv.append(w1 / n1)
        x, yv = np.array(x), np.array(yv)
        rho = np.cov(x, yv)[0, 1] / np.var(x)
        res = yv - (0.5 + rho * (x - 0.5))
        fits[k] = (float(rho), float(res.std()), len(x))
    # in-season: which m makes (m*prior + W)/(m + n) best predict the rest of the season?
    best = None
    for m in (5, 10, 15, 20, 30, 45, 60):
        err = []
        for y in years:
            if y - 1 not in R:
                continue
            for f, g in R[y].items():
                if f not in R[y - 1] or len(g) < 70:
                    continue
                w0, n0 = record(R[y - 1][f]); prior = 0.5 + fits[1][0] * (w0 / n0 - 0.5)
                for cut in (10, 20, 41, 60):
                    W, n = sum(1 for r in g[:cut] if r[1] == 'W'), cut
                    rest = [r[1] for r in g[cut:]]
                    est = (m * prior + W) / (m + n)
                    err.append((est - sum(1 for w in rest if w == 'W') / len(rest)) ** 2)
        e = float(np.mean(err))
        if best is None or e < best[1]:
            best = (m, e)
    return fits, best[0]


RULES_SET = ((2027, '2026-05-28'), (2019, '2017-09-28'))      # the draft a format starts with, and the day the governors voted it in


def rules_year(Y, as_of=None):
    """The draft year whose rules draft Y had as far as anyone knew on the day: a 2027 pick traded in 2023 was priced on the 2019 format."""
    for first, voted in RULES_SET:
        if as_of and Y >= first and as_of < voted:
            Y = first - 1
    return Y


def lottery_teams(Y):
    """How many teams do not draw: 16 made the playoffs; from 2027 the two that lose a 7 v 8 play-in game are drawn too, so 14 (B477: 14
    teams were drawn for 2027 on, where the NBA draws 16, until Dec 23, 2026)."""
    return 14 if Y >= 2027 else 16


def draw(finish, Y, rng, ceiling=None):
    """finish: (draws, teams), each team's place from the worst record (0) in each simulated season. Returns the slot (1 on) of its own first
    in each. Y: the year whose rules hold (rules_year). ceiling: (draws, teams), the highest pick each may have (from 2027: not first twice
    running, not in the top five three times running; drawn higher, it drops to that pick and those behind it move up)."""
    n, T = finish.shape
    N = max(0, T - lottery_teams(Y)) if T > 16 else 0
    rows = np.arange(n)[:, None]
    by_record = np.argsort(finish, axis=1)
    if not N:
        return finish + 1
    if Y <= 1984:
        w, drawn = np.array([1.0, 1.0] + [0.0] * (N - 2)), 2                 # a coin flip between the two worst
    elif Y <= 1989:
        w, drawn = np.ones(N), N if Y <= 1986 else 3
    elif Y <= 1993:
        w, drawn = np.arange(N, 0, -1, dtype=float), 3
    elif Y <= 2018:
        w, drawn = np.array(LADDER_1994[:N], dtype=float), 3
    elif Y <= 2026:
        w, drawn = np.array((LADDER_2019 + [5] * N)[:N], dtype=float), 4
    else:
        w, drawn = np.array(([2, 2, 2] + [3] * 7 + [2] * 4 + [1] * 2 + [1] * N)[:N], dtype=float), N
    # Balls drawn one after another without going back are the same as sorting exponential times with those rates.
    with np.errstate(divide='ignore'):
        time = rng.exponential(size=(n, N)) / w
    left, seq = np.ones((n, N), bool), np.zeros((n, N), int)
    for k in range(N):
        t = np.where(left, time if k < drawn else np.arange(N), np.inf)
        if Y >= 2027:                                                        # the three worst can fall no lower than 12th
            need = left[:, :3].sum(axis=1)
            must = (need > 0) & (k >= 12 - need)
            t[must, 3:] = np.inf
            t[must, :3] = np.where(left[must, :3], np.arange(3), np.inf)
        seq[:, k] = t.argmin(axis=1)
        left[rows[:, 0], seq[:, k]] = False
    order = by_record.copy()
    order[:, :N] = by_record[rows, seq]
    if ceiling is not None and Y >= 2027:
        top = ceiling[rows, order]
        rank = np.tile(np.arange(T, dtype=float), (n, 1))
        for k in range(int(ceiling.max())):                                  # each pick to the first team drawn that may have it
            i = np.where((top <= k + 1) & (rank >= 0), rank, np.inf).argmin(axis=1)
            rank = np.where(np.arange(T)[None, :] == i[:, None], -T + k, rank)
        order = order[rows, np.argsort(rank, axis=1)]
    slot = np.empty((n, T), int)
    slot[rows, order] = np.arange(1, T + 1)
    return slot


def ceilings(a, b):
    """The highest pick each team's own first may be, from its slot in the last draft (a) and the one before (b), arrays of any one shape
    (99: not known). 2025 and 2026 count toward 2027 (Washington cannot be first, Utah no higher than sixth: Bleacher Report and ESPN,
    May 2026)."""
    return np.where((a <= 5) & (b <= 5), 6, np.where(a == 1, 2, 1))


SCHEDULED = {1999: 50, 2012: 66, 2021: 72}     # lockout and pandemic schedules, announced before each season began
SEASON_END = {1999: '1999-05-06', 2012: '2012-04-27', 2020: '2020-08-15', 2021: '2021-05-17'}   # regular seasons that ran past April


def draws(R, fits, m, Y, as_of, n=2000, seed=0, teams=None, ceiling=None, carry=None, ahead=None):
    """(teams, slot of each one's own first, place of each by record alone) in n simulated drafts of year Y, as of a date: two arrays, (draws,
    teams), slots from 1. The second round goes by record. ceiling(teams): draw's; carry: paths(). Draft years after 2029 use the 2027-29
    rules (the NBA has not set later ones): the result says so (rules_flag). ahead: {team: (win%, sd)} expected of that season on the day from more
    than the last record (snapshots.outlook: the roster too); without it, the last record alone."""
    rng = np.random.default_rng(seed)
    season = R.get(Y)
    teams = teams or sorted(season) if season else sorted(R[max(R)])
    started = [y for y in R if any(d < as_of for f in R[y] for d, *_ in R[y][f][:1])] if as_of else []
    base_y = max(started) if started else Y - 1
    k = max(1, Y - base_y)
    rho, sd, _ = fits[min(k, 7)]
    prior = {}
    for f in teams:
        last = None
        for y in sorted(R, reverse=True):
            if y < Y and f in R[y] and record(R[y][f])[1] >= 40 and R[y][f][-1][0] < as_of:
                w0, n0 = record(R[y][f]); last = (w0 / n0, Y - y); break
        if last:
            r_k, s_k, _ = fits[min(last[1], 7)]
            prior[f] = (0.5 + r_k * (last[0] - 0.5), s_k)
        else:
            prior[f] = (0.5, fits[7][1])
        if ahead and f in ahead:
            prior[f] = ahead[f]
    # The season's length as scheduled, not as many games as the data happens to hold: a season still being played
    # (the current one, or any season seen from a date inside it) would otherwise be simulated as a 15- or 50-game
    # season, and the grade of a 2019 trade would move with how far into 2026 the data ran. Once the regular season's
    # real end has passed, nothing is left to play.
    over = as_of is not None and as_of >= SEASON_END.get(Y, f'{Y}-05-01')
    games = SCHEDULED.get(Y, 82)
    W0, N0 = {}, {}
    for f in teams:
        W0[f], N0[f] = record(season[f], as_of) if season and f in season else (0, 0)
    left_ = {f: 0 if over else max(0, games - N0[f]) for f in teams}
    won, played, togo = (np.array([d[f] for f in teams], dtype=float) for d in (W0, N0, left_))
    mu, sd_ = (np.array([prior[f][i] for f in teams], dtype=float) for i in (0, 1))
    mu, sd_ = (m * mu + won) / (m + played), sd_ * np.sqrt(m / (m + played))
    z = rng.standard_normal((n, len(teams)))
    if carry is not None:                                                    # this path's deviation last year, carried into this one
        Z, c = carry
        for i, f in enumerate(teams):
            if f in Z:
                z[:, i] = c * Z[f] + math.sqrt(1 - c * c) * z[:, i]
            Z[f] = z[:, i]
    p = np.clip(mu + sd_ * z, 0.05, 0.95)
    final = won + rng.binomial(togo.astype(int), p) + rng.random(z.shape) * 1e-3
    finish = final.argsort(axis=1).argsort(axis=1)
    return teams, draw(finish, rules_year(Y, as_of), rng, ceiling and ceiling(teams)), finish + 1


def simulate(R, fits, m, Y, as_of, n=2000, seed=0, teams=None, ahead=None):
    """{team: the chance of each slot for its own first-round pick} in draft Y, as of a date."""
    teams, slot, _ = draws(R, fits, m, Y, as_of, n, seed, teams, ahead=ahead)
    return {f: np.bincount(slot[:, i], minlength=61) / n for i, f in enumerate(teams)}


def paths(R, fits, m, years, as_of, n=2000, seed=0, before=None, ahead=None):
    """The same simulation carried over several drafts: {year: draws()}, row i of every year being one path. A team that is bad
    one year is likelier to be bad the next, so a pick kept under its protection this year is a better pick next year; the
    slot chances of each year on its own are simulate()'s (the yearly deviations share the one-season correlation rho_1).
    before(year): {team: slot} of a draft already drawn; with it, the rules from 2027 on who may pick first or in the top five hold."""
    rng = np.random.default_rng(seed)
    years = sorted(years)
    r = fits[1][0]
    Z, out = {}, {}

    def was(y, teams):
        if y in out:
            t, slot, _ = out[y]
            return np.stack([slot[:, t.index(f)] if f in t else np.full(n, 99) for f in teams], axis=1)
        b = before(y)
        return np.tile([b.get(f, 99) for f in teams], (n, 1))
    for i, Y in enumerate(years):
        gap = Y - years[i - 1] if i else 1
        out[Y] = draws(R, fits, m, Y, as_of, n=n, seed=int(rng.integers(1 << 31)), carry=(Z, r ** gap), ahead=ahead and ahead(Y),
                       ceiling=(lambda t, Y=Y: ceilings(was(Y - 1, t), was(Y - 2, t))) if before else None)
    return out


def evaluate():
    R = results()
    fits, m = measure(R)
    W = {int(k): v for k, v in json.load(open(os.path.join(OUT, 'wiki_drafts.json'))).items()}
    rep = [f'{VERSION}. Team strength k seasons ahead (rho, sd of win%, n):'] + [f'   k={k}: rho {r:.2f}, sd {s:.3f}, n {n}' for k, (r, s, n) in fits.items()]
    rep.append(f'In-season prior weight m = {m} games')
    rep.append('\nOwn first-round pick: mean absolute error of the expected slot (actual slot from Wikipedia\'s draft tables), drafts 1990-2026:')
    for label, when in (('a season ahead (Oct 1, a year before)', lambda Y: f'{Y - 2}-10-01'), ('season start (Oct 1)', lambda Y: f'{Y - 1}-10-01'),
                        ('midseason (Feb 1)', lambda Y: f'{Y}-02-01'), ('after the regular season (Apr 30)', lambda Y: f'{Y}-04-30')):
        errs, base, ll = [], [], []
        for Y in range(1990, 2027):
            if Y not in W or Y not in R:
                continue
            own = {}
            for ov, v in W[Y]['picks'].items():
                if v['round'] == 1:
                    o = v['from'] or v['team']
                    if o:
                        own.setdefault(o, int(ov))
            dist = simulate(R, fits, m, Y, when(Y), n=400, seed=Y)
            known = max(y for y in R if R[y] and max(g[-1][0] for g in R[y].values()) < when(Y))     # the latest season complete at the time
            last_rank = {f: i + 1 for i, f in enumerate(sorted(dist, key=lambda f: record(R[known][f])[0] / max(1, record(R[known][f])[1]) if f in R.get(known, {}) else 0.5))}
            for f, s in own.items():
                if f in dist:
                    p = dist[f]
                    exp = float((p * np.arange(len(p))).sum())
                    errs.append(abs(exp - s)); ll.append(math.log(max(p[s], 1e-3)))
                    base.append(abs(last_rank.get(f, 15) - s))
        rep.append(f'   {label:40} MAE {np.mean(errs):5.2f} slots   (latest complete season\'s order as the guess: {np.mean(base):5.2f})   mean log-likelihood {np.mean(ll):6.2f}   n={len(errs)}')
    open(os.path.join(OUT, 'lottery_eval.txt'), 'w').write('\n'.join(rep) + '\n')
    print('\n'.join(rep))
    json.dump({'fits': fits, 'm': m, 'version': VERSION, 'rules': RULES}, open(os.path.join(OUT, 'models', 'lottery.json'), 'w'))


def convey(dist, protected_top=None):
    """P(the pick conveys) for a top-N protection."""
    if not protected_top:
        return 1.0
    return float(dist[protected_top + 1:].sum())


if __name__ == '__main__':
    evaluate()
