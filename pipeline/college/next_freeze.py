"""
next_freeze.py: everything CBB Savant's "next" pages learned from finished seasons, fitted once and saved in seed/next/, so that the
nightly run (next_refresh.py) fits nothing. Run it once a year, when the new season is config.CURRENT, and commit the folder:

    python3 next_freeze.py [S] --work DIR [--only march games players translate teams classes]       about eight minutes, resumable

  march      2015-16 on: how far a Dec 29 rating is off and drifts, home court, one game's luck; the committee's habits (every
             tournament on file); last season's league tournaments
  games      what each event is worth (2009-10 to 2020-21), how much of a man's last five games to believe, the best games so far
  players    the NBA chances (minutes in NBA games through last season), next season's rating, and past seasons' ratings by class, each at
             the days of next_players.CUTS. The pull on the chances and the bands come from seasons the weights had not seen
  translate  2009-10 on: what became of men who changed schools
  teams      every past team on what a twin is judged by
  classes    the rating a man is on pace for, at the same four days; what was expected of a man who came back or moved, 2009-10 on

classes reads the players part, so remake it after that one. The fitting is the studies' own code (research/cbb-next), run on the committed files, so what was tested is what is saved; players is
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
            return pd.concat([D.logs(s) for s in ss], ignore_index=True)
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
def morning(job):
    """{team: points better than average} on a season's Dec 29, from what was known that morning."""
    s, work = job
    p = os.path.join(work, f"morning-{s}.json")
    if not os.path.exists(p):
        r, _, lt = F.Season(s).morning(f"{s[:4]}-12-29")
        json.dump((r.net * lt / 100).to_dict(), open(p, "w"))
    return s, json.load(open(p))


def march(work):
    with ProcessPoolExecutor(2) as ex:
        st = dict(ex.map(morning, [(s, work) for s in PAST if s >= F.FIRST]))
    X = []
    for s, n in st.items():
        g = D.games(s)
        g = g[(g.date >= f"{s[:4]}-12-29") & g.home.isin(n) & g.away.isin(n)]
        X.append(pd.DataFrame(dict(T=s, h=g.home, a=g.away, lead=(g.date - pd.Timestamp(f"{s[:4]}-12-29")).dt.days, y=g.m, D=g.home.map(n) - g.away.map(n), site=1. - g.neutral,
                                   same=(g.hc == g.ac) * 1, hc=g.hc, ac=g.ac)))
    sim, = study("march", "sim")
    f = pd.concat([sim.season(s) for s in PAST if s != "2019-20"], ignore_index=True)         # no tournament in 2020
    sim.allseasons = lambda: f
    p = sim.params(D.NOW, pd.concat(X, ignore_index=True))
    # changed: leagues whose tournament is not last season's (30: a new membership), so the usual byes are used. Look again each fall
    save("march", P={k: v for k, v in p.items() if k not in ("seasons", "tv")}, plans=sim.formats(PAST[-1]), changed=["30"], mornings=sorted(st))


# ---------- single games ----------
def games(work):
    base, score = study("games", "base", "score")
    B, T = (pd.concat(x, ignore_index=True) for x in zip(*[base.season(s) for s in PAST]))
    score.load, score.W, score.HERE = (lambda: (B, T)), work + "/", work + "/"
    with contextlib.redirect_stdout(io.StringIO()):
        score.main()
    w = json.load(open(os.path.join(work, "weights.json")))
    fz = dict(value=w["value"], oO=w["oO"], site=w["site"], fit=w["fit"], last5={}, all=[], march=[], scored=0)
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
    save("games", **fz)


# ---------- players ----------
def outcomes(work):
    """{college player: the first season he had played one NBA minute, and 1,000}, regular seasons through last season's."""
    t = D.load(os.path.join(F.PUBLIC, "dataroom", "parquet.json.gz"))["tables"]["nba.player_games"]["seasons"]
    got = []
    for s in t:
        if not PAST[0] <= s <= PAST[-1]:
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


def age_weight(a):
    """Ages are on file for every NBA man and for some of the rest, so an age on file is itself a giveaway: age is learned only from men
    with one, each man who never made it standing for the men like him without."""
    nba = a.t1.notna()
    cell = [a.y, a.cg, pd.cut(a.mins, [0, 300, 800, 9999]).cat.codes, a.rr.notna()]
    cov = a.age.notna().astype(float).where(~nba).groupby(cell).transform("mean")
    return np.where(a.age.isna(), 0, np.where(nba, 1, 1 / cov.clip(lower=.05)))


def one_cut(job):
    from sklearn.linear_model import LogisticRegression
    cut, work = job
    p = os.path.join(work, f"cut-{cut}.json")
    if os.path.exists(p):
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
    nxt = whole.assign(y=whole.y - 1)[["player_id", "y", "prtg", "mins"]].set_axis(["player_id", "y", "nxt", "nmin"], axis=1)
    a = a.merge(whole[["player_id", "y", "prtg", "share"]].set_axis(["player_id", "y", "final", "share_end"], axis=1), on=["player_id", "y"], how="left").merge(nxt, on=["player_id", "y"], how="left")
    out, wa = dict(prior={k: round(v, 3) for k, v in got[cut][2].items()}, prior_full=prior_full, z_ht=ht, nba={}), age_weight(a)
    for k, t in (("any", "t1"), ("reg", "t1000")):
        old = []
        for y in range(2017, LAST - 1):                    # each season by the seasons before it: what was said, what came
            q = a[(a.y == y) & a.final.notna()]
            old.append(pd.DataFrame(dict(p=P.chance(q, hazard(a[a.y < y], P.NBA, t, y - 1), LAST - y), o=((q[t] - q.y) <= LAST - y) * 1, fr=(q.cg == 1) * 1., y=y)))
        old = pd.concat(old)
        m = LogisticRegression(C=.01).fit(P.pull_x(old.p, old.fr.values), old.o)
        pull = [round(float(v), 6) for v in (m.intercept_[0], *m.coef_[0])]
        said = P.pulled(old.p, pull, old.fr.values)
        out["nba"][k] = dict(base=hazard(a, P.NBA, t, LAST), age=hazard(a[wa > 0].reset_index(drop=True), P.NBA + ["age0"], t, LAST, wa[wa > 0]), pull=pull,
                             said=[[len(v), round(float(v.s.mean()), 4), round(float(v.o.mean()), 4)] for _, v in old.assign(s=said).groupby(pd.cut(said, [0, .01, .03, .1, .25, .5, 1]))])
    known = a[a.final.notna()]
    out["now"] = ridge(known, known.final, known.mins * 3)
    good, miss = a[a.nxt.notna() & (a.nmin >= 300) & a.share_end.notna()], []
    for y in range(2017, LAST):
        q, tr = good[good.y == y], good[good.y < y]
        miss.append(pd.DataFrame(dict(e=q.nxt - P.line(q, ridge(tr, tr.nxt, tr.nmin)), b=np.digitize(q.share_end, P.SHARE_BINS))))
    out["next"], miss = ridge(good, good.nxt, good.nmin), pd.concat(miss)
    out["band"] = [np.quantile(miss.e[miss.b == b], [.1, .9]).round(2).tolist() for b in range(3)]
    out["miss"] = round(float(miss.e.abs().mean()), 3)
    q = a[a.share >= .4]
    out["starts"] = {str(c): sorted(int(round(1000 * v)) for v in P.line(q[q.cg == c], out["now"])) for c in (1, 2, 3, 4)}
    json.dump(out, open(p, "w"))
    return cut, out


def players(work):
    outcomes(work)
    with ProcessPoolExecutor(2) as ex:
        save("players", cuts=dict(ex.map(one_cut, [(c, work) for c in P.CUTS])))


# ---------- another league ----------
def translate(work):
    data, model, ranges = study("translate", "data", "model", "ranges")
    a = data.seasons()
    data.pairs(a).to_pickle(os.path.join(work, "D.pkl"))
    model.OUT = work + "/"
    d = model.load()
    pr = model.fit(d, "prtg", ("A",))
    r, rd = pd.Series(model.rating(d, pr), d.index), lambda v: [float(f"{x:.5g}") for x in v]
    label = dict(mpg="Minutes a game", ppg="Points a game", rpg="Rebounds a game", apg="Assists a game", usg="Usage", ts="True shooting", fg3="3-point %", prtg="Player rating")
    out = {}
    for s in N.SHOW:
        p = ranges.fitall(d, s, r)
        out[s] = dict(label=label[s], sample=model.ALL[s], k=p["k"], w=p["w"], mu=rd(p["mu"]), b=rd(p["b_C"]), rng=rd(p["rng"]), floor=round(p["floor"], 4), q=rd(p["q"]), lim=ranges.LIM.get(s))
    out["_rating"] = dict(k=pr["k"], w=pr["w"], mu=rd(pr["mu"]))
    save("translate", stats=out)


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
        q = said.merge(a[["player_id", "y", "now", "share"]].set_axis(["id", "y1", "now", "part"], axis=1), on=["id", "y1"], how="left")
        v = q[q.move == 1].reset_index(drop=True)
        X = K.finish_x(v.now, v.part, v.spring)
        w = lambda i: np.linalg.lstsq(X[i], v.points1[i].values, rcond=None)[0]                    # noqa: E731
        v["pace"] = np.nan
        for y in range(2017, LAST + 1):
            v.loc[v.y1 == y, "pace"] = X[v.y1 == y] @ w(v.y1 < y)
        m = fit(a)
        cuts[cut] = dict(pace={k: m[k] for k in ("b", "mu", "sd", "b0")}, finish=rd(w(v.y1 <= LAST)))
        checks[cut] = held(a.merge(end[["id", "y", "cls", "value"]].rename(columns=dict(id="player_id")), on=["player_id", "y"], suffixes=("_", "")), q, v, first)
        print(cut, checks[cut], cuts[cut]["finish"], flush=True)
    save("classes", cuts=cuts, checks=checks, **final)


def held(a, q, v, first):
    """What each list was worth at a cut, 2017-18 on, by weights that had not seen the season: against the same list at the end."""
    same = lambda d, x, y, n: round(float(np.mean([len(set(g.nlargest(n, x).index) & set(g.nlargest(n, y).index)) / n for _, g in d.groupby("season")])), 3)      # noqa: E731
    a = a[a.y >= 2017]
    f = a[(a.cls == "Fr") & (a.player_id.map(first) == a.y)].assign(value=lambda d: d.value.fillna(0), so_far=lambda d: d.now * d.share)
    i = q[(q.y1 >= 2017) & (q.gap == 0) & (q.mins >= K.BEFORE) & q.rate.notna() & q.rate1.notna()].assign(season=lambda d: d.season1, gain=lambda d: d.now - d.want, end=lambda d: d.rate1 - d.want)
    i = i[(i.part >= K.REGULAR) & i.now.notna()]
    c = v[v.y1 >= 2017].groupby(["season1", "team1"])[["pace", "points1", "spring"]].sum().reset_index().rename(columns=dict(season1="season"))
    k = a[a.mins >= 150]
    return dict(pace_r=round(float(k.now.corr(k.rate)), 3), pace_off=round(float((k.now - k.rate).mean()), 3), fresh_top25=same(f, "so_far", "value", 25), improved_top25=same(i, "gain", "end", 25),
                improved_said=round(float(pd.concat([g.nlargest(25, "gain") for _, g in i.groupby("season")]).gain.mean()), 2), improved_was=round(float(pd.concat([g.nlargest(25, "gain") for _, g in i.groupby("season")]).end.mean()), 2),
                portal_r=round(float(c.pace.corr(c.points1)), 3), portal_top10=same(c, "pace", "points1", 10), portal_spring_top10=same(c, "spring", "points1", 10))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("season", nargs="?", default=D.NOW)
    ap.add_argument("--work", required=True)
    ap.add_argument("--only", nargs="*", default=["march", "games", "players", "translate", "teams", "classes"])
    o = ap.parse_args()
    if o.season != D.NOW:
        raise SystemExit(f"next: config.CURRENT is {D.NOW}. Set CBB_SEASON={o.season} to freeze for another season")
    os.makedirs(o.work, exist_ok=True)
    for k in o.only:
        print("==", k, flush=True)
        globals()[k](o.work)
