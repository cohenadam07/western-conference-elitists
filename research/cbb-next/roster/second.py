"""Second way, no shared code: straight from the site's season files. Another rating forecast (a straight line by class group), another minutes rule
(a linear share, clipped and scaled to 5), no team line at all (the men are just added up), and the change judged on pairs of teams, not a regression."""
import gzip,json,numpy as np,pandas as pd,glob,os
R='/home/user/western-conference-elitists/public/cbb/'; rd=lambda p: json.load(gzip.open(R+p+'.json.gz'))
S=sorted(os.path.basename(x)[:7] for x in glob.glob(R+'s/*.json.gz')); P={}; T={}
for s in S:
    d=rd('s/'+s); p=pd.DataFrame(d['players'],columns=d['cols']); p['id']=p.id.astype(str); pr=dict(zip(p.id,pd.to_numeric(pd.Series(d['values']['prtg']['r'])))); p['team']=p.team.astype(str); p['min']=pd.to_numeric(p['min']).fillna(0); p=p[p['min']>0].drop_duplicates('id'); p['share']=5*p['min']/p.groupby('team')['min'].transform('sum'); p['prtg']=p.id.map(pr).fillna(-3); p['rank']=pd.to_numeric(p.recruit_rank); P[int(s[:4])]=p; t=pd.DataFrame(rd('teams/'+s)['teams']); T[int(s[:4])]=dict(zip(t.id.astype(str),t.net.astype(float)))
rows=[]
for y in sorted(P):
    if y-1 not in P: continue
    c=P[y][['id','name','team','cls','rank','prtg','share','min']].merge(P[y-1][['id','team','prtg','share','min','cls']],on='id',how='left',suffixes=('','0')); c['y']=y; c['old']=c.team0.notna(); c['mv']=c.old&(c.team0!=c.team); c['w']=c.min0.fillna(0)/(c.min0.fillna(0)+150); c['dest']=c.team.map(T[y-1]).fillna(-12); c['orig']=c.team0.map(T[y-1]).fillna(-12); rows.append(c)
A=pd.concat(rows,ignore_index=True); A['net']=[T[y].get(t,np.nan) for y,t in zip(A.y,A.team)]; A['lr']=np.log(700/A['rank'].clip(1,700)).fillna(0)
def X1(a): o=a.old*1.; n=1-o; fr=n*(a.cls=='Fr'); return np.column_stack([o,o*a.w*a.prtg0.fillna(0),o*(1-a.w),o*(1-a.w)*a.dest,o*(a.cls0=='Fr'),o*(a.cls0=='So'),o*a.dest,o*a.orig,n,fr,n*a.dest,n*a.lr,fr*np.maximum(a.lr-2.6,0),o*a.lr])
def X2(a,r): o=a.old*1.; n=1-o; m=a.mv*1.; g=a.assign(r=r).groupby(['y','team']); av=g.r.transform('mean'); k=g.r.transform('size'); return np.column_stack([o,n,o*a.share0.fillna(0),o*a.share0.fillna(0)**2,r-av,o*(r-av),1/k,m,m*(a.dest-a.orig),n*a.lr,g.share0.transform('sum'),o*g.share0.transform('sum')])
def share(a,q): q=np.clip(q,.02,.9); z=pd.Series(q,a.index); return (z*5/z.groupby([a.y,a.team]).transform('sum')).clip(upper=.95)
ls=lambda X,y,w: np.linalg.lstsq(X*np.sqrt(w)[:,None],y*np.sqrt(w),rcond=None)[0]
out=[];men=[]
for y in range(2016,2026):
    tr,te=A[A.y<y],A[A.y==y].copy(); b=ls(X1(tr),tr.prtg.values,tr['min'].values+1.); r=X1(tr)@b; c=ls(X2(tr,r),tr.share.values,np.ones(len(tr))); te['r']=X1(te)@b
    def add(t): return (t.r*share(t,X2(t,t.r)@c)).groupby(t.team).sum()
    full=add(te); o=pd.DataFrame(dict(full=full)); o['noarr']=add(te[~te.mv]).reindex(o.index); L=P[y-1].copy(); L=L[L.team.isin(o.index)]; have=set(zip(te.id,te.team)); L=L[[(i,t) not in have for i,t in zip(L.id,L.team)]]
    L=pd.DataFrame(dict(id=L.id,team=L.team,cls='x',cls0=L.cls,prtg0=L.prtg,share0=L.share,min0=L['min'],w=L['min']/(L['min']+150),dest=L.team.map(T[y-1]),orig=L.team.map(T[y-1]),old=True,mv=False,y=y,lr=np.log(700/L['rank'].clip(1,700)).fillna(0))); L['r']=X1(L)@b; o['withleft']=add(pd.concat([te,L],ignore_index=True)).reindex(o.index); o['net']=[T[y].get(t,np.nan) for t in o.index]; o['last']=[T[y-1].get(t,np.nan) for t in o.index]; o['y']=y; out.append(o.reset_index()); men.append(te)
Q=pd.concat(out,ignore_index=True).dropna(subset=['net']); print('men added up only: miss',round((Q.full-Q.net).abs().mean(),2),'r',round(Q.full.corr(Q.net),3),'| last season',round((Q['last']-Q.net).abs().mean(),2))
U=pd.read_pickle('/tmp/w/roster/parts_full.pkl')[['y','team','full']]; j=Q.merge(U,on=['y','team'],suffixes=('','_main')); print('against the main model: r',round(j.full.corr(j.full_main),3),'main miss on the same teams',round((j.full_main-j.net).abs().mean(),2))
g=np.random.default_rng(3)
def pairs(rest,chg):
    """same season, same rest (within 1 point): does the bigger change win by what was said?"""
    res=[]
    for y,q in Q.dropna(subset=[rest]).groupby('y'):
        q=q.sort_values(rest); a,d,n=q[rest].values,(q.full-q[rest]).values,q.net.values
        for k in (1,2,3): i=np.arange(len(q)-k); ok=np.abs(a[i+k]-a[i])<1; res.append(np.column_stack([np.full(ok.sum(),y),(d[i+k]-d[i])[ok],(n[i+k]-n[i]-(a[i+k]-a[i]))[ok]]))
    r=np.vstack(res); r[r[:,1]<0,1:]*=-1; f=lambda z:(z[:,1]@z[:,2])/(z[:,1]@z[:,1]); ys=np.unique(r[:,0]); B=[f(np.vstack([r[r[:,0]==k] for k in g.choice(ys,len(ys))])) for _ in range(500)]; big=r[r[:,1]>=2.5]; print(chg,'pairs',len(r),'slope',round(f(r),2),np.quantile(B,[.025,.975]).round(2),'| pairs 2.5+ apart: said',big[:,1].mean().round(2),'was',big[:,2].mean().round(2),'right side',(big[:,2]>0).mean().round(3),len(big))
pairs('noarr','transfers in'); pairs('withleft','men gone')
