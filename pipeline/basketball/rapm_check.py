"""
rapm_check.py — the second calculation of RAPM, by other code, and the range checks that gate it.

    check(doc, {season: gated games}) -> [problem, ...]      (empty: it may be published)

rapm.py builds a matrix of rows and solves the normal equations by Cholesky. This walks the stints itself,
values every three and free throw itself, and solves the same ridge problem by coordinate descent: each
player's number in turn is set to what the rest leave for him, over and over until nothing moves. No shared
code but the constants. Where the two disagree on any player by more than 0.011 (the stored numbers have two
decimals) the season is refused. It also checks that every stored row adds up as printed, that possessions
count ten men a stint, and that the numbers fall where RAPM can fall.
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SETTLE = os.path.join(HERE, "..", "..", "tools", "savant-settle", "settle.json")
LAM_O, LAM_D, HALF = 1500.0, 3000.0, 0.5
AGREE = 0.011
LOST_MAX = 0.0005       # of the points in five-on-five stints
SWEEPS = 4000
MAX_ABS = 15.0          # no player-season since 2003-04 is near this; a number past it is a fault


def _rates(games):
    s = json.load(open(SETTLE))["stats"]
    k3, kf = s["tp3"]["k_mean"], s["ft"]["k_mean"]
    tot, mine = [0, 0, 0, 0], {}
    for g in games:
        for r in g["rows"]:
            for side in (10, 11):
                for who, a3, m3, af, mf in r[side]:
                    x = mine.setdefault(str(who), [0, 0, 0, 0])
                    for i, v in enumerate((a3, m3, af, mf)):
                        x[i] += v
                        tot[i] += v
    l3, lf = tot[1] / tot[0], tot[3] / tot[2]
    return {w: ((x[1] + k3 * l3) / (x[0] + k3), (x[3] + kf * lf) / (x[2] + kf)) for w, x in mine.items()}


def _lines(games, weight):
    """(offense five, defense five, home sign, possessions, weight, adjusted points per 100) for each side of a stint."""
    rate = _rates(games)
    for g in games:
        for r in g["rows"]:
            fives = ([str(x) for x in r[3]], [str(x) for x in r[4]])
            if len(fives[0]) != 5 or len(fives[1]) != 5:
                continue
            for s in (0, 1):
                poss = r[5 + s]
                if poss < 1:
                    continue
                pts = float(r[7 + s])
                for who, a3, m3, af, mf in r[10 + s]:
                    p3, pf = rate[str(who)]
                    pts += 3.0 * (a3 * p3 - m3) + (af * pf - mf)
                home = 0.0 if g.get("neutral") else (1.0 if s == 0 else -1.0)
                yield fives[s], fives[1 - s], home, poss, weight, 100.0 * pts / poss


def solve(seasons):
    """seasons: [(gated games, weight)] -> {player: [offense, defense, off possessions, def possessions]}."""
    lines = [x for games, w in seasons for x in _lines(games, w)]
    ids = sorted({p for l in lines for p in l[0] + l[1]})
    at = {p: i for i, p in enumerate(ids)}
    n = len(ids)
    # one slot per man and end of the floor; the cross-product table is filled stint by stint
    G, h = np.zeros((2 * n + 2, 2 * n + 2)), np.zeros(2 * n + 2)
    poss = np.zeros(2 * n)
    cols = np.array([[at[p] for p in l[0]] + [n + at[p] for p in l[1]] + [2 * n, 2 * n + 1] for l in lines])
    sign = np.array([[1.0] * 5 + [-1.0] * 5 + [l[2], 1.0] for l in lines])
    w = np.array([l[3] * l[4] for l in lines], float)
    y = np.array([l[5] for l in lines])
    for i in range(12):
        np.add.at(h, cols[:, i], w * sign[:, i] * y)
        for j in range(12):
            np.add.at(G, (cols[:, i], cols[:, j]), w * sign[:, i] * sign[:, j])
    for i in range(10):
        np.add.at(poss, cols[:, i], np.array([l[3] for l in lines], float))
    pull = np.concatenate([np.full(n, LAM_O), np.full(n, LAM_D), [0.0, 0.0]])
    b, left = np.zeros(2 * n + 2), h.copy()          # left = h - G b, kept as b moves
    b[-1] = np.average(y, weights=w)
    left -= G[:, -1] * b[-1]
    den = np.diag(G) + pull
    for _ in range(SWEEPS):
        most = 0.0
        for k in range(2 * n + 2):
            if den[k] <= 0:
                continue
            step = (left[k] - pull[k] * b[k]) / den[k]
            if step:
                b[k] += step
                left -= G[:, k] * step
                most = max(most, abs(step))
        if most < 1e-7:
            break
    else:
        raise ValueError(f"the second calculation did not settle in {SWEEPS} sweeps (still moving {most:.1e})")
    # 0 is the average possession: walk the lines and average the men on each end of the floor
    zero = [sum(w[k] * sum(b[c] for c in cols[k][a:a + 5]) for k in range(len(lines))) / (5 * w.sum()) for a in (0, 5)]
    return {p: [b[i] - zero[0], b[n + i] - zero[1], poss[i], poss[n + i]] for p, i in at.items()}, sum(l[3] for l in lines)


def _fit_problems(name, fit, cols, again, total_poss):
    out, ix = [], {c: i for i, c in enumerate(cols)}
    pl = fit["players"]
    known = {p for p in again if not p.startswith(("e", "-"))}
    if set(pl) != known:
        out.append(f"{name}: {len(set(pl) ^ known)} players in one calculation and not the other")
    worst = max(((max(abs(r[ix["o"]] - again[p][0]), abs(r[ix["d"]] - again[p][1])), p) for p, r in pl.items() if p in again), default=(0, None))
    if worst[0] > AGREE:
        n = sum(1 for p, r in pl.items() if p in again and max(abs(r[ix["o"]] - again[p][0]), abs(r[ix["d"]] - again[p][1])) > AGREE)
        out.append(f"{name}: the two calculations disagree on {n} players (player {worst[1]} by {worst[0]:.3f})")
    for p, r in pl.items():
        if p in again and (abs(r[ix["poss_o"]] - again[p][2]) > 0.5 or abs(r[ix["poss_d"]] - again[p][3]) > 0.5):
            out.append(f"{name}: player {p}'s possessions differ between the two calculations")
            break
    for side in "od":
        for p, r in pl.items():
            m, t, op, pull = (r[ix[f"{side}_{k}"]] for k in ("margin", "teammates", "opponents", "pull"))
            if m is not None and abs(m - t + op - pull - r[ix[side]]) > 1e-6:
                out.append(f"{name}: player {p}'s {side} parts don't add up to his number")
                break
    floor = sum(v[2] for v in again.values()), sum(v[3] for v in again.values())
    if any(abs(f - 5 * total_poss) > 0.5 for f in floor):
        out.append(f"{name}: player possessions {floor} are not five times the league's {total_poss}")
    big = [p for p, r in pl.items() if abs(r[ix["o"]] + r[ix["d"]]) > MAX_ABS]
    if big:
        out.append(f"{name}: {len(big)} players past {MAX_ABS:g} per 100 (player {big[0]})")
    if any(not (0 < r[ix["moe_t"]] < MAX_ABS) for r in pl.values()):
        out.append(f"{name}: a 90% range is missing or absurd")
    return out


def lost_points(games):
    """(points five-on-five stints hold on a side with no possession, all their points). A rate per possession can't
    see the first, so they would drop out of the fit without a trace (Dec 22 2026: 0.7% to 0.9% of a season did)."""
    lost = total = 0
    for g in games:
        for r in g["rows"]:
            if len(r[3]) == 5 and len(r[4]) == 5:
                for s in (0, 1):
                    total += r[7 + s]
                    if r[5 + s] < 1:
                        lost += abs(r[7 + s])
    return lost, total


def check(doc, games):
    """games: {season: gated games} for the season and, for the 3-year number, the two before."""
    s, y = doc["season"], int(doc["season"][:4])
    out = []
    for k, gs in games.items():
        lost, total = lost_points(gs or [])
        if lost > LOST_MAX * max(1, total):
            out.append(f"{k}: {lost} of {total} points sit in stints with no possession, so no fit would see them")
    again, tot = solve([(games[s], 1.0)])
    out += _fit_problems(f"{s} season RAPM", doc["season_fit"], doc["cols"], again, tot)
    if "rapm3" in doc:
        yrs = [f"{y - a}-{str(y - a + 1)[2:]}" for a in (0, 1, 2)]
        again, tot = solve([(games[k], HALF ** a) for a, k in enumerate(yrs)])
        out += _fit_problems(f"{s} 3-year RAPM", doc["rapm3"], doc["cols"], again, tot)
    return out
