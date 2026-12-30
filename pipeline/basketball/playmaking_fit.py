"""
playmaking_fit.py: the shooter half of playmaking.py, fitted once a year (Dec 2026).

    python3 playmaking_fit.py SHOTS_DIR        # nba.shots for the last four finished seasons, one parquet each

THE LEAGUE HALF: how often an average NBA player makes that shot (spot, distance, the shot's name, two or three, period
and time left), the same recipe as xfg_model, the card's Shot quality, fitted on these four seasons only. Not the card's
own fit, which goes back to 2013-14: shot names have changed meaning since (a plain "Layup Shot" used to be nearly always
a miss: that fit says 41% where 2026-27 makes 56%), and on 2026-27 through Dec 28 it does worse (log loss .6380 against
.6361). `spot` is
the same question with the place alone, for the page's first step. While the shooter half is fitted, each season is scored by a model that never saw it.

THE SHOOTER HALF: how far a man's own past moves that chance. For each kind of shot (playmaking.KINDS) a logistic regression reads five things: the
league's chance, how he has done against it on that kind, the same over the wider family (threes, at the rim, in
between), what share of his shots that kind is, and how many he has taken. A shot only ever sees his shots from EARLIER
days, and an old shot counts for less (half after HALF days).

HALF and K were chosen on 2025-26 with the fit made on 2023-24 and 2024-25, then the fit was made again on all three.
2026-27 took no part in either choice: playmaking.check scores it there, against the league half alone, every night.

Writes seed/playmaking_league.joblib (the league half; scikit-learn as pinned in requirements-cloud.txt) and
seed/playmaking.json (the six fits, the test, and every man's running sums at the end of the last season read).
"""
import glob
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd

import playmaking as PM
import xfg_model as X

OUT = PM.SEED


def frame(path):
    """nba.shots rows -> the columns playmaking.py reads off the shot chart."""
    d = pd.read_parquet(path)
    return pd.DataFrame(dict(
        PLAYER_ID=d.player_id.astype(int), GAME_DATE=d.date.astype(str).str.replace("-", "").str[:8], ACTION_TYPE=d.action,
        SHOT_TYPE=np.where(d.value == 3, "3PT Field Goal", "2PT Field Goal"), SHOT_ZONE_BASIC=d.zone, SHOT_DISTANCE=d.distance,
        LOC_X=d.x, LOC_Y=d.y, PERIOD=d.period, MINUTES_REMAINING=d.seconds_left // 60, SECONDS_REMAINING=d.seconds_left % 60,
        SHOT_MADE_FLAG=d.made.astype(int), season=d.season))


def logloss(y, p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def league(df):
    """The league half on df: {clf, actions}, the shape xfg_model saves."""
    from sklearn.ensemble import HistGradientBoostingClassifier
    vc = df.ACTION_TYPE.value_counts()
    actions = sorted(vc[vc >= 150].index)
    clf = HistGradientBoostingClassifier(max_iter=250, learning_rate=.08, max_leaf_nodes=31, min_samples_leaf=200,
                                         l2_regularization=5, categorical_features="from_dtype", random_state=1)
    spot = HistGradientBoostingClassifier(max_iter=200, learning_rate=.08, max_leaf_nodes=31, min_samples_leaf=300, random_state=1)
    return dict(clf=clf.fit(X.features(df, actions), df.SHOT_MADE_FLAG), actions=actions,
                spot=spot.fit(PM.spot_features(df), df.SHOT_MADE_FLAG))


def fit(F, kind, y, use):
    from sklearn.linear_model import LogisticRegression
    out = {}
    for k in PM.KINDS:
        m = use & (kind == k)
        mu, sd = F[m].mean(0), F[m].std(0)
        lr = LogisticRegression(C=1, max_iter=500).fit((F[m] - mu) / sd, y[m])
        out[k] = dict(mu=mu.tolist(), sd=sd.tolist(), coef=lr.coef_[0].tolist(), b=float(lr.intercept_[0]))
    return out


def main(d):
    df = pd.concat([frame(f) for f in sorted(glob.glob(os.path.join(d, "*.parquet")))], ignore_index=True)
    seasons = sorted(df.season.unique())
    assert len(seasons) == 4, seasons
    s = pd.concat([PM.score_league(df[df.season == k], league(df[df.season != k])) for k in seasons], ignore_index=True)
    df = pd.concat([df[df.season == k] for k in seasons], ignore_index=True)
    joblib.dump(league(df), PM.LEAGUE, compress=3)
    y, yr = s.made.values, df.season.values
    best = None
    for half in (250, 500, 900, 1500):
        for K in (10, 20, 50, 100):
            F = PM.features(s, {}, half, K)
            c = fit(F, s.kind.values, y, np.isin(yr, seasons[1:3]))
            m = yr == seasons[3]
            ll = logloss(y[m], PM.predict(F[m], s.kind.values[m], c))
            print(half, K, round(ll, 5))
            best = min(best or (9,), (ll, half, K))
    m = yr == seasons[3]
    base = logloss(y[m], s.p0.values[m])
    print("league half alone", round(base, 5), "best", best)
    _, half, K = best
    c = fit(PM.features(s, {}, half, K), s.kind.values, y, np.isin(yr, seasons[1:]))
    ref = int(s.day.max()) + 1
    w = np.exp(-np.log(2) * (ref - s.day) / half)
    t = pd.DataFrame(dict(p=s.pid, k=s.kind, r=(s.made - s.p0) * w, v=s.p0 * (1 - s.p0) * w, n=w)).groupby(["p", "k"]).sum()
    past = {}
    for (p, k), r in t.iterrows():
        if r.n >= 0.5:
            past.setdefault(str(p), {})[k] = [round(float(r.r), 3), round(float(r.v), 3), round(float(r.n), 2)]
    json.dump(dict(seasons=seasons, ref=ref, half=half, K=K, fits=c, past=past,
                   test=dict(season=seasons[3], shots=int(m.sum()), league=round(base, 5), shooter=round(best[0], 5))),
              open(OUT, "w"), separators=(",", ":"), sort_keys=True)
    print(OUT, os.path.getsize(OUT), len(past), "shooters")


if __name__ == "__main__":
    main(sys.argv[1])
