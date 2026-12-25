"""
position_worth.py: what each position is worth on the floor, for overall value (college_value.overall).

    python3 -W ignore pipeline/college/position_worth.py measure          print the answer
    python3 -W ignore pipeline/college/position_worth.py measure --write  and keep it in position_worth.json

Savant value's rate is against the average man at the player's own position. It says nothing about whether an average
center helps more than an average guard, so rates at two positions can't be put on one list. Dropping the position from
the formula doesn't answer it: rebounds and blocks are credited to whoever gets them, so big men fill the list (12
centers, 8 forwards and no guard in the 2025-26 top 20) and the rate agrees with RAPM far less (0.46 against 0.75).

This measures it from lineups. Every stretch with five known men a side and garbage time out, 2024-25 on (when lineups
start), read against the other stretches of the same game:

    margin per 100 = b x (five rates less the other five) + W x (wings less wings) + F x ... + C x ...

W, F and C are what a wing, forward or center adds over a guard once the box score's own rate is counted. The rate is
the box parts alone: the on-floor part was made from these same stretches. Errors resample whole games.

Finished seasons only. The offsets are frozen: refit them each summer with the value model, never mid-season.
Needs the stints in COLLEGE_HOME (the cbb-bundles branch) and the season files in public/cbb/s.
"""
import gzip
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "basketball")]
OUT = os.path.join(HERE, "position_worth.json")
SEASONS = ("2024-25", "2025-26")
BASE, REST = "Guard", ("Wing", "Forward", "Center")
MIN_POSS = 2            # possessions in a stretch, both sides together
BOOT = 400


def box_rates(doc):
    """{player id: (position, the rate without its on-floor part)}"""
    v = doc["vparts"]
    return {str(p[0]): (p[3], r - (f or 0.0)) for p, r, f in zip(doc["players"], v["rate"], v["floor"]) if p[3] and r is not None}


def rows(men, games, season):
    """One row a stretch: [rate, wings, forwards, centers] home less away, margin per 100, weight, game."""
    out = []
    for gid, _, _, stints in games:
        for w in stints:
            hp, hq, ap, aq = w[6], w[7], w[20], w[21]
            if w[5] or not hp or not ap or hp + ap < MIN_POSS or len(w[3]) != 5 or len(w[4]) != 5:
                continue
            five = [men.get(str(e)) for e in w[3] + w[4]]
            if any(m is None for m in five):
                continue
            x = [sum((1 if k < 5 else -1) * m[1] for k, m in enumerate(five))]
            x += [sum((1 if k < 5 else -1) for k, m in enumerate(five) if m[0] == pos) for pos in REST]
            out.append((x, 100 * (hq / hp - aq / ap), 2 / (1 / hp + 1 / ap), f"{season}|{gid}"))
    return out


def fit(data, boot=BOOT, seed=1):
    """Weighted least squares within each game. Returns the coefficients [rate, W, F, C] and their errors."""
    X, y, w = np.array([d[0] for d in data], float), np.array([d[1] for d in data], float), np.array([d[2] for d in data], float)
    _, g = np.unique([d[3] for d in data], return_inverse=True)
    n = g.max() + 1
    sw = np.bincount(g, w, n)
    X = X - np.column_stack([np.bincount(g, w * X[:, j], n) / sw for j in range(X.shape[1])])[g]
    y = y - (np.bincount(g, w * y, n) / sw)[g]
    k = X.shape[1]
    H = np.column_stack([np.bincount(g, w * X[:, i] * X[:, j], n) for i in range(k) for j in range(k)]).reshape(n, k, k)
    q = np.column_stack([np.bincount(g, w * X[:, i] * y, n) for i in range(k)])
    b = np.linalg.solve(H.sum(0), q.sum(0))
    rng = np.random.default_rng(seed)
    B = []
    for _ in range(boot):
        c = np.bincount(rng.integers(0, n, n), minlength=n).astype(float)
        B.append(np.linalg.solve(np.tensordot(c, H, 1), c @ q))
    return b, np.std(B, axis=0) if boot else np.zeros(k)


def measure(write=False):
    import college_value as CV
    data = []
    for s in SEASONS:
        with gzip.open(os.path.join(CV.PUBLIC, "cbb", "s", f"{s}.json.gz")) as fh:
            men = box_rates(json.load(fh))
        with gzip.open(os.path.join(CV.CC.HOME, "rebuilt", s, "stints.json.gz")) as fh:
            got = rows(men, json.load(fh), s)
        b, _ = fit(got, 0)
        print(f"{s}: {len(got):,} stretches;", ", ".join(f"{p} {x:+.2f}" for p, x in zip(REST, b[1:])))
        data += got
    b, se = fit(data)
    out = dict(worth=dict({BASE: 0.0}, **{p: round(float(x), 2) for p, x in zip(REST, b[1:])}),
               error=dict({BASE: 0.0}, **{p: round(float(x), 2) for p, x in zip(REST, se[1:])}),
               unit="points per 100 possessions over a guard", rate=round(float(b[0]), 3), rate_error=round(float(se[0]), 3),
               stretches=len(data), games=len({d[3] for d in data}), seasons=list(SEASONS))
    print(json.dumps(out))
    if write:
        with open(OUT, "w") as fh:
            json.dump(out, fh, indent=1)
            fh.write("\n")
    return out


if __name__ == "__main__":
    measure("--write" in sys.argv)
