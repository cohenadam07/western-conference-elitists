"""
next_players.py: where a player is headed (CBB Savant's What's next tab and NBA chances): his chance of an NBA minute and of 1,000,
his rating next season, and how his start compares with others of his class. The study: research/cbb-next/future/RESULTS.md.

table() turns box lines and bios into the model's columns, the same way for the seasons it learned from (next_freeze.py) and for this
one. A past season is cut at a day of the year (CUTS) so that it looks the way this one does now: a December line means less than a
February one, and the weights know it. Between two cuts a player gets both answers, weighted by the date. Every number learned is in
seed/next/players.json.gz; nothing is fitted here.
"""
import functools

import numpy as np
import pandas as pd

import next_data as D

CUTS = ("12-23", "01-20", "02-20", "end")           # "end": the whole season. The weights say it from END_DAY on
END_DAY = "03-20"
CLASS = {"Fr": 1, "So": 2, "Jr": 3, "Sr": 4, "Gr": 5}
YEARS = 8                                           # "within eight seasons"
FEATS = ["usg", "pts_", "ts", "fg2", "fg3", "ft", "r3", "ftr", "ast_", "tov", "stl_", "blk_", "reb_", "pf_"]
LAST = ["z_" + k for k in FEATS] + ["z_str_", "z_opp", "z_share", "z_ppg_"]      # what is taken from last season's line
HINGES = {"z_rec": (0, 1.5, 2.5), "z_str_": (0, 1.5)}
NBA = ["z_" + k for k in FEATS] + ["z_str_", "z_opp", "z_share", "z_start", "z_lmin", "z_ht", "z_bmi", "z_htpos", "guard", "big", "z_rec", "rec_known",
       "z_rec_h0", "z_rec_h1.5", "z_rec_h2.5", "z_str__h0", "z_str__h1.5", "has1", "p1", "m1", "z_share_L"]
NEXT = NBA + ["c1", "c2", "c3", "fr_rec", "low_min", "lowxrec", "lowxpts", "age1"]
SHARE_BINS = [.35, .6]
USUAL = np.array([0, 19.0, 20.05, 21.05, 22.3])     # the usual age by class


def day(season, cut):
    """The last day of a season's games a cut sees."""
    y = D.year(season)
    return None if cut == "end" else f"{y if cut > '08' else y + 1}-{cut}"


# ---------- a season's lines ----------
def strength(g, prior, lam=6.0, home=3.2):
    """Team strength from margins so far, pulled toward last season's as if that were lam games."""
    t = sorted(set(g.team_id) | set(g.opponent_id))
    ix, A = {k: i for i, k in enumerate(t)}, np.eye(len(t)) * lam
    b = lam * np.array([prior.get(k, -3.0) for k in t])
    i, j = g.team_id.map(ix).values, g.opponent_id.map(ix).values
    m = (g.team_pts - g.opp_pts).clip(-30, 30).values - np.where(g.neutral == 1, 0, np.where(g.home == 1, home, -home))
    np.add.at(A, (i, i), 1)
    np.add.at(A, (i, j), -1)
    np.add.at(b, i, m)
    return dict(zip(t, np.linalg.solve(A, b)))


def carry(season, S):
    """A season's strengths as the next one on file starts from them (two seasons are missing after 2010-11)."""
    return {k: (.5 if season == "2010-11" else .75) * v for k, v in S.items()}


def lines(season, upto, prior):
    """One row a player from his D1 box lines up to a day (None: all): rates pulled to the season's average, his minutes, his team."""
    p = D.logs(season)
    p = p[p.non_d1 == 0]
    if upto:
        p = p[p.date <= pd.Timestamp(upto)]
    g = p.groupby(["gid", "team_id"]).agg(**{k: (k, "first") for k in ("opponent_id", "home", "neutral", "team_pts", "opp_pts")}, tm=("min", "sum"),
                                          **{k: (k, "sum") for k in ("fga", "fta", "tov", "fgm", "reb", "fg3a")}).reset_index()
    g["plays"] = g.fga + .44 * g.fta + g.tov
    g["poss"] = g.plays - .29 * (g.fga - g.fgm)
    S = strength(g, prior)
    g["str"], g["opp"] = g.team_id.map(S), g.opponent_id.map(S)
    d = p.merge(g[["gid", "team_id", "tm", "poss", "plays", "reb", "fgm", "str", "opp"]].rename(columns=dict(reb="treb", fgm="tfgm")), on=["gid", "team_id"])
    o = g[["gid", "team_id", "reb", "fga", "fg3a", "poss"]].set_axis(["gid", "opponent_id", "oreb", "ofga", "ofg3a", "oposs"], axis=1)
    d = d.merge(o, on=["gid", "opponent_id"], how="left")
    f = d["min"] / (d.tm / 5)                       # the share of the game he was on the floor
    d["gsh"], d["p_on"], d["pl_on"], d["tr_on"] = f, f * d.poss, f * d.plays, f * (d.treb + d.oreb.fillna(d.treb))
    d["o2_on"], d["op_on"], d["tf_on"] = f * (d.ofga - d.ofg3a).fillna(d.fga.mean() * 3), f * d.oposs.fillna(d.poss), f * d.tfgm - d.fgm
    d["oppw"], d["use"] = d.opp * d["min"], d.fga + .44 * d.fta + d.tov
    a = d.groupby("player_id").agg(team_id=("team_id", "last"), gp=("gid", "size"), st=("starter", "sum"), mins=("min", "sum"), str_=("str", "last"),
                                   **{k: (k, "sum") for k in ["gsh", "pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "reb", "ast", "tov", "stl", "blk", "pf", "p_on", "pl_on", "tr_on",
                                                              "o2_on", "op_on", "tf_on", "oppw", "use"]}).reset_index()
    tg = a.team_id.map(g.groupby("team_id").size())
    sh = lambda x, n, k: (x + k * x.sum() / n.sum()) / (n + k)      # noqa: E731
    tsa = a.fga + .44 * a.fta
    a["opp"], a["share"], a["start"], a["ppg_"], a["lmin"] = a.oppw / a.mins, a.gsh / tg, a.st / tg, a.pts / a.gp, np.log(a.mins)
    a["usg"], a["tov"], a["ast_"] = sh(a.use, a.pl_on, 60), sh(a.tov, a.use, 40), sh(a.ast, a.tf_on.clip(lower=0), 40)
    a["stl_"], a["blk_"], a["pf_"], a["reb_"] = sh(a.stl, a.op_on, 300), sh(a.blk, a.o2_on, 120), sh(a.pf, a.op_on, 200), sh(a.reb, a.tr_on, 80)
    a["ts"], a["ft"], a["fg3"], a["fg2"] = sh(a.pts / 2, tsa, 60), sh(a.ftm, a.fta, 25), sh(a.fg3m, a.fg3a, 100), sh(a.fgm - a.fg3m, a.fga - a.fg3a, 60)
    a["r3"], a["ftr"], a["pts_"] = sh(a.fg3a, a.fga, 30), sh(a.fta, a.fga, 30), sh(a.pts, a.p_on, 60)
    return a[["player_id", "team_id", "mins", "share", "start", "str_", "opp", "ppg_", "lmin"] + FEATS].assign(season=season, y=D.year(season)), S


def bios(seasons):
    """What is on file about each man each season; his recruiting rank belongs to him, not to the season."""
    p = pd.concat([D.players(s)[["id", "season", "pos", "cls", "age", "ht", "wt", "recruit_rank", "prtg", "min"]] for s in seasons], ignore_index=True)
    p = p.rename(columns=dict(id="player_id", min="smin")).assign(y=p.season.map(D.year)).sort_values(["player_id", "y"], ignore_index=True)
    for c in ("age", "ht", "wt", "recruit_rank", "prtg", "smin"):
        p[c] = pd.to_numeric(p[c])
    ci = p.cls.map(CLASS)                           # none on file: one more than the season before, else a junior
    p["ci"] = ci.fillna(ci.groupby(p.player_id).shift(1) + 1).fillna(3).clip(1, 5)
    p["rr"] = p.player_id.map(p.groupby("player_id").recruit_rank.min())
    return p


def table(a, full, p, z_ht):
    """The model's columns for the men in a (lines at a cut). full: last season's whole lines. p: bios. z_ht: the usual height by position."""
    f = scaled(full[full.mins >= 50])[["player_id", "y", "mins"] + LAST]
    a = scaled(a[a.mins >= 20]).merge(p.drop(columns="season"), on=["player_id", "y"])
    was = p[["player_id", "y", "prtg", "smin"]].set_axis(["player_id", "y", "prtg1", "min1"], axis=1)
    a = a.merge(was.assign(y=was.y + 1), on=["player_id", "y"], how="left").merge(f.assign(y=f.y + 1), on=["player_id", "y"], how="left", suffixes=("", "_L"))
    w, two = a.mins / (a.mins + .5 * a.mins_L.fillna(0)), a.mins_L.notna()        # a minute of last season counts half
    for k in LAST:
        if k not in ("z_str_", "z_opp", "z_share"):
            a[k] = np.where(two, w * a[k] + (1 - w) * a[k + "_L"].fillna(0), a[k])
    a["z_share_L"] = a.z_share_L.fillna(0)
    a = body(a, z_ht)
    a["rec_known"] = ((a.y - a.ci + 1 >= 2010) | a.rr.notna()) * 1
    a["z_rec"] = (np.where(a.rr.notna(), -np.log(a.rr.fillna(1)), -np.log(700.0)) + 5) / 1.5
    a["has1"] = (a.min1.fillna(0) >= 100) * 1
    a["p1"], a["m1"] = np.where(a.has1 == 1, a.prtg1, 0.0), np.where(a.has1 == 1, a.min1, 0) / 1000
    a["p1"] = a.p1.fillna(0.0)
    for k, at in HINGES.items():
        for c in at:
            a[f"{k}_h{c}"] = (a[k] - c).clip(lower=0)
    usual = USUAL[a.cg]
    a["age1"] = (a.age - usual).fillna(0).clip(-1.5, 2.5)
    # an age ending in .30 is a stand-in (October 15 of the year his class suggests), not a birthday. One on schedule says nothing, so his age is not
    # known. One a year or more behind his class is news: he is read as that many years older than usual
    late = (a.age - 18.3 - a.ci).round()
    a["birthday"] = a.age.notna() & ((100 * a.age).round() % 100 != 30)
    a["age"] = a.age.where(a.birthday, (usual + (a.ci == 5) + late).where(late >= 1))
    a["age0"] = (a.age - usual).fillna(0).clip(-1.5, 2.5)
    for c in (1, 2, 3):
        a[f"c{c}"] = (a.cg == c) * 1.
    a["low_min"] = (a.share < .35) * 1.
    a["fr_rec"], a["lowxrec"], a["lowxpts"] = a.c1 * a.z_rec, a.low_min * a.z_rec, a.low_min * a.z_pts_
    return a


def body(a, z_ht):
    """His size against the usual for his position, his position and his class."""
    a = a.assign(wt=a.wt.fillna(a.ht * 3.7 - 90), z_ht=((a.ht - 77) / 3.3).fillna(a.pos.map(z_ht)).fillna(0.0))
    a["z_bmi"] = (a.wt.fillna((a.z_ht * 3.3 + 77) * 3.7 - 90) - ((a.z_ht * 3.3 + 77) * 6.2 - 280)) / 18
    a["z_htpos"] = (a.z_ht - a.pos.map(z_ht)).fillna(0)
    a["guard"], a["big"], a["cg"] = (a.pos == "Guard") * 1, a.pos.isin(["Center", "Forward"]) * 1, a.ci.clip(1, 4).astype(int)
    return a


def scaled(a):
    """Each column against the season's rotation players (a quarter of their team's minutes or more)."""
    q, a = a[a.share >= .25].groupby("y"), a.copy()
    for k in FEATS + ["ppg_", "str_", "opp", "share", "start", "lmin"]:
        a["z_" + k] = ((a[k] - a.y.map(q[k].mean())) / a.y.map(q[k].std())).clip(-4, 6).fillna(0)
    return a


# ---------- the frozen weights, applied ----------
def hazard_x(a, feats, i, h):
    """A row a man a year after this season. i: his row, h: the year."""
    cg, late = a.cg.values[i], h >= 3
    X = [((cg == c) & (np.minimum(h, 6) == k)).astype(np.float32) for c in range(1, 5) for k in range(1, 7)]
    X.append((a.y.values[i] + h >= 2017).astype(np.float32))           # two-way contracts: more jobs a season since 2017-18
    for f in feats:
        v = a[f].values.astype(np.float32)[i]
        X += [v, v * late]
    return np.column_stack(X)


def chance(a, m, n=YEARS):
    """The chance of the milestone within n years, from a yearly chance (a logistic: m's b, sd and b0)."""
    i, h = np.repeat(np.arange(len(a)), n), np.tile(np.arange(1, n + 1), len(a))
    s = hazard_x(a, m["x"], i, h) @ (np.array(m["b"]) / np.array(m["sd"])) + m["b0"]
    return 1 - np.exp(np.bincount(i, np.log1p(-(1 / (1 + np.exp(-s))).clip(0, .999)), len(a)))


def pull_x(p, cg, upper=False):
    """cg: his class, 1 to 4. upper: with the two terms of a junior's or senior's own."""
    fr, up = np.asarray(cg) == 1, np.asarray(cg) >= 3
    p = np.clip(np.asarray(p, float), 1e-6, 1 - 1e-6)
    s = np.clip(np.log(p / (1 - p)), -9, 5)
    u = np.maximum(s, -.5) + .5
    return np.column_stack([s, u, u * ~fr] + ([up * 1., up * u] if upper else []))


def pulled(p, ab, cg):
    """The raw chance is too sure at the top, above all for a man who came back to school: four numbers pull it in, and two more for lasting, where
    juniors and seniors were still given too much."""
    return 1 / (1 + np.exp(-(ab[0] + pull_x(p, cg, len(ab) == 6) @ np.array(ab[1:]))))


def line(a, m):
    return (a[m["x"]].values.astype(float) - np.array(m["mu"])) / np.array(m["sd"]) @ np.array(m["b"]) + m["b0"]


def at_cut(season, z):
    """Every man's numbers by one cut's weights (z)."""
    last = D.before(season)
    full, _ = lines(last, None, z["prior_full"])
    a, _ = lines(season, None, z["prior"])
    a = table(a, full, bios([s for s in D.SEASONS if s <= season][-7:]), z["z_ht"])
    aged = a.age.notna().values
    for k in ("any", "reg"):
        m = z["nba"][k]
        a[k] = pulled(np.where(aged, chance(a, m["age"]), chance(a, m["base"])), m["pull"], a.cg.values)
    a["reg"] = np.minimum(a.reg, a["any"])
    a["now"], a["next"] = line(a, z["now"]), line(a, z["next"])
    # how many men of his class, through the same day of their seasons, had a better rating by then
    past = {int(c): np.array(v) for c, v in z["starts"].items()}
    a["pool"] = [len(past[c]) for c in a.cg]
    a["rank"] = [1 + len(past[c]) - np.searchsorted(past[c], round(1000 * v), "right") for c, v in zip(a.cg, a.now)]
    return a.set_index("player_id")


def between(season, through):
    """[(cut, weight)]: the one or two cuts that speak for a day."""
    y, t = D.year(season), pd.Timestamp(through)
    at = [pd.Timestamp(day(season, c) or f"{y + 1}-{END_DAY}") for c in CUTS]
    if t <= at[0] or t >= at[-1]:
        return [(CUTS[0 if t <= at[0] else -1], 1.0)]
    k = next(i for i in range(len(at)) if t < at[i + 1])
    w = (t - at[k]) / (at[k + 1] - at[k])
    return [(c, v) for c, v in ((CUTS[k], 1 - w), (CUTS[k + 1], w)) if v > 0]


@functools.lru_cache(1)
def men(season, through):
    """One row a man with 20 or more minutes against D1: his team, class and share, and the numbers above. "next" is this model's half of next season's
    rating: the page shows its average with the roster builder's (next_roster.men)."""
    got = [(at_cut(season, D.frozen("players")["cuts"][c]), w) for c, w in between(season, through)]
    a = got[0][0][["team_id", "cg", "share", "mins"]].copy()
    for k in ("any", "reg", "now", "next", "pool", "rank"):
        a[k] = sum(x[k] * w for x, w in got)
    return a
