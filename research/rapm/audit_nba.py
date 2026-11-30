"""Stint and games-table totals against the NBA's own team-season POSS / PTS / 3PA / FTA (regular season)."""
import sys; sys.path.insert(0,"pipeline/basketball/coaching"); sys.path.insert(0,"pipeline/basketball")
import gzip, json, os, hashlib, numpy as np, pandas as pd
D = "public/bcs/data"; CACHE = os.path.expanduser("~/Basketball-Savant/cache")
def nba(season, mt):
    p = dict(season=season, season_type_all_star="Regular Season", measure_type_detailed_defense=mt, per_mode_detailed="Totals")
    k = hashlib.md5(("LeagueDashTeamStats" + json.dumps(p, sort_keys=True) + "#f0").encode()).hexdigest()
    f = os.path.join(CACHE, k + ".json")
    if not os.path.exists(f): return None
    j = json.load(open(f))
    return pd.DataFrame(j)
from nba_api.stats.static import teams as T
AB = {t["id"]: t["abbreviation"] for t in T.get_teams()}
out = []
for f in sorted(os.listdir(f"{D}/stints")):
    s = f[:7]
    adv, base = nba(s, "Advanced"), nba(s, "Base")
    if adv is None or base is None: print(s, "no NBA table"); continue
    d = json.load(gzip.open(f"{D}/stints/{f}")); st = pd.DataFrame(d["rows"], columns=d["columns"]); st["gid"] = st.gid.astype(str)
    g = json.load(gzip.open(f"{D}/games/{f}")); gm = pd.DataFrame(g["rows"], columns=g["columns"]); gm["gid"] = gm.gid.astype(str)
    rs = set(gm.loc[gm.type == "RS", "gid"])
    st = st[st.gid.isin(rs)]
    hm = st.drop_duplicates("gid").set_index("gid").home; aw = st.drop_duplicates("gid").set_index("gid").away
    st["H"] = st.home; st["A"] = st.away
    a = pd.concat([st.groupby("H")[["poss_home","pts_home","h_fg3a","h_fta"]].sum().set_axis(["poss","pts","fg3a","fta"], axis=1),
                   st.groupby("A")[["poss_away","pts_away","a_fg3a","a_fta"]].sum().set_axis(["poss","pts","fg3a","fta"], axis=1)]).groupby(level=0).sum()
    gt = gm[gm.type == "RS"].groupby("team")[["poss","pts"]].sum().add_prefix("g_")
    n = adv.set_index("TEAM_ID")[["POSS"]].join(base.set_index("TEAM_ID")[["PTS","FG3A","FTA","GP"]]); n.index = n.index.map(lambda i: AB.get(int(i)))
    j = n.join(a).join(gt)
    miss = j[j.poss.isna()].index.tolist()
    j = j.dropna()
    out.append(dict(season=s, teams=len(j), unmatched=",".join(miss), stint_poss_pct=round(100*(j.poss.sum()/j.POSS.sum()-1),2), games_poss_pct=round(100*(j.g_poss.sum()/j.POSS.sum()-1),2),
                    stint_pts_pct=round(100*(j.pts.sum()/j.PTS.sum()-1),2), games_pts_pct=round(100*(j.g_pts.sum()/j.PTS.sum()-1),2),
                    fg3a_pct=round(100*(j.fg3a.sum()/j.FG3A.sum()-1),2), fta_pct=round(100*(j.fta.sum()/j.FTA.sum()-1),2),
                    worst_team_poss=round(float((100*(j.poss/j.POSS-1)).abs().max()),1)))
print(pd.DataFrame(out).to_string(index=False))
