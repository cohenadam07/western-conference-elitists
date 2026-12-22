# linemen: EPA lost to pressure, and line yards, on their snaps: plain; less the quarterback/runner and defense; less the other linemen
import pandas as pd,numpy as np,scipy.sparse as sp; from scipy.sparse.linalg import cg; from evalu import *; from common import S
pl=pd.read_parquet('plays.parquet'); pl=pl[(pl.season_type=='REG')&(pl.season<2026)].reset_index(drop=True); pr=pl.was_pressure.astype(str).str.lower().isin(['true','1','1.0'])
ros=pd.read_csv('/tmp/w/pr/players.csv',low_memory=False).drop_duplicates('gsis_id').set_index('gsis_id').position
pl['press']=np.where(pl.sack==1,1.63,np.where(pl.qb_hit==1,.40,np.where(pr,.16,0))); yd=pl.yards_gained.clip(-10,15).fillna(0); pl['ly']=np.where(yd<0,1.25*yd,np.where(yd<=4,yd,np.where(yd<=10,4+.5*(yd-4),7)))
def oh(k): z,ix=np.unique(k.astype(str),return_inverse=True); return sp.csr_matrix((np.ones(len(ix)),(range(len(ix)),ix)))
for kind,col,mn in(('isdb','press',300),('isrun','ly',200)):
    a=pl[pl[kind]&pl.qb.notna()].reset_index(drop=True) if kind=='isdb' else pl[pl[kind]].reset_index(drop=True); s=a.season.astype(str); a['y']=a[col]-a.groupby('season')[col].transform('mean'); v=a.y.var(); dd=a.down.fillna(0).astype(int).astype(str)+'_'+pd.cut(a.ydstogo,[0,1,2,3,6,9,10,15,99],labels=False).astype(str)
    if kind=='isdb': M=[(oh(dd),.3),(oh(a.qb),.1),(oh(a.qb+s),.07),(oh(a.defteam+s),.07)]
    else: M=[(oh(dd),1.),(oh(a.defteam+s),.25)]
    team=oh(a.posteam+s); Xs=[m for m,_ in M]+[team]; X=sp.hstack(Xs).tocsr(); pen=np.concatenate([np.full(m.shape[1],v/f**2) for m,f in M]+[np.full(team.shape[1],v/(.06 if kind=='isdb' else .2)**2)]); b=cg(X.T@X+sp.diags(pen),X.T@a.y.values,rtol=1e-6)[0]; k=X.shape[1]-team.shape[1]; a['e1']=a.y-X[:,:k]@b[:k]; a['e1']-=a.groupby('season').e1.transform('mean')
    T=[];HV=[]
    for y in range(2018,2026):
        q=a[a.season==y].reset_index(drop=True); q['row']=q.index; f=pd.read_parquet(f'onf_{y}.parquet'); f=f[(f.g=='OL')].merge(q[['game_id','play_id','row']],on=['game_id','play_id']); p,ix=np.unique(f.p.values.astype(str),return_inverse=True); Z=sp.csr_matrix((f.w.values,(f.row.values,ix)),shape=(len(q),len(p))); h=S.half(q.game_id); tm=f.assign(t=q.posteam.values[f.row]).groupby('p').t.agg('last')
        for hh in(None,0,1):
            i=np.arange(len(q)) if hh is None else np.where(h==hh)[0]; z=Z[i]; n=np.asarray(z.sum(0)).ravel(); u=pd.DataFrame({'who':p,'season':y,'n':n,'h':hh}); u['team']=u.who.map(tm)
            for e in('y','e1'): u['plain' if e=='y' else 'adj']=np.asarray(z.T@q[e].values[i]).ravel()/np.maximum(n,1)
            for l in(300,1500,5000): u[f'r{l}']=cg(z.T@z+sp.eye(len(p))*l,z.T@q.e1.values[i],rtol=1e-6)[0]
            (T if hh is None else HV).append(u)
    T=pd.concat(T);HV=pd.concat(HV); T.to_parquet(f'ol_{col}.parquet'); t=T[T.n>=mn]; b_=t.copy(); a_=t.copy(); a_['season']+=1; m=a_.merge(b_,on=['who','season'],suffixes=('0','1')); mv=m[m.team0!=m.team1]; H=HV[HV.n>=mn/2]; H=H[H.h==0].merge(H[H.h==1],on=['who','season'],suffixes=('0','1')); mi=lambda q:np.minimum(q.n0,q.n1); print(col,'pairs',len(m),'moved',len(mv))
    rng=np.random.default_rng(0)
    for c in('plain','adj','r300','r1500','r5000'):
        bs=[w(q[c+'0'],q.adj1,mi(q)) for q in(mv.iloc[rng.integers(0,len(mv),len(mv))] for _ in range(400))]
        print('  %-6s itself next year %.3f, moved %.3f | next year adj moved %.3f (%.2f..%.2f) | halves %.3f'%(c,w(m[c+'0'],m[c+'1'],mi(m)),w(mv[c+'0'],mv[c+'1'],mi(mv)),w(mv[c+'0'],mv.adj1,mi(mv)),*np.percentile(bs,[2.5,97.5]),w(H[c+'0'],H[c+'1'],mi(H))))
    # is he worth anything apart from his line? last year's rating against how the plays go within this year's team when he is in or out
    prev=T[T.n>=mn].assign(season=lambda z:z.season+1).set_index(['who','season'])
    for c in('adj','r300','r1500'):
        num=[];
        for y in range(2019,2026):
            q=a[a.season==y].reset_index(drop=True); q['row']=q.index; f=pd.read_parquet(f'onf_{y}.parquet'); f=f[(f.g=='OL')&(f.w==1)].merge(q[['game_id','play_id','row']],on=['game_id','play_id']); f['r']=prev[c].reindex(pd.MultiIndex.from_arrays([f.p,np.full(len(f),y)])).values; f=f.fillna({'r':0}); q['x']=f.groupby('row').r.sum().reindex(q.index); q=q.dropna(subset=['x']); num.append(q[['x','e1','posteam','season','game_id']])
        q=pd.concat(num); k=q.posteam+q.season.astype(str); x=q.x-q.groupby(k).x.transform('mean'); yv=q.e1-q.groupby(k).e1.transform('mean'); bb=(x*yv).sum()/(x*x).sum(); e=yv-bb*x; se=np.sqrt((((x*e).groupby(q.game_id+q.posteam).sum())**2).sum())/(x*x).sum(); print('  %s: better lineup by last year, same team-season: slope %.2f±%.2f'%(c,bb,se))
