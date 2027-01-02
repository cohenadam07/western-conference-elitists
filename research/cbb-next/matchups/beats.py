"""
Who beats them? Adam, Dec 30, 2026: "is there anyone who plays better against them than their baseline". A man's night is his game score (Best games' number,
opponent already taken into account) less his usual, the average of his other nights. 15 finished seasons, D1 games of 10+ minutes, men with 8 or more. Does it say anything about next time?
  again   he meets the same team twice in a season: does the first gap show up in the second? Beside it the same sum for two of his nights against
          two different teams, which is what a man's own hot and cold season alone would give
  big     the men who beat their usual by 8 or more the first time: what they did the second
  team    the share of men who beat their usual against a team, before Feb 1 and after: does it carry over?
    python3 beats.py      from the repo root or here; about 3 minutes. Writes beats.json
"""
import os, sys, json
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../pipeline/college"))
import next_data as D
import next_refresh as R
import numpy as np, pandas as pd

PAST = [s for s in D.SEASONS if s < D.NOW]


def season(s):
    g = R.scores(s); g = g[g["min"] >= 10].copy()
    k = g.groupby("player_id").score; g["n"], g["sum"] = k.transform("size"), k.transform("sum"); g = g[g.n >= 8].reset_index(drop=True)
    g["usual"] = (g["sum"] - g.score) / (g.n - 1); g["gap"] = g.score - g.usual
    g["i"] = g.groupby(["player_id", "opponent_id"]).cumcount()
    a, b = g[g.i == 0], g[g.i == 1]
    m = a.merge(b, on=["player_id", "opponent_id"], suffixes=("_a", "_b"))
    base = (m.sum_a - m.score_a - m.score_b) / (m.n_a - 2)                      # his usual without either night
    again = np.c_[m.score_a - base, m.score_b - base]
    # the control: for the same men, the first meeting and another of his nights against somebody else, as many games later as chance has it
    rng = np.random.default_rng(D.year(s)); by = {p: q[["score", "opponent_id"]].values for p, q in g.groupby("player_id")}; ctl = []
    for p, o, x, t, n in zip(m.player_id, m.opponent_id, m.score_a, m.sum_a, m.n_a):
        q = [v for v, w in by[p] if w != o]
        if q:
            y = q[rng.integers(len(q))]; u = (t - x - y) / (n - 2); ctl.append((x - u, y - u))
    late = g.date >= pd.Timestamp(f"{D.year(s) + 1}-02-01"); up = (g.gap > 0).astype(float)
    t = pd.DataFrame(dict(o=g.opponent_id, late=late, up=up)).groupby(["o", "late"]).up.agg(["mean", "size"]).unstack()
    t = t.dropna(); t = t[(t["size"].min(axis=1) >= 30)]; T = t["mean"].values
    return again, np.array(ctl), T - T.mean(0), float(up.mean()), len(g)


if __name__ == "__main__":
    S = PAST
    with ProcessPoolExecutor(4) as e:
        L = list(e.map(season, S))
    A, C, T = (np.concatenate([x[i] for x in L]) for i in range(3)); r = lambda q: round(float(np.corrcoef(q.T)[0, 1]), 3)      # noqa: E731
    big = lambda q: q[q[:, 0] >= 8]                                                                                          # noqa: E731
    out = dict(seasons=[S[0], S[-1], len(S)], nights=sum(x[4] for x in L), beat_usual=round(float(np.average([x[3] for x in L], weights=[x[4] for x in L])), 4),
               again=dict(pairs=len(A), r=r(A), control=r(C)), big=dict(men=len(big(A)), first=round(float(big(A)[:, 0].mean()), 1), second=round(float(big(A)[:, 1].mean()), 2), better=round(float((big(A)[:, 1] > 0).mean()), 3),
               control=dict(men=len(big(C)), second=round(float(big(C)[:, 1].mean()), 2), better=round(float((big(C)[:, 1] > 0).mean()), 3))),
               team=dict(teams=len(T), r=r(T), sd=[round(float(v), 4) for v in T.std(0)]))
    json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "beats.json"), "w"), indent=1); print(json.dumps(out, indent=1))
