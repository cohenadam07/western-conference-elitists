"""
rating_proof.py: does the player rating mean anything? The numbers behind "Why it matters" on CBB Savant's
Player ratings page (tools/savant-cbb/page-src/05f-why.js).

The test: take a team as it played in one season and forget everything about that season but who was on the
floor and how much. Give each man the rating he had the season BEFORE, add them up, and guess how good the
team was. Points per game gets the same chance, and so does last season's team. A man with no season behind
him (a freshman, most of all) has no number to give, so each guess also knows how many of those a team
played and how good the program was the year before.

  - Fair: each season's ratings come from weights learned on earlier seasons only (ratings), and each guess
    from the other seasons' line (guesses). The season in progress uses the published ratings and the line
    of every finished season, so it is a live test.
  - Not a forecast: it is told who played. Predictions (forecast.py) is the one that is not.

    python3 rating_proof.py build DIR   the finished seasons, and the groups it runs high or low on, from the
                                        Data Room's cbb-player_games-*.parquet and cbb-coaching_games-*.parquet
                                        in DIR -> public/cbb/rating-proof.json.gz. Once a summer, after
                                        player_rating.py fit
    now(season)                         the season in progress -> public/cbb/rating-proof-now.json.gz. Every
                                        refresh (build.py)
"""
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import college_value as CV  # noqa: E402
import config as C  # noqa: E402
import ncaa_class as NCL  # noqa: E402
import player_rating as R  # noqa: E402

LEARN = 3                    # pairs of seasons the weights need before a rating counts as fair
MEASURES = ["rating", "points", "team"]
TEAMS_MIN = 300
MIN_SHARE = 30.0             # a man in the groups played this share of his team's minutes


def read(public, path):
    with gzip.open(os.path.join(public, "cbb", path + ".json.gz"), "rt", encoding="utf-8") as f:
        return json.load(f)


def save(public, path, doc):
    p = os.path.join(public, "cbb", path + ".json.gz")
    with open(p + ".tmp", "wb") as f:
        f.write(gzip.compress(json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode(), 9, mtime=0))
    os.replace(p + ".tmp", p)


def men(doc):
    """One row a player: his team, his possessions, and points a game."""
    P, n = doc["players"], len(doc["players"])
    c = {k: i for i, k in enumerate(doc["cols"])}
    f = pd.DataFrame({"id": [str(p[0]) for p in P], "team": [str(p[c["team"]]) for p in P], "pos": [p[c["pos"]] for p in P], "cls": [str(NCL.counted(doc["season"], p[c["id"]], p[c["cls"]]) or "") for p in P], "gp": [p[c["gp"]] for p in P]})
    f["poss"] = np.nan_to_num(CV.nums(doc["samples"]["poss"], n))
    v = doc["values"]["pts"]
    pts = CV.nums(v.get("rg") or v["r"], n) * CV.nums(doc["samples"].get("poss_g") or doc["samples"]["poss"], n)
    f["ppg"] = pts / f.gp
    f["share"] = np.nan_to_num(CV.nums(doc["values"]["min_share"]["r"], n))
    f["usg"] = CV.nums(doc["values"]["usg"]["r"], n)
    return f[f.poss > 0].drop_duplicates("id").set_index("id")


def nets(public, season):
    return {str(t["id"]): (float(t["net"]), t["name"]) for t in read(public, f"teams/{season}")["teams"] if t.get("net") is not None}


def table(before, now, rating, last, final):
    """One row a team of this season: its five average men by last season's numbers. rating: by id, last season's."""
    x = now[["team", "poss"]].join(before[["team", "ppg"]].rename(columns={"team": "was"}))
    x["rating"] = rating.reindex(x.index)
    x["points"] = x.ppg - np.average(before.ppg.fillna(0), weights=before.poss)
    x["new"] = x.rating.isna() | x.was.isna()
    x["moved"] = ~x.new & (x.was != x.team)
    out = []
    for t, g in x.groupby("team"):
        if t not in final or t not in last:
            continue                                # a program's first season in D1 has no season before it
        w = g.poss / g.poss.sum()
        old = w[~g.new]
        out.append(dict(t=t, net=final[t][0], team=last[t][0], new=float(w[g.new].sum()), moved=float(w[g.moved].sum()),
                        rating=5 * float((old * g.rating[~g.new]).sum()), points=5 * float((old * g.points[~g.new].fillna(0)).sum())))
    return pd.DataFrame(out)


def design(q, m):
    return np.column_stack([np.ones(len(q)), q[m]] + ([] if m == "team" else [q.new, q.new * q.team]))


def line(q, m):
    return np.linalg.lstsq(design(q, m), q.net, rcond=None)[0]


def guesses(q):
    """Each season's teams on the line of the other seasons. -> q with g_<measure>, and the line of them all."""
    q = q.reset_index(drop=True)
    for m in MEASURES:
        for s in q.s.unique():
            i = q.s == s
            q.loc[i, "g_" + m] = design(q[i], m) @ line(q[~i], m)
    return q, {m: [round(float(v), 5) for v in line(q, m)] for m in MEASURES}


def ratings(folder):
    """{season: rating by id}, each from weights learned on the seasons before it; and what groups needs."""
    F, T = R.tables(R.finished())
    pairs = [(a, R.years_back(a, -1)) for a in R.finished() if a >= R.FIRST_FIT and R.years_back(a, -1) in F]
    G = {b: R.Games(folder, b) for _, b in pairs}
    out = {}
    for i in range(LEARN, len(pairs)):
        a = pairs[i][0]
        w = R.learn(F, G, T, pairs[:i])
        k = R.find_scale(F, w, [s for s in F if R.FIRST_FIT <= s <= a])
        out[a] = R.rate(F[a], {"weights": w, "scale": k}, stints(a))[0].r
    return out, F, G, T


def stints(season):
    import rapm as RP
    return RP.load_stints(season) if season >= RP.FIRST else None


def members(x, y, r, T):
    """{group: who is in it}. x: men() of the season rated, y: of the one after, T: every team's net the season rated."""
    y = y.reindex(x.index)
    q = (x.share >= MIN_SHARE) & r.notna()
    move = y.team.notna() & (y.team != x.team)
    net = x.team.map(lambda t: T.get(t, (np.nan,))[0])
    up = y.team.map(lambda t: T.get(t, (np.nan,))[0]) - net
    star = q & (r >= r[q].quantile(.9))
    g = {"up": move & (up >= 10), "side": move & (up.abs() < 10), "down": move & (up <= -10), "fr": x.cls.str.startswith("Fr"), "so": x.cls.str.startswith("So"), "jr": x.cls.str[:2].isin(["Jr", "Sr", "Gr"]),
         "guard": x.pos == "Guard", "wing": x.pos == "Wing", "forward": x.pos == "Forward", "center": x.pos == "Center", "star": star, "star55": star & x.share.between(50, 60), "starweak": star & (net < 5)}
    return q, {k: q & v for k, v in g.items()}


def groups(rate, F, G, T, M):
    """How much too high or low the rating was on each kind of man, in points per 100, from the games of the
    season after: what a team did with him on it, beyond what all ten men's ratings said. Against the other
    men who played 30% of the minutes. -> {group: [too high by, give or take (2 s.e.), men, seasons high]}"""
    got = {}
    for a, r in rate.items():
        b = R.years_back(a, -1)
        S = G[b]
        X = S.design(pd.DataFrame({"r": r}), ["r"], T[a], "margin")
        y = S.y["margin"]
        W = S.W["margin"]
        q, who = members(M[a], M[b], r.reindex(M[a].index), T[a])
        on = lambda v: v.reindex(S.ids).fillna(False).astype(float).values  # noqa: E731
        for k, v in who.items():
            Z = np.column_stack([X, W @ on(q), W @ on(v)])
            A = np.linalg.inv(Z.T @ Z)
            c = A @ (Z.T @ y)
            e = y - Z @ c
            got.setdefault(k, []).append((-c[-1] / c[0], (A[-1, -1] * e.var()) ** .5 / c[0], int(on(v).sum())))
    out = {}
    for k, v in got.items():
        v = np.array(v)
        w = 1 / v[:, 1] ** 2
        out[k] = [round(float((w * v[:, 0]).sum() / w.sum()), 2), round(float(2 * w.sum() ** -.5), 2), int(v[:, 2].sum()), int((v[:, 0] > 0).sum())]
    return out


def tenths(v):
    return [int(round(10 * float(x))) for x in v]


def pack(q, seasons, name):
    t = sorted(q.t.unique(), key=int)
    at = {x: i for i, x in enumerate(t)}
    return dict(seasons=seasons, teams=[[x, name[x]] for x in t], s=[seasons.index(x) for x in q.s], t=[at[x] for x in q.t], net=tenths(q.net), **{m: tenths(q["g_" + m]) for m in MEASURES},
                new=[int(round(100 * x)) for x in q.new], moved=[int(round(100 * x)) for x in q.moved])


def right(guess, net):
    """Of every two teams of one season, the share where the guess has the better one ahead. A tie is half right."""
    g, n = np.sign(np.subtract.outer(guess, guess)), np.sign(np.subtract.outer(net, net))
    i = np.triu(n != 0, 1)
    return float((1 + (g * n)[i]).sum() / 2), int(i.sum())


def judge(q):
    """{measure: [typical miss, share of pairs of teams in the right order]}"""
    out = {}
    for m in MEASURES:
        p = [right(g["g_" + m].values, g.net.values) for _, g in q.groupby("s")]
        out[m] = [round(float(((q["g_" + m] - q.net) ** 2).mean() ** .5), 2), round(100 * sum(a for a, _ in p) / sum(b for _, b in p), 1)]
    return out


def build(folder, public=CV.PUBLIC):
    rate, F, G, T = ratings(folder)
    seasons = [R.years_back(a, -1) for a in rate]
    M = {s: men(CV.read_doc(s, public)) for s in sorted(set(rate) | set(seasons))}
    N = {s: nets(public, s) for s in M}
    q = pd.concat([table(M[a], M[b], rate[a], N[a], N[b]).assign(s=b) for a, b in zip(rate, seasons)], ignore_index=True)
    q, coef = guesses(q)
    name = {t: v[1] for s in seasons for t, v in N[s].items()}
    doc = dict(**pack(q, seasons, name), line=coef, judge=judge(q), groups=groups(rate, F, G, T, M), men=int(sum(((M[a].share >= MIN_SHARE) & M[a].index.isin(M[b].index)).sum() for a, b in zip(rate, seasons))))
    check(doc)
    save(public, "rating-proof", doc)
    print(json.dumps({k: doc[k] for k in ("line", "judge", "groups", "men")}), len(q), "teams")
    return doc


def now(season, public=CV.PUBLIC):
    """The season in progress, on the line of the finished ones. None until last season's file has ratings and nearly
    every team has played."""
    a = R.years_back(season, 1)
    d = CV.read_doc(a, public)
    if "prtg" not in d["values"]:
        return None
    r = pd.Series(CV.nums(d["values"]["prtg"]["r"], len(d["players"])), index=[str(p[0]) for p in d["players"]])
    r = r[~r.index.duplicated()].dropna()
    y = CV.read_doc(season, public)
    last, final = nets(public, a), nets(public, season)
    q = table(men(d), men(y), r, last, final).assign(s=season)
    if len(q) < TEAMS_MIN:
        return None
    coef = read(public, "rating-proof")["line"]
    for m in MEASURES:
        q["g_" + m] = design(q, m) @ np.array(coef[m])
    doc = dict(**pack(q, [season], {t: v[1] for t, v in final.items()}), judge=judge(q), through=y["through"])
    check(doc)
    save(public, "rating-proof-now", doc)
    print("rating proof:", season, len(q), "teams", doc["judge"])
    return doc


def check(d):
    """Refuse a file that cannot be right."""
    n = len(d["net"])
    bad = [k for k in ["s", "t", "new", "moved"] + MEASURES if len(d[k]) != n]
    if bad or n < TEAMS_MIN or len({(a, b) for a, b in zip(d["s"], d["t"])}) != n:
        raise SystemExit(f"rating proof: {n} teams, columns that differ {bad}")
    if any(not -900 < v < 900 for m in ["net"] + MEASURES for v in d[m]) or any(not 0 <= v <= 100 for k in ("new", "moved") for v in d[k]):
        raise SystemExit("rating proof: a team off the scale")
    if any(not (0 < d["judge"][m][0] < 20 and 50 < d["judge"][m][1] < 100) for m in MEASURES):
        raise SystemExit(f"rating proof: {d['judge']}")


if __name__ == "__main__":
    {"build": lambda: build(sys.argv[2]), "now": lambda: now(sys.argv[2] if len(sys.argv) > 2 else C.CURRENT)}[sys.argv[1]]()
