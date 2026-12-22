"""Repaired RAPM stints against the NBA's own regular-season team totals, per season."""
import gzip, json, os, sys, hashlib
import pandas as pd
sys.path.insert(0, "pipeline/basketball/coaching")
import teams as TM  # noqa
from nba_api.stats.static import teams as ST
CACHE = os.path.expanduser("~/Basketball-Savant/cache")
OUT = os.path.expanduser("~/Basketball-Savant/out/rapm/stints")
AB = {t["id"]: t["abbreviation"] for t in ST.get_teams()}


def nba(season, mt):
    p = dict(season=season, season_type_all_star="Regular Season", measure_type_detailed_defense=mt, per_mode_detailed="Totals")
    k = hashlib.md5(("LeagueDashTeamStats" + json.dumps(p, sort_keys=True) + "#f0").encode()).hexdigest()
    return pd.DataFrame(json.load(open(os.path.join(CACHE, k + ".json"))))


res = []
for f in sorted(os.listdir(OUT)):
    s = f[:7]
    d = json.load(gzip.open(os.path.join(OUT, f)))
    acc = {}
    gate = dict(short=0, final_bad=0, gap120=0, neg=0, not5=0)
    for g in d["games"]:
        c = g["check"]
        gate["short"] += c["sec"] < 0.99 * c["sec_expected"]
        gate["final_bad"] += c["final"] != c["box"]
        gate["gap120"] += (c.get("gap_max") or 0) > 120
        gate["neg"] += c["neg"] > 0
        gate["not5"] += c["not5"] > 0
        for side, i5, ip, ipt, ish in ((g["home"], 3, 5, 7, 10), (g["away"], 4, 6, 8, 11)):
            t = TM.franchise(side) or side
            a = acc.setdefault(t, [0, 0, 0, 0, 0])
            for r in g["rows"]:
                a[0] += r[ip]; a[1] += r[ipt]
                for sh in r[ish]:
                    a[2] += sh[1]; a[3] += sh[3]; a[4] += sh[2]
    A = pd.DataFrame(acc, index=["poss", "pts", "fg3a", "fta", "fg3m"]).T
    adv, base = nba(s, "Advanced"), nba(s, "Base")
    n = adv.set_index("TEAM_ID")[["POSS"]].join(base.set_index("TEAM_ID")[["PTS", "FG3A", "FTA", "FG3M"]])
    n.index = [TM.franchise(AB.get(int(i))) or AB.get(int(i)) for i in n.index]
    j = n.join(A, how="inner")
    pc = lambda a, b: round(100 * (j[a].sum() / j[b].sum() - 1), 2)  # noqa
    res.append(dict(season=s, games=len(d["games"]), teams=len(j), poss=pc("poss", "POSS"), pts=pc("pts", "PTS"), fg3a=pc("fg3a", "FG3A"), fg3m=pc("fg3m", "FG3M"),
                    fta=pc("fta", "FTA"), worst_team_pts=round(float((100 * (j.pts / j.PTS - 1)).abs().max()), 2), **gate))
print(pd.DataFrame(res).to_string(index=False))
