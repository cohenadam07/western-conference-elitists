"""B, step 1. The site's own in-season forecast rating (pipeline/college/forecast.py, imported, not changed) as it stood on three mornings of each
season, with different amounts of shooting luck taken out of each score, and what each said of every game still to come. -> /tmp/w/shooting/b/<season>.pkl"""
import sys, os, time, pickle
sys.dont_write_bytecode = True
sys.path.insert(0, '/home/user/western-conference-elitists/pipeline/college')
import numpy as np, pandas as pd, forecast as F
OUT = '/tmp/w/shooting/b/'; os.makedirs(OUT, exist_ok=True)
# (own 3s, own FTs, opponents' 3s, opponents' FTs) for both teams is the same thing as (3s, FTs) of the score, so a variant is two numbers
VAR = dict(none=(0, 0), site=(.45, .40), full=(1, 1), threes=(.45, 0), fts=(0, .40), t30=(.3, .3), t60=(.6, .6))
def mornings(T):
    y = int(T[:4]); return dict(dec=f'{y}-12-24', jan=f'{y+1}-01-21', feb=f'{y+1}-02-21')
def one(T):
    t0 = time.time(); S = F.Season(T); out = []; rat = {}
    for cut, d in mornings(T).items():
        if d > S.gm.date.max() and T != '2026-27': continue
        past, g = S.gm.date < d, S.gm[S.gm.date >= d]
        if T == '2026-27' and cut != 'dec': continue
        if T == '2026-27': d = '2026-12-29'; past, g = S.gm.date < d, S.gm[S.gm.date >= d]
        pr = S.prior(d); o = g[['gid', 'date', 'home', 'away', 'neutral', 'poss']].copy(); o['cut'] = cut; o['actual'] = g.hp - g.ap
        for k, (a, b) in VAR.items():
            F.LUCK3, F.LUCK_FT = a, b
            c = F.without_luck(S.gm, S.lg); r, lg, lt = F.rate(c[past], d, pr); rat[cut, k] = r
            if len(g):
                hp, ap, _ = F.points(r, lg, lt, g.home, g.away, g.neutral); o[k] = hp - ap
        F.LUCK3, F.LUCK_FT = .45, .40
        p = S.parts.on(d); rat[cut, 'parts'] = pd.DataFrame(np.concatenate(p, axis=1), index=list(S.parts.teams), columns=F.PART_COLS)
        out.append(o)
    pickle.dump(dict(season=T, games=pd.concat(out), rat=rat, gm=S.gm, box=S.lg.groupby(['gid', 'team'])[F.BOX].sum().reset_index()), open(OUT + T + '.pkl', 'wb'))
    print(T, len(pd.concat(out)), round(time.time() - t0), 's', flush=True)
if __name__ == '__main__':
    for T in sys.argv[1:]:
        if not os.path.exists(OUT + T + '.pkl'): one(T)
