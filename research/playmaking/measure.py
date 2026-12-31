"""How far to trust "Looks created" (pipeline/basketball/playmaking.py): writes results.json beside this file.

    python3 research/playmaking/measure.py SCORED.pkl      # playmaking.label(playmaking.score(...), counts)'s table for one season, pickled

1. The shot model on a season it was not fitted on: log loss knowing only the shot, then the shooter too (lower is better).
2. Halves: every passer with 100+ assists, his games split in two at random 60 times. r is how well one half's number
   matches the other's; settles is the assists at which half of what the number shows is the passer, n(1 - r) / r."""
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))


def loss(y, p):
    return round(float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), 5)


def main(path):
    s = pd.read_pickle(path)
    avg, a = s.pts.mean(), s[s.who > 0].copy()
    u = s.groupby("pid").pts.agg(["sum", "size"])
    a["good"], a["look"] = (a.pts > avg).astype(float), a.pts
    a["gain"] = a.pts - a.pid.map((u["sum"] + 30 * avg) / (u["size"] + 30))
    n = a.groupby("who").size()
    keep = n[n >= 100].index
    a = a[a.who.isin(keep)]
    games, rng, r = a.gid.unique(), np.random.default_rng(0), {}
    keys = ["good", "look", "gain"] + (["op"] if a.op.notna().mean() > .5 else [])
    for _ in range(60):
        h = a.gid.map(dict(zip(games, rng.random(len(games)) < .5)))
        for k in keys:
            r.setdefault(k, []).append(a[h].groupby("who")[k].mean().corr(a[~h].groupby("who")[k].mean()))
    half = float(n.loc[keep].mean()) / 2
    out = dict(through=str(s.date.max()), passers=len(keep),
               model=dict(shots=len(s), shot_only=loss(s.made, s.p0), with_shooter=loss(s.made, s.ps)),
               halves={k: dict(r=round(float(np.mean(v)), 3), settles=round(half * (1 - np.mean(v)) / np.mean(v))) for k, v in r.items()})
    r = s[(s.who > 0) & (s.lab >= 0)]
    if len(r):       # the share of assisted baskets, by kind, with nobody within 4 feet of the shooter
        out["open"] = {k: round(float(v), 4) for k, v in r.groupby("kind").op.mean().items()}
        out["open_read"] = [len(r), int((s.who > 0).sum())]
    json.dump(out, open(os.path.join(HERE, "results.json"), "w"), indent=1)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
