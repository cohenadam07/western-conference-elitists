"""Idea 3: can you count on him? Is a steady player a real trait beyond his rate, minutes and role?
Spread = how far his game scores land from what his minutes and level predict. Tests: odd vs even games, and this season vs next."""
import numpy as np, pandas as pd, json
W='/tmp/w/gw/'; B=pd.read_parquet(W+'scored.parquet'); pl=pd.read_parquet(W+'pl.parquet')[['season','id','pos','prtg']].rename(columns={'id':'player_id'})
B=B[B.season<'2026-27'].sort_values(['season','player_id','date','gid'],kind='stable').merge(pl,on=['season','player_id'],how='left')
B['ast_']=B.ast; B['use']=B.fga+.44*B.fta+B.tov
g=B.groupby(['season','player_id']); B['n']=g.gs.transform('size'); B['mm']=g['min'].transform('mean'); B=B[(B.n>=20)&(B.mm>=20)].copy()
g=B.groupby(['season','player_id']); B['i']=g.cumcount(); B['above']=(B.gs>0).astype(float)
yr={s:i for i,s in enumerate(sorted(B.season.unique()))}
def spread(v,D): return D.groupby(['season','player_id'])[v].std()
def level(D): 
    a=D.groupby(['season','player_id']).agg(gs=('gs','mean'),m=('min','mean'),msd=('min','std'),pts=('pts','mean'),f3=('fg3a','mean'),use=('use','mean'),ast=('ast','mean'),blk=('blk','mean'),stl=('stl','mean'),reb=('reb','mean'),fta=('fta','mean'),fga=('fga','mean'),ab=('above','mean'),sd=('gs','std'),sdp=('pts','std'),lo=('gs',lambda x:x.quantile(.2)),hi=('gs',lambda x:x.quantile(.8)))
    a['ts']=D.groupby(['season','player_id']).pts.sum()/(2*D.groupby(['season','player_id']).fga.sum()+.95*D.groupby(['season','player_id']).fta.sum()); return a
O,E,A=level(B[B.i%2==0]),level(B[B.i%2==1]),level(B)
XV=['gs','m','msd','pts','f3','fga','fta','ast','blk','stl','reb','ts']
def resid(D,y,X=XV):  # what level, minutes, minutes swings and shot diet predict for the spread, with squares
    d=D[X].astype(float); Z=(d-d.mean())/d.std(); Z=np.c_[np.ones(len(Z)),Z,Z**2]; v=D[y].values.astype(float); c=np.linalg.lstsq(Z,v,rcond=None)[0]; e=v-Z@c; return pd.Series(e,index=D.index),1-e.var()/v.var()
def ci(a,b,n=500):
    rng=np.random.default_rng(0); x=np.c_[a,b]; z=[np.corrcoef(x[rng.integers(0,len(x),len(x))].T)[0,1] for _ in range(n)]; return np.percentile(z,[2.5,97.5]).round(3).tolist()
def sb(r): return 2*r/(1+r)
N=A.reset_index(); N['y']=N.season.map(yr)
def nextyr(s): 
    d=s.rename('v').reset_index(); d['y']=d.season.map({k:int(k[:4]) for k in yr}); e=d.copy(); e['y']-=1; m=d.merge(e,on=['player_id','y']); return m.v_x.values,m.v_y.values
print('player-seasons',len(A))
for y in ['sd','sdp','lo','hi','ab']:
    a,b=O[y].align(E[y],join='inner'); print(y,'raw split-half r %.3f'%a.corr(b),'next season r %.3f n=%d'%(np.corrcoef(*nextyr(A[y]))[0,1],len(nextyr(A[y])[0])),end=' | ')
    ra,r2=resid(O,y); rb,_=resid(E,y); rr,r2a=resid(A,y); u,v=nextyr(rr); print('explained by level+role R2 %.2f'%r2a,'| left over: split-half %.3f %s, next season %.3f %s'%(ra.corr(rb),ci(ra,rb),np.corrcoef(u,v)[0,1],ci(u,v)))
# simple controls only: level and minutes
for y in ['sd','lo']:
    X=['gs','m','msd']; ra,_=resid(O,y,X); rb,_=resid(E,y,X); rr,r=resid(A,y,X); u,v=nextyr(rr); print(y,'level+minutes only R2 %.2f: split %.3f next %.3f'%(r,ra.corr(rb),np.corrcoef(u,v)[0,1]))
sdr=np.sqrt(np.cov(*[x.align(y,join='inner')[0] if k==0 else x.align(y,join='inner')[1] for k,(x,y) in enumerate([(resid(O,'sd')[0],resid(E,'sd')[0])]*2)])[0,1]); print('real spread among players of the same kind: sd %.2f points around an average game-to-game swing of %.2f'%(sdr,A.sd.mean()))
c=A[['sd']+XV].corr().sd.round(2); print('what goes with a bigger swing',c.to_dict())
