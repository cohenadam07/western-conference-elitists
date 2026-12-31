"""Idea 4: does he show up in big games (top-50 opponents), on the road, in March? Does the gap repeat?
gap = his average game score in those games less his average in the rest, less what men of his level and role get. Tests: odd vs even big games in one season; season to season."""
import sys; sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
W='/tmp/w/gw/'; B=pd.read_parquet(W+'scored.parquet'); pl=pd.read_parquet(W+'pl.parquet')[['season','id','pos']].rename(columns={'id':'player_id'})
B=B[B.season<'2026-27'].sort_values(['season','player_id','date','gid'],kind='stable'); rk={(s,str(i)):r for s in cbb.SEASONS[:-1] for i,r in zip(*[cbb.teams(s)[c] for c in ('id','rank')])}
B['rk']=[rk[(a,b)] for a,b in zip(B.season,B.opponent_id)]; g=B.groupby(['season','player_id']); B=B[(g['min'].transform('mean')>=20)&(g.gs.transform('size')>=15)].copy()
B['p100']=B.gs/B.pp*100; B['use']=B.fga+.44*B.fta+B.tov; B['eff']=B.pts-B.use*1.03; B['usg']=B.use/B.pp*100
DEF={'top-50 opponent':(B.rk<=50,True),'top-25 opponent':(B.rk<=25,True),'road (true road v home)':(B.site==-1,B.site!=0),'March and April':(B.date.dt.month.isin([3,4]),True),'conference/NCAA tournament':(B.date.dt.month.isin([3,4])&(B.neutral==1),True)}
def ci(a,b,n=500):
    rng=np.random.default_rng(0); x=np.c_[a,b]; return np.percentile([np.corrcoef(x[rng.integers(0,len(x),len(x))].T)[0,1] for _ in range(n)],[2.5,97.5]).round(3).tolist()
def des(d): 
    Z=d[['lev','m','u']].astype(float); Z=(Z-Z.mean())/Z.std(); return np.c_[np.ones(len(Z)),Z,Z**2,d.season.astype('category').cat.codes*0]
def res(d,y): X=des(d)[:,:7]; c=np.linalg.lstsq(X,d[y],rcond=None)[0]; return d[y]-X@c
for name,(big,use) in DEF.items():
    D=B[use] if use is not True else B; f=big.loc[D.index]; H=D[f].copy(); L=D[~f]; k=['season','player_id']; mn=3 if 'March' in name or 'tour' in name else 5
    H['i']=H.groupby(k).cumcount()
    a=L.groupby(k).agg(o=('gs','mean'),no=('gs','size'),opts=('pts','mean'),m=('min','mean'),u=('usg','mean'),vo=('gs','var')); b=H.groupby(k).agg(b=('gs','mean'),nb=('gs','size'),bpts=('pts','mean'),vb=('gs','var'))
    h0=H[H.i%2==0].groupby(k).gs.mean().rename('h0'); h1=H[H.i%2==1].groupby(k).gs.mean().rename('h1'); d=a.join(b,how='inner').join(h0).join(h1); d=d[(d.no>=5)&(d.nb>=mn)].dropna().reset_index()
    d['lev']=d.o; d['gap']=d.b-d.o
    # expected big-game score from his other games (so a man with a lucky 'rest' is not marked down): regress big on level
    d['r']=res(d,'b'); d['r0']=res(d,'h0'); d['r1']=res(d,'h1')
    # split-half needs the level noise shared by both halves removed: use half-sample gaps v independent halves of the rest
    L2=L.copy(); L2['i']=L2.groupby(k).cumcount(); l0=L2[L2.i%2==0].groupby(k).gs.mean().rename('l0'); l1=L2[L2.i%2==1].groupby(k).gs.mean().rename('l1'); d=d.merge(l0.reset_index(),on=k).merge(l1.reset_index(),on=k)
    g0,g1=d.h0-d.l0,d.h1-d.l1; r=g0.corr(g1); 
    d['y']=d.season.str[:4].astype(int); e=d[k+['y','gap','r','nb']].copy(); e['y']-=1; m=d[k+['y','gap','r','nb']].merge(e,on=['player_id','y'],suffixes=('','2'))
    noise=(d.vb/d.nb+d.vo/d.no).mean(); real=max(np.cov(g0,g1)[0,1],0)**.5; tot=d.gap.std()
    print(f"{name}: n={len(d)} avg big games {d.nb.mean():.1f}, avg gap {d.gap.mean():.2f}, sd of gaps {tot:.2f}, luck alone {noise**.5:.2f}, real sd {real:.2f} | same season, odd v even {r:.3f} {ci(g0,g1)} | next season gap {m.gap.corr(m.gap2):.3f} {ci(m.gap,m.gap2)} n={len(m)}, beyond level and role {m.r.corr(m.r2):.3f} {ci(m.r,m.r2)}")
    if 'top-50' in name: d.to_parquet(W+'big50.parquet')
