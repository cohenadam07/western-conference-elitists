"""
rapm.py — regularized adjusted plus-minus, offense and defense, per 100 possessions.

Every stint gives two rows, one for each side's offense:

    y = 100 x (luck-adjusted points / possessions)
      = intercept + home x H + sum(O of the five on offense) - sum(D of the five on defense) + noise

weighted by the row's possessions. H is +1 when the home side has the ball, -1 when the away side
does, 0 at a neutral site, so the home-court edge on a net rating is 2 x home. D is positive when
the five allow fewer points. RAPM = O + D.

Ridge: the player coefficients are pulled toward zero (league average) with weight lam_o on
offense and lam_d on defense, in possessions; the intercept and home are not pulled. Solved
exactly (Cholesky of the normal equations), so every coefficient satisfies its own equation to
machine precision, which is what the breakdown (Module 3) rests on.

Luck adjustment ("c", the default; decided Nov 22 2026): every three and free throw is valued at
the shooter's season percentage, shrunk toward league average by the site's settle points
(tools/savant-settle/settle.json, k_mean: 94 three-point attempts, 38 free-throw attempts):

    adjusted points = points - 3 x (3PM - sum over shooters of 3PA x his 3P%)
                             - (FTM - sum over shooters of FTA x his FT%)

so the defense is never charged for whether a shot it allowed happened to go in, and the shooter
keeps the skill his season shows. "a" values every attempt at league average, "raw" adjusts
nothing; both are kept for the Module 4 comparison.

Inputs: the repaired stints (rapm_stints.py), finished seasons from rapm_extract.py, the season
in progress from the coaching pass. Regular season, garbage time kept (both decided Nov 22).

The game gate, the same every season: a game is used if ESPN's running score ends within 2
points (both sides together) of the NBA's final and no stretch of more than 120 seconds of game
clock has no play logged. Rows whose fives are not five and five are left out.

    python3 rapm.py season 2025-26 [2015-16 ...]     fit, cross-validate, check -> $RAPM_OUT/fit/<season>.json
"""
import gzip
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import scipy.linalg as la
import scipy.sparse as sp

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "coaching"))

OUT = os.environ.get("RAPM_OUT") or os.path.expanduser("~/Basketball-Savant/out/rapm")
SAVANT = os.environ.get("BCS_SAVANT") or os.path.expanduser("~/Basketball-Savant")
SETTLE = os.path.join(ROOT, "tools", "savant-settle", "settle.json")

FINAL_TOL = 2          # points, both sides together
GAP_MAX = 120.0        # seconds of game clock with no play logged
FOLDS = 10
GRID = [250, 500, 1000, 1500, 2000, 3000, 4000, 6000, 8000, 12000, 16000, 24000]
FIRST = "2003-04"        # 2002-03 keeps 68% of its games through the gate; dropped (Adam, Nov 22 2026)
FIRST_3YR = "2005-06"


def settle_k():
    s = json.load(open(SETTLE))["stats"]
    return float(s["tp3"]["k_mean"]), float(s["ft"]["k_mean"])


# ------------------------------------------------------------------------------------ inputs
def nba_finals(season):
    """(date, franchise) -> the NBA's own points, from LeagueGameLog in the engine's cache."""
    import teams as TM
    p = dict(season=season, season_type_all_star="Regular Season", player_or_team_abbreviation="T")
    k = hashlib.md5(("LeagueGameLog" + json.dumps(p, sort_keys=True) + "#f0").encode()).hexdigest()
    f = os.path.join(SAVANT, "cache", k + ".json")
    if not os.path.exists(f):
        return None
    df = pd.read_json(f)
    return {(str(r.GAME_DATE)[:10], TM.FRANCHISES.get(int(r.TEAM_ID)) or TM.franchise(r.TEAM_ABBREVIATION)): int(r.PTS) for r in df.itertuples()}


def load_games(season):
    with gzip.open(os.path.join(OUT, "stints", f"{season}.json.gz"), "rt") as fh:
        return json.load(fh)["games"]


def gate(season, games):
    """(kept games, report)."""
    import teams as TM
    fin = nba_finals(season)
    kept, why = [], {"final": 0, "gap": 0, "no_nba_final": 0}
    for g in games:
        c = g["check"]
        off = 0
        for i, t in enumerate((g["home"], g["away"])):
            fr = TM.franchise(t) or t
            nb = None
            if fin is not None:
                for dd in (0, 1, -1):
                    day = (pd.Timestamp(g["date"]) + pd.Timedelta(days=dd)).strftime("%Y-%m-%d")
                    if (day, fr) in fin:
                        nb = fin[(day, fr)]
                        break
            if nb is None:
                why["no_nba_final"] += 1
                nb = c["box"][i]          # the season in progress: ESPN's own box line
            off += abs(c["final"][i] - nb)
        bad_f, bad_g = off > FINAL_TOL, (c.get("gap_max") or 0) > GAP_MAX
        why["final"] += bad_f
        why["gap"] += bad_g and not bad_f
        if not (bad_f or bad_g):
            kept.append(g)
    return kept, {"games": len(games), "kept": len(kept), **why}


def poss_targets(season, games):
    """{(gid, side): factor} that scales a game's stint possessions to the NBA's count for that
    team-game. The NBA's per-game POSS is not in the cache; the target is the box-score estimate
    from its own game log (FGA - OREB + TOV + 0.44 FTA), calibrated so each team-season sums to
    the NBA's own POSS. A test for the possession shortfall (Module 3); not the default."""
    import teams as TM
    from nba_api.stats.static import teams as ST
    ab = {t["id"]: t["abbreviation"] for t in ST.get_teams()}
    p = dict(season=season, season_type_all_star="Regular Season", player_or_team_abbreviation="T")
    k = hashlib.md5(("LeagueGameLog" + json.dumps(p, sort_keys=True) + "#f0").encode()).hexdigest()
    gl = pd.read_json(os.path.join(SAVANT, "cache", k + ".json"))
    gl["fr"] = [TM.FRANCHISES.get(int(t)) or TM.franchise(a) for t, a in zip(gl.TEAM_ID, gl.TEAM_ABBREVIATION)]
    gl["est"] = gl.FGA - gl.OREB + gl.TOV + 0.44 * gl.FTA
    p = dict(season=season, season_type_all_star="Regular Season", measure_type_detailed_defense="Advanced", per_mode_detailed="Totals")
    k = hashlib.md5(("LeagueDashTeamStats" + json.dumps(p, sort_keys=True) + "#f0").encode()).hexdigest()
    adv = pd.DataFrame(json.load(open(os.path.join(SAVANT, "cache", k + ".json"))))
    poss = {TM.FRANCHISES.get(int(t)) or TM.franchise(ab.get(int(t))): float(v) for t, v in zip(adv.TEAM_ID, adv.POSS)}
    cal = {fr: poss.get(fr, np.nan) / x for fr, x in gl.groupby("fr").est.sum().items()}
    tgt = {(str(d)[:10], fr): e * cal[fr] for d, fr, e in zip(gl.GAME_DATE, gl.fr, gl.est)}
    out = {}
    for g in games:
        for side, t in enumerate((g["home"], g["away"])):
            fr = TM.franchise(t) or t
            have = sum(r[5 + side] for r in g["rows"])
            hit = None
            for dd in (0, 1, -1):
                day = (pd.Timestamp(g["date"]) + pd.Timedelta(days=dd)).strftime("%Y-%m-%d")
                if (day, fr) in tgt:
                    hit = tgt[(day, fr)]
                    break
            out[(g["gid"], side)] = hit / have if hit and have else 1.0
    return out


def shooters(games, k3, kft):
    """{player: (3P%, FT%)} shrunk toward league, and the league rates, from the season's attempts."""
    acc = {}
    for g in games:
        for r in g["rows"]:
            for sh in r[10] + r[11]:
                a = acc.setdefault(sh[0], [0, 0, 0, 0])
                for i in range(4):
                    a[i] += sh[i + 1]
    t = np.array(list(acc.values()), float).sum(axis=0)
    lg3, lgft = t[1] / t[0], t[3] / t[2]
    pct = {e: ((a[1] + k3 * lg3) / (a[0] + k3), (a[3] + kft * lgft) / (a[2] + kft)) for e, a in acc.items()}
    return pct, lg3, lgft


def secs_left(period, start):
    return (4 - period) * 720.0 + start if period <= 4 else start


def is_garbage(lead, leader_has_ball, secs):
    """College Basketball Savant's rule (pipeline/college/rebuild.py): Bill James's safe lead."""
    if lead <= 0:
        return False
    v = lead - 3 + (0.5 if leader_has_ball else -0.5)
    return v > 0 and v * v > secs


def frame(games, pct, lg3, lgft, weight=1.0, season=None, scale=None):
    """One row per side's offense: off five, def five, H, weight, poss, pts raw / c / a, game, garbage,
    offense team, defense team, season, stint id, side (0 home offense, 1 away)."""
    R = []
    dropped = [0, 0]                           # possessions in rows that aren't five on five, all possessions
    for g in games:
        neutral = g.get("neutral")
        for j, r in enumerate(g["rows"]):
            period, start, h5, a5 = r[0], r[1], r[3], r[4]
            ok = len(h5) == 5 and len(a5) == 5
            margin = r[9]
            sl = secs_left(period, start)
            for side in (0, 1):
                poss, pts, sh = (r[5], r[7], r[10]) if side == 0 else (r[6], r[8], r[11])
                if poss <= 0:
                    continue
                if scale is not None:
                    poss = poss * scale.get((g["gid"], side), 1.0)
                dropped[1] += poss
                if not ok:
                    dropped[0] += poss
                    continue
                m3 = sum(x[2] for x in sh); a3 = sum(x[1] for x in sh)
                mft = sum(x[4] for x in sh); aft = sum(x[3] for x in sh)
                e3 = sum(x[1] * pct[x[0]][0] for x in sh); eft = sum(x[3] * pct[x[0]][1] for x in sh)
                adj_c = pts - 3 * (m3 - e3) - (mft - eft)
                adj_a = pts - 3 * (m3 - a3 * lg3) - (mft - aft * lgft)
                lead = margin if side == 0 else -margin          # the offense's lead at the stint's start
                garb = is_garbage(abs(lead), lead > 0, sl)
                H = 0.0 if neutral else (1.0 if side == 0 else -1.0)
                R.append(((h5, a5) if side == 0 else (a5, h5)) + (H, poss * weight, poss, pts, adj_c, adj_a, g["gid"], garb,
                                                                  (g["home"], g["away"])[side], (g["home"], g["away"])[1 - side], season, (g["gid"], j), side))
    return R, dropped


# ------------------------------------------------------------------------------------ the fit
class Design:
    """Rows -> sparse X (O columns, D columns, home, intercept), weights and outcomes."""

    def __init__(self, R, outcome="c"):
        self.ids = sorted({p for r in R for p in r[0] + r[1]}, key=str)
        ix = {p: i for i, p in enumerate(self.ids)}
        n = self.n = len(self.ids)
        I, J, V = [], [], []
        for k, r in enumerate(R):
            for p in r[0]:
                I.append(k); J.append(ix[p]); V.append(1.0)
            for p in r[1]:
                I.append(k); J.append(n + ix[p]); V.append(-1.0)
            if r[2]:
                I.append(k); J.append(2 * n); V.append(r[2])
            I.append(k); J.append(2 * n + 1); V.append(1.0)
        self.X = sp.csr_matrix((V, (I, J)), shape=(len(R), 2 * n + 2))
        self.w = np.array([r[3] for r in R], float)
        self.poss = np.array([r[4] for r in R], float)
        col = {"raw": 5, "c": 6, "a": 7}[outcome]
        self.y = 100.0 * np.array([r[col] for r in R], float) / self.poss
        self.gid = np.array([r[8] for r in R])
        self.R = R

    def normal(self, mask=None):
        X, w, y = (self.X, self.w, self.y) if mask is None else (self.X[mask], self.w[mask], self.y[mask])
        XtW = X.T.multiply(w).tocsr()
        return (XtW @ X).toarray(), XtW @ y, float(np.sum(w * y * y))


def penalty(n, lam_o, lam_d):
    P = np.zeros(2 * n + 2)
    P[:n], P[n:2 * n] = lam_o, lam_d
    return P


def solve(A, b, P):
    M = A + np.diag(P)
    c = la.cho_factor(M, lower=True, check_finite=False)
    beta = la.cho_solve(c, b, check_finite=False)
    beta += la.cho_solve(c, b - M @ beta, check_finite=False)      # one step of refinement
    return beta


def fold_of(gid):
    return int(hashlib.md5(str(gid).encode()).hexdigest(), 16) % FOLDS


GRID3_O = [500, 750, 1000, 1500, 2000, 3000]
GRID3_D = [1000, 1500, 2000, 3000, 4000, 6000]


def cross_validate(D, grid=GRID, log=print, grid_d=None):
    """Held-out possession-weighted squared error for every (lam_o, lam_d), folds by game."""
    folds = np.array([fold_of(g) for g in D.gid])
    A, b, yy = D.normal()
    parts = [D.normal(folds == f) for f in range(FOLDS)]
    wsum = float(D.w.sum())
    sse = {}
    for lo in grid:
        for ld in (grid_d or grid):
            P = penalty(D.n, lo, ld)
            tot = 0.0
            for Af, bf, yyf in parts:
                beta = solve(A - Af, b - bf, P)
                tot += yyf - 2 * beta @ bf + beta @ Af @ beta
            sse[(lo, ld)] = tot / wsum                    # per possession; sqrt is the held-out RMSE per 100 at one possession
    return sse


def fit(D, lam_o, lam_d):
    A, b, _ = D.normal()
    beta = solve(A, b, penalty(D.n, lam_o, lam_d))
    n = D.n
    return {"o": beta[:n], "d": beta[n:2 * n], "home": float(beta[2 * n]), "mu": float(beta[2 * n + 1]), "beta": beta, "A": A, "b": b}


# ------------------------------------------------------------------------------------ one season
def season_fit(season, log=print, outcome="c", lam=None, scale_poss=False):
    t0 = time.time()
    k3, kft = settle_k()
    games = load_games(season)
    kept, rep = gate(season, games)
    pct, lg3, lgft = shooters(kept, k3, kft)
    R, dropped = frame(kept, pct, lg3, lgft, season=season, scale=poss_targets(season, kept) if scale_poss else None)
    D = Design(R, outcome)
    if lam is None:
        sse = cross_validate(D)
        lo, ld = min(sse, key=sse.get)
        diag = {l: sse[(l, l)] for l in GRID}
        l1 = min(diag, key=diag.get)
    else:
        sse, (lo, ld), l1, diag = None, lam, None, None
    F = fit(D, lo, ld)
    out = {"season": season, "outcome": outcome, "gate": rep, "rows": len(R), "players": D.n,
           "dropped_not5_poss_pct": round(100 * dropped[0] / max(1, dropped[1]), 3),
           "lg3": lg3, "lgft": lgft, "k3": k3, "kft": kft, "lam_o": lo, "lam_d": ld, "lam_single": l1,
           "home": F["home"], "mu": F["mu"], "secs": round(time.time() - t0, 1)}
    if sse is not None:
        out["cv"] = {f"{a},{b}": v for (a, b), v in sse.items()}
    log(f"{season}: {rep['kept']}/{rep['games']} games, {len(R)} rows, {D.n} players, lam o/d {lo}/{ld} (single {l1}), "
        f"home {2 * F['home']:.2f} net, {time.time() - t0:.0f}s")
    return D, F, out


def players_table(D, F):
    X = D.X.tocsc()
    o_poss = np.asarray(X[:, :D.n].multiply(D.poss[:, None]).sum(axis=0)).ravel()
    d_poss = np.asarray((-X[:, D.n:2 * D.n]).multiply(D.poss[:, None]).sum(axis=0)).ravel()
    return pd.DataFrame({"o": F["o"], "d": F["d"], "rapm": F["o"] + F["d"], "poss_o": o_poss, "poss_d": d_poss}, index=D.ids)


# ------------------------------------------------------------------------------------ intervals
Z90 = 1.6448536269514722


def posterior(D, F, lam_o, lam_d):
    """Standard errors from the ridge model's own variance: ridge is the posterior mean when every
    player starts at zero with variance sigma^2 / lam, so Cov(beta) = sigma^2 (X'WX + P)^-1, with
    sigma^2 the weighted residual variance per possession over the fit's effective degrees of freedom."""
    n = D.n
    M = F["A"] + np.diag(penalty(n, lam_o, lam_d))
    Minv = la.cho_solve(la.cho_factor(M, lower=True), np.eye(M.shape[0]))
    res = D.y - D.X @ F["beta"]
    dof = float(np.sum(Minv * F["A"]))                 # trace(Minv A)
    # noise per possession comes from real possessions (Var y = sigma^2 / poss), not the fit's weights:
    # in the 3-year pool the weights are decayed, and sum(w r^2) would understate sigma^2 by the
    # average decay (found Nov 22 2026: 3-year intervals came out narrower with decay than without)
    sigma2 = float(np.sum(D.poss * res * res) / (len(D.y) - dof))
    C = sigma2 * Minv
    v_o, v_d = np.diag(C)[:n], np.diag(C)[n:2 * n]
    c_od = np.array([C[i, n + i] for i in range(n)])
    return {"se_o": np.sqrt(v_o), "se_d": np.sqrt(v_d), "se_t": np.sqrt(v_o + v_d + 2 * c_od), "sigma2": sigma2, "dof": dof}


# ------------------------------------------------------------------------------------ the breakdown
def breakdown(D, F, lam_o, lam_d):
    """Every coefficient, written out from its own normal equation (no approximation):

    offense  O_j (W + lam_o) = sum w (y - mu - home H) - sum w (sum of his four teammates' O)
                               + sum w (sum of the five defenders' D)          over his offensive rows
    defense  D_j (W + lam_d) = - sum w (y - mu - home H) - sum w (sum of his four teammates' D)
                               + sum w (sum of the five offensive players' O)  over his defensive rows

    Divided by W (his possessions, as weighted in the fit) each sum is a number per 100: his
    five's margin against league average with the home edge taken out, his teammates' share,
    his opponents' share; their sum shrunk by W / (W + lam) is the coefficient, so the pull toward
    average is that sum times lam / (W + lam). RAPM's parts are the O parts plus the D parts."""
    n, X, w = D.n, D.X.tocsc(), D.w
    Xo = X[:, :n]
    Xd = -X[:, n:2 * n]
    o, d, mu, h = F["o"], F["d"], F["mu"], F["home"]
    H = X[:, 2 * n].toarray().ravel()
    rb = D.y - mu - h * H
    s_off = Xo @ o                     # the five on offense, summed, per row
    s_def = Xd @ d
    out = {}
    for side, Xs, coef, lam, sign, mine, theirs in (("o", Xo, o, lam_o, 1.0, s_off, s_def), ("d", Xd, d, lam_d, -1.0, s_def, s_off)):
        W = np.asarray(Xs.T @ w).ravel()
        M = sign * (Xs.T @ (w * rb))
        Hm = sign * (Xs.T @ (w * h * H))            # the home edge, already out of M: shown so it can be read
        T = Xs.T @ (w * mine) - W * coef
        Op = Xs.T @ (w * theirs)
        num = M - T + Op
        fitted = num / (W + lam)
        err = float(np.max(np.abs(fitted - coef))) if n else 0.0
        with np.errstate(invalid="ignore", divide="ignore"):
            per = lambda v: np.where(W > 0, v / W, np.nan)   # noqa: E731  (y is already per 100)
            out[side] = {"W": W, "margin": per(M), "home": per(Hm), "teammates": per(T), "opponents": per(Op),
                         "pull": per(num) - coef, "coef": coef, "err": err}
    return out


# ------------------------------------------------------------------------------------ 3-year pool
def window_design(season, decay, outcome="c", log=print):
    """This season and the two before, each gated and luck-adjusted with its own percentages, the
    older ones weighted decay^age."""
    k3, kft = settle_k()
    y = int(season[:4])
    R, rep = [], {}
    for age in (2, 1, 0):
        s = f"{y - age}-{str(y - age + 1)[2:]}"
        kept, g = gate(s, load_games(s))
        pct, lg3, lgft = shooters(kept, k3, kft)
        r, _ = frame(kept, pct, lg3, lgft, weight=decay ** age, season=s)
        R += r
        rep[s] = g["kept"]
    return Design(R, outcome), rep


TOL = 1e-9


def _parts(b, i, coef):
    """The stored breakdown, 6 decimals, with the pull as the balancing line so that the stored
    numbers themselves add up: margin - teammates + opponents - pull = the stored coefficient."""
    if not b["W"][i] > 0:
        return None
    m, t, op, c = (round(float(b[k][i]), 6) for k in ("margin", "teammates", "opponents", "coef"))
    pull = round(m - t + op - c, 6)
    assert abs(pull - float(b["pull"][i])) < 2e-6, (pull, b["pull"][i])
    return {"margin": m, "home": round(float(b["home"][i]), 6), "teammates": t, "opponents": op, "pull": pull}


def by_team(D, F, pid):
    """One player's breakdown sums split by the team he was playing for, row by row: a mid-season
    trade adds up exactly to the season's numbers (the pull is applied once, to the total)."""
    ix = {p: i for i, p in enumerate(D.ids)}
    j = ix[pid]
    o, d, mu, h = F["o"], F["d"], F["mu"], F["home"]
    out = {}
    for k, r in enumerate(D.R):
        if pid not in r[0] and pid not in r[1]:
            continue
        H, w, y = r[2], D.w[k], D.y[k]
        rb = y - mu - h * H
        so = sum(o[ix[p]] for p in r[0])
        if pid in r[0]:
            sd = sum(d[ix[p]] for p in r[1])
            t = out.setdefault(r[10], {"o": [0.0, 0.0, 0.0, 0.0], "d": [0.0, 0.0, 0.0, 0.0]})["o"]
            t[0] += w; t[1] += w * rb; t[2] += w * (so - o[j]); t[3] += w * sd
        else:
            sd = sum(d[ix[p]] for p in r[1])
            t = out.setdefault(r[11], {"o": [0.0, 0.0, 0.0, 0.0], "d": [0.0, 0.0, 0.0, 0.0]})["d"]
            t[0] += w; t[1] += -w * rb; t[2] += w * (sd - d[j]); t[3] += w * so
    return out      # team -> side -> [W, margin sum, teammates sum, opponents sum]


def build(season, kind="season", decay=1.0, lam=None, log=print):
    """-> $RAPM_OUT/<kind>/<season>.json: every player's O, D, RAPM, 90% intervals, possessions
    and breakdown. kind "season" or "rapm3"."""
    t0 = time.time()
    if kind == "season":
        D, F, info = season_fit(season, lam=lam, log=lambda *a: None)
        lo, ld = info["lam_o"], info["lam_d"]
    else:
        D, rep = window_design(season, decay)
        if lam is None:
            cv = cross_validate(D, grid=GRID3_O, grid_d=GRID3_D)
            lo, ld = min(cv, key=cv.get)
        else:
            lo, ld = lam
        F = fit(D, lo, ld)
        info = {"season": season, "pool": rep, "decay": decay, "lam_o": lo, "lam_d": ld, "home": F["home"], "mu": F["mu"]}
    B = breakdown(D, F, lo, ld)
    P = posterior(D, F, lo, ld)
    err = max(B["o"]["err"], B["d"]["err"])
    if err > TOL:
        raise SystemExit(f"{season} {kind}: the breakdown misses a coefficient by {err:.2e}")
    raw_o = np.asarray(D.X.tocsc()[:, :D.n].T @ D.poss).ravel()
    raw_d = np.asarray((-D.X.tocsc()[:, D.n:2 * D.n]).T @ D.poss).ravel()
    pl = {}
    r4 = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 4)   # noqa: E731
    for i, pid in enumerate(D.ids):
        if str(pid).startswith("e"):
            continue                       # ESPN ids the card archive doesn't know
        o, d = round(float(F["o"][i]), 6), round(float(F["d"][i]), 6)
        t, so, sd, st = o + d, float(P["se_o"][i]), float(P["se_d"][i]), float(P["se_t"][i])
        pl[str(pid)] = {
            "o": o, "d": d, "t": round(o + d, 6), "se_o": r4(so), "se_d": r4(sd), "se_t": r4(st),
            "ci_o": [r4(o - Z90 * so), r4(o + Z90 * so)], "ci_d": [r4(d - Z90 * sd), r4(d + Z90 * sd)], "ci_t": [r4(t - Z90 * st), r4(t + Z90 * st)],
            "poss_o": int(round(raw_o[i])), "poss_d": int(round(raw_d[i])), "w_o": r4(B["o"]["W"][i]), "w_d": r4(B["d"]["W"][i]),
            "bd": {k: _parts(B[k], i, F[k][i]) for k in "od"},
        }
    doc = {**{k: v for k, v in info.items() if k not in ("cv", "players_fit")}, "kind": kind, "lam_o": lo, "lam_d": ld,
           "sigma": round(P["sigma2"] ** 0.5, 3), "dof": round(P["dof"], 1), "breakdown_max_err": err, "players": pl}
    folder = kind if kind == "season" else f"{kind}_d{decay:g}"
    os.makedirs(os.path.join(OUT, folder), exist_ok=True)
    json.dump(doc, open(os.path.join(OUT, folder, f"{season}.json"), "w"), separators=(",", ":"))
    log(f"{season} {kind}: {len(pl)} players, lam {lo}/{ld}, breakdown max error {err:.1e}, {time.time() - t0:.0f}s")
    return D, F, B, P, doc


def save(season, D, F, info):
    os.makedirs(os.path.join(OUT, "fit"), exist_ok=True)
    T = players_table(D, F)
    info = dict(info)
    info["players_fit"] = {str(k): [round(float(v.o), 4), round(float(v.d), 4), int(v.poss_o), int(v.poss_d)] for k, v in T.iterrows()}
    json.dump(info, open(os.path.join(OUT, "fit", f"{season}.json"), "w"), separators=(",", ":"))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "season":
        for s in sys.argv[2:]:
            D, F, info = season_fit(s)
            save(s, D, F, info)
    elif cmd == "build":                 # rapm.py build season|rapm3 <first> <last> [decay]
        kind, y0, y1 = sys.argv[2], int(sys.argv[3][:4]), int(sys.argv[4][:4])
        decay = float(sys.argv[5]) if len(sys.argv) > 5 else 1.0
        for y in range(y0, y1 + 1):
            build(f"{y}-{str(y + 1)[2:]}", kind, decay)
