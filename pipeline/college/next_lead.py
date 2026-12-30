"""
next_lead.py: Is my lead safe? (public/cbb/next/lead.json.gz) and the last two minutes of every win chance on the site.

Until two minutes are left, the win chance is the formula of next_wild.py. It treats scoring as smooth, and the end of a game isn't: a team
up 3 can only be tied by a three, a team up 1 is fouled on purpose, a team down 5 shoots early. So the end is played out instead:

  1. From every real possession in the last five minutes and in overtime: how long it took and how many points it brought, read near each
     second left and each score (cells). Holding the ball, fouling on purpose and hurried threes are all in there, because teams did them.
  2. A better team scores a little more on every trip: points k are weighed by exp(TH x pregame margin x k), fitted within cells (theta).
  3. Back from the horn, second by second: the chance with t left is the average of the chances after every way the next trip can go
     (solve). A tie at the horn is five more minutes, played out the same way.

The two are blended from 2:00 to 0:30 (blend). Tested both ways, learning on one season and scored on the other (research/cbb-next/flow/ends.py).
Run by hand each fall, with next_freeze.py: python3 next_lead.py
"""
import json
import os

import next_data as D
import next_wild as W
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar

SEASONS = ["2025-26", "2026-27"]                     # possessions are on file from 2025-26
LONG, PTS, FAR, TOP = 61, 5, 45, 300                 # seconds a trip is followed for, points 0 to 4, the widest margin, five minutes
SHOW, MARGIN, STEP = 120, 15, 10                     # what is published: seconds, leads, and our pregame margin from -30 to 30 by 10
MUS = np.arange(-30, 31, STEP).astype(float)
AT = [1200, 900, 720, 600, 480, 360, 300, 240, 180, 120, 90, 60, 45, 30, 20, 10]
NODES = np.r_[np.arange(1, 41), 42, 44, 46, 48, 50, 53, 56, 60, 65, 70, 75, 80, 90, 100, 110, 120, 135, 150, 170, 190, 215, 240, 270, 300]
LEADS = np.arange(-FAR, FAR + 1)


def trips(season):
    """The possessions of the last five minutes and of overtime: seconds left, seconds until the other team has it, points, the margin of the team with the ball."""
    p = W.states(season)
    same = p.gid.eq(p.gid.shift(-1)) & p.period.eq(p.period.shift(-1))
    p = p.assign(t=p.start.astype(int), used=np.where(same, p.start - p.start.shift(-1), p.start).astype(int), d=(p.m * p.ball).astype(int), x=p.mu * p.ball)
    return p[(p.period >= 2) & (p.t <= TOP) & (p.t > 0)].reset_index(drop=True)


def theta(p):
    """How much more likely each extra point is, per point of our pregame margin, among trips at a like time and score."""
    c = np.digitize(p.t, [30, 120]) * 1000 + p.d.clip(-20, 20) // 4
    c, k, x, j = np.unique(c, return_inverse=True)[1], p.pts.clip(0, PTS - 1).values, p.x.values, np.arange(PTS)

    def miss(th):
        e = np.exp(th * x[:, None] * j)
        n = np.bincount(c * PTS + k, minlength=(c.max() + 1) * PTS).reshape(-1, PTS) + .1
        a = n / n.sum(1, keepdims=True)
        for _ in range(15):
            z = (a[c] * e).sum(1)
            a = n / np.stack([np.bincount(c, e[:, q] / z, minlength=len(a)) for q in j], 1)
            a /= a.sum(1, keepdims=True)
        return -np.mean(np.log(a[c, k] * e[np.arange(len(k)), k] / (a[c] * e).sum(1)))
    return float(minimize_scalar(miss, bounds=(0, .03), method="bounded", options=dict(xatol=1e-5)).x)


def cells(p):
    """[node, margin, seconds used, points]: the share of trips near that second and score. A cell with few trips leans on its neighbors on the same side of the score."""
    t, d, k, over = p.t.values, p.d.clip(-FAR, FAR).values, p.pts.clip(0, PTS - 1).values, (p.used >= p.t).values
    s, w = p.used.clip(0, LONG - 1).values, .45 + .16 * np.clip(abs(LEADS) - 4, 0, None)
    gap, side = LEADS[:, None] - LEADS[None], np.sign(LEADS)[:, None] == np.sign(LEADS)[None]
    near, wide = np.exp(-.5 * (gap / w[:, None]) ** 2), np.exp(-.5 * (gap / (2 * w[:, None] + 1)) ** 2) * side
    near[near < .02], out = 0, []
    for n in NODES:
        b = max(.7, .12 * n)
        z = np.abs(t - n) <= 2.5 * b
        u = np.where(over[z], min(n, LONG - 1), np.minimum(s[z], n - 1)).clip(0, LONG - 1)        # a trip that ran out the clock runs out this clock
        h = np.bincount(((d[z] + FAR) * LONG + u) * PTS + k[z], weights=np.exp(-.5 * ((t[z] - n) / b) ** 2), minlength=len(LEADS) * LONG * PTS).reshape(-1, LONG, PTS)
        a = np.tensordot(wide, h, 1)
        out.append(np.tensordot(near, h, 1) + 20 * a / a.sum((1, 2), keepdims=True).clip(1) + 1e-6)
    out = np.stack(out)
    return out / out.sum((2, 3), keepdims=True)


def solve(P, th):
    """[seconds left, the home side has it or not, home margin, MUS] -> the home side's chance."""
    j = np.arange(PTS)
    pk, tilt = P.sum(2), {}
    for b in (1, -1):
        f = np.exp(th * b * MUS[:, None] * j)
        tilt[b] = f.T[None, None] / np.einsum("ndk,mk->ndm", pk, f)[:, :, None]
    tie, V = np.full(len(MUS), .5), None
    for _ in range(8):
        V = np.zeros((TOP + 1, 2, len(LEADS), len(MUS)))
        V[0] = np.where(LEADS > 0, 1., 0.)[:, None]
        V[0, :, FAR] = tie
        for t in range(1, TOP + 1):
            i = int(np.abs(NODES - t).argmin())
            top = min(t, LONG - 1)
            for again in range(2):                                          # a trip can take no time at all
                for q, b in ((0, 1), (1, -1)):
                    at = LEADS * b + FAR
                    pp = P[i][at]
                    if t < LONG - 1 and NODES[i] != t:
                        z, m = np.zeros_like(pp), min(NODES[i], LONG - 1)
                        z[:, :min(m, t)] = pp[:, :min(m, t)]
                        z[:, t] += pp[:, min(m, t):].sum(1)
                        pp = z
                    nx = V[t - top:t + 1, 1 - q][::-1].copy()
                    if not again:
                        nx[0] = nx[1]
                    V[t, q] = sum(np.einsum("sdm,ds->dm", nx[:, np.clip(LEADS + b * k, -FAR, FAR) + FAR], pp[:, :top + 1, k]) * tilt[b][i][at, k] for k in j)
        new = V[TOP, :, FAR].mean(0)
        if abs(new - tie).max() < 1e-4:
            break
        tie = new
    return V


def table(V):
    """What is published: tenths of a percent for the team with the ball: [second - 1][its margin + 15][our pregame margin for it, -30 to 30]."""
    return np.rint(1000 * V[1:SHOW + 1, 0, FAR - MARGIN:FAR + MARGIN + 1]).astype(int)


def left(p):
    """Trips a side still to come, on average, at each time in AT, from the games that did not go to overtime."""
    p = p[p.gid.map(p.groupby("gid").period.max()) == 2]
    n = p.gid.nunique()
    return [round(float((p.left <= t).sum()) / n / 2, 1) for t in AT]


def main():
    P, rows = [W.states(s) for s in SEASONS], []
    T = pd.concat([trips(s) for s in SEASONS], ignore_index=True)
    th = theta(T)
    end = table(solve(cells(T), th))
    for d in P:
        d = d[d.period <= 2]
        for t in AT:
            x = d[d.left >= t].groupby("gid").tail(1)
            x = x[x.m != 0]
            rows.append(pd.DataFrame({"t": t, "lead": x.m.abs().astype(int), "won": (np.sign(x.m) == np.sign(x.fin)).astype(int)}))
    r = pd.concat(rows)
    r = r[r.lead <= 25].groupby(["t", "lead"]).won.agg(["size", "sum"]).reset_index()
    last = D.logs(SEASONS[-1]).query("non_d1==0").date.max().date().isoformat()
    doc = dict(through=last, seasons=SEASONS, games=[int(d.gid.nunique()) for d in P], q=W.Q, late=len(T), trip=round(float(pd.concat(P).pts.mean()), 2), th=round(th, 6), end=end.reshape(SHOW, -1).tolist(), mus=[int(MUS[0]), STEP], cols=["left", "lead", "teams", "won"],
               rows=r.astype(int).values.tolist(), trips=[list(x) for x in zip(AT, left(pd.concat(P)))])
    open(os.path.join(D.F.PUBLIC, "cbb", "next", "lead.json.gz"), "wb").write(D.pack(doc))
    print(json.dumps({k: doc[k] for k in ("through", "games", "th", "trips")}), len(T), "trips")


if __name__ == "__main__":
    main()
