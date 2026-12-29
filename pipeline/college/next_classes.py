"""
next_classes.py: the freshman class re-ranked, the most improved and what each school's transfers have added (CBB Savant's risers and
portal files). The study: research/cbb-next/classes/RESULTS.md.

Two things here are guesses, and what they learned is in seed/next/classes.json.gz (next_freeze.py): the rating a man is on pace for
(his box line so far, by a fit on past seasons cut at the same day, next_players.CUTS), and what was expected of him before the
season (his last lines, who he is and where he went). Nothing is fitted here. "Rating" without "player" leaves out the credit a
thin-sample recruit gets for his ranking, as Savant value does; page_last and page_now are the player ratings his page shows.
"""
import functools

import numpy as np
import pandas as pd

import next_data as D
import next_players as P
from next_data import num

PACE = ["z_" + k for k in P.FEATS] + ["z_str_", "z_opp", "z_share", "z_start", "z_lmin", "z_ht", "z_bmi", "z_htpos", "guard", "big", "c1", "c2", "c3", "n1", "n2"]     # no recruiting rank
POS, GRADE = ("Wing", "Forward", "Center"), {"Fr": 0, "So": 1, "Jr": 2, "Sr": 3, "Gr": 4}
REGULAR, BEFORE = .4, 300            # most improved: his share of the minutes now, and his minutes last season
FRESH = ["id", "team", "recruit_rank", "class_rank", "savant_value", "player_rating", "minutes_pct", "rating_pace", "best_season_rank", "best_season_value", "best_season", "nba"]
IMPROVED = ["id", "old_team", "team", "rating_last", "minutes_pct_last", "rating_expected", "rating_now", "minutes_pct", "rating_pace", "gain_over_expected", "ppg_last", "ppg", "page_last", "page_now"]
MOVED = ["id", "from_team", "old_minutes_pct", "old_rating", "old_points", "expected_points", "minutes_pct", "rating", "points"]


# ---------- a season's men ----------
@functools.lru_cache(None)
def season_lines(season):
    """One row a man: his D1 box line, his rating with and without the recruiting part, his Savant value (savant-cbb.js, seasonValue), and
    how good his team and league are, now and as last season had them."""
    doc, p, g = D.rd("cbb", "s", season), D.players(season, "r"), D.logs(season)
    g = g[(g.non_d1 == 0) & (g["min"] > 0)]
    k, live = g.groupby("player_id"), lambda a, b: np.where((a > 0) & np.isfinite(b), a / (a + b), np.nan)            # noqa: E731
    f = lambda c: pd.to_numeric(p["S_" + c], errors="coerce").astype(float) if "S_" + c in p else pd.Series(np.nan, p.index)      # noqa: E731
    d = p[["id", "season", "team", "pos", "cls", "ht", "recruit_rank", "prtg"]].assign(y=D.year(season), poss=f("poss"))
    d["rate"] = (d.prtg.astype(float) - pd.to_numeric(pd.Series(doc["rparts"]["recruiting"], p.index)).fillna(0)).round(2)
    on = f("poss_g") if "S_poss_g" in p else f("poss")
    part = live(f("on_poss"), f("off_poss")) / live(f("on_poss_g"), f("off_poss_g"))
    d["value"] = (d.rate * (on * np.where(np.isfinite(part), part, 1)).round() / 10).round() / 10
    d = d.join(k[["min", "pts"]].sum().set_axis(["mins", "pts"], axis=1).assign(gp=k.size()), on="id")
    d["mins"], d["ppg"] = d.mins.fillna(0), d.pts / d.gp
    d["share"] = d.mins / (40 * d.team.map(g.groupby("team_id").gid.nunique()))
    d["points"] = d.prtg.astype(float).fillna(0) * d.share                       # these add up to the team's rating
    return d.merge(levels(season), on="team", how="left")


def levels(season):
    """Each team's rating and its league's, and both as last season left them (a new D1 team: 4 below its league)."""
    t, last = D.teams(season)[["id", "conf", "net"]].rename(columns=dict(id="team")), D.before(season)
    t["net"] = t.net.astype(float)
    t["conf_net"] = t.groupby("conf").net.transform("mean")
    t["net_p"] = t.team.map(dict(zip(D.teams(last).id, D.teams(last).net.astype(float)))) if last in D.SEASONS else np.nan
    t["conf_p"] = t.groupby("conf").net_p.transform("mean").fillna(t.conf_net)
    return t.assign(net_p=t.net_p.fillna(t.conf_p - 4))


# ---------- what was expected of him ----------
def returned(season):
    """One row a man of this season who had played before: his last season on file, at most two back, beside this one (columns ending in 1)."""
    y, past = D.year(season), {D.year(s): s for s in D.SEASONS if s < season}
    now, got = season_lines(season), []
    now = now[now.gp > 0]
    for back in (1, 2):
        if y - back not in past:
            continue
        a = season_lines(past[y - back])
        a = a[a.gp.gt(0) & a.id.isin(now.id) & ~a.id.isin([i for x in got for i in x.id])]
        b = season_lines(past[y - back - 1])[["id", "rate", "prtg", "points", "mins", "poss"]] if y - back - 1 in past else a[["id", "rate", "prtg", "points", "mins", "poss"]][:0]
        got.append(a.merge(b.set_axis(["id"] + [c + "_b" for c in b.columns[1:]], axis=1), on="id", how="left"))
    d = pd.concat(got, ignore_index=True).merge(now.rename(columns=lambda c: c if c == "id" else c + "1"), on="id")
    d["move"], d["gap"] = (d.team != d.team1) * 1, d.y1 - d.y - 1
    return d[(d.move == 1) | (d.gap == 0)].reset_index(drop=True)


def pulled(d, m, c, sample):
    """His last two seasons' lines, pulled to what is usual for a man like him by how much he played. m: the frozen numbers."""
    g = d.cls.map(GRADE).fillna(2.)
    who = [*[(d.pos == p) * 1. for p in POS], (d.ht.astype(float).fillna(d.pos.map(m["ht"])) - 77) / 3, (g == 0) * 1., (g == 1) * 1., d.conf_net / 10, (d.net - d.conf_net) / 10]
    n, nb = (np.where(x.notna(), s.fillna(0), 0).astype(float) for x, s in ((d[c], d[sample]), (d[c + "_b"], d[sample + "_b"])))
    mu = np.column_stack([np.ones(len(d)), *who]).astype(float) @ np.array(m["mu"])
    return (n * d[c].astype(float).fillna(0) + nb * m["w"] * d[c + "_b"].astype(float).fillna(0) + m["k"] * mu) / (n + nb * m["w"] + m["k"]), who


def expected(d, m, c, sample, rating=None):
    """What men like him went on to do. rating: his rating pulled the same way, where the numbers use it."""
    s, who = pulled(d, m, c, sample)
    dc, dt = d.conf_p1 / 10 - who[6], (d.net_p1 - d.conf_p1) / 10 - who[7]
    X = [np.ones(len(d)), s, *who, d.share, *([] if rating is None else [rating]), d.move, d.move * s, d.gap, dc, dt, d.move * dc, d.move * dt, d.move * dc * s, d.move * dt * s]
    return np.column_stack(X).astype(float) @ np.array(m["b"])


# ---------- what he is on pace for ----------
def pace_table(a, p, z_ht):
    """The model's columns for men with 20 minutes or more. a: next_players.lines at a cut. p: bios."""
    a = P.body(P.scaled(a[a.mins >= 20]).merge(p.drop(columns="season"), on=["player_id", "y"]), z_ht)
    for c in (1, 2, 3):
        a[f"c{c}"] = (a.cg == c) * 1.
    a["n1"], a["n2"] = a.z_pts_ * a.z_lmin, a.z_ts * a.z_lmin
    return a


def finish_x(pace, share, spring):
    """What says where a transfer's points will end: the points so far, his minutes, and the spring forecast."""
    return np.column_stack([np.ones(len(pace)), (pace * share).fillna(0), share.fillna(0), spring]).astype(float)


@functools.lru_cache(2)
def so_far(season, through):
    """[(cut, weight, each man's line so far with the rating he is on pace for, now, by that cut's weights)] for the cuts that speak for a day."""
    out = []
    for c, w in P.between(season, through):
        z, m = D.frozen("players")["cuts"][c], D.frozen("classes")["cuts"][c]
        a = pace_table(P.lines(season, None, z["prior"])[0], P.bios([s for s in D.SEASONS if s <= season][-7:]), z["z_ht"]).set_index("player_id")
        out.append((c, w, a.assign(now=P.line(a, dict(m["pace"], x=PACE)))[["mins", "share", "now", "team_id", "str_"]]))
    return out


def paces(season, through, spring):
    """{man: the rating he will end on}, and the points each of spring's men will have added; both weighted between two cuts by the date."""
    rate, points = 0, 0
    for c, w, a in so_far(season, through):
        rate = rate + w * a.now
        points = points + w * finish_x(a.now.reindex(spring.index), a.share.reindex(spring.index), spring) @ np.array(D.frozen("classes")["cuts"][c]["finish"])
    return rate, pd.Series(points, spring.index)


# ---------- the pages' files ----------
def whole(v):
    return num(v, 0)


def docs(season, through):
    """{risers, portal}"""
    m, now, d = D.frozen("classes"), season_lines(season), returned(season)
    fill = lambda c: d.assign(**{c: d[c].astype(float).fillna(-3)})              # noqa: E731
    r, _ = pulled(fill("prtg"), m["rating"], "prtg", "poss")
    d["spring"] = expected(d, m["points"], "points", "mins", r)
    move = d[d.move == 1].set_index("id")
    rate, points = paces(season, through, move.spring)
    return {"risers": risers(season, through, now, d, rate, m), "portal": portal(season, through, move.assign(pace=points))}


def risers(season, through, now, d, rate, m):
    first = set().union(*[D.players(s).id for s in D.SEASONS if s < season])
    f = now[(now.cls == "Fr") & ~now.id.isin(first)].assign(value=now.value.fillna(0), pace=now.id.map(rate)).sort_values("id")
    f["k"] = f.value.rank(ascending=False, method="first").astype(int)
    f = f[(f.k <= 100) | (f.recruit_rank <= 100)].sort_values("k")
    # one season on file, so his best season is this one, and he has not left for the NBA
    fresh = [[r.id, r.team, None if pd.isna(r.recruit_rank) else int(r.recruit_rank), int(r.k), num(r.value), num(r.prtg), whole(100 * r.share), num(r.pace), int(r.k), num(r.value), season, 0] for r in f.itertuples()]
    b = d[(d.gap == 0) & (d.mins >= BEFORE) & d.rate.notna() & d.rate1.notna()].copy()
    b["want"], b["pace"] = expected(b, m["rate"], "rate", "poss"), b.id.map(rate)
    b["gain"] = sum(w * (g[0] + g[1] * (b.pace - b.want)) for c, w in P.between(season, through) for g in [m["cuts"][c]["gain"]])       # part of a gain so far is luck: what men like him kept to the season's end
    b["pace"] = b.want + b.gain
    b = b[(b.share1 >= REGULAR) & b.gain.notna()]
    top = [[r.id, r.team, r.team1, num(r.rate), whole(100 * r.share), num(r.want), num(r.rate1), whole(100 * r.share1), num(r.pace), num(r.gain), num(r.ppg), num(r.ppg1), num(r.prtg), num(r.prtg1)]
           for r in b.sort_values(["gain", "id"], ascending=[False, True]).head(100).itertuples()]
    return dict(season=season, through=through, fresh=dict(cols=FRESH, of=int(((now.cls == "Fr") & ~now.id.isin(first)).sum()), players=fresh), improved=dict(cols=IMPROVED, of=len(b), players=top))


def portal(season, through, v):
    def block(w):
        return dict(n=len(w), old=num(w.points.sum()), exp=num(w.spring.sum()), add=num(w.points1.sum()), pace=num(w.pace.sum()), gain=num(w.pace.sum() - w.spring.sum()))
    out = {}
    for t, w in v.groupby("team1"):
        out[t] = {"in": block(w)}
    for t, w in v.groupby("team"):
        out.setdefault(t, {})["out"] = block(w)
    for t, w in v.groupby("team1"):
        out[t]["men"] = [[r.Index, r.team, whole(100 * r.share), num(r.prtg), num(r.points), num(r.spring), whole(100 * r.share1), num(r.prtg1), num(r.points1)] for r in w.sort_values("points1", ascending=False, kind="stable").itertuples()]
    return dict(season=season, through=through, men_cols=MOVED, teams=out)
