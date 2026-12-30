"""
next_shooters.py: what a man will shoot from here, threes and free throws (CBB Savant's shooters file). The study and its tests:
research/cbb-next/shooting/RESULTS.md.

His makes so far, a good part of his earlier seasons' and what a shooter like him usually makes, added up and divided by the same in
attempts. "Like him" is a line on his other shot, how often he shoots threes, his minutes, class, height and the date. The numbers
are in seed/next/shooters.json.gz (next_freeze.py): one set serves every day, as the date is in the line. Nothing is fitted here.
Games against D1 teams only. Too few tries is None, never zero.
"""
import datetime as dt

import numpy as np
import pandas as pd
from scipy.stats import beta

import next_data as D
from next_data import num

FLOOR = dict(threes=20, free_throws=15)                 # tries this season before anything is said
KEYS = ["fg3m", "fg3a", "ftm", "fta", "fga", "min"]
SHOTS = dict(threes=("fg3m", "fg3a"), free_throws=("ftm", "fta"))
HT = {"Guard": 74., "Wing": 77.5, "Forward": 79.5, "Center": 82.}
COLS = ["id", "team", "three_made", "three_tries", "three_real", "three_low", "three_high", "three_usual_for_him", "ft_made", "ft_tries", "ft_real", "ft_low", "ft_high"]


def totals(season, through=None):
    """Every man's shots against D1, and the country's."""
    g = D.logs(season)
    g = g[(g.non_d1 == 0) & (g.date <= pd.Timestamp(through))] if through else g[g.non_d1 == 0]
    k = g.groupby("player_id")
    return k[KEYS].sum().astype(float).assign(gp=k.size()), g[KEYS].sum().astype(float)


def real(season, through):
    """One row a man: for each shot his makes and tries (m_, a_), the real percentage (p_), how sure (f_) and what is usual for a man like him (u_)."""
    w, y = D.frozen("shooters"), D.year(season)
    a, lg = totals(season, through)
    who = D.players(season).set_index("id")[["team", "pos", "cls", "ht"]]
    a = a[a.index.isin(who.index)].join(who)
    now, back = {s: lg[m] / lg[t] for s, (m, t) in SHOTS.items()}, []
    for j in (1, 2, 3):                                  # his earlier seasons, moved by how the country's percentage has moved
        s = f"{y - j}-{str(y - j + 1)[2:]}"
        if s in D.SEASONS:
            old, was = totals(s)
            old = old.reindex(a.index).fillna(0.)
            for k, (m, t) in SHOTS.items():
                old[m] += old[t] * (now[k] - was[m] / was[t])
        else:
            old = pd.DataFrame(0., a.index, KEYS)
        back.append(old)
    z = lambda k, v: (v - w["scales"][k][0]) / w["scales"][k][1]                 # noqa: E731
    lately = lambda c: a[c] + .5 * back[0][c] + .25 * back[1][c]                 # noqa: E731
    cls, day = a.cls.replace("Gr", "Sr"), min(max((dt.date.fromisoformat(through) - dt.date(y, 12, 23)).days, 0), 59) / 30 - 1
    r3 = z("r3", (lately("fg3a") + 3.85) / (lately("fga") + 10))
    x = dict(z_ft=z("ft", (lately("ftm") + 15 * now["free_throws"]) / (lately("fta") + 15) - now["free_throws"]), z_r3=r3, z_r32=r3 ** 2, day=day,
             z_mpg=(np.log(a["min"] / a.gp + 1) - w["mpg"][0]) / w["mpg"][1], fr=(cls == "Fr") * 1., so=(cls == "So") * 1., jr=(cls == "Jr") * 1.,
             z_ht=z("ht", a.ht.astype(float).fillna(a.pos.map(HT)).fillna(77.)),
             z_sm=((a.fg3m + .5 * back[0].fg3m + 100 * now["threes"]) / (a.fg3a + .5 * back[0].fg3a + 100) - now["threes"]) / w["sm"])
    out = a[["team"]].copy()
    for s, (m, t) in SHOTS.items():
        c = w[s]
        usual = (now[s] + c["base"] + sum(b * x[k] for k, b in c["line"].items())).clip(.02, .98)
        add = lambda k: a[k] + c["last"] * back[0][k] + c["older"] * (back[1][k] + back[2][k])      # noqa: B023,E731
        n = add(t) + c["usual_tries"]
        out["m_" + s], out["a_" + s], out["u_" + s] = a[m], a[t], usual
        out["p_" + s] = ((add(m) + c["usual_tries"] * usual) / n).clip(.01, .99)
        out["f_" + s] = 1 / (1 / (c["sure"][0] * n) + c["sure"][1])
    return out, now


def docs(season, through):
    a, now = real(season, through)
    a = a[(a.a_threes >= FLOOR["threes"]) | (a.a_free_throws >= FLOOR["free_throws"])]
    pc, rows = lambda v: num(100 * v), []                                          # noqa: E731
    got = {s: beta.ppf([[.1], [.9]], a["p_" + s] * a["f_" + s], (1 - a["p_" + s]) * a["f_" + s]) for s in SHOTS}
    for i, r in enumerate(a.itertuples()):
        row = [r.Index, r.team]
        for s in SHOTS:
            m, t, p, u = (getattr(r, k + s) for k in ("m_", "a_", "p_", "u_"))
            said = [pc(p), pc(got[s][0, i]), pc(got[s][1, i])] + ([pc(u)] if s == "threes" else [])
            row += [int(m), int(t)] + (said if t >= FLOOR[s] else [None] * len(said))
        rows.append(row)
    rows.sort(key=lambda r: (-(r[4] or 0), r[0]))
    return {"shooters": dict(season=season, through=through, league={s: pc(v) for s, v in now.items()}, floor=FLOOR, games="against D1 teams only", cols=COLS, players=rows)}
