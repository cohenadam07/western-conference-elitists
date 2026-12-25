"""
forecast.py: how a college basketball game will come out. CBB Savant's Predictions tab (predictions.py) reads it.

ratings.py says how well a team HAS played, and every adjusted stat reads it. This never touches it. Three steps:

  1 preseason   a team's expected net rating, a ridge regression on the seasons before: Savant value of the men back and
                of the transfers x their projected minutes, newcomers and their stars, the last three seasons' ratings,
                its conference's strength, the preseason AP poll, basketball spending (two seasons old), a new coach.
                A team nobody has played for yet is forecast without its roster.
  2 in season   ratings.fit from that start (P: worth 8 games, gone by game 80; home court 2.2%), on scores with part of
                the shooting luck taken out: 45% of the points threes made above or below the usual rate were worth, and
                40% of the same for free throws.
  3 the game    a linear step (LAYER) on that margin: early-season scale, home court, each building's own edge, miles
                travelled, altitude, a second game in two days, and who has been playing: the lineup of the last few
                games against the one the rating was earned with, priced by Savant value, and regulars who sat out the
                last game.

Each season's weights come only from seasons before it (`train` writes forecast_model.json; a new season needs a new one).
Everything is read from committed public files. What was tried and dropped, the tests and their limits:
COLLEGE-BASKETBALL-SAVANT.md, "Predictions".

    python3 forecast.py train [S]       every season replayed, then S's weights (about 5 minutes on 4 cores)
    python3 forecast.py test            the replays against the site's ratings and the closing line
    python3 forecast.py leak            the future deleted, the day's results scrambled: nothing may move
    python3 forecast.py second          the same forecast through a separate solver
    python3 forecast.py today S         season S's teams, ranked
"""
import datetime as dt
import glob
import gzip
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")   # many() runs a process a season; their threads fought (minutes, not seconds)
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import college_value as V  # noqa: E402
import config as C  # noqa: E402
import ratings as RT  # noqa: E402
import team_fit as TF  # noqa: E402

PUBLIC = V.PUBLIC
MODEL = os.path.join(HERE, "forecast_model.json")
REPLAYS = os.environ.get("CBB_REPLAYS", os.path.join(os.environ.get("TMPDIR", "/tmp"), "cbb-replays"))
P = dict(home=.022, prior_games=8.0, fade=80.0, blowout=1e9)
LUCK3, LUCK_FT, USUAL3, USUAL_FT = .45, .40, .342, .715
FIRST = "2015-16"           # the first season replayed; LAYER needs a few before it can be tested
TEST = ("2023-24", "2024-25", "2025-26")
RETURNER_MIN = 100          # minutes last season before his numbers count as known
RATE_MIN = 300.0            # minutes this season at which a man's own box score counts as much as his forecast
NEW_RATE = ((5, 2.5), (4, .8), (3, -.3), (0, -.8))       # a newcomer's value rate per 100, by recruiting stars
LAYER = ["m", "m_early", "home", "home_early", "building", "travel", "altitude", "back_to_back", "lineup", "sat_out"]
BOX = ["pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "reb", "ast", "tov", "stl", "blk", "pf"]
LOG = ["gid", "md", "opp", "home", "neutral", "team_pts", "opp_pts", "min"] + BOX + ["starter", "non_d1", "postseason"]
ROSTER = ["Rs", "Rm", "N", "S3", "S4", "S5", "mvs", "from"]
KNOWN = ["last", "l2", "l3", "cm", "ap", "apin", "sp", "newc", "miss1"]


def rd(*p):
    with gzip.open(os.path.join(PUBLIC, *p[:-1], p[-1] + ".json.gz")) as f:
        return json.loads(f.read())


def before(s, n=1):
    y = int(s[:4]) - n
    return f"{y}-{str(y + 1)[2:]}"


# ---------- games and box scores ----------
def games(season):
    """D1 against D1, one row a game, in ratings.game_table's shape, from the committed files."""
    g = rd("cbb", "games", season)
    g = pd.DataFrame(g["rows"], columns=g["cols"])
    c = rd("cbcs", "data", "games", season)
    c = pd.DataFrame(c["rows"], columns=c["cols"])
    g = g[g.non_d1 == 0]
    poss = g.gid.astype(str).map(c.assign(gid=c.gid.astype(str)).groupby("gid").poss.mean())
    out = pd.DataFrame(dict(gid=g.gid.astype(str), date=g.date.astype(str), home=g.home.astype(str), away=g.away.astype(str),
                            neutral=g.neutral.astype(bool), hp=g.home_pts, ap=g.away_pts, spread=pd.to_numeric(g.home_spread, errors="coerce"),
                            total=pd.to_numeric(g.total, errors="coerce"), poss=poss, minutes=40 + 5 * g.ot))
    return out[out.poss > 30].sort_values(["date", "gid"]).reset_index(drop=True)


def logs(season):
    """One row a man a game he played in, every opponent, from the team files."""
    rows = []
    for f in sorted(glob.glob(os.path.join(PUBLIC, "cbb", "t", season, "*.json.gz"))):
        with gzip.open(f) as h:
            d = json.loads(h.read())
        for pid, gs in d["log"].items():
            who = str(d["roster"][int(pid)][0])       # the log is keyed by his place in the roster list
            rows += [[str(d["team"]), who] + g for g in gs if g[7] and g[7] > 0]
    x = pd.DataFrame(rows, columns=["team", "pid"] + LOG)
    y = int(season[:4])
    x["date"] = [f"{y if m >= '08' else y + 1}-{m}" for m in x.md]
    x["gid"] = x.gid.astype(str)
    return x.drop_duplicates(["gid", "team", "pid"]).sort_values(["date", "gid", "team", "pid"]).reset_index(drop=True)


def without_luck(gm, lg):
    """The games with part of the shooting luck out of each score."""
    t = lg.groupby(["gid", "team"])[["fg3m", "fg3a", "ftm", "fta"]].sum()
    out = gm.copy()
    for side, pts in (("home", "hp"), ("away", "ap")):
        b = t.reindex(pd.MultiIndex.from_arrays([gm.gid, gm[side]]))
        off = LUCK3 * 3 * (b.fg3m - USUAL3 * b.fg3a) + LUCK_FT * (b.ftm - USUAL_FT * b.fta)
        out[pts] = gm[pts] - off.fillna(0).values
    return out


# ---------- 1 the preseason forecast ----------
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


def ridge_line(X, y, lam=5.0):
    """Standardized ridge with a free intercept. -> a function of a table like X"""
    mu, sd = X.mean(), X.std() + 1e-9
    A = np.c_[np.ones(len(X)), (X - mu) / sd]
    R = np.eye(A.shape[1]) * lam
    R[0, 0] = 0
    b = np.linalg.solve(A.T @ A + R, A.T @ np.asarray(y, float))
    return lambda x: pd.Series(np.c_[np.ones(len(x)), (x[X.columns] - mu) / sd] @ b, index=x.index)


class Forecast:
    """Every season loaded once. of(T) -> (T's players, a function: which of them have been seen -> {team: expected net})."""

    def __init__(self, upto):
        self.S = [s for s in C.SEASONS if s <= upto]
        st = _settle()
        self.pl, self.net, self.conf = {}, {}, {}
        for s in self.S:
            d = V.read_doc(s)
            ps, n = d["players"], len(d["players"])
            X = V.features(d, st)
            f = pd.DataFrame({k: np.nan_to_num(X[k]) for k in V.FEATS})
            f["id"], f["team"] = [str(p[0]) for p in ps], [str(p[2]) for p in ps]
            f["min"], f["stars"] = V.nums([p[10] for p in ps], n), np.nan_to_num(V.nums([p[16] for p in ps], n))
            f["share"] = np.nan_to_num(V.nums(d["values"]["min_share"]["r"], n)) / 100
            self.pl[s] = f.drop_duplicates("id").set_index("id")
            t = rd("cbb", "teams", s)["teams"]
            self.net[s] = {str(x["id"]): float(x["net"]) for x in t}
            self.conf[s] = {str(x["id"]): x["conf"] for x in t}
        self.tr = {s: self._team_rows(s) for s in self.S}
        p = rd("cbcs", "data", "programs")
        p = pd.DataFrame(p["rows"], columns=p["cols"])
        self.prog = p[p.season >= self.S[0]].assign(team=lambda x: x.team.astype(str))
        sp = self.prog.assign(sp=pd.to_numeric(self.prog.spend_pct, errors="coerce")).dropna(subset=["sp"]).sort_values("season")
        self.spend = {t: list(zip(g.season, g.sp)) for t, g in sp.groupby("team")}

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
        was = pd.Series(c.index.map(prev.team), index=c.index)
        c["stay"] = c.ret & (was.values == c.team.values)
        c["mv"] = c.ret & ~c.stay
        c["ps"] = np.where(c.ret, pd.Series(c.index.map(prev.share), index=c.index).fillna(0), 0.0)
        c["rate"] = np.where(c.ret, pd.Series(c.index.map(rate), index=c.index).fillna(0), 0.0)
        c["st"] = np.where(c.ret, 0, c.stars)
        nets = pd.Series(self.net[a])
        c["was_net"] = was.map(nets).astype(float)
        c["jump"] = np.where(c.mv, (c.team.map(nets).astype(float).fillna(-10) - c.was_net.fillna(-10)) / 10, 0.0)
        return c

    @staticmethod
    def _mx(c):
        st, mv, ps = c.stay.values * 1., c.mv.values * 1., c.ps.values
        return np.c_[st, mv, ~c.ret.values * 1., ps * st, ps * mv, ps ** 2, c.st.values >= 3, c.st.values >= 4, c.st.values >= 5, mv * c.jump.values * ps].astype(float)

    def _roster_x(self, c, w):
        p = pd.Series(np.clip(self._mx(c) @ w, .005, .95), index=c.index)
        p = p * 5 / p.groupby(c.team).transform("sum")
        x = pd.DataFrame(dict(team=c.team, Rs=p * c.rate * c.stay, Rm=p * c.rate * c.mv, N=p * ~c.ret, S3=p * (c.st >= 3), S4=p * (c.st >= 4), S5=p * (c.st >= 5), mvs=p * c.mv / 5))
        x["from"] = p * c.was_net / 5
        return x.groupby("team").sum()

    def _known_x(self, T, teams):
        """What is known of a team before anyone plays, its roster aside."""
        n1, n2, n3 = (self.net.get(before(T, k), {}) for k in (1, 2, 3))
        x = pd.DataFrame(index=sorted(teams))
        x["last"], x["l2"], x["l3"] = (pd.Series([n.get(t, np.nan) for t in x.index], index=x.index, dtype=float) for n in (n1, n2, n3))
        x["miss1"] = x["last"].isna() * 1.
        x["l2"] = x.l2.fillna(x["last"])
        x["l3"] = x.l3.fillna(x.l2)
        x["last"] = x["last"].fillna(x.l2).fillna(-12.0)
        x["l2"], x["l3"] = x.l2.fillna(x["last"]), x.l3.fillna(x["last"])
        cf = pd.Series([self.conf[T].get(t) for t in x.index], index=x.index)
        x["cm"] = cf.map(x.groupby(cf)["last"].mean()).fillna(-10.0)
        q, q0 = (self.prog[self.prog.season == s].drop_duplicates("team", keep=k).set_index("team") for s, k in ((T, "first"), (before(T), "last")))
        ap = pd.to_numeric(q.ap_pre, errors="coerce").reindex(x.index)
        x["ap"], x["apin"] = np.where(ap.notna(), 26 - ap.fillna(26), 0) / 10.0, ap.notna() * 1.
        x["newc"] = (q.coach.reindex(x.index) != q0.coach.reindex(x.index)) * 1.
        old = before(T, 2)       # schools' spending is published about a year late
        x["sp"] = [([v for s, v in self.spend.get(t, []) if s <= old] or [50.0 if t not in self.spend else 0.0])[-1] / 100 for t in x.index]
        return x

    def of(self, T, teams=()):
        if T not in self.S or before(T) not in self.S:
            raise ValueError(f"no forecast for {T}: it needs {T} and {before(T)} on the site")
        b = self.weights(T)
        past = [s for s in self.S if s < T and before(s) in self.S]
        R = {s: self.roster(s, b) for s in past + [T]}
        A = pd.concat([R[s] for s in past])
        w = np.linalg.lstsq(self._mx(A), A.share.values, rcond=None)[0]
        rows = []
        for s in past:
            r = self._roster_x(R[s], w)
            x = r.join(self._known_x(s, r.index))
            x["net"] = [self.net[s].get(t, np.nan) for t in x.index]
            rows.append(x.dropna(subset=["net"]))
        tr = pd.concat(rows)
        full, bare = ridge_line(tr[ROSTER + KNOWN], tr.net), ridge_line(tr[KNOWN], tr.net)
        known = self._known_x(T, set(self.net[T]) | set(teams))

        def score(seen=None):
            """seen: which rows of the roster table to use (all of them if None)."""
            e = bare(known)
            c = R[T] if seen is None else R[T][seen]
            c = c[c.team.isin(known.index)]
            if len(c):
                r = self._roster_x(c, w)
                e.update(full(r.join(known)))
            return e.to_dict()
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
    out = {}
    for t, x in exp.items():
        o, d, tp = base.get(t, (lg, lg, lt))
        h = (x - (o - d)) / 2
        out[t] = (o + h, d - h, tp)
    return out


# ---------- 2 the rating ----------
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
    return pd.DataFrame(dict(adjo=lg + r / 2, adjd=lg - r / 2, tempo=(tp + lt) / 2, net=r, gp=gp), index=teams), lg, lt


def rate(gm, asof, prior, solver=None, **kw):
    """ratings.fit, or the prior itself before anyone has played."""
    if len(gm):
        return (solver or RT.fit)(gm, asof, prior, **{**P, **kw})
    r = pd.DataFrame.from_dict(prior, orient="index", columns=["adjo", "adjd", "tempo"])
    return r.assign(net=r.adjo - r.adjd, gp=0.0), float(r.adjo.mean()), float(r.tempo.mean())


def points(r, lg, lt, home, away, neutral, hca=P["home"]):
    """Each side's points for lists of games, from a rating table (ratings.predict, vectorized)."""
    H, A = r.loc[list(home)], r.loc[list(away)]
    hc = np.where(np.asarray(neutral, bool), 0.0, hca)
    p = H.tempo.values * A.tempo.values / lt / 100
    return H.adjo.values * A.adjd.values / lg * (1 + hc) * p, A.adjo.values * H.adjd.values / lg * (1 - hc) * p, 100 * p


# ---------- 3 the game ----------
def places():
    with open(os.path.join(HERE, "team_places.json")) as f:
        return {k: v for k, v in json.load(f).items() if k != "_"}


def miles(a, b):
    la, lo, lb, l2 = (math.radians(x) for x in (a[0], a[1], b[0], b[1]))
    h = math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((l2 - lo) / 2) ** 2
    return 3959 * 2 * math.asin(min(1.0, math.sqrt(h)))


def per40(box, mins):
    return np.c_[np.ones(len(box)), 40 * box / np.maximum(mins, 1e-9)[:, None]]


class Lineups:
    """Who has been playing, priced by Savant value. fit_rate: a box line to a value rate, from the four seasons before."""

    def __init__(self, fc, T, lg, table):
        b, X, Y, W = fc.weights(T), [], [], []
        for s in [s for s in fc.S if s < T][-4:]:
            g = logs(s).groupby("pid")[BOX + ["min"]].sum()
            f = fc.pl[s]
            g = g.loc[g.index.intersection(f.index)]
            g = g[g["min"] >= 200]
            X.append(per40(g[BOX].values, g["min"].values)); Y.append(f.loc[g.index, V.FEATS].values @ b); W.append(g["min"].values.astype(float))
        X, Y, W = np.vstack(X), np.concatenate(Y), np.concatenate(W)
        R = np.eye(X.shape[1]) * len(X) * 1e-3
        R[0, 0] = 0
        w = W / W.mean()
        self.b, self.mu = np.linalg.solve(X.T @ (X * w[:, None]) + R, X.T @ (w * Y)), float(np.average(Y, weights=W))
        new = np.select([table.stars >= s for s, _ in NEW_RATE], [v for _, v in NEW_RATE])
        self.pre = pd.Series(np.where(table.ret, table.rate, new), index=table.index).to_dict()
        self.share = pd.Series(np.where(table.ret, table.ps, .25), index=table.index).to_dict()
        lg = lg.assign(sh=5 * lg["min"] / lg.groupby(["gid", "team"])["min"].transform("sum"))
        self.by = {t: x for t, x in lg.groupby("team")}

    def of(self, team, day):
        """Before `day`: (days since the last game, lineup's value now against the rating's, minutes share that sat out last game)."""
        x = self.by.get(team)
        x = x[x.date < day] if x is not None else None
        if x is None or not len(x):
            return 99, 0.0, 0.0
        gs = x[["gid", "date"]].drop_duplicates()
        n, ago = len(gs), np.arange(len(gs))[::-1]
        days = (pd.Timestamp(day) - pd.to_datetime(gs.date)).dt.days.values.astype(float)
        cum = x.groupby("pid")[BOX + ["min"]].sum()
        mins = cum["min"].values.astype(float)
        own = per40(cum[BOX].values, mins) @ self.b - self.mu
        val = (mins * own + RATE_MIN * np.array([self.pre.get(p, NEW_RATE[-1][1]) for p in cum.index])) / (mins + RATE_MIN)
        M = x.pivot_table(index="gid", columns="pid", values="sh", aggfunc="sum").reindex(index=gs.gid, columns=cum.index).fillna(0).values
        k = P["prior_games"] * max(0.0, (P["fade"] - n) / P["fade"])
        psh = np.array([self.share.get(p, .2) for p in cum.index])
        rec = RT.recency(days)
        earned = (rec @ M + k * psh * 5 / psh.sum()) / (rec.sum() + k)
        lately = lambda half: (lambda w: w @ M / w.sum())(.5 ** (ago / half))  # noqa: E731
        return int(days.min()), float((lately(2.0) - earned) @ val), float(lately(5.0)[M[-1] == 0].sum())


def extras(T, day, g, poss, gp, lineups, where, building, booked=None):
    """LAYER's columns but for the margin, for games g (home, away, neutral) on `day`.
    booked: {team: [dates]} of games to come, so that a man's rest counts a game he has not played yet."""
    who = {t: lineups.of(t, day) for t in set(g.home) | set(g.away)}
    rest = {}
    for t, v in who.items():
        nxt = [d for d in (booked or {}).get(t, []) if d < day]
        rest[t] = min([v[0]] + [(pd.Timestamp(day) - pd.Timestamp(d)).days for d in nxt])
    x = pd.DataFrame(index=g.index)
    x["home"] = np.where(g.neutral, 0.0, 1.0)
    early = np.exp(-np.asarray(gp, float) / 8)
    x["early"], x["home_early"] = early, x.home * early
    x["building"] = x.home * [building.get(t, 0.0) for t in g.home]
    far = [miles(where[h], where[a]) if h in where and a in where else 300.0 for h, a in zip(g.home, g.away)]
    x["travel"] = x.home * np.log1p(np.array(far) / 100)
    x["altitude"] = x.home * [float(where.get(h, (0, 0, 0))[2] and not where.get(a, (0, 0, 0))[2]) for h, a in zip(g.home, g.away)]
    x["back_to_back"] = [float(rest[h] <= 1) - float(rest[a] <= 1) for h, a in zip(g.home, g.away)]
    x["lineup"] = [who[h][1] - who[a][1] for h, a in zip(g.home, g.away)] * np.asarray(poss) / 100
    x["sat_out"] = [who[h][2] - who[a][2] for h, a in zip(g.home, g.away)]
    return x


def buildings(past, T):
    """Each home floor's own edge in points: home surprises less the same team's away surprises, four seasons, halved and shrunk."""
    x = past[past.season.isin([before(T, k) for k in (1, 2, 3, 4)]) & (past.home == 1)]
    if not len(x):
        return {}
    x = x.assign(res=x.actual - x.m)
    mu = x.res.mean()
    h, a = (x.groupby(c).res.agg(["sum", "count"]) for c in ("h", "a"))
    a = a.reindex(h.index).fillna(0)
    e = (h["sum"] / h["count"] - mu + (a["sum"] - a["count"] * mu) / a["count"].clip(lower=1)) / 2
    return (e * h["count"] / (h["count"] + 60)).round(3).to_dict()


# ---------- day by day ----------
class Season:
    """What a morning knows: the seasons before, and this season's games and box scores before that day."""

    def __init__(self, T, gm=None, lg=None, fc=None):
        self.T = T
        self.gm = games(T) if gm is None else gm
        self.lg = logs(T) if lg is None else lg
        self.fc = fc or Forecast(T)
        self.clean = without_luck(self.gm, self.lg)
        self.table, self.score = self.fc.of(T, set(self.gm.home) | set(self.gm.away))
        self.base, self.lg0, self.lt0 = last_prior(T)
        first = self.lg.groupby([self.lg.team, self.lg.pid]).date.min()
        self.when = pd.Series([first.get((t, i), "9999") for i, t in self.table.team.items()], index=self.table.index)
        self.lineups = Lineups(self.fc, T, self.lg, self.table)
        self.where = places()
        self._last = (None, None)

    def prior(self, day):
        seen = self.when < day
        if self._last[0] != int(seen.sum()):
            self._last = (int(seen.sum()), to_prior(self.score(seen), self.base, self.lg0, self.lt0))
        return self._last[1]

    def morning(self, day, solver=None):
        return rate(self.clean[self.gm.date < day], day, self.prior(day), solver)


def replay(T, solver=None, start=None, stop=None, season=None):
    """Every game of T predicted from earlier days only: the margin before LAYER, and LAYER's other columns (building aside)."""
    S = season or Season(T)
    out = []
    for d, g in S.gm.groupby("date"):
        if (start and d < start) or (stop and d > stop):
            continue
        r, lg, lt = S.morning(d, solver)
        hp, ap, poss = points(r, lg, lt, g.home, g.away, g.neutral)
        gp = np.minimum(r.gp.reindex(g.home).values, r.gp.reindex(g.away).values)
        x = extras(T, d, g, poss, gp, S.lineups, S.where, {})
        out.append(x.assign(gid=g.gid, date=d, h=g.home, a=g.away, m=hp - ap, tot=hp + ap, gp=gp, actual=g.hp - g.ap, points=g.hp + g.ap, spread=g.spread, total=g.total))
    x = pd.concat(out).reset_index(drop=True)
    x["season"], x["m_early"] = T, x.m * x.early
    return x


def site(T):
    """What the site's own ratings would have said: ratings.py's settings and prior."""
    gm, F = games(T), Forecast(T)
    a, b = F.pl[before(T)], F.pl[T]
    back = a["min"].where(pd.Series(a.index.map(b.team), index=a.index) == a.team, 0)
    base, _, _ = last_prior(T, (back.groupby(a.team).sum() / a["min"].groupby(a.team).sum()).to_dict())
    out = {}
    for d, g in gm.groupby("date"):
        past = gm[gm.date < d]
        if len(past):
            r, lg, lt = RT.fit(past, d, base)
        else:
            r = pd.DataFrame.from_dict(base, orient="index", columns=["adjo", "adjd", "tempo"])
            lg, lt = r.adjo.mean(), r.tempo.mean()
        for x in g.itertuples():
            out[x.gid] = RT.predict(r, lg, lt, x.home, x.away, x.neutral) or 0.0
    return out


def layer(past):
    """LAYER's weights from replayed seasons, the spread of its misses (sigma = a + b x early), and the total's scale."""
    X, y = past[LAYER].values.astype(float), past.actual.values.astype(float)
    sd = X.std(0) + 1e-9
    Z = X / sd
    w = np.linalg.solve(Z.T @ Z + np.eye(len(LAYER)), Z.T @ y) / sd
    e2 = (y - X @ w) ** 2
    s = np.linalg.lstsq(np.c_[np.ones(len(past)), past.early], e2, rcond=None)[0]
    t = np.polyfit(past.tot, past.points, 1)
    return dict(w=dict(zip(LAYER, w.round(5).tolist())), var=[round(float(v), 3) for v in s], total=[round(float(v), 5) for v in t])


def apply(x, L):
    """Margin, sigma and win probability for a table with LAYER's columns."""
    m = sum(x[k] * L["w"][k] for k in LAYER)
    sd = np.sqrt(L["var"][0] + L["var"][1] * x.early)
    return m, sd, pd.Series([.5 * (1 + math.erf(a / b / math.sqrt(2))) for a, b in zip(m, sd)], index=x.index)


def judged(reps, T):
    """T's replay with the predictions its own weights give: LAYER and the buildings from the seasons before T only."""
    def full(s):
        x, b = reps[s], buildings(pd.concat([reps[q] for q in reps if q < s] or [reps[s].iloc[:0]]), s)
        return x.assign(building=x.home * x.h.map(b).fillna(0.0))
    x = full(T)
    L = layer(pd.concat([full(s) for s in reps if s < T]))
    x["pred"], x["sd"], x["win"] = apply(x, L)
    x["tpred"] = L["total"][0] * x.tot + L["total"][1]
    return x, L


# ---------- tests ----------
def rmse(e):
    return float(np.sqrt((np.asarray(e, float) ** 2).mean()))


def _rep(T):
    return T, replay(T)


def _site(T):
    return T, site(T)


def many(f, jobs):
    with ProcessPoolExecutor() as ex:
        return list(ex.map(f, jobs))


def seasons(upto):
    return [s for s in C.SEASONS if FIRST <= s <= upto]


def replays(upto, fresh=False):
    """Every season's replay, kept in REPLAYS between commands."""
    os.makedirs(REPLAYS, exist_ok=True)
    p = lambda s: os.path.join(REPLAYS, f"{s}.pkl")  # noqa: E731
    todo = [s for s in seasons(upto) if fresh or not os.path.exists(p(s))]
    for s, x in many(_rep, todo[::-1]):
        x.to_pickle(p(s))
    return {s: pd.read_pickle(p(s)) for s in seasons(upto)}


def closing(x):
    """The closing line's margin. Some lines of 2013-14 to 2022-23 have the wrong team favored (B-list): turned round where
    the line is far from our margin and its mirror image is not. No result is looked at."""
    ln = -x.spread
    return ln.where(~((ln + x.pred).abs() < (ln - x.pred).abs() - 6), -ln)


def verdict(x, old=None):
    e, ln = x.pred - x.actual, closing(x)
    k = ln.notna()
    nov = x.date.str[5:7] == "11"
    s = f"{len(x):6,} games  miss {rmse(e):.3f}"
    if old is not None:
        s += f" (site ratings {rmse(x.gid.map(old) - x.actual):.3f})"
    s += f"  November {rmse(e[nov]):.2f}, later {rmse(e[~nov]):.2f}  winners {100 * ((x.pred > 0) == (x.actual > 0)).mean():.1f}%"
    if k.any():
        f = k & (ln != 0)
        s += f" | {k.sum():,} with a line: us {rmse(e[k]):.3f}, line {rmse((ln - x.actual)[k]):.3f}, winners {100 * ((x.pred > 0) == (x.actual > 0))[f].mean():.1f}% to {100 * ((ln > 0) == (x.actual > 0))[f].mean():.1f}%"
    return s


def calibration(x):
    fav, won = np.maximum(x.win, 1 - x.win), np.where(x.win >= .5, x.actual > 0, x.actual < 0)
    return [(lo, hi, int(k.sum()), 100 * float(fav[k].mean()), 100 * float(won[k].mean())) for lo, hi in ((50, 60), (60, 70), (70, 80), (80, 90), (90, 100))
            for k in [((fav >= lo / 100) & ((fav < hi / 100) | (hi == 100))).values] if k.any()]


def scrambled(job):
    """The leak test. Season T as day d's morning would have it if nothing after existed: later games and box scores deleted,
    d's own results and box scores replaced by noise, every player who has not appeared yet struck from the season file and
    the rest left with no numbers, final team ratings zeroed. -> the largest move in any of d's predictions."""
    T, d = job
    S = Season(T)
    want = replay(T, start=d, stop=d, season=S)
    rng = np.random.default_rng(0)
    gm = S.gm[S.gm.date <= d].copy()
    t = gm.date == d
    gm.loc[t, "hp"], gm.loc[t, "ap"], gm.loc[t, "poss"] = rng.integers(40, 110, t.sum()), rng.integers(40, 110, t.sum()), rng.uniform(55, 80, t.sum())
    gm["spread"] = 0.0
    lg = S.lg[S.lg.date < d].reset_index(drop=True)
    F = Forecast(T)
    pl = F.pl[T][F.pl[T].index.isin(set(lg.pid))].copy()
    pl[V.FEATS], pl["min"], pl["share"] = 0.0, 0.0, .2
    F.pl[T], F.net[T] = pl, {k: 0.0 for k in F.net[T]}
    got = replay(T, start=d, stop=d, season=Season(T, gm.reset_index(drop=True), lg, F))
    cols = [c for c in LAYER if c != "building"] + ["tot", "early"]
    assert list(want.gid) == list(got.gid)
    return T, d, len(want), float((want[cols] - got[cols]).abs().values.max())


LEAK_DAYS = [("2018-19", "2018-11-06"), ("2018-19", "2018-11-09"), ("2019-20", "2019-12-07"), ("2021-22", "2021-11-20"), ("2022-23", "2023-01-14"), ("2023-24", "2023-11-08"),
             ("2024-25", "2025-03-08"), ("2025-26", "2025-11-04"), ("2025-26", "2025-12-13"), ("2025-26", "2026-02-07"), ("2026-27", "2026-11-14"), ("2026-27", "2026-12-19")]


def model(season):
    with open(MODEL) as f:
        m = json.load(f)
    if m["season"] != season:
        raise SystemExit(f"forecast: the weights are {m['season']}'s. Run `forecast.py train {season}` and commit forecast_model.json")
    return m


def train(T):
    reps = replays(before(T), fresh=True)
    past = pd.concat([reps[s].assign(building=lambda x, s=s: x.home * x.h.map(buildings(pd.concat([reps[q] for q in reps if q < s] or [x.iloc[:0]]), s)).fillna(0.0)) for s in reps])
    L = layer(past)
    m = dict(season=T, trained_on=[min(reps), max(reps)], games=len(past), **L, building=dict(sorted(buildings(past, T).items())))
    with open(MODEL, "w") as f:
        f.write(json.dumps(m, indent=0, sort_keys=False) + "\n")
    print({k: v for k, v in m.items() if k != "building"})


if __name__ == "__main__":
    cmd, arg = sys.argv[1], sys.argv[2:]
    now = C.CURRENT
    if cmd == "train":
        train(arg[0] if arg else now)
    elif cmd == "test":
        reps = replays(now)
        T = [s for s in reps if s >= "2018-19"]
        old = dict(many(_site, T))
        x = {s: judged(reps, s)[0] for s in T}
        a = pd.concat([x[s] for s in TEST])
        print("2023-24 to 2025-26", verdict(a, {k: v for s in TEST for k, v in old[s].items()}))
        for lo, hi, n, said, won in calibration(a):
            print(f"   favorites {lo} to {hi}%: {n:5,} games, said {said:.1f}%, won {won:.1f}%")
        k = a.total.notna()
        print(f"   total points: {k.sum():,} games, us {rmse((a.tpred - a.points)[k]):.2f}, line {rmse((a.total - a.points)[k]):.2f}")
        for s in T:
            print(s, verdict(x[s], old[s]))
    elif cmd == "leak":
        r = many(scrambled, LEAK_DAYS)
        for s, d, n, z in r:
            print(f"{d}: {n:3d} games, largest move {z:.1e}")
        sys.exit(any(z > 1e-6 for *_, z in r))
    elif cmd == "second":
        for s in TEST:
            a, b = replay(s), replay(s, solver=ridge)
            print(s, "first solver", round(rmse(a.m - a.actual), 3), "second", round(rmse(b.m - b.actual), 3), "correlation", round(float(np.corrcoef(a.m, b.m)[0, 1]), 4))
    elif cmd == "today":
        s = arg[0] if arg else now
        S = Season(s)
        r, _, _ = S.morning(str(dt.date.fromisoformat(S.gm.date.max()) + dt.timedelta(1)))
        names = {str(t["id"]): t["name"] for t in rd("cbb", "teams", s)["teams"]}
        for i, (t, v) in enumerate(r.sort_values("net", ascending=False).head(25).iterrows(), 1):
            print(f"{i:3d} {names.get(t, t):22s} {v.net:6.1f}")
