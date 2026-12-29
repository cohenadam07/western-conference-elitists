"""
next_march.py: the odds behind CBB Savant's March page, wins above bubble, how many wins a team needs and which games matter most
(next_refresh.py; the studies and their tests are research/cbb-next/march/RESULTS.md and stakes/RESULTS.md). All of it is counted from
one set of runs, so no two pages can disagree.

simulate() plays the rest of a season SIMS times from what is known on one morning. In each run every team gets a true strength:
the site's forecast that morning (known) plus an error (its own part and one its league shares) that drifts from week to week. Every
game left is played at the margin the Predictions tab gives it, so one game has one win chance on the site, then every league's tournament; a results-only rating and wins above bubble are worked out inside that run,
the committee's habits (wins above bubble, the rating, and wins over good teams) fill the field and seed it, and the bracket is played. The sizes of the errors and the habits come from
finished seasons (seed/next/march.json.gz). They were measured on Dec 29 and hold later: measured again on Feb 1, the team error is
2.1 points for 2.4, its league's 2.2 for 2.0, a game's luck 10.5 for 10.5.

Until Dec 29, 2026 a game was the two ratings and an average home court. The Predictions tab knows more (each building, travel, what a
rating is made of, who has been playing). Over 31,713 games after Dec 29 of nine seasons the two were 8 points of win chance apart in
1,697: the odds gave the side the predictions liked 52%, the predictions 62%, and it won 59%. The season's odds are as good either way
(eight seasons: the field's Brier score the same, league titles .5% better).

It knows no league tournament game that has been played, so next_refresh.py stops calling it once the first one is due (HOLD).
"""
import datetime as dt
import hashlib
import inspect
import io
import tokenize

import numpy as np
import pandas as pd
from scipy.optimize import isotonic_regression
from scipy.sparse import csr_matrix
from scipy.stats import norm

import forecast as F
import next_data as D
import predictions as PR

SIMS, SEED = 100000, 1           # 20,000 would do for the odds; the swing of one game is steady to .3 points at 100,000 and .6 at 20,000
FIELD, AT_LARGE = 76, 44         # 32 automatic bids; the field grew from 68 in 2026-27 (ncaa.org, May 7 2026)
OPENING = (6, 6)                 # opening round games: among the lowest automatic bids, and the lowest at-large teams
LAM, CAP, SD = 1.5, 30, 11.0     # the results-only rating: its penalty, the most a margin counts, a game's spread
BUBBLE = (40, 50)                # a bubble team: the average rating of the teams ranked 40 to 50
GOOD = ((30, 50, 75), (75, 100, 135))      # a good win, as the NCAA sorts them: over a team ranked this high at home, on a neutral floor, away; and the next tier with it
OUT_FOR = (7, 21)                # days a man who sat out his team's last game counts as out: in full, then by half, then not at all
MOVING_UP = {True: 3, False: 4}  # seasons a school up from Division II waits: three from 2025-26, four before
POS = [(1, 16), (8, 9), (5, 12), (4, 13), (6, 11), (3, 14), (7, 10), (2, 15)]
ROUNDS = ["R64", "R32", "S16", "E8", "F4", "final", "title"]
RACE = 6                      # games to come that say most about who finishes first, for each league


# ---------- the results-only rating and wins above bubble ----------
def design(g, ids):
    """The inverse of a ridge on final margins with a free home edge, and each game's places in it."""
    n, ix = len(ids), {t: i for i, t in enumerate(ids)}
    h, a, hs = g.home.map(ix).values, g.away.map(ix).values, 1. - g.neutral.values
    A, last = np.zeros((n + 1, n + 1)), np.full(len(g), n)
    for i, j, v in ((h, h, 1), (a, a, 1), (h, a, -1), (a, h, -1), (h, last, hs), (last, h, hs), (a, last, -hs), (last, a, -hs)):
        np.add.at(A, (i, j), v)
    A[n, n] = hs.sum()
    A[range(n), range(n)] += LAM
    return np.linalg.inv(A), h, a, hs


def rhs(m, h, a, hs, n):
    b = np.zeros(n + 1)
    np.add.at(b, h, m)
    np.add.at(b, a, -m)
    b[n] = (m * hs).sum()
    return b


def rating(g, ids):
    Ai, h, a, hs = design(g, ids)
    x = Ai @ rhs(np.clip(g.m.values.astype(float), -CAP, CAP), h, a, hs, len(ids))
    return pd.Series(x[:-1], index=ids), x[-1]


def resume(g):
    """Every team's record, rating (R) and wins above bubble: each result less a bubble team's chance of it there."""
    ids = sorted(set(g.home) | set(g.away))
    R, edge = rating(g, ids)
    bub = R.sort_values(ascending=False).iloc[BUBBLE[0] - 1:BUBBLE[1]].mean()
    s = np.where(g.neutral == 1, 0, 1)
    x = pd.concat([pd.DataFrame(dict(team=g[t], opp=g[o], m=k * g.m, site=k * s)) for t, o, k in (("home", "away", 1), ("away", "home", -1))], ignore_index=True)
    x["w"] = (x.m > 0) * 1.
    x["wab"] = x.w - norm.cdf((bub - x.opp.map(R) + edge * x.site) / SD)
    f = x.groupby("team").agg(gp=("w", "size"), w=("w", "sum"), wab=("wab", "sum"))
    return f.assign(R=R, rank=f.wab.rank(ascending=False))


# ---------- the season, played out ----------
def seat(n):
    """How many teams enter a league tournament at each depth (1 = the final), with the usual byes for n teams."""
    d = 0
    while 2 ** d < n:
        d += 1
    if n == 2 ** d:
        return {d: n}
    low = 2 * (n - 2 ** (d - 1))
    out = {d: low, d - 1: n - low}
    if n >= 13:                 # the top four wait for the quarterfinals
        r, out = n - 4, {3: 4}
        if r > 8:
            low = 2 * (r - 8)
            out[4], out[5] = 8 - low // 2, low
        else:
            out[4] = 2 * (r - 4)
            out[3] += r - out[4]
    return {k: v for k, v in out.items() if v}


def still_out(days):
    """How much of the forecast's points for men who sat out the last game to keep for a game this many days away."""
    return np.select([np.asarray(days) < OUT_FOR[0], np.asarray(days) < OUT_FOR[1]], [1., .5], 0.)


def ineligible(season):
    """Teams still moving up to Division I."""
    first = {}
    for s in D.SEASONS:
        t = D.teams(s)
        for i in t.id[(t.gp >= 15) | (s == season)]:
            first.setdefault(i, s)
    y = D.year(season)
    return {t for t, s in first.items() if s > "2013-14" and y - D.year(s) < MOVING_UP[y >= 2025]}


def simulate(asof, st, played, sched, cf, plans, P, sims=SIMS, seed=SEED, nat=AT_LARGE, pairs=OPENING, out_teams=(), chunk=1000):
    """st: {team: points better than average that morning}. played, sched: the D1 games so far and to come (c: a league game; mu: the
    margin forecast for the home team, or the two strengths and an average home court decide).
    cf: {team: league}. plans: {league: [entrants by depth, share of games on the better team's floor by depth, teams]}.
    -> (each team's averages, its share of runs by number of wins, by seed, the games to come: how often the home team won, and how often
    each side made the field or finished first in its league and won that game)"""
    ids = sorted(set(st) & set(cf))
    ix, n, rng = {t: i for i, t in enumerate(ids)}, len(ids), np.random.default_rng(seed)
    pl = played[played.home.isin(ix) & played.away.isin(ix)]
    sc = sched[sched.home.isin(ix) & sched.away.isin(ix)].sort_values(["date", "gid"], kind="stable")
    Ai, H, A, hs = design(pd.concat([pl[["home", "away", "neutral"]], sc[["home", "away", "neutral"]]], ignore_index=True), ids)
    Ai, k0 = Ai.astype(np.float32), len(pl)
    h, a, site = H[k0:], A[k0:], hs[k0:].astype(np.float32)
    wk = ((pd.to_datetime(sc.date) - pd.Timestamp(asof)).dt.days.values / 7.).astype(int).clip(0)
    W = int(wk.max() if len(wk) else 0) + 1
    b0 = rhs(np.clip(pl.m.values.astype(float), -CAP, CAP), H[:k0], A[:k0], hs[:k0], n)
    at_h, at_a = (csr_matrix((np.ones(len(i), np.float32), (i, np.arange(len(i)))), shape=(n, len(i))) for i in (H, A))
    hw0 = hw = pl.m.values > 0
    cc = (pl.hc == pl.ac).values & (pl.conf_game == 1).values
    won, lost = np.where(hw, H[:k0], A[:k0]), np.where(hw, A[:k0], H[:k0])
    won0, lost0, cw0, cl0 = (np.bincount(i, minlength=n).astype(float) for i in (won, lost, won[cc], lost[cc]))
    c, s0 = sc.c.values.astype(bool), np.array([st[t] for t in ids], np.float32) * P["slope"]
    edge = sc.mu.values.astype(np.float32) - (s0[h] - s0[a]) if "mu" in sc else site * P["home"]      # what the game itself adds to the two strengths
    confs = sorted({cf[t] for t in ids})
    ci, nc, home = np.array([confs.index(cf[t]) for t in ids]), len(confs), P["home"]
    members, banned = [np.flatnonzero(ci == q) for q in range(nc)], np.array([t in out_teams for t in ids])
    acc = {k: np.zeros(n) for k in ["w", "cw", "cfirst", "cfin", "ctitle", "inn"] + ROUNDS}
    wd, wi, sd, done = np.zeros((n, 40)), np.zeros((n, 40)), np.zeros((n, 17)), 0
    hw, flags = np.zeros(len(sc)), {k: np.zeros((len(sc), 2)) for k in ("inn", "cfirst")}
    while done < sims:
        k = min(chunk, sims - done)
        done += k
        r = np.arange(k)
        draw = lambda sd_, shape: rng.normal(0, sd_, shape).astype(np.float32)  # noqa: E731
        cu = draw(P["conf_sd"], (nc, k))
        th = s0[:, None] + cu[ci] + draw(P["s0"], (n, k))
        mg, now = np.empty((len(sc), k), np.float32), None
        for w in range(W):
            now, j = th, np.flatnonzero(wk == w)
            if len(j):
                mg[j] = th[h[j]] - th[a[j]]
            th = th + draw(np.sqrt(P["q"] * 7), (n, k))
        th = now                                                          # the strength of the last week with games
        mg += edge[:, None] + draw(P["sd"], mg.shape)
        x = (mg > 0).astype(np.float32)

        def tally(i1, i2, y, base):
            z = np.repeat(base[:, None], k, 1).astype(np.float32)
            np.add.at(z, i1, y)
            np.add.at(z, i2, 1 - y)
            return z
        wins, cwin = tally(h, a, x, won0), tally(h[c], a[c], x[c], cw0)
        # the results-only rating and wins above bubble of this run
        cm, B = np.clip(mg, -CAP, CAP), np.repeat(b0[:, None], k, 1).astype(np.float32)
        np.add.at(B, h, cm)
        np.add.at(B, a, -cm)
        B[n] += (cm * site[:, None]).sum(0)
        R = Ai @ B
        he, R = R[n], R[:n]
        top = -np.partition(-R, BUBBLE[1], axis=0)[:BUBBLE[1]]
        bub = -np.sort(-top, axis=0)[BUBBLE[0] - 1:].mean(0)
        wab = wins.copy()
        for i1, i2, sg in ((H, A, 1.), (A, H, -1.)):
            for z in range(0, len(H), 1500):
                q = slice(z, z + 1500)
                np.subtract.at(wab, i1[q], norm.cdf((bub[None] - R[i2[q]] + he[None] * (sg * hs[q])[:, None]) / SD).astype(np.float32))
        # wins over good teams, by the run's own rating: [the best tier, the two best]
        rank, y = np.empty((n, k), np.float32), np.concatenate([np.repeat(hw0[:, None], k, 1), mg > 0])
        np.put_along_axis(rank, np.argsort(-R, axis=0), np.arange(1, n + 1, dtype=np.float32)[:, None], 0)
        good = [np.asarray(at_h @ (y & (rank[A] <= np.where(hs > 0, c1, c2)[:, None])).astype(np.float32) + at_a @ (~y & (rank[H] <= np.where(hs > 0, c3, c2)[:, None])).astype(np.float32)) for c1, c2, c3 in GOOD]
        # each league's table and tournament: the better seed hosts where the league plays that way
        auto, first = np.zeros((n, k), bool), np.zeros((n, k), bool)
        for q, M in enumerate(members):
            if len(M) < 4 or confs[q] not in plans:
                continue
            o = np.argsort(-(cwin[M] + rng.uniform(0, .5, (len(M), k))), axis=0)     # ties are broken at random
            first[M[o[0]], r] = True
            np.add.at(acc["cfin"], M, (np.argsort(o, axis=0) + 1).sum(1))
            plan, floor, _ = plans[confs[q]]
            plan, o = plan or seat(len(M)), M[o]
            if sum(plan.values()) > len(M):
                plan = seat(len(M))
            ent, at, alive = {}, 0, None
            for d in sorted(plan):                                          # the best seeds wait longest
                ent[d], at = (at, at + plan[d]), at + plan[d]
            for d in range(max(plan), 0, -1):
                new = np.repeat(np.arange(*ent.get(d, (0, 0)))[:, None], k, 1)
                alive = np.sort(new if alive is None else np.concatenate([new, alive]), axis=0)
                half = len(alive) // 2
                s1, s2 = alive[:half], alive[::-1][:half]
                t1, t2, hh = o[s1, r], o[s2, r], 1. if floor.get(d, 0) >= .7 else 0.
                w1 = th[t1, r] - th[t2, r] + hh * home + rng.normal(0, P["sd"], t1.shape) > 0
                rr = np.broadcast_to(r, t1.shape)
                np.add.at(wab, (t1, rr), w1 - norm.cdf((bub - R[t2, r] + he * hh) / SD))
                np.add.at(wab, (t2, rr), ~w1 - norm.cdf((bub - R[t1, r] - he * hh) / SD))
                for q_, (c1, c2, c3) in zip(good, GOOD):
                    np.add.at(q_, (t1, rr), w1 & (rank[t2, r] <= (c1 if hh else c2)))
                    np.add.at(q_, (t2, rr), ~w1 & (rank[t1, r] <= (c3 if hh else c2)))
                alive = np.where(w1, s1, s2)
            z = o[alive[0], r]
            np.add.at(acc["ctitle"], z, 1)
            bad = banned[z]
            if bad.any():                                                   # the bid goes to the league's best team that may play
                E = M[~banned[M]]
                z[bad] = E[np.argmax(cwin[E][:, bad], axis=0)]
            auto[z, r] = True
        # Selection Sunday, as the committee has done it
        likes = lambda w: w["wab"] * wab + w["R"] * R + w["q1"] * good[0] + w["q12"] * good[1]      # noqa: B023,E731
        al = likes(P["sel"]) + rng.logistic(0, 1, R.shape)
        al[auto | banned[:, None]] = -1e9
        inn = auto | (np.argsort(np.argsort(-al, axis=0), axis=0) < nat)
        ss = -likes(P["seed"]) + rng.normal(0, P["seed"]["sd"], R.shape)
        ss[~inn] = -1e9
        fo = np.argsort(-ss, axis=0)[:int(auto[:, 0].sum()) + nat]            # the field, best first
        line, adv = bracket(fo, auto, th, r, k, P["sd"], rng, pairs)
        acc["w"] += wins.sum(1)
        acc["cw"] += cwin.sum(1)
        acc["inn"] += inn.sum(1)
        acc["cfirst"] += first.sum(1)
        hw += x.sum(1)
        for nm, y in (("inn", inn), ("cfirst", first)):
            flags[nm] += np.column_stack([(x * y[h]).sum(1), ((1 - x) * y[a]).sum(1)])
        for nm, t in zip(ROUNDS, adv):
            np.add.at(acc[nm], t, 1)
        np.add.at(sd, (fo.ravel(), line.ravel()), 1)
        total = (np.repeat(np.arange(n), k), np.clip(np.rint(wins).astype(int), 0, 39).ravel())
        np.add.at(wd, total, 1)
        np.add.at(wi, total, inn.ravel())
    return (pd.DataFrame({q: v / sims for q, v in acc.items()}, index=ids).assign(now_w=won0, now_l=lost0, gp=np.bincount(np.r_[H, A], minlength=n), lw=cw0, ll=cl0, lg=cw0 + cl0 + np.bincount(np.r_[h[c], a[c]], minlength=n)), wd / sims, sd / sims,
            dict(made=wi / sims, games=sc[["gid", "date", "home", "away", "neutral", "c"]].reset_index(drop=True), home=hw / sims, won={k: v / sims for k, v in flags.items()}))


def bracket(fo, auto, th, r, k, sd, rng, pairs):
    """fo: the field, best first, a column a run. -> (each one's seed, [the 64, then who is left after each round])"""
    au = auto[fo, r]
    left = lambda y: np.cumsum(y[::-1], 0)[::-1]                                   # noqa: E731
    opa, opl = au & (left(au) <= 2 * pairs[0]), ~au & (left(~au) <= 2 * pairs[1])
    play = lambda x, y: np.where(th[x, r] - th[y, r] + rng.normal(0, sd, x.shape) > 0, x, y)   # noqa: E731
    nd = len(fo) - 2 * sum(pairs)
    d = np.argsort(opa | opl, axis=0, kind="stable")[:nd]
    teams, key, a1, a2 = [fo[d, r]], [d], [d], [d]
    for op, m in zip((opa, opl), pairs):
        if m:
            i = np.argsort(~op, axis=0, kind="stable")[:2 * m]
            x, y = i[0::2], i[1::2]
            teams.append(play(fo[x, r], fo[y, r]))
            key.append((x + y) / 2)
            a1.append(x)
            a2.append(y)
    o = np.argsort(np.concatenate(key), axis=0, kind="stable")
    line, sl = (np.arange(64) // 4 + 1)[:, None], np.zeros(fo.shape, int)
    for x in (a1, a2):
        sl[np.take_along_axis(np.concatenate(x), o, 0), np.broadcast_to(r, (64, k))] = line
    G = np.take_along_axis(np.concatenate(teams), o, 0).reshape(16, 4, k)
    G = np.take_along_axis(G, np.argsort(rng.random((16, 4, k)), axis=1), 1)          # regions are drawn at random inside a seed line
    adv = [np.concatenate([G[x - 1, q][None] for q in range(4) for p in POS for x in p])]
    while len(adv[-1]) > 1:
        adv.append(play(adv[-1][0::2], adv[-1][1::2]))
    return sl, adv


def fingerprint():
    """The simulator's code, its comments and layout aside. research/cbb-next/march/quotes.json holds it beside every number the page prints
    about these odds, so a change here without testing again on past seasons stops test_next.py."""
    code = "".join(inspect.getsource(f) for f in (design, rhs, still_out, simulate, bracket, known))
    skip, words = (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT), []
    for t in tokenize.generate_tokens(io.StringIO(code).readline):
        if t.type not in skip and not t.string.startswith('"""'):
            words.append(t.string)
    return hashlib.sha256(" ".join([*words, repr((LAM, CAP, SD, BUBBLE, GOOD, OUT_FOR, POS))]).encode()).hexdigest()[:16]


# ---------- this season, this morning ----------
def coming(sched, season, asof):
    """The D1 games still to play, from the schedule: one row a game, not yet in the site's files, on its Eastern date; two teams of
    one league play a league game. A league's own tournament is left out, as the simulator plays those itself. -> (games, the first day of any league tournament listed, played or not)"""
    cf, have = D.league(season), set(D.games(season).gid)
    x = pd.DataFrame(sched)
    x = x[x.home.isin(set(cf)) & x.away.isin(set(cf)) & ~x.status.isin(["STATUS_POSTPONED", "STATUS_CANCELED"])].drop_duplicates("gid").copy()
    x["date"] = (pd.to_datetime(x.start) - pd.Timedelta(hours=5)).dt.tz_localize(None).dt.normalize()
    same = x.home.map(cf) == x.away.map(cf)
    t = same & x.note.str.contains("tournament|championship", case=False) & (x.date >= f"{D.year(season) + 1}-02-20")
    first = x.date[t].min()
    x["c"], x["neutral"] = same, x.neutral.astype(int)
    return x[~t & ~x.gid.isin(have) & (x.date <= f"{D.year(season) + 1}-03-16")], None if pd.isna(first) else first.date().isoformat()


def known(season, asof, sched):
    """What the Predictions tab says that morning, by its own code: ({team: points better than average on a neutral floor}, the games
    to come with the margin it gives each, mu). A team's points are its rating, scaled as a game's margin is, and what it is made of.
    The tab looks three days ahead, so it takes a man who sat out the last game as out. For a game weeks away that fades (still_out)."""
    gm, lg = F.games(season), F.logs(season)
    m = PR.Model(season, dt.date.fromisoformat(asof), S=F.Season(season, gm=gm[gm.date < asof].reset_index(drop=True), lg=lg[lg.date < asof].reset_index(drop=True)))
    (r, _, lt), w = m.fits[0], m.L["w"]
    st, P = r.net * lt / 100 * (w["m"] + w["m_early"] * np.exp(-r.gp / 8)), m.S.parts
    own = np.concatenate(P.on(asof), axis=1) @ np.array([w[c] for c in F.PART_COLS])
    said = m.predict(sched.assign(gid=sched.gid.astype(str)).to_dict("records"))
    mu = sched.gid.map({g: x["m"] for g, x in said.items()})
    if mu.isna().any():
        raise SystemExit(f"next: no prediction for {int(mu.isna().sum())} games to come")
    sat = {t: m.S.lineups.of(t, asof)[2] for t in set(sched.home) | set(sched.away)}
    mu = mu.astype(float) - (1 - still_out((pd.to_datetime(sched.date) - pd.Timestamp(asof)).dt.days)) * w["sat_out"] * (sched.home.map(sat) - sched.away.map(sat))
    return (st + pd.Series({t: own[i] for t, i in P.teams.items()}).reindex(st.index).fillna(0.)).to_dict(), sched.assign(mu=mu)


def docs(season, asof, sched, sims=SIMS):
    """{march, wins, big-games}: the documents, from one set of runs. sched: coming()'s games."""
    fz, (st, sched) = D.frozen("march"), known(season, asof, sched)
    cf, g = D.league(season), D.games(season)
    g, plans = g[g.postseason == 0], {}
    for c, k in pd.Series(cf).value_counts().sort_index().items():      # last season's tournament, where the league still fits it
        plan, floor, m = fz["plans"].get(c, (None, {}, 0))
        fits = plan and m <= k <= m + 5 and c not in fz["changed"]
        plans[c] = ({int(d): v for d, v in plan.items()} if fits else None, {int(d): v for d, v in floor.items()}, m)
    o, wd, sd, more = simulate(asof, st, g, sched, cf, plans, fz["P"], sims, out_teams=ineligible(season))
    w = resume(g).reindex(o.index)
    lo, hi = ([int(np.searchsorted(np.cumsum(x), q)) for x in wd] for q in (.1, .9))
    one, pc = D.num, lambda v: round(100 * float(v), 1)
    rows = [[t, int(x.now_w), int(x.now_l), one(x.w), lo[i], hi[i], one(x.cfin), pc(x.cfirst), pc(x.ctitle), pc(x.inn), one(sd[i] @ np.arange(17) / sd[i].sum()) if sd[i].sum() > .01 else None,
             *[pc(x[k]) for k in ROUNDS[1:]], one(w.wab[t], 2), None if pd.isna(w["rank"][t]) else int(w["rank"][t]), int(x.lw), int(x.ll), one(x.cw), int(x.lg), one(st[t])] for i, (t, x) in enumerate(o.iterrows())]
    rows.sort(key=lambda q: -o.title[q[0]])
    cols = ["id", "now_w", "now_l", "proj_w", "w_lo", "w_hi", "league_finish", "league_first", "league_title", "in", "seed", "r32", "s16", "e8", "f4", "final", "title", "wab", "wab_rank", "league_now_w", "league_now_l", "league_w", "league_games", "pts"]
    head = dict(season=season, through=g.date.max().date().isoformat())
    return {"march": dict(head, sims=sims, field=FIELD, home_pts=one(fz["P"]["home"], 2), cols=cols, rows=rows), "wins": dict(head, runs=sims, teams=needed(season, o, wd, more["made"], sims)),
            "big-games": big_games(head, asof, o, more, sims, cf)}


# ---------- how many wins, and which games ----------
def needed(season, o, wd, made, sims):
    """For each team: of the runs it ends on a total, the share it makes the field, held to rise with every win. A total is shown when
    1 run in 1,000 ends there. n50, n90: the first total that reaches it as the page prints it (49.6 is 50%), and p50, p90: the chance to get there."""
    x, out = D.frame("cbb", "games", season), {}
    x = x[(x.non_d1 == 1) & (x.postseason == 0)]
    others = pd.concat([x.home[x.home_pts > x.away_pts], x.away[x.away_pts > x.home_pts]]).astype(str).value_counts()
    for i, (t, r) in enumerate(o.iterrows()):
        k = np.flatnonzero(wd[i] > 0)
        m = np.interp(np.arange(40), k, isotonic_regression(made[i][k] / wd[i][k], weights=wd[i][k]).x)
        show = np.flatnonzero(wd[i] >= .001 - 1e-12)
        show = np.arange(show[0], show[-1] + 1)
        line = {c: next((int(q) for q in show if round(100 * float(m[q])) >= round(100 * c)), None) for c in (.5, .9)}
        reach = {c: None if q is None else round(100 * float(wd[i][q:].sum())) for c, q in line.items()}
        out[t] = {"w": int(r.now_w), "l": int(r.now_l), "nd1": int(others.get(t, 0)), "games": int(r.gp), "proj": D.num(r.w), "in": round(100 * float(r.inn), 1), "n50": line[.5], "n90": line[.9],
                  "p50": reach[.5], "p90": reach[.9], "lo": int(show[0]), "pct": [round(100 * float(v), 1) if v < .1 else round(100 * float(v)) for v in m[show[0]:show[-1] + 1]]}
    return out


def big_games(head, asof, o, more, sims, cf):
    """What a win and a loss leave a team with, and how far tonight should move it: 2 x chance to win x chance to lose x the swing."""
    g, L = more["games"], []
    for s, (t, u) in enumerate((("home", "away"), ("away", "home"))):
        p = more["home"] if s == 0 else 1 - more["home"]
        d = pd.DataFrame(dict(gid=g.gid, date=g.date.dt.strftime("%Y-%m-%d"), team=g[t], opp=g[u], site=np.where(g.neutral == 1, 0, 1 - 2 * s), p=p))
        for k, f in (("", "inn"), ("1", "cfirst")):
            now, both = g[t].map(o[f]).values, more["won"][f][:, s]
            with np.errstate(all="ignore"):
                d["now" + k], d["win" + k], d["loss" + k] = now, both / p, (now - both) / (1 - p)
            d["move" + k] = 2 * p * (1 - p) * (d["win" + k] - d["loss" + k])
        L.append(d.assign(c=g.c))
    pc = lambda v: D.num(100 * v)                                               # noqa: E731
    last = (pd.Timestamp(asof) + pd.Timedelta(days=6)).date().isoformat()

    def top(k, i, n):
        """The n games of rows i that move the two teams' odds most."""
        h, a = (x[i] for x in L)
        move = (h["move" + k] + a["move" + k]).dropna()                          # won and lost at least once each
        return [[h.gid[i], h.date[i], h.team[i], a.team[i], int(h.site[i] == 0), pc(h.p[i]), *[pc(x[c + k][i]) for x in (h, a) for c in ("now", "win", "loss")], pc(move[i])] for i in move.sort_values(ascending=False, kind="stable").index[:n]]
    week, home = (L[0].date >= asof) & (L[0].date <= last), L[0].team.map(cf)
    lists = {name: top(k, week, 40) for name, k in (("field", ""), ("league", "1"))}
    races = {c: r for c in sorted(set(home)) for r in [top("1", (home == c) & L[0].c.astype(bool), RACE)] if r}      # a league's own, to the end of the season
    x = pd.concat(L, ignore_index=True)
    x = x[(np.minimum(x.p, 1 - x.p) >= .01 - 1e-12)]                             # both ways in 1 run of 100
    teams = {}
    for t, q in x.groupby("team"):
        best = q.sort_values("move", ascending=False, kind="stable").head(5) if o.inn[t] >= .02 else q[:0]
        if len(best) or (o.cfirst[t] >= .02 and q.c.any()):
            teams[t] = [[r.gid, r.date, r.opp, int(r.site), pc(r.p), pc(r.win), pc(r.loss), pc(r.move)] for r in best.itertuples()]
    return dict(head, window=[asof, last], runs=sims, cols=["gid", "date", "home", "away", "neutral", "home_win", "h_now", "h_win", "h_loss", "a_now", "a_win", "a_loss", "move"], field=lists["field"], league=lists["league"], races=races,
                team_cols=["gid", "date", "opp", "site", "win_chance", "if_win", "if_loss", "move"], teams=teams)
