"""Module 4 report: reads the stored fits, m4/value.json, m4/predict_*.json and m4/halves_*.json.
    python3 research/rapm/report.py [section ...]     sections: stab next pred cover sanity value allsav
"""
import json, os, sys, unicodedata
import numpy as np
import pandas as pd

OUT = os.path.expanduser("~/Basketball-Savant/out/rapm")
M4 = os.path.join(OUT, "m4")
R3 = "rapm3_d0.5"
Z90 = 1.6448536269514722
lab = lambda y: f"{y}-{str(y + 1)[2:]}"  # noqa: E731
VAL = json.load(open(os.path.join(M4, "value.json")))


def fit(kind, s):
    f = os.path.join(OUT, kind, f"{s}.json")
    return json.load(open(f))["players"] if os.path.exists(f) else {}


def rows(s):
    return {r["id"]: r for r in VAL.get(s, {}).get("rows", [])}


def poss(p):
    return (p["poss_o"] + p["poss_d"]) / 2


def norm(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


SEASONS = [lab(y) for y in range(2003, 2026)]


def stab():
    print("== 4.1 Stability: year to year (players with 1,000+ possessions both seasons)")
    pr = []
    for s, t in zip(SEASONS, SEASONS[1:]):
        a, b, va, vb = fit("season", s), fit("season", t), rows(s), rows(t)
        for pid in set(a) & set(b):
            if poss(a[pid]) < 1000 or poss(b[pid]) < 1000 or pid not in va or pid not in vb:
                continue
            pr.append(dict(s=s, same=va[pid]["team"] == vb[pid]["team"], r0=a[pid]["t"], r1=b[pid]["t"],
                           o0=va[pid]["onoffadj"], o1=vb[pid]["onoffadj"], v0=va[pid]["rate"], v1=vb[pid]["rate"]))
    d = pd.DataFrame(pr)
    for grp, x in (("all", d), ("same team", d[d.same]), ("changed team", d[~d.same])):
        c = lambda a, b: x[[a, b]].dropna().corr().iloc[0, 1]  # noqa: E731
        n_o = len(x[["o0", "o1"]].dropna()); n_v = len(x[["v0", "v1"]].dropna())
        print(f"  {grp:13s} n={len(x):5d}  season RAPM r={c('r0', 'r1'):.3f}   luck-adj on/off r={c('o0', 'o1'):.3f} (n={n_o})   Savant value rate r={c('v0', 'v1'):.3f} (n={n_v})")
    # by era
    d["era"] = pd.cut(d.s.str[:4].astype(int), [2002, 2009, 2016, 2025], labels=["2003-10", "2010-16", "2017-25"])
    print("  season RAPM by era:", {str(k): round(g[["r0", "r1"]].corr().iloc[0, 1], 3) for k, g in d.groupby("era", observed=True)})
    print("== 3-year RAPM, non-overlapping windows (window ending s vs ending s+3; 2,000+ pooled possessions in each)")
    pr = []
    S3 = [lab(y) for y in range(2005, 2026)]
    for s in S3:
        y = int(s[:4]); t = lab(y + 3)
        if t not in S3:
            continue
        a, b, sa, sb, va, vb = fit(R3, s), fit(R3, t), fit("season", s), fit("season", t), rows(s), rows(t)
        for pid in set(a) & set(b):
            if poss(a[pid]) < 2000 or poss(b[pid]) < 2000:
                continue
            same = pid in va and pid in vb and va[pid]["team"] == vb[pid]["team"]
            pr.append(dict(same=same, r0=a[pid]["t"], r1=b[pid]["t"], s0=sa.get(pid, {}).get("t"), s1=sb.get(pid, {}).get("t")))
    d3 = pd.DataFrame(pr)
    for grp, x in (("all", d3), ("same team", d3[d3.same]), ("changed team", d3[~d3.same])):
        print(f"  {grp:13s} n={len(x):5d}  3-year RAPM r={x[['r0', 'r1']].corr().iloc[0, 1]:.3f}   (season RAPM, same end seasons 3 apart: r={x[['s0', 's1']].dropna().corr().iloc[0, 1]:.3f})")


def next_season():
    print("== 4.2b Next season, players who changed teams (1,000+ possessions both seasons): this season's number vs next season's")
    pr = []
    for s, t in zip(SEASONS, SEASONS[1:]):
        a, b, a3, va, vb = fit("season", s), fit("season", t), fit(R3, s), rows(s), rows(t)
        for pid in set(a) & set(b):
            if poss(a[pid]) < 1000 or poss(b[pid]) < 1000 or pid not in va or pid not in vb or va[pid]["team"] == vb[pid]["team"]:
                continue
            pr.append(dict(rapm=a[pid]["t"], rapm3=a3.get(pid, {}).get("t"), onoff=va[pid]["onoffadj"], rate=va[pid]["rate"], bpm=va[pid]["bpm"],
                           next_rapm=b[pid]["t"], next_onoff=vb[pid]["onoffadj"]))
    d = pd.DataFrame(pr).dropna()
    print(f"  n={len(d)} player-moves (every metric present), 2005-06 to 2025-26")
    for k in ["rapm", "rapm3", "onoff", "rate", "bpm"]:
        print(f"  {k:6s} -> next season RAPM r={d[[k, 'next_rapm']].corr().iloc[0, 1]:.3f}   -> next season luck-adj on/off r={d[[k, 'next_onoff']].corr().iloc[0, 1]:.3f}")


def pred():
    print("== 4.2 Unseen lineups: first half of each season predicts the second half's stint margins")
    P = [json.load(open(os.path.join(M4, f))) for f in sorted(os.listdir(M4)) if f.startswith("predict_")]
    if not P:
        print("  (no runs yet)"); return
    keys = list(P[0]["scores"])
    tab = pd.DataFrame([{k: p["scores"][k]["r"] for k in keys} | {"season": p["season"]} for p in P]).set_index("season")
    cov = pd.DataFrame([{k: p["scores"][k]["cover"] for k in keys} for p in P])
    print(f"  {len(P)} seasons, {sum(p['stints_h2'] for p in P):,} second-half stints, {sum(p['poss_h2'] for p in P):,} possessions")
    base = tab["season RAPM (1st half)"]
    for k in keys:
        print(f"  {k:48s} mean r {tab[k].mean():.4f}  median {tab[k].median():.4f}  beats season RAPM in {int((tab[k] > base).sum())}/{len(tab)}  rated slots {cov[k].mean():.0%}")
    print(tab.round(3).to_string())


def cover():
    print("== 4.3 Interval honesty: random halves of each season's games, at the season's penalty")
    H = [json.load(open(os.path.join(M4, f))) for f in sorted(os.listdir(M4)) if f.startswith("halves_")]
    if not H:
        print("  (no runs yet)"); return
    d = pd.concat([pd.DataFrame(h["rows"]).assign(season=h["season"]) for h in H])
    d = d[(d.pa >= 300) & (d.pb >= 300)]
    for nm, a, sa, b, sb in (("total", "a", "sa", "b", "sb"), ("offense", "ao", "sao", "bo", "sbo"), ("defense", "ad", "sad", "bd", "sbd")):
        lit = ((np.abs(d[a] - d[b]) <= Z90 * d[sb]).mean() + (np.abs(d[b] - d[a]) <= Z90 * d[sa]).mean()) / 2
        dif = (np.abs(d[a] - d[b]) <= Z90 * np.sqrt(d[sa] ** 2 + d[sb] ** 2)).mean()
        z = (d[a] - d[b]) / np.sqrt(d[sa] ** 2 + d[sb] ** 2)
        print(f"  {nm:8s} n={len(d)}  one half inside the other's 90%: {lit:.1%}   difference within its 90% band: {dif:.1%}   sd of z {z.std():.2f} (1.00 = honest)")
    d["bucket"] = pd.cut((d.pa + d.pb) / 2, [300, 800, 1500, 2500, 1e9], labels=["300-800", "800-1.5k", "1.5-2.5k", "2.5k+"])
    print("  difference coverage by possessions per half:",
          {str(k): f"{(np.abs(g.a - g.b) <= Z90 * np.sqrt(g.sa ** 2 + g.sb ** 2)).mean():.1%} (n={len(g)})" for k, g in d.groupby("bucket", observed=True)})
    big = d[(d.pa >= 1000) & (d.pb >= 1000)]
    r = big[["a", "b"]].corr().iloc[0, 1]; n = ((big.pa + big.pb) / 2).mean()
    print(f"  split-half reliability (1,000+ possessions each half): r={r:.3f} at {n:.0f} possessions per half, n={len(big)}"
          f" -> settle point k = n(1-r)/r = {n * (1 - r) / r:,.0f} possessions")


SANITY = ["Nikola Jokic", "Stephen Curry", "Draymond Green", "Rudy Gobert", "Alex Caruso", "LeBron James", "Chris Paul", "Tim Duncan",
          "Kevin Garnett", "Steve Nash", "Giannis Antetokounmpo", "Victor Wembanyama"]


def sanity():
    print("== 4.4 Sanity list: every season each qualifies (season RAPM and 3-year RAPM, per 100; percentile among qualified players)")
    for name in SANITY:
        line = []
        for s in SEASONS:
            v = rows(s)
            ids = [i for i, r in v.items() if norm(r["name"]) == norm(name)]
            if not ids:
                continue
            pid = ids[0]
            if not v[pid]["q"]:
                continue
            a, a3 = fit("season", s), fit(R3, s)
            if pid not in a:
                continue
            q = [a[i]["t"] for i, r in v.items() if r["q"] and i in a]
            pct = round(100 * np.mean(np.array(q) < a[pid]["t"]))
            line.append((s[2:4] + s[5:], a[pid]["t"], pct, a3.get(pid, {}).get("t")))
        if not line:
            print(f"  {name}: none"); continue
        ts = np.array([x[1] for x in line]); low = [f"{x[0]} {x[1]:+.1f} ({x[2]})" for x in line if x[2] < 50]
        print(f"  {name}: {len(line)} seasons, median {np.median(ts):+.1f} (pct {int(np.median([x[2] for x in line]))}), best {max(line, key=lambda x: x[1])[0]} {ts.max():+.1f}, worst {min(line, key=lambda x: x[1])[0]} {ts.min():+.1f}; below 50th: {', '.join(low) or 'none'}")
        print("     " + "  ".join(f"{x[0]}:{x[1]:+.1f}" + (f"/{x[3]:+.1f}" if x[3] is not None else "") for x in line))


def against_value():
    print("== 4.5 Against Savant value's rate (qualified players)")
    out = []
    for s in SEASONS:
        a, a3, v = fit("season", s), fit(R3, s), rows(s)
        q = [(a[i]["t"], a3.get(i, {}).get("t"), r["rate"]) for i, r in v.items() if r["q"] and i in a and r["rate"] is not None]
        x = pd.DataFrame(q, columns=["rapm", "rapm3", "rate"])
        out.append((s, len(x), x[["rapm", "rate"]].corr().iloc[0, 1], x[["rapm3", "rate"]].dropna().corr().iloc[0, 1] if x.rapm3.notna().sum() > 10 else np.nan))
    d = pd.DataFrame(out, columns=["season", "n", "season RAPM", "3-year RAPM"])
    print(f"  mean r: season RAPM {d['season RAPM'].mean():.3f}, 3-year RAPM {d['3-year RAPM'].mean():.3f}; by season:")
    print("  " + "  ".join(f"{r.season[2:]}:{r['season RAPM']:.2f}/{r['3-year RAPM']:.2f}" for _, r in d.iterrows()))
    s = "2025-26"
    a, a3, v = fit("season", s), fit(R3, s), rows(s)
    x = pd.DataFrame([dict(name=r["name"], team=r["team"], pos=r["pos"], rate=r["rate"], r3=a3[i]["t"], o3=a3[i]["o"], d3=a3[i]["d"],
                           rs=a[i]["t"], os_=a[i]["o"], ds=a[i]["d"], poss=poss(a[i]), mates=-(a[i]["bd"]["o"]["teammates"] + a[i]["bd"]["d"]["teammates"]),
                           margin=a[i]["bd"]["o"]["margin"] + a[i]["bd"]["d"]["margin"], onoff=r["onoffadj"], bpm=r["bpm"])
                      for i, r in v.items() if r["q"] and i in a3 and i in a and r["rate"] is not None])
    x["z_r"] = (x.r3 - x.r3.mean()) / x.r3.std(); x["z_v"] = (x.rate - x.rate.mean()) / x.rate.std(); x["gap"] = x.z_r - x.z_v
    cols = ["name", "team", "pos", "r3", "o3", "d3", "rs", "rate", "bpm", "onoff", "mates", "poss"]
    print(f"  2025-26, {len(x)} qualified players. RAPM (3-year) high, value low:")
    print(x.sort_values("gap", ascending=False).head(8)[cols].round(2).to_string(index=False))
    print("  value high, RAPM (3-year) low:")
    print(x.sort_values("gap").head(7)[cols].round(2).to_string(index=False))


def allsav():
    print("== 4.6 All-Savant preview (3-year RAPM x this season's possessions, same rules)")
    for s in ("2025-26", "2015-16"):
        x = VAL[s]
        print(f"  {s} ({x['rule']})")
        for i in range(2):
            print(f"    {i + 1} now:     " + ", ".join(f"{e['name']} ({e['slot'] or e['pos'][0]})" for e in x["teams"][i]))
            print(f"    {i + 1} by RAPM: " + ", ".join(f"{e['name']} ({e['slot'] or e['pos'][0]})" for e in x["preview"][i]))


if __name__ == "__main__":
    want = sys.argv[1:] or ["stab", "next", "pred", "cover", "sanity", "value", "allsav"]
    F = {"stab": stab, "next": next_season, "pred": pred, "cover": cover, "sanity": sanity, "value": against_value, "allsav": allsav}
    for w in want:
        F[w]()
        print()
