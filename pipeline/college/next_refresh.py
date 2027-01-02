"""
next_refresh.py: the files behind CBB Savant's March odds, wins needed, biggest games, Best games, NBA chances, What's next, freshmen,
most improved, the portal, real shooting, the roster builder and What a team is made of (public/cbb/next/), rebuilt each morning (college-basketball-next.yml) from the season's committed files.

    python3 next_refresh.py [--today D] [--sched FILE] [--out DIR] [--old DIR] [--sims N]      about two and a half minutes, and the schedule

Rebuilt: march, wins, big-games (one set of runs), best-games, players, translate, twins, risers, portal, shooters, roster, matchups and made-<this season>. Not
rebuilt, as they cannot change during a season: a finished season's made file, home, freshmen-past and recruits. Nothing is fitted: what finished seasons taught is in seed/next/ (next_freeze.py, once
a year), and the forecast ratings are forecast.py's own. The simulator's seed is fixed, so the same inputs give the same bytes.

The gate (gate, below) runs before anything is written. If one check fails the run exits 1 with the reasons and every file stays as it
was. --out writes somewhere else (a dry run). Exit 0 with "waits" outside START to STOP.

What it will not say: March odds, wins needed and biggest games stop on the morning of the first league tournament game (HOLD). The simulator plays every league
tournament from its start, so it cannot know who is already out, and the page keeps the last ones made before them, with their date.
"""
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

import next_data as D                       # first: it keeps numpy to one thread, for the same bytes and the runner's sake
import numpy as np
import pandas as pd

import next_classes as K
import next_march as M
import next_matchups as X
import next_players as P
import next_roster as R
import next_shooters as S
import next_wild as W
from next_data import num

START = "12-20"               # the player models learned from seasons cut at Dec 23: much earlier they have not been tested
STOP = "04-15"
HOLD = "03-01"                # league tournaments have begun by about this day, whatever the schedule's notes say
SHOW = ["mpg", "ppg", "rpg", "apg", "usg", "ts", "fg3", "prtg"]                   # the translator's lines, and each one's sample
SAMPLES = dict(mpg="mins", ppg="mins", rpg="mins", apg="mins", usg="poss", ts="n_ts", fg3="n_fg3", prtg="poss")
STYLE = dict(efg=1, tov=1, orb=1, ftr=.6, oefg=1, otov=1, drb=1, oftr=.6, tempo=1.2, r3=1.2, or3=.6, ht=1.2, exp=.6, gap=.8)     # a twin's likeness: each part's weight
LABELS = dict(efg="shooting", tov="turnovers", orb="offensive boards", ftr="free throws", oefg="opponents' shooting", otov="turnovers forced", drb="defensive boards",
              oftr="fouling", tempo="pace", r3="threes taken", or3="threes allowed", ht="height", exp="experience", gap="a one-man team")
MADE = ["ht", "ht_big", "ht_small", "exp", "ret", "back", "new_tr", "fr", "bench", "star1", "star2", "oth"]
CAME = ["ret", "new_tr", "fr", "oth"]           # shares of the minutes, each man once: back from last season, from another D1 school, a freshman, any other newcomer
GAME = ["season", "gid", "date", "player_id", "player", "team_id", "opponent_id", "site", "min", "pts", "reb", "ast", "stl", "blk", "tov", "team_pts", "opp_pts", "postseason", "score"]


# ---------- single games and the last five ----------
def scores(season):
    """Every D1 box line with its score: points better than an average D1 player would have been in the same possessions, opponent and
    site held still. research/cbb-next/games/RESULTS.md; the values were fitted on 2009-10 to 2020-21."""
    w, T = D.frozen("games"), D.teams(season).set_index("id")
    ev = list(w["value"])
    p = D.logs(season)
    p = p[(p.non_d1 == 0) & p.team_id.isin(T.index) & p.opponent_id.isin(T.index)]
    also = D.F.logs(season, listed=True).rename(columns=dict(team="team_id"))    # men with no minutes on file count for their team:
    also = also[also.gid.isin(set(p.gid))]                                       # one free throw by such a man once cost the page the whole game, 374 of them
    t = pd.concat([p, also]).groupby(["gid", "team_id"]).agg(**{k: (k, "sum") for k in ev}, tmin=("min", "sum"), scored=("team_pts", "first"), used=("fga", "size")).reset_index()
    t = t[t.scored == t.pts]                                                     # his team's lines add up to its score,
    t = t[t.groupby("gid").gid.transform("size") == 2].copy()                    # and so do the other team's
    t["pe"] = t.fga + .475 * t.fta + t.tov - (t.fga - t.fgm + .12 * t.fta) * t.team_id.map(T.orb.astype(float)) / 100
    t["poss"], t["used"] = t.groupby("gid").pe.transform("mean"), t.fga + .44 * t.fta + t.tov
    p = p.merge(t[["gid", "team_id", "tmin", "poss", "used"]], on=["gid", "team_id"])
    on = p["min"] * 5 / p.tmin * p.poss                                          # possessions he was on the floor
    against = {k: p.opponent_id.map(T[k].astype(float)) - (T[k] * T.gp).sum() / T.gp.sum() for k in ("adjo", "adjd")}
    p["site"] = np.where(p.neutral == 1, 0, np.where(p.home == 1, 1, -1))
    p["score"] = (sum(v * (p[k] - on * p[k].sum() / on.sum()) for k, v in w["value"].items())
                  - against["adjd"] / 100 * p.poss * (p.fga + .44 * p.fta + p.tov) / p.used + w["oO"] * against["adjo"] / 100 * on / 5 + w["site"] * p.site * on / p.poss / 5)
    return p.assign(on=on).sort_values(["date", "gid", "team_id", "player_id"], ignore_index=True)


def rate(g):
    """What the page needs to give any man in any game of the season the same score: the values, and an average player's line per possession."""
    w = D.frozen("games")
    return dict(value=w["value"], oO=w["oO"], site=w["site"], avg={k: round(float(g[k].sum() / g.on.sum()), 6) for k in w["value"]},
                poss={k: round(float(v), 1) for k, v in g.groupby("gid").poss.first().sort_index().items()})      # each game's possessions, from both boxes: one team's own count moved a score by up to .8


def rows(x, season):
    who = D.players(season).set_index("id").name
    x = x.assign(player=x.player_id.map(who), date=x.date.dt.strftime("%Y-%m-%d"))
    return [[r[c] if isinstance(r[c], str) else round(float(r[c]), 4) if c == "score" else int(r[c]) for c in GAME] for r in x[GAME].to_dict("records")]


def best(x, n):
    return x.sort_values("score", ascending=False, kind="stable").head(n)


LISTED = .9                   # a season splits into starters and bench only when this share of its lines comes from a box score naming five starters


def by_role(g):
    """{start, bench}: the lines of men who started that night, and of men who came off the bench. A box score that doesn't name exactly
    five starters for his team is in neither. None: the season has too many like that to list."""
    ok = g.groupby(["gid", "team_id"]).starter.transform("sum") == 5
    return dict(start=g[ok & (g.starter == 1)], bench=g[ok & (g.starter == 0)]) if len(g) and ok.mean() >= LISTED else None


def best_games(season, g):
    old, last = D.frozen("games"), g.date.max()
    tidy = lambda q: [r[:-1] + [round(r[-1], 1)] for r in q]                    # noqa: E731
    top = lambda q, n: tidy(sorted(q, key=lambda r: -r[-1])[:n])                # noqa: E731
    cut = lambda g, old: dict(season=tidy(rows(best(g, 100), season)), week=tidy(rows(best(g[g.date > last - pd.Timedelta(days=7)], 40), season)),      # noqa: E731
                              all=top(old["all"] + rows(best(g, 100), season), 100), march=top(old["march"] + rows(best(g[g.postseason == 1], 50), season), 50))
    split = by_role(g)
    return dict(through=last.date().isoformat(), cols=GAME, **cut(g, old), scored=old["scored"] + len(g)) | (dict(roles={k: cut(v, old["roles"][k]) for k, v in split.items()}) if split else {})


def best_of(season):
    """A finished season's best nights, for the year menu: the top 100, and the top 40 from the postseason. Made once, like made-<season>."""
    g = scores(season)
    tidy = lambda q: [r[:-1] + [round(r[-1], 1)] for r in rows(q, season)]      # noqa: E731
    cut = lambda g: dict(all=tidy(best(g, 100)), march=tidy(best(g[g.postseason == 1], 40)))      # noqa: E731
    split = by_role(g)
    return dict(season=season, cols=GAME, **cut(g), scored=len(g)) | (dict(roles={k: cut(v) for k, v in split.items()}) if split else {})


def windows(g, t, after=False):
    """Each man's average before his last five games and in them, through his first t (after: and in the five that followed)."""
    a = g[g.n >= t + (5 if after else 0)]
    part = lambda q, k, v: (q.groupby(["season", "player_id"])[["score", "min", "pts"]].sum() / v).add_prefix(k)      # noqa: E731
    o = part(a[a.i <= t - 5], "p_", t - 5).join(part(a[(a.i > t - 5) & (a.i <= t)], "r_", 5))
    if after:
        o = o.join(part(a[(a.i > t) & (a.i <= t + 5)], "n_", 5))
    return o[(o.p_min * (t - 5) + o.r_min * 5) / t >= 10].reset_index()


def numbered(g):
    g = g.sort_values(["season", "player_id", "date", "gid"], kind="stable")
    k = g.groupby(["season", "player_id"])
    return g.assign(i=k.cumcount() + 1, n=k.gid.transform("size"))


def form(g):
    """{man: [minutes before, last five, how much of the change to believe, the same for points]} for men who played in the last two weeks."""
    share, a, last, out = D.frozen("games")["last5"], numbered(g), g.date.max(), {}
    seen = g.groupby("player_id").date.max()
    for t, q in a[a.n >= 8].groupby("n"):
        c = share[str(min(int(t), max(map(int, share))))]
        for r in windows(q, int(t)).itertuples():
            if (last - seen[r.player_id]).days <= 14:
                out[r.player_id] = [num(v) for v in (r.p_min, r.r_min, c["min"] * (r.r_min - r.p_min), r.p_pts, r.r_pts, c["pts"] * (r.r_pts - r.p_pts))]
    return out


# ---------- where he is headed ----------
def headed(season, through, last5):
    a, out = P.men(season, through), {}
    pct = lambda v: round(100 * float(v), 1)                                    # noqa: E731
    for r in a[a["any"] >= .005].sort_values("reg", ascending=False, kind="stable").itertuples():
        out.setdefault(r.Index, {})["nba"] = [pct(r.any), pct(r.reg)]
    b = R.men(season, through)                                                  # one forecast a man, here and in the roster builder
    for r in a[(a.cg <= 3) & (a.mins >= 50)][[]].join(b, how="inner").sort_values("next", ascending=False, kind="stable").itertuples():
        out.setdefault(r.Index, {})["next"] = [num(r.next), num(r.lo), num(r.hi)]
    s = a[a.share >= .4]
    for i, c, k in zip(s.index, s.cg, s["rank"]):
        out.setdefault(i, {})["start"] = [int(c), int(round(k))]
    for i, v in last5.items():
        out.setdefault(i, {})["form"] = v
    pool = {str(c): int(round(a[a.cg == c].pool.iloc[0])) for c in (1, 2, 3, 4)}
    return dict(season=season, through=through, rated=len(a), class_pool=pool, players=out)


# ---------- another league ----------
def carried(season):
    """One row a man: who he is, his line, and the sample behind each part of it."""
    p, g = D.players(season, "r"), D.logs(season)
    g = g[g.non_d1 == 0]
    b, T = g.groupby("player_id")[["min", "pts", "reb", "ast"]].sum().assign(g=g.groupby("player_id").size()), D.teams(season).set_index("id")
    p = p.merge(b.add_prefix("b_"), left_on="id", right_index=True)
    net = T.net.astype(float)
    return pd.DataFrame(dict(id=p.id, team=p.team, conf=p.team.map(T.conf), pos=p.pos, cls=p.cls, ht=p.ht, conf_net=p.team.map(net.groupby(T.conf).transform("mean")), net=p.team.map(net),
                             share=p.b_min / (40 * p.team.map(g.groupby("team_id").gid.nunique())), mins=p.b_min, poss=p.S_poss, n_ts=p.S_n_tsa / 2, n_fg3=p.S_n_fg3a,
                             mpg=p.b_min / p.b_g, ppg=p.b_pts / p.b_g, rpg=p.b_reb / p.b_g, apg=p.b_ast / p.b_g, usg=p.usg, ts=p.ts, fg3=p.fg3, prtg=p.prtg)).set_index("id")


def translate(season, through):
    """The sums' numbers (one or two cuts' and their weights) and each man's line. The page shows his player rating (show); the sums take the rating he is on pace for (last), and
    leagues and teams as their men so far add up, as they learned from."""
    cuts, a, old, level = D.frozen("translate")["cuts"], carried(season), carried(D.before(season)), R.whole(season, through)[0]["teams"]
    pace = sum(w * (a.prtg.astype(float) if c == "end" else x.now.reindex(a.index)) for c, w, x in K.so_far(season, through))
    a["net"], a["conf_net"] = a.team.map(level.p1), a.team.map(level.cp)
    sig = lambda v: None if v is None or not np.isfinite(float(v)) else float(f"{float(v):.4g}")      # noqa: E731
    ask, men = sorted({*SAMPLES.values()}), {}
    net = a.drop_duplicates("team").groupby("conf").conf_net.first().sort_values(ascending=False, kind="stable")
    for r in a[(a.mins >= 100) & ~a.cls.isin(["Sr", "Gr"])].itertuples():
        was = old.loc[r.Index] if r.Index in old.index else None
        men[r.Index] = [r.pos if isinstance(r.pos, str) else None, sig(r.ht), r.cls if isinstance(r.cls, str) else None, sig(r.conf_net), sig(r.net), sig(r.share),
                        [sig(getattr(r, s)) for s in SHOW], [sig(getattr(r, s)) for s in ask], *([None] * 2 if was is None else [[sig(was[s]) for s in k] for k in (SHOW, ask)]), sig(pace[r.Index])]
    return dict(through=through, show=SHOW, samples=ask, parts=[[round(w, 4), cuts[c]] for c, w in P.between(season, through)], leagues={c: num(v) for c, v in net.items()}, men=men)


# ---------- what a team is made of, and its twins ----------
def tall(m, most):
    """The mean height of the tallest (or shortest) two spots on the floor: 40% of the team's minutes."""
    x = m.dropna(subset=["ht"]).sort_values(["ht", "player_id"], ascending=[not most, True])
    w = x["min"].values.astype(float)
    return float((np.diff(np.r_[0, np.minimum(np.cumsum(w), .4 * w.sum())]) * x.ht.values).sum() / (.4 * w.sum()))


def roster(season):
    """(the facts of every D1 team, {team: [[man, his points per 100: his player rating x his share of the minutes]]}), the points as the portal
    file has them (next_classes.season_lines)."""
    d, before = D.logs(season), D.before(season)
    ok = d.groupby(["gid", "team_id"]).starter.transform("sum") == 5              # games whose five starters are listed
    k = d.groupby(["team_id", "player_id"])
    m = pd.DataFrame(dict(min=k["min"].sum(), bench=d[ok & (d.starter == 0)].groupby(["team_id", "player_id"])["min"].sum(), listed=d[ok].groupby(["team_id", "player_id"])["min"].sum())).reset_index()
    who = D.players(season).drop_duplicates("id").set_index("id")
    for c in ("cls", "ht", "prtg"):
        m[c] = m.player_id.map(who[c])
    v = D.frame("cbcs", "data", "roster_moves", season).astype(dict(team=str, player=str)).drop_duplicates(["team", "player"]).set_index(["team", "player"]).source
    m["src"], m["c"] = v.reindex(pd.MultiIndex.from_frame(m[["team_id", "player_id"]])).values, m.cls.map(P.CLASS)
    new = m.src.notna() & ~m.src.isin(["returning", "transfer"])                  # no earlier D1 season on file
    young = new & ((m.cls == "Fr") | (m.cls.isna() & (m.src == "hs")))
    m["came"] = np.select([m.src == "returning", m.src == "transfer", young], CAME[:3], "oth")    # the rest: junior college, Division II, abroad, or not known
    m["share"] = K.season_lines(season).set_index(["team", "id"]).share.reindex(pd.MultiIndex.from_frame(m[["team_id", "player_id"]])).values
    q = D.logs(before).groupby(["team_id", "player_id"])["min"].sum() if before in D.SEASONS else pd.Series(dtype=float, index=pd.MultiIndex.from_arrays([[], []]))
    had, out, parts = set(q.index.get_level_values(0)), {}, {}
    for t, x in m[m.team_id.isin(set(D.teams(season).id))].groupby("team_id"):
        T, w = x["min"].sum(), x["min"]
        known = lambda c: w[x[c].notna()].sum() / T                             # noqa: E731
        part = lambda hit: 100 * w[hit].sum() / T                               # noqa: E731
        r = dict.fromkeys(MADE + ["gap"], np.nan)
        if known("ht") > .8:
            h = x.ht.notna()
            r.update(ht=np.average(x.ht[h].astype(float), weights=w[h]), ht_big=tall(x, True), ht_small=tall(x, False))
        if known("c") > .7:
            r.update(exp=np.average(x.c[x.c.notna()], weights=w[x.c.notna()]))
        if known("src") > .9:
            r.update({k: part(x.came == k) for k in CAME})
        if x.listed.sum() > .5 * T:
            r["bench"] = 100 * x.bench.sum() / x.listed.sum()
        if t in had:
            r["back"] = 100 * q[t][q[t].index.isin(x.player_id)].sum() / q[t].sum()
        every = (x.prtg.astype(float).fillna(-6) * w / T * 5).sort_values(ascending=False)       # every opponent's games, as the twins learned it
        r["gap"] = every.iloc[0] - every.iloc[1:5].mean()
        p = (x.prtg.astype(float) * x.share).set_axis(x.player_id).sort_values(ascending=False, kind="stable")
        full = (x.prtg.astype(float).fillna(-6) * x.share.fillna(0)).sort_values(ascending=False)
        r["men"], good = p.sum(), full.clip(lower=0).sum()                      # men: all of them, the ones too small to list too
        if full.sum() >= 5:                                                     # one man's share of the good means little on a team near average
            r["star1"], r["star2"] = 100 * full.iloc[0] / good, 100 * full.iloc[:2].clip(lower=0).sum() / good
        out[t] = r
        parts[t] = [[i, num(v)] for i, v in p[p.index.isin(x.player_id[x.share >= .1])].dropna().items()]
    return pd.DataFrame.from_dict(out, orient="index"), parts


def made(season, facts, parts):
    return dict(season=season, cols=MADE + ["men", "parts"], teams={t: [num(r[c], 2 if c == "exp" else 1) for c in MADE + ["men"]] + [parts[t]] for t, r in facts.iterrows()})


def styles(season, facts):
    """Every team on the 16 things a twin is judged by, against its own season."""
    p = D.logs(season)
    p, T = p[p.non_d1 == 0], D.teams(season).set_index("id")
    for c, by in (("r3", "team_id"), ("or3", "opponent_id")):
        s = p.groupby(by)[["fga", "fg3a"]].sum()
        T[c] = 100 * s.fg3a / s.fga
    T = T.join(facts[["ht", "exp", "gap"]])
    z = T[["adjo", "adjd", *STYLE]].astype(float)
    return T.name, ((z - z.mean()) / z.std()).round(3)


def twins(season, facts):
    past, (_, Z) = D.frozen("teams")["rows"], styles(season, facts)
    old, ids, w = np.array([r[4] for r in past]) / 1000, np.array([r[1] for r in past]), np.sqrt(np.r_[3., 3., list(STYLE.values())])
    out, keys = {}, list(STYLE)
    for t, z in Z.iterrows():
        a, mine = z.fillna(0).values, np.flatnonzero(ids != t)
        apart = np.sqrt((((old - a) * w) ** 2).sum(1))
        near = mine[np.argsort(apart[mine], kind="stable")[:3]]
        out[t] = []
        for i in near:
            x, y = a[2:], old[i][2:]
            gap = np.abs(x - y)
            both = sorted((j for j in range(len(keys)) if abs(x[j]) >= .8 and x[j] * y[j] > 0 and gap[j] < .8), key=lambda j: -min(abs(x[j]), abs(y[j])))
            far = int(gap.argmax())
            out[t].append([*past[i][:4], [[keys[j], "+" if x[j] > 0 else "-"] for j in both[:3]], [keys[far], "+" if x[far] > y[far] else "-"], round(float(apart[i]), 1)])
    return dict(season=season, labels=LABELS, teams=out)


# ---------- the schedule ----------
def schedule(season, first, today):
    """ESPN's scoreboard, a day at a time (predictions.py reads the same one), from the day given (a few before the site's last, to see
    whether its files are behind; and never past Feb 20, to see every league tournament game) to the last day one can end."""
    import espn_cbb as E
    import predictions as PR
    y = D.year(season) + 1
    out, day, end = {}, min(first, dt.date(y, 2, 20)), dt.date(y, 3, 16)
    while day <= max(end, today):
        d = E.scoreboard(day)
        if not d or "events" not in d:
            raise SystemExit(f"next: ESPN's schedule for {day} could not be read")
        for e in d["events"]:
            c = e["competitions"][0]
            r = PR.sched_row(e)
            out[r["gid"]] = dict(r, conf=int(bool(c.get("conferenceCompetition"))), note=" ".join(n.get("headline") or "" for n in c.get("notes") or []))
        day += dt.timedelta(1)
    return list(out.values())


# ---------- the gate ----------
KEEP = dict(rated=.97, next=.97, men=.97, fresh=.97, moved=.97, shooters=.97, roster=.97, nba=.9, start=.9, improved=.9)     # the share of last time's men a new file must still have
QUIET, PLAYED = dict(title=6, **{"in": 10}), dict(title=4, **{"in": 22})     # points a team's odds may move in a week with no game of its own, and more for each game
SHIFT = 6                     # and the average team's odds of getting in. The most seen over 30 weeks of three seasons: 10 and 27, 40 after one game
#                               and two; 3 and 6 for the title; 2.7 for the average team
LATE = 5                      # D1 games of two or more days ago that the site's files may lack
SUMS = {"in": 100 * M.FIELD, "r32": 3200, "s16": 1600, "e8": 800, "f4": 400, "final": 200, "title": 100}
SAME = 3                      # points between a game's chance here and on the Predictions tab, which one model gives: .4 at most on Dec 29
OFF = ["STATUS_POSTPONED", "STATUS_CANCELED"]


def said(season):
    """The Predictions tab's chances for the games to come, {game: the home side's}, and the day they know the games to."""
    p = os.path.join(D.F.PUBLIC, "cbb", "predictions", "now.json.gz")
    d = D.load(p) if os.path.exists(p) else {}
    return dict(through=d.get("through"), win={x["gid"]: x["w"] for x in d.get("up", [])} if d.get("season") == season else {})


def site(season):
    """What the site itself has this morning, counted from the men's box lines (the odds count the games file)."""
    every, ids = D.logs(season), set(D.teams(season).id)
    p, q = every, every[(every.non_d1 == 1) & (every.postseason == 0) & (every.team_pts > every.opp_pts)]
    p = p[(p.non_d1 == 0) & (p.postseason == 0)].drop_duplicates(["gid", "team_id"])
    won, shots = p.team_pts > p.opp_pts, {}
    e = every[(every.non_d1 == 0) & (every["min"] > 0)]
    for i, a, b, c, f in zip(e.player_id, e.fg3m, e.fg3a, e.ftm, e.fta):
        s = shots.setdefault(i, [0, 0, 0, 0])
        for j, v in enumerate((a, b, c, f)):
            s[j] += int(v)
    return dict(ids=ids, shots={i: dict(three=(s[0], s[1]), ft=(s[2], s[3])) for i, s in shots.items()}, gids=set(D.games(season).gid), men=set(D.players(season).id), rate=dict(zip(D.players(season).id, D.players(season).prtg)), through=D.logs(season).query("non_d1 == 0").date.max().date().isoformat(),
                record={t: (int(won[i].sum()), int((~won[i]).sum())) for t, i in p.groupby("team_id").groups.items()}, others=q.drop_duplicates(["gid", "team_id"]).team_id.value_counts().to_dict(), league=D.league(season), out=M.ineligible(season),
                said=said(season), net=dict(zip(D.teams(season).id, D.teams(season).net)), games=D.games(season)[["date", "home", "away"]])


def gate(new, old, now, sched, today):
    """Every reason not to publish, in words; an empty list is a pass. new, old: {file: document}, without march while it is held.
    now: site(). sched: the schedule's rows."""
    bad = []

    def want(ok, why):
        if not ok:
            bad.append(why)
    day = lambda x: (pd.Timestamp(x["start"]) - pd.Timedelta(hours=5)).date()            # noqa: E731
    late = {x["gid"] for x in sched if x["home"] in now["ids"] and x["away"] in now["ids"] and day(x) <= today - dt.timedelta(2) and x["status"] not in OFF} - now["gids"]
    want(len(late) <= LATE, f"stale: {len(late)} D1 games of two or more days ago are not in the site's files")
    for f in ("march", "wins", "big-games", "best-games", "players", "translate", "risers", "portal", "shooters", "roster", "wild", "matchups"):
        if f in new:
            want(new[f]["through"] == now["through"], f"{f}: through {new[f]['through']}, but the site's games go through {now['through']}")
            if f in old and f != "translate":
                want(old[f]["through"] <= new[f]["through"], f"{f}: through {new[f]['through']}, behind the {old[f]['through']} now on the page")
    same = lambda f: f in new and f in old and old[f].get("season", now.get("season")) == new[f].get("season", now.get("season"))      # noqa: E731
    if "march" in new:
        d = new["march"]
        t = pd.DataFrame(d["rows"], columns=d["cols"]).set_index("id")
        want(set(t.index) == now["ids"] and t.index.is_unique, f"march: {len(t)} rows for {len(now['ids'])} D1 teams")
        for k, v in SUMS.items():
            want(abs(t[k].sum() - v) <= (2 if k == "title" else 6), f"march: {k} adds up to {t[k].sum():.1f}, not {v}")
        by = t.groupby(t.index.map(now["league"]))
        for c, n in by.size().items():
            for k in ("league_title", "league_first") if n >= 4 else ():
                want(abs(by[k].sum()[c] - 100) <= 2, f"march: {k} in league {c} adds up to {by[k].sum()[c]:.1f}")
        lg = t[t.league_games > 0]
        want(bool((lg.league_w.between(lg.league_now_w - .06, lg.league_games - lg.league_now_l + .06)).all()) and bool((t.league_now_w + t.league_now_l <= t.league_games).all()), "march: a team's projected league wins do not fit its league games")
        for c, x in t.groupby(t.index.map(now["league"])):
            want(abs(x.league_w.sum() - x.league_games.sum() / 2) <= .06 * len(x) and x.league_now_w.sum() == x.league_now_l.sum(), f"march: league {c}'s wins are not half its games")
        odds = t[["in", "r32", "s16", "e8", "f4", "final", "title"]]
        want(bool(((odds >= 0) & (odds <= 100)).all().all() and (odds.diff(axis=1).iloc[:, 1:] <= .11).all().all()), "march: a team goes further than it gets in, or odds outside 0 to 100")
        want(bool((t["in"][t.index.isin(now["out"])] == 0).all()), "march: a team that may not play has a chance")
        want(bool((t.league_title <= t["in"] + .11)[~t.index.isin(now["out"])].all()), "march: a team wins its league more often than it gets in")
        off = [i for i, r in t.iterrows() if (r.now_w, r.now_l) != now["record"].get(i, (0, 0))]
        want(not off, f"march: {len(off)} records differ from the box scores, first team {off[:1]}")
        want(bool(((t.proj_w >= t.now_w) & (t.w_lo <= t.proj_w + .5) & (t.proj_w <= t.w_hi + .5)).all()), "march: projected wins below the wins so far, or outside their band")
        want(bool(((t.wab <= t.now_w) & (t.wab >= -t.now_l)).all()), "march: wins above bubble beyond a team's wins or losses")
        want(bool(t.pts.notna().all()) and abs(t.pts.mean()) <= 3 and t.pts.abs().max() <= 45 and 2 <= d["home_pts"] <= 4.5, "march: a team without its strength in points, or one out of range")
        if same("march"):
            o = pd.DataFrame(old["march"]["rows"], columns=old["march"]["cols"]).set_index("id").reindex(t.index)
            g = now["games"][now["games"].date > old["march"]["through"]]
            n = pd.concat([g.home, g.away]).value_counts().reindex(t.index).fillna(0)
            weeks = max(1, (pd.Timestamp(d["through"]) - pd.Timestamp(old["march"]["through"])).days / 7)
            for k in QUIET:
                move = (t[k] - o[k]).abs()
                far = move[move > QUIET[k] * weeks + PLAYED[k] * n]
                want(far.empty, f"march: {k} moved {far.max():.1f} points for team {far.idxmax() if len(far) else ''}, more than its new games explain ({len(far)} teams)")
            want((t["in"] - o["in"]).abs().mean() <= SHIFT * weeks, f"march: the average team's odds moved {(t['in'] - o['in']).abs().mean():.1f} points")
        bad += gate_stakes(new, now, sched, today)
    if "best-games" in new:
        d = new["best-games"]
        at = {c: i for i, c in enumerate(d["cols"])}
        for k in ("season", "week", "all", "march"):
            s = [r[at["score"]] for r in d[k]]
            want(len(s) >= 40 and s == sorted(s, reverse=True) and 0 < s[-1] and s[0] < 45, f"best-games: {k} is short, out of order or out of range")
            want(len({(r[at["gid"]], r[at["player_id"]]) for r in d[k]}) == len(s), f"best-games: {k} has a game twice")
            want(all(r[at["pts"]] <= r[at["team_pts"]] and r[at["min"]] <= 70 for r in d[k]), f"best-games: {k} has a line that cannot be")
        want("roles" in d, f"best-games: under {LISTED:.0%} of the season's box scores name five starters, so starters and bench can't be told apart")
        if "roles" in d:                                                         # starters and bench: the same list cut in two, less the box scores that don't name a five
            key = lambda r: (r[at["gid"]], r[at["player_id"]])                   # noqa: E731
            for k in ("season", "week", "all", "march"):
                L = {w: d["roles"][w][k] for w in ("start", "bench")}
                S = {w: [key(r) for r in q] for w, q in L.items()}
                want(all(q == sorted(q, key=lambda r: -r[-1]) for q in L.values()) and all(len(q) >= (1 if k == "week" else 40) for q in L.values()), f"best-games: {k} by role is short or out of order")
                want(len(set(S["start"] + S["bench"])) == len(S["start"] + S["bench"]), f"best-games: {k} has a man starting and coming off the bench in one game")
                whole, lost = [key(r) for r in d[k]], set(S["start"] + S["bench"])
                lost = sum(r not in lost for r in whole)
                want(lost <= (.35 if k in ("all", "march") else .1) * len(whole), f"best-games: {lost} of the {len(whole)} in {k} are in neither the starters' nor the bench's list")
        if "best-games" in old:
            o = old["best-games"]
            want(d["scored"] >= o["scored"], f"best-games: {d['scored']} lines scored, down from {o['scored']}")
            want(d["all"][0][-1] >= o["all"][0][-1] - .15, "best-games: the best game on record is gone")
    if "players" in new:
        d = new["players"]
        men = d["players"]
        has = lambda x, k: sum(k in r for r in x.values())                    # noqa: E731
        want(set(men) <= now["men"], "players: a man who is not in this season's file")
        nba, nxt = [r["nba"] for r in men.values() if "nba" in r], [r["next"] for r in men.values() if "next" in r]
        want(all(0 <= b <= a + .11 and a <= 100 for a, b in nba), "players: a chance outside 0 to 100, or likelier to stick than to play")
        want(all(lo < v < hi for v, lo, hi in nxt), "players: a next season outside its band")
        want(4 < np.mean([a for a, _ in nba] or [0]) < 12, f"players: the average chance is {np.mean([a for a, _ in nba] or [0]):.1f}")
        if same("players"):
            o = old["players"]
            want(d["rated"] >= KEEP["rated"] * o["rated"], f"players: {d['rated']} men rated, down from {o['rated']}")
            for k in ("nba", "next", "start"):
                want(has(men, k) >= KEEP[k] * has(o["players"], k), f"players: {has(men, k)} men have {k}, down from {has(o['players'], k)}")
            for k, most in (("nba", 3), ("next", 1)):
                move = [abs(r[k][0] - o["players"][i][k][0]) for i, r in men.items() if k in r and k in o["players"].get(i, {})]
                want(move and np.mean(move) <= most, f"players: {k} moved {np.mean(move or [0]):.1f} for the average man")
    if "translate" in new:
        d = new["translate"]
        want(len(d["men"]) and set(d["men"]) <= now["men"], "translate: no men, or a man who is not in this season's file")
        want(len(d["leagues"]) >= 25 and all(v is not None and abs(v) < 40 for v in d["leagues"].values()), "translate: a league is missing or has no rating")
        want(abs(sum(w for w, _ in d["parts"]) - 1) < .001 and all(s in p for _, p in d["parts"] for s in SHOW) and all(m[10] is not None and abs(m[10]) < 25 for m in d["men"].values()), "translate: its weights do not add up, or a man without the rating he is on pace for")
        if "translate" in old and same("players"):
            want(len(d["men"]) >= KEEP["men"] * len(old["translate"]["men"]), f"translate: {len(d['men'])} men, down from {len(old['translate']['men'])}")
    if "made" in new:
        d = new["made"]
        want(set(d["teams"]) == now["ids"], f"made: {len(d['teams'])} of {len(now['ids'])} D1 teams")
        men = d["cols"].index("men")
        gap = [r[men] - now["net"][t] for t, r in d["teams"].items() if r[-1] and t in now["net"]]
        want(all(abs(r[men] - sum(v for _, v in r[-1])) <= 5 for r in d["teams"].values()), "made: a team's men and their total do not agree")      # the men too small to list: 3.1 at most in 16 seasons
        came = [sum(r[d["cols"].index(c)] for c in CAME) for r in d["teams"].values() if r[d["cols"].index("ret")] is not None]
        want(len(came) > 300 and all(abs(v - 100) <= .3 for v in came), "made: a team's returners, transfers, freshmen and other newcomers are not all its minutes")
        want(len(gap) > 300 and np.sqrt(np.mean(np.square(gap))) < 3.2, f"made: the men of {len(gap)} teams miss their rating by {np.sqrt(np.mean(np.square(gap or [99]))):.1f}")
    if "twins" in new:
        want(set(new["twins"]["teams"]) == now["ids"] and all(len(v) == 3 for v in new["twins"]["teams"].values()), "twins: a team without its three")
        want(all(len(x) == 7 for v in new["twins"]["teams"].values() for x in v) and all(0 < v[0][6] <= v[1][6] <= v[2][6] < 15 for v in new["twins"]["teams"].values() if len(v) == 3), "twins: the nearest is not first, or no distance")
    if "risers" in new:
        bad += gate_classes(new, {f: old[f] for f in ("risers", "portal") if same(f)}, now)
    if "shooters" in new:
        bad += gate_shooters(new["shooters"], old["shooters"] if same("shooters") else None, now)
    if "roster" in new:
        bad += gate_roster(new["roster"], old["roster"] if same("roster") else None, now)
        at = {i: v["next"][0] for i, v in new.get("players", {}).get("players", {}).items() if "next" in v}
        off = [i for i, v in at.items() if i not in new["roster"]["men"] or abs(new["roster"]["men"][i][2] - v) > .0502]
        want(not off, f"roster: {len(off)} men have another rating for next season than on their own page")
    if "wild" in new:
        bad += W.gate(new["wild"], old["wild"] if same("wild") else None, now)
    if "matchups" in new:
        bad += X.gate(new["matchups"], old["matchups"] if same("matchups") else None, now)
    return bad


def gate_stakes(new, now, sched, today):
    """Wins needed and biggest games against March odds, which they share their runs with, and against themselves."""
    bad, march, W, B = [], new["march"], new.get("wins"), new.get("big-games")
    if not W or not B:
        return ["march: without wins needed or biggest games, which come from the same runs"]
    want = lambda ok, why: None if ok else bad.append(why)                       # noqa: E731
    m = pd.DataFrame(march["rows"], columns=march["cols"]).set_index("id")
    want(march["sims"] == W["runs"] == B["runs"], "wins and big-games: not from the runs March odds are from")
    t = pd.DataFrame.from_dict(W["teams"], orient="index").reindex(m.index)
    want(set(W["teams"]) == set(m.index) and bool((t[["w", "l", "proj", "in"]].values == m[["now_w", "now_l", "proj_w", "in"]].values).all()), "wins: a team's record or odds are not the ones on March odds")
    want(all(v["nd1"] == now["others"].get(i, 0) for i, v in W["teams"].items()), "wins: wins over other teams differ from the box scores")
    for i, v in W["teams"].items():
        p, at = v["pct"], lambda n: v["pct"][n - v["lo"]] if 0 <= n - v["lo"] < len(v["pct"]) else -1      # noqa: B023,E731
        ok = p and p == sorted(p) and 0 <= p[0] and p[-1] <= 100 and v["w"] <= v["lo"] and v["lo"] + len(p) - 1 <= v["games"] <= 40 and p[0] - 1 <= v["in"] <= p[-1] + 1
        ok = ok and all((v[n] is None) == (v[c] is None) and (v[n] is None or (at(v[n]) >= x and 0 <= v[c] <= 100 and (v[n] == v["lo"] or at(v[n] - 1) < x))) for n, c, x in (("n50", "p50", 50), ("n90", "p90", 90)))
        want(ok, f"wins: team {i}'s chances do not rise with its wins, or its lines do not fit them") if len(bad) < 12 else None
    left = {x["gid"] for x in sched} - now["gids"]
    first, last = B["window"]
    want(first == today.isoformat() and last == (today + dt.timedelta(6)).isoformat(), f"big-games: the week is {first} to {last}, today is {today}")

    def fits(p, was, won, lost):                                                # what he has now is what the two results leave, by their chances
        return None not in (p, was, won, lost) and all(0 <= x <= 100 for x in (p, was, won, lost)) and abs(p * won + (100 - p) * lost - 100 * was) <= 20
    for k, c in (("field", "in"), ("league", "league_first")):
        r = pd.DataFrame(B[k], columns=B["cols"])
        want(bool(r.date.between(first, last).all()) and set(r.gid) <= left and r.move.is_monotonic_decreasing and r.gid.is_unique, f"big-games: {k} is out of order, or has a game that is not this week's")
        want(all(x.h_now == m[c].get(x.home) and x.a_now == m[c].get(x.away) for x in r.itertuples()), f"big-games: {k} odds are not the ones on March odds")
        want(all(fits(x.home_win, x.h_now, x.h_win, x.h_loss) and fits(100 - x.home_win, x.a_now, x.a_win, x.a_loss) for x in r.itertuples()), f"big-games: a win and a loss do not average to a team's {k} odds")
    for c, v in B["races"].items():
        r, lg = pd.DataFrame(v, columns=B["cols"]), now["league"]
        want(len(r) <= M.RACE and r.gid.is_unique and set(r.gid) <= left and r.move.is_monotonic_decreasing and all(lg.get(x.home) == lg.get(x.away) == c and x.h_now == m.league_first.get(x.home) and x.a_now == m.league_first.get(x.away)
             and fits(x.home_win, x.h_now, x.h_win, x.h_loss) and fits(100 - x.home_win, x.a_now, x.a_win, x.a_loss) for x in r.itertuples()), f"big-games: the race in league {c} does not fit March odds")
    T = [(i, dict(zip(B["team_cols"], r))) for i, v in B["teams"].items() for r in v]
    want(all(len(v) <= 5 for v in B["teams"].values()) and all(r["gid"] in left and fits(r["win_chance"], m["in"].get(i), r["if_win"], r["if_loss"]) for i, r in T), "big-games: a team's own list does not fit its odds")
    if now["said"]["through"] == B["through"]:                                  # one of the two can be a night behind the other
        here = {r[B["cols"].index("gid")]: r[B["cols"].index("home_win")] for k in ("field", "league") for r in B[k]}
        far = {g: abs(v - now["said"]["win"][g]) for g, v in here.items() if g in now["said"]["win"]}
        want(max(far.values(), default=0) <= SAME, f"big-games: {sum(v > SAME for v in far.values())} games have another chance than on the Predictions tab, by up to {max(far.values(), default=0):.0f} points")
    return bad


def gate_classes(new, old, now):
    bad, d, p = [], new["risers"], new["portal"]
    want = lambda ok, why: None if ok else bad.append(why)                       # noqa: E731
    f, i = (pd.DataFrame(d[k]["players"], columns=d[k]["cols"]) for k in ("fresh", "improved"))
    want(set(f.id) | set(i.id) <= now["men"] and f.id.is_unique and i.id.is_unique, "risers: a man twice, or not in this season's file")
    want(len(f) >= 100 and f.class_rank.is_monotonic_increasing and list(f.class_rank[:100]) == list(range(1, 101)) and f.savant_value.is_monotonic_decreasing, "risers: the freshmen are out of order")
    want(len(i) >= 100 and i.gain_over_expected.is_monotonic_decreasing and bool((i.minutes_pct >= 100 * K.REGULAR - 1).all()), "risers: the most improved are short, out of order or hardly play")
    want(bool(((i.rating_pace - i.rating_expected - i.gain_over_expected).abs() <= .11).all()), "risers: a gain is not his pace less what was expected")
    want(bool(((i.rating_pace - i.rating_now).abs() <= 8).all() and i.gain_over_expected.between(-1, 15).all()), "risers: a pace far from his rating, or a gain out of range")
    want(all(abs(now["rate"][m] - r) <= .051 for m, r in zip(i.id, i.page_now) if m in now["rate"]), "risers: a rating that is not the one on his page")
    side = lambda k: pd.DataFrame({t: v[k] for t, v in p["teams"].items() if k in v}).T        # noqa: E731
    a, b = side("in"), side("out")
    want(set(p["teams"]) <= now["ids"] | set(b.index) and a.n.sum() == b.n.sum() and all(abs(a[k].sum() - b[k].sum()) <= 6 for k in ("add", "exp", "pace")), "portal: the men who came and the men who left do not add up to the same")
    for t, v in p["teams"].items():
        men = pd.DataFrame(v.get("men", []), columns=p["men_cols"])
        x, slack = v.get("in", dict(n=0, add=0, exp=0, pace=0, gain=0)), .06 * len(men) + .1
        ok = len(men) == x["n"] and abs(men.points.sum() - x["add"]) <= slack and abs(men.expected_points.sum() - x["exp"]) <= slack and abs(x["pace"] - x["exp"] - x["gain"]) <= .16
        ok = ok and set(men.id) <= now["men"] and bool(((men.rating.fillna(0).astype(float) * men.minutes_pct / 100 - men.points).abs() <= .06 + .006 * men.rating.fillna(0).astype(float).abs() + .06 * men.minutes_pct / 100).all())
        want(ok, f"portal: team {t}'s men do not add up") if len(bad) < 12 else None
    if "risers" in old:
        o = old["risers"]
        for k, n in (("fresh", "fresh"), ("improved", "improved")):
            want(d[k]["of"] >= KEEP[n] * o[k]["of"], f"risers: {d[k]['of']} men in {k}, down from {o[k]['of']}")
            was = pd.DataFrame(o[k]["players"], columns=o[k]["cols"]).set_index("id").rating_pace.astype(float)
            x = pd.DataFrame(d[k]["players"], columns=d[k]["cols"]).set_index("id").rating_pace.astype(float)
            want((x - was).abs().mean() <= 1, f"risers: {k} paces moved {(x - was).abs().mean():.1f} for the average man")
    if "portal" in old:
        was = pd.DataFrame({t: v["in"] for t, v in old["portal"]["teams"].items() if "in" in v}).T
        want(a.n.sum() >= KEEP["moved"] * was.n.sum(), f"portal: {a.n.sum():.0f} men, down from {was.n.sum():.0f}")
        want((a.pace - was.pace).abs().mean() <= 1, f"portal: the average school's pace moved {(a.pace - was.pace).abs().mean():.1f} points")
    if "made" in new:
        at, says = new["made"]["cols"].index("parts"), {t: dict(r[-1]) for t, r in new["made"]["teams"].items()}
        off = [m[0] for t, v in p["teams"].items() for m in v.get("men", []) if says.get(t, {}).get(m[0], m[8]) != m[8]]
        want(at == len(new["made"]["cols"]) - 1 and not off, f"portal: {len(off)} men add other points than on their team's page")
    return bad


def weeks_since(new, old):
    return max(1, (pd.Timestamp(new["through"]) - pd.Timestamp(old["through"])).days / 7)


# How far the average number may move in a week. The most seen in a week of 2025-26 from Dec 23 on: .24, .69, .18 and .85
STEP = dict(three_real=.6, ft_real=1.7, stay_r=.5, p=2.2)


def gate_shooters(d, old, now):
    bad = []
    want = lambda ok, why: None if ok else bad.append(why)                       # noqa: E731
    x = pd.DataFrame(d["players"], columns=d["cols"]).set_index("id")
    want(len(x) >= 1500 and x.index.is_unique and set(x.index) <= now["men"], "shooters: too few men, a man twice, or not in this season's file")
    want(30 < d["league"]["threes"] < 38 and 66 < d["league"]["free_throws"] < 78, "shooters: the country's percentages are out of range")
    for k, floor, lo, hi, wide in (("three", d["floor"]["threes"], 18, 48, 8), ("ft", d["floor"]["free_throws"], 25, 97, 25)):
        m, t, r, a, b = (x[f"{k}_{c}"].astype(float) for c in ("made", "tries", "real", "low", "high"))
        want([(int(m[i]), int(t[i])) for i in x.index] == [now["shots"].get(i, {}).get(k) for i in x.index], f"shooters: {k} makes and tries differ from the box scores")
        want(bool((r.notna() == (t >= floor)).all() and (a.notna() == r.notna()).all() and (b.notna() == r.notna()).all()), f"shooters: a {k} percentage on too few tries, or none on enough")
        q = r.notna()
        want(bool(((a < r) & (r < b) & r.between(lo, hi) & (b - a <= wide))[q].all()), f"shooters: a {k} percentage out of range, or outside its own")
        if old:
            was = pd.DataFrame(old["players"], columns=old["cols"]).set_index("id")[f"{k}_real"].astype(float)
            want((r - was).abs().mean() <= STEP[k + "_real"] * weeks_since(d, old), f"shooters: {k} percentages moved {(r - was).abs().mean():.1f} for the average man")
    want(x.three_real.fillna(0).astype(float).is_monotonic_decreasing, "shooters: out of order")
    want(not old or len(x) >= KEEP["shooters"] * len(old["players"]), f"shooters: {len(x)} men, down from {len(old['players']) if old else 0}")
    return bad


def gate_roster(d, old, now):
    bad = []
    want = lambda ok, why: None if ok else bad.append(why)                       # noqa: E731
    men, t = pd.DataFrame.from_dict(d["men"], orient="index", columns=["team", "cls", *R.KNOWN]), pd.DataFrame.from_dict(d["teams"], orient="index")
    want(len(men) >= 3500 and set(men.index) <= now["men"] and set(men.team) <= set(t.index) == now["ids"], "roster: too few men, one not in this season's file, or a team missing")
    v = men[R.KNOWN].astype(float)
    want(bool(np.isfinite(v.values).all() and np.isfinite(t.values.astype(float)).all() and v.stay_r.between(-15, 25).all() and v.move_r.between(-15, 25).all() and (v.move_rp > 0).all()), "roster: a man or a team without a number, or out of range")
    want(d["b"] == 1 and -.6 < d["star"] <= 0 and len(d["range"]) == d["fill"]["n"] + 1 and all(lo < 0 < hi for lo, hi in [*d["range"], *d["man_range"].values(), d["change"][2:]]), "roster: its own weights are out of range")
    want(set(d["pros"]) <= set(men.index[~men.cls.isin(["Sr", "Gr"])]) and len(d["pros"]) <= 40, "roster: a likely pro who is a senior or not on a team, or too many of them")
    want(np.corrcoef(t.p.astype(float), pd.Series(now["net"]).reindex(t.index).astype(float))[0, 1] >= .9, "roster: the teams' strengths are not the site's")
    if set(men.team) <= set(t.index) and not bad:
        gap = np.array([R.project(d, i, g.index) - t.p[i] for i, g in men.groupby("team")])     # everyone back, a year older
        want(1 <= gap.mean() <= 8 and np.abs(gap).max() <= 25, f"roster: teams with everyone back are {gap.mean():.1f} better, one by {np.abs(gap).max():.0f}")
    if old:
        was = pd.DataFrame.from_dict(old["men"], orient="index", columns=men.columns)
        want(len(men) >= KEEP["roster"] * len(was), f"roster: {len(men)} men, down from {len(was)}")
        for k, move in (("stay_r", (v.stay_r - was.stay_r.astype(float)).abs().mean()), ("p", (t.p - pd.DataFrame.from_dict(old["teams"], orient="index").p).abs().mean())):
            want(move <= STEP[k] * weeks_since(d, old), f"roster: {k} moved {move:.1f} on average")
    return bad


# ---------- the morning ----------
def build(season, today, sched, sims=M.SIMS):
    """-> ({file: document}, why march was left alone or None)"""
    g = scores(season)
    through, held = g.date.max().date().isoformat(), None
    games, first = M.coming(sched, season, today.isoformat())
    hold = min(first or "9", f"{D.year(season) + 1}-{HOLD}")
    facts, parts = roster(season)
    before = g[g.postseason == 0]
    new = {"best-games": best_games(season, g), "players": headed(season, through, form(before)), "translate": translate(season, through), "made": made(season, facts, parts), "twins": twins(season, facts), **K.docs(season, through), **S.docs(season, through), **R.docs(season, through), **W.docs(season, through, rate(g)), **X.docs(season, through, g)}
    if today.isoformat() >= hold:
        held = f"March odds, wins needed and biggest games held since {hold}: league tournaments"
    else:
        new |= M.docs(season, today.isoformat(), games, sims=sims)
    return new, held


def name(f, season):
    return (f"{f}-{season}" if f in ("made", "wild", "best-games-of") else f) + ".json.gz"


def publish(new, out, season):
    """All or nothing: every file is written beside its place first."""
    os.makedirs(out, exist_ok=True)
    for f, d in new.items():
        with open(os.path.join(out, name(f, season) + ".part"), "wb") as h:
            h.write(D.pack(d))
    for f in new:
        p = os.path.join(out, name(f, season))
        os.replace(p + ".part", p)


def run(season, today, sched=None, out=D.OUT, old=None, sims=M.SIMS):
    """-> what happened, in a line. SystemExit with the reasons, and nothing written, when the gate says no."""
    y, now = D.year(season), today.isoformat()
    if not f"{y}-{START}" <= now < f"{y + 1}-{STOP}":
        return f"waits: this runs from {START} to {STOP}, today is {now}"
    here = site(season) | {"season": season}
    if sched is None:
        sched = schedule(season, dt.date.fromisoformat(here["through"]) - dt.timedelta(3), today)
    new, held = build(season, today, sched, sims)
    old = old or out
    was = {f: D.load(p) for f in new for p in [os.path.join(old, name(f, season))] if os.path.exists(p)}
    bad = gate(new, was, here, sched, today)
    if bad:
        raise SystemExit("next: nothing published. " + "; ".join(bad))
    publish(new, out, season)
    return f"{len(new)} files through {here['through']}" + (f". {held}" if held else "")


def main(a):
    if "--best" in a:                                                           # and its best games, the same day
        s = a[a.index("--best") + 1]
        if s >= D.NOW:
            raise SystemExit(f"best: {s} is not over")
        return publish({"best-games-of": best_of(s)}, a[a.index("--out") + 1] if "--out" in a else D.OUT, s)
    if "--made" in a:                                                           # a finished season's made file, once a year
        s = a[a.index("--made") + 1]
        return publish({"made": made(s, *roster(s))}, a[a.index("--out") + 1] if "--out" in a else D.OUT, s)
    val = lambda k, d=None: a[a.index(k) + 1] if k in a else d                   # noqa: E731
    today = dt.date.fromisoformat(val("--today")) if "--today" in a else dt.datetime.now(ZoneInfo("America/New_York")).date()
    sched = None
    if val("--sched"):
        with open(val("--sched")) as f:
            sched = json.load(f)
    try:
        print("next:", run(D.NOW, today, sched, val("--out", D.OUT), val("--old"), int(val("--sims", M.SIMS))))
    except SystemExit as e:
        if os.environ.get("RUNNER_TEMP"):
            with open(os.path.join(os.environ["RUNNER_TEMP"], "control-room-detail"), "w") as f:      # what the Control Room will say
                f.write(str(e))
        raise


if __name__ == "__main__":
    main(sys.argv[1:])
