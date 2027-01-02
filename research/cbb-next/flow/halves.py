"""6. End of half, two for ones, starts of second halves."""
import base,numpy as np,pandas as pd
K={}; allw=[]
for s in ('2025-26','2026-27'):
    d=base.states(s); d=d[d.ok==1].copy(); d['net']=np.where(d.home==1,d.pts,-d.pts); g=base.games(s).set_index('gid')
    f=d[d.period==1]
    H={'last 60s of half 1':f[f.start<=60],'first 4 min of half 2':d[(d.period==2)&(d.start>960)]}
    for n,z in H.items():
        q=z.groupby('gid').net.sum().reindex(d.gid.unique()).fillna(0); G=g.loc[q.index]; a=pd.concat([pd.DataFrame({'t':G.home.values,'v':q.values,'m':G.fin.values,'d':G.date.values}),pd.DataFrame({'t':G.away.values,'v':-q.values,'m':-G.fin.values,'d':G.date.values})]).sort_values('d'); a['m']-=a.v; a['h']=a.groupby('t').cumcount()%2
        u=a.groupby('t').agg(v=('v','mean'),m=('m','mean'),n=('v','size')); u=u[u.n>=8]; X={h:a[a.h==h].groupby('t')[['v','m']].mean().loc[u.index] for h in (0,1)}; res=lambda x:x.v-np.polyval(np.polyfit(x.m,x.v,1),x.m); r=res(X[0]).corr(res(X[1])); print(s,n,'teams',len(u),'half to half',X[0].v.corr(X[1].v).round(3),'after the rest of the game',round(r,3),'+-',round(1.96/len(u)**.5,3)); K[s,n]=res(u)
    f=f.sort_values(['gid','n']); f['rest']=f[::-1].groupby('gid').net.cumsum()[::-1]*np.where(f.home==1,1,-1); f['s']=s; f['mu2']=np.where(f.home==1,f.mu,-f.mu); allw.append(f[(f.start<=90)&(f.start>0)])
for n in ('last 60s of half 1','first 4 min of half 2'):
    x=pd.concat([K['2025-26',n],K['2026-27',n]],axis=1,join='inner'); print('season to season after rest',n,x.corr().iloc[0,1].round(3),len(x))
w=pd.concat(allw); w['adj']=w.rest-np.polyval(np.polyfit(w.mu2,w.rest,1),w.mu2)+w.rest.mean()
def ci(v): return f'{v.mean():+.2f} +-{1.96*v.std()/len(v)**.5:.2f} n{len(v)}'
print('net points to the horn for the team getting the ball with t seconds left'); 
for a,b in ((0,5),(5,10),(10,20),(20,30),(30,35),(35,40),(40,45),(45,50),(50,55),(55,60),(60,70),(70,80),(80,90)): z=w[(w.start>a)&(w.start<=b)]; print('  ',a,b,ci(z.adj))
z=w[(w.start>=38)&(w.start<=55)]; q=z.end>=32
print('ball with 38-55 left: went early (possession over with 32+ left)',ci(z.adj[q]),'held',ci(z.adj[~q]),'share early',q.mean().round(3),'first possession points',z.pts[q].mean().round(3),z.pts[~q].mean().round(3))
z=z.assign(e=q.values.astype(float),t=z.team_id); a=z.groupby(['t','s']).e.agg(['mean','size']).unstack('s').dropna(); k=(a['size']>=6).all(axis=1); print('team habit of going early, season to season',a['mean'][k].corr().iloc[0,1].round(3),k.sum())
af=z.adj-z.pts; d1,d0=af[q],af[~q]; print('after that first possession, net to the horn: early',ci(d1),'held',ci(d0),'gap',round(d1.mean()-d0.mean(),3),'+-',round(1.96*(d1.var()/len(d1)+d0.var()/len(d0))**.5,3))
