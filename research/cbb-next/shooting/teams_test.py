"""B, step 2. Rest-of-season margins from the forecast rating frozen on three mornings, by how much shooting luck is taken out of the scores."""
import pickle,numpy as np,pandas as pd
S=['2015-16','2016-17','2017-18','2018-19','2019-20','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26']; W='/tmp/w/shooting/b/'
R={s:pickle.load(open(W+s+'.pkl','rb')) for s in S}; G=pd.concat([R[s]['games'].assign(season=s) for s in S]); V=['none','threes','fts','t30','site','t60','full']; rng=np.random.default_rng(2)
if __name__=='__main__':
    for c in ['dec','jan','feb']:
        g=G[G.cut==c]; ss=g.season.unique(); print(f'\n{c}: {len(g):,} games to come, {len(ss)} seasons')
        se={v:(g[v]-g.actual).pow(2).groupby(g.season).agg(['sum','count']) for v in V}; f=lambda v,b:np.sqrt(se[v].loc[b,'sum'].sum()/se[v].loc[b,'count'].sum())
        B=[list(rng.choice(ss,len(ss))) for _ in range(2000)]
        for v in V:
            q=[f('none',b)-f(v,b) for b in B]; q2=[f('site',b)-f(v,b) for b in B]
            print(f"  {v:7s} miss {f(v,list(ss)):.4f}  better than raw scores by {f('none',list(ss))-f(v,list(ss)):+.4f} [{np.percentile(q,2.5):+.4f},{np.percentile(q,97.5):+.4f}] {sum(f(v,[s])<f('none',[s]) for s in ss)}/{len(ss)}  than the site's by {f('site',list(ss))-f(v,list(ss)):+.4f} [{np.percentile(q2,2.5):+.4f},{np.percentile(q2,97.5):+.4f}]")
