"""Module 4, parts 1-3: the tests that decide whether RAPM ships.

    python3 research/rapm/module4.py predict 2005-06 2025-26    first half -> second half, per season  -> m4/predict_<season>.json
    python3 research/rapm/module4.py halves  2003-04 2025-26    random half of games vs the other       -> m4/halves_<season>.json
    python3 research/rapm/module4.py report                     stability + summaries of the above      -> printed

Everything reads the stored fits (out/rapm/season, out/rapm/rapm3_d0.5) and m4/value.json
(export_value.mjs: Savant value's rate, BPM, luck-adjusted on/off, teams).
"""
import hashlib, json, os, sys, time
import numpy as np
import pandas as pd

sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching")
import rapm as RP

M4 = os.path.join(RP.OUT, "m4")
DECAY = 0.5
GRID_H = [1000, 1500, 2000, 3000, 4000, 6000]
os.makedirs(M4, exist_ok=True)


def lab(y):
    return f"{y}-{str(y + 1)[2:]}"


def load_fit(kind, season):
    f = os.path.join(RP.OUT, kind, f"{season}.json")
    return json.load(open(f)) if os.path.exists(f) else None


VALUE = None


def value(season):
    global VALUE
    if VALUE is None:
        VALUE = json.load(open(os.path.join(M4, "value.json")))
    return {r["id"]: r for r in VALUE.get(season, {}).get("rows", [])}


def season_rows(season, games, weight=1.0):
    k3, kft = RP.settle_k()
    pct, lg3, lgft = RP.shooters(games, k3, kft)
    R, _ = RP.frame(games, pct, lg3, lgft, weight=weight, season=season)
    return R


def stint_margins(R):
    """Rows -> one record per stint: home five, away five, H, margin per 100 (luck-adjusted), possessions."""
    by = {}
    for r in R:
        s = by.setdefault(r[13], {})
        s[r[14]] = r
    out = []
    for sid, s in by.items():
        if 0 not in s or 1 not in s:
            continue
        h, a = s[0], s[1]
        poss = (h[4] + a[4]) / 2
        m = 100 * (h[6] / h[4] - a[6] / a[4])
        out.append((h[0], a[0], h[2], m, poss))
    return out


def onoff_from_rows(R):
    """Luck-adjusted on/off per 100 for every player, from these rows only (his team's net with him
    on the floor minus without him; traded players pooled across teams by possessions)."""
    team = {}       # team -> [for, against, poss_o, poss_d]
    on = {}         # (player, team) -> same
    for r in R:
        off_t, def_t, poss, pts = r[10], r[11], r[4], r[6]
        t = team.setdefault(off_t, [0.0, 0.0, 0.0, 0.0]); t[0] += pts; t[2] += poss
        t = team.setdefault(def_t, [0.0, 0.0, 0.0, 0.0]); t[1] += pts; t[3] += poss
        for p in r[0]:
            x = on.setdefault((p, off_t), [0.0, 0.0, 0.0, 0.0]); x[0] += pts; x[2] += poss
        for p in r[1]:
            x = on.setdefault((p, def_t), [0.0, 0.0, 0.0, 0.0]); x[1] += pts; x[3] += poss
    acc = {}
    for (p, t), x in on.items():
        T = team[t]
        if min(x[2], x[3]) < 1 or min(T[2] - x[2], T[3] - x[3]) < 50:
            continue
        on_net = 100 * (x[0] / x[2] - x[1] / x[3])
        off_net = 100 * ((T[0] - x[0]) / (T[2] - x[2]) - (T[1] - x[1]) / (T[3] - x[3]))
        w = (x[2] + x[3]) / 2
        a = acc.setdefault(p, [0.0, 0.0]); a[0] += w * (on_net - off_net); a[1] += w
    return {p: a[0] / a[1] for p, a in acc.items() if a[1] > 0}


def wcorr(x, y, w):
    mx, my = np.average(x, weights=w), np.average(y, weights=w)
    cx, cy = x - mx, y - my
    return float(np.sum(w * cx * cy) / np.sqrt(np.sum(w * cx * cx) * np.sum(w * cy * cy)))


def score(stints, rating, home):
    """Possession-weighted correlation between the stint margins and sum(home five) - sum(away five),
    home court taken out of the actual margins first. Missing players count as average (0)."""
    known = np.array([v for v in rating.values() if v is not None and np.isfinite(v)])
    mu = float(np.mean(known)) if len(known) else 0.0
    g = lambda p: (rating.get(p) - mu) if rating.get(p) is not None and np.isfinite(rating.get(p)) else 0.0  # noqa: E731
    pred = np.array([sum(g(p) for p in h) - sum(g(p) for p in a) for h, a, _, _, _ in stints])
    act = np.array([m - 2 * home * H for _, _, H, m, _ in stints])
    w = np.array([s[4] for s in stints])
    cover = np.mean([sum(1 for p in h + a if rating.get(p) is not None) / 10 for h, a, _, _, _ in stints])
    return {"r": wcorr(pred, act, w), "cover": round(float(cover), 3)}


def predict(season):
    t0 = time.time()
    y = int(season[:4])
    kept, _ = RP.gate(season, RP.load_games(season))
    dates = sorted(g["date"] for g in kept)
    cut = dates[len(dates) // 2]
    h1 = [g for g in kept if g["date"] < cut]
    h2 = [g for g in kept if g["date"] >= cut]
    R1, R2 = season_rows(season, h1), season_rows(season, h2)
    S2 = stint_margins(R2)
    # season RAPM, first half only, penalty by game-fold CV on the first half
    D1 = RP.Design(R1)
    cv = RP.cross_validate(D1, grid=GRID_H)
    lo, ld = min(cv, key=cv.get)
    F1 = RP.fit(D1, lo, ld)
    rapm1 = {p: float(F1["o"][i] + F1["d"][i]) for i, p in enumerate(D1.ids)}
    home = F1["home"]
    # 3-year: the two seasons before, decayed, plus this first half; the stored 3-year penalty
    Rw = []
    for age in (2, 1):
        s = lab(y - age)
        kg, _ = RP.gate(s, RP.load_games(s))
        Rw += season_rows(s, kg, weight=DECAY ** age)
    Rw += R1
    Dw = RP.Design(Rw)
    st = load_fit("rapm3_d0.5", season)
    Fw = RP.fit(Dw, st["lam_o"], st["lam_d"])
    rapm3 = {p: float(Fw["o"][i] + Fw["d"][i]) for i, p in enumerate(Dw.ids)}
    oo1 = onoff_from_rows(R1)
    prev, cur = value(lab(y - 1)), value(season)
    pick = lambda src, k: {int(i) if i.isdigit() else i: r[k] for i, r in src.items() if r.get(k) is not None}  # noqa: E731
    preds = {
        "season RAPM (1st half)": rapm1,
        "3-year RAPM (2 prior + 1st half)": rapm3,
        "luck-adj on/off (1st half)": oo1,
        "luck-adj on/off (last season)": pick(prev, "onoffadj"),
        "Savant value rate (last season)": pick(prev, "rate"),
        "BPM (last season)": pick(prev, "bpm"),
        "Savant value rate (this season, sees 2nd half)": pick(cur, "rate"),
        "BPM (this season, sees 2nd half)": pick(cur, "bpm"),
    }
    out = {"season": season, "games_h1": len(h1), "games_h2": len(h2), "stints_h2": len(S2),
           "poss_h2": round(sum(s[4] for s in S2)), "lam_h1": [lo, ld], "secs": None,
           "scores": {k: score(S2, v, home) for k, v in preds.items()}}
    # next season, players who changed teams: this season's numbers vs next season's RAPM
    out["secs"] = round(time.time() - t0)
    json.dump(out, open(os.path.join(M4, f"predict_{season}.json"), "w"))
    print(season, out["secs"], "s", {k: round(v["r"], 4) for k, v in out["scores"].items()}, flush=True)


def halves(season):
    """Random half of the games (by game id) vs the other half, at the season's own penalty."""
    t0 = time.time()
    kept, _ = RP.gate(season, RP.load_games(season))
    st = load_fit("season", season)
    lo, ld = st["lam_o"], st["lam_d"]
    res = []
    for half in (0, 1):
        gs = [g for g in kept if int(hashlib.md5(str(g["gid"]).encode()).hexdigest(), 16) % 2 == half]
        D = RP.Design(season_rows(season, gs))
        F = RP.fit(D, lo, ld)
        P = RP.posterior(D, F, lo, ld)
        poss = (np.asarray(D.X.tocsc()[:, :D.n].T @ D.poss).ravel() + np.asarray((-D.X.tocsc()[:, D.n:2 * D.n]).T @ D.poss).ravel()) / 2
        res.append({p: (float(F["o"][i] + F["d"][i]), float(P["se_t"][i]), float(F["o"][i]), float(P["se_o"][i]), float(F["d"][i]), float(P["se_d"][i]), float(poss[i])) for i, p in enumerate(D.ids)})
    A, B = res
    rows = [dict(id=str(p), a=A[p][0], sa=A[p][1], b=B[p][0], sb=B[p][1], ao=A[p][2], sao=A[p][3], bo=B[p][2], sbo=B[p][3],
                 ad=A[p][4], sad=A[p][5], bd=B[p][4], sbd=B[p][5], pa=A[p][6], pb=B[p][6]) for p in A if p in B]
    json.dump({"season": season, "lam": [lo, ld], "rows": rows}, open(os.path.join(M4, f"halves_{season}.json"), "w"))
    print(season, "halves", len(rows), round(time.time() - t0), "s", flush=True)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd in ("predict", "halves"):
        y0, y1 = int(sys.argv[2][:4]), int(sys.argv[3][:4])
        for y in range(y0, y1 + 1):
            s = lab(y)
            if os.path.exists(os.path.join(M4, f"{cmd}_{s}.json")):
                continue
            (predict if cmd == "predict" else halves)(s)
