"""Module 2 checks for one season: fit vs data, team totals, top and bottom 15, the CV curve."""
import gzip, json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching")
import rapm as RP  # noqa
import teams as TM  # noqa

NAMES = {}


def names(season):
    if season not in NAMES:
        with gzip.open(os.path.join(RP.SAVANT, "out", "bcs", "games", f"{season}.json.gz"), "rt") as fh:
            NAMES[season] = {k: v["name"] for k, v in json.load(fh)["players"].items()}
    return NAMES[season]


def checks(season, D, F, info, show=False):
    pred = D.X @ F["beta"]
    res = D.y - pred
    w = D.w
    out = {"season": season}
    # rows
    out["row_resid_mean"] = round(float(np.average(res, weights=w)), 4)
    out["row_resid_sd"] = round(float(np.sqrt(np.average(res ** 2, weights=w))), 2)       # per 100, at one possession's weight
    # stint margins: home minus away per 100 of the stint's possessions, actual vs predicted
    df = pd.DataFrame({"gid": D.gid, "H": [r[2] for r in D.R], "poss": D.poss, "pts": D.y * D.poss / 100, "pred": pred * D.poss / 100,
                       "off": [tuple(r[0]) for r in D.R], "dfn": [tuple(r[1]) for r in D.R], "team": [r[10] for r in D.R], "opp": [r[11] for r in D.R],
                       "sid": [r[13] for r in D.R], "side": [r[14] for r in D.R]})
    sg = np.where(df.side == 0, 1.0, -1.0)
    s = df.assign(sp=df.pts * sg, sq=df.pred * sg).groupby("sid").agg(sp=("sp", "sum"), sq=("sq", "sum"), poss=("poss", "sum"))
    am, pm, ww = 100 * s.sp / (s.poss / 2), 100 * s.sq / (s.poss / 2), s.poss / 2
    out["stints"] = len(s)
    out["stint_resid_mean"] = round(float(np.average(am - pm, weights=ww)), 3)
    out["stint_resid_sd"] = round(float(np.sqrt(np.average((am - pm) ** 2, weights=ww))), 1)
    # calibration of the lineup part (the ten men's coefficients), net of the intercept and home terms,
    # which move with the gap between the two sides' possession counts and say nothing about the men
    n = D.n
    lin = (D.X[:, :2 * n] @ F["beta"][:2 * n]) * D.poss / 100 * sg
    base = (D.X[:, 2 * n:] @ F["beta"][2 * n:]) * D.poss / 100 * sg
    s2 = pd.DataFrame({"sid": df.sid, "lin": lin, "base": base}).groupby("sid").sum().reindex(s.index)
    lp, ab = 100 * s2.lin / ww, am - 100 * s2.base / ww
    xm, ym = np.average(lp, weights=ww), np.average(ab, weights=ww)
    out["stint_slope_lineup"] = round(float(np.sum(ww * (lp - xm) * (ab - ym)) / np.sum(ww * (lp - xm) ** 2)), 3)
    # home: raw rates
    h = df[df.H == 1]; a = df[df.H == -1]
    out["home_raw_net"] = round(float(100 * (h.pts.sum() / h.poss.sum() - a.pts.sum() / a.poss.sum())), 2)
    out["home_fit_net"] = round(2 * F["home"], 2)
    # team totals: possession-weighted sum of the team's players' RAPM vs its luck-adjusted net rating
    T = RP.players_table(D, F)
    o_map, d_map = T.o.to_dict(), T.d.to_dict()
    df["o_sum"] = [sum(o_map[p] for p in f) for f in df.off]
    df["d_sum"] = [sum(d_map[p] for p in f) for f in df.dfn]
    tm_off = df.groupby("team").apply(lambda x: pd.Series({"pts": x.pts.sum(), "poss": x.poss.sum(), "o": (x.o_sum * x.poss).sum()}), include_groups=False)
    tm_def = df.groupby("opp").apply(lambda x: pd.Series({"pts": x.pts.sum(), "poss": x.poss.sum(), "d": (x.d_sum * x.poss).sum()}), include_groups=False)
    tm = tm_off.join(tm_def, rsuffix="_a")
    tm["net"] = 100 * tm.pts / tm.poss - 100 * tm.pts_a / tm.poss_a
    tm["rapm_sum"] = tm.o / tm.poss + tm.d / tm.poss_a
    sl, ic = np.polyfit(tm.rapm_sum, tm.net, 1)
    out["teams"] = len(tm)
    out["team_slope"] = round(float(sl), 3)
    out["team_r"] = round(float(np.corrcoef(tm.rapm_sum, tm.net)[0, 1]), 3)
    out["team_rapm_sd"] = round(float(tm.rapm_sum.std()), 2)
    out["team_net_sd"] = round(float(tm.net.std()), 2)
    if show:
        nm = names(season)
        T["name"] = [nm.get(str(i), str(i)) for i in T.index]
        T["poss"] = (T.poss_o + T.poss_d) / 2
        fmt = lambda x: x[["name", "rapm", "o", "d", "poss"]].round({"rapm": 2, "o": 2, "d": 2, "poss": 0}).to_string(index=False)  # noqa
        print(f"\n{season} top 15\n" + fmt(T.sort_values("rapm", ascending=False).head(15)))
        print(f"\n{season} bottom 15\n" + fmt(T.sort_values("rapm").head(15)))
    return out


if __name__ == "__main__":
    rows = []
    for s in sys.argv[1:]:
        D, F, info = RP.season_fit(s)
        RP.save(s, D, F, info)
        c = checks(s, D, F, info, show=s in ("2025-26", "2015-16"))
        c.update(kept=info["gate"]["kept"], games=info["gate"]["games"], lam_o=info["lam_o"], lam_d=info["lam_d"], lam1=info["lam_single"], not5=info["dropped_not5_poss_pct"])
        rows.append(c)
    print(pd.DataFrame(rows).to_string(index=False))
