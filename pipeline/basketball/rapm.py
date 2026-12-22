"""
rapm.py — regularized adjusted plus-minus, offense and defense, per 100 possessions.

Every stint gives two rows, one for each side's offense:

    y = 100 x (luck-adjusted points / possessions)
      = intercept + home x H + sum(O of the five on offense) - sum(D of the five on defense) + noise

weighted by the row's possessions. H is +1 when the home side has the ball, -1 when the away side
does, 0 at a neutral site, so the home-court edge on a net rating is 2 x home. D is positive when
the five allow fewer points. RAPM = O + D.

Ridge: the player coefficients are pulled toward zero with weight lam_o on offense and lam_d on
defense, in possessions; the intercept and home are not pulled. Solved exactly (Cholesky of the
normal equations), so every coefficient satisfies its own equation to machine precision, which is
what the breakdown (Module 3) rests on.

Zero: the ridge's own zero is the average player, every man counted once however little he plays. The
men who play most are better than that, so the average possession sits 0.4 to 0.7 above it. What ships is
moved to 0 = the league's average possession (centre()): one constant for every offense and one for every
defense in a fit, so no rank, gap or percentile moves, and the pull is still toward the average player.

Luck adjustment ("c", the default; decided Nov 22 2026): every three and free throw is valued at
the shooter's season percentage, shrunk toward league average by the site's settle points
(tools/savant-settle/settle.json, k_mean: 94 three-point attempts, 38 free-throw attempts):

    adjusted points = points - 3 x (3PM - sum over shooters of 3PA x his 3P%)
                             - (FTM - sum over shooters of FTA x his FT%)

so the defense is never charged for whether a shot it allowed happened to go in, and the shooter
keeps the skill his season shows. "a" values every attempt at league average, "raw" adjusts
nothing; both are kept for the Module 4 comparison.

Two numbers a season (Adam, Dec 21 2026): 3-year RAPM, the headline (this season at full weight, last
season at half, the one before at a quarter), and season RAPM, this season alone. One penalty pair for
every season, 1,500 possessions on offense and 3,000 on defense: for season RAPM it has the lowest held-out
error pooled over all seasons (research/rapm/pooled_penalty.txt); for 3-year RAPM the folds lean to 1,000 and
2,000, by 0.008% of the error, but the approved pair predicts a season's second half as well (0.0897 against
0.0895) and the ratings correlate 0.996 (research/rapm/penalty3.txt). A pair picked per season moves around
on noise. The range beside each number is the 90% range for his true value (posterior()).

Inputs: the stints (rapm_stints.py): finished seasons from the Mac's ESPN archive (rapm_extract.py), the
season in progress from the games the cloud refresh has just parsed (rapm_live.py). Regular season, garbage
time kept (Nov 22; leaving it out predicts worse, research/rapm/variants.txt).

The game gate, the same every season: a game is used if its points come within 2 (both sides together) of
the final and no stretch of more than 120 seconds of game clock has no play logged. The final is the NBA's
own for finished seasons and ESPN's for the season in progress. Rows whose fives are not five and five are
left out.

    python3 rapm.py seed 2003-04 2025-26     fit both numbers and write seed/ext-rapm/<season>.json
    python3 rapm.py stints 2024-25 2025-26   write seed/rapm-stints/<season>.json.gz, what the cloud's
                                             3-year fit needs of the two seasons before
    python3 rapm.py finish 2026-27           a season has ended: check it whole and write both of its files
                                             (OPERATIONS.md, "RAPM: when a season ends")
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
FIRST = "2003-04"        # 2002-03 keeps 69% of its games through the gate; dropped (Adam, Nov 22 2026)
FIRST_3YR = "2005-06"
LAM = (1500, 3000)       # possessions, offense and defense, every season and both numbers (Adam, Dec 21 2026)
DECAY = 0.5              # 3-year RAPM: each season back counts half the next (Adam, Dec 21 2026)
SEED = os.path.join(HERE, "seed", "ext-rapm")
STINT_SEED = os.path.join(HERE, "seed", "rapm-stints")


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


def gate(season, games, live=False):
    """(kept games, report). live: the season in progress, held to ESPN's final (check["espn_final"])."""
    if live:
        kept, why = [], {"final": 0, "gap": 0, "no_nba_final": 0}
        for g in games:
            c = g["check"]
            fin = c.get("espn_final") or [None, None]
            off = sum(abs(a - b) if b is not None else FINAL_TOL + 1 for a, b in zip(c["final"], fin))
            if off > FINAL_TOL:
                why["final"] += 1
            elif (c.get("gap_max") or 0) > GAP_MAX:
                why["gap"] += 1
            else:
                kept.append(g)
        return kept, {"games": len(games), "kept": len(kept), **why}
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


def centre(D, F):
    """(offense, defense) at the average possession of the fit, possessions as the fit weights them."""
    X, n = D.X.tocsc(), D.n
    Wo, Wd = np.asarray(X[:, :n].T @ D.w).ravel(), np.asarray((-X[:, n:2 * n]).T @ D.w).ravel()
    return float(Wo @ F["o"] / Wo.sum()), float(Wd @ F["d"] / Wd.sum()), Wo / Wo.sum(), Wd / Wd.sum()


# ------------------------------------------------------------------------------------ intervals
Z90 = 1.6448536269514722


def posterior(D, F, lam_o, lam_d, about=None):
    """Standard errors from the ridge model's own variance: ridge is the posterior mean when every
    player starts at zero with variance sigma^2 / lam, so Cov(beta) = sigma^2 (X'WX + P)^-1, with
    sigma^2 the weighted residual variance per possession over the fit's effective degrees of freedom.
    about: (offense shares, defense shares) of the league's possessions: the error of each number measured
    from that average instead of from the ridge's own zero."""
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
    if about is not None:                              # Cov(b - mean) = L C L', L = I - 1 a' within each side
        L = np.eye(M.shape[0])
        L[:n, :n] -= about[0][None, :]
        L[n:2 * n, n:2 * n] -= about[1][None, :]
        C = L @ C @ L.T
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


# ------------------------------------------------------------------------------------ what ships
SIDE = ("margin", "teammates", "opponents", "pull")
COLS = ["o", "d", "moe_o", "moe_d", "moe_t", "poss_o", "poss_d"] + ["o_" + k for k in SIDE] + ["d_" + k for k in SIDE]


def weighted_rows(season, seasons):
    """seasons: [(season, gated games, weight)] -> the fit's rows, each season's shooting with its own rates."""
    k3, kft = settle_k()
    R, bad = [], [0, 0]
    for s, games, w in seasons:
        if not games:
            continue
        pct, lg3, lgft = shooters(games, k3, kft)
        r, dropped = frame(games, pct, lg3, lgft, weight=w, season=s)
        R += r
        bad[0] += dropped[0]
        bad[1] += dropped[1]
    return R, round(100 * bad[0] / max(1, bad[1]), 3)


def table(D, lam=LAM):
    """One fit, as it ships: {"info", "players": {id: [COLS]}}.

    Every number is stored to two decimals and the stored numbers add up as printed: margin - teammates +
    opponents - pull = the coefficient on each side (the pull takes the rounding, at most 0.02), and
    offense + defense = RAPM. The range is value +/- moe, 90%. 0 is the league's average possession (centre())."""
    F = fit(D, *lam)
    co, cd, ao, ad = centre(D, F)
    B, P = breakdown(D, F, *lam), posterior(D, F, *lam, about=(ao, ad))
    err = max(B["o"]["err"], B["d"]["err"])
    if err > TOL:
        raise ValueError(f"the breakdown misses a coefficient by {err:.2e}")
    # the same constants, step by step: five attackers and five defenders in the league rate, four teammates,
    # five opponents; the pull doesn't move
    move = {"o": {"coef": co, "margin": 5 * co - 5 * cd, "teammates": 4 * co, "opponents": 5 * cd},
            "d": {"coef": cd, "margin": 5 * cd - 5 * co, "teammates": 4 * cd, "opponents": 5 * co}}
    Xc = D.X.tocsc()
    raw = {"o": np.asarray(Xc[:, :D.n].T @ D.poss).ravel(), "d": np.asarray((-Xc[:, D.n:2 * D.n]).T @ D.poss).ravel()}
    pl = {}
    for i, pid in enumerate(D.ids):
        if str(pid).startswith(("e", "-")):
            continue                       # no NBA id: in the fit, on no card
        row, parts = [], []
        for k in "od":
            c = round(float(F[k][i]) - move[k]["coef"], 2)
            row.append(c)
            if B[k]["W"][i] > 0:
                m, t, op = (round(float(B[k][x][i]) - move[k][x], 2) for x in SIDE[:3])
                parts += [m, t, op, round(m - t + op - c, 2)]
            else:
                parts += [None] * 4
        row += [round(Z90 * float(P[x][i]), 2) for x in ("se_o", "se_d", "se_t")]
        row += [int(round(raw["o"][i])), int(round(raw["d"][i]))]
        pl[str(pid)] = [v + 0.0 if isinstance(v, float) else v for v in row + parts]
    info = {"rows": len(D.y), "players": D.n, "lam": list(lam), "home": round(2 * F["home"], 3), "league": round(F["mu"] + 5 * co - 5 * cd, 3),
            "centre": [round(co, 4), round(cd, 4)],
            "sigma": round(P["sigma2"] ** 0.5, 2)}
    return {"info": info, "players": dict(sorted(pl.items(), key=lambda x: int(x[0])))}, F


def years(season):
    """This season and the two before, newest first."""
    y = int(season[:4])
    return [f"{y - a}-{str(y - a + 1)[2:]}" for a in (0, 1, 2)]


def doc_for(season, games_of):
    """Both numbers for a season. games_of(season) -> gated games, or None when a season isn't to be had:
    3-year RAPM is then left out, never fit on fewer seasons than it says.
    -> (doc, {"season": (D, F), "rapm3": (D, F)})"""
    ss = years(season)
    out, fits = {"schema": 1, "season": season, "cols": COLS}, {}
    now = games_of(season)
    R, bad = weighted_rows(season, [(season, now, 1.0)])
    D = Design(R)
    out["season_fit"], F = table(D)
    out["season_fit"]["info"].update(games={season: len(now)}, not5_pct=bad)
    fits["season"] = (D, F)
    if season >= FIRST_3YR:
        prior = {s: games_of(s) for s in ss[1:]}
        if all(prior.values()):
            R, bad = weighted_rows(season, [(s, now if s == season else prior[s], DECAY ** a) for a, s in enumerate(ss)])
            D = Design(R)
            out["rapm3"], F = table(D)
            out["rapm3"]["info"].update(games={season: len(now), **{s: len(prior[s]) for s in ss[1:]}}, not5_pct=bad)
            fits["rapm3"] = (D, F)
    return out, fits


def write_json(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    s = json.dumps(doc, separators=(",", ":"), allow_nan=False)
    raw = s.encode()
    if path.endswith(".gz"):
        raw = gzip.compress(raw, 9, mtime=0)          # no clock in the file: the same stints give the same bytes
    with open(path + ".tmp", "wb") as fh:
        fh.write(raw)
    os.replace(path + ".tmp", path)


def read_stint_seed(season):
    p = os.path.join(STINT_SEED, f"{season}.json.gz")
    if not os.path.exists(p):
        return None
    with gzip.open(p, "rt") as fh:
        d = json.load(fh)
    return d["games"] if d.get("season") == season else None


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


def label(y):
    return f"{y}-{str(y + 1)[2:]}"


def finish(season, log=print):
    """A season that has just ended: its stints held to the NBA's finals, fit with the two saved seasons before it,
    checked by the second calculation, and both files written, or neither. -> 0, or 1 with the reason logged."""
    import rapm_check as RC
    fin = nba_finals(season)
    if not fin:
        log(f"::error::{season}: no NBA team game log in the engine's cache, so its games can't be held to their finals")
        return 1
    kept, rep = gate(season, load_games(season))
    if len(kept) < 0.9 * len(fin) / 2:
        log(f"::error::{season}: {len(kept)} games pass the checks of {len(fin) // 2} in the NBA's log ({rep})")
        return 1
    have = {season: kept, **{s: read_stint_seed(s) for s in years(season)[1:]}}
    gone = [s for s, g in have.items() if not g]
    if gone:
        log(f"::error::{season}: no saved stints for {', '.join(gone)}")
        return 1
    doc, _ = doc_for(season, have.get)
    problems = RC.check(doc, have)
    for p in problems:
        log(f"::error::{season}: {p}")
    if problems:
        return 1
    write_json(os.path.join(STINT_SEED, f"{season}.json.gz"), {"season": season, "gate": rep, "games": seed_games(kept)})
    write_json(os.path.join(SEED, f"{season}.json"), doc)
    log(f"{season}: {rep['kept']} of {rep['games']} games, season {len(doc['season_fit']['players'])} players, "
        f"3-year {len(doc['rapm3']['players'])}, checked and saved")
    return 0


def seed_games(kept):
    return [{k: g[k] for k in ("gid", "date", "home", "away", "neutral", "rows")} for g in kept]


def main(argv):
    if argv and argv[0] == "finish":
        return finish(label(int(argv[1][:4])))
    cmd, y0, y1 = argv[0], int(argv[1][:4]), int((argv[2] if len(argv) > 2 else argv[1])[:4])
    if cmd == "stints":
        for y in range(y0, y1 + 1):
            kept, rep = gate(label(y), load_games(label(y)))
            write_json(os.path.join(STINT_SEED, f"{label(y)}.json.gz"), {"season": label(y), "gate": rep, "games": seed_games(kept)})
            print(f"{label(y)}: {rep['kept']} of {rep['games']} games")
        return 0
    if cmd != "seed":
        raise SystemExit(__doc__)
    import rapm_check as RC
    have, bad = {}, 0
    def games_of(s):
        if s not in have:
            have[s] = gate(s, load_games(s))[0] if s >= FIRST else None
        return have[s]
    for y in range(y0, y1 + 1):
        t0, s = time.time(), label(y)
        doc, fits = doc_for(s, games_of)
        problems = RC.check(doc, {k: games_of(k) for k in years(s) if k >= FIRST})
        for p in problems:
            print(f"::error::{s}: {p}")
        bad += len(problems)
        if not problems:
            write_json(os.path.join(SEED, f"{s}.json"), doc)
        have = {k: v for k, v in have.items() if k > label(y - 2)}
        print(f"{s}: season {len(doc['season_fit']['players'])} players" + (f", 3-year {len(doc['rapm3']['players'])}" if "rapm3" in doc else "")
              + (f", {len(problems)} PROBLEMS, not written" if problems else ", checked") + f" ({time.time() - t0:.0f}s)", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
