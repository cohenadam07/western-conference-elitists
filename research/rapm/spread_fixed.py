import sys, pandas as pd
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching"); sys.path.insert(0, "research/rapm")
import rapm as RP
from spread import spread  # noqa
rows = []
for y in range(2003, 2026):
    s = f"{y}-{str(y + 1)[2:]}"
    for scaled in (False, True):
        D, F, info = RP.season_fit(s, lam=(2000, 3000), scale_poss=scaled, log=lambda *a: None)
        rows.append(dict(season=s, scaled=scaled, **spread(RP.players_table(D, F))))
d = pd.DataFrame(rows)
era = lambda x: "short" if (x < "2012" or x == "2015-16") else "modern"  # noqa
d["era"] = d.season.map(era)
print(d.groupby(["scaled", "era"])[["sd", "top10"]].mean().round(2).to_string())
print(d[d.season.isin(["2005-06", "2010-11", "2015-16", "2025-26"])].to_string(index=False))
