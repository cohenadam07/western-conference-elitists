"""Spread of season RAPM by season, as fit and with each game's possessions scaled to the NBA's count."""
import sys
import numpy as np
import pandas as pd
sys.path.insert(0, "pipeline/basketball"); sys.path.insert(0, "pipeline/basketball/coaching"); sys.path.insert(0, "research/rapm")
import rapm as RP  # noqa: E402
MIN = 1500   # average of offensive and defensive possessions: a rotation player


def spread(T):
    T = T.assign(poss=(T.poss_o + T.poss_d) / 2)
    q = T[T.poss >= MIN]
    return dict(n=len(q), sd=round(float(q.rapm.std()), 2), sd_o=round(float(q.o.std()), 2), sd_d=round(float(q.d.std()), 2),
                top10=round(float(q.rapm.nlargest(10).mean()), 2), wsd_all=round(float(np.sqrt(np.average((T.rapm - np.average(T.rapm, weights=T.poss)) ** 2, weights=T.poss))), 2))


def main():
    import module2_checks as M2
    rows, keep = [], {}
    for y in range(2003, 2026):
        s = f"{y}-{str(y + 1)[2:]}"
        for scaled in (False, True):
            D, F, info = RP.season_fit(s, scale_poss=scaled, log=lambda *a: None)
            T = RP.players_table(D, F)
            r = dict(season=s, scaled=scaled, lam_o=info["lam_o"], lam_d=info["lam_d"], mu=round(F["mu"], 1), **spread(T))
            rows.append(r)
            print(r, flush=True)
            if s == "2005-06":
                nm = M2.names(s)
                T["name"] = [nm.get(str(i), str(i)) for i in T.index]
                T["poss"] = (T.poss_o + T.poss_d) / 2
                keep[scaled] = T
    pd.DataFrame(rows).to_csv("research/rapm/spread.csv", index=False)
    for sc, T in keep.items():
        print(f"\n2005-06 top 15, scaled={sc}\n" + T.sort_values("rapm", ascending=False).head(15)[["name", "rapm", "o", "d", "poss"]].round(2).to_string(index=False))


if __name__ == "__main__":
    main()
