import gzip, json, os, glob, numpy as np, pandas as pd, collections
D = "public/bcs/data"; RAW = os.path.expanduser("~/Basketball-Savant/espn-cache")
rows = []
for f in sorted(os.listdir(f"{D}/stints")):
    s = f[:7]
    d = json.load(gzip.open(f"{D}/stints/{f}")); st = pd.DataFrame(d["rows"], columns=d["columns"]); st["gid"] = st.gid.astype(str)
    g = json.load(gzip.open(f"{D}/games/{f}")); gm = pd.DataFrame(g["rows"], columns=g["columns"]); gm["gid"] = gm.gid.astype(str)
    rs = set(gm.loc[gm.type == "RS", "gid"]); have = set(st.gid)
    raw = len(glob.glob(f"{RAW}/{s}/games/*.json.gz"))
    srs = st[st.gid.isin(rs)]
    pl = set(x for c in ("home5","away5") for v in srs[c] for x in v)
    neutral = gm.loc[(gm.type=="RS") & (gm.neutral==True), "gid"].nunique() if "neutral" in gm else -1
    rows.append(dict(season=s, rs_games=len(rs), rs_without_stints=len(rs - have), raw_files=raw, rs_stints=len(srs), rs_rows=int((srs.poss_home>0).sum()+(srs.poss_away>0).sum()), players=len(pl), neutral=neutral,
                     garbage_games=int(gm.loc[gm.type=="RS"].drop_duplicates("gid").garbage.sum())))
print(pd.DataFrame(rows).to_string(index=False))
# 3PA in the raw feed: 2002-03 and 2021-22
for s in ["2002-03", "2021-22"]:
    c = collections.Counter()
    for p in sorted(glob.glob(f"{RAW}/{s}/games/*.json.gz"))[:40]:
        gg = json.load(gzip.open(p))
        for pl in gg["plays"]:
            if pl["shooting"] and pl.get("tid") not in ("97","98","99","100","101","102","103","104","105","106","107","108","157","165","166"):
                t = (pl["text"] or "").lower()
                c["fg"] += 1; c["pts_att3"] += pl["pts_att"] == 3; c["text_three"] += "three point" in t; c["xy"] += pl.get("x") not in (None, -214748340)
                c["made_value3"] += bool(pl["scoring"]) and pl["value"] == 3
                if "three" in t and "three point" not in t: c["other_three_text"] += 1; ex = t
    print(s, dict(c), ex if c["other_three_text"] else "")
