"""rapm.py — impact: box impact, regularized plus-minus, luck-adjusted on/off. Spec §7F, §7G, §7H.

    build(league, lbl, check=True) -> dict; writes OUT/rapm/<league>-<season>.json
    load(league, lbl)              -> {eid: {rapm, rapm_o, rapm_d, rapm_n, bi, bi_o, bi_d, onoff_luck, rapm_alt}}
    onoff_luck(league, lbl)        -> Series by eid
    stints(league, lbl)            -> the possession-start stints this module and lineups.py read
    python3 pipeline/intl/rapm.py euroleague [labels]   build (every season with court data by default)
    python3 pipeline/intl/rapm.py check                 the REPORT below -> OUT/rapm/report.json
    python3 pipeline/intl/rapm.py fit                   box-impact coefficients -> OUT/rapm/box_impact.json
    python3 pipeline/intl/rapm.py bi                    every season's box impact -> OUT/rapm/bi/ (the priors' input)

CBB Savant's design (pipeline/college/rapm.py) on EuroLeague data. One row per stint per offense:

    100 × points / possessions = competition + home + Σ offense(the five) − Σ defense(the five they face)

weighted by possessions, ridge toward a prior, solved exactly (sparse normal equations, not LSQR).
Defense is reported positive = allows fewer. rapm_n = the man's offensive possessions in the pool,
garbage time out (what SHOW_MIN reads). One intercept per competition; one home-court term.

THE STINTS. stints.json.gz (rebuild.py) keys a stint on every man on the floor at ANY event of a
possession, so a possession with a substitution inside it has six or seven men a side and fails the
5-on-5 filter. In clean 2026-27 EuroLeague games that is 21% of possessions, and they are the
free-throw possessions (FIBA substitutions come on fouls): 149 points per 100 against 107 for the
5-on-5 rest (EuroCup 147 vs 101). Dropping them takes most free throws out of the model: a defender
who fouls keeps none of the points his fouls gave, a man who draws fouls gets none of his. rebuild.py's
docstring says a stint is the ten on the floor "at the possession's start", and that is what this
module uses: `_walk` re-walks the cached normalized game (rebuild._order and rebuild.lineups, the same
functions, with rebuild_game's possession-opening rule restated) and keys each possession on the ten
at its opening event, the foul's lineup for the free throws after it. Each game must match
poss.json.gz possession for possession (count, offense, points) or it falls back to stints.json.gz's
5-on-5 rows (counted in the output's "stints" block). 2026-27: 139/139 clean EuroLeague games and
64/64 EuroCup match; every possession has five a side. The fix belongs in rebuild.py.
  Measured: training on stints.json.gz's 5-on-5 rows instead, held-out stint margins are worse by
  0.97 RMSE per 100 (EuroLeague 120.889 vs 119.923; EuroCup 122.842 vs 121.547).

GARBAGE TIME is out exactly: the walk is per possession and poss.json.gz flags each one, so a stint
keeps its non-garbage possessions and points (no dropping, no pro-rating). Only the fallback rows,
which carry one count per stint, are pro-rated by possessions.

BOX IMPACT (§7F): regression of pooled RAPM with no prior (lambda LAM_FLAT) on per-100 box stats,
offense (pts, ast, tov, oreb, 3PA, FTA, FGA, fouls drawn per 100 offensive possessions) and defense
(dreb, stl, blk, fouls per 100 defensive possessions) fitted apart, weighted by √possessions, men with
300+ possessions (CBB's rule; lowered to 150 or 50 until 40 men qualify, for a young season). Pooled
EuroLeague + EuroCup, every season with court data. It is the card's number and RAPM's prior. The
prior blends this season's box impact with last season's (either competition's file) by n/(n + 300),
CBB's preseason rule; a man with no line gets the mean of 100-400-possession men.
  Dec 2 2026, 2026-27 only: 184 men, R² 0.19 offense, 0.07 defense. Weak, as one season of RAPM is
  noisy: the target is the problem, not the features. Tried CBB's offense set with rim makes, ours with
  rim makes, ours without fouls drawn: box impact alone within 0.01 held-out RMSE of each other. Rim
  makes are out because they need shot coordinates, which not every season has.

POOLS: the season plus the four before it, 0.9 a year older (CBB's decay, not measurable until a
second season exists). EuroLeague and EuroCup are fitted per competition and jointly (players move
between them); Next Gen only alone, never with the men's game.

REPORT (python3 rapm.py check, Dec 2 2026; one season: EuroLeague 2026-27 139 clean games, EuroCup
64, Next Gen 32 built in a scratch OUT). Five folds by game, every held-out game once; RMSE per 100 of
held-out offense rows / of stint margins, possession-weighted; gaps are stint-margin MSE (baseline
minus RAPM, positive = RAPM better) ± a game-bootstrap SE.
  EuroLeague, joint, lambda 1500 with the prior: rows 78.553, margins 119.923.
    beats box impact alone (120.134) by 50.7 ± 21.7       PASS
    beats raw on/off (120.058) by 32.5 ± 19.8               PASS, 1.6 SE. On/off was given its best case:
          offense and defense halves, shrunk n/(n+k), summed over the five, scale a, with (k, a) chosen
          on the held-out games themselves (best k 1000, a 0.5)
    beats each competition's constant (120.256) by 79.9 ± 31.2
    the prior vs none (flat 119.932): 2.2 ± 6.3, nothing yet
  EuroCup, joint, lambda 1500 with the prior (64 games, about six a team): margins 121.547.
    beats box impact (121.765) by 53.1 ± 22.8, on/off (121.770) by 54.1 ± 45.8, constant (121.748) by
    48.9 ± 49.7 — right direction, too few games to call; the prior HURTS here (flat 121.451, −23 ± 26):
    the box fit is mostly EuroLeague men and generalizes poorly to a six-game EuroCup sample
  Lambda: EuroLeague best at 1500 with or without the prior (1000 and 2500 within 0.015; 250 and 500
    lose 0.2-0.6); EuroCup flat best at 500-1000, within noise of 1500. 1500 for both.
  Joint vs separate: identical ratings so far (r = 1.00: two men played both competitions in 2026-27,
    so nothing links the two scales yet). EuroLeague held-out favours joint by 2.6 ± 1.6 MSE; EuroCup
    favours separate by 9.8 ± 17.0 (noise). Published: joint, for both — the only measurable difference
    favours it, and it is the only fit that can put a man who changes competitions on one scale. The
    other is kept as rapm_alt; rerun `check` as seasons arrive (JOINT flips per league).
  Next Gen 2026-27 (32 games, two tournaments, scratch OUT): lambda 250 best (rows 74.358, margins
    110.391); beats box impact by 417 ± 186, constant by 560 ± 223, on/off by 580 ± 226. Talent spreads
    are wide at U18, so less shrinkage pays. Thin: the most possessions any player has is ~300 and six
    men reach SHOW_MIN; with four to six games a team, his rating is largely his team's.
  Show threshold (split_half: flat RAPM on alternate games, half-to-half r per bin of season
    possessions, Spearman-Brown to the full season), EuroLeague 2026-27:
        0-125: 0.36 (38 men), 125-250: -0.23 (52), 250-375: 0.47 (70), 375-500: 0.43 (61),
        500-625: 0.48 (53), 625-750: 0.25 (11 men)
    Nothing below 250, a flat ~0.45 from 250 to 625; no bin reaches 0.5 in one season. SHOW_MIN = 250,
    where the signal starts; hiding 250-500 would hide numbers as reliable as 500-625's. EuroCup can't
    say yet (5 men above 250). Next Gen's curve is >= 0.5 from 60 possessions, but that is team
    strength in a tournament, not players; it keeps 250.
  Year-to-year: not measurable (one season). `stability()` reports r for men shown in consecutive
    seasons once two exist; CBB's equivalent is the test to beat.
  Luck-adjusted on/off (§7H): onoff_luck reproduces aggregate's raw onoff to 1e-13 when the luck term is
    zero. Adjusted, the spread of men with 300+ possessions falls from 13.2 to 11.3 per 100 (r 0.90 with
    raw); half-season reliability 0.124 vs raw 0.114 (137 men) — slightly steadier, not significantly.
"""
import functools
import json
import os
import sys
import time
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
import scipy.sparse as sp
from scipy.sparse.linalg import spsolve

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import aggregate as A  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import net  # noqa: E402
from intl import rebuild as R  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl.sources import euroleague as el  # noqa: E402

OUT_DIR = os.path.join(SZ.OUT, "rapm")
BOXF = os.path.join(OUT_DIR, "box_impact.json")
POOL_YEARS = 5                 # the season and the four before it (spec)
AGE_DECAY = 0.9                # CBB's; one season so far, so not measured here (check scans it at 2+)
LAM = 1500.0                   # possessions of ridge toward the box prior; `check` scans (REPORT)
LAM_FLAT = 1500.0              # toward zero, for the box fit; `check` scans (REPORT)
LAM_BY = {k: l["rapm_lam"] for k, l in L.LEAGUES.items() if l.get("rapm_lam")}    # a league's own scan (REPORT)
PRIOR_K = 300.0                # this season's box vs last season's, by n / (n + k) (CBB's)
BOX_MIN = 300                  # possessions to enter the box fit (CBB's)
SHOW_MIN = 250                 # on-court possessions in the pool before RAPM shows (REPORT: the curve)
# both read from the registry (leagues.py: model_family, rapm_joint); no league is named here
JOINT = {k: True for k, l in L.LEAGUES.items() if l.get("rapm_joint")}   # publish the family's joint fit (REPORT: why)
FAMILY = {k: tuple(L.family(k)) or (k,) for k in L.LEAGUES if L.LEAGUES[k]["publish"]}
FOLDS = 5
LAMS = (250, 500, 1000, 1500, 2500, 4000, 6000)
BOX_O = ["pts", "ast", "tov", "orb", "fg3a", "fta", "fga", "fd"]
BOX_D = ["dreb", "stl", "blk", "pf"]
SIDE = ("poss", "pts", "gposs", "gpts", "fga", "fgm", "fg3a", "fg3m", "fta", "ftm", "oreb", "dreb", "tov")


# ------------------------------------------------------------------------------------------ stints
def _walk(g):
    """Possessions of one normalized game, in rebuild.py's order: offense, the ten at the opening
    event, and each team's counts inside it. The opening rule is rebuild_game's: a shot, free throw,
    turnover or rebound by the team without the ball opens its possession; Begin Period closes one."""
    teams = [g["home"], g["away"]]
    other = {teams[0]: teams[1], teams[1]: teams[0]}
    plays = R._order(g["plays"])
    state, _ = R.lineups(g, plays)
    out, cur = [], None
    for p in plays:
        k, tm = p["kind"], p["team"]
        if k == "period_start":
            cur = None
            continue
        if tm not in other:
            continue
        if k in ("fg2", "fg3", "ft", "tov", "oreb", "dreb") and (cur is None or cur["team"] != tm):
            st = state[p["i"]]
            cur = {"team": tm, "five": {t: tuple(sorted(st[t])) for t in teams}, "pts": 0,
                   "c": {t: Counter() for t in teams}}
            out.append(cur)
        if cur is None:
            continue
        c = cur["c"][tm]
        if k in ("fg2", "fg3"):
            c["fga"] += 1
            c["fg3a"] += k == "fg3"
            if p["made"]:
                c["fgm"] += 1
                c["fg3m"] += k == "fg3"
        elif k == "ft":
            c["fta"] += 1
            c["ftm"] += bool(p["made"])
        elif k in ("oreb", "dreb", "tov"):
            c[k] += 1
        if k in ("fg2", "fg3", "ft") and p["made"] and tm == cur["team"]:
            cur["pts"] += 1 if k == "ft" else (3 if k == "fg3" else 2)
    return out


def _raw_games(league, lbl, want):
    """{gid: normalized game} for the gids in `want`, from the raw cache only (never fetches)."""
    comp = L.LEAGUES[league]["competition"]
    if not comp or not net.have(f"{comp}/seasons.json.gz"):
        return {}
    out = {}
    for code in el.season_codes(comp, L.year_of(lbl)):
        if not net.have(f"{comp}/{code}/games.json.gz"):
            continue
        for row in (net.read(f"{comp}/{code}/games.json.gz") or {}).get("data") or []:
            gid = f"{code}_{row.get('gameCode')}"
            if gid in want and row.get("played"):
                g = el.normalize(comp, code, row["gameCode"], row, league, lbl)
                if g is not None and g["plays"]:
                    out[gid] = g
    return out


def _dur(ref):
    """Seconds per possession: to the next possession's first event, the first from the period's start,
    the last to the period's end."""
    d = [0.0] * len(ref)
    for i, x in enumerate(ref):
        t0 = x.get("t0")
        if t0 is None:
            continue
        per = x["period"]
        if i == 0 or ref[i - 1]["period"] != per:
            t0 = R.period_start(per)
        nxt = ref[i + 1] if i + 1 < len(ref) and ref[i + 1]["period"] == per else None
        end = nxt["t0"] if nxt is not None and nxt.get("t0") is not None else R.period_start(per) + R.period_len(per)
        d[i] = max(0.0, end - t0)
    return d


@functools.lru_cache(maxsize=None)
def stints(league, lbl, source="walk"):
    """(stints, info) for the clean games of a league-season. A stint: {gid, date, neutral, home, away,
    h5, a5, sec, h: {SIDE}, a: {SIDE}}. source="stints" reads only stints.json.gz's 5-on-5 rows."""
    games = A.load(league, lbl, "games") or {}
    gates = {g["gid"]: g for g in (A.load(league, lbl, "game_gates") or [])}
    clean = {g for g in games if (gates.get(g) or {}).get("clean")}
    info = Counter(games=len(games), clean_games=len(clean))
    out = []
    byg = defaultdict(list)
    for x in A.load(league, lbl, "poss") or []:
        byg[x["gid"]].append(x)
    files = A.load(league, lbl, "stints") or []
    # Since Dec 2 rebuild.py keys stints on the ten at each possession's first event and carries each
    # side's counts, seconds and garbage time, so the file is exact and needs no raw cache (the cloud has
    # none for finished seasons). The walk stays for files built before that.
    if source == "walk" and files and all("hc" in x for x in files):
        source = "file"
    raw = _raw_games(league, lbl, clean) if source == "walk" else {}
    if source == "file":
        for s in files:
            if s["gid"] not in clean or not s.get("clean"):
                continue
            m = games[s["gid"]]
            base = {"gid": s["gid"], "date": m.get("date") or "", "neutral": bool((m.get("meta") or {}).get("neutral")),
                    "home": m["home"], "away": m["away"]}
            h = dict(dict.fromkeys(SIDE, 0), **{k: v for k, v in s["hc"].items() if k in SIDE},
                     poss=s["hp"], pts=s["hpts"], gposs=s["hg"][0], gpts=s["hg"][1])
            a = dict(dict.fromkeys(SIDE, 0), **{k: v for k, v in s["ac"].items() if k in SIDE},
                     poss=s["ap"], pts=s["apts"], gposs=s["ag"][0], gpts=s["ag"][1])
            out.append(dict(base, h5=tuple(s["home"]), a5=tuple(s["away"]), sec=s["sec"], h=h, a=a))
            info["poss"] += s["n"]
        info["file"] = len({x["gid"] for x in out})
        return out, dict(info)
    fall = defaultdict(list)
    for s in A.load(league, lbl, "stints") or []:
        if s["gid"] in clean and s.get("clean") and s.get("clean_game", True):
            fall[s["gid"]].append(s)
    for gid in sorted(clean):
        m = games[gid]
        base = {"gid": gid, "date": m.get("date") or "", "neutral": bool((m.get("meta") or {}).get("neutral")),
                "home": m["home"], "away": m["away"]}
        ref = byg.get(gid, [])
        walk = _walk(raw[gid]) if gid in raw else None
        if walk is not None and len(walk) == len(ref) and all(a["team"] == b["team"] and a["pts"] == b["pts"] for a, b in zip(walk, ref)):
            info["walked"] += 1
            dur = _dur(ref)
            last = None
            for x, r, d in zip(walk, ref, dur):
                h5, a5 = x["five"][m["home"]], x["five"][m["away"]]
                info["poss"] += 1
                if len(h5) != 5 or len(a5) != 5:
                    info["poss_not_five"] += 1
                    last = None
                    continue
                if last is None or (last["h5"], last["a5"]) != (h5, a5):
                    last = dict(base, h5=h5, a5=a5, sec=0.0, h=dict.fromkeys(SIDE, 0), a=dict.fromkeys(SIDE, 0))
                    out.append(last)
                last["sec"] += d
                side = "h" if r["team"] == m["home"] else "a"
                last[side]["poss"] += 1
                last[side]["pts"] += r["pts"]
                if r.get("garbage"):
                    last[side]["gposs"] += 1
                    last[side]["gpts"] += r["pts"]
                for t, sd in ((m["home"], "h"), (m["away"], "a")):
                    for k, v in x["c"][t].items():
                        last[sd][k] += v
        else:
            info["fallback"] += 1
            for s in fall.get(gid, []):
                n = max(1, s["n"])
                g = s.get("garbage", 0) / n
                out.append(dict(base, h5=tuple(s["home"]), a5=tuple(s["away"]), sec=0.0,
                                h=dict(dict.fromkeys(SIDE, 0), poss=s["hp"], pts=s["hpts"], gposs=s["hp"] * g, gpts=s["hpts"] * g),
                                a=dict(dict.fromkeys(SIDE, 0), poss=s["ap"], pts=s["apts"], gposs=s["ap"] * g, gpts=s["apts"] * g)))
                info["poss"] += s["n"]
    return out, dict(info)


# ------------------------------------------------------------------------------------------ rows
_EIDS = {}
_LIST = []


def _ix(e):
    if e not in _EIDS:
        _EIDS[e] = len(_LIST)
        _LIST.append(e)
    return _EIDS[e]


@functools.lru_cache(maxsize=None)
def rows(league, lbl, source="walk"):
    """Offense rows of a league-season, garbage out: dict of arrays."""
    st, _ = stints(league, lbl, source)
    off, de, poss, pts, home, gid, stint, team, dteam, side = [], [], [], [], [], [], [], [], [], []
    for i, s in enumerate(st):
        for sd, o5, d5, hf, tm, dt in (("h", s["h5"], s["a5"], 1.0, s["home"], s["away"]),
                                       ("a", s["a5"], s["h5"], -1.0, s["away"], s["home"])):
            p = s[sd]["poss"] - s[sd]["gposs"]
            if p <= 0:
                continue
            off.append([_ix(e) for e in o5])
            de.append([_ix(e) for e in d5])
            poss.append(p)
            pts.append(s[sd]["pts"] - s[sd]["gpts"])
            home.append(0.0 if s["neutral"] else hf)
            gid.append(s["gid"])
            stint.append(f"{league}/{lbl}/{i}")
            team.append(tm)
            dteam.append(dt)
            side.append(hf)
    n = len(poss)
    poss = np.asarray(poss, float)
    return {"off": np.asarray(off, int).reshape(n, 5), "de": np.asarray(de, int).reshape(n, 5), "poss": poss,
            "pts": np.asarray(pts, float), "y": 100.0 * np.asarray(pts, float) / np.where(poss > 0, poss, 1),
            "home": np.asarray(home, float), "gid": np.asarray(gid, object), "sid": np.asarray(stint, object),
            "team": np.asarray(team, object), "dteam": np.asarray(dteam, object), "side": np.asarray(side, float), "league": np.full(n, league, object), "season": np.full(n, lbl, object)}


def _cat(parts):
    """[(rows dict, weight)] -> one rows dict with w = possessions × weight and a competition index."""
    parts = [(r, w) for r, w in parts if len(r["poss"])]
    if not parts:
        return None
    out = {k: np.concatenate([r[k] for r, _ in parts]) for k in parts[0][0] if k != "w"}
    out["w"] = np.concatenate([r.get("w", r["poss"]) * w for r, w in parts])
    return out


def have_court(league, lbl):
    p = os.path.join(SZ.OUT, league, lbl, "gates.json")
    if not os.path.exists(p) or not os.path.exists(os.path.join(SZ.OUT, league, lbl, "stints.json.gz")):
        return False
    return bool(json.load(open(p)).get("pass_court"))


def pool_of(league, lbl, joint):
    """[(league, label, weight)] the pool for a league-season."""
    y = L.year_of(lbl)
    lgs = FAMILY[league] if joint else (league,)
    out = []
    for lg in lgs:
        for k in range(POOL_YEARS):
            s = L.label(y - k)
            if have_court(lg, s):
                out.append((lg, s, AGE_DECAY ** k))
    return out


def lam_of(league):
    return LAM_BY.get(league, LAM)


def pool_rows(pool, source="walk"):
    return _cat([(rows(lg, s, source), w) for lg, s, w in pool])


# ------------------------------------------------------------------------------------------ ridge
class Fit:
    def __init__(self, players, o, d, hca, comp):
        self.players, self.o, self.d, self.hca, self.comp = players, o, d, hca, comp

    def arrays(self, fallback=None):
        n = len(_LIST)
        O, D = (np.zeros(n), np.zeros(n)) if fallback is None else (fallback[0].copy(), fallback[1].copy())
        O[self.players], D[self.players] = self.o, self.d
        return O, D

    def series(self):
        ids = [_LIST[i] for i in self.players]
        return pd.Series(self.o, index=ids), pd.Series(self.d, index=ids)


def solve(X, idx, lam, prior=None):
    """Ridge on the rows `idx` of X. prior: (O, D) global arrays per 100 (D positive = good)."""
    off, de, w, y, h = X["off"][idx], X["de"][idx], X["w"][idx], X["y"][idx], X["home"][idx]
    lg = X["league"][idx]
    m = len(idx)
    players = np.unique(np.r_[off.ravel(), de.ravel()])
    n = len(players)
    comps = sorted(set(lg))
    ci = np.searchsorted(np.array(comps, object), lg) if len(comps) > 1 else np.zeros(m, int)
    cols = np.c_[np.searchsorted(players, off), n + np.searchsorted(players, de), np.full(m, 2 * n), 2 * n + 1 + ci]
    vals = np.c_[np.ones((m, 10)), h, np.ones(m)]
    M = sp.csr_matrix((vals.ravel(), (np.repeat(np.arange(m), 12), cols.ravel())), shape=(m, 2 * n + 1 + len(comps)))
    b0 = np.zeros(M.shape[1])
    if prior is not None:
        b0[:n], b0[n:2 * n] = prior[0][players], -prior[1][players]
    r = y - M @ b0
    MtW = M.T.multiply(w).tocsr()
    pen = np.r_[np.full(2 * n, float(lam)), np.full(1 + len(comps), 1e-6)]
    b = spsolve((MtW @ M + sp.diags(pen)).tocsc(), MtW @ r) + b0
    return Fit(players, b[:n], -b[n:2 * n], float(b[2 * n]), dict(zip(comps, b[2 * n + 1:])))


def predict(fit, X, idx, fallback=None):
    O, D = fit.arrays(fallback)
    c = np.array([fit.comp.get(x, np.mean(list(fit.comp.values()))) for x in X["league"][idx]])
    return c + fit.hca * X["home"][idx] + O[X["off"][idx]].sum(1) - D[X["de"][idx]].sum(1)


# ------------------------------------------------------------------------------------------ box
@functools.lru_cache(maxsize=None)
def _frame(league, lbl):
    return A.frame(league, lbl)


def box_counts(league, lbl, gids=None):
    """Summed per-player counts, garbage out, optionally only some games; rim makes from the shots."""
    df = _frame(league, lbl)
    if df is None or df.empty:
        return None
    if gids is not None:
        df = df[df.gid.isin(gids)]
    c = A.counts(df, gt=False)
    c["eid"] = df.eid.values
    t = c.groupby("eid").sum(numeric_only=True)
    sh = [s for s in (A.load(league, lbl, "shots") or []) if not s.get("garbage") and (gids is None or s["gid"] in gids)]
    sc = pd.DataFrame.from_dict(A.shot_counts(sh, lbl), orient="index")
    t["rim_m"] = sc["rim_m"].reindex(t.index).fillna(0.0) if "rim_m" in sc else 0.0
    return t


def features(t):
    p = t.poss.replace(0, np.nan)
    d = t.dposs.replace(0, np.nan)
    f = pd.DataFrame({"pts": 100 * t.pts / p, "ast": 100 * t.ast / p, "tov": 100 * t.tov / p, "orb": 100 * t.oreb / p,
                      "fg3a": 100 * t.fg3a / p, "fta": 100 * t.fta / p, "fga": 100 * t.fga / p, "fd": 100 * t.fd / p,
                      "rima": 100 * t.rim_m / p, "dreb": 100 * t.dreb / d, "stl": 100 * t.stl / d, "blk": 100 * t.blk / d,
                      "pf": 100 * t.pf / d, "poss": t.poss})
    return f.fillna(0.0)


def pooled_features(parts):
    """parts: [(league, lbl, gids or None)] -> features over the summed counts."""
    fr = [box_counts(lg, s, g) for lg, s, g in parts]
    fr = [x for x in fr if x is not None and len(x)]
    return features(pd.concat(fr).groupby(level=0).sum()) if fr else None


def fit_coefs(f, fit, feats_o=BOX_O, feats_d=BOX_D):
    o, d = fit.series()
    for floor in (BOX_MIN, BOX_MIN / 2, BOX_MIN / 6):        # a young season: lower the floor until 40 men
        ff = f[f.index.isin(o.index) & (f.poss >= floor)]
        if len(ff) >= 40:
            break
    W = np.sqrt(ff.poss.values)[:, None]
    co = {"n": int(len(ff)), "floor": floor}
    for nm, feats, tgt in (("off", feats_o, o), ("def", feats_d, d)):
        Xb = np.c_[np.ones(len(ff)), ff[feats].values]
        reg = np.eye(Xb.shape[1])
        reg[0, 0] = 0
        y = tgt.reindex(ff.index).values
        b = np.linalg.solve((Xb * W).T @ (Xb * W) + reg, (Xb * W).T @ (y * W[:, 0]))
        co[nm] = dict(zip(["c"] + feats, [float(v) for v in b]))
        wt = ff.poss.values
        co[nm + "_r2"] = round(float(1 - np.average((y - Xb @ b) ** 2, weights=wt) / np.average((y - np.average(y, weights=wt)) ** 2, weights=wt)), 3)
    return co


def box_impact(f, co):
    o = co["off"]["c"] + sum(v * f[k] for k, v in co["off"].items() if k != "c")
    d = co["def"]["c"] + sum(v * f[k] for k, v in co["def"].items() if k != "c")
    return o, d


def _global(o, d, f):
    """Box impact Series -> global arrays; men without a box line get the low-minute mean."""
    sel = f.poss.between(100, 400)
    lo = (float(o[sel].mean()) if sel.any() else 0.0, float(d[sel].mean()) if sel.any() else 0.0)
    O, D = np.full(len(_LIST), lo[0]), np.full(len(_LIST), lo[1])
    for e in o.index:
        if e in _EIDS:
            O[_EIDS[e]], D[_EIDS[e]] = o[e], d[e]
    return O, D, lo


def fit_box(log=print):
    """Pooled EL + EC RAPM, no prior, every season with court data -> OUT/rapm/box_impact.json."""
    fams = {}
    for lg in L.pro_leagues():
        fams.setdefault(L.LEAGUES[lg].get("model_family") or lg, []).append(lg)
    big = max(fams.values(), key=len) if fams else []    # the largest professional family
    parts = [(lg, s) for lg in big for s in L.season_labels(lg) if have_court(lg, s)]
    X = pool_rows([(lg, s, 1.0) for lg, s in parts])
    fit = solve(X, np.arange(len(X["w"])), LAM_FLAT)
    f = pooled_features([(lg, s, None) for lg, s in parts])
    co = fit_coefs(f, fit)
    co.update(seasons=[f"{lg}/{s}" for lg, s in parts], lam=LAM_FLAT, rows=int(len(X["w"])), built=time.strftime("%Y-%m-%d %H:%M"))
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(co, open(BOXF, "w"), indent=1)
    log(f"box impact: {len(parts)} league-seasons, {co['n']} men with {BOX_MIN}+ possessions; "
        f"R² offense {co['off_r2']}, defense {co['def_r2']}")
    return co


def coefs():
    if not os.path.exists(BOXF):
        return fit_box()
    return json.load(open(BOXF))


# ------------------------------------------------------------------------------------------ on/off
def onoff_luck(league, lbl, df=None):
    """On/off per 100 (clean games, all possessions: aggregate's `onoff`), with opponents' 3P% and FT%,
    on and off the floor, set to the competition-season's. Series by eid."""
    df = A.frame(league, lbl) if df is None else df
    if df is None or df.empty:
        return pd.Series(dtype=float)
    team = pd.DataFrame(A.load(league, lbl, "team") or [])
    lg3 = team.fg3m.sum() / team.fg3a.sum()
    lgft = team.ftm.sum() / team.fta.sum()
    c = df[df.clean.astype(bool)]
    f = lambda k: c[k].astype(float)  # noqa: E731
    g = pd.DataFrame({"eid": c.eid, "on_pts": f("on_pts"), "on_allowed": f("on_pts_allowed"), "on_poss": f("poss"),
                      "on_dposs": f("dposs"), "o3a": f("opp_3a"), "o3m": f("opp_3m"), "ofta": f("opp_fta"),
                      "oftm": f("opp_ftm"), "tm_pts": f("tm_pts"), "tm_opp_pts": f("tm_opp_pts"), "tm_poss": f("tm_poss"),
                      "tm_opp_poss": f("tm_opp_poss"), "t3a": f("tm_opp_fg3a"), "t3m": f("tm_opp_fg3m"),
                      "tfta": f("tm_opp_fta"), "tftm": f("tm_opp_ftm")}).groupby("eid").sum()

    def luck(m3, a3, mft, aft):
        return 3 * (m3 - lg3 * a3) + (mft - lgft * aft)

    with np.errstate(invalid="ignore", divide="ignore"):
        on_net = 100 * g.on_pts / g.on_poss - 100 * (g.on_allowed - luck(g.o3m, g.o3a, g.oftm, g.ofta)) / g.on_dposs
        off_allowed = (g.tm_opp_pts - g.on_allowed) - luck(g.t3m - g.o3m, g.t3a - g.o3a, g.tftm - g.oftm, g.tfta - g.ofta)
        off_net = 100 * (g.tm_pts - g.on_pts) / (g.tm_poss - g.on_poss) - 100 * off_allowed / (g.tm_opp_poss - g.on_dposs)
    return (on_net - off_net).replace([np.inf, -np.inf], np.nan)


# ------------------------------------------------------------------------------------------ build
BI_DIR = os.path.join(OUT_DIR, "bi")


def write_bi(league, lbl, co=None):
    """OUT/rapm/bi/<league>-<lbl>.json: each man's box impact that season, {eid: [bi_o, bi_d]} to 2 decimals.
    It depends only on the box-impact coefficients and that season's box (with its shots), so a pass over every
    season right after `fit` makes the prior's input independent of the order the fits run in. Before Dec 3 the
    prior read the bi fields of last season's RAPM file, which EuroLeague's fits read before EuroCup's were
    rewritten: a full build depended on the files the previous build left behind."""
    t = box_counts(league, lbl)
    if t is None or not len(t):
        return None
    o, d = box_impact(features(t), co or coefs())
    out = {e: [round(float(o[e]), 2), round(float(d[e]), 2)] for e in o.index}
    os.makedirs(BI_DIR, exist_ok=True)
    with open(os.path.join(BI_DIR, f"{league}-{lbl}.json"), "w") as f:
        json.dump(out, f, sort_keys=True, separators=(",", ":"))
    return out


def write_all_bi(log=print):
    """Every season a RAPM file is built for (the seasons with stints), both competitions, before any fit."""
    co = coefs()
    n = 0
    for l in L.published():
        for s in L.season_labels(l["key"]):
            if os.path.exists(os.path.join(SZ.OUT, l["key"], s, "stints.json.gz")):
                n += write_bi(l["key"], s, co) is not None
    log(f"box impact written for {n} league-seasons")


def _prev_bi(league, lbl):
    """{eid: (bi_o, bi_d)} for last season, from rapm/bi; this competition's wins over the other's."""
    prev = L.label(L.year_of(lbl) - 1)
    out = {}
    for lg in FAMILY[league]:
        if lg != league:
            out.update(_read_bi(lg, prev))
    out.update(_read_bi(league, prev))
    return out


def _read_bi(lg, s):
    b = os.path.join(BI_DIR, f"{lg}-{s}.json")
    if os.path.exists(b):
        return {e: tuple(v) for e, v in json.load(open(b)).items()}
    p = os.path.join(OUT_DIR, f"{lg}-{s}.json")      # a bundle from before rapm/bi existed
    if not os.path.exists(p):
        return {}
    pl = json.load(open(p)).get("players") or {}
    return {e: (v["bi_o"], v["bi_d"]) for e, v in pl.items() if v.get("bi_o") is not None}


def prior_for(league, lbl, co):
    """({eid: (o, d)} prior for the men with a box line this season, low-minute default, (bi_o, bi_d, f))."""
    f = features(box_counts(league, lbl))
    o, d = box_impact(f, co)
    sel = f.poss.between(100, 400)
    lo = (float(o[sel].mean()), float(d[sel].mean())) if sel.any() else (0.0, 0.0)
    prev = _prev_bi(league, lbl)
    out = {}
    for e in f.index:
        w = float(f.poss[e]) / (float(f.poss[e]) + PRIOR_K)
        pre = prev.get(e, lo)
        out[e] = (w * float(o[e]) + (1 - w) * pre[0], w * float(d[e]) + (1 - w) * pre[1])
    return out, lo, (o, d, f)


def fit_pool(league, lbl, joint, co):
    """(Fit, on-court possessions per man (global array), pool). The prior for each man is his latest
    pool season's (this league-season's last, so it wins)."""
    pool = pool_of(league, lbl, joint)
    X = pool_rows(pool)
    if X is None:
        return None, None, pool
    lo = None
    pri = {}
    for lg, s, _ in sorted(pool, key=lambda p: (p[1], (p[0], p[1]) == (league, lbl))):
        pr, l0, _ = prior_for(lg, s, co)
        pri.update(pr)
        if (lg, s) == (league, lbl):
            lo = l0
    lo = lo or (0.0, 0.0)
    O, D = np.full(len(_LIST), lo[0]), np.full(len(_LIST), lo[1])
    for e, (a, b) in pri.items():
        if e in _EIDS:
            O[_EIDS[e]], D[_EIDS[e]] = a, b
    fit = solve(X, np.arange(len(X["w"])), lam_of(league), prior=(O, D))
    n = np.zeros(len(_LIST))
    np.add.at(n, X["off"].ravel(), np.repeat(X["poss"], 5))
    return fit, n, pool


def build(league, lbl, check=True, log=print):
    """Write OUT/rapm/<league>-<lbl>.json and return it."""
    t0 = time.time()
    co = coefs()
    pub = "joint" if JOINT.get(league) else "separate"
    modes = {"joint": True, "separate": False} if league in JOINT else {"separate": False}
    if have_court(league, lbl):
        fits = {name: fit_pool(league, lbl, j, co) for name, j in modes.items()}
        fit, n, pool = fits[pub]
        alt = next((k for k in fits if k != pub), None)
    else:
        # a season that fails the court gate drops RAPM (spec step 4); a joint fit would still hand its
        # men numbers from the seasons around it, so it gets none and keeps box impact alone
        fits, fit, n, pool, alt = {}, None, None, [], None
    _, _, (bo, bd, f) = prior_for(league, lbl, co)
    write_bi(league, lbl, co)                # next season's prior (the cloud writes its current season's here)
    ol = onoff_luck(league, lbl)
    O, D = fit.arrays() if fit is not None else (None, None)
    if alt and fits[alt][0] is not None:
        AO, AD = fits[alt][0].arrays()
        an = fits[alt][1]
    players = {}
    for e in f.index:
        v = {"bi_o": round(float(bo[e]), 2), "bi_d": round(float(bd[e]), 2), "bi": round(float(bo[e] + bd[e]), 2)}
        i = _EIDS.get(e)
        if fit is not None and i is not None and i < len(n) and n[i] > 0:
            v.update(rapm_o=round(float(O[i]), 2), rapm_d=round(float(D[i]), 2), rapm=round(float(O[i] + D[i]), 2),
                     rapm_n=int(n[i]))
            if alt and fits[alt][0] is not None and i < len(an) and an[i] > 0:
                v["rapm_alt"] = round(float(AO[i] + AD[i]), 2)
        x = ol.get(e)
        v["onoff_luck"] = None if x is None or not np.isfinite(x) else round(float(x), 2)
        players[e] = v
    _, info = stints(league, lbl)
    doc = {"league": league, "season": lbl, "published": pub, "alt": alt,
           "pool": [[lg, s, round(w, 3)] for lg, s, w in pool], "lam": lam_of(league), "show_min": SHOW_MIN,
           "hca": round(fit.hca, 2) if fit else None,
           "lg": {k: round(float(v), 2) for k, v in (fit.comp.items() if fit else [])},
           "box": {k: co[k] for k in ("off", "def", "off_r2", "def_r2", "n")}, "stints": info,
           "built": time.strftime("%Y-%m-%d %H:%M"), "players": players}
    if check and fit is not None:
        c = season_check(league, lbl, co)
        c.pop("_preds")
        doc["check"] = c
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, f"{league}-{lbl}.json"), "w") as fh:
        json.dump(doc, fh, separators=(",", ":"))
    shown = sum(1 for v in players.values() if v.get("rapm_n", 0) >= SHOW_MIN)
    log(f"rapm {league} {lbl}: {pub} pool of {len(pool)}, {sum('rapm' in v for v in players.values())} men with RAPM, "
        f"{shown} shown; stints {info} ({time.time() - t0:.0f}s)")
    return doc


def load(league, lbl):
    """{eid: {...}} of a built league-season, or None."""
    p = os.path.join(OUT_DIR, f"{league}-{lbl}.json")
    if not os.path.exists(p):
        return None
    return json.load(open(p)).get("players")


# ------------------------------------------------------------------------------------------ check
def _score(X, idx, pred):
    """(offense-row RMSE, stint-margin RMSE), possession-weighted, per 100."""
    w, y = X["poss"][idx], X["y"][idx]
    row = float(np.sqrt(np.average((pred - y) ** 2, weights=w)))
    return row, float(np.sqrt(_margin_err(X, idx, pred).pipe(lambda g: (g.e2 * g.p).sum() / g.p.sum())))


def _margin_err(X, idx, pred):
    """Per held-out stint: possessions (both sides), squared error of the margin per 100, game."""
    sg = X["side"][idx]
    df = pd.DataFrame({"s": X["sid"][idx], "g": X["gid"][idx], "p": X["poss"][idx], "a": sg * X["pts"][idx],
                       "e": sg * pred * X["poss"][idx] / 100})
    g = df.groupby("s").agg(g=("g", "first"), p=("p", "sum"), a=("a", "sum"), e=("e", "sum"))
    g["e2"] = (200 * (g.a - g.e) / g.p) ** 2
    return g


def _onoff(X, tr):
    """Raw on/off from the training rows: per man and team, offense (on − off) and defense (off − on)
    per 100, possession-weighted over his teams. (oo, od, n_off, n_def) global arrays."""
    on = defaultdict(lambda: np.zeros(4))
    tm = defaultdict(lambda: np.zeros(4))
    for i in tr:
        p, q, t, dt = X["poss"][i], X["pts"][i], X["team"][i], X["dteam"][i]
        tm[t][:2] += (q, p)
        tm[dt][2:] += (q, p)
        for e in X["off"][i]:
            on[(e, t)][:2] += (q, p)
        for e in X["de"][i]:
            on[(e, dt)][2:] += (q, p)
    oo, od, no, nd = (np.zeros(len(_LIST)) for _ in range(4))
    for (e, t), v in on.items():
        T = tm[t]
        if v[1] > 0 and T[1] - v[1] > 0:
            oo[e] += (100 * v[0] / v[1] - 100 * (T[0] - v[0]) / (T[1] - v[1])) * v[1]
            no[e] += v[1]
        if v[3] > 0 and T[3] - v[3] > 0:
            od[e] += (100 * (T[2] - v[2]) / (T[3] - v[3]) - 100 * v[2] / v[3]) * v[3]
            nd[e] += v[3]
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.nan_to_num(oo / no), np.nan_to_num(od / nd), no, nd


def _onoff_pred(raw, X, te, k, a):
    """The five's on/off, each shrunk by n / (n + k), summed and scaled by a."""
    oo, od, no, nd = raw
    oo, od = oo * no / (no + k), od * nd / (nd + k)
    return a * (oo[X["off"][te]].sum(1) - od[X["de"][te]].sum(1))


def _base(fit, X, idx):
    return fit.hca * X["home"][idx] + np.array([fit.comp.get(x, 0.0) for x in X["league"][idx]])


def season_check(league, lbl, co=None, lams=None, joint=None, source="walk", log=None):
    """Held-out comparison on one league-season's games (5 folds by game). Older pool seasons always
    train. source="stints" trains on stints.json.gz's 5-on-5 rows instead (held-out rows stay walked)."""
    joint = JOINT.get(league, False) if joint is None else joint
    pool = pool_of(league, lbl, joint)
    T = rows(league, lbl)
    if source == "walk":
        X = pool_rows(pool)
        test = (X["league"] == league) & (X["season"] == lbl)
        train = np.ones(len(X["w"]), bool)
    else:
        P = pool_rows(pool, source)
        X = _cat([(P, 1.0), (T, 1.0)])
        test = np.r_[np.zeros(len(P["w"]), bool), np.ones(len(T["poss"]), bool)]
        train = ~test
    g = np.array(sorted(set(T["gid"])), object)
    fold_of = dict(zip(g, np.random.default_rng(7).permutation(len(g)) % FOLDS))
    fold = np.array([fold_of.get(x, -1) for x in X["gid"]])
    lams = tuple(lams or (lam_of(league),))
    preds = defaultdict(lambda: np.zeros(len(X["w"])))
    oo_grid = [(k, a) for k in (100, 250, 500, 1000) for a in (0.1, 0.2, 0.35, 0.5)]
    cur = (league, lbl)
    for f in range(FOLDS):
        te = np.where(test & (fold == f))[0]
        tr = np.where(train & (fold != f))[0]
        if not len(te):
            continue
        for c in set(X["league"][te]):                   # each competition's own scoring level
            m = X["league"][tr] == c
            preds["constant"][te[X["league"][te] == c]] = np.average(X["y"][tr][m], weights=X["w"][tr][m])
        flat = {lam: solve(X, tr, lam) for lam in sorted(set(lams) | {LAM_FLAT})}
        for lam, ft in flat.items():
            preds[f"rapm_flat_{lam:g}"][te] = predict(ft, X, te)
        tr_g = set(X["gid"][tr])
        fe = pooled_features([(lg, s, tr_g if (lg, s) == cur else None) for lg, s, _ in pool])
        f0 = flat[LAM_FLAT]
        bo, bd = box_impact(fe, fit_coefs(fe, f0))
        O, D, _ = _global(bo, bd, fe)
        preds["box_impact"][te] = _base(f0, X, te) + O[X["off"][te]].sum(1) - D[X["de"][te]].sum(1)
        for lam in lams:
            preds[f"rapm_prior_{lam:g}"][te] = predict(solve(X, tr, lam, prior=(O, D)), X, te, fallback=(O, D))
        raw = _onoff(X, tr)
        for k, a in oo_grid:
            preds[f"onoff_{k}_{a}"][te] = _base(f0, X, te) + _onoff_pred(raw, X, te, k, a)
    te_all = np.where(test & (fold >= 0))[0]
    sc = {k: _score(X, te_all, v[te_all]) for k, v in preds.items()}
    best_oo = min((k for k in sc if k.startswith("onoff_")), key=lambda k: sc[k][1])
    main = min((k for k in sc if k.startswith("rapm_prior_")), key=lambda k: sc[k][1])
    res = {"league": league, "season": lbl, "joint": joint, "source": source,
           "pool": [f"{lg}/{s}" for lg, s, _ in pool], "held_out_games": int(len(set(X["gid"][te_all]))),
           "held_out_poss": int(X["poss"][te_all].sum()),
           "scores": {k: [round(a, 3), round(b, 3)] for k, (a, b) in sorted(sc.items(), key=lambda kv: kv[1][1])
                      if not k.startswith("onoff_") or k == best_oo},
           "raw_onoff_best": best_oo, "best_prior": main,
           "vs": {b: _boot(X, te_all, preds[main][te_all], preds[b][te_all])
                  for b in ("box_impact", best_oo, "constant", f"rapm_flat_{LAM_FLAT:g}")}}
    if log:
        log(json.dumps(res))
    res["_preds"] = (X, te_all, preds[main][te_all])
    return res


def _boot(X, idx, pa, pb, n=500, seed=3):
    """Stint-margin MSE of b minus that of a (positive: a better), with a game-bootstrap SE."""
    ga, gb = _margin_err(X, idx, pa), _margin_err(X, idx, pb)
    G = pd.DataFrame({"p": ga.p, "ea": ga.e2 * ga.p, "eb": gb.e2 * gb.p, "g": ga.g}).groupby("g").sum()
    d0 = (G.eb.sum() - G.ea.sum()) / G.p.sum()
    rng = np.random.default_rng(seed)
    v = G.values
    ds = []
    for _ in range(n):
        s = v[rng.integers(0, len(v), len(v))].sum(0)
        ds.append((s[2] - s[1]) / s[0])
    return {"mse_gap": round(float(d0), 1), "se": round(float(np.std(ds)), 1)}


def split_half(league, lbl, joint=None, lam=None, bins=(0, 250, 500, 750, 1000, 1500, 2500, 10 ** 9)):
    """Reliability by possessions: flat RAPM fitted on alternate games of the season (older pool seasons
    in both halves); per bin of the man's possessions in the season, the correlation between halves,
    stepped up to the whole season (Spearman-Brown)."""
    joint = JOINT.get(league, False) if joint is None else joint
    X = pool_rows(pool_of(league, lbl, joint))
    sel = (X["league"] == league) & (X["season"] == lbl)
    half = {g: i % 2 for i, g in enumerate(sorted(set(X["gid"][sel])))}
    hv = np.array([half[g] if s else -1 for g, s in zip(X["gid"], sel)])
    val, cnt = [], []
    for hh in (0, 1):
        fit = solve(X, np.where(hv != 1 - hh)[0], lam or LAM_FLAT)
        O, D = fit.arrays()
        c = np.zeros(len(_LIST))
        np.add.at(c, X["off"][hv == hh].ravel(), np.repeat(X["poss"][hv == hh], 5))
        val.append(O + D)
        cnt.append(c)
    tot = cnt[0] + cnt[1]
    out = []
    for lo, hi in zip(bins[:-1], bins[1:]):
        m = (tot >= lo) & (tot < hi) & (cnt[0] > 0) & (cnt[1] > 0)
        r = float(np.corrcoef(val[0][m], val[1][m])[0, 1]) if m.sum() >= 10 else None
        out.append({"from": lo, "to": hi if hi < 10 ** 9 else None, "men": int(m.sum()),
                    "r_half": None if r is None else round(r, 3),
                    "rel": None if r is None or r <= -1 else round(2 * r / (1 + r), 3)})
    return out


def stability(league):
    """Year-to-year r of published RAPM (and box impact) for men shown in consecutive seasons."""
    seasons = [s for s in L.season_labels(league) if have_court(league, s)]
    out = []
    for a, b in zip(seasons, seasons[1:]):
        pa, pb = load(league, a), load(league, b)
        if L.year_of(b) - L.year_of(a) != 1 or not pa or not pb:
            continue
        both = [e for e in pa if e in pb and pa[e].get("rapm_n", 0) >= SHOW_MIN and pb[e].get("rapm_n", 0) >= SHOW_MIN]
        if len(both) < 20:
            out.append({"from": a, "to": b, "men": len(both), "rapm_r": None})
            continue
        r = np.corrcoef([pa[e]["rapm"] for e in both], [pb[e]["rapm"] for e in both])[0, 1]
        rb = np.corrcoef([pa[e]["bi"] for e in both], [pb[e]["bi"] for e in both])[0, 1]
        out.append({"from": a, "to": b, "men": len(both), "rapm_r": round(float(r), 3), "bi_r": round(float(rb), 3)})
    return out


def full_check(log=print):
    """The REPORT: lambda scan, joint vs separate, walked vs 5-on-5 stints, the show curve, stability."""
    co = coefs()
    rep = {"built": time.strftime("%Y-%m-%d %H:%M"), "box": co, "runs": [], "split_half": {}, "stability": {}}
    for league in [l["key"] for l in L.published()]:
        seasons = [s for s in L.season_labels(league) if have_court(league, s)]
        if not seasons:
            rep["runs"].append({"league": league, "note": "no season with court data"})
            log(league, "no season with court data")
            continue
        lbl = seasons[-1]
        for j in ((True, False) if league in JOINT else (False,)):
            r = season_check(league, lbl, co, lams=LAMS, joint=j, log=log)
            r.pop("_preds")
            rep["runs"].append(r)
        if league in JOINT:
            r = season_check(league, lbl, co, joint=JOINT[league], source="stints", log=log)
            r.pop("_preds")
            rep["runs"].append(r)
        rep["split_half"][f"{league}/{lbl}"] = split_half(league, lbl)
        rep["stability"][league] = stability(league)
        log(league, "split-half", json.dumps(rep["split_half"][f"{league}/{lbl}"]))
        log(league, "stability", json.dumps(rep["stability"][league]))
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump(rep, open(os.path.join(OUT_DIR, "report.json"), "w"), indent=1)
    return rep


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "check":
        full_check()
    elif a[0] == "fit":
        fit_box()
    elif a[0] == "bi":                      # after fit, before any season's RAPM (full_build.sh)
        write_all_bi()
    else:                                   # rapm.py <league> [labels...]: every built season, oldest first
        lg = a[0]                           # (box-only seasons get box impact; the prior reads last season's)
        for s in a[1:] or [s for s in L.season_labels(lg) if os.path.exists(os.path.join(SZ.OUT, lg, s, "rows.json.gz"))]:
            build(lg, s)
