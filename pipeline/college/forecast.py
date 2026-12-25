"""
forecast.py: the predictive team rating behind CBB Savant's game predictions.

ratings.py says how well a team HAS played. This says how well it WILL play its next game: the same
fit (ratings.fit), started from who is on the team instead of from last season's rating alone.

    preseason   a team's expected net rating = a + b x sum(projected minutes x Savant value rate) + newcomers
                (their minutes and stars) + c x its last rating. Every weight for season T, the value weights
                included, is fitted on seasons before T. A season after a missing one has no forecast.
    in season   ratings.fit with that forecast as the prior and the settings in P: home court 2.2%, a prior
                worth 8 games that fades to nothing at game 80, no blowout trim. Chosen on 2021-22 and
                2022-23 (`tune`), tested on 2023-24 to 2025-26 (`test`).
    a game      ratings.predict; win probability = Phi(margin / SIGMA), SIGMA from the same two seasons.

The published team ratings (ratings.py) are not touched: opponent adjustment, and so every adjusted stat
and Savant value itself, reads them. This file only reads committed public files, so it runs anywhere.

Who is on the team: the players in the season file, everyone who has played so far. In November of a past
season that is hindsight. `test --seen` is the strict version: on each day a roster is only the men
who had already played, and a team's opener starts from its last rating alone (11.54). Today's ratings: 11.92.

    python3 forecast.py tune            the settings, on 2021-22 and 2022-23 only
    python3 forecast.py test [--seen]   three seasons, day by day, against today's ratings
    python3 forecast.py second          the same forecast through a separate solver
    python3 forecast.py today S         the current predictive ratings of season S, printed
"""
import datetime as dt
import gzip
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # many() runs a process a season; their threads fought (minutes, not seconds)
import numpy as np  # noqa: E402
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import college_value as V  # noqa: E402
import config as C  # noqa: E402
import ratings as RT  # noqa: E402
import team_fit as TF  # noqa: E402

PUBLIC = V.PUBLIC
P = dict(home=.022, prior_games=8.0, fade=80.0, blowout=1e9)
SIGMA = 11.26
DEV = ("2021-22", "2022-23")
TEST = ("2023-24", "2024-25", "2025-26")
RETURNER_MIN = 100          # minutes last season before his numbers count as known
LINE = ["R", "N", "S3", "S4", "S5", "last"]


def rd(*p):
    with gzip.open(os.path.join(PUBLIC, *p[:-1], p[-1] + ".json.gz")) as f:
        return json.loads(f.read())


def before(s):
    y = int(s[:4])
    return f"{y - 1}-{str(y)[2:]}"


# ---------- games ----------
def games(season):
    """D1 against D1, one row a game, in ratings.game_table's shape, from the committed files."""
    g = rd("cbb", "games", season)
    g = pd.DataFrame(g["rows"], columns=g["cols"])
    c = rd("cbcs", "data", "games", season)
    c = pd.DataFrame(c["rows"], columns=c["cols"])
    g = g[g.non_d1 == 0]
    poss = g.gid.astype(str).map(c.assign(gid=c.gid.astype(str)).groupby("gid").poss.mean())
    out = pd.DataFrame(dict(gid=g.gid.astype(str), date=g.date.astype(str), home=g.home.astype(str), away=g.away.astype(str),
                            neutral=g.neutral.astype(bool), hp=g.home_pts, ap=g.away_pts, spread=g.home_spread, poss=poss, minutes=40 + 5 * g.ot))
    return out[out.poss > 30].sort_values(["date", "gid"]).reset_index(drop=True)


# ---------- the preseason forecast ----------
def _settle():
    out = {}

    def walk(o):
        if isinstance(o, dict):
            if "key" in o and o.get("k") is not None:
                out[o["key"]] = {"k": o["k"]}
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(rd("cbb", "registry"))
    return out


class Forecast:
    """Loads every season once. of(T) is the fitted line for T and what it needs to score any roster."""

    def __init__(self, upto):
        self.S = [s for s in C.SEASONS if s <= upto]
        st = _settle()
        self.pl, self.net = {}, {}
        for s in self.S:
            d = V.read_doc(s)
            ps, n = d["players"], len(d["players"])
            X = V.features(d, st)
            f = pd.DataFrame({k: np.nan_to_num(X[k]) for k in V.FEATS})
            f["id"], f["team"] = [str(p[0]) for p in ps], [str(p[2]) for p in ps]
            f["min"], f["stars"] = V.nums([p[10] for p in ps], n), np.nan_to_num(V.nums([p[16] for p in ps], n))
            f["share"] = np.nan_to_num(V.nums(d["values"]["min_share"]["r"], n)) / 100
            self.pl[s] = f.drop_duplicates("id").set_index("id")
            self.net[s] = {str(t["id"]): float(t["net"]) for t in rd("cbb", "teams", s)["teams"]}
        self.tr = {s: self._team_rows(s) for s in self.S}

    def _team_rows(self, s):
        f = self.pl[s]
        g = f[V.FEATS].mul(f.share, axis=0).groupby(f.team).sum()
        g["net"] = g.index.map(self.net[s])
        return g.dropna()

    def weights(self, T):
        """Savant value's box weights from seasons before T only."""
        A = pd.concat([self.tr[s] for s in self.S if s < T])
        return TF.solve(A[V.FEATS].values, A.net.values, .01)[1]

    def roster(self, T, b):
        """T's players with last season's line. Nothing they did in T is kept but the minutes the fit learns from."""
        a = before(T)
        prev, cur = self.pl[a], self.pl[T]
        rate = pd.Series(prev[V.FEATS].values @ b, index=prev.index)
        known = prev["min"] >= RETURNER_MIN
        rate -= np.average(rate[known], weights=prev["min"][known])
        c = pd.DataFrame(dict(team=cur.team, share=cur.share, stars=cur.stars))
        c["ret"] = c.index.isin(prev.index[known])
        c["stay"] = c.ret & (c.index.map(prev.team).values == c.team.values)
        c["mv"] = c.ret & ~c.stay
        c["ps"] = np.where(c.ret, pd.Series(c.index.map(prev.share), index=c.index).fillna(0), 0.0)
        c["rate"] = np.where(c.ret, pd.Series(c.index.map(rate), index=c.index).fillna(0), 0.0)
        c["st"] = np.where(c.ret, 0, c.stars)
        nets = pd.Series(self.net[a])
        jump = (c.team.map(nets).fillna(-10) - pd.Series(c.index.map(prev.team), index=c.index).map(nets).fillna(-10)) / 10
        c["jump"] = np.where(c.mv, jump, 0.0)
        return c

    @staticmethod
    def _mx(c):
        st, mv, ps = c.stay.values * 1., c.mv.values * 1., c.ps.values
        return np.c_[st, mv, ~c.ret.values * 1., ps * st, ps * mv, ps ** 2, c.st.values >= 3, c.st.values >= 4, c.st.values >= 5, mv * c.jump.values * ps].astype(float)

    def _team_x(self, c, w, last):
        p = pd.Series(np.clip(self._mx(c) @ w, .005, .95), index=c.index)
        p = p * 5 / p.groupby(c.team).transform("sum")
        new = ~c.ret
        g = pd.DataFrame(dict(team=c.team, R=p * c.rate, N=p * new, S3=p * (c.st >= 3), S4=p * (c.st >= 4), S5=p * (c.st >= 5))).groupby("team").sum()
        g["last"] = g.index.map(last)
        return g

    def of(self, T):
        """(the roster table, a function: roster table -> {team: expected net})."""
        if T not in self.S or before(T) not in self.S:
            raise ValueError(f"no forecast for {T}: it needs {T} and {before(T)} on the site")
        b = self.weights(T)
        past = [s for s in self.S if s < T and before(s) in self.S]
        R = {s: self.roster(s, b) for s in past + [T]}
        A = pd.concat([R[s] for s in past])
        w = np.linalg.lstsq(self._mx(A), A.share.values, rcond=None)[0]
        rows = []
        for s in past:
            g = self._team_x(R[s], w, self.net[before(s)])
            g["net"] = g.index.map(self.net[s])
            rows.append(g.dropna())
        g = pd.concat(rows)
        X = np.c_[np.ones(len(g)), g[LINE].values]
        beta = np.linalg.lstsq(X, g.net.values, rcond=None)[0]
        last = self.net[before(T)]

        def score(c):
            x = self._team_x(c, w, last).dropna()
            return dict(zip(x.index, np.c_[np.ones(len(x)), x[LINE].values] @ beta))
        return R[T], score


def last_prior(season, ret=None):
    """Last season's final fit, pulled to average: ratings.prior_for, from the committed files.
    ret: {team: share of last season's minutes that is back}; .45 for a team not in it, as there."""
    r, lg, lt = RT.fit(games(before(season)), f"{season[:4]}-07-01", None)
    out = {}
    for t, v in r.iterrows():
        k = RT.RET_BASE + RT.RET_SLOPE * (ret or {}).get(t, .45)
        out[t] = (lg + (v.adjo - lg) * k, lg + (v.adjd - lg) * k, lt + (v.tempo - lt) * .7)
    return out, lg, lt


def to_prior(exp, base, lg, lt):
    """Expected nets as a ratings.fit prior: the gap to last season's prior goes half to each end."""
    out = dict(base)
    for t, x in exp.items():
        o, d, tp = base.get(t, (lg, lg, lt))
        h = (x - (o - d)) / 2
        out[t] = (o + h, d - h, tp)
    return out


# ---------- day by day ----------
def replay(gm, prior_on, start=None, solver=None, **kw):
    """Predict each day from earlier games only. prior_on(day) -> the prior known that morning."""
    kw = {**P, **kw}
    fit = solver or RT.fit
    out = []
    for d, today in gm.groupby("date"):
        if start and d < start:
            continue
        past, prior = gm[gm.date < d], prior_on(d)
        if len(past):
            r, lg, lt = fit(past, d, prior, **kw)
        else:
            r = pd.DataFrame.from_dict(prior, orient="index", columns=["adjo", "adjd", "tempo"])
            lg, lt = r.adjo.mean(), r.tempo.mean()
        for x in today.itertuples():
            m = RT.predict(r, lg, lt, x.home, x.away, x.neutral, hca=kw["home"])
            out.append((x.gid, d, 0.0 if m is None else m, x.hp - x.ap, x.spread, x.neutral))
    return pd.DataFrame(out, columns=["gid", "date", "pred", "actual", "spread", "neutral"])


def ridge(gm, asof, prior, home=.022, prior_games=8.0, fade=80.0, **_):
    """The second solver, for `second`: one margin rating a team by weighted least squares, no offense or defense."""
    lg = 100 * (gm.hp.sum() + gm.ap.sum()) / (2 * gm.poss.sum())
    teams = sorted(set(gm.home) | set(gm.away) | set(prior))
    ix = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    h, a = gm.home.map(ix).values, gm.away.map(ix).values
    w = RT.recency((pd.Timestamp(asof) - pd.to_datetime(gm.date)).dt.days.values.astype(float))
    y = 100 * (gm.hp - gm.ap).values / gm.poss.values - np.where(gm.neutral, 0, 2 * home * lg)
    A, b = np.zeros((n, n)), np.zeros(n)
    np.add.at(A, (h, h), w); np.add.at(A, (a, a), w); np.add.at(A, (h, a), -w); np.add.at(A, (a, h), -w)
    np.add.at(b, h, w * y); np.add.at(b, a, -w * y)
    gp = np.bincount(np.r_[h, a], minlength=n)
    k = prior_games * np.maximum(0, (fade - gp) / fade)
    m = np.array([prior[t][0] - prior[t][1] if t in prior else 0.0 for t in teams])
    r = np.linalg.solve(A + np.diag(k + 1e-6), b + k * m)
    lt = float((40 * gm.poss / gm.minutes).mean())
    tp = pd.Series(np.r_[40 * gm.poss / gm.minutes, 40 * gm.poss / gm.minutes]).groupby(np.r_[h, a]).mean().reindex(range(n)).fillna(lt).values
    return pd.DataFrame(dict(adjo=lg + r / 2, adjd=lg - r / 2, tempo=(tp + lt) / 2), index=teams), lg, lt


def rmse(p):
    return float(np.sqrt(((p.pred - p.actual) ** 2).mean()))


def line(p):
    e = p.pred - p.actual
    return f"{len(p):6,} games  RMSE {rmse(p):.3f}  MAE {e.abs().mean():.3f}  home bias {e[~p.neutral].mean():+.2f}"


def first_seen(season):
    """(team, player) -> the first date he played, from the Data Room's player_games Parquet (CBB_PG_DIR)."""
    d = pd.read_parquet(os.path.join(os.environ["CBB_PG_DIR"], f"pg-{season}.parquet"), columns=["team_id", "player_id", "date", "min"])
    d = d[d["min"] > 0]
    return d.assign(date=d.date.astype(str)).groupby([d.team_id.astype(str), d.player_id.astype(str)]).date.min()


def run(job):
    season, how, kw = job
    gm = games(season)
    F = Forecast(season)
    if how == "now":            # what the site's own ratings would have said: ratings.py's settings and prior
        a, b = F.pl[before(season)], F.pl[season]
        back = a["min"].where(pd.Series(a.index.map(b.team), index=a.index) == a.team, 0)
        base, _, _ = last_prior(season, (back.groupby(a.team).sum() / a["min"].groupby(a.team).sum()).to_dict())
        kw = dict(home=RT.HOME, prior_games=RT.PRIOR_GAMES, fade=RT.FADE_GAMES, blowout=RT.BLOWOUT)
        return season, how, replay(gm, lambda d: base, **kw)
    base, lg, lt = last_prior(season)
    table, score = F.of(season)
    full = to_prior(score(table), base, lg, lt)
    if how == "seen":
        fs = first_seen(season)
        when = pd.Series([fs.get((t, i), "9999") for i, t in table.team.items()], index=table.index)

        def prior_on(d):
            c = table[when < d]
            return to_prior(score(c), base, lg, lt) if len(c) else base
        return season, how, replay(gm, prior_on, **kw)
    return season, how, replay(gm, lambda d: full, solver=ridge if how == "second" else None, **kw)


def many(jobs):
    with ProcessPoolExecutor() as ex:
        return list(ex.map(run, jobs))


def tune():
    grid = [dict(home=h, prior_games=g, fade=f) for h in (.018, .022, .026) for g in (4., 8., 12.) for f in (25., 80.)]
    r = many([(s, "full", k) for k in grid for s in DEV])
    n = len(DEV)
    sc = sorted((rmse(pd.concat([x[2] for x in r[i * n:i * n + n]])), str(k)) for i, k in enumerate(grid))
    for e, k in sc[:6]:
        print(f"{e:.3f}  {k}")
    p = pd.concat([x[2] for x in many([(s, "full", {}) for s in DEV])])
    print("with P:", line(p), " SIGMA", round(rmse(p), 2))


def report(hows):
    r = {(s, h): p for s, h, p in many([(s, h, {}) for h in hows for s in TEST])}
    out = {}
    for h in hows:
        a = out[h] = pd.concat([r[s, h] for s in TEST])
        nov = a[a.date.str[5:7] == "11"]
        print(f"{h:7s} {line(a)}   November {rmse(nov):.3f}   later {rmse(a[a.date.str[5:7] != '11']):.3f}")
        for s in TEST:
            print(f"   {s} {line(r[s, h])}")
    return out


def calibration(p):
    pr = np.array([0.5 * (1 + math.erf(m / SIGMA / math.sqrt(2))) for m in p.pred])
    fav, won = np.maximum(pr, 1 - pr), np.where(pr >= .5, p.actual > 0, p.actual < 0)
    for lo, hi in ((.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01)):
        k = (fav >= lo) & (fav < hi)
        print(f"   favorite {lo:.0%}-{min(hi, 1):.0%}: {k.sum():5,} games, said {fav[k].mean():.1%}, won {won[k].mean():.1%}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "tune":
        tune()
    elif cmd == "test":
        o = report(["now", "full"] + (["seen"] if "--seen" in sys.argv else []))
        calibration(o["full"])
    elif cmd == "second":
        o = report(["full", "second"])
        print("correlation of the two margins", round(float(np.corrcoef(o["full"].pred, o["second"].pred)[0, 1]), 4))
    elif cmd == "today":
        s = sys.argv[2]
        gm = games(s)
        base, lg, lt = last_prior(s)
        table, score = Forecast(s).of(s)
        r, _, _ = RT.fit(gm, str(dt.date.fromisoformat(gm.date.max()) + dt.timedelta(1)), to_prior(score(table), base, lg, lt), **P)
        names = {str(t["id"]): t["name"] for t in rd("cbb", "teams", s)["teams"]}
        for i, (t, v) in enumerate(r.sort_values("net", ascending=False).head(25).iterrows(), 1):
            print(f"{i:3d} {names.get(t, t):22s} {v.net:6.1f}")
