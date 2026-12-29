"""Idea 1, step 4: the second look. (a) conference games only, facts measured within conference, shuffled within conference. (b) walk-forward for the one fact that passed. (c) March beyond the SEED."""
from roster_test import *
T=pd.read_parquet('/tmp/teams/twin_base.parquet').set_index(['season','id']).conf.to_dict()
def ingrp(g,k,n=1000,seed=3):
    d=g[(g.conf_game==1)].copy(); d['c']=[T.get(i) for i in zip(d.season,d.home)]
    Z=pd.concat([d[['season','c','home','h_'+k]].set_axis(['s','c','t','z'],axis=1),d[['season','c','away','a_'+k]].set_axis(['s','c','t','z'],axis=1)]).drop_duplicates(['s','t']).dropna().reset_index(drop=True); d=d[d['d_'+k].notna()]
    Z['z']=Z.z-Z.groupby(['s','c']).z.transform('mean'); Z['z']/=Z.z.std(); ix={t:i for i,t in enumerate(zip(Z.s,Z.t))}; h=np.array([ix[t] for t in zip(d.season,d.home)]); a=np.array([ix[t] for t in zip(d.season,d.away)])
    B=np.c_[d.p,d.hc]; Q,_=np.linalg.qr(B); y=d.m.values; ry=y-Q@(Q.T@y); z=Z.z.values; grp=[i.values for i in Z.groupby(['s','c']).groups.values()]; rng=np.random.default_rng(seed)
    f=lambda q:(lambda rx:rx@ry/(rx@rx))((q[h]-q[a])-Q@(Q.T@(q[h]-q[a]))); b=f(z); o=[]
    for _ in range(n):
        q=z.copy()
        for i in grp: q[i]=z[rng.permutation(i)]
        o.append(f(q))
    o=np.array(o); return round(b,3),round(o.std(),3),round((1+(abs(o)>=abs(b)).sum())/(n+1),3),len(d)
ga,gb=games('late','A'),games('late','B')
for k in ('ht_big','ret','exp','fr','back','star1'): print(k,'within conference: vs forecast rating',ingrp(ga,k),'| vs results only',ingrp(gb,k),flush=True)
print('walk-forward ht_big alone, vs forecast',walk(ga,['ht_big']),'| returners alone, vs results only',walk(gb,['ret']))
# seeds
g=games('ncaa','B'); sd=P.set_index(['season','team']).ncaa_seed; A2=A[A.cut=='sel'].set_index(['season','team']).srs; q=P.assign(r=[A2.get(k,np.nan) for k in zip(P.season,P.team)]).groupby('ncaa_seed').r.mean(); print('rating by seed',q.round(1).to_dict())
g['p']=[q[sd[(s,h)]]-q[sd[(s,a)]] for s,h,a in zip(g.season,g.home,g.away)]
for k in ('exp','fr','back','ret','ht','ht_big','bench','star1','gap'): print('March beyond seed',k,[round(float(v),3) for v in uni(g,k,2000)])
