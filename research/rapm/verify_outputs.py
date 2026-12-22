"""Every stored player-season: the breakdown adds up to the stored coefficient, total = O + D,
intervals centred. Prints the worst error per folder and interval widths by sample."""
import json, os, sys
import numpy as np, pandas as pd
OUT = os.path.expanduser("~/Basketball-Savant/out/rapm")
for folder in sys.argv[1:]:
    worst, n, rows = 0.0, 0, []
    for f in sorted(os.listdir(os.path.join(OUT, folder))):
        d = json.load(open(os.path.join(OUT, folder, f)))
        for pid, p in d["players"].items():
            tot = 0.0
            for k in "od":
                b = p["bd"][k]
                if b is None:
                    continue
                e = abs(b["margin"] - b["teammates"] + b["opponents"] - b["pull"] - p[k])
                worst = max(worst, e)
                tot += b["margin"] - b["teammates"] + b["opponents"] - b["pull"]
            worst = max(worst, abs(p["t"] - p["o"] - p["d"]), abs(tot - p["t"]) if p["bd"]["o"] and p["bd"]["d"] else 0.0)
            for k in "odt":
                worst = max(worst, abs((p[f"ci_{k}"][0] + p[f"ci_{k}"][1]) / 2 - p[k]) - 5e-5)
            n += 1
            rows.append(dict(season=f[:7], poss=(p["poss_o"] + p["poss_d"]) / 2, w90=p["ci_t"][1] - p["ci_t"][0]))
    r = pd.DataFrame(rows)
    r["bucket"] = pd.cut(r.poss, [0, 500, 1500, 3000, 5000, 1e9], labels=["<500", "500-1.5k", "1.5-3k", "3-5k", "5k+"])
    print(f"{folder}: {n} player-seasons, {r.season.nunique()} seasons, worst error {worst:.1e}")
    print("   median 90% interval width on total RAPM, by possessions:", r.groupby("bucket", observed=True).w90.median().round(2).to_dict())
