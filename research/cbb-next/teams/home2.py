"""Idea 3, steps 2 and 3: how big and how lasting (walk-forward), what explains it, the list. After home.py."""
import json, numpy as np, pandas as pd
from home import *
def km(a,b):
    a,b=np.radians(a),np.radians(b); h=np.sin((a[0]-b[0])/2)**2+np.cos(a[0])*np.cos(b[0])*np.sin((a[1]-b[1])/2)**2; return 3959*2*np.arcsin(np.sqrt(h))
if __name__=='__main__':
    g=load(); SS=sorted(g.season.unique()); last=SS[-1]
    # walk-forward: edges from earlier seasons only, judged on the next season's home games with that season's own ratings and home court left free (edges out)
    base={s:fit(g[g.season==s].reset_index(drop=True),1e-3) for s in SS}
    R=[]
    for s in SS[4:]:
        past=g[g.season<s].reset_index(drop=True); d=g[g.season==s].reset_index(drop=True)
        for tau in (.8,1.2,1.6,2.2):
            e=fit(past,tau)['edge']; x=(d.home.map(e).fillna(0)*(1-d.neutral)).values
            # the season's own ratings and home court fit again with the edge handed in: the miss of games left out, 5 folds
            f=np.random.default_rng(1).integers(0,5,len(d)); r0=np.zeros(len(d)); r1=r0.copy()
            for k in range(5):
                tr,te=d[f!=k].reset_index(drop=True),d[f==k]
                for z,out in ((0,r0),(1,r1)):
                    q=tr.assign(m=tr.m-z*x[f!=k]); u=fit(q,1e-3); hh=u['rat']; out[f==k]=te.m.values-z*x[f==k]-(hh.reindex(s+'|'+te.home).fillna(0).values-hh.reindex(s+'|'+te.away).fillna(0).values+u['H'].iloc[0]*(1-te.neutral.values))
            ok=d.neutral.values==0; R.append((s,tau,ok.sum(),(r0[ok]**2).sum(),(r1[ok]**2).sum(),np.polyfit(x[ok],r0[ok],1)[0]))
    R=pd.DataFrame(R,columns=['s','tau','n','a','b','slope']); R['gain']=(R.a-R.b)/R.n; print(R.pivot(index='s',columns='tau',values='gain').round(2).assign(slope12=R[R.tau==1.2].set_index('s').slope.round(2)).to_string())
    print(R.groupby('tau')[['gain','slope']].mean().round(3)); u=R[R.tau==1.2]; bs=[u.sample(len(u),replace=True,random_state=i) for i in range(2000)]; q=[(b.a.sum()-b.b.sum())/b.n.sum() for b in bs]; print('gain in squared miss, tau 1.2:',round((u.a.sum()-u.b.sum())/u.n.sum(),3),np.percentile(q,[2.5,97.5]).round(3),'on rmse',round(np.sqrt(u.a.sum()/u.n.sum()),3))
    R.to_csv('/tmp/teams/home_walk.csv',index=False)
    # recent five seasons, weighted: the list
    def table(gg,tau): 
        f=fit(gg,tau); se=[]
        for k in range(len(f['edge'])): v=np.zeros(f['A'].shape[0]); j=f['t']+f['q']+k; v[j]=1; se.append(np.sqrt(f['lu'].solve(v)[j])*10.6)
        return f,pd.DataFrame(dict(edge=f['edge'],se=se))
    f,A=table(g,1.2); A['n']=g[g.neutral==0].groupby('home').size(); name=cbb.teams('2025-26').set_index('id'); A['name']=name.name.reindex(A.index); A['conf']=name.conf.reindex(A.index)
    f2,B=table(g[g.season>='2021-22'].reset_index(drop=True),1.2); A['recent'],A['recent_se'],A['n_recent']=B.edge,B.se,g[(g.neutral==0)&(g.season>='2021-22')].groupby('home').size()
    A['avg']=f['H'].iloc[-5:-1].mean(); pl=json.load(open(cbb.REPO+'pipeline/college/team_places.json')); A['alt']=[pl[t][2] if t in pl else np.nan for t in A.index]
    c=g[(g.conf_game==1)&(g.neutral==0)]; d=[km(pl[h][:2],pl[a][:2]) if h in pl and a in pl else np.nan for h,a in zip(c.home,c.away)]; A['trip']=c.assign(d=d).groupby('home').d.mean()
    net=pd.concat([cbb.teams(s)[['id','net','tempo']] for s in SS[:-1]]).groupby('id').mean(); A['net'],A['tempo']=net.net,net.tempo
    A.to_parquet('/tmp/teams/home_teams.parquet'); z=A[A.name.notna()&(A.n>=100)].sort_values('edge',ascending=False); print(len(z)); print(z[['name','edge','se','recent','n','alt','trip','net']].head(18).round(1).to_string()); print(z[['name','edge','se','recent','n','alt']].tail(10).round(1).to_string())
    # what explains it: raw edges (wide tau) on facts about the school, weighted by games
    r=fit(g,30)['edge']; x=z.assign(raw=r.reindex(z.index)).dropna(subset=['trip','net','alt']); X=np.c_[np.ones(len(x)),x.alt,np.log1p(x.trip/100),x.net/10,(x.tempo-x.tempo.mean())/3]; w=np.sqrt(x.n/x.n.mean()).values; b,_,_,_=np.linalg.lstsq(X*w[:,None],x.raw*w,rcond=None); e=x.raw-X@b; V=np.linalg.inv((X*w[:,None]).T@(X*w[:,None]))*(e*e*w*w).sum()/(len(x)-5); print('raw edge on: const, altitude, log trip, per 10 net, per 3 tempo',b.round(2),np.sqrt(np.diag(V)).round(2),'R2',round(1-(e**2*w**2).sum()/((x.raw-np.average(x.raw,weights=w**2))**2*w**2).sum(),3)); print('trips miles',x.trip.describe().round(0).to_dict(),'altitude schools',int(x.alt.sum()))
    m=json.load(open(cbb.REPO+'pipeline/college/forecast_model.json')); q=pd.Series(m['building']).reindex(z.index); print('against the site model\'s building edges r',round(z.recent.corr(q),3),'sd',round(q.std(),2),round(z.recent.std(),2))
