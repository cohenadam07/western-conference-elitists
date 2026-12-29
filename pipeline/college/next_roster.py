"""
next_roster.py: what CBB Savant's roster builder needs to say how good a team would be next season with the men a reader picks (the
roster file). The study and its tests: research/cbb-next/roster/RESULTS.md; the browser's sum is project.mjs beside it.

Three lines, fitted on finished seasons by the study's own code (next_freeze.py) and frozen in seed/next/roster.json.gz: the rating a
man will have, from his last two seasons, class, size, ranking and where he goes; his claim on the minutes; and the team, its men
added up, its program's past and its margins so far. His rating is the average of that and what next_players says of him, which beats
either, and it is the one the Next tab shows (men, below). A man's two scores are straight lines in his new school's and league's strength, so the file
holds each man once as a man who stays and once as a man who moves, and the browser does the rest. A season's lines so far mean less in
December than in March: the fits are frozen at next_players.CUTS and every number is weighted between two of them by the date.
"""
import functools

import numpy as np
import pandas as pd

import next_classes as K
import next_data as D
import next_players as P
from next_data import num

LEAST = 20                                  # minutes this season before a man is on the list
CAP, PULL, OLD = .95, 100., .5              # the most minutes a man can have; how hard, and how much the season before last counts
HT = {"Guard": 74., "Wing": 77., "Forward": 80., "Center": 82.}
SURE = .9                                   # the builder opens without men this likely to play in the NBA: since 2022-23, few were back
KNOWN = ["stay_r", "stay_z", "move_r", "move_rp", "move_z", "move_zp"]


# ---------- the study's columns (research/cbb-next/roster/base.py: who, pull, xr, xm) ----------
def score(m, M):
    """(the rating he will have, his claim on the minutes). m: a row a man; M: the frozen numbers."""
    f = lambda c: m[c].values.astype(float)                                       # noqa: E731
    one, k, cc, rec, p, cp, tall = np.ones(len(m)), f("known"), f("cc"), f("rec"), f("p1") / 10, f("cp") / 10, (f("ht") - 77) / 3
    guard, big = (m.pos == "Guard").values * 1., m.pos.isin(["Forward", "Center"]).values * 1.
    usual = np.column_stack([one, guard, big, tall, cc <= 2, cc == 3, rec, f("o1") / 10]).astype(float) @ np.array(M["mu"])
    n, nb = f("n0"), f("nb") * OLD
    s = k * (n * f("r0") + nb * f("rb") + PULL * usual) / (n + nb + PULL)
    new, mv, jump, share = 1 - k, f("move"), (f("p1") - f("o1")) / 10 * f("move"), f("s0")
    fr, abroad, star = new * (cc == 1), new * (m.source == "intl").values, np.maximum(rec - 2.6, 0)
    X = [k, s, k * (cc == 2), k * (cc == 3), k * (cc >= 5), s * (cc == 2), k * rec, k * rec * (cc == 2), k * share, 0 * k, mv, mv * s, jump, jump * s, k * p, k * cp, k * tall,
         new, fr, fr * rec, fr * star, new * p, new * cp, fr * rec * p, abroad, new * tall, (new - fr) * rec]
    r = np.column_stack(X).astype(float) @ np.array(M["br"])
    odds = lambda v: np.log((v + .02) / (1.02 - v))                               # noqa: E731
    a = odds(share) * k
    Z = [k, a, k * share, k * odds(f("sb")), k * r, new * r, mv, mv * a, mv * r, jump, jump * a, k * (cc == 2), k * (cc == 3), k * (cc >= 5), k * rec, 0 * k, k * p,
         fr * rec, fr * star, new * p, fr, abroad, new * tall, (new - fr) * rec]
    return r, np.column_stack(Z).astype(float) @ np.array(M["bm"])


def signee(M):
    """{kind of newcomer: his two scores as [usual, team, league, ranking, ranking x team, a top-50 ranking]}"""
    kinds, at = dict(fr=(1, "hs"), juco=(3, "juco"), intl=(3, "intl")), dict(o1=-6., known=0, move=0, ht=77., pos="Wing", n0=0., nb=0., r0=0., rb=0., s0=0., sb=0.)
    out = {}
    for t, (cc, src) in kinds.items():
        q = pd.DataFrame([dict(at, cc=cc, source=src, p1=a, cp=b, rec=c) for a, b, c in ((0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 1), (10, 0, 1), (0, 0, 4))])
        o, p, c, x, xp, top = np.array(score(q, M))[:, :].T
        out[t] = {n: [round(float(v[i]), 5) + 0. for v in (o, p - o, c - o, x - o, xp - p - x + o, (top - o - 4 * (x - o)) / 1.4)] for i, n in enumerate("rz")}
    return out


# ---------- this season's men, at one cut ----------
def lines(season, cut, a):
    """One row a man who has played: his rating (r0), minutes (n0) and share (s0) this season, and last season's. a: next_classes.so_far's table."""
    now, last = K.season_lines(season).set_index("id"), D.before(season)
    d = now[["team", "pos", "cls", "conf", "net"]].assign(ht=pd.to_numeric(now.ht).fillna(now.pos.map(HT)).fillna(77.), c=now.cls.map(P.CLASS), rec=np.log(700 / pd.to_numeric(now.recruit_rank).clip(1, 700)).fillna(0.))
    if cut == "end":                                                              # a finished season: his rating as his page has it
        d["r0"], d["n0"], d["s0"] = now.prtg.astype(float), now.mins, now.share
    else:
        d["r0"], d["n0"], d["s0"] = a.now, a.mins, a.share
    d = d.assign(r0=d.r0.fillna(-3.), n0=d.n0.fillna(0.), s0=d.s0.fillna(0.))
    old = K.season_lines(last)
    old = old[old.mins > 0].set_index("id")
    d["rb"], d["nb"] = old.prtg.astype(float).reindex(d.index).fillna(0.), old.mins.reindex(d.index).fillna(0.)
    d["sb"] = np.where(d.nb > 0, old.share.clip(upper=1).reindex(d.index), d.s0.clip(upper=1))
    d["ms"] = 0. if cut == "end" else d.team.map(a.groupby("team_id").str_.first())       # his team by its margins so far
    return d


def programs(season, d, cut, M):
    """One row a team: its strength now (p1), its league's (cp) and what its past alone says of next season (base)."""
    d = d.sort_index()
    t = pd.DataFrame(dict(ms=d.groupby("team").ms.first(), p1=d.groupby("team").net.first().astype(float) if cut == "end" else (d.r0 * d.s0).groupby(d.team).sum(), conf=d.groupby("team").conf.first()))
    net = [dict(zip(D.teams(s).id, D.teams(s).net.astype(float))) if s in D.SEASONS else {} for s in (D.before(season), D.before(season, 2))]
    p2 = pd.Series([net[0].get(i, np.nan) for i in t.index], t.index).fillna(t.p1)
    p3 = pd.Series([net[1].get(i, np.nan) for i in t.index], t.index).fillna(p2)
    t["cp"] = t.groupby("conf").p1.transform("mean")
    t["p1"], t["cp"] = t.p1.round(3), t.cp.round(3)
    b = M["bt"]                                                                   # usual, the men, star freshmen, other newcomers, then the program: p1, p2, p3, cp, a new coach, new to D1, its margins
    return t.assign(base=b[0] + t.p1 * b[4] + p2 * b[5] + p3 * b[6] + t.cp * b[7] + t.ms.fillna(t.p1) * b[10])


def at_cut(season, cut, a):
    """{what the browser needs} by one cut's numbers, unrounded."""
    M = D.frozen("roster")["cuts"][cut]
    d = lines(season, cut, a)
    t = programs(season, d, cut, M)
    d = d[d.n0 >= LEAST].assign(known=1, source="returning", s0=lambda x: x.s0.clip(upper=1), cc=lambda x: (x.c + 1).clip(2, 5))
    d["p1"], d["cp"] = d.team.map(t.p1), d.team.map(t.cp)
    d["o1"] = d.p1
    at = lambda p, c: np.array(score(d.assign(move=1, p1=p, cp=c), M))            # noqa: E731
    stay, zero, team, league = np.array(score(d.assign(move=0), M)), at(0., 0.), at(10., 0.), at(0., 10.)
    men = pd.DataFrame(np.column_stack([stay[0], stay[1], zero[0], team[0] - zero[0], zero[1], team[1] - zero[1]]), d.index, KNOWN)
    return dict(b=M["bt"][1], star=M["bt"][2] / M["bt"][1], conf=(league - zero)[:, 0].tolist(), fill=M["fill"], range=M["range"], signee=signee(M), man_range=M["man_range"], change=M["change"], band=M["band"], most=D.frozen("roster")["checks"][cut]["highest"],
                teams=t[["base", "p1", "cp"]], men=men), d[["team", "cls"]]


def project(d, team, ids):
    """The browser's sum (project.mjs) for a team and men on file. -> its rating next season"""
    T, ids, f = d["teams"][team], list(ids), d["fill"]
    spot = [float(np.dot(f[k], (1, T["p"], T["c"], max(T["p"] - 10, 0)))) for k in "rz"]       # an open spot: the kind of man a team like this gets
    p, c, n = T["p"] / 10, T["c"] / 10, max(f["n"] - len(ids), 0)
    q = [d["men"][i] for i in ids]
    r = np.array([x[2] if x[0] == team else x[4] + x[5] * p + d["conf"][0] * c for x in q] + [spot[0]] * n)
    z = np.array([x[3] if x[0] == team else x[6] + x[7] * p + d["conf"][1] * c for x in q] + [spot[1]] * n)
    lo, hi = -40., 40.
    for _ in range(60):
        a = (lo + hi) / 2
        lo, hi = (a, hi) if (d["cap"] / (1 + np.exp(-(z + a)))).sum() < 5 else (lo, a)
    return T["b"] + d["b"] * float((d["cap"] / (1 + np.exp(-(z + a))) * r).sum())


def blend(got, k):
    """Lists and dictionaries of numbers, weighted; a man or team one cut lacks has the other's."""
    x = [(g, w) for g, w in got if g is not None]
    if isinstance(x[0][0], dict):
        return {i: blend([(g[i], w) for g, w in x], k) for i in x[0][0]}
    if isinstance(x[0][0], list):
        return [blend([(g[i], w) for g, w in x], k) for i in range(len(x[0][0]))]
    if isinstance(x[0][0], pd.DataFrame):
        n = sum(pd.DataFrame(w, g.index, g.columns).reindex(x[-1][0].index.union(x[0][0].index), fill_value=0) for g, w in x)
        return sum((g * w).reindex(n.index, fill_value=0) for g, w in x) / n
    return round(float(sum(g * w for g, w in x) / sum(w for _, w in x)), k)


@functools.lru_cache(1)
def whole(season, through):
    """(what docs needs by the date's weights, each man's team and class), his ratings the average of this model's and next_players'"""
    got = [(at_cut(season, c, a), w) for c, w, a in K.so_far(season, through)]
    who = pd.concat([g[1] for g, _ in got])
    d = blend([(g[0], w) for g, w in got], 5)
    off = ((P.men(season, through).next.reindex(d["men"].index) - d["men"].stay_r) / 2).fillna(0)       # next_players doesn't know where he goes, so it speaks of him staying
    return dict(d, men=d["men"].assign(stay_r=d["men"].stay_r + off, move_r=d["men"].move_r + off)), who[~who.index.duplicated()]


def men(season, through):
    """One row a man: his rating next season if he stays, and the band 8 in 10 of those who came back were in: the Next tab's numbers."""
    d, share = whole(season, through)[0], P.men(season, through).share
    d = pd.DataFrame(dict(next=d["men"].stay_r.round(4))).assign(band=lambda x: [d["band"][i] for i in np.digitize(share.reindex(x.index).fillna(0), P.SHARE_BINS)])
    return d.assign(lo=d.next + d.band.str[0], hi=d.next + d.band.str[1])


def docs(season, through):
    d, who = whole(season, through)
    wide, y, a = blend([({k: d[k] for k in ("range", "man_range")}, 1)], 1), D.year(season) + 1, P.men(season, through)
    last = D.teams(D.before(season)).net.astype(float)
    pros = sorted(i for i in a.index[a["any"] >= SURE] if i in d["men"].index and who.cls[i] not in ("Sr", "Gr"))
    return {"roster": dict(season=season, next=f"{y}-{str(y + 1)[2:]}", through=through, cap=CAP, b=d["b"], star=d["star"], conf=d["conf"], fill=dict(d["fill"], n=int(d["fill"]["n"])), range=wide["range"], change=blend([(d["change"], 1)], 3), most=num(d["most"]), pros=pros, signee=d["signee"],
                           man_range=wide["man_range"], field=sorted((num(v) for v in last), reverse=True),
                           teams={i: dict(b=num(r.base, 4), p=num(r.p1, 3), c=num(r.cp, 3)) for i, r in d["teams"].iterrows()},
                           men={i: [who.team[i], who.cls[i] if isinstance(who.cls[i], str) else None, *(num(v, 4) + 0. for v in r)] for i, r in zip(d["men"].index, d["men"].values)})}
