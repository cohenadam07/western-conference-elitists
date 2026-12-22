import gzip, json, os, sys, numpy as np, pandas as pd
D = "public/bcs/data"
out = []
for f in sorted(os.listdir(f"{D}/stints")):
    s = f[:7]
    d = json.load(gzip.open(f"{D}/stints/{f}"))
    st = pd.DataFrame(d["rows"], columns=d["columns"])
    g = json.load(gzip.open(f"{D}/games/{f}"))
    gm = pd.DataFrame(g["rows"], columns=g["columns"])
    full5 = st.home5.map(len).eq(5) & st.away5.map(len).eq(5)
    by = st.groupby("gid").agg(ph=("pts_home","sum"), pa=("pts_away","sum"), qh=("poss_home","sum"), qa=("poss_away","sum"), maxp=("period","max"), sec=("seconds","sum"))
    out.append(dict(season=s, games_tbl=gm.gid.nunique(), games_st=st.gid.nunique(), stints=len(st), poss=int(st.poss_home.sum()+st.poss_away.sum()),
        pct_not5=round(100*(~full5).mean(),3), zero_poss_pts=int(((st.poss_home+st.poss_away)==0).sum()), zero_poss_pts_pts=int(st.loc[(st.poss_home+st.poss_away)==0, ["pts_home","pts_away"]].sum().sum()),
        ot_games=int((by.maxp>4).sum()), sec_per_game=round(by.sec.mean(),1), poss_diff_mean=round(float((by.qh-by.qa).abs().mean()),2), through=d.get("through")))
    if s == "2025-26": print(gm.columns.tolist()); print(st.head(2).T)
print(pd.DataFrame(out).to_string(index=False))
