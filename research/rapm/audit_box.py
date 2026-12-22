import gzip, json, os, numpy as np, pandas as pd
D = "public/bcs/data"
out = []
for f in sorted(os.listdir(f"{D}/stints")):
    s = f[:7]
    d = json.load(gzip.open(f"{D}/stints/{f}")); st = pd.DataFrame(d["rows"], columns=d["columns"]); st["gid"] = st.gid.astype(str)
    g = json.load(gzip.open(f"{D}/games/{f}")); gm = pd.DataFrame(g["rows"], columns=g["columns"])
    if s == "2002-03": print(gm.type.value_counts().to_dict())
    gm["gid"] = gm.gid.astype(str); h = gm[gm.home == True].set_index("gid")
    by = st.groupby("gid").agg(ph=("pts_home","sum"), pa=("pts_away","sum"), qh=("poss_home","sum"), qa=("poss_away","sum"), maxp=("period","max"), sec=("seconds","sum"))
    j = by.join(h[["pts","opp_pts","poss","opp_poss","type","ot"]], how="left")
    exp_sec = 2880 + 300 * (j.maxp - 4).clip(lower=0)
    reg = j[j.type == "RS"]
    out.append(dict(season=s, reg_games=len(reg), po_games=len(j)-len(reg), pts_mismatch=int(((j.ph != j.pts) | (j.pa != j.opp_pts)).sum()),
        pts_off_gt2=int((((j.ph-j.pts).abs() + (j.pa-j.opp_pts).abs()) > 2).sum()),
        poss_vs_box=round(float(((j.qh+j.qa)-(j.poss+j.opp_poss)).mean()),2),
        sec_short_5pct=int((j.sec < 0.95*exp_sec).sum()), sec_cov=round(100*j.sec.sum()/exp_sec.sum(),1)))
print(pd.DataFrame(out).to_string(index=False))
print(gm.type.value_counts().to_dict())

print("\n--- per team-game gap, box minus stints")
rows=[]
for f in sorted(os.listdir(f"{D}/stints")):
    s=f[:7]
    d=json.load(gzip.open(f"{D}/stints/{f}")); st=pd.DataFrame(d["rows"],columns=d["columns"]); st["gid"]=st.gid.astype(str)
    g=json.load(gzip.open(f"{D}/games/{f}")); gm=pd.DataFrame(g["rows"],columns=g["columns"]); gm["gid"]=gm.gid.astype(str)
    h=gm[gm.home==True].set_index("gid")
    by=st.groupby("gid")[["pts_home","pts_away","poss_home","poss_away","h_fta","a_fta"]].sum().join(h[["pts","opp_pts","poss","opp_poss","type"]])
    gap=(by.pts-by.pts_home); gap2=(by.opp_pts-by.pts_away)
    allg=pd.concat([gap,gap2])
    rows.append(dict(season=s, pts_gap_mean=round(allg.mean(),2), pts_gap_neg=int((allg<0).sum()), pts_gap_gt5=int((allg>5).sum()), pct_pts_missing=round(100*allg.sum()/(by.pts.sum()+by.opp_pts.sum()),2),
        poss_gap=round(float(pd.concat([by.poss-by.poss_home,by.opp_poss-by.poss_away]).mean()),2)))
print(pd.DataFrame(rows).to_string(index=False))
