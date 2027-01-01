#!/usr/bin/env python3
"""
rookies.py: how good a rookie should be before he has played, points per 100 possessions (writes contract_value/rookies.json; mix.py mixes it in).

A rookie's first weeks used to be mixed with 400 possessions of what men who play his minutes usually are, whoever he was. Now it is 800 of what men with his
college or overseas record turned out to be (Adam, Dec 30, 2026: "we also have a crap ton of CBB savant data ... We have all of it at our disposal").
By 70 games at 25 minutes about a fifth of his number is still the forecast. His second season has none of it.

  1. One line for each rookie since 2005-06, off what was on file the day he was drafted: 30 stats of CBB Savant and International Savant (STATS), his last season
     whole and each one before it half as much, each held toward the usual rookie by the sample it takes to settle; his slot; his age. College and overseas men
     are one group. An overseas man's college ratings are read off the stats he does have.
  2. How good each turned out, his first season's rating (mix.court, this season alone), on those lines: a ridge regression that leaves slot and age free and
     pulls the rest toward nothing. A class is only ever forecast from the classes before it.
  3. That number is set on the scale of what comes next: how far a rookie forecast this good moves his team, his on/off and his lineups (learn), every season so far.
  A man with no college or overseas season on file: slot and age only.

Tested Dec 30, 2026 on classes it had not seen (tests in rookies.json). Tried, no better: the college rating alone, a league adjustment, a model of their own for
overseas men, stats by age, slot or height, curves, boosted trees, and letting the forecast of a man with nothing on file fade sooner. Rim finishing, shot spots
and RAPM have two to four classes: try them again each summer.

A class is forecast once and its numbers never change after: tonight() (gate.py) adds each man the night after his first game. The scale is learned once a year,
before the season: python3 rookies.py --season 2027-28 FOLDER, FOLDER as in mix.py. Until somebody has, the season borrows the last one's.
"""
import functools
import glob
import gzip
import json
import os
import re
import sys
import unicodedata

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import forecast as F  # noqa: E402

OUT = os.path.join(HERE, "rookies.json")
HOLD = 800                 # possessions of forecast in with a rookie's own box scores
SINCE = 2026               # the first class whose rating reads its forecast: earlier seasons are finished and stay as they were
FIRST = 2005               # the first class with a rating to learn from (public/contract-value/court)
TESTED = 2009              # the first class forecast from the ones before it
PULL = 100.0               # on every stat but slot and age, which have 1
SURE = 1500                # possessions at which a rookie season counts half of what it could
OLDEST = 25                # an older rookie is taken for this age: nobody older is common enough to learn from
MIN_COLLEGE = 60           # college men to learn from before stats are read at all
SLOT = ("drafted", "top", "top2", "age")
RATED = ("prtg", "prtg_o", "prtg_d")                     # college only: read off the rest for a man from overseas
SHARED = ("ts", "fg2", "fg3", "ft", "ast_pct", "ast_to", "tov_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct", "pf", "usg", "tpar", "ftr", "min_share", "pts", "bi")
PATH = ("sos", "rr", "jump", "frage", "nseas", "starter")     # college only: schedule, recruit rank, his last rise, his age as a freshman, seasons, starts
STATS = (*RATED, *SHARED, *PATH, "ht", "guard", "center")
# attempts (for shooting) or possessions of the usual rookie in with his own
SETTLES = {"fg3": 180, "ft": 45, "fg2": 90, "ts": 150, "ast_pct": 300, "tov_pct": 500, "orb_pct": 300, "drb_pct": 300, "stl_pct": 900, "blk_pct": 300, "usg": 150,
           "tpar": 150, "ftr": 400, "ast_to": 600, "prtg": 800, "prtg_o": 800, "prtg_d": 800, "bi": 400, "pf": 300, "pts": 300, "min_share": 1, "sos": 300}
TRIES = {"fg3": "n_fg3a", "ft": "n_fta", "fg2": "n_fg2a", "ts": "n_tsa"}
BACK, JUNIOR = 0.5, 0.5    # a season back, and an under-18 tournament
# college seasons put on file on Jan 1, 2027, after the 2026-27 scale was learned. That scale and everything said from it stay as they were;
# take the two out of here (and out of tools/savant-paid/rookies.py) when the scale for 2027-28 is learned
LATER = {2011, 2012}
# links the crosswalks miss, by hand: ESPN college id -> NBA id, and International Savant id -> NBA id; and one that joins two men of one name
COLLEGE_ID = {"46245": 202962}
OVERSEAS_ID = {"elJUO": 2779, "el005159": 203475, "el008072": 1631215}
NOT_HIM = {1641890}


def packed(*p):
    with gzip.open(os.path.join(F.ROOT, *p), "rt", encoding="utf-8") as f:
        return json.load(f)


def plain(name):
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace("'", "").replace(".", "")
    return re.sub(r"(-jr|-sr|-ii|-iii|-iv)$", "", re.sub(r"[^a-z]+", "-", s).strip("-"))


@functools.lru_cache(None)
def college():
    """{(ESPN id, season): his line}, {season: {name: [ids]}}: every man of every college season on file."""
    out, names = {}, {}
    for f in sorted(glob.glob(os.path.join(F.ROOT, "public", "cbb", "s", "????-??.json.gz"))):
        if int(os.path.basename(f)[:4]) in LATER:
            continue
        t = packed("public", "cbb", "s", os.path.basename(f))
        c, y = {k: i for i, k in enumerate(t["cols"])}, int(os.path.basename(f)[:4])
        cut = {k: t["values"][k] for k in (*RATED, *SHARED, "sos")}
        for j, p in enumerate(t["players"]):
            r = {k: (v["a"][j] if v.get("a") and v["a"][j] is not None else v["r"][j]) for k, v in cut.items()}
            n = t["samples"]["poss"][j] or 0
            r["n"] = {k: (t["samples"][TRIES[k]][j] or 0) if k in TRIES else n for k in cut}
            r.update(y=y, poss=n, ht=p[c["ht"]], pos=p[c["pos"]], rank=p[c["recruit_rank"]], starts=(p[c["gs"]] or 0) / max(p[c["gp"]] or 0, 1))
            out[p[0], y] = r
            names.setdefault(y, {}).setdefault(plain(p[1]), []).append(p[0])
    return out, names


@functools.lru_cache(None)
def overseas():
    """{NBA id: [his seasons in the EuroLeague, EuroCup, ABA League and Next Gen]}"""
    out = {}
    for f in sorted(glob.glob(os.path.join(F.ROOT, "public", "intl", "*", "20*", "players.json.gz"))):
        t = packed(os.path.relpath(f, F.ROOT))
        at, part = {k: i for i, k in enumerate(t["stats"])}, JUNIOR if t["league"] == "nextgen" else 1.0
        for p in t["players"]:
            who = (p.get("links") or {}).get("nba") or OVERSEAS_ID.get(p["id"])
            if who and p.get("poss"):
                r = {k: p["adj"][at[k]] if p["adj"][at[k]] is not None else p["raw"][at[k]] for k in SHARED}
                r["n"] = {k: (p["n"][at[k]] or 0) * part for k in SHARED}
                r.update(y=int(t["season"][:4]), poss=p["poss"], ht=None if p["ht"] is None else p["ht"] / 2.54, pos={"Big": "Center"}.get(p["pos"], p["pos"]))
                out.setdefault(int(who), []).append(r)
    return out


@functools.lru_cache(None)
def rookies():
    """Everyone's first NBA season since 1996-97: [{id, name, y, age that October, pick (0: undrafted), college seasons before it, overseas seasons before it}]."""
    links = {**packed("public", "cbb", "links.json.gz")["nba"], **packed("public", "dataroom", "pro_links.json.gz")["links"], **COLLEGE_ID}
    his, (lines, names), abroad = {int(v): k for k, v in links.items()}, college(), overseas()
    seen, picks = {}, F.load("pipeline", "basketball", "contract_value", "draft.json")["picks"]
    for file in ("savant-data.json", "savant-current.json"):
        for s, x in sorted(F.load("public", file)["data"].items()):
            for p in x["players"]:
                if str(p["id"]).isdigit() and s >= F.FIRST and (((p.get("m") or {}).get("pts") or {}).get("season") or {}).get("n"):
                    seen.setdefault(int(p["id"]), (int(s[:4]), p["name"], p.get("birthdate"), p.get("age")))
    out = []
    for i, (y, name, born, age) in seen.items():
        if y < FIRST:
            continue
        e = None if i in NOT_HIM else his.get(i)
        if i not in NOT_HIM and not any((e, t) in lines for t in range(y - 3, y)):      # no link, or one with nothing lately: the only man of that name last season
            same = names.get(y - 1, {}).get(plain(name), [])
            e = same[0] if len(same) == 1 else None
        old = (pd.Timestamp(f"{y}-10-20") - pd.Timestamp(born)).days / 365.25 if born else age
        out.append({"id": i, "name": name, "y": y, "age": old, "pick": picks.get(str(i), 0),
                    "college": [lines[e, t] for t in range(y - 12, y) if e and (e, t) in lines and lines[e, t]["poss"]],
                    "overseas": [q for q in abroad.get(i, []) if q["y"] < y]})
    return sorted(out, key=lambda r: (r["y"], r["id"]))


def lines(upto):
    """One row a rookie through the class of `upto`, everything held toward the usual man of the classes before it: nothing later is read, and no man's line hangs on
    who else is in his class."""
    men = [r for r in rookies() if r["y"] <= upto]
    every = [c for r in men if r["y"] < upto for c in r["college"]]
    usual = {k: np.mean([c[k] for c in every if c[k] is not None]) if every else np.nan for k in (*RATED, *SHARED, "sos")}
    out = []
    for r in men:
        col, both = r["college"], sorted(r["college"] + r["overseas"], key=lambda c: c["y"])
        o = {"id": r["id"], "y": r["y"], "name": r["name"], "drafted": float(r["pick"] > 0), "top": np.log(61 / r["pick"]) if r["pick"] else 0.0,
             "age": min(r["age"] or 23.0, OLDEST), "from": "college" if col else "overseas" if both else "nothing"}
        o["top2"] = o["top"] ** 2
        for k in (*RATED, *SHARED, "sos"):
            use = [(c["n"][k] * BACK ** (both[-1]["y"] - c["y"]), c[k]) for c in both if c.get(k) is not None]
            if both and (use or k in SHARED or col):
                o[k] = (SETTLES[k] * usual[k] + sum(n * v for n, v in use)) / (SETTLES[k] + sum(n for n, _ in use))
        if both:
            last = both[-1]
            o.update(ht=next((c["ht"] for c in both[::-1] if c["ht"]), None), guard=float(last["pos"] == "Guard"), center=float(last["pos"] == "Center"))
        if col:
            last = col[-1]
            o.update(rr=np.log(101 / min(last["rank"], 100)) if last["rank"] else 0.0, frage=(r["age"] or 23.0) - (r["y"] - col[0]["y"]), nseas=len(col), starter=last["starts"], jump=0.0)
            if len(col) > 1 and None not in (last["prtg"], col[-2]["prtg"]):
                few = min(last["poss"], col[-2]["poss"])
                o["jump"] = (last["prtg"] - col[-2]["prtg"]) * few / (few + 600)
        out.append(o)
    t = pd.DataFrame(out).reindex(columns=["id", "y", "name", "from", *SLOT, *STATS])
    # what an overseas man's college ratings would be, by what the stats he has say among college men
    know, home, away = [*SHARED, "guard", "center", "ht"], t["from"] == "college", t["from"] == "overseas"
    x = t[know].astype(float)
    known = home & (t.y < upto)
    x = x.fillna(x[known].mean())
    z = ((x - x[known].mean()) / x[known].std()).values
    for k in RATED:
        v, ok = t[k].astype(float).values, known.values & t[k].notna().values
        if ok.sum() > MIN_COLLEGE and away.any():
            b = np.linalg.solve(z[ok].T @ z[ok] + 20 * np.eye(len(know)), z[ok].T @ (v[ok] - v[ok].mean()))
            t.loc[away, k] = (z @ b + v[ok].mean())[away.values]
    return t


@functools.lru_cache(None)
def turned_out():
    """{(id, season): (his rating that season alone, points per 100, possessions)}, every finished or running season with a court file, the forecast itself left out."""
    n, out = {(int(i), int(y)): float(p) for i, y, p in F.cards()[["id", "y", "poss"]].itertuples(index=False)}, {}
    for f in glob.glob(os.path.join(F.ROOT, "public", "contract-value", "court", "????-??.json")):
        y = int(os.path.basename(f)[:4])
        for i, v in F.load(os.path.relpath(f, F.ROOT)).items():
            if v[3] is not None and n.get((int(i), y)):
                out[int(i), y] = (v[3] + (v[4] or 0.0), n[int(i), y])
    return out


def ridge(x, y, w, pull):
    """A forecaster: weighted ridge on each column over its spread."""
    mid = np.average(x, axis=0, weights=w)
    sd = np.sqrt(np.average((x - mid) ** 2, axis=0, weights=w)) + 1e-9
    z, level = (x - mid) / sd, np.average(y, weights=w)
    b = np.linalg.solve((z * w[:, None]).T @ z + np.diag(pull), z.T @ (w * (y - level)))
    return lambda q: (q - mid) / sd @ b + level


def first_year(y, did=None):
    """{id: how good he should be as a rookie} for the class of season y, learned on the classes before it."""
    did, t = turned_out() if did is None else did, lines(y)
    got = [did.get((i, s), (0.0, 0.0)) if s < y else (0.0, 0.0) for i, s in zip(t.id, t.y)]
    r, n = np.array(got).T
    w, new, bare = n / (n + SURE), (t.y == y).values, (t["from"] == "nothing").values
    x = t[list(SLOT)].astype(float).values              # slot and age: everyone who came before, whatever is on file for him
    out = ridge(x[n > 0], r[n > 0], w[n > 0], np.ones(len(SLOT)))(x)
    use = (n > 0) & ~bare
    if (use & (t["from"] == "college").values).sum() >= MIN_COLLEGE:
        x = t[[*SLOT, *STATS]].astype(float).values
        x = np.where(np.isfinite(x), x, np.nanmean(x[use], axis=0))
        out = np.where(bare, out, ridge(x[use], r[use], w[use], np.r_[np.ones(len(SLOT)), np.full(len(STATS), PULL)])(x))
    return {int(i): float(v) for i, v in zip(t.id[new], out[new])}


def classes(years):
    """{season: {id: forecast}}. The few classes before TESTED, which only teach the scale, are read off slot and age among themselves."""
    out = {y: first_year(y) for y in years if y >= TESTED}
    early = [y for y in years if y < TESTED]
    if early:
        t, did = lines(TESTED - 1), turned_out()
        r, n = np.array([did.get((i, s), (0.0, 0.0)) for i, s in zip(t.id, t.y)]).T
        x = t[list(SLOT)].astype(float).values
        v = ridge(x[n > 0], r[n > 0], (n / (n + SURE))[n > 0], np.ones(len(SLOT)))(x)
        for y in early:
            out[y] = {int(i): float(a) for i, s, a in zip(t.id, t.y, v) if s == y}
    return out


class Scale:
    """What a point of the forecast is worth on the floor: mix.py's own test of a rating (teams, on/off and lineups the season after), with a rookie's forecast where
    everybody else has the season before. A man back after one or two lost seasons keeps his last rating and one charge for all of them."""
    MORE = ("new", "back", "gap", "rookie", "forecast")

    def __init__(s, d, x, net, mins, grams, said):
        import mix as X
        d = d.reset_index(drop=True)
        d["id"] = d.id.astype(int)
        big = (d.poss > 1000).values
        sd = x[big].std().where(lambda q: q > 0, 1.0).values
        x = np.c_[x.values / sd, X.level(d)]
        keep = [X.ALL.index(k) for k in X.RATINGS] + list(range(X.MANY, x.shape[1]))
        s.x, s.k, s.said = x[:, keep], len(keep), said
        s.row = {(i, int(y)): k for k, (i, y) in enumerate(zip(d.id, d.y))}
        s.years = {}
        for i, y in sorted(s.row, key=lambda t: t[1]):
            s.years.setdefault(i, []).append(y)
        n = F.at(d.set_index(["id", "y"]), d.id, d.y + 1).reset_index(drop=True)
        ok = ((d.y >= 2003) & (d.poss > 300) & n.oo.notna() & (n.ow.fillna(0) > 0)).values
        s.ow, s.oy = (n.ow / (n.ow + 800)).values[ok], (n.oo - X.ROLE * 100 * (n["min"] / (48 * n.G) - 0.22)).values[ok]
        s.oy, s.season = s.oy - np.average(s.oy, weights=s.ow), d.y.values[ok] + 1
        s.ox = np.c_[s.x[ok] - np.average(s.x[ok], axis=0, weights=s.ow), np.zeros((ok.sum(), len(s.MORE)))]
        keys = [k for k in net if k[0] >= 2004]
        at = {k: j for j, k in enumerate(keys)}
        s.mins = mins[mins.y >= 2004].assign(id=lambda q: q.id.astype(int))
        t = np.array([at[k] for k in zip(s.mins.y, s.mins.team)])
        share = (5 * s.mins.m / pd.Series(t, s.mins.index).map(s.mins.m.groupby(t).sum())).values
        a = np.zeros((len(keys), s.k + len(s.MORE)))
        np.add.at(a, t, np.array([s.line(i, y) for i, y in zip(s.mins.id, s.mins.y)]) * share[:, None])
        s.ty = np.array([k[0] for k in keys])
        flat = lambda q: q - pd.DataFrame(q).groupby(s.ty).transform("mean").values.reshape(q.shape)  # noqa: E731
        s.a, s.net, s.g = flat(a), flat(np.array([net[k] for k in keys])), {}
        for y, (ids, g) in grams.items():
            f = np.zeros((len(ids) + 1, s.k + len(s.MORE) + 1))
            f[:-1, :-1], f[-1, -1] = [s.line(int(i) if str(i).isdigit() else -1, y) for i in ids], 1
            s.g[y] = f.T @ g @ f
        s.hold = np.r_[[X.HOLD if q < X.MANY else X.LEVEL for q in keep], np.ones(len(s.MORE))]
        s.team, s.stretch = X.TEAM, X.LINEUPS

    def line(s, i, y):
        z, more = np.zeros(s.k + len(s.MORE)), {}
        past = [t for t in s.years.get(i, ()) if t < y]
        if past and y - past[-1] <= 3:
            z[:s.k] = s.x[s.row[i, past[-1]]]
            more = {} if past[-1] == y - 1 else {"gap": 1.0}
        elif past:
            more = {"new": 1.0, "back": 1.0}
        elif i in s.said.get(y, {}):
            more = {"rookie": 1.0, "forecast": s.said[y][i]}
        else:
            more = {"new": 1.0}
        for k, v in more.items():
            z[s.k + s.MORE.index(k)] = v
        return z

    def fit(s, seasons):
        p, t = np.isin(s.season, seasons), np.isin(s.ty, seasons)
        r, x = s.stretch * sum(s.g[q] for q in seasons if q in s.g), (s.ox[p] * s.ow[p, None]).T
        return np.linalg.solve(x @ s.ox[p] + s.team * s.a[t].T @ s.a[t] + r[:-1, :-1] + np.diag(s.hold), x @ s.oy[p] + s.team * s.a[t].T @ s.net[t] + r[:-1, -1])

    def scale(s, y):
        """(level, step): a rookie of season y is level + step x forecast, points per 100 against the average man of the five seasons before, learned on the seasons
        before y. Nothing of season y is read, its minutes included."""
        c = s.fit(list(range(2004, y)))
        usual = []
        for t in range(max(y - 5, 2004), y):
            m = s.mins[s.mins.y == t]
            usual.append(np.average([s.line(i, t) @ c for i in m.id], weights=m.m))
        return float(c[s.k + s.MORE.index("rookie")] - np.mean(usual)), float(c[s.k + s.MORE.index("forecast")])


def grams(job):
    """One season's lineups as normal equations man by man, the home edge and the level out."""
    import mix as X
    rows = [r for r in X.lineups(job) if r[1] == "RS"]
    ids = sorted({i for r in rows for i in (*r[4], *r[5])}, key=str)
    at, n = {i: k for k, i in enumerate(ids)}, len(ids)
    size = n + 2
    j = np.array([[at[i] for i in (*r[4], *r[5])] + [n, n + 1] for r in rows])
    v = np.array([[*[1.0] * 5, *[-1.0] * 5, r[3], 1.0] for r in rows]) * np.sqrt([[r[2]] for r in rows])
    g = np.bincount((j[:, :, None] * size + j[:, None, :]).ravel(), (v[:, :, None] * v[:, None, :]).ravel(), size * size).reshape(size, size)
    return job, (ids, (g - np.outer(g[-1], g[-1]) / g[-1, -1])[:-1, :-1])


def parts(folder):
    """What Scale reads, through the last finished season. FOLDER holds the Data Room's player_games files, 2003-04 on, as for mix.py."""
    from concurrent.futures import ProcessPoolExecutor
    import forecast_fit
    import mix as X
    last = max(int(k[:4]) for k in F.load("public", "savant-data.json")["data"])
    d = F.cards(until=F.season(last))
    d["bpm"] = d.bp
    d = d[d.poss > 0].reset_index(drop=True)
    x = X.ratings(d, F.load("pipeline", "basketball", "contract_value", "mix.json")["start"])
    net, mins = forecast_fit.teams(folder, last)
    with ProcessPoolExecutor(3) as pool:
        return last, (d, x, net, mins, dict(pool.map(grams, range(FIRST, last + 1))))


def score(y0=2014):
    """How close a forecast came on classes it had not seen, against slot alone: {"early", "later"}, the correlation with how good college men turned out, each season
    weighed by how much he played. Later is seasons two to four, learned only from what was known by the draft."""
    did, out = turned_out(), {}
    now = max(y for _, y in did)
    when = {r["id"]: r["y"] for r in rookies()}

    def ahead(upto):          # seasons two to four, as known once season `upto` is over, filed under his first season
        got = {}
        for i, y in when.items():
            v = [did[i, t] for t in range(y + 1, y + 4) if t <= upto and (i, t) in did]
            if v:
                got[i, y] = (sum(r * n for r, n in v) / sum(n for _, n in v), sum(n for _, n in v))
        return got
    for name, truth, last in (("early", did, now - 1), ("later", ahead(now), now - 2)):
        rows = []
        for y in range(y0, last + 1):
            t, said = lines(y), first_year(y, did if name == "early" else ahead(y - 1))
            rows += [(y, said[i], top, *truth[i, y]) for i, s, top, kind in zip(t.id, t.y, t.top, t["from"]) if s == y and kind == "college" and (i, y) in truth]
        y, v, top, r, n = np.array(rows).T
        w = n / (n + SURE)
        cor = lambda a: float(np.cov(a, r, aweights=w)[0, 1] / np.sqrt(np.cov(a, aweights=w) * np.cov(r, aweights=w)))  # noqa: E731
        out[name] = {"classes": len(set(y)), "men": len(y), "forecast": round(cor(v), 3), "slot": round(cor(top), 3)}
    return out


def saved():
    return F.load("pipeline", "basketball", "contract_value", "rookies.json") if os.path.exists(OUT) else {"seasons": {}}


def men(season):
    """{id: how good he should be, points per 100 against the league's average} for the rookies of a season whose rating reads it, or {}."""
    x = saved()["seasons"].get(season) or {"men": {}}
    return {int(i): v[0] for i, v in x["men"].items()}


def put(x):
    with open(OUT + ".new", "w", encoding="utf-8") as f:
        f.write(json.dumps(x, indent=1, ensure_ascii=False).replace("[\n     ", "[").replace(",\n     ", ", ").replace("\n    ]", "]") + "\n")
    os.replace(OUT + ".new", OUT)


def add(x, season):
    """The rookies of a season not on file yet, each once and for good. Returns how many."""
    y, his = int(season[:4]), x["seasons"][season]
    new = {r["id"]: r for r in rookies() if r["y"] == y and str(r["id"]) not in his["men"]}
    if new:
        said, kind = first_year(y), {i: k for i, s, k in zip(*(lines(y)[c] for c in ("id", "y", "from"))) if s == y}
        for i in sorted(new):
            v = his["level"] + his["step"] * said[i]
            if not -9 < v < 6:
                raise ValueError(f"rookies.py: {new[i]['name']} at {v:.2f} per 100")
            his["men"][str(i)] = [round(v, 4), kind[i], new[i]["name"]]
    return len(new)


def missing(season):
    """Ids on the season's cards with no season before it and no forecast on file. Reads the cards alone."""
    old = {str(p["id"]) for x in F.load("public", "savant-data.json")["data"].values() for p in x["players"]}
    now = F.load("public", "savant-current.json")["data"].get(season, {"players": []})["players"]
    his = saved()["seasons"].get(season, {"men": {}})["men"]
    return [str(p["id"]) for p in now if str(p["id"]).isdigit() and str(p["id"]) not in old and str(p["id"]) not in his and (((p.get("m") or {}).get("pts") or {}).get("season") or {}).get("n")]


def tonight(season):
    """Men who made their first appearance since the class was forecast. A new season nobody has run main() for borrows the last one's scale, which hardly moves."""
    if int(season[:4]) < SINCE or not missing(season):
        return 0
    x = saved()
    if season not in x["seasons"]:
        last = max(x["seasons"])
        x["seasons"][season] = {"level": x["seasons"][last]["level"], "step": x["seasons"][last]["step"], "scale_from": last, "men": {}}
    n = add(x, season)
    put(x)
    return n


def main(season, folder, got=None):
    x, y = saved(), int(season[:4])
    if season in x["seasons"]:
        raise SystemExit(f"{season} is on file, and a class is forecast once")
    last, p = got or parts(folder)
    if last != y - 1:
        raise SystemExit(f"{F.season(last)} is the last finished season on file: not the one before {season}")
    level, step = Scale(*p, classes(range(FIRST, y + 1))).scale(y)
    x["note"] = "Built by pipeline/basketball/contract_value/rookies.py; do not edit by hand. Each man: forecast (points per 100 against the league's average), what it was read off, name."
    x["seasons"][season] = {"level": round(level, 4), "step": round(step, 4), "tests": score(), "men": {}}
    print(add(x, season), "rookies", x["seasons"][season]["tests"])
    put(x)


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] != "--season":
        sys.exit(__doc__)
    main(sys.argv[2], sys.argv[3])
