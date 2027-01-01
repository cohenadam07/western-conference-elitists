"""
build.py — the season tables -> public/cbb/, everything the page and the connector read.

    python3 build.py [--public ../../public] 2022-23 2023-24 2024-25 2025-26 2026-27

Every file is gzipped JSON, served as .json by a vercel.json rewrite, and all of it lives in
public/cbb/ so it can move as one folder.

    registry.json           stats, groups, seasons, settle points, the 3P% prior
    index.json              data date, what each season tracks, leaders and top teams for the front page
    search.json             every player and team
    s/<season>.json         the percentile table: every player, every stat, raw and adjusted, with
                            and without garbage time, and the samples. Percentiles are computed from
                            this by public/savant-cbb.js, for the page and the connector alike.
    teams/<season>.json     the all-teams table
    t/<season>/<team>.json  one team-season: roster, results, lineups, pairs, units, game logs, splits
    p/<shard>.json          career rows and comps, by the last two digits of the ESPN id
    games/<season>.json     the Data Room's games table
    rounds/<season>.json    what each tournament game was (finishes.py)

Never here: a birthdate (age only), a Torvik field, a CBBD row.
Deterministic: same inputs, same bytes (mtime=0, sorted keys, no timestamps but `generated`,
which is one value passed in, so a merge-mode refresh can be compared with a full build).
"""
import argparse
import datetime as dt
import gzip
import json
import math
import os
import sys
import time
from collections import defaultdict
from itertools import combinations

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import adjust as AJ  # noqa: E402
import ap_poll as AP  # noqa: E402
from pctile import pct  # noqa: E402  (careers' percentiles as the card prints them, B49)
import aggregate as A  # noqa: E402
import allsavant as AS  # noqa: E402
import cbbd_client as CC  # noqa: E402
import college_value as CV  # noqa: E402
import player_rating as PR  # noqa: E402
import rating_proof as WHY  # noqa: E402
import confidence as CF  # noqa: E402
import config as C  # noqa: E402
import confrec as CR  # noqa: E402
import full_games as FG  # noqa: E402
import ncaa_box as NB  # noqa: E402
import ncaa_class as NCL  # noqa: E402
from placed import placed  # noqa: E402
import positions as PS  # noqa: E402
import ratings as RT  # noqa: E402
import season as SZ  # noqa: E402

PUBLIC = os.path.join(HERE, "..", "..", "public")
COURT_MIN = 0.60            # share of D1 games with clean lineups a season needs to show any of it
# Possessions of pull toward the team, measured by measure.py on 2025-26: split a team's games odd and
# even, shrink one half, score it on the other. Fives 800 (903 units), pairs 1,800 (10,026). The NBA's
# are 843 and 1,221. Threes and fours were not measured; they sit between.
LUCK_K = {5: 800.0, 4: 1000.0, 3: 1300.0, 2: 1800.0}
LINEUP_MIN_POSS = {5: 30, 4: 40, 3: 50, 2: 60}
ON = ("poss", "pts", "fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "oreb", "dreb", "tov", "stl", "blk", "ast")
IH = 6
IA = IH + len(ON)
NI = {k: i for i, k in enumerate(ON)}
HOME = CC.HOME


def rnd(v, d=2):
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    f = round(f, d)
    return int(f) if f == int(f) else f


def jdump(path, doc):
    raw = json.dumps(doc, separators=(",", ":"), sort_keys=False, ensure_ascii=False).encode("utf8")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    path += ".gz"                       # served as .json by the vercel.json rewrite
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(gzip.compress(raw, 9, mtime=0))
    os.replace(tmp, path)
    return os.path.getsize(path)


def load_json(p, default=None):
    try:
        return json.load(open(p))
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- team tables
def team_ratings(season):
    r = load_json(os.path.join(HOME, "ratings", f"{season}.json")) or {"teams": {}}
    return r


def net_table(season):
    return load_json(os.path.join(HOME, "ref", f"net-{season}.json")) or {}


def shot_diet(z):
    """(rim, paint and mid, three) in percent of ALL a team's shots, from its counts by zone, "none" for a two with no place. The
    first two are None when more than placed.UNPLACED_MAX of the twos have none: Hartford's 2022-23 read 59.4% threes (B531)."""
    n = {k: float(z.get(k, 0)) for k in ("rim", "paint", "mid", "c3", "ab3", "none")}
    tot, in_zone = sum(n.values()), n["rim"] + n["paint"] + n["mid"]
    if not tot:
        return None, None, None
    known = bool(placed(in_zone, in_zone + n["none"]))
    return rnd(100 * n["rim"] / tot, 1) if known else None, rnd(100 * (n["mid"] + n["paint"]) / tot, 1) if known else None, rnd(100 * (n["c3"] + n["ab3"]) / tot, 1)


def diet_gate(ours, box, most=3.0):
    """B531's gate: a team's share of shots from three, by the play-by-play and by the box scores of the same games -> the teams more
    than `most` points apart. Measured 2022-23 to 2026-27: at most 1.9; under the old count Hartford was 18.7 apart."""
    return [(t, v, round(box[t], 1)) for t, v in sorted(ours.items()) if v is not None and t in box and abs(v - box[t]) > most]


def team_rows(season, G, T, ids, rat, mk, bpi, net, rec):
    """The all-teams table, from box lines of D1 games. rec: conference records from ESPN's standings (confrec.py)."""
    d1 = G[G.non_d1 == 0].set_index("gid")
    T = T[T.gid.isin(d1.index)].copy()
    T["est"] = T.b_fga - T.b_oreb + T.b_tov + 0.475 * T.b_fta
    o = T[["gid", "team"] + [c for c in T.columns if c.startswith("b_")] + ["est"]].rename(columns=lambda c: "o" + c if c not in ("gid", "team") else c).rename(columns={"team": "opp"})
    t = T.merge(o, on=["gid", "opp"], how="left")
    names = ids["teams"]
    tb = rat["teams"]
    out = []
    if season in C.BOX_TIER:
        zs, zo, pbpg = pd.DataFrame(), pd.DataFrame(), {}
    else:
        S = pd.read_pickle(os.path.join(SZ.OUT, season, "shots.pkl"))
        S = S[S.gid.isin(set(G[(G.pbp_ok) & (G.non_d1 == 0)].gid))]
        S = S.assign(zone=S.zone.fillna("none"))               # a two nobody placed: counted, in no zone (B531)
        zs = S.groupby(["team", "zone"]).size().unstack(fill_value=0)
        zo = S.groupby(["opp", "zone"]).size().unstack(fill_value=0)
        pbpg = S.groupby("team").gid.nunique()                  # B533: how many of its games the shot diet covers
    lg = rat.get("lg", 105.0)
    lt = rat.get("lt", 68.0)
    for team, g in t.groupby("team"):
        if team not in tb or len(g) < 1:
            continue
        v = tb[team]
        n = names.get(team, {})
        w = int((g.pts > g.opp_pts).sum())
        l_ = int((g.pts < g.opp_pts).sum())
        every, g = g, g[g.b_fga.gt(0) & g.ob_fga.gt(0)]      # the factors: only games with both teams' box (B331: ESPN has none of LIU's in 30)
        efg = (g.b_fgm.sum() + 0.5 * g.b_fg3m.sum()) / max(1, g.b_fga.sum())
        oefg = (g.ob_fgm.sum() + 0.5 * g.ob_fg3m.sum()) / max(1, g.ob_fga.sum())
        tov = g.b_tov.sum() / max(1, g.est.sum())
        otov = g.ob_tov.sum() / max(1, g.oest.sum())
        orb = g.b_oreb.sum() / max(1, g.b_oreb.sum() + g.ob_dreb.sum())
        drb = g.b_dreb.sum() / max(1, g.b_dreb.sum() + g.ob_oreb.sum())
        ftr = g.b_fta.sum() / max(1, g.b_fga.sum())
        oftr = g.ob_fta.sum() / max(1, g.ob_fga.sum())
        g = every
        opp_net = float(np.mean([tb[x]["net"] for x in g.opp if x in tb])) if len(g) else None
        # luck: wins above what the game-by-game margin ratings expected, from the adjusted lines
        exp = 0.0
        for row in g.itertuples():
            oo = tb.get(row.opp)
            if oo is None:
                continue
            mar = (v["adjo"] * oo["adjd"] / lg - oo["adjo"] * v["adjd"] / lg) * (v["tempo"] * oo["tempo"] / lt) / 100
            site = 0.0 if d1.neutral.get(row.gid) else (3.3 if row.home else -3.3)
            exp += 0.5 * (1 + math.erf((mar + site) / (11.0 * math.sqrt(2))))
        z = zs.loc[team] if team in zs.index else {}
        zop = zo.loc[team] if team in zo.index else {}
        own, their = shot_diet(z), shot_diet(zop)
        out.append(dict(id=team, abbr=n.get("abbr"), name=n.get("loc") or n.get("name"), full=n.get("name"), conf=n.get("conf"), color=n.get("color"), alt=n.get("alt"), w=w, l=l_,
                        cw=rec.get(team, (None, None))[0], cl=rec.get(team, (None, None))[1], adjo=rnd(v["adjo"], 1), adjd=rnd(v["adjd"], 1), net=rnd(v["net"], 1), tempo=rnd(v["tempo"], 1),
                        market=rnd((mk or {}).get("teams", {}).get(team), 1), bpi=rnd((bpi.get(team) or {}).get("bpi"), 1), netrank=net.get(team),
                        efg=rnd(100 * efg, 1), oefg=rnd(100 * oefg, 1), tov=rnd(100 * tov, 1), otov=rnd(100 * otov, 1), orb=rnd(100 * orb, 1), drb=rnd(100 * drb, 1), ftr=rnd(100 * ftr, 1), oftr=rnd(100 * oftr, 1),
                        rim=own[0], mid=own[1], three=own[2], orim=their[0], omid=their[1], othree=their[2], pbpg=int(pbpg.get(team, 0)),
                        luck=rnd(w - exp, 1), sos=rnd(opp_net, 1), gp=len(g)))
    if len(pbpg):
        b = T[T.gid.isin(set(S.gid))].groupby("team")[["b_fg3a", "b_fga"]].sum()
        off = diet_gate({r["id"]: r["three"] for r in out}, (100 * b.b_fg3a / b.b_fga.where(b.b_fga > 0)).dropna().to_dict())
        if off:
            raise SystemExit(f"{season}: the shot diet's threes are not the box scores' in the same games, {len(off)} teams, e.g. {off[:3]} (B531)")
    # a net of exactly 0.0 is a rating, not a missing one: a plain truth test once sent it to last place
    out.sort(key=lambda r: -(r["net"] if r["net"] is not None else -99))
    for i, r in enumerate(out):
        r["rank"] = i + 1
    return out


# ---------------------------------------------------------------- on/off
def onoff(pg, lg3, lgft):
    """Per player, in clean-lineup D1 games, garbage time out."""
    d = pg[(pg.lineup_ok) & (pg.non_d1 == 0)]
    if not len(d):
        return pd.DataFrame(columns=ONOFF_COLS)
    a = d.groupby(["eid", "team"]).agg(p=("pos_o", "sum"), q=("pos_d", "sum"), pts=("t_pts", "sum"), opts=("o_pts", "sum"), o3a=("o_fg3a", "sum"), o3m=("o_fg3m", "sum"), ofta=("o_fta", "sum"), oftm=("o_ftm", "sum")).reset_index()
    # the team's totals in the same games
    teams = d.groupby(["gid", "team"]).agg(p=("tm_poss", "first"), pg_=("tm_poss_g", "first"), op=("op_poss", "first")).reset_index()
    return a, teams


def team_game_totals(season, gids, gt=False):
    """The team's totals in the given games, garbage time out (gt=False) or in (gt=True)."""
    T = pd.read_pickle(os.path.join(SZ.OUT, season, "tg.pkl"))
    T = T[T.gid.isin(gids)]
    x = T.copy()
    g = 0 if gt else 1                     # the pg_ columns are the garbage-time part of the p_ totals
    x["np"] = x.p_poss - g * x.pg_poss
    x["npts"] = x.p_pts - g * x.pg_pts
    x["n3a"] = x.p_fg3a - g * x.pg_fg3a
    x["n3m"] = x.p_fg3m - g * x.pg_fg3m
    x["nfta"] = x.p_fta - g * x.pg_fta
    x["nftm"] = x.p_ftm - g * x.pg_ftm
    k = x[["gid", "team", "np", "npts", "n3a", "n3m", "nfta", "nftm"]]
    o = k.rename(columns={"team": "opp", "np": "onp", "npts": "onpts", "n3a": "on3a", "n3m": "on3m", "nfta": "onfta", "nftm": "onftm"})
    m = x[["gid", "team", "opp"]].merge(k, on=["gid", "team"]).merge(o, on=["gid", "opp"])
    return m.groupby("team")[["np", "npts", "onp", "onpts", "on3a", "on3m", "onfta", "onftm"]].sum()


ONOFF_COLS = ["onoff", "onoff_luck", "on_poss", "off_poss", "oo_n"]
# player-game columns of on/off, and the garbage-time part added to each when garbage time is in
_OO = {"p": ("pos_o", "pos_og"), "q": ("pos_d", "pos_dg"), "pts": ("t_pts", "tg_pts"), "opts": ("o_pts", "og_pts"),
       "o3a": ("o_fg3a", "og_fg3a"), "o3m": ("o_fg3m", "og_fg3m"), "ofta": ("o_fta", "og_fta"), "oftm": ("o_ftm", "og_ftm")}


def onoff_table(season, pg, gt=False):
    """On/off per player in clean-lineup D1 games, garbage time out (the default) or in (gt=True).
    off_poss is the team's offensive possessions with him off the floor in the same games: on/off is a
    difference of two samples, and the thinner one decides how much it means (B113)."""
    d = pg[(pg.lineup_ok) & (pg.non_d1 == 0)]
    if not len(d):
        return pd.DataFrame(columns=ONOFF_COLS), None, None
    tt = team_game_totals(season, set(d.gid), gt)
    lg3 = float(d.c_fg3m.sum() / max(1, d.c_fg3a.sum()))
    lgft = float(d.c_ftm.sum() / max(1, d.c_fta.sum()))
    # A man on the floor at a foul who left before the free throws, with no second played, is credited
    # with the trip (rebuild.py) but is not in the frame, which counts only men who played. His on-court
    # possessions come back here and only here, so they match the stints and no one gains a game played.
    # In clean D1 games: 10, 9 and 5 player-games in 2024-25, 2025-26 and 2026-27 (15, 10 and 7 possessions).
    z = pd.read_pickle(os.path.join(SZ.OUT, season, "pg.pkl"))
    z = z[~(z["min"].gt(0) | z.sec.gt(0)) & (z.pos_o + z.pos_d + z.pos_og + z.pos_dg).gt(0) & z.gid.isin(set(d.gid))]
    cols = sorted({c for pair in _OO.values() for c in pair})
    if len(z):
        d = pd.concat([d, z[["eid", "team", "gid"] + cols].fillna(0.0)], ignore_index=True)
    d = d.copy()
    for k, (a, g) in _OO.items():
        d["_" + k] = d[a].fillna(0.0) + (d[g].fillna(0.0) if gt else 0.0)
    a = d.groupby(["eid", "team"]).agg(**{k: ("_" + k, "sum") for k in _OO}).reset_index()
    a = a.join(tt, on="team")
    def luck(o3a, o3m, ofta, oftm):
        return 3 * (o3m - o3a * lg3) + (oftm - ofta * lgft)
    on = 100 * (a.pts / a.p.replace(0, np.nan) - a.opts / a.q.replace(0, np.nan))
    fp, fq = (a.np - a.p), (a.onp - a.q)
    off = 100 * ((a.npts - a.pts) / fp.where(fp > 0) - (a.onpts - a.opts) / fq.where(fq > 0))
    a["onoff"] = on - off
    on_l = on + 100 * luck(a.o3a, a.o3m, a.ofta, a.oftm) / a.q.replace(0, np.nan)
    off_l = off + 100 * luck(a.on3a - a.o3a, a.on3m - a.o3m, a.onfta - a.ofta, a.onftm - a.oftm) / fq.where(fq > 0)
    a["onoff_luck"] = on_l - off_l
    a["on_poss"] = a.p
    a["off_poss"] = fp.clip(lower=0)
    a["oo_n"] = a[["on_poss", "off_poss"]].min(axis=1, skipna=False)
    a = a.sort_values("p", ascending=False).drop_duplicates("eid").set_index("eid")
    return a[ONOFF_COLS], lg3, lgft


LATE_CLOCK = 20.0        # context.py's "late" bucket: 20 seconds or more since the possession began or the last offensive rebound


def late_clock(season, d):
    """1.7.0: share of a man's shots taken late in the (estimated) shot clock, and his eFG% on them. The feed
    has no shot clock; each shot's seconds since its possession began or since the last offensive rebound
    is rebuild.py's estimate (t_in, 2025-26 on). D1 games with play-by-play, garbage time out."""
    p = os.path.join(SZ.OUT, season, "shots.pkl")
    if not os.path.exists(p):
        return pd.DataFrame(columns=["n", "late", "share", "efg"])
    S = pd.read_pickle(p)
    if "t_in" not in S.columns:
        return pd.DataFrame(columns=["n", "late", "share", "efg"])
    ok = set(d[d.pbp_ok].gid)
    S = S[S.gid.isin(ok) & (S.g == 0) & S.eid.notna()].copy()
    S["t_in"] = pd.to_numeric(S.t_in, errors="coerce")
    S = S[S.t_in.notna()]
    if not len(S):
        return pd.DataFrame(columns=["n", "late", "share", "efg"])
    S["late"] = (S.t_in >= LATE_CLOCK).astype(float)
    S["lpts"] = S.late * S.made.astype(float) * np.where(S.three.astype(int) == 1, 1.5, 1.0)
    a = S.groupby(S.eid.astype(str)).agg(n=("late", "size"), late=("late", "sum"), lpts=("lpts", "sum"))
    a["share"] = 100 * a.late / a.n
    a["efg"] = 100 * a.lpts / a.late.where(a.late > 0)
    return a


RIM_OFF_FLOOR = 100       # opponent rim tries with him off the floor, below which there is nothing to compare to
OFF_FLOOR = 150           # the same for the on-court four factors: possessions with him off


def rim_protection(season, d):
    """1.7.0: the opponent at the rim with him on the floor minus off: their FG% there, and the share of their
    shots taken there. Each D1 shot goes to the possession it was taken in (same game, team and period,
    started at or before its clock and not ended before it), and so to that possession's defensive five:
    the ten on/off credits. Clean-lineup D1 games with play-by-play, garbage time out; seasons with the
    possession log (2025-26 on)."""
    empty = pd.DataFrame(columns=["rim_fg", "rim_rate", "n"])
    base = os.path.join(SZ.OUT, season)
    if not (os.path.exists(os.path.join(base, "shots.pkl")) and os.path.exists(os.path.join(base, "poss.pkl"))):
        return empty
    ok = set(d[d.lineup_ok & d.pbp_ok].gid)
    S = pd.read_pickle(os.path.join(base, "shots.pkl"))
    P = pd.read_pickle(os.path.join(base, "poss.pkl"))
    S = S[S.gid.isin(ok) & (S.g == 0)][["gid", "team", "period", "clock", "made", "zone"]].copy()
    P = P[P.gid.isin(ok) & (P.g == 0)][["gid", "team", "period", "start", "end", "dfive"]].copy()
    if not len(S) or not len(P):
        return empty
    S["k"] = S.gid.astype(str) + "|" + S.team.astype(str) + "|" + S.period.astype(str)
    P["k"] = P.gid.astype(str) + "|" + P.team.astype(str) + "|" + P.period.astype(str)
    # clocks run down: a shot at c belongs to the possession with the smallest start >= c
    S["neg"], P["neg"] = -S.clock.astype(float), -P.start.astype(float)
    # stable: possessions sharing a start (one can be zero-length) stay in game order, and merge_asof takes the last
    S, P = S.sort_values("neg", kind="mergesort"), P.sort_values("neg", kind="mergesort")
    m = pd.merge_asof(S, P[["k", "neg", "end", "dfive"]], on="neg", by="k", direction="backward")
    m = m[m.dfive.notna() & (m.clock.astype(float) >= m.end.astype(float) - 1e-9)]
    m = m[[len(f) == 5 for f in m.dfive]]
    m["rim_a"] = (m.zone == "rim").astype(float)
    m["rim_m"] = m.rim_a * m.made.astype(float)
    # who is on which side comes from every player-game row: the box can list 0 minutes for a man the
    # substitution log has on the floor, and the frame drops those rows
    PG = pd.read_pickle(os.path.join(base, "pg.pkl"))[["gid", "eid", "team"]]
    team_of = {(g, str(e)): t for g, e, t in PG[PG.gid.isin(ok)].itertuples(index=False)}
    rows = []
    for g, f, ra, rm in zip(m.gid.values, m.dfive.values, m.rim_a.values, m.rim_m.values):
        for e in f:
            rows.append((str(e), g, ra, rm))
    on = pd.DataFrame(rows, columns=["eid", "gid", "rim_a", "rim_m"])
    on["fga"] = 1.0
    on["dteam"] = [team_of.get((g, e)) for g, e in zip(on.gid, on.eid)]
    on = on[on.dteam.notna()]
    # the opponent's shots in all of the defensive team's clean games: on + off
    tm = d.drop_duplicates(["gid", "team"])[["gid", "team", "tm_opp"]]
    dmap = {(g, str(o)): t for g, t, o in tm.itertuples(index=False)}
    m["dteam"] = [dmap.get((g, str(t))) for g, t in zip(m.gid, m.team)]
    T = m[m.dteam.notna()].groupby("dteam").agg(fga=("rim_a", "size"), rim_a=("rim_a", "sum"), rim_m=("rim_m", "sum"))
    a = on.groupby(["eid", "dteam"]).agg(fga=("fga", "sum"), rim_a=("rim_a", "sum"), rim_m=("rim_m", "sum")).reset_index()
    a = a.join(T.add_prefix("T"), on="dteam")
    with np.errstate(divide="ignore", invalid="ignore"):
        on_fg = 100 * a.rim_m / a.rim_a.where(a.rim_a > 0)
        off_fg = 100 * (a.Trim_m - a.rim_m) / (a.Trim_a - a.rim_a).where(a.Trim_a - a.rim_a > 0)
        on_rt = 100 * a.rim_a / a.fga.where(a.fga > 0)
        off_rt = 100 * (a.Trim_a - a.rim_a) / (a.Tfga - a.fga).where(a.Tfga - a.fga > 0)
    thin = (a.Trim_a - a.rim_a) < RIM_OFF_FLOOR        # too few opponent rim tries with him off to compare against
    a["rim_fg"], a["rim_rate"], a["n"] = (on_fg - off_fg).where(~thin), (on_rt - off_rt).where(~thin), a.rim_a
    a = a.sort_values("fga", ascending=False).drop_duplicates("eid").set_index("eid")
    return a[["rim_fg", "rim_rate", "n"]]


FACTOR_KEYS = ("fga", "fgm", "fg3m", "fta", "tov", "oreb", "dreb")
COURT_FACTORS = ("oc_efg", "oc_tov", "oc_orb", "oc_ftr", "oc_oefg", "oc_otov", "oc_drb", "oc_oftr")


def factors(fga, fgm, fg3m, fta, tov, oreb, oppdreb):
    """The offensive four factors of one side's counts, as percentages (free-throw rate per 100 FGA)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return dict(efg=100 * (fgm + 0.5 * fg3m) / np.where(fga > 0, fga, np.nan),
                    tov=100 * tov / np.where(fga + 0.475 * fta + tov > 0, fga + 0.475 * fta + tov, np.nan),
                    orb=100 * oreb / np.where(oreb + oppdreb > 0, oreb + oppdreb, np.nan),
                    ftr=100 * fta / np.where(fga > 0, fga, np.nan))


def court_factors(season, pg):
    """1.7.0: the four factors, both ends, with the player on the floor minus off, in the same clean-lineup
    D1 games and on the same possessions as on/off (the t_ and o_ on-court counts rebuild.py credits to
    the ten of each possession), garbage time out. Raw, like on/off."""
    d = pg[(pg.lineup_ok) & (pg.non_d1 == 0)]
    if not len(d):
        return pd.DataFrame(columns=list(COURT_FACTORS))
    z = pd.read_pickle(os.path.join(SZ.OUT, season, "pg.pkl"))
    z = z[~(z["min"].gt(0) | z.sec.gt(0)) & (z.pos_o + z.pos_d).gt(0) & z.gid.isin(set(d.gid))]
    cols = ["t_" + k for k in FACTOR_KEYS] + ["o_" + k for k in FACTOR_KEYS]
    if len(z):
        d = pd.concat([d, z[["eid", "team", "gid", "pos_o"] + cols].fillna(0.0)], ignore_index=True)
    on = d[["eid", "team", "pos_o"] + cols].fillna(0.0).groupby(["eid", "team"]).sum()
    T = pd.read_pickle(os.path.join(SZ.OUT, season, "tg.pkl"))
    T = T[T.gid.isin(set(d.gid))]
    x = pd.DataFrame({"gid": T.gid.values, "team": T.team.values, "opp": T.opp.values})
    for k in FACTOR_KEYS + ("poss",):
        x[k] = (T["p_" + k] - T["pg_" + k]).values
    m = x.merge(x.drop(columns=["opp", "poss"]).rename(columns={"team": "opp", **{k: "O" + k for k in FACTOR_KEYS}}), on=["gid", "opp"])
    tt = m.groupby("team")[list(FACTOR_KEYS) + ["poss"] + ["O" + k for k in FACTOR_KEYS]].sum()
    a = on.reset_index().join(tt, on="team")
    g = lambda c: a[c].values.astype(float)  # noqa: E731
    mine_on = factors(*(g("t_" + k) for k in ("fga", "fgm", "fg3m", "fta", "tov", "oreb")), g("o_dreb"))
    mine_off = factors(*(g(k) - g("t_" + k) for k in ("fga", "fgm", "fg3m", "fta", "tov", "oreb")), g("Odreb") - g("o_dreb"))
    them_on = factors(*(g("o_" + k) for k in ("fga", "fgm", "fg3m", "fta", "tov", "oreb")), g("t_dreb"))
    them_off = factors(*(g("O" + k) - g("o_" + k) for k in ("fga", "fgm", "fg3m", "fta", "tov", "oreb")), g("dreb") - g("t_dreb"))
    a["oc_efg"] = mine_on["efg"] - mine_off["efg"]
    a["oc_tov"] = mine_on["tov"] - mine_off["tov"]
    a["oc_orb"] = mine_on["orb"] - mine_off["orb"]
    a["oc_ftr"] = mine_on["ftr"] - mine_off["ftr"]
    a["oc_oefg"] = them_on["efg"] - them_off["efg"]
    a["oc_otov"] = them_on["tov"] - them_off["tov"]
    a["oc_drb"] = (100 - them_on["orb"]) - (100 - them_off["orb"])     # his side's defensive rebound %
    a["oc_oftr"] = them_on["ftr"] - them_off["ftr"]
    thin = (a["poss"] - a["pos_o"]) < OFF_FLOOR          # he hardly sat: "off" is a handful of possessions
    for k in COURT_FACTORS:
        a[k] = a[k].where(~thin)
    a = a.sort_values("pos_o", ascending=False).drop_duplicates("eid").set_index("eid")
    return a[list(COURT_FACTORS)]


# ---------------------------------------------------------------- lineups
class Acc:
    __slots__ = ("sec", "p", "q", "pts", "opts", "o3a", "o3m", "oft", "oftm", "games")

    def __init__(self):
        self.sec = self.p = self.q = self.pts = self.opts = self.o3a = self.o3m = self.oft = self.oftm = 0.0
        self.games = set()

    def add(self, sec, s, a, b, gid):
        self.sec += sec
        self.p += s[a + NI["poss"]]
        self.q += s[b + NI["poss"]]
        self.pts += s[a + NI["pts"]]
        self.opts += s[b + NI["pts"]]
        self.o3a += s[b + NI["fg3a"]]
        self.o3m += s[b + NI["fg3m"]]
        self.oft += s[b + NI["fta"]]
        self.oftm += s[b + NI["ftm"]]
        self.games.add(gid)

    def rates(self, lg3, lgft, team_adj, k):
        if self.p <= 0 or self.q <= 0:
            return None
        ortg, drtg = 100 * self.pts / self.p, 100 * self.opts / self.q
        net = ortg - drtg
        luck = 3 * (self.o3m - self.o3a * lg3) + (self.oftm - self.oft * lgft)
        adj = net + 100 * luck / self.q
        est = (self.p * adj + k * team_adj) / (self.p + k)
        return dict(min=rnd(self.sec / 60, 1), poss=int(self.p), gp=len(self.games), ortg=rnd(ortg, 1), drtg=rnd(drtg, 1), net=rnd(net, 1), adj=rnd(adj, 1), est=rnd(est, 1))


def non_d1_games(season):
    """The season's games with a non-D1 team, from its tables, or (the cloud keeps only the season in
    progress) from the published games file."""
    gp = os.path.join(SZ.OUT, season, "games.pkl")
    if os.path.exists(gp):
        G = pd.read_pickle(gp)
        return set(G[G.non_d1 > 0].gid.astype(str))
    d = json.loads(gzip.decompress(open(os.path.join(PUBLIC, "cbb", "games", f"{season}.json.gz"), "rb").read()))
    i, k = d["cols"].index("gid"), d["cols"].index("non_d1")
    return {str(r[i]) for r in d["rows"] if r[k]}


def lineups(season, lg3, lgft):
    """{team: {"units": {2..5: rows}, "pairs": matrix rows, "fives": every five for With/Without}}.
    Same adjustments as the Lineups tab (teams_engine.py): luck, then a pull to the team's own net."""
    p = os.path.join(SZ.OUT, season, "stints.json.gz")
    if not os.path.exists(p):
        return {}
    with gzip.open(p, "rt") as fh:
        games = json.load(fh)
    # D1 games only, as on/off (Adam, Dec 3 2026): until then a non-D1 game's stints counted here while
    # on/off left the game out, so With/Without and on/off differed for any team with one (a median 1.75,
    # 2.10 and 6.09 per 100 in 2024-25, 2025-26 and 2026-27)
    non_d1 = non_d1_games(season)
    by = defaultdict(lambda: {n: defaultdict(Acc) for n in (2, 3, 4, 5)})
    total = defaultdict(Acc)
    for gid, home, away, st in games:
        if str(gid) in non_d1:
            continue
        for s in st:
            if s[5]:
                continue                     # garbage time
            sec = s[1] - s[2]
            for team, five, a, b in ((home, s[3], IH, IA), (away, s[4], IA, IH)):
                if len(five) != 5:
                    continue
                total[team].add(sec, s, a, b, gid)
                u = tuple(sorted(five))
                by[team][5][u].add(sec, s, a, b, gid)
                for n in (2, 3, 4):
                    for c in combinations(u, n):
                        by[team][n][c].add(sec, s, a, b, gid)
    out = {}
    for team, d in by.items():
        tr = total[team].rates(lg3, lgft, 0.0, 0.0)
        ta = tr["adj"] if tr else 0.0
        res = {"team_adj": ta, "units": {}}
        for n in (2, 3, 4, 5):
            rows = []
            for key, acc in d[n].items():
                if acc.p < LINEUP_MIN_POSS[n]:
                    continue
                r = acc.rates(lg3, lgft, ta, LUCK_K[n])
                if r:
                    r["ids"] = list(key)
                    rows.append(r)
            rows.sort(key=lambda x: -x["poss"])
            res["units"][str(n)] = rows[:60 if n == 2 else 20]
        res["fives"] = [[list(k), round(a.sec), int(a.p), int(a.q), int(a.pts), int(a.opts), int(a.o3a), int(a.o3m), int(a.oft), int(a.oftm)]
                        for k, a in sorted(d[5].items(), key=lambda kv: (-kv[1].sec, kv[0]))]
        out[team] = res
    return out


# ---------------------------------------------------------------- the percentile table
RAW = [s.key for s in C.STATS if s.key in ("pts", "ts", "efg", "fg2", "fg3", "ft", "uast70", "rim_fg", "pnt_fg", "mid_fg", "c3_fg", "ab3_fg", "ast", "ast_pct", "ast_to", "tov_pct", "orb_pct", "drb_pct", "reb", "stl_pct", "blk_pct", "pf", "usg", "rim_freq", "mid_freq", "tpar", "ftr", "rim_ast", "three_ast", "tr_freq", "sdist",
                                                      "dunk70", "pbm70", "trpts70", "tr_fg", "astrim70", "ast3_70", "astpts70")]
PER4 = ("pts", "ast", "reb", "pf", "uast70", "dunk70", "pbm70", "trpts70", "astrim70", "ast3_70", "astpts70")   # per possession: 4 decimals
SAMPLES = {"poss": 0, "dposs": 0, "n_fga": 0, "n_fg3a": 0, "n_fta": 0, "n_u": 0, "n_rim": 0, "n_pnt": 0, "n_mid": 0, "n_c3": 0, "n_ab3": 0, "n_fg": 0}


def adjusted_without_raw(V):
    """(stat, side, count) where an adjusted value and its raw value disagree on being there (B132). A rate with
    no chances has no raw value; its adjusted value was the league rate (a big with no threes read 34.2% from
    three, 1,047 of them in 2025-26), and a value only one side has is that bug or its reverse."""
    out = []
    for k, v in V.items():
        for raw, adj in (("r", "a"), ("rg", "ag")):
            if adj in v and raw in v:
                n = sum((x is None) != (y is None) for x, y in zip(v[raw], v[adj]))
                if n:
                    out.append((k, adj, n))
    return out


def no_ghosts(V):
    """An adjusted value whose raw value is empty is no value: taken out, in place. Returns how many.
    B224 (Dec 2026): the seasons finished before B132's fix still hold them (Zach Edey 2023-24: 34.1% from three,
    54th percentile, on no attempts) until each is rebuilt, and every build makes the career rows, percentiles and
    comps of all seasons from those files. Keyed on the raw value alone: a rounded sample of 0 can sit under a real one."""
    n = 0
    for v in V.values():
        for raw, adj in (("r", "a"), ("rg", "ag")):
            if adj in v and raw in v:
                for i, (x, y) in enumerate(zip(v[raw], v[adj])):
                    if x is None and y is not None:
                        v[adj][i] = None
                        n += 1
    return n


def adjusted_tables(d, keys, gt, method="mult"):
    """The winner of adjust.py's transfer test: mult, or reg (the regression's player terms)."""
    c = AJ.columns(d, gt)
    vals, _ = (AJ.reg_values if method == "reg" else AJ.mult_values)(d, c, keys)
    off = AJ.level_gate(d, c, vals) if method == "reg" else []
    if off:
        raise SystemExit("the schedule adjustment moved the league average; nothing published. " + "; ".join(off))
    return vals


def scale_of(key):
    return 1.0 if key in ("pts", "ast", "reb", "tov", "stl", "blk") else 100.0


def player_season(season, gen, public, teams_cache, log):
    every = A.frame(season, untimed=True)       # the game log's rows; the rates are from the ones with time in them (B314)
    pg = every[every.timed]
    d = pg[pg.non_d1 == 0]
    ids = load_json(os.path.join(SZ.OUT, season, "ids.json"))
    CR.leagues(season, ids["teams"])
    ident = load_json(os.path.join(HOME, "identity", f"{season}.json")) or {}
    # A name already published with accents stays accented (pipeline/accents.py); fixed here, on
    # the identity table, so the season file, the team rosters and the comps all agree.
    sys.path.insert(0, os.path.join(HERE, ".."))
    import accents
    known = accents.college_known(public, "cbb")
    listed = NCL.now(season)                    # the NCAA's class over ours, whoever built the identity table (B674, B675)
    for e, rec in ident.items():
        if isinstance(rec, dict) and listed.get(str(e)):
            rec["cls"] = listed[str(e)]
        if isinstance(rec, dict) and rec.get("name"):
            rec["name"] = accents.keep_accents(rec["name"], known.get(str(e), ()))
    for e, nm in list((ids.get("names") or {}).items()):
        ids["names"][e] = accents.keep_accents(nm, known.get(str(e), ()))
    pos = load_json(os.path.join(HOME, "positions", f"{season}.json")) or {}
    PS.check_labels(season, (v[1] for v in pos.values()))
    heads = load_json(os.path.join(HOME, "heads.json")) or {}
    rat = team_ratings(season)
    adj_test = load_json(os.path.join(HOME, "adjust-test.json")) or {"adjust": []}
    adj_keys = [k for k in adj_test.get("adjust", []) if k in AJ.RATE]
    tb_all, tot_all = A.rates(A.sumby(d, gt=True, by=d.eid.values)), A.sumby(d, gt=True, by=d.eid.values)
    tb_nog, tot_nog = A.rates(A.sumby(d, gt=False, by=d.eid.values)), A.sumby(d, gt=False, by=d.eid.values)
    main = d.groupby(["eid", "team"])["min"].sum().reset_index().sort_values(["min", "team"], ascending=[False, True]).drop_duplicates("eid").set_index("eid")
    tm_total = d.groupby(["gid", "team"]).agg(m=("tm_ot", "first")).reset_index()
    tm_total["cap"] = 40 + 5 * tm_total.m
    tm_cap = tm_total.groupby("team").cap.sum()
    idx = sorted(tb_nog.index, key=lambda e: (-float(tot_nog.mins.get(e, 0)), e))
    tb_nog, tb_all = tb_nog.reindex(idx), tb_all.reindex(idx)
    method = adj_test.get("winner", "mult")
    aj_n, aj_g = adjusted_tables(d, adj_keys, False, method), adjusted_tables(d, adj_keys, True, method)
    oo, lg3, lgft = onoff_table(season, pg)
    oog, _, _ = onoff_table(season, pg, gt=True)       # B114: the garbage-time toggle reaches on/off
    imp = (load_json(os.path.join(HOME, "impact", f"{season}.json")) or {}).get("players", {})
    cf = court_factors(season, pg)
    rp = rim_protection(season, d)
    if not tracked(season)["court"]:         # §3: a season that failed its gate shows no on/off or RAPM
        oo = oo.iloc[0:0] if len(oo) else oo
        cf = cf.iloc[0:0]
        rp = rp.iloc[0:0]
        oog = oog.iloc[0:0] if len(oog) else oog
        imp = {e: {"bi": v.get("bi")} for e, v in imp.items()}
    xf = xfg_ = pd.DataFrame()
    try:
        import xfg as X
        if os.path.exists(X.MODEL) and season not in C.BOX_TIER:
            xfg_, XS = X.apply(season)          # every located shot: garbage time in
            # B114: the card's default is garbage time out, as every other stat; the same per-shot
            # model, summed over the shots outside garbage time. The all-shots table is the "rg" side.
            if len(XS) and "g" in XS:
                k = XS[XS.g.fillna(0).eq(0)]
                v = 1 + 0.5 * k.three.values
                xf = pd.DataFrame({"e": k.eid.values, "xe": k.xp.values * v, "ae": k.made.values * v, "n": 1.0}).groupby("e").agg(xefg=("xe", "mean"), efg=("ae", "mean"), n=("n", "sum"))
            else:
                xf = xfg_
    except Exception as e:  # noqa
        log(f"xfg skipped for {season}: {e}")
    lc = late_clock(season, d)
    # sos and pace
    opp_net = d.tm_opp.map({t: v["net"] for t, v in rat["teams"].items()}).astype(float)
    sos = (opp_net * d["min"]).groupby(d.eid.values).sum() / d["min"].where(opp_net.notna(), 0).groupby(d.eid.values).sum().replace(0, np.nan)
    V = {}

    def col(tb, k):
        return [rnd(x, 4) for x in tb[k].values]

    for k in RAW:
        src_n = tb_nog.ast_to if k == "ast_to" else tb_nog[k]
        V[k] = {"r": [rnd(x, 4 if k in PER4 else 2) for x in src_n.values],
                "rg": [rnd(x, 4 if k in PER4 else 2) for x in tb_all[k].values]}
    if season in C.BOX_TIER:       # a play-by-play stat a box-score season does not track has no value, never a zero
        for k in RAW:
            if C.BY_KEY[k].family == "pbp":
                V[k] = {"r": [None] * len(idx), "rg": [None] * len(idx)}
    for k in adj_keys:
        if k in V:
            s = scale_of(k)
            V[k]["a"] = [rnd(aj_n[k].get(e, np.nan) * s, 4 if s == 1 else 2) for e in idx]
            V[k]["ag"] = [rnd(aj_g[k].get(e, np.nan) * s, 4 if s == 1 else 2) for e in idx]
    off = adjusted_without_raw(V)
    if off:
        raise SystemExit(f"{season}: adjusted values where the raw value is empty, or the reverse: {off[:6]} (B132)")
    V["min_share"] = {"r": [rnd(100 * float(tot_all.mins.get(e, 0)) / max(1.0, float(tm_cap.get(main.team.get(e), 40))), 1) for e in idx]}
    V["pace"] = {"r": [rnd(40 * float(tot_all.poss.get(e, 0)) / max(1.0, float(tot_all.mins.get(e, 0))), 1) for e in idx]}
    V["sos"] = {"r": [rnd(sos.get(e, np.nan), 1) for e in idx]}
    # §Part 2: the defenses he played, weighted by the possessions he played against them
    opp_def = d.tm_opp.map({t: v["adjd"] for t, v in rat["teams"].items()}).astype(float)
    pw = np.where(opp_def.notna(), np.where(d.lineup_ok, d.pos_o + d.pos_og, d.seat * d.tm_est), 0.0)
    fac = pd.DataFrame({"e": d.eid.values, "n": opp_def.fillna(0).values * pw, "w": pw}).groupby("e").sum()
    faced = fac.n / fac.w.replace(0, np.nan)
    V["def_faced"] = {"r": [rnd(faced.get(e, np.nan), 2) for e in idx]}
    for k in ("onoff", "onoff_luck"):
        V[k] = {"r": [rnd(oo[k].get(e, np.nan) if len(oo) else None, 1) for e in idx],
                "rg": [rnd(oog[k].get(e, np.nan) if len(oog) else None, 1) for e in idx]}
    V["rimp_fg"] = {"r": [rnd(rp.rim_fg.get(e, np.nan) if len(rp) else None, 1) for e in idx]}
    V["rimp_rate"] = {"r": [rnd(rp.rim_rate.get(e, np.nan) if len(rp) else None, 1) for e in idx]}
    for k in COURT_FACTORS:
        V[k] = {"r": [rnd(cf[k].get(e, np.nan) if len(cf) else None, 1) for e in idx]}
    for k in ("rapm", "rapm_o", "rapm_d", "bi"):
        V[k] = {"r": [rnd((imp.get(e) or {}).get(k), 1) for e in idx]}
    V["shotmk"] = {"r": [rnd(100 * (xf.efg.get(e, np.nan) - xf.xefg.get(e, np.nan)), 1) if len(xf) else None for e in idx],
                   "rg": [rnd(100 * (xfg_.efg.get(e, np.nan) - xfg_.xefg.get(e, np.nan)), 1) if len(xfg_) else None for e in idx]}
    V["late_share"] = {"r": [rnd(lc.share.get(e, np.nan) if len(lc) else None, 1) for e in idx]}
    V["late_efg"] = {"r": [rnd(lc.efg.get(e, np.nan) if len(lc) else None, 1) for e in idx]}
    V["xefg"] = {"r": [rnd(100 * xf.xefg.get(e, np.nan), 1) if len(xf) else None for e in idx],
                 "rg": [rnd(100 * xfg_.xefg.get(e, np.nan), 1) if len(xfg_) else None for e in idx]}
    N = {}
    # B102: every sample twice, garbage time out (the default) and in ("_g"), so the toggle moves the
    # attempts a reader sees with the percentage they belong to. Before, the counts were always "out".
    for sfx, tb, tot in (("", tb_nog, tot_nog), ("_g", tb_all.reindex(idx), tot_all)):
        for k in ("poss", "poss_pbp", "n_fga", "n_fg3a", "n_fta", "n_u", "n_rim", "n_pnt", "n_mid", "n_c3", "n_ab3", "n_fg", "n_tr", "n_pbp3"):
            N[k + sfx] = [rnd(x, 0) for x in tb[k].values]
        N["dposs" + sfx] = [rnd(tot.dposs.get(e), 0) for e in idx]
        N["n_tsa" + sfx] = [rnd(2 * (float(tot.fga.get(e, 0)) + 0.475 * float(tot.fta.get(e, 0))), 0) for e in idx]
        N["n_fg2a" + sfx] = [rnd(float(tot.fga.get(e, 0)) - float(tot.fg3a.get(e, 0)), 0) for e in idx]
        N["n_astd" + sfx] = [rnd(float(tot.Tfgm.get(e, 0)) - float(tot.fgm.get(e, 0)), 0) for e in idx]
        N["n_orbd" + sfx] = [rnd(float(tot.Toreb.get(e, 0)) + float(tot.Odreb.get(e, 0)), 0) for e in idx]
        N["n_drbd" + sfx] = [rnd(float(tot.Tdreb.get(e, 0)) + float(tot.Ooreb.get(e, 0)), 0) for e in idx]
        N["n_blkd" + sfx] = [rnd(float(tot.Ofga.get(e, 0)) - float(tot.Ofg3a.get(e, 0)), 0) for e in idx]
    N["rapm_n"] = [(imp.get(e) or {}).get("rapm_n") for e in idx]
    N["on_poss"] = [rnd(oo.on_poss.get(e, np.nan) if len(oo) else None, 0) for e in idx]
    N["off_poss"] = [rnd(oo.off_poss.get(e, np.nan) if len(oo) else None, 0) for e in idx]
    # B113: on/off is as sure as its thinner side, on the floor or off it
    N["oo_n"] = [rnd(oo.oo_n.get(e, np.nan) if len(oo) else None, 0) for e in idx]
    N["on_poss_g"] = [rnd(oog.on_poss.get(e, np.nan) if len(oog) else None, 0) for e in idx]
    N["off_poss_g"] = [rnd(oog.off_poss.get(e, np.nan) if len(oog) else None, 0) for e in idx]
    N["oo_n_g"] = [rnd(oog.oo_n.get(e, np.nan) if len(oog) else None, 0) for e in idx]
    N["n_clk"] = [rnd(lc.n.get(e, np.nan) if len(lc) else None, 0) for e in idx]
    N["n_late"] = [rnd(lc.late.get(e, np.nan) if len(lc) else None, 0) for e in idx]
    N["n_rimd"] = [rnd(rp.n.get(e, np.nan) if len(rp) else None, 0) for e in idx]
    N["n_loc"] = [rnd(xf.n.get(e, np.nan) if len(xf) else None, 0) for e in idx]
    N["n_loc_g"] = [rnd(xfg_.n.get(e, np.nan) if len(xfg_) else None, 0) for e in idx]
    conf = {k: v.get("conf") for k, v in ids["teams"].items()}
    P = []
    for e in idx:
        i = ident.get(e) or {}
        t = main.team.get(e)
        ms = float(tot_all.mins.get(e, 0)) / max(1.0, float(tm_cap.get(t, 40)))
        P.append([e, i.get("name") or ids["names"].get(e), t, (pos.get(e) or [None, None])[1], i.get("cls"), i.get("age"), i.get("ht"), i.get("wt"),
                  int(tot_all.gp.get(e, 0)), int(tot_all.gs.get(e, 0)), rnd(tot_all.mins.get(e), 0), int(ms >= C.QUAL_MIN_SHARE), conf.get(t), int(heads.get(e, 0)), i.get("jersey"),
                  ", ".join(x for x in (i.get("city"), i.get("state") or (i.get("country") if i.get("country") != "USA" else None)) if x) or None, (i.get("rec") or {}).get("stars"), (i.get("rec") or {}).get("rank"), (i.get("rec") or {}).get("hs")])
    # 1.7.0: height and weight as context bars (the profile already lists them)
    V["height"] = {"r": [rnd(p[6], 0) if p[6] and 60 <= float(p[6]) <= 96 else None for p in P]}
    V["weight"] = {"r": [rnd(p[7], 0) if p[7] and 120 <= float(p[7]) <= 400 else None for p in P]}
    # a stat a season does not track has no value, never a number its data happens to allow (the registry's
    # start is what the page and the connector say)
    for st in C.STATS:
        if st.start and season < st.start and st.key in V:
            V[st.key] = {k: [None] * len(idx) for k in V[st.key]}
    means = {}
    q = [i for i, p in enumerate(P) if p[11]]
    doc = {"season": season, "through": str(d.date.max()) if len(d) else None, "generated": gen, "cols": ["id", "name", "team", "pos", "cls", "age", "ht", "wt", "gp", "gs", "min", "qual", "conf", "head", "jersey", "hometown", "stars", "recruit_rank", "high_school"],
           "players": P, "values": V, "samples": N, "qualified": len(q), "lg3": lg3, "lgft": lgft, "tier": "box" if season in C.BOX_TIER else "full"}
    # adjustment confidence: his games, and how his conference links to the rest of D1
    tbl = load_json(CF.TABLE)
    lk = CF.links(RT.game_table(season), conf)
    doc["links"] = {str(k): round(v, 1) for k, v in lk.items() if k}
    doc["adjconf"] = [CF.score(p[8], lk.get(p[12], 0.0), tbl) if tbl else None for p in P]
    if os.path.exists(CV.MODEL):
        CV.apply_doc(doc, season)
    slope = PR.apply_doc(doc, season)
    log(f"{season}: player ratings" + (f", lineup step slope {slope:.2f}" if slope else ", box score only"))
    # what his season counts for in Savant value: lost games back, blowouts in full
    FG.apply_doc(doc, pd.DataFrame({"eid": d.eid.values, "gid": d.gid.values, "min": d["min"].fillna(0).values, "ot": d.tm_ot.fillna(0).values, "margin": (d.tm_pts - d.tm_opp_pts).fillna(0).values}))
    size = jdump(os.path.join(public, "cbb", "s", f"{season}.json"), doc)
    log(f"{season}: s/ {len(P)} players, {len(q)} qualified, {size / 1e6:.2f} MB")
    return dict(pg=every, d=d, tot_all=tot_all, tb_all=tb_all, tb_nog=tb_nog, main=main, ident=ident, pos=pos, conf=conf, ids=ids, idx=idx, V=V, N=N, P=P, lg3=lg3, lgft=lgft, heads=heads)


# ---------------------------------------------------------------- team-season files
def ncaa_games(G):
    return G[(G.stype == 3) & G.note.str.contains("men's basketball championship", case=False, na=False)]


def ncaa_field(G):
    """The teams in the NCAA tournament, from the postseason games themselves."""
    g = ncaa_games(G)
    return set(g.home) | set(g.away)


QUADS = {"home": (30, 75, 160), "neutral": (50, 100, 200), "away": (75, 135, 240)}


def quad_of(rank, site):
    if rank is None or (isinstance(rank, float) and math.isnan(rank)):
        return None
    a, b, c = QUADS[site]
    return 1 if rank <= a else 2 if rank <= b else 3 if rank <= c else 4


SPLIT_STATS = ("gp", "mins", "poss", "pts", "ts", "efg", "fg3", "ast", "reb", "tov_pct", "usg", "stl_pct", "blk_pct")


def split_rows(d, team_rank, net):
    """The card's splits for one player's rows: the same rates() as the season."""
    site = np.where(d.neutral.values, "Neutral", np.where(d.tm_home.astype(bool).values, "Home", "Road"))
    mon = pd.to_datetime(d.date).dt.strftime("%b").values
    conf = np.where(d.confgame.values.astype(bool), "Conference", "Non-conference")
    tourn = (d.stype.values == 3)
    top50 = d.tm_opp.map(lambda t: (team_rank.get(t) or 999) <= 50).values
    keys = [("Site", site), ("Conference", conf), ("Month", mon)]
    return keys, tourn, top50


def assist_pairs(season, d):
    """1.7.0, the team page's "Who assists whom": {team: {(passer, scorer): [assists, points]}} from shots.pkl,
    D1 games with play-by-play, garbage time out, teammates only. None for a season without play-by-play."""
    p = os.path.join(SZ.OUT, season, "shots.pkl")
    if season in C.BOX_TIER or not os.path.exists(p):
        return None
    S = pd.read_pickle(p)
    ok = set(d[d.pbp_ok].gid)
    S = S[S.gid.isin(ok) & (S.g == 0) & S.made.astype(bool) & S.ast.notna() & S.eid.notna()]
    team_of = {(g, str(e)): t for g, e, t in d[["gid", "eid", "team"]].itertuples(index=False)}
    out = {}
    for g, t, a, e, three in zip(S.gid, S.team, S.ast, S.eid, S.three):
        if team_of.get((g, str(a))) != t or team_of.get((g, str(e))) != t:
            continue
        x = out.setdefault(t, {}).setdefault((str(a), str(e)), [0, 0])
        x[0] += 1
        x[1] += 3 if int(three) else 2
    return out


def team_results(G):
    """{team: [its games in date order]}, from the games table, one row a final: [gid, date, opponent, home, neutral,
    points, opponent's points, non-D1, postseason, overtimes, clean lineups]. B321 (Dec 22 2026): these came from the
    player lines, and a season on box scores alone keeps none for a game whose lines do not add up to the final, so
    VCU 2018-19 (25-8) listed 17 of its 33 games and nothing said so."""
    out = defaultdict(list)
    for r in G.reset_index().sort_values(["date", "gid"]).itertuples():
        for team, opp, home, pts, opp_pts in ((r.home, r.away, 1, r.hs, r.as_), (r.away, r.home, 0, r.as_, r.hs)):
            out[team].append([r.gid, r.date, opp, home, int(r.neutral), int(pts), int(opp_pts), int(r.non_d1 > 0), int(r.stype == 3), int(r.ot), int(bool(r.lineup_ok))])
    return out


def team_files(season, gen, ctx, public, log):
    pg, d, ids, ident, pos = ctx["pg"], ctx["d"], ctx["ids"], ctx["ident"], ctx["pos"]
    G = pd.read_pickle(os.path.join(SZ.OUT, season, "games.pkl")).set_index("gid")
    tm = load_json(os.path.join(public, "..", "public", "cbb", "x"), None)
    teams = load_json(os.path.join(HOME, "tmp-teams", f"{season}.json")) or {}
    rank = {t: r["rank"] for t, r in teams.items()}
    net = net_table(season)
    lu = lineups(season, ctx["lg3"] or 0.33, ctx["lgft"] or 0.72) if tracked(season)["court"] else {}
    names = ids["teams"]
    size = 0
    months = ["Nov", "Dec", "Jan", "Feb", "Mar", "Apr"]
    net_ast = assist_pairs(season, d)
    results, by_team = team_results(G), pg.groupby("team")
    for team in sorted(teams):          # every team in the table, one with no player line on file too (Iona 2009-10)
        g = by_team.get_group(team) if team in by_team.groups else pg.iloc[:0]
        gd = g.sort_values(["date", "gid"])
        men = gd.groupby("eid")["min"].sum().sort_values(ascending=False)
        no_min = set(men.index) - set(gd[gd.min_ok].eid)      # every game of his is one without minutes: not tracked
        roster = list(men.index)
        ix = {e: i for i, e in enumerate(roster)}
        sx = {str(e): i for e, i in ix.items()}
        log_rows = {}
        for e, x in gd.groupby("eid"):
            rows = []
            for r in x.itertuples():
                gm = G.loc[r.gid]
                opp = r.tm_opp
                rows.append([r.gid, r.date[5:], opp, 1 if r.tm_home else 0, int(gm.neutral), int(r.tm_pts), int(r.tm_opp_pts), rnd(r.min, 0) if r.min_ok else None, int(r.b_pts), int(r.b_fgm), int(r.b_fga), int(r.b_fg3m), int(r.b_fg3a),
                             int(r.b_ftm), int(r.b_fta), int(r.b_oreb + r.b_dreb), int(r.b_ast), int(r.b_tov), int(r.b_stl), int(r.b_blk), int(r.b_pf), int(r.starter), int(gm.non_d1 > 0), int(gm.stype == 3)])
            log_rows[str(ix[e])] = rows
        # splits
        dd = d[d.team == team].copy()
        splits = {}
        if len(dd):
            dd["_site"] = np.where(dd.neutral.values, "Neutral", np.where(dd.tm_home.astype(bool).values, "Home", "Road"))
            # B319: 2 is a conference tournament game: in the conference row, which then says so
            ck = dd.gid.map(ctx["conf_kind"]).fillna(0).values
            dd["_conf"] = np.where(ck > 0, "Conference, tournament included" if (ck == 2).any() else "Conference", "Non-conference")
            dd["_mon"] = pd.to_datetime(dd.date).dt.strftime("%b").values
            dd["_tourn"] = np.where(dd.stype.values == 3, "Postseason", None)

            def qd(r):
                s = "neutral" if r.neutral else ("home" if r.tm_home else "away")
                q = quad_of(net.get(r.tm_opp), s)
                return f"Quad {q}" if q else None

            dd["_q"] = [qd(r) for r in dd.itertuples()] if net else None
            # opponent quality, by our own ratings, so it works in every season. The rows overlap.
            field = ncaa_field(G)
            for name, test in (("vs top 50", lambda t: (rank.get(t) or 999) <= 50), ("vs top 100", lambda t: (rank.get(t) or 999) <= 100), ("vs NCAA tournament teams", lambda t: t in field)):
                sub = dd[dd.tm_opp.map(test)]
                if len(sub):
                    rt = A.rates(A.sumby(sub, gt=True, by=sub.eid.astype(str).values))
                    for e, row in rt.iterrows():
                        splits.setdefault(str(ix[e]), {}).setdefault("quality", []).append([name] + [rnd(row[x], 4 if x in ("pts", "ast", "reb") else 1) for x in SPLIT_STATS])
            # 1.7.0: vs teams in the AP Top 25 at the time (the last poll on or before the game); a season
            # without the poll on file shows no such row
            apr = AP.ranker(season)
            if apr is not None:
                sub = dd[[(apr(t, dt) or 99) <= 25 for t, dt in zip(dd.tm_opp, dd.date)]]
                if len(sub):
                    rt = A.rates(A.sumby(sub, gt=True, by=sub.eid.astype(str).values))
                    for e, row in rt.iterrows():
                        splits.setdefault(str(ix[e]), {}).setdefault("quality", []).append(["vs AP top 25"] + [rnd(row[x], 4 if x in ("pts", "ast", "reb") else 1) for x in SPLIT_STATS])
            for label, col in (("site", "_site"), ("conf", "_conf"), ("month", "_mon"), ("quad", "_q"), ("post", "_tourn")):
                sub = dd[dd[col].notna()]
                if not len(sub):
                    continue
                keyed = sub.eid.astype(str) + "|" + sub[col].astype(str)
                rt = A.rates(A.sumby(sub, gt=True, by=keyed.values))
                for k, row in rt.iterrows():
                    e, name = k.split("|", 1)
                    splits.setdefault(str(ix[e]), {}).setdefault(label, []).append([name] + [rnd(row[s], 4 if s in ("pts", "ast", "reb") else 1) for s in SPLIT_STATS])
            nog = A.rates(A.sumby(dd, gt=False, by=dd.eid.astype(str).values))
            alls = A.rates(A.sumby(dd, gt=True, by=dd.eid.astype(str).values))
            for e in nog.index:
                splits.setdefault(str(ix[e]), {})["garbage"] = [["With garbage time"] + [rnd(alls.at[e, s], 4 if s in ("pts", "ast", "reb") else 1) for s in SPLIT_STATS],
                                                                  ["Without"] + [rnd(nog.at[e, s], 4 if s in ("pts", "ast", "reb") else 1) for s in SPLIT_STATS]]
            for v in splits.values():
                if "month" in v:
                    v["month"].sort(key=lambda r: months.index(r[0]) if r[0] in months else 9)
        # results
        res = results[team]
        L = lu.get(team) or {}
        map_ids = lambda lst: [ix.get(e, -1) for e in lst]  # noqa: E731
        units = {}
        for n, rows in (L.get("units") or {}).items():
            units[n] = [dict(r, ids=map_ids(r["ids"])) for r in rows]
        fives = [[map_ids(f[0])] + f[1:] for f in (L.get("fives") or [])]
        doc = dict(season=season, team=team, name=names.get(team, {}).get("loc"), generated=gen, roster=[[e, (ident.get(e) or {}).get("name") or ids["names"].get(e), (pos.get(e) or [None, None])[1], (ident.get(e) or {}).get("cls"), None if e in no_min else rnd(men[e], 0)] for e in roster],
                   results=res, one_box=sorted(gd[gd.one_box].gid.unique()) if "one_box" in gd else [], box_games=[int(gd.gid.nunique()), len(res)], log=log_rows, splits=splits, units=units, fives=fives, team_adj=L.get("team_adj"),
                   assists=[[sx[a], sx[b], n, p] for (a, b), (n, p) in sorted((net_ast.get(team) or {}).items(), key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]))
                            if a in sx and b in sx][:15] if net_ast is not None else None)
        size += jdump(os.path.join(public, "cbb", "t", season, f"{team}.json"), doc)
    log(f"{season}: t/ {len(teams)} teams, {size / 1e6:.1f} MB")
    return size


# ---------------------------------------------------------------- careers and comps
RAPM_MIN = 500            # possessions in the pool below which RAPM is a low sample: no percentile, on the card or in a career
CAREER_STATS = ("value", "pts", "ts", "fg3", "ast_pct", "tov_pct", "orb_pct", "drb_pct", "stl_pct", "blk_pct", "usg", "rapm", "bi")


def nearest(df, feats, current):
    """{(player, season): his five nearest player-seasons} over df (one row per qualified player-season: e, s, pos,
    age, name, team and the feats). Same position, within a year of age, another player, and (B55, Dec 2026) never a
    season in progress: its numbers move every night, and a finished season's comps moved with them (5,020 of them
    were 2026-27 seasons, some nine games old, on Dec 18). A player of the season in progress is compared with
    finished seasons only.
    The scales are still every qualified player-season's, the live season's included (each stat's mean and spread,
    and the median distance a match is read against), so a finished season's matches still move a little as the
    season goes on. Measured Dec 18 2026 and left: on the finished seasons' scales alone 5,317 more finished
    player-seasons would change comps and 12,678 more would move a match by 0.01 or 0.02, a change of what the
    match is read against rather than this bug."""
    df = df.copy()
    done = df.s.values != current
    for k in feats:
        c = pd.to_numeric(df[k], errors="coerce")
        m, sd = c.mean(), c.std()
        df[k] = ((c - m) / sd).fillna(0.0) if sd and np.isfinite(sd) else 0.0
    X = df[list(feats)].values
    comps = {}
    W = np.array(list(feats.values()))
    for pos in PS.POSITIONS:
        ii = np.where(df.pos.values == pos)[0]
        for a in range(0, len(ii), 500):
            batch = ii[a:a + 500]
            D = np.sqrt((((X[batch, None, :] - X[ii][None, :, :]) ** 2) * W).sum(axis=2) / W.sum())
            for bi_, i in enumerate(batch):
                age = df.age.values[i]
                typ = float(np.median(D[bi_])) or 1.0
                ok = (np.abs(df.age.values[ii] - age) <= 1.0) & (df.e.values[ii] != df.e.values[i]) & done[ii]
                dist = np.where(ok, D[bi_], np.inf)
                top = np.argsort(dist, kind="stable")[:5]
                comps[(df.e.values[i], df.s.values[i])] = [[df.e.values[ii][j], df.name.values[ii][j], df.s.values[ii][j], df.team.values[ii][j], rnd(max(0.0, 1 - dist[j] / typ), 2)] for j in top if np.isfinite(dist[j])]
    return comps


def comps_from(comps, season):
    """The (player, season, comp) whose comp is a player-season of `season`."""
    return [(e, s, c[1]) for (e, s), cs in comps.items() for c in cs if c[2] == season]


def pct_off_card(rows):
    """The (player, season, stat, percentile) a career row would print outside the card's 1..99 (B49: 8,080 read
    100th and 31,877 read 0 on Dec 18 2026, where the card printed 99th and 1st)."""
    return [(e, x["s"], k, v[1]) for e, r in rows.items() for x in r for k, v in (x.get("v") or {}).items()
            if v[1] is not None and not 1 <= v[1] <= 99]


def careers(contexts, public, log):
    """Each man's seasons with percentiles vs D1 at his position (raw), and his nearest comps."""
    rows = defaultdict(list)
    bio = {}
    for season, ctx in contexts.items():
        P, V = ctx["P"], ctx["V"]
        for pos in PS.POSITIONS:
            q = [i for i, p in enumerate(P) if p[11] and p[3] == pos]
            # RAPM's pool is the card's: the men past its floor (career rows read 44th where the card said 40th)
            deep = lambda i: ((ctx.get("rapm_n") or [0] * len(P))[i] or 0) >= RAPM_MIN  # noqa: E731
            ref = {k: [(V[k].get("a") or V[k]["r"])[i] for i in q if k != "rapm" or deep(i)] for k in CAREER_STATS if k in V}
            for i, p in enumerate(P):
                if p[3] != pos:
                    continue
                r = {"s": season, "t": p[2], "p": p[3], "c": p[4], "g": p[8], "m": p[10], "q": p[11], "v": {}}
                for k in CAREER_STATS:
                    if k not in V:
                        continue
                    arr = V[k].get("a") or V[k]["r"]
                    v = arr[i]
                    st = C.BY_KEY[k]
                    r["v"][k] = [v, pct(ref[k], v, st.lower) if len(ref[k]) >= C.MIN_POOL and (k != "rapm" or deep(i)) else None]
                rows[p[0]].append(r)
                bio[p[0]] = [p[1], p[6], p[7]]
    # Comps (Nov 2026 rework). Opponent-adjusted rates where a stat has them, plus box impact (how
    # good) and the defenses faced (what level), weighted, so a high-major star's neighbours are
    # players of his calibre and schedule, not low-major lookalikes. The match is 0-1: 1 - distance
    # / the median distance to every qualified player at his position, floored at 0.
    feats = {"pts": 1.0, "ts": 1.0, "fg3": 0.6, "tpar": 1.0, "ast_pct": 1.0, "tov_pct": 0.7, "orb_pct": 1.0, "drb_pct": 1.0,
             "stl_pct": 1.0, "blk_pct": 1.0, "usg": 1.0, "rim_freq": 0.8, "bi": 2.0, "def_faced": 1.5}
    allrows = []
    for season, ctx in contexts.items():
        P, V = ctx["P"], ctx["V"]
        for i, p in enumerate(P):
            if p[11] and p[5]:
                vals = []
                for k in feats:
                    v = V.get(k) or {}
                    arr = v.get("a") or v.get("r") or [None] * len(P)
                    vals.append(arr[i])
                allrows.append([p[0], season, p[3], p[5], p[1], p[2]] + vals)
    comps = nearest(pd.DataFrame(allrows, columns=["e", "s", "pos", "age", "name", "team"] + list(feats)), feats, C.CURRENT)
    late = comps_from(comps, C.CURRENT)
    if late:
        raise SystemExit(f"comps: {len(late)} player-seasons compared with the season in progress, e.g. {late[:3]} (B55)")
    off = pct_off_card(rows)
    if off:
        raise SystemExit(f"careers: {len(off)} percentiles outside the card's 1..99, e.g. {off[:3]} (B49)")
    shards = defaultdict(dict)
    for e, r in rows.items():
        r.sort(key=lambda x: x["s"])
        for x in r:
            c = comps.get((e, x["s"]))
            if c:
                x["cmp"] = c
        shards[e[-2:]][e] = {"b": bio[e], "r": r}
    n = 0
    for k, v in shards.items():
        n += jdump(os.path.join(public, "cbb", "p", f"{k}.json"), v)
    log(f"careers: {len(rows)} players, {len(shards)} shards, {n / 1e6:.1f} MB")
    return len(rows)


# ---------------------------------------------------------------- index files
def tracked(season):
    g = load_json(os.path.join(SZ.OUT, season, "gates.json")) or {}
    if season in C.BOX_TIER:
        return dict(shots=False, court=False, tier="box", box_gate=g.get("box_gate"), box_gate_raw=g.get("box_gate_raw"), coord_rate=None, lineup_rate=None, games=g.get("d1_games"),
                    **({"box_from": NB.SOURCE} if season in NB.SEASONS else {}))       # the page credits it on every view of the season
    # §3: a season keeps a section only if its gate passed
    shots = (g.get("coord_rate") or 0) >= 0.85
    court = (g.get("lineup_ok_rate_of_d1") or 0) >= COURT_MIN
    return dict(shots=shots, court=court, tier="full", box_gate=g.get("box_gate"), box_gate_raw=g.get("box_gate_raw"), coord_rate=g.get("coord_rate"), lineup_rate=g.get("lineup_ok_rate_of_d1"), games=g.get("d1_games"))


def registry(public, gen):
    settle = load_json(os.path.join(HOME, "settle.json")) or {}
    stats = []
    for s in C.STATS:
        k = settle.get(s.settle) or ({"k": C.ONOFF_SETTLE[s.key], "unit": "possessions on the thinner side"} if s.key in C.ONOFF_SETTLE
                                       else {"k": C.GAMES_SETTLE[s.key], "unit": "games"} if s.key in C.GAMES_SETTLE else {})
        stats.append(dict(key=s.key, label=s.label, group=s.group, kind=s.kind, unit=s.unit, lower=s.lower, sample=s.n, start=s.start, family=s.family,
                          k=k.get("k"), sample_unit=k.get("unit"), gt_side=C.GT_SIDE.get(s.key), floor=C.FLOORS.get(s.key), floor_unit=C.FLOOR_UNIT.get(s.key), settle_sample=C.SETTLE_SAMPLE.get(s.key), **({"pool": C.POOL[s.key]} if s.key in C.POOL else {}), **({"pull": C.GAMES_PULL} if s.key in C.GAMES_SETTLE else {}), what=s.what, formula=s.formula, source=s.source, note=s.sample))
    adj = load_json(os.path.join(HOME, "adjust-test.json")) or {}
    return jdump(os.path.join(public, "cbb", "registry.json"), dict(version=C.VERSION, generated=gen, groups=C.GROUPS, stats=stats, adjusted=adj.get("adjust", []), three_prior=settle.get("_three_prior"),
                                                                     rapm_early=C.RAPM_EARLY, rapm_final=C.RAPM_FINAL, rapm_pool=C.RAPM_POOL, min_pool=C.MIN_POOL, qual_min_share=C.QUAL_MIN_SHARE, per=[70, 100], high_major=sorted(AJ.HIGH_MAJOR), rapm_min=RAPM_MIN))


def games_lite(public, season):
    d = json.loads(gzip.decompress(open(os.path.join(public, "cbb", "games", f"{season}.json.gz"), "rb").read()))
    return d


def is_final_lite(season, d):
    """From the published games file: the same rule as is_final."""
    if season < C.CURRENT:
        return True
    ix = d["cols"].index("title_game")
    return any(r[ix] for r in d["rows"])


def lite(public, season):
    """A finished season as the files already published have it."""
    d = gzip.decompress(open(os.path.join(public, "cbb", "s", f"{season}.json.gz"), "rb").read())
    return json.loads(d)


def cloud_owns_current(public):
    """True when this run must leave the season in progress alone: it writes the repo's own public/ from
    outside GitHub Actions. Only the cloud publishes the season in progress (Dec 2026): the Mac's copy of
    ESPN and the cloud's drifted apart, and every Mac build of it republished different numbers until the
    cloud's next refresh put its own back. A build into any other folder (determinism.py's) is free, and
    CBB_LOCAL_CURRENT=1 overrides."""
    return (os.path.realpath(public) == os.path.realpath(PUBLIC) and not os.environ.get("GITHUB_ACTIONS")
            and os.environ.get("CBB_LOCAL_CURRENT") != "1")


INDEX_OWN = ("season", "through", "players", "qualified", "context", "final")


def published_tracked(public, season):
    """The season's tracked fields as the published index has them (the cloud's), for a local build."""
    try:
        idx = json.loads(gzip.decompress(open(os.path.join(public, "cbb", "index.json.gz"), "rb").read()))
    except (OSError, ValueError):
        return None
    row = next((r for r in idx.get("seasons", []) if r.get("season") == season), None)
    # INDEX_OWN: main() works these out itself. "final" joined them on Dec 19 2026 (B59) and was not left out here, so
    # every local build stopped at its last step, the index (dict() got multiple values for 'final').
    return {k: v for k, v in row.items() if k not in INDEX_OWN} if row else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--public", default=PUBLIC)
    ap.add_argument("--generated", default=None)
    ap.add_argument("--merge", default=None, help="rebuild only this season; the rest come from public/cbb")
    ap.add_argument("--revalue", action="store_true", help="only re-apply the value model and the player ratings to the published tables")
    ap.add_argument("seasons", nargs="+")
    a = ap.parse_args()
    log = lambda m: print(time.strftime("%H:%M:%S"), m, flush=True)  # noqa: E731
    gen = a.generated or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    public = os.path.abspath(a.public)
    local = cloud_owns_current(public) and C.CURRENT in a.seasons
    if local and a.merge == C.CURRENT:
        raise SystemExit(f"{C.CURRENT} is the season in progress and only the cloud publishes it; this build writes the repo's "
                         f"public/ from outside GitHub Actions. Build it into another folder (--public), or set CBB_LOCAL_CURRENT=1.")
    registry(public, gen)
    tr = {}
    os.makedirs(os.path.join(HOME, "tmp-teams"), exist_ok=True)
    keep = []
    for s in a.seasons:
        g = load_json(os.path.join(SZ.OUT, s, "gates.json")) or {}
        if s in C.BOX_TIER and (g.get("box_gate") or 0) < C.BOX_GATE:
            log(f"{s}: box gate {g.get('box_gate')} under {C.BOX_GATE}: stays off the site")
            continue
        keep.append(s)
    a.seasons = keep
    for s in a.seasons:
        tr[s] = tracked(s)
        if local and s == C.CURRENT:
            tr[s] = published_tracked(public, s) or tr[s]
            log(f"{s}: the season in progress stays as the cloud published it (only the cloud publishes it)")
            continue
        if a.revalue:
            d = lite(public, s)
            CV.apply_doc(d, s)
            PR.apply_doc(d, s)
            jdump(os.path.join(public, "cbb", "s", f"{s}.json"), d)
            continue
        if a.merge and s != a.merge:
            continue
        G = pd.read_pickle(os.path.join(SZ.OUT, s, "games.pkl"))
        T = pd.read_pickle(os.path.join(SZ.OUT, s, "tg.pkl"))
        ids = load_json(os.path.join(SZ.OUT, s, "ids.json"))
        CR.leagues(s, ids["teams"])
        rat = team_ratings(s)
        mk = load_json(os.path.join(HOME, "ratings", f"market-{s}.json"))
        bpi = load_json(os.path.join(HOME, "bpi", f"table-{s}.json")) or {}
        if not rat.get("teams"):
            log(f"{s}: no ratings yet; skipped")
            continue
        rec = CR.records(s, log)
        kind = CR.kinds(G, rec)
        off = CR.disagree(G, kind, rec, s == C.CURRENT)
        log(f"{s}: conference records from ESPN's standings, {len(rec)} teams; our games disagree for {len(off)}")
        if len(off) > CR.MAX_SHARE * len(rec):
            raise SystemExit(f"{s}: our conference games and ESPN's standings disagree for {len(off)} of {len(rec)} teams (team, ours, ESPN's): {off[:6]} (B319)")
        rec = CR.shown(G, kind, rec)
        rows = team_rows(s, G, T, ids, rat, mk, bpi, net_table(s), rec)
        json.dump({r["id"]: r for r in rows}, open(os.path.join(HOME, "tmp-teams", f"{s}.json"), "w"))
        jdump(os.path.join(public, "cbb", "teams", f"{s}.json"), dict(season=s, generated=gen, teams=rows, lg=rat.get("lg"), tempo=rat.get("lt"), market_home=(mk or {}).get("home"), market_lines=(mk or {}).get("lines")))
        ctx = player_season(s, gen, public, None, log)
        ctx["conf_kind"] = kind
        team_files(s, gen, ctx, public, log)
        try:                                     # play context (context.py); a failure leaves the rest
            import context as CX
            CX.build(s, public, log)
        except Exception as e:  # noqa
            log(f"::warning::play context for {s} failed: {type(e).__name__}: {e}")
        games = []
        for r in G.itertuples():
            games.append([r.gid, r.date, r.home, r.away, r.hs, r.as_, int(r.neutral), int(kind[r.gid] > 0), int(r.stype == 3), int(r.non_d1 > 0), int(r.ot), rnd(r.spread, 1), rnd(r.total, 1), int(r.pbp_ok), int(r.lineup_ok), int(r.box_ok), int(r.stype == 3 and "national championship" in (r.note or "").lower() and "men's basketball championship" in (r.note or "").lower()), int(getattr(r, "lineup_repaired", 0) or 0)])
        jdump(os.path.join(public, "cbb", "games", f"{s}.json"), dict(season=s, cols=["gid", "date", "home", "away", "home_pts", "away_pts", "neutral", "conf_game", "postseason", "non_d1", "ot", "home_spread", "total", "pbp_ok", "lineup_ok", "box_ok", "title_game", "lineup_repaired"], rows=games))
        if s == C.CURRENT and not os.path.exists(os.path.join(public, "cbb", "finish", f"{s}.json.gz")):
            # "Big Ten final", "Sweet 16" on the game lists. Once finishes.py has written the season, its names stand
            import finishes as FN
            named = FN.live_rounds(s, [(r.gid, r.date, r.home, r.away, r.stype, r.note) for r in G.itertuples()], {t["id"]: t["conf"] for t in rows})
            if named:
                jdump(os.path.join(public, "cbb", "rounds", f"{s}.json"), dict(season=s, games=named))
    docs = {}
    for s in a.seasons:
        p = os.path.join(public, "cbb", "s", f"{s}.json.gz")
        if os.path.exists(p):
            d = lite(public, s)
            gone = no_ghosts(d["values"])
            if gone:
                log(f"{s}: {gone} adjusted values with no raw value left out of careers and comps (B224; a rebuild of the season ends them)")
            PS.check_labels(s, (p[3] for p in d["players"]))      # careers and comps read every season's labels together
            docs[s] = {"P": d["players"], "V": d["values"], "rapm_n": d["samples"].get("rapm_n"), "through": d["through"]}
    careers(docs, public, log)
    seen, tn = {}, {}
    for s, c in docs.items():
        for p in c["P"]:
            seen[p[0]] = [p[0], p[1], p[2], s, p[3], int(p[11])]
        tp = os.path.join(public, "cbb", "teams", f"{s}.json.gz")
        for r in json.loads(gzip.decompress(open(tp, "rb").read()))["teams"]:
            tn[r["id"]] = [r["id"], r["name"], r["abbr"], r["conf"], s, r["color"]]
    jdump(os.path.join(public, "cbb", "search.json"), dict(players=sorted(seen.values(), key=lambda x: (x[1] or "", x[0])), teams=sorted(tn.values(), key=lambda x: (x[1] or "", x[0]))))
    # the All-Savant Teams, every season, and the honours that follow from them
    hon = defaultdict(list)
    lk = None
    for s in docs:
        doc = lite(public, s)
        if "value" not in doc["values"]:
            continue
        G = games_lite(public, s)
        t = AS.teams(doc, is_final_lite(s, G), note=None if s not in ("2019-20",) else "No NCAA tournament: the season was called off in March 2020.")
        jdump(os.path.join(public, "cbb", "allsavant", f"{s}.json"), t)
        for e, key, label in AS.honours(t):
            hon[e].append([s, key, label])
    jdump(os.path.join(public, "cbb", "honours.json"), hon)
    lnk = links(seen, tn, public)
    lnk["draft_honours"] = {d: hon[e] for e, d in lnk["draft"].items() if e in hon}
    jdump(os.path.join(public, "cbb", "links.json"), lnk)
    newest = list(docs)
    dflt, dnote = latest_with_data(newest, docs, public)
    def ctx_of(s):
        """What play context a season has on the site: "full", "rotation" or None."""
        p = os.path.join(public, "cbb", "ctx", s, "league.json.gz")
        if not os.path.exists(p):
            return None
        return "full" if json.loads(gzip.decompress(open(p, "rb").read())).get("pbp") else "rotation"
    idx = dict(version=C.VERSION, generated=gen, current=newest[-1], seasons=[dict(season=s, through=docs[s]["through"], players=len(docs[s]["P"]), qualified=sum(1 for p in docs[s]["P"] if p[11]), context=ctx_of(s), final=s < C.CURRENT or is_final_lite(s, games_lite(public, s)), **tr[s]) for s in newest], default_season=dflt, landing_note=dnote)
    jdump(os.path.join(public, "cbb", "index.json"), idx)
    log("index written")
    # the player rating's "Why it matters": this season's teams against last season's ratings. Its check stops the build
    if C.CURRENT in docs and os.path.exists(os.path.join(public, "cbb", "rating-proof.json.gz")):
        w = WHY.now(C.CURRENT, public)
        log(f"{C.CURRENT}: rating proof " + (f"{len(w['net'])} teams" if w else "not yet"))


def links(seen, tn, public):
    """Cards link to NBA Draft Savant and NBA Savant where the player exists there. Name and
    school must both agree, so a namesake never gets the link."""
    norm = lambda x: "".join(c for c in (x or "").lower() if c.isalpha())  # noqa: E731
    out = {"draft": {}, "nba": {}, "by_draft": {}}
    p = os.path.join(public, "data.json")
    d = load_json(p) or {"players": []}
    by = defaultdict(list)
    for e, r in seen.items():
        by[norm(r[1])].append(r)
    for x in d["players"]:
        co = norm(x.get("college"))
        cands = [(r, norm(tn.get(r[2], [None, ""])[1])) for r in by.get(norm(x.get("name")), ())]
        # An exact school first. A partial one only when it is the sole candidate: "texas" sits
        # inside "northtexas", and in 2010-11 that gave Texas's Tristan Thompson a namesake's honour.
        hit = [r for r, sc in cands if sc and sc == co]
        if not hit:
            part = [r for r, sc in cands if sc and co and (sc in co or co in sc)]
            hit = part if len(part) == 1 else []
        for r in hit:
            out["draft"][r[0]] = x["id"]
            out["by_draft"][x["id"]] = r[0]
    ids = load_json(os.path.join(HERE, "..", "basketball", "seed", "espn_ids.json")) or {}
    for e in seen:
        if e in ids:
            out["nba"][e] = ids[e]
    return out


def latest_with_data(newest, contexts, public):
    """The current season, once the median team has played 10 games; until then the last full one."""
    cur = newest[-1]
    t = json.loads(gzip.decompress(open(os.path.join(public, "cbb", "teams", f"{cur}.json.gz"), "rb").read()))["teams"]
    gp = sorted(r["gp"] for r in t)
    if gp and gp[len(gp) // 2] >= 10:
        return cur, None
    return C.LAST_FINAL, f"{cur} has barely started, so this is {C.LAST_FINAL}. The current season takes over once the median team has played 10 games."


if __name__ == "__main__":
    main()
