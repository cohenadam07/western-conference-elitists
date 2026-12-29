"""
next_refresh.py: the files behind CBB Savant's March odds, Best games, NBA chances, What's next and What a team is made of
(public/cbb/next/), rebuilt each morning (college-basketball-next.yml) from the season's committed files.

    python3 next_refresh.py [--today D] [--sched FILE] [--out DIR] [--old DIR] [--sims N]      about a minute, and the schedule

Rebuilt: march, best-games, players, translate, twins and made-<this season>. Not rebuilt: a finished season's made file and home
court, which cannot change during a season. Nothing is fitted: what finished seasons taught is in seed/next/ (next_freeze.py, once
a year), and the forecast ratings are forecast.py's own. The simulator's seed is fixed, so the same inputs give the same bytes.

The gate (gate, below) runs before anything is written. If one check fails the run exits 1 with the reasons and every file stays as it
was. --out writes somewhere else (a dry run). Exit 0 with "waits" outside START to STOP.

What it will not say: March odds stop on the morning of the first league tournament game (HOLD). The simulator plays every league
tournament from its start, so it cannot know who is already out, and the page keeps the last odds made before them, with their date.
"""
import datetime as dt
import json
import os
import sys
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

import next_data as D
import next_march as M
import next_players as P
from next_data import num

START = "12-20"               # the player models learned from seasons cut at Dec 23: much earlier they have not been tested
STOP = "04-15"
HOLD = "03-01"                # league tournaments have begun by about this day, whatever the schedule's notes say
SHOW = ["mpg", "ppg", "rpg", "apg", "usg", "ts", "fg3", "prtg"]                   # the translator's lines, and each one's sample
SAMPLES = dict(mpg="mins", ppg="mins", rpg="mins", apg="mins", usg="poss", ts="n_ts", fg3="n_fg3", prtg="poss")
STYLE = dict(efg=1, tov=1, orb=1, ftr=.6, oefg=1, otov=1, drb=1, oftr=.6, tempo=1.2, r3=1.2, or3=.6, ht=1.2, exp=.6, gap=.8)     # a twin's likeness: each part's weight
LABELS = dict(efg="shooting", tov="turnovers", orb="offensive boards", ftr="free throws", oefg="opponents' shooting", otov="turnovers forced", drb="defensive boards",
              oftr="fouling", tempo="pace", r3="threes taken", or3="threes allowed", ht="height", exp="experience", gap="a one-man team")
MADE = ["ht", "ht_big", "ht_small", "exp", "ret", "back", "new_tr", "fr", "bench", "star1", "star2"]
GAME = ["season", "gid", "date", "player_id", "player", "team_id", "opponent_id", "site", "min", "pts", "reb", "ast", "stl", "blk", "tov", "team_pts", "opp_pts", "postseason", "score"]


# ---------- single games and the last five ----------
def scores(season):
    """Every D1 box line with its score: points better than an average D1 player would have been in the same possessions, opponent and
    site held still. research/cbb-next/games/RESULTS.md; the values were fitted on 2009-10 to 2020-21."""
    w, T = D.frozen("games"), D.teams(season).set_index("id")
    ev = list(w["value"])
    p = D.logs(season)
    p = p[(p.non_d1 == 0) & p.team_id.isin(T.index) & p.opponent_id.isin(T.index)]
    t = p.groupby(["gid", "team_id"]).agg(**{k: (k, "sum") for k in ev}, tmin=("min", "sum"), scored=("team_pts", "first"), used=("fga", "size")).reset_index()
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
    return p.sort_values(["date", "gid", "team_id", "player_id"], ignore_index=True)


def rows(x, season):
    who = D.players(season).set_index("id").name
    x = x.assign(player=x.player_id.map(who), date=x.date.dt.strftime("%Y-%m-%d"))
    return [[r[c] if isinstance(r[c], str) else round(float(r[c]), 4) if c == "score" else int(r[c]) for c in GAME] for r in x[GAME].to_dict("records")]


def best(x, n):
    return x.sort_values("score", ascending=False, kind="stable").head(n)


def best_games(season, g):
    old, last = D.frozen("games"), g.date.max()
    tidy = lambda q: [r[:-1] + [round(r[-1], 1)] for r in q]                    # noqa: E731
    top = lambda q, n: tidy(sorted(q, key=lambda r: -r[-1])[:n])                # noqa: E731
    return dict(through=last.date().isoformat(), cols=GAME, season=tidy(rows(best(g, 100), season)), week=tidy(rows(best(g[g.date > last - pd.Timedelta(days=7)], 40), season)),
                all=top(old["all"] + rows(best(g, 100), season), 100), march=top(old["march"] + rows(best(g[g.postseason == 1], 50), season), 50), scored=old["scored"] + len(g))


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
    for r in a[(a.cg <= 3) & (a.mins >= 50)].sort_values("next", ascending=False, kind="stable").itertuples():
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
    stats, a, old = D.frozen("translate")["stats"], carried(season), carried(D.before(season))
    sig = lambda v: None if v is None or not np.isfinite(float(v)) else float(f"{float(v):.4g}")      # noqa: E731
    ask, men = sorted({*SAMPLES.values()}), {}
    net = a.drop_duplicates("team").groupby("conf").conf_net.first().sort_values(ascending=False, kind="stable")
    for r in a[(a.mins >= 100) & ~a.cls.isin(["Sr", "Gr"])].itertuples():
        was = old.loc[r.Index] if r.Index in old.index else None
        men[r.Index] = [r.pos if isinstance(r.pos, str) else None, sig(r.ht), r.cls if isinstance(r.cls, str) else None, sig(r.conf_net), sig(r.net), sig(r.share),
                        [sig(getattr(r, s)) for s in SHOW], [sig(getattr(r, s)) for s in ask], *([None] * 2 if was is None else [[sig(was[s]) for s in k] for k in (SHOW, ask)])]
    return dict(through=through, show=SHOW, samples=ask, stats=stats, leagues={c: num(v) for c, v in net.items()}, men=men)


# ---------- what a team is made of, and its twins ----------
def tall(m, most):
    """The mean height of the tallest (or shortest) two spots on the floor: 40% of the team's minutes."""
    x = m.dropna(subset=["ht"]).sort_values(["ht", "player_id"], ascending=[not most, True])
    w = x["min"].values.astype(float)
    return float((np.diff(np.r_[0, np.minimum(np.cumsum(w), .4 * w.sum())]) * x.ht.values).sum() / (.4 * w.sum()))


def roster(season):
    """(the facts of every D1 team, {team: [[man, his points per 100: his player rating x his share of the minutes]]})"""
    d, before = D.logs(season), D.before(season)
    ok = d.groupby(["gid", "team_id"]).starter.transform("sum") == 5              # games whose five starters are listed
    k = d.groupby(["team_id", "player_id"])
    m = pd.DataFrame(dict(min=k["min"].sum(), bench=d[ok & (d.starter == 0)].groupby(["team_id", "player_id"])["min"].sum(), listed=d[ok].groupby(["team_id", "player_id"])["min"].sum())).reset_index()
    who = D.players(season).drop_duplicates("id").set_index("id")
    for c in ("cls", "ht", "prtg"):
        m[c] = m.player_id.map(who[c])
    v = D.frame("cbcs", "data", "roster_moves", season).astype(dict(team=str, player=str)).drop_duplicates(["team", "player"]).set_index(["team", "player"]).source
    m["src"], m["c"] = v.reindex(pd.MultiIndex.from_frame(m[["team_id", "player_id"]])).values, m.cls.map(P.CLASS)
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
            r.update(exp=np.average(x.c[x.c.notna()], weights=w[x.c.notna()]), fr=part(x.cls == "Fr"))
        if known("src") > .9:
            r.update(ret=part(x.src == "returning"), new_tr=part(x.src == "transfer"))
        if x.listed.sum() > .5 * T:
            r["bench"] = 100 * x.bench.sum() / x.listed.sum()
        if t in had:
            r["back"] = 100 * q[t][q[t].index.isin(x.player_id)].sum() / q[t].sum()
        p = (x.prtg.astype(float) * w / T * 5).set_axis(x.player_id).sort_values(ascending=False, kind="stable")
        full = (x.prtg.astype(float).fillna(-6) * w / T * 5).sort_values(ascending=False)
        good, r["gap"] = full.clip(lower=0).sum(), full.iloc[0] - full.iloc[1:5].mean()
        if full.sum() >= 5:                                                     # one man's share of the good means little on a team near average
            r["star1"], r["star2"] = 100 * full.iloc[0] / good, 100 * full.iloc[:2].clip(lower=0).sum() / good
        out[t] = r
        parts[t] = [[i, num(v)] for i, v in p[p.index.isin(x.player_id[w / T * 5 >= .1])].dropna().items()]
    return pd.DataFrame.from_dict(out, orient="index"), parts


def made(season, facts, parts):
    return dict(season=season, cols=MADE + ["parts"], teams={t: [num(r[c], 2 if c == "exp" else 1) for c in MADE] + [parts[t]] for t, r in facts.iterrows()})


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
        near = mine[np.argsort((((old[mine] - a) * w) ** 2).sum(1), kind="stable")[:3]]
        out[t] = []
        for i in near:
            x, y = a[2:], old[i][2:]
            gap = np.abs(x - y)
            both = sorted((j for j in range(len(keys)) if abs(x[j]) >= .8 and x[j] * y[j] > 0 and gap[j] < .8), key=lambda j: -min(abs(x[j]), abs(y[j])))
            far = int(gap.argmax())
            out[t].append([*past[i][:4], [[keys[j], "+" if x[j] > 0 else "-"] for j in both[:3]], [keys[far], "+" if x[far] > y[far] else "-"]])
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
KEEP = dict(rated=.97, next=.97, men=.97, nba=.9, start=.9)     # the share of last time's men a new file must still have
QUIET, PLAYED = dict(title=6, **{"in": 10}), dict(title=4, **{"in": 22})     # points a team's odds may move in a week with no game of its own, and more for each game
SHIFT = 6                     # and the average team's odds of getting in. The most seen over 30 weeks of three seasons: 10 and 27, 40 after one game
#                               and two; 3 and 6 for the title; 2.7 for the average team
LATE = 5                      # D1 games of two or more days ago that the site's files may lack
SUMS = {"in": 100 * M.FIELD, "r32": 3200, "s16": 1600, "e8": 800, "f4": 400, "final": 200, "title": 100}
OFF = ["STATUS_POSTPONED", "STATUS_CANCELED"]


def site(season):
    """What the site itself has this morning, counted from the men's box lines (the odds count the games file)."""
    p, ids = D.logs(season), set(D.teams(season).id)
    p = p[(p.non_d1 == 0) & (p.postseason == 0)].drop_duplicates(["gid", "team_id"])
    won = p.team_pts > p.opp_pts
    return dict(ids=ids, gids=set(D.games(season).gid), men=set(D.players(season).id), through=D.logs(season).query("non_d1 == 0").date.max().date().isoformat(),
                record={t: (int(won[i].sum()), int((~won[i]).sum())) for t, i in p.groupby("team_id").groups.items()}, league=D.league(season), out=M.ineligible(season),
                net=dict(zip(D.teams(season).id, D.teams(season).net)), games=D.games(season)[["date", "home", "away"]])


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
    for f in ("march", "best-games", "players", "translate"):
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
        odds = t[["in", "r32", "s16", "e8", "f4", "final", "title"]]
        want(bool(((odds >= 0) & (odds <= 100)).all().all() and (odds.diff(axis=1).iloc[:, 1:] <= .11).all().all()), "march: a team goes further than it gets in, or odds outside 0 to 100")
        want(bool((t["in"][t.index.isin(now["out"])] == 0).all()), "march: a team that may not play has a chance")
        want(bool((t.league_title <= t["in"] + .11)[~t.index.isin(now["out"])].all()), "march: a team wins its league more often than it gets in")
        off = [i for i, r in t.iterrows() if (r.now_w, r.now_l) != now["record"].get(i, (0, 0))]
        want(not off, f"march: {len(off)} records differ from the box scores, first team {off[:1]}")
        want(bool(((t.proj_w >= t.now_w) & (t.w_lo <= t.proj_w + .5) & (t.proj_w <= t.w_hi + .5)).all()), "march: projected wins below the wins so far, or outside their band")
        want(bool(((t.wab <= t.now_w) & (t.wab >= -t.now_l)).all()), "march: wins above bubble beyond a team's wins or losses")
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
    if "best-games" in new:
        d = new["best-games"]
        at = {c: i for i, c in enumerate(d["cols"])}
        for k in ("season", "week", "all", "march"):
            s = [r[at["score"]] for r in d[k]]
            want(len(s) >= 40 and s == sorted(s, reverse=True) and 0 < s[-1] and s[0] < 45, f"best-games: {k} is short, out of order or out of range")
            want(len({(r[at["gid"]], r[at["player_id"]]) for r in d[k]}) == len(s), f"best-games: {k} has a game twice")
            want(all(r[at["pts"]] <= r[at["team_pts"]] and r[at["min"]] <= 70 for r in d[k]), f"best-games: {k} has a line that cannot be")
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
        if "translate" in old and same("players"):
            want(len(d["men"]) >= KEEP["men"] * len(old["translate"]["men"]), f"translate: {len(d['men'])} men, down from {len(old['translate']['men'])}")
    if "made" in new:
        d = new["made"]
        want(set(d["teams"]) == now["ids"], f"made: {len(d['teams'])} of {len(now['ids'])} D1 teams")
        gap = [sum(v for _, v in r[-1]) - now["net"][t] for t, r in d["teams"].items() if r[-1] and t in now["net"]]
        want(len(gap) > 300 and np.sqrt(np.mean(np.square(gap))) < 3.2, f"made: the men of {len(gap)} teams miss their rating by {np.sqrt(np.mean(np.square(gap or [99]))):.1f}")
    if "twins" in new:
        want(set(new["twins"]["teams"]) == now["ids"] and all(len(v) == 3 for v in new["twins"]["teams"].values()), "twins: a team without its three")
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
    new = {"best-games": best_games(season, g), "players": headed(season, through, form(before)), "translate": translate(season, through), "made": made(season, facts, parts), "twins": twins(season, facts)}
    if today.isoformat() >= hold:
        held = f"March odds held since {hold}: league tournaments"
    else:
        new["march"] = M.doc(season, today.isoformat(), games, sims=sims)
    return new, held


def name(f, season):
    return (f"made-{season}" if f == "made" else f) + ".json.gz"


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
