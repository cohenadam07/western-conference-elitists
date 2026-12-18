"""B113/B114 second way: one player's on/off counted straight from the possession rows (the five
players on each side of every possession in poss.pkl), with no code shared with build.onoff_table.
Clean-lineup D1 games only, as the published stat. Prints garbage time out and in, with the
possessions on and off. Usage: python3 onoff_recount.py <season> <espn player id> <espn team id>
2026-27 Clark (5177275, team 145): -14.3 on 424 off 89 out, +6.7 on 491 off 149 in, on the Dec 14 2026 cache,
the same as build.py on that cache."""
import os, sys
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import season as SZ

season, eid, team = sys.argv[1], sys.argv[2], sys.argv[3]
base = os.path.join(SZ.OUT, season)
p = pd.read_pickle(os.path.join(base, "poss.pkl"))
G = pd.read_pickle(os.path.join(base, "games.pkl")).set_index("gid")
ok = set(G.index[(G.lineup_ok.astype(bool)) & (G.non_d1 == 0)])
p = p[p.gid.isin(ok)]
off = p[p.team.astype(str) == team]
de = p[(p.team.astype(str) != team) & p.gid.isin(set(off.gid))]
for gt in (False, True):
    o = off if gt else off[off.g == 0]
    d = de if gt else de[de.g == 0]
    on_o = o.five.apply(lambda f: eid in [str(x) for x in f])
    on_d = d.dfive.apply(lambda f: eid in [str(x) for x in f])
    on = 100 * (o.pts[on_o].sum() / on_o.sum() - d.pts[on_d].sum() / on_d.sum())
    of = 100 * (o.pts[~on_o].sum() / (~on_o).sum() - d.pts[~on_d].sum() / (~on_d).sum())
    print("garbage in " if gt else "garbage out", round(on - of, 1), "on", int(on_o.sum()), "off", int((~on_o).sum()))
