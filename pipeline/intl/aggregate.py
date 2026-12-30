"""aggregate.py — one formula per stat. `counts()` turns player-game rows into per-game numerators and
denominators; `rates()` turns any sum of them into the registry's stats, so seasons, splits and games
all go through the same arithmetic (CBB's shape).

On-floor shares (assist %, rebound %, block %, usage) use the box's minutes share of the team's
totals, Basketball-Reference's formulas, in every era alike, so a box-only season and a play-by-play
season are computed the same way. Possessions are counted from the play-by-play where it exists
(rebuild.py) and estimated from the team formula times minutes share where it doesn't.

Garbage time (`gt=False`) takes out the events inside flagged possessions and the possessions
themselves; minutes come out pro rata to possessions.
"""
import gzip
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import config as C  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl import zones as Z  # noqa: E402

FT = C.FT_FACTOR
BOX = ("pts", "fgm", "fga", "fg3m", "fg3a", "ftm", "fta", "oreb", "dreb", "ast", "stl", "blk", "tov", "pf")


def load(league, lbl, name):
    p = os.path.join(SZ.OUT, league, lbl, f"{name}.json.gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt", encoding="utf-8") as f:
        return json.load(f)


def has_fouls_drawn(df, league):
    """Does each row's game print fouls drawn? In a league with "fd_gaps" (leagues.py) a game where nobody drew a foul
    is a box score that leaves them out, not a zero. The other leagues are read as they always were."""
    if "fd" not in df:
        return pd.Series(False, index=df.index)
    if not L.LEAGUES[league].get("fd_gaps"):
        return pd.Series(True, index=df.index)
    return df.groupby("gid").fd.transform(lambda x: x.fillna(0).sum() > 0).astype(bool)


def frame(league, lbl):
    """Player-game rows joined to their team-game rows (prefix tm_ / op_)."""
    rows, team = load(league, lbl, "rows"), load(league, lbl, "team")
    if not rows:
        return None
    df = pd.DataFrame(rows)
    tm = pd.DataFrame(team)
    tmin = df.groupby(["gid", "team"])["min"].sum().rename("tm_min").reset_index()
    t = tm.merge(tmin, on=["gid", "team"], how="left")
    keep = ["gid", "team", "pts", "opp_pts", "poss", "opp_poss", "neutral", "home", "garbage_poss",
            "opp_garbage_poss", "g_pts_for", "g_pts_against", "team_oreb", "team_tov", "tm_min", "gt", "opp_gt"] + list(BOX) + ["opp_" + k for k in BOX]
    keep = list(dict.fromkeys(keep))             # "pts" is both the score and a box key
    t = t[[c for c in keep if c in t.columns]].rename(columns=lambda c: c if c in ("gid", "team", "tm_min") else "tm_" + c)
    df = df.merge(t, on=["gid", "team"], how="left")
    meta = load(league, lbl, "games") or {}
    df["date"] = df.gid.map(lambda g: (meta.get(g) or {}).get("date"))
    df["phase"] = df.gid.map(lambda g: ((meta.get(g) or {}).get("meta") or {}).get("phase"))
    gates = {g["gid"]: g for g in (load(league, lbl, "game_gates") or [])}
    df["clean"] = df.gid.map(lambda g: bool((gates.get(g) or {}).get("clean")))
    df["has_fd"] = has_fouls_drawn(df, league)
    df["est_poss"] = df.get("est_poss", pd.Series(False, index=df.index)).fillna(False).astype(bool)
    return df


def _gt(df, key, prefix=""):
    col = prefix + "gt"
    return df[col].map(lambda d: (d or {}).get(key, 0.0) if isinstance(d, dict) else 0.0).astype(float)


def counts(df, gt=True):
    """Per player-game numerators and denominators (a DataFrame aligned with df)."""
    c = pd.DataFrame(index=df.index)
    for k in BOX:
        c[k] = df[k].astype(float) - (0.0 if gt else _gt(df, k))
    for k in ("fd", "blka", "pir"):
        c[k] = df[k].astype(float)
    c["reb"] = c.oreb + c.dreb
    poss = df.poss.astype(float)
    dposs = df.dposs.astype(float)
    mins = df["min"].astype(float)
    unknown = mins.isna()              # he played, and nothing says for how long (rebuild.py)
    mins = mins.fillna(0.0)
    if not gt:
        gp, gd = df.g_poss.astype(float), df.g_dposs.astype(float)
        frac = np.where(poss + dposs > 0, (gp + gd) / (poss + dposs).replace(0, np.nan), 0.0)
        mins = mins * (1 - np.nan_to_num(frac))
        poss, dposs = poss - gp, dposs - gd
    c["min"], c["poss"], c["dposs"] = mins, poss, dposs
    c["fd_poss"] = poss.where(df["has_fd"], 0.0) if "has_fd" in df else poss
    c["games"] = 1.0
    tm_min = df.tm_min.astype(float).replace(0, np.nan)
    share = (mins / (tm_min / 5.0)).fillna(0.0)
    tm = {k: df["tm_" + k].astype(float) - (0.0 if gt else _gt(df, k, "tm_")) for k in BOX}
    op = {k: df["tm_opp_" + k].astype(float) - (0.0 if gt else _gt(df, k, "tm_opp_")) for k in BOX}
    tm_oreb = tm["oreb"] + df.tm_team_oreb.astype(float)
    tm_dreb = tm["dreb"]
    c["share"] = share
    c["astd"] = (share * tm["fgm"] - c.fgm).clip(lower=0)
    c["orbd"] = share * (tm_oreb + op["dreb"])
    c["drbd"] = share * (tm_dreb + op["oreb"])
    c["blkd"] = share * (op["fga"] - op["fg3a"])
    c["u"] = c.fga + FT * c.fta + c.tov
    c["Tu"] = share * (tm["fga"] + FT * tm["fta"] + tm["tov"] + df.tm_team_tov.astype(float))
    c["tsa"] = 2 * (c.fga + FT * c.fta)
    c["efgm"] = c.fgm + 0.5 * c.fg3m
    c["fgm2"], c["fga2"] = c.fgm - c.fg3m, c.fga - c.fg3a
    c["tm_min5"] = tm_min.fillna(0) / 5.0
    # on/off inputs (play-by-play games only; the clean flag decides whether they count)
    clean = df.clean.astype(bool)
    for k in ("on_pts", "on_pts_allowed"):
        c[k] = df[k].astype(float).fillna(0.0).where(clean, 0.0)
    c["on_poss"] = poss.where(clean, 0.0)
    c["on_dposs"] = dposs.where(clean, 0.0)
    for k in ("opp_fta", "opp_ftm", "opp_3a", "opp_3m"):
        c[k] = df[k].astype(float).fillna(0.0).where(clean, 0.0)
    c["tm_pts"] = df.tm_pts.astype(float).where(clean, 0.0)
    c["tm_opp_pts"] = df.tm_opp_pts.astype(float).where(clean, 0.0)
    c["tm_poss"] = df.tm_poss.astype(float).where(clean, 0.0)
    c["tm_opp_poss"] = df.tm_opp_poss.astype(float).where(clean, 0.0)
    if not gt:
        # garbage time out of every on/off term alike: his on-floor points and the team's totals
        # (before Dec 2 only the possessions came out, so on/off mixed the two; the RAPM build found it)
        g = lambda col: df[col].astype(float).fillna(0.0).where(clean, 0.0) if col in df else 0.0  # noqa: E731
        c["on_pts"] = c.on_pts - df.g_pts.astype(float).fillna(0.0).where(clean, 0.0)
        c["on_pts_allowed"] = c.on_pts_allowed - df.g_pts_allowed.astype(float).fillna(0.0).where(clean, 0.0)
        c["tm_pts"] = c.tm_pts - g("tm_g_pts_for")
        c["tm_opp_pts"] = c.tm_opp_pts - g("tm_g_pts_against")
        c["tm_poss"] = c.tm_poss - g("tm_garbage_poss")
        c["tm_opp_poss"] = c.tm_opp_poss - g("tm_opp_garbage_poss")
    c["pbp_poss"] = poss.where(~df.est_poss, 0.0)
    if unknown.any():
        # the game is his (games, PIR a game, the log); no rate can be taken over it, so its counts stay out of them
        c.loc[unknown, c.columns.difference(["games", "pir"])] = 0.0
    return c


def shot_counts(shots, lbl, gt=True):
    """{eid: {zone_m/zone_a, n_loc, dist, fb, ast3, ast_m, uast_m}} from rebuilt shots; gt=False leaves out the
    shots taken in garbage time, as counts() does."""
    out = {}
    for s in shots or []:
        e = s.get("eid")
        if not e or (not gt and s.get("garbage")):
            continue
        d = out.setdefault(e, {})
        z, m = Z.zone(s.get("x"), s.get("y"), s["three"], lbl)
        if z:
            d[z + "_a"] = d.get(z + "_a", 0) + 1
            d[z + "_m"] = d.get(z + "_m", 0) + s["made"]
            d["n_loc"] = d.get("n_loc", 0) + 1
            d["dist"] = d.get("dist", 0.0) + m
            if not s.get("no_order") and not s.get("no_seconds"):
                d["n_ord"] = d.get("n_ord", 0) + 1
                d["fb"] = d.get("fb", 0) + bool(Z.tags(s)[0])
        if s["made"] and not s.get("no_order"):
            d["fgm_pbp"] = d.get("fgm_pbp", 0) + 1
            if s.get("ast"):
                d["ast_m"] = d.get("ast_m", 0) + 1
                if s["three"]:
                    d["ast3"] = d.get("ast3", 0) + 1
            else:
                d["uast_m"] = d.get("uast_m", 0) + 1
            if s["three"]:
                d["fg3m_pbp"] = d.get("fg3m_pbp", 0) + 1
    return out


def _r(a, b, scale=1.0):
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(np.asarray(b, float) > 0, np.asarray(a, float) / np.asarray(b, float) * scale, np.nan)


def rates(t):
    """Registry stats from summed counts. Per-possession stats stay per possession (the page scales)."""
    r = pd.DataFrame(index=t.index)
    r["pts"] = _r(t.pts, t.poss)
    r["ts"] = _r(t.pts, t.tsa, 100)
    r["efg"] = _r(t.efgm, t.fga, 100)
    r["fg2"] = _r(t.fgm2, t.fga2, 100)
    r["fd"] = _r(t.fd, t.fd_poss)
    r["fg3"] = _r(t.fg3m, t.fg3a, 100)
    r["ft"] = _r(t.ftm, t.fta, 100)
    r["ast"] = _r(t.ast, t.poss)
    r["ast_pct"] = _r(t.ast, t.astd, 100)
    r["ast_to"] = _r(t.ast, t.tov)
    r["tov_pct"] = _r(t.tov, t.u, 100)
    r["orb_pct"] = _r(t.oreb, t.orbd, 100)
    r["drb_pct"] = _r(t.dreb, t.drbd, 100)
    r["reb"] = _r(t.reb, t.poss)
    r["stl_pct"] = _r(t.stl, t.dposs, 100)
    r["blk_pct"] = _r(t.blk, t.blkd, 100)
    r["pf"] = _r(t.pf, t.dposs)
    r["usg"] = _r(t.u, t.Tu, 100)
    r["min_share"] = _r(t["min"], t.tm_min5, 100)
    r["pace"] = _r(t.poss, t["min"], 40)
    r["tpar"] = _r(t.fg3a, t.fga, 100)
    r["ftr"] = _r(t.fta, t.fga, 100)
    r["pir"] = _r(t.pir, t.games)
    # on/off: on-court net per 100 minus off-court net per 100 (clean games)
    on_net = _r(t.on_pts, t.on_poss, 100) - _r(t.on_pts_allowed, t.on_dposs, 100)
    off_net = (_r(t.tm_pts - t.on_pts, t.tm_poss - t.on_poss, 100)
               - _r(t.tm_opp_pts - t.on_pts_allowed, t.tm_opp_poss - t.on_dposs, 100))
    r["onoff"] = on_net - off_net
    for z in ("rim", "smid", "lmid", "c3", "ab3"):
        if z + "_a" in t:
            r[z + "_fg"] = _r(t[z + "_m"], t[z + "_a"], 100)
    if "n_loc" in t:
        r["rim_freq"] = _r(t.get("rim_a", 0), t.n_loc, 100)
        r["mid_freq"] = _r(t.get("smid_a", 0) + t.get("lmid_a", 0), t.n_loc, 100)
        r["tr_freq"] = _r(t.get("fb", 0), t.get("n_ord", 0), 100)
        r["sdist"] = _r(t.get("dist", 0), t.n_loc)
    if "fgm_pbp" in t:                     # from the plays alone: a league with no shot locations has these too
        r["uast"] = _r(t.get("uast_m", 0), t.pbp_poss)
        r["three_ast"] = _r(t.get("ast3", 0), t.get("fg3m_pbp", 0), 100)
    return r


SAMPLE = {"n_tsa": "tsa", "n_fga": "fga", "n_fg2a": "fga2", "n_fg3a": "fg3a", "n_fta": "fta", "n_astd": "astd",
          "n_u": "u", "n_orbd": "orbd", "n_drbd": "drbd", "n_blkd": "blkd", "poss": "poss", "dposs": "dposs",
          "on_poss": "on_poss", "n_loc": "n_loc", "n_rim": "rim_a", "n_smid": "smid_a", "n_lmid": "lmid_a",
          "n_c3": "c3_a", "n_ab3": "ab3_a"}


def player_table(league, lbl, gt=True, df=None, shots=None, by=("eid",)):
    """Summed counts + rates per player-season (or per any grouping of the rows)."""
    df = frame(league, lbl) if df is None else df
    if df is None or df.empty:
        return None
    c = counts(df, gt)
    for k in by:
        c[k] = df[k].values
    t = c.groupby(list(by)).sum(numeric_only=True)
    if shots is not None and by == ("eid",):
        # shots of the games his other rates come from: not one the box has no minutes for, nor one it does not have him in
        his = set(zip(df["eid"], df["gid"], df["min"].notna()))
        shots = [s for s in shots if (s.get("eid"), s.get("gid"), True) in his]
        sc = pd.DataFrame.from_dict(shot_counts(shots, lbl, gt), orient="index")
        t = t.join(sc, how="left").fillna({k: 0 for k in sc.columns})
    r = rates(t)
    return t, r
