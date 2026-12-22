"""Module 3 worked examples: the four-step breakdown for total, O and D, and a mid-season trade split by team."""
import json, os, sys
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching"); sys.path.insert(0, "research/rapm")
import rapm as RP, module2_checks as M2
EX = [("2025-26", 203999, "Jokić"), ("2025-26", 1641705, "Wembanyama"), ("2025-26", 201935, "Harden (traded)"), ("2025-26", 1630167, "Toppin (bench)"), ("2015-16", 203110, "Draymond Green")]
kind = sys.argv[1] if len(sys.argv) > 1 else "season"
fits = {}
for season, pid, label in EX:
    doc = json.load(open(os.path.join(RP.OUT, kind, f"{season}.json")))
    p = doc["players"][str(pid)]
    b = p["bd"]
    print(f"\n{label} {season} ({kind}): RAPM {p['t']:+.2f}  [90%: {p['ci_t'][0]:+.2f} to {p['ci_t'][1]:+.2f}]   O {p['o']:+.2f}  D {p['d']:+.2f}   "
          f"poss O/D {p['poss_o']}/{p['poss_d']}   penalty O/D {doc['lam_o']}/{doc['lam_d']}")
    print(f"  {'':10s}{'margin':>9s}{'-mates':>9s}{'+opps':>9s}{'-pull':>9s}{'= RAPM':>9s}   (home edge inside margin)")
    tot = [0.0] * 5
    for k, lab in (("o", "offense"), ("d", "defense")):
        x = b[k]; row = [x["margin"], x["teammates"], x["opponents"], x["pull"], p[k]]
        tot = [a + c for a, c in zip(tot, row)]
        print(f"  {lab:10s}{row[0]:+9.2f}{-row[1]:+9.2f}{row[2]:+9.2f}{-row[3]:+9.2f}{row[4]:+9.2f}   ({x['home']:+.2f})   check {row[0] - row[1] + row[2] - row[3] - row[4]:+.1e}")
    print(f"  {'total':10s}{tot[0]:+9.2f}{-tot[1]:+9.2f}{tot[2]:+9.2f}{-tot[3]:+9.2f}{tot[4]:+9.2f}")
    if "traded" in label and kind == "season":
        D, F, info = RP.season_fit(season, lam=(doc["lam_o"], doc["lam_d"]), log=lambda *a: None)
        T = RP.by_team(D, F, pid)
        for side, lam in (("o", doc["lam_o"]), ("d", doc["lam_d"])):
            Wt = sum(v[side][0] for v in T.values())
            print(f"  {side.upper()} by team (per 100 of his own possessions there; the pull is applied once, to the total):")
            for tm, v in T.items():
                W, M, Tm, Op = v[side]
                if W: print(f"     {tm}: {W:6.0f} poss  margin {M / W:+.2f}  -mates {-Tm / W:+.2f}  +opps {Op / W:+.2f}  -> raw {(M - Tm + Op) / W:+.2f}")
            num = sum(v[side][1] - v[side][2] + v[side][3] for v in T.values())
            print(f"     both: {Wt:6.0f} poss  raw {num / Wt:+.2f}, x {Wt:.0f}/({Wt:.0f}+{lam}) = {num / (Wt + lam):+.4f}  (fitted {p[side]:+.4f})")
