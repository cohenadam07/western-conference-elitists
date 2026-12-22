"""xfg.py — expected field-goal percentage for every located shot. §7E.

A logistic regression per three-point era (the 6.25 m line before 2010-11, 6.75 m after), on
pooled shots from every published competition with play-by-play, with each competition as its own
intercept so "average shooter" means his competition's average. Inputs, and nothing else:
distance (a spline: 0-1, 1-2, 2-3, 3-4.2, 4.2-6, 6+ m, linear within), angle from the basket's
axis, the zone (WCE's five), transition, second chance, off a turnover, home or away.
Never the assisted flag: an assist is recorded only when the shot goes in, so it leaks the answer.
And never the shot file's own fast-break / second-chance / points-off-turnover flags, for the same
reason: measured Dec 2 2026, they are set on 13-18% of made shots and on 0.0% of misses (a first fit
with them "predicted" 97-100% on a fifth of all shots). The three tags come from our possession log
instead (zones.tags): they match the official flags on made shots 92.2%, 99.6% and 98.9%.

THE CHECKS (5-fold by game, out of sample):
  calibration   predicted vs actual FG% by decile of prediction; every decile within 2 points
  log-loss      must beat a distance-only model (the same spline, nothing else)
Shot-making for a player = his FG% - his mean xFG%, on located shots.

    python3 pipeline/intl/xfg.py            fit, check, write OUT/xfg/{model.json,report.json}
"""
import json
import math
import os
import sys

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import log_loss

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import aggregate as A  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import season as SZ  # noqa: E402
from intl import zones as Z  # noqa: E402

OUT = os.path.join(SZ.OUT, "xfg")
KNOTS = [1.0, 2.0, 3.0, 4.2, 6.0]
C_REG = 1.0


def era(lbl):
    return "675" if L.year_of(lbl) >= L.year_of(L.FIRST_675) else "625"


def shots_frame(pairs):
    out = []
    for lg, lbl in pairs:
        s = A.load(lg, lbl, "shots")
        if not s:
            continue
        df = pd.DataFrame(s)
        df = df[df.x.notna() & df.y.notna()].copy()
        if df.empty:
            continue
        df["league"], df["season"], df["era"] = lg, lbl, era(lbl)
        out.append(df)
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def features(df, full=True, comps=None):
    d = np.hypot(df.x.values, df.y.values) / 100.0
    cols = {"d": d}
    for k in KNOTS:
        cols[f"d{k}"] = np.maximum(d - k, 0.0)
    if full:
        cols["ang"] = np.abs(np.arctan2(df.x.values, np.maximum(df.y.values, 1.0)))
        z = [Z.zone(x, y, t, s)[0] for x, y, t, s in zip(df.x.values, df.y.values, df.three.values, df.season.values)]
        for zz in Z.ZONES:
            cols["z_" + zz] = np.array([1.0 if v == zz else 0.0 for v in z])
        tg = [Z.tags(r) for r in df[["since_change", "after_oreb", "poss_start"]].to_dict("records")]
        for i, f in enumerate(("tr", "sc", "pot")):
            cols[f] = np.array([float(t[i]) for t in tg])
        cols["home"] = df.home.astype(float).values
        for c in comps or []:
            cols["c_" + c] = (df.league.values == c).astype(float)
    return pd.DataFrame(cols)


def fit_era(df, comps):
    X, y = features(df, True, comps), df.made.astype(int).values
    m = LogisticRegression(C=C_REG, max_iter=2000).fit(X.values, y)
    return m, list(X.columns)


def check(df, comps, seed=11):
    g = df.gid.unique()
    rng = np.random.default_rng(seed)
    fold = dict(zip(g, rng.integers(0, 5, len(g))))
    f = df.gid.map(fold).values
    p_full, p_dist = np.zeros(len(df)), np.zeros(len(df))
    y = df.made.astype(int).values
    for k in range(5):
        tr, te = f != k, f == k
        if te.sum() == 0 or tr.sum() == 0:
            continue
        Xf, Xd = features(df, True, comps), features(df, False)
        mf = LogisticRegression(C=C_REG, max_iter=2000).fit(Xf.values[tr], y[tr])
        md = LogisticRegression(C=C_REG, max_iter=2000).fit(Xd.values[tr], y[tr])
        p_full[te] = mf.predict_proba(Xf.values[te])[:, 1]
        p_dist[te] = md.predict_proba(Xd.values[te])[:, 1]
    q = pd.qcut(p_full, 10, labels=False, duplicates="drop")
    cal = [{"decile": int(i), "pred": round(float(p_full[q == i].mean()) * 100, 1), "actual": round(float(y[q == i].mean()) * 100, 1),
            "n": int((q == i).sum())} for i in sorted(set(q))]
    worst = max(abs(c["pred"] - c["actual"]) for c in cal)
    return {"n": int(len(df)), "logloss_full": round(float(log_loss(y, p_full)), 5), "logloss_distance": round(float(log_loss(y, p_dist)), 5),
            "beats_distance": bool(log_loss(y, p_full) < log_loss(y, p_dist)), "calibration": cal,
            "worst_decile_gap": round(worst, 2), "calibrated": worst <= 2.0}


def published_pairs():
    return [(l["key"], lbl) for l in L.published() for lbl in L.season_labels(l["key"]) if L.tier(l["key"], lbl, "pbp") == "full"]


def build(pairs=None):
    pairs = pairs or published_pairs()
    df = shots_frame(pairs)
    os.makedirs(OUT, exist_ok=True)
    rep, models = {}, {}
    for e, d in df.groupby("era"):
        comps = sorted(d.league.unique())
        rep[e] = check(d, comps)
        m, cols = fit_era(d, comps)
        models[e] = {"coef": m.coef_[0].tolist(), "intercept": float(m.intercept_[0]), "cols": cols, "comps": comps}
    with open(os.path.join(OUT, "model.json"), "w") as f:
        json.dump(models, f)
    with open(os.path.join(OUT, "report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    return models, rep


def load_model():
    p = os.path.join(OUT, "model.json")
    return json.load(open(p)) if os.path.exists(p) else None


def predict(shots_df, model):
    """xFG per located shot (np.nan where unlocated or no model for the era)."""
    out = np.full(len(shots_df), np.nan)
    if model is None or shots_df.empty:
        return out
    for e, m in model.items():
        sel = (shots_df.era == e).values & shots_df.x.notna().values
        if not sel.any():
            continue
        X = features(shots_df[sel], True, m["comps"])[m["cols"]].values
        z = X @ np.array(m["coef"]) + m["intercept"]
        out[sel] = 1 / (1 + np.exp(-z))
    return out


def shotmaking(league, lbl, model, gt=False):
    """{eid: (FG% - xFG%) in points, located FGA} for a league-season; garbage-time shots only with gt."""
    df = shots_frame([(league, lbl)])
    if df.empty or model is None:
        return {}
    rows = A.load(league, lbl, "rows")
    if rows:                          # the games his other rates come from, as player_table() has it
        his = {(r["eid"], r["gid"]) for r in rows if r["min"] is not None}
        df = df[[k in his for k in zip(df.eid, df.gid)]]
    if not gt:
        df = df[~df.garbage.astype(bool)]
    df["xfg"] = predict(df, model)
    g = df[df.xfg.notna()].groupby("eid").agg(fg=("made", "mean"), x=("xfg", "mean"), n=("made", "size"))
    return {e: (round(float((r.fg - r.x) * 100), 2), int(r.n)) for e, r in g.iterrows()}


if __name__ == "__main__":
    models, rep = build()
    for e, r in rep.items():
        print(e, {k: v for k, v in r.items() if k != "calibration"})
        print("  ", [(c["pred"], c["actual"]) for c in r["calibration"]])
