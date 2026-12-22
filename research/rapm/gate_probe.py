import gzip, json, os, sys, hashlib, numpy as np, pandas as pd
sys.path.insert(0, "pipeline/basketball/coaching"); import teams as TM
CACHE = os.path.expanduser("~/Basketball-Savant/cache"); OUT = os.path.expanduser("~/Basketball-Savant/out/rapm/stints")
def log(season):
    k = hashlib.md5(("LeagueGameLog" + json.dumps(dict(season=season, season_type_all_star="Regular Season", player_or_team_abbreviation="T"), sort_keys=True) + "#f0").encode()).hexdigest()
    df = pd.read_json(os.path.join(CACHE, k + ".json"))
    return {(str(r.GAME_DATE)[:10], TM.FRANCHISES.get(int(r.TEAM_ID)) or TM.franchise(r.TEAM_ABBREVIATION)): int(r.PTS) for r in df.itertuples()}
res = []
for f in sorted(os.listdir(OUT)):
    s = f[:7]; L = log(s); d = json.load(gzip.open(os.path.join(OUT, f)))
    ratio, fin_bad, nolog = [], 0, 0
    for g in d["games"]:
        c = g["check"]; ok = True
        for i, t in enumerate((g["home"], g["away"])):
            fr = TM.franchise(t) or t
            nb = None
            for dd in (0, 1, -1):
                day = (pd.Timestamp(g["date"]) + pd.Timedelta(days=dd)).strftime("%Y-%m-%d")
                if (day, fr) in L: nb = L[(day, fr)]; break
            if nb is None: nolog += 1; continue
            if c["final"][i] != nb: ok = False
            if c["box_poss"][i] > 0: ratio.append(c["poss"][i] / c["box_poss"][i])
        fin_bad += not ok
    r = np.array(ratio)
    res.append(dict(season=s, games=len(d["games"]), final_ne_nba=fin_bad, no_log=nolog, ratio_med=round(float(np.median(r)), 3), p05=round(float(np.percentile(r, 5)), 3), under_093=int((r < 0.93).sum())))
print(pd.DataFrame(res).to_string(index=False))

print("\n--- size of final-score misses, and the 120 s no-play gap")
for s in ["2002-03", "2003-04", "2004-05", "2005-06", "2006-07", "2015-16"]:
    L = log(s); d = json.load(gzip.open(os.path.join(OUT, f"{s}.json.gz"))); off = []; gap = 0; both = 0
    for g in d["games"]:
        c = g["check"]; m = 0
        for i, t in enumerate((g["home"], g["away"])):
            fr = TM.franchise(t) or t
            nb = next((L[k] for dd in (0, 1, -1) for k in [((pd.Timestamp(g["date"]) + pd.Timedelta(days=dd)).strftime("%Y-%m-%d"), fr)] if k in L), None)
            if nb is not None: m += abs(c["final"][i] - nb)
        g120 = (c.get("gap_max") or 0) > 120
        gap += g120
        if m: off.append(m)
        both += bool(m) or g120
    o = np.array(off)
    print(s, "misses", len(o), "1-2 pts", int((o <= 2).sum()), "3-9", int(((o > 2) & (o < 10)).sum()), "10+", int((o >= 10).sum()), "| gap>120s", gap, "| fail either", both, "kept", len(d["games"]) - both)
