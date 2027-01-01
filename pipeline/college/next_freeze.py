"""
next_freeze.py: everything CBB Savant's "next" pages learned from finished seasons, fitted once and saved in seed/next/, so that the
nightly run (next_refresh.py) fits nothing. Run it once a year, when the new season is config.CURRENT, and commit the folder:

    python3 next_freeze.py [S] --work DIR [--only march games players teams classes freshmen roster translate shooters]       about 15 minutes, resumable

  march      2017-18 on: how far a Dec 29 forecast is off and drifts, one game's luck; home court; the committee's habits (every
             tournament on file); last season's league tournaments
  games      what each event is worth (2009-10 to 2020-21), how much of a man's last five games to believe, the best games so far
  players    the NBA chances (minutes in NBA games through last season), next season's rating, and past seasons' ratings by class, each at
             the days of next_players.CUTS. The pull on the chances and the bands come from seasons the weights had not seen
  translate  2009-10 on: what became of men who changed schools, from their lines at the same four days
  teams      every past team on what a twin is judged by
  classes    the rating a man is on pace for, at the same four days; what was expected of a man who came back or moved, 2009-10 on
  freshmen   public/cbb/next/freshmen-past.json.gz, the finished freshman classes on the Risers page
  roster     next season's rating, minutes and team from this season's lines, 2009-10 on, at the same four days. roster-past, the page's record of it, is
             research/cbb-next/roster/past.py DIR
  matchups   how far to believe what a defense did to each position: run research/cbb-next/matchups/fit.py (half a minute)
  shooters   how much his earlier threes and free throws count, and what a shooter like him makes, 2010-11 on

classes reads the players part, roster and translate read classes', and roster reads what players said of each man each season, so remake them in that order. The fitting is the studies' own code (research/cbb-next), run on the committed files, so what was tested is what is saved; players is
next_players.table with the study's settings. Needs pyarrow and the NBA's player games from the Data Room's public releases.
"""
import argparse
import contextlib
import importlib
import io
import json
import os
import sys
import types
import urllib.request
from concurrent.futures import ProcessPoolExecutor

import next_data as D                       # first: it keeps numpy to one thread
import numpy as np
import pandas as pd

import forecast as F
import next_classes as K
import next_players as P
import next_refresh as N

STUDY = os.path.join(D.HERE, "..", "..", "research", "cbb-next")
PAST = [s for s in D.SEASONS if s < D.NOW]
LAST = D.year(PAST[-1])                    # the last finished season, college and NBA
RELEASE = "https://github.com/cohenadam07/western-conference-elitists/releases/download/"
# men the site's college-to-NBA matcher has no link for: checked by hand, same name, school and years
HAND = {"46245": "202962", "51842": "203479", "37517": "202814", "4278502": "1630189", "46953": "204065", "4898237": "1643016", "3149059": "1629745"}
# freshmen of 2010-11 to 2020-21 our own lists of recruits left out, by ESPN's rank (its public API, classes of 2010 to 2020 read whole on Jan 1 2027):
# every man on a finished class's list without a rank, whose name and school are a ranked recruit's. One man changed schools before
# he played (Matt Carlino, ESPN's same id). next_ranks.py does this for the classes of 2021 on
RANKED = {"51161": 149, "51309": 109, "51456": 34, "51797": 138, "56173": 12, "56293": 50, "56567": 24, "56652": 49, "56798": 108, "57804": 141, "61365": 249,
          "61784": 119, "61800": 126, "62074": 136, "66222": 189, "66321": 21, "67147": 74, "67236": 236, "67250": 297, "3138158": 32, "3143566": 265,
          "3148992": 251, "3906665": 294, "3914282": 87, "3914283": 40, "3917376": 4, "3917378": 8, "3928275": 278, "3934695": 203, "3947125": 45, "4066657":
          51, "4080105": 190, "4278738": 254, "4295180": 48, "4397227": 155, "4397246": 162, "4411057": 194, "4412211": 209, "4433225": 277, "4572452": 135,
          "4585610": 229, "4592435": 176, "4701551": 242}


def save(name, **doc):
    os.makedirs(D.FROZEN, exist_ok=True)
    b = D.pack(dict(season=D.NOW, learned=f"finished seasons through {PAST[-1]}", **doc))
    with open(os.path.join(D.FROZEN, name + ".json.gz"), "wb") as f:
        f.write(b)
    print(name, len(b) // 1024, "KB", flush=True)


# ---------- the studies' own modules, on the committed files ----------
def study(folder, *names):
    """The named scripts of a study, imported. They read their tables from a module called cbb: here, the committed files."""
    def table(name, seasons=None, columns=None):
        if name == "coaching_programs":
            d = D.frame("cbcs", "data", "programs")
            return d.assign(**{c: pd.to_numeric(d[c]) for c in ("ncaa_seed", "ap_pre")})
        ss = PAST if seasons is None else seasons
        if name == "player_games":
            d = pd.concat([D.logs(s) for s in ss], ignore_index=True)
            return d if columns is None else d[columns]
        if name == "player_seasons":
            d = pd.concat([D.players(s) for s in ss], ignore_index=True).drop(columns="min").rename(columns=dict(id="player_id", name="player", team="team_id", cls="class", ht="height_in"))
            return d if columns is None else d[columns]
        d = pd.concat([D.frame("cbb", "games", s).assign(season=s) for s in ss], ignore_index=True)
        return d.assign(date=pd.to_datetime(d.date))
    sys.modules["cbb"] = types.SimpleNamespace(table=table, players=D.players, teams=D.teams, SEASONS=PAST)
    path = os.path.join(STUDY, folder)
    mine = {f[:-3] for f in os.listdir(path) if f.endswith(".py")}
    for m in mine:
        sys.modules.pop(m, None)
    sys.path.insert(0, path)
    try:
        return [importlib.import_module(n) for n in names]
    finally:
        sys.path.remove(path)
        for m in mine:
            sys.modules.pop(m, None)


# ---------- march ----------
def ahead(job):
    """Every game of a season from Dec 29 on, as predictions.Model would have put it that morning: forecast.LAYER's columns, the gap in ratings (D)."""
    s, work = job
    p, day = os.path.join(work, f"ahead-{s}.pkl"), f"{s[:4]}-12-29"
    if not os.path.exists(p):
        g, lg = F.games(s), F.logs(s)
        S = F.Season(s, gm=g[g.date < day].reset_index(drop=True), lg=lg[lg.date < day].reset_index(drop=True))
        r, lp, lt = F.rate(S.clean, day, S.prior("9999"))
        g, booked, out = g[(g.date >= day) & g.home.isin(r.index) & g.away.isin(r.index)], {}, []
        for x in g.itertuples():
            for t in (x.home, x.away):
                booked.setdefault(t, []).append(x.date)
        for d, q in g.groupby("date"):
            hp, ap, poss = F.points(r, lp, lt, q.home, q.away, q.neutral)
            x = F.extras(d, q, poss, np.minimum(r.gp.reindex(q.home).values, r.gp.reindex(q.away).values), S, {}, booked)
            out.append(x.assign(T=s, gid=q.gid, h=q.home, a=q.away, lead=(pd.Timestamp(d) - pd.Timestamp(day)).days, y=q.hp - q.ap, m=hp - ap, m_early=(hp - ap) * x.early,
                                D=(r.net.reindex(q.home).values - r.net.reindex(q.away).values) * lt / 100, site=1. - q.neutral))
        pd.concat(out, ignore_index=True).to_pickle(p)
    return s, pd.read_pickle(p)


def march(work):
    F.REPLAYS = os.path.join(work, "replays")
    reps = F.replays(PAST[-1])
    with ProcessPoolExecutor(2) as ex:
        X = dict(ex.map(ahead, [(s, work) for s in reps]))
    floors = lambda s, x: x.assign(building=x.home * x.h.map(F.buildings(pd.concat([reps[q] for q in reps if q < s] or [reps[s][:0]]), s)).fillna(0.0))        # noqa: E731
    full, e = {s: floors(s, x) for s, x in reps.items()}, []
    for s in sorted(X):
        g = D.games(s).set_index("gid")[["hc", "ac"]]
        X[s] = X[s].join(g, on="gid").assign(same=lambda x: (x.hc == x.ac) * 1)
        if len([q for q in reps if q < s]) >= 2:                    # the margin by weights from the seasons before it, as this season's are
            L = F.layer(pd.concat([full[q] for q in reps if q < s]))
            mu = F.apply(floors(s, X[s]), L)[0] - (1 - N.M.still_out(X[s].lead)) * L["w"]["sat_out"] * X[s].sat_out
            e.append(X[s].assign(e=X[s].y - mu))
    sim, = study("march", "sim")
    f = pd.concat([sim.season(s) for s in PAST if s != "2019-20"], ignore_index=True)         # no tournament in 2020
    sim.allseasons = lambda: f
    p = sim.params(D.NOW, pd.concat(X.values(), ignore_index=True)) | sim.varcomp(pd.concat(e, ignore_index=True)) | dict(slope=1.0)
    # changed: leagues whose tournament is not last season's (30: a new membership), so the usual byes are used. Look again each fall
    save("march", P={k: v for k, v in p.items() if k not in ("seasons", "tv")}, plans=sim.formats(PAST[-1]), changed=["30"], mornings=[x["T"].iloc[0] for x in e])


# ---------- single games ----------
def games(work):
    base, score = study("games", "base", "score")
    B, T = (pd.concat(x, ignore_index=True) for x in zip(*[base.season(s) for s in PAST]))
    score.load, score.W, score.HERE = (lambda: (B, T)), work + "/", work + "/"
    with contextlib.redirect_stdout(io.StringIO()):
        score.main()
    w = json.load(open(os.path.join(work, "weights.json")))
    fz = dict(value=w["value"], oO=w["oO"], site=w["site"], fit=w["fit"], last5={}, all=[], march=[], scored=0, roles=dict(start=dict(all=[], march=[]), bench=dict(all=[], march=[])))
    save("games", **fz)
    D.frozen.cache_clear()
    every = []
    for s in PAST:
        g = N.scores(s)
        fz["scored"] += len(g)
        fz["all"] += N.rows(N.best(g, 100), s)
        fz["march"] += N.rows(N.best(g[g.postseason == 1], 50), s)
        every.append(N.numbered(g)[["season", "player_id", "gid", "date", "score", "min", "pts", "i", "n"]])
    for k, n in (("all", 100), ("march", 50)):
        fz[k] = sorted(fz[k], key=lambda r: -r[-1])[:n]
    every = pd.concat(every, ignore_index=True)
    for t in range(8, 27):                                      # what his next five were, on the games before his last five and on those five
        d = N.windows(every, t, after=True)
        fz["last5"][t] = {v: round(float(np.linalg.lstsq(np.c_[np.ones(len(d)), d["p_" + v], d["r_" + v]], d["n_" + v], rcond=None)[0][2]), 5) for v in ("min", "pts")}
    fz["roles"] = role_tops()
    save("games", **fz)


def role_tops():
    """The best nights on record by men who started, and by men who came off the bench, from the seasons whose box scores name their starters."""
    out = {k: dict(all=[], march=[]) for k in ("start", "bench")}
    for s in PAST:
        for k, g in (N.by_role(N.scores(s)) or {}).items():
            out[k]["all"] += N.rows(N.best(g, 100), s)
            out[k]["march"] += N.rows(N.best(g[g.postseason == 1], 50), s)
    return {k: {c: sorted(v[c], key=lambda r: -r[-1])[:n] for c, n in (("all", 100), ("march", 50))} for k, v in out.items()}


# ---------- players ----------
def outcomes(work, upto=PAST[-1]):
    """{college player: the first season he had played one NBA minute, and 1,000}, regular seasons through last season's (or upto)."""
    t = D.load(os.path.join(F.PUBLIC, "dataroom", "parquet.json.gz"))["tables"]["nba.player_games"]["seasons"]
    got = []
    for s in t:
        if not PAST[0] <= s <= upto:
            continue
        f = os.path.join(work, f"nba-{s}.parquet")
        if not os.path.exists(f):
            name = t[s].get("asset") or f"nba-player_games-{s}.parquet"
            b = urllib.request.urlopen(f"{RELEASE}{t[s].get('release') or 'dataroom'}/{name}", timeout=120).read()
            open(f, "wb").write(b)
        got.append(pd.read_parquet(f, columns=["player_id", "min"]).assign(y=D.year(s)))
    m = pd.concat(got).astype(dict(player_id=str)).groupby(["player_id", "y"])["min"].sum().unstack(fill_value=0).cumsum(axis=1)
    L = {**HAND, **D.rd("dataroom", "pro_links")["links"], **D.rd("cbb", "links")["nba"]}        # both halves of cbb.pro_links
    L = {str(c): str(n) for c, n in L.items()}
    first = lambda r, k: next((y for y in m.columns if r[y] >= k), np.nan)     # noqa: E731
    out = pd.DataFrame([dict(player_id=c, t1=first(m.loc[n], .01), t1000=first(m.loc[n], 1000)) for c, n in L.items() if n in m.index])
    if len(out) < 1200:                        # 1,213 through 2025-26: fewer means half the links are missing
        raise SystemExit(f"next: only {len(out)} college players found in the NBA's games")
    return out


def person_years(a, t, upto):
    """A row a man a year after a season until the milestone comes or the known years run out. -> his row, the year, whether it came"""
    ev = (a[t] - a.y).values
    n = np.minimum(P.YEARS, upto - a.y.values).clip(0)
    n = np.where(~np.isnan(ev) & (ev <= n), ev, n).astype(int)
    i, h = np.repeat(np.arange(len(a)), n), np.concatenate([np.arange(1, k + 1) for k in n])
    return i, h, (h == ev[i]).astype(int)


def hazard(a, feats, t, upto, w=None):
    from sklearn.linear_model import LogisticRegression
    i, h, y = person_years(a, t, upto)
    X = P.hazard_x(a, feats, i, h)
    sd = X.std(0) + 1e-6
    sd[:25] = .3
    m = LogisticRegression(C=.05, max_iter=60, solver="newton-cholesky").fit(X / sd, y, sample_weight=None if w is None else w[i])
    return dict(x=feats, b=[round(float(v), 6) for v in m.coef_[0]], sd=[float(f"{v:.7g}") for v in sd], b0=round(float(m.intercept_[0]), 6))


def ridge(a, y, w, feats=P.NEXT, pull=300):
    from sklearn.linear_model import Ridge
    X = a[feats].values.astype(float)
    mu, sd = X.mean(0), X.std(0) + 1e-6
    m = Ridge(pull).fit((X - mu) / sd, y, sample_weight=np.minimum(w, 900))
    return dict(x=feats, b=[round(float(v), 6) for v in m.coef_], mu=[float(f"{v:.7g}") for v in mu], sd=[float(f"{v:.7g}") for v in sd], b0=round(float(m.intercept_), 6))


def age_weight(a, t="t1", upto=LAST, base=None):
    """Birthdays are on file for every NBA man and for some of the rest, so one on file is itself a giveaway: age is learned only from men
    with one, each man who never made it standing for the men without: those of his season whom the model without age gave the same chance."""
    p, nba = P.chance(a, base or hazard(a, P.NBA, t, upto)), a.t1.notna()
    has, like = a.birthday.astype(float), np.digitize(p, [.002, .005, .01, .02, .05, .1, .2, .4])
    cov, theirs = has.where(~nba).groupby([a.y, like]).transform("mean"), has.where(nba).groupby(a.y).transform("mean")
    return np.where(~a.birthday, 0, np.where(nba, 1 / theirs, 1 / cov.clip(lower=.05)))


def pros(a):
    """The NBA chances at one day of the season: without a birthday, with one, and what pulls both in."""
    from sklearn.linear_model import LogisticRegression
    out = {}
    for k, t in (("any", "t1"), ("reg", "t1000")):
        old, upper = [], k == "reg"                        # juniors' and seniors' own terms: for lasting only, where they won at every day
        for y in range(2017, LAST - 1):                    # each season by the seasons before it: what was said, what came
            q = a[(a.y == y) & a.final.notna()]
            old.append(pd.DataFrame(dict(p=P.chance(q, hazard(a[a.y < y], P.NBA, t, y - 1), LAST - y), o=((q[t] - q.y) <= LAST - y) * 1, cg=q.cg, y=y)))
        old = pd.concat(old, ignore_index=True)
        fit = lambda d: [round(float(v), 6) for m in [LogisticRegression(C=.01).fit(P.pull_x(d.p, d.cg, upper), d.o)] for v in (m.intercept_[0], *m.coef_[0])]      # noqa: B023,E731
        said = pd.concat([pd.Series(P.pulled(q.p, fit(old[old.y != y]), q.cg), q.index) for y, q in old.groupby("y")])                  # each season by a pull that had not seen it
        base = hazard(a, P.NBA, t, LAST)
        w = age_weight(a, t, LAST, base)
        out[k] = dict(base=base, age=hazard(a[w > 0].reset_index(drop=True), P.NBA + ["age0"], t, LAST, w[w > 0]), pull=fit(old),
                      said=[[len(v), round(float(v.s.mean()), 4), round(float(v.o.mean()), 4)] for _, v in old.assign(s=said).groupby(pd.cut(said, [0, .01, .03, .1, .25, .5, .75, 1]))])
    return out


def one_cut(job):
    cut, work = job
    p = os.path.join(work, f"cut-{cut}.json")
    told = os.path.join(work, f"next-{cut}.pkl")
    if os.path.exists(p) and os.path.exists(told):
        return cut, json.load(open(p))
    pro, bio, got = outcomes(work), P.bios(PAST), {}
    for part in ("end", cut):                             # whole seasons, then the same seasons as they stood that day
        S, rows, start = {}, [], {}
        for s in PAST:
            start[s] = dict(S)
            x, S = P.lines(s, P.day(s, part), S)
            S = P.carry(s, S)
            rows.append(x)
        got[part] = (pd.concat(rows, ignore_index=True), start, S)
    full, start, end = got["end"]
    prior_full = {k: round(v, 3) for k, v in start[PAST[-1]].items()}
    ht = bio.assign(z=(bio.ht - 77) / 3.3).groupby("pos").z.mean().round(4).to_dict()
    a = P.table(got[cut][0], full, bio, ht).merge(pro, on="player_id", how="left")
    a = a[~(a.t1 <= a.y)].reset_index(drop=True)            # in the NBA before that college season: a wrong link
    whole = full[full.mins >= 50].merge(bio[["player_id", "y", "prtg"]], on=["player_id", "y"])[["player_id", "y", "prtg", "mins", "share"]]
    nxt = full[full.mins > 0].merge(bio[["player_id", "y", "prtg"]], on=["player_id", "y"]).assign(y=lambda d: d.y - 1)[["player_id", "y", "prtg", "mins"]].set_axis(["player_id", "y", "nxt", "nmin"], axis=1)
    a = a.merge(whole[["player_id", "y", "prtg", "share"]].set_axis(["player_id", "y", "final", "share_end"], axis=1), on=["player_id", "y"], how="left").merge(nxt, on=["player_id", "y"], how="left")
    out = dict(prior={k: round(v, 3) for k, v in got[cut][2].items()}, prior_full=prior_full, z_ht=ht, nba=pros(a))
    known = a[a.final.notna()]
    out["now"] = ridge(known, known.final, known.mins * 3)
    good, old = a[a.nxt.notna()], []                       # every man who came back, not only those who then played: a minute next season is a vote
    for y in range(2013, LAST + 1):                        # what was said of him each season, for the roster's fit: by men whose next season was over by then
        q, tr = a[a.y == y], good[good.y < y - (cut != "end")]
        if len(q) and len(tr) > 1500:
            old.append(q[["player_id", "y"]].assign(nx=P.line(q, ridge(tr, tr.nxt, tr.nmin))))
    pd.concat(old).to_pickle(told)
    out["next"] = ridge(good, good.nxt, good.nmin)
    q = a[a.share >= .4]
    out["starts"] = {str(c): sorted(int(round(1000 * v)) for v in P.line(q[q.cg == c], out["now"])) for c in (1, 2, 3, 4)}
    json.dump(out, open(p, "w"))
    return cut, out


def players(work):
    outcomes(work)
    with ProcessPoolExecutor(2) as ex:
        save("players", cuts=dict(ex.map(one_cut, [(c, work) for c in P.CUTS])))


# ---------- another league ----------
def as_of(d, cut, work, levels):
    """Pairs of seasons with the first one as it stood at a cut: his D1 box line so far, the rating he was on pace for, and every team as its men so far added up.
    (The site's own ratings are not kept by day.) d: data.pairs. levels: data.team_levels."""
    a, rows = pd.read_pickle(os.path.join(work, f"pace-{cut}.pkl")).assign(player_id=lambda x: x.player_id.astype(str)), []
    for s in PAST:
        g = D.logs(s)
        g = g[(g.non_d1 == 0) & (g["min"] > 0) & (g.date <= P.day(s, cut))].assign(use=lambda x: x.fga + .44 * x.fta + x.tov)
        t = g.groupby(["gid", "team_id"])[["use", "min"]].transform("sum")
        g = g.assign(on=g["min"] / (t["min"] / 5) * t.use)
        x = g.groupby("player_id")[["min", "pts", "reb", "ast", "fga", "fta", "fg3m", "fg3a", "use", "on"]].sum().assign(gp=g.groupby("player_id").size(), y=D.year(s))
        rows.append(x.reset_index())
    k = lambda y, i: pd.MultiIndex.from_arrays([y, i.astype(str)])                    # noqa: E731
    x, a = pd.concat(rows, ignore_index=True), a.assign(points=a.now.fillna(-3) * a.share)
    at = lambda t: t.set_index(k(t.y, t.player_id)).reindex(k(d.y, d.id)).reset_index(drop=True)        # noqa: E731
    b, n, strong = at(x), at(a), a.groupby(["y", a.team_id.astype(str)]).points.sum()
    look = lambda back: pd.Series(strong.reindex(k(lv.y - back, lv.team)).values, lv.index)      # noqa: E731
    lv = levels.rename(columns=dict(id="team"))[["y", "team", "conf"]]
    lv["now"], lv["was"] = look(0), look(1)
    for c in ("now", "was"):
        lv[c + "_c"] = lv.groupby(["y", "conf"])[c].transform("mean")
        lv[c] = lv[c].fillna(lv[c + "_c"] - 4)
    lv = lv.set_index(k(lv.y, lv.team))
    here, there = lv.reindex(k(d.y, d.team)).reset_index(drop=True), lv.reindex(k(d.y1, d.team1)).reset_index(drop=True)
    shots, use, big = b.fga + .44 * b.fta, 100 * b.use / b.on, (b["min"] > 150) & d.usg.notna()
    m = np.polyfit(use[big], d.usg[big].astype(float), 1)                               # our usage from the box score's
    d = d.assign(poss=d.poss * b["min"] / d.mins, mins=b["min"], share=100 * n.share, mpg=b["min"] / b.gp, ppg=b.pts / b.gp, rpg=b.reb / b.gp, apg=b.ast / b.gp, usg=m[0] * use + m[1], ts=50 * b.pts / shots.replace(0, np.nan), n_ts=shots,
                 fg3=100 * b.fg3m / b.fg3a.replace(0, np.nan), n_fg3=b.fg3a, prtg=n.now, net=here.now, conf_net=here.now_c, net_p1=there.was, conf_p1=there.was_c)
    return d[(d.mins >= 100) & d.prtg.notna() & d.conf_net.notna() & d.conf_p1.notna()].reset_index(drop=True)


def translate(work):
    """After classes, whose ratings so far it learns from. One fit a cut, on men's lines as they stood that day: a dozen games say less than a season."""
    data, model, ranges = study("translate", "data", "model", "ranges")
    every, levels, cuts = data.pairs(data.seasons()), data.team_levels(), {}
    every, levels["id"] = every.assign(id=every.id.astype(str), team=every.team.astype(str), team1=every.team1.astype(str)), levels.id.astype(str)
    whole = model.prep(every)
    for cut in P.CUTS:
        cuts[cut] = one_translate(model, ranges, whole[whole.mins >= 200].reset_index(drop=True) if cut == "end" else model.prep(as_of(every, cut, work, levels)))
    save("translate", cuts=cuts)


def one_translate(model, ranges, d):
    pr = model.fit(d, "prtg", ("A",))
    r, rd = pd.Series(model.rating(d, pr), d.index), lambda v: [float(f"{x:.5g}") for x in v]
    label = dict(mpg="Minutes a game", ppg="Points a game", rpg="Rebounds a game", apg="Assists a game", usg="Usage", ts="True shooting", fg3="3-point %", prtg="Player rating")
    out = {}
    for s in N.SHOW:
        p = ranges.fitall(d, s, r)
        out[s] = dict(label=label[s], sample=model.ALL[s], k=p["k"], w=p["w"], mu=rd(p["mu"]), b=rd(p["b_C"]), rng=rd(p["rng"]), floor=round(p["floor"], 4), q=rd(p["q"]), lim=ranges.LIM.get(s))
    return out | {"_rating": dict(k=pr["k"], w=pr["w"], mu=rd(pr["mu"]))}


# ---------- past teams ----------
def teams(work):
    pr = D.frame("cbcs", "data", "programs").astype(dict(team=str))
    pr = pr.assign(s=pd.to_numeric(pr.ncaa_seed)).sort_values("s", kind="stable").drop_duplicates(["season", "team"]).set_index(["season", "team"]).ncaa_result
    pr, out = pr.dropna().to_dict(), []
    for s in PAST:
        name, z = N.styles(s, N.roster(s)[0])
        out += [[s, t, name[t], pr.get((s, t)), [int(round(1000 * v)) for v in r]] for t, r in zip(z.index, z.fillna(0).values)]
    save("teams", rows=out)


# ---------- freshmen, most improved, the portal ----------
def lines_at(cut):
    """Every finished season as it stood that day: next_players.lines, each season's strengths starting from the one before."""
    S, rows = {}, []
    for s in PAST:
        x, S = P.lines(s, P.day(s, cut), S)
        S = P.carry(s, S)
        rows.append(x)
    return cut, pd.concat(rows, ignore_index=True)


def classes(work):
    tm, = study("translate", "model")
    tm.ALL["points"] = tm.ROLE["points"] = "mins"
    every = pd.concat([K.returned(s) for s in PAST[1:] if s != "2013-14"], ignore_index=True)       # the two seasons before that one are not on file
    past = every.assign(share=100 * every.share)                    # the study's code wants a percent
    rd = lambda v: [float(f"{x:.6g}") for x in v]                       # noqa: E731

    def lean(d, p, kind=None):
        ht = d.ht.astype(float).groupby(d.pos).mean().round(3).to_dict()
        return dict(k=p["k"], w=p["w"], mu=rd(p["mu"]), ht=ht, **({"b": rd(p["b_" + kind])} if kind else {}))

    def spring(d):
        """The three fits on one set of seasons: his rating, his points, and his rating without recruiting."""
        d = d[d.mins >= 1].reset_index(drop=True)
        a = tm.prep(d.assign(prtg=d.prtg.astype(float).fillna(-3), prtg1=d.prtg1.astype(float), prtg_b=d.prtg_b.astype(float)))
        one = tm.fit(a, "prtg", ("A",))
        two = tm.fit(a, "points", ("C",), r=pd.Series(tm.rating(a, one), a.index))
        b = d[(d.gap == 0) & (d.mins >= K.BEFORE) & d.rate.notna() & d.rate1.notna()].reset_index(drop=True)
        three = tm.fit(tm.prep(b.assign(prtg=b.rate, prtg1=b.rate1, prtg_b=b.rate_b)), "prtg", ("C",))
        return dict(rating=lean(d, one), points=lean(d, two, "C"), rate=lean(b, three, "C"))

    final, said = spring(past), []
    for y in range(2015, LAST + 1):                                 # what was expected each spring, by the springs before
        tr, te = past[past.y1 < y], every[every.y1 == y]
        if len(tr) >= 1500 and len(te):
            m = spring(tr)
            r, _ = K.pulled(te.assign(prtg=te.prtg.astype(float).fillna(-3)), m["rating"], "prtg", "poss")
            said.append(te.assign(spring=K.expected(te, m["points"], "points", "mins", r), want=K.expected(te, m["rate"], "rate", "poss")))
    said = pd.concat(said, ignore_index=True)
    end = pd.concat([K.season_lines(s) for s in PAST], ignore_index=True)
    first, pro, bio, cuts, checks = end.groupby("id").y.min(), outcomes(work).set_index("player_id").t1, P.bios(PAST), {}, {}
    with ProcessPoolExecutor(2) as ex:
        got = list(ex.map(lines_at, P.CUTS))
    for cut, x in got:
        a = K.pace_table(x, bio, D.frozen("players")["cuts"][cut]["z_ht"])
        a = a[~(a.player_id.map(pro) <= a.y)].merge(end[["id", "y", "rate"]].rename(columns=dict(id="player_id")), on=["player_id", "y"])
        a = a[a.rate.notna()].reset_index(drop=True)
        fit = lambda t: ridge(t, t.rate, 3 * t.mins, K.PACE, 100)              # noqa: E731
        a["now"] = np.nan
        for y in sorted(a.y.unique()):                              # each season by the ones before it, the first few by all the others
            i = a.y == y
            a.loc[i, "now"] = P.line(a[i], fit(a[a.y < y] if y >= 2015 else a[~i]))
        a[["player_id", "y", "now", "mins", "share", "team_id", "str_"]].to_pickle(os.path.join(work, f"pace-{cut}.pkl"))         # what roster learns from
        q = said.merge(a[["player_id", "y", "now", "share"]].set_axis(["id", "y1", "now", "part"], axis=1), on=["id", "y1"], how="left")
        v = q[q.move == 1].reset_index(drop=True)
        X = K.finish_x(v.now, v.part, v.spring)
        w = lambda i: np.linalg.lstsq(X[i], v.points1[i].values, rcond=None)[0]                    # noqa: E731
        v["pace"] = np.nan
        for y in range(2017, LAST + 1):
            v.loc[v.y1 == y, "pace"] = X[v.y1 == y] @ w(v.y1 < y)
        i = (q.gap == 0) & (q.mins >= K.BEFORE) & (q.part >= K.REGULAR) & q.now.notna() & q.want.notna() & q.rate1.notna()        # a gain so far over what was expected, against the gain he ended on: most improved
        cool = lambda y: np.polyfit((q.now - q.want)[i & (q.y1 < y)].astype(float), (q.rate1 - q.want)[i & (q.y1 < y)].astype(float), 1)        # noqa: B023,E731
        q["gain"] = np.nan
        for y in range(2017, LAST + 1):
            q.loc[q.y1 == y, "gain"] = np.polyval(cool(y), (q.now - q.want)[q.y1 == y].astype(float))
        m = fit(a)
        cuts[cut] = dict(pace={k: m[k] for k in ("b", "mu", "sd", "b0")}, finish=rd(w(v.y1 <= LAST)), gain=rd(cool(LAST + 1)[::-1]))
        checks[cut] = held(a.merge(end[["id", "y", "cls", "value"]].rename(columns=dict(id="player_id")), on=["player_id", "y"], suffixes=("_", "")), q, v, first)
        print(cut, checks[cut], cuts[cut]["finish"], flush=True)
    save("classes", cuts=cuts, checks=checks, **final)


def freshmen(work):
    """public/cbb/next/freshmen-past.json.gz, the Risers page's finished classes: every man in his first season on file whom the NCAA lists as a freshman, by
    Savant value. 2009-10 has no season before it."""
    end = pd.concat([K.season_lines(s) for s in D.SEASONS], ignore_index=True)
    end["value"], end["recruit_rank"] = end.value.fillna(0), end.recruit_rank.astype(float).fillna(end.id.map(RANKED))
    top = end.sort_values(["value", "y"], kind="stable").groupby("id").last()[["season", "value"]]
    first, pro, out = end.groupby("id").y.min(), set(outcomes(work, D.NOW).query("t1 == t1").player_id), {}
    for s in PAST[1:]:
        v = end[(end.season == s) & (end.cls == "Fr") & (end.id.map(first) == end.y)].sort_values("id")
        v = v.assign(k=v.value.rank(ascending=False, method="first").astype(int), best=v.id.map(top.value), when=v.id.map(top.season))
        v["bk"] = v.best.rank(ascending=False, method="first").astype(int)
        out[s] = dict(of=len(v), players=[
            [r.id, r.team, None if pd.isna(r.recruit_rank) else int(r.recruit_rank), r.k, D.num(r.value), D.num(r.prtg), K.whole(100 * r.share), None, r.bk, D.num(r.best), r.when, int(r.id in pro)]
            for r in v[(v.k <= 100) | (v.recruit_rank <= 100) | (v.bk <= 50)].sort_values("k").itertuples()])
    with open(os.path.join(F.PUBLIC, "cbb", "next", "freshmen-past.json.gz"), "wb") as f:
        f.write(D.pack(dict(cols=K.FRESH, classes=out)))


def held(a, q, v, first):
    """What each list was worth at a cut, 2017-18 on, by weights that had not seen the season: against the same list at the end."""
    same = lambda d, x, y, n: round(float(np.mean([len(set(g.nlargest(n, x).index) & set(g.nlargest(n, y).index)) / n for _, g in d.groupby("season")])), 3)      # noqa: E731
    a = a[a.y >= 2017]
    f = a[(a.cls == "Fr") & (a.player_id.map(first) == a.y)].assign(value=lambda d: d.value.fillna(0), so_far=lambda d: d.now * d.share)
    i = q[(q.y1 >= 2017) & (q.gap == 0) & (q.mins >= K.BEFORE) & q.rate.notna() & q.rate1.notna()].assign(season=lambda d: d.season1, end=lambda d: d.rate1 - d.want)
    i = i[(i.part >= K.REGULAR) & i.now.notna()]
    c = v[v.y1 >= 2017].groupby(["season1", "team1"])[["pace", "points1", "spring"]].sum().reset_index().rename(columns=dict(season1="season"))
    k = a[a.mins >= 150]
    return dict(pace_r=round(float(k.now.corr(k.rate)), 3), pace_off=round(float((k.now - k.rate).mean()), 3), fresh_top25=same(f, "so_far", "value", 25), improved_top25=same(i, "gain", "end", 25),
                improved_said=round(float(pd.concat([g.nlargest(25, "gain") for _, g in i.groupby("season")]).gain.mean()), 2), improved_was=round(float(pd.concat([g.nlargest(25, "gain") for _, g in i.groupby("season")]).end.mean()), 2),
                portal_r=round(float(c.pace.corr(c.points1)), 3), portal_top10=same(c, "pace", "points1", 10), portal_spring_top10=same(c, "spring", "points1", 10))


# ---------- the roster builder ----------
def roster(work):
    base, walk, marginal = study("roster", "base", "walk", "marginal")
    every = []
    for s in PAST:
        mv = D.frame("cbcs", "data", "roster_moves", s).astype(dict(team=str, player=str)).drop_duplicates(["team", "player"])[["team", "player", "source"]]
        d = K.season_lines(s).merge(D.players(s)[["id", "name"]], on="id").merge(mv.rename(columns=dict(player="id")), on=["team", "id"], how="left")
        every.append(d.rename(columns=dict(share="sh", recruit_rank="rr", conf="tconf")).assign(ci=d.cls.map(P.CLASS), start=0., g=0., tg=0.))
    every, rd = pd.concat(every, ignore_index=True), lambda v: [float(f"{x:.6g}") for x in v]        # noqa: E731
    years, cuts, checks, fits = list(range(2016, LAST + 1)), {}, {}, {}
    for cut in P.CUTS:
        a = pd.read_pickle(os.path.join(work, f"pace-{cut}.pkl")).rename(columns=dict(player_id="id", mins="dmins", share="dshare", str_="ms"))
        a = a.merge(pd.read_pickle(os.path.join(work, f"next-{cut}.pkl")).rename(columns=dict(player_id="id")), on=["id", "y"], how="left")
        N_ = every.merge(a.drop(columns=["team_id", "ms"]).assign(dgp=0.), on=["id", "y"], how="left").merge(a.groupby(["y", "team_id"]).ms.first().rename_axis(["y", "team"]).reset_index(), on=["y", "team"], how="left")
        kind = "full" if cut == "end" else "dec"
        for m in (base, walk, marginal):
            m.people, m.W = (lambda: N_.copy()), work + f"/roster-{cut}-"               # noqa: B023
        marginal._N.cache_clear()
        men, teams_ = base.men(kind)
        have = [y for y in sorted(men.y.unique()) if y - 1 in set(men.y)]
        with contextlib.redirect_stdout(io.StringIO()):
            O, Q = walk.walk(kind)                                    # each season by the seasons before it
            parts, one = marginal.build(kind, years)
        tr = men[men.y.isin(have)].reset_index(drop=True)
        M = base.fit(tr, teams_)
        fill, q80 = marginal.filler(tr, M), lambda e: e.quantile([.1, .9]).round(2).tolist()
        wide = lambda lo, hi: q80((parts.net - parts.only_ret)[parts.open.between(lo, hi)])        # noqa: B023,E731
        spots = [q80(parts.net - parts.full), *[wide(0, 3)] * 3, *[wide(4, 5)] * 2, *[wide(6, 7)] * 2, *[wide(8, 10)] * 3]        # by open spots: how far teams landed from what their returners alone said
        T = O[(O.known == 1) & (O.gap == 0) & (O.n0 >= 50) & (O.c <= 3) & O.y.isin(years)].copy()                     # next season, whoever came back: the Next tab's number and its band
        T["stay"] = 0.
        for y, M_ in pd.read_pickle(marginal.W + f"fits_{kind}.pkl").items():
            i = T.index[T.y == y]
            T.loc[i, "stay"] = base.score(T.loc[i].assign(move=0, p1=T.loc[i, "o1"], cp=T.loc[i, "oc"]), M_)[0]
        off_ = T.r1.astype(float).fillna(-3) - T.stay
        band = [q80(off_[np.digitize(T.s0, P.SHARE_BINS) == b]) for b in range(3)]
        moved = marginal.changes(O, parts.groupby("y").fb.first().to_dict())
        change = marginal.spread(moved)                       # how far off adding a man, or several, has been
        pd.to_pickle(dict(people=N_, teams=Q, men=O, parts=parts, one=one, changes=moved, next=T), os.path.join(work, f"roster-{cut}.pkl"))         # what research/cbb-next/roster/redo.py scores and past.py publishes
        O = O[O.y.isin(years) & (O.sh >= .35)].assign(p=lambda x: x.r * x.sh)
        O["kind"] = np.where(O.known == 0, np.where(O.cc == 1, "freshman", "other new"), np.where(O.move == 1, "transfer", "returner"))
        off = (O.r1.astype(float).fillna(-3) * O.sh1 - O.p).groupby(O.kind)
        cuts[cut] = dict(mu=rd(M["mu"]), br=rd(M["br"]), bm=rd(M["bm"]), bt=rd(M["bt"]), fill=dict(n=marginal.FILL, r=rd(fill[:, 0]), z=rd(fill[:, 1])),
                         range=spots, change=change, band=band, next_miss=round(float(off_.abs().mean()), 3),
                         man_range={k: off.quantile([.1, .9])[k].round(1).tolist() for k in ("returner", "transfer", "freshman")})
        q, miss = Q[Q.y.isin(years)], lambda c: round(float((q[c] - q.net).abs().mean()), 2)          # noqa: B023,E731
        checks[cut] = dict(teams=len(q), miss=miss("pred"), highest=round(float(q.pred.max()), 1), last_season_pulled=miss("mean1"), r=round(float(q.pred.corr(q.net)), 3))
        fits[cut] = (men, teams_, have)
        print(cut, checks[cut], cuts[cut]["range"][0], cuts[cut]["man_range"], flush=True)
    pd.to_pickle(fits, os.path.join(work, "roster-tables.pkl"))
    save("roster", cuts=cuts, checks=checks)


# ---------- real shooting ----------
def shooters(work):
    """The study's own steps on the committed files: base.py (a row a man a date) and freeze.py (the fit)."""
    import runpy
    path, was = os.path.join(STUDY, "shooting"), os.getcwd()
    study("shooting")                                                 # its tables, from the committed files
    os.environ["CBB_SHOOTING"] = work + "/shooting-"
    sys.path.insert(0, path)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            for f in ("base", "freeze"):
                for m in ("base", "real"):
                    sys.modules.pop(m, None)
                runpy.run_path(os.path.join(path, f + ".py"), run_name="__main__")
    finally:
        sys.path.remove(path)
        os.chdir(was)
    d = json.load(open(work + "/shooting-coefs.json"))
    d.pop("trained_on")
    save("shooters", **d)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("season", nargs="?", default=D.NOW)
    ap.add_argument("--work", required=True)
    ap.add_argument("--only", nargs="*", default=["march", "games", "players", "teams", "classes", "freshmen", "roster", "translate", "shooters"])
    o = ap.parse_args()
    if o.season != D.NOW:
        raise SystemExit(f"next: config.CURRENT is {D.NOW}. Set CBB_SEASON={o.season} to freeze for another season")
    os.makedirs(o.work, exist_ok=True)
    for k in o.only:
        print("==", k, flush=True)
        globals()[k](o.work)
