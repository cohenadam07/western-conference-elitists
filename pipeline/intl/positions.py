"""positions.py — guard, wing, big. §7C. CBB's method (pipeline/college/positions.py), ported:

    est   = BPM 2.0's position estimate, clamped 1-5:
            2.130 + 8.668 TRB% - 2.486 STL% + 0.992 PF% - 3.536 AST% + 1.667 BLK%   (shares, 0-1)
    score = 0.5 box + 0.3 height + 0.2 listed, each in standard deviations; a low-minute player's box
            part leans on height by possessions / (possessions + 300)
    rule  a Forward or Center 2.03 m or taller who rebounds like a center (the median TRB% of
          qualified listed Centers) is a big

The engine lists Guard / Forward / Center. Cut points are solved so the qualified shares match NBA
Savant's (public/savant-current.json), the rule's bigs included, so "wing" means the same on every
WCE product. The spec's team normalization (each roster averaging 3.0) is measured both ways in
`buckets()` and the better agreement with the listings is kept; the report records both.

One fit per league over all its seasons (the scales and cuts), applied to every season. Next Gen
tournament years without listed positions (2002-03 to 2014-15) lean on box and height alone.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intl import aggregate as A  # noqa: E402
from intl import identity as ID  # noqa: E402
from intl import leagues as L  # noqa: E402
from intl import season as SZ  # noqa: E402

SITE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "public")
WEIGHTS = {"box": 0.5, "height": 0.3, "listed": 0.2}
LISTED = {"Guard": -1.0, "Forward": 0.6, "Center": 1.5}
BIG_MIN_HT = 203
QUAL_POSS = 300
QUAL_POSS_SHORT = 60   # youth tournaments are 4-6 games: 300 possessions left 2 Next Gen players to fit on
OUT = os.path.join(SZ.OUT, "positions")


# The NBA's Guard, Wing and Big shares when the EuroLeague and EuroCup were cut (positions/euroleague-report.json,
# shares_target). NBA Savant has since split Big into Forward and Center, so its file can no longer say what share is
# Big; every league here is cut with the same shares until this page's own positions change.
SHARES = {"Guard": 0.40041928721174, "Wing": 0.3480083857442348, "Big": 0.25157232704402516}


def nba_shares():
    d = json.load(open(os.path.join(SITE, "savant-current.json")))
    pl = d["data"][d["seasons"][0]]["players"]
    from collections import Counter
    c = Counter(p.get("pos") for p in pl if p.get("pos") in SHARES)
    if set(c) != set(SHARES):
        return dict(SHARES)
    n = sum(c.values())
    return {k: v / n for k, v in c.items()}


def frame(league, lbl, people):
    df = A.frame(league, lbl)
    if df is None or df.empty:
        return None
    t, r = A.player_table(league, lbl, df=df)
    trb = 100 * (t.oreb + t.dreb) / (t.orbd + t.drbd).replace(0, np.nan)
    pf = t.pf / t.dposs.replace(0, np.nan)
    est = (2.130 + 8.668 * trb / 100 - 2.486 * r.stl_pct.fillna(0) / 100 + 0.992 * pf.fillna(0.2)
           - 3.536 * r.ast_pct.fillna(0) / 100 + 1.667 * r.blk_pct.fillna(0) / 100)
    out = pd.DataFrame({"est_raw": est.clip(1, 5), "trb": trb, "poss": t.poss})
    main = df.groupby(["eid", "team"])["min"].sum().reset_index().sort_values("min", ascending=False).drop_duplicates("eid").set_index("eid")
    out["team"] = main.team.reindex(out.index)
    key = f"{league}/{lbl}"
    out["ht"] = [(people.get(ID.wid_for(league, e)) or {}).get("ht") for e in out.index]
    out["listed"] = [((people.get(ID.wid_for(league, e)) or {}).get("seasons", {}).get(key) or {}).get("pos") for e in out.index]
    out["name"] = [(people.get(ID.wid_for(league, e)) or {}).get("name") for e in out.index]
    out["season"] = lbl
    out["ht"] = pd.to_numeric(out.ht, errors="coerce")
    return out.rename_axis("eid").reset_index()


def _team_norm(r):
    """The spec's team normalization: shift each team's minutes-weighted estimate to 3.0."""
    w = r.poss.clip(lower=1)
    m = (r.est_raw * w).groupby([r.season, r.team]).transform("sum") / w.groupby([r.season, r.team]).transform("sum")
    return (r.est_raw - m + 3.0).clip(1, 5)


def score(r, p, col="est"):
    zb = (r[col] - p["box_mean"]) / p["box_sd"]
    zh = ((r.ht - p["ht_mean"]) / p["ht_sd"]).fillna(0.0)
    zl = r.listed.map(LISTED).fillna(0.0)
    w = r.poss / (r.poss + 300.0)
    return WEIGHTS["box"] * (w * zb + (1 - w) * zh) + WEIGHTS["height"] * zh + WEIGHTS["listed"] * zl


def size_rule(r, p):
    return (r.listed.isin(["Forward", "Center"]) & (r.ht >= BIG_MIN_HT) & (r.trb >= p["trb_center"])).values


def agreement(q):
    return round(float(((q.listed == "Guard") & (q.bucket == "Guard") | (q.listed == "Center") & (q.bucket == "Big")
                        | (q.listed == "Forward") & (q.bucket != "Guard")).mean()), 4) if len(q) else None


def _solve(al, col, share, qual=QUAL_POSS):
    q = al[al.poss >= qual]
    p = {"box_mean": float(q[col].mean()), "box_sd": float(q[col].std() or 1.0), "ht_mean": float(q.ht.mean()),
         "ht_sd": float(q.ht.std() or 1.0), "trb_center": float(q[q.listed == "Center"].trb.median()) if (q.listed == "Center").any() else 99.0,
         "col": col}
    s = score(al, p, col).values
    rule = size_rule(al, p)
    m = (al.poss >= qual).values
    p["cut_guard_wing"] = float(np.quantile(s[m], share["Guard"]))
    want = share["Big"] * m.sum() - (rule & m).sum()
    rest = np.sort(s[m & ~rule])[::-1]
    p["cut_wing_big"] = float(rest[int(want)]) if 0 <= want < len(rest) else float(rest[0])
    b = np.where(s <= p["cut_guard_wing"], "Guard", np.where(s >= p["cut_wing_big"], "Big", "Wing"))
    b = np.where(rule, "Big", b)
    return p, s, b


def buckets(league, seasons, people, log=print):
    os.makedirs(OUT, exist_ok=True)
    frames = [f for f in (frame(league, s, people) for s in seasons) if f is not None]
    if not frames:
        return None
    al = pd.concat(frames, ignore_index=True)
    al["est"] = al.est_raw
    al["est_tn"] = _team_norm(al)
    share = nba_shares()
    qual = QUAL_POSS_SHORT if L.LEAGUES[league].get("minors") else QUAL_POSS
    res = {}
    for col in ("est", "est_tn"):
        p, s, b = _solve(al, col, share, qual)
        p["qual_poss"] = qual
        q = al.assign(bucket=b)[al.poss >= qual]
        res[col] = (p, s, b, agreement(q[q.listed.notna()]))
    best = max(res, key=lambda c: res[c][3] or 0)
    p, s, b, ag = res[best]
    al["score"], al["bucket"] = s, b
    q = al[al.poss >= qual]
    rep = dict(p, shares_target=share, shares=q.bucket.value_counts(normalize=True).round(4).to_dict(),
               agree=ag, agree_raw=res["est"][3], agree_team_normalized=res["est_tn"][3], chosen=best,
               listed_vs_bucket=pd.crosstab(q.listed.fillna("none"), q.bucket, normalize="index").round(3).to_dict("index"))
    last = q[q.season == seasons[-1]].copy()
    last["margin"] = np.minimum((last.score - p["cut_guard_wing"]).abs(), (last.score - p["cut_wing_big"]).abs())
    rep["borderline"] = [[r.name, r.team, r.ht, r.listed, r.bucket, round(float(r.margin), 3),
                          "Guard/Wing" if abs(r.score - p["cut_guard_wing"]) < abs(r.score - p["cut_wing_big"]) else "Wing/Big"]
                         for r in last.sort_values("margin").head(25).itertuples()]
    for x in seasons:
        k = al[al.season == x]
        with open(os.path.join(OUT, f"{league}-{x}.json"), "w") as f:
            json.dump({v.eid: [round(float(v.score), 2), v.bucket, round(float(v.est_raw), 2)] for v in k.itertuples()}, f, separators=(",", ":"))
    with open(os.path.join(OUT, f"{league}-report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    log({k: v for k, v in rep.items() if k not in ("borderline", "listed_vs_bucket")})
    return rep


def apply_cuts(league, lbl, people, log=print):
    """The nightly run: the scales, the rule and the cuts stay as the full build measured them."""
    p = json.load(open(os.path.join(OUT, f"{league}-report.json")))
    r = frame(league, lbl, people)
    if r is None:
        return
    r["est"] = r.est_raw
    if p.get("col") == "est_tn":
        r["est_tn"] = _team_norm(r)
    s = score(r, p, p.get("col", "est")).values
    b = np.where(s <= p["cut_guard_wing"], "Guard", np.where(s >= p["cut_wing_big"], "Big", "Wing"))
    b = np.where(size_rule(r, p), "Big", b)
    with open(os.path.join(OUT, f"{league}-{lbl}.json"), "w") as f:
        json.dump({v.eid: [round(float(sv), 2), bb, round(float(v.est_raw), 2)] for v, sv, bb in zip(r.itertuples(), s, b)}, f,
                  separators=(",", ":"))
    log(f"{league} {lbl}: positions for {len(r)} players from the stored cuts")


def load(league, lbl):
    p = os.path.join(OUT, f"{league}-{lbl}.json")
    return json.load(open(p)) if os.path.exists(p) else {}


if __name__ == "__main__":
    people = ID.load()
    if sys.argv[1] == "--apply":
        apply_cuts(sys.argv[2], sys.argv[3], people)
        sys.exit(0)
    lg = sys.argv[1]
    buckets(lg, sys.argv[2:], people, log=lambda m: print(str(m)[:1600]))
