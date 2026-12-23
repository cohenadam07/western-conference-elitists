# EPA allowed in coverage, from the charted line of each game, against the passing game he faced
import pandas as pd,numpy as np; from evalu import *
from common import S
W=[-.731,.503,.073,1.515,-2.933]
d=pd.read_parquet('dg.parquet'); d=d[(d.st=='REG')&(d.isdb>=1)].copy()
G={'CB':'CB','DB':'CB','FS':'S','SAF':'S','S':'S','SS':'S','LB':'LB','ILB':'LB','MLB':'LB','OLB':'LB'}; d['grp']=d.pos.map(G); d=d[d.grp.notna()]
d['tg']=d.def_targets; d['v']=W[0]*d.tg+W[1]*d.def_completions_allowed+W[2]*d.def_yards_allowed+W[3]*d.def_receiving_td_allowed+W[4]*d.def_ints
fa=pd.read_parquet('faced.parquet'); fa=fa[fa.kind=='pass']; fa['key']=fa.game_id+fa.defteam
fa['db']=1; C=['f_own','f_rec','f_line','f_sit','f_play','f_wx','f_def_people']; t=fa.groupby('key')[C+['epa_']].mean(); d=d.join(t,on=d.game_id+d.team)
d['off']=d.f_own+d.f_rec+d.f_line; d=d[d.off.notna()]
# same man, same season: does he allow more when the passing game he faces is better?
for g in('CB','S','LB'):
    for nm,num,den in(('per coverage snap','v','isdb'),('per target','v','tg'),('targets per snap','tg','isdb')):
        z=d[(d.grp==g)&(d[den]>0)].copy(); z['y']=z[num]/z[den]; n=z[den].values; k=[z.p,z.season]; q=['off','f_sit','f_play','f_wx','y']; m=z[q]-z[q].mul(n,axis=0).groupby(k).transform('sum').div(pd.Series(n,index=z.index).groupby(k).transform('sum'),axis=0)
        X=m[q[:-1]].values*np.sqrt(n)[:,None]; Y=m.y.values*np.sqrt(n); b=np.linalg.lstsq(X,Y,rcond=None)[0]; r=Y-X@b; Gm=pd.DataFrame(X*r[:,None]).groupby((z.game_id+z.team).values).sum().values; V=np.linalg.inv(X.T@X); se=np.sqrt(np.diag(V@(Gm.T@Gm)@V))
        print(g,nm,'games',len(z),' '.join('%s %.2f±%.2f'%x for x in zip(['offense faced','situation','design','weather'],b,se)))
d.to_parquet('cov.parquet')
