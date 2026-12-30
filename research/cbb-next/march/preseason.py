"""Idea 3, closer look: the preseason poll against three ways of rating a team, and the 'top 20 in both' rule against the best rated teams."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from claims import *; import pickle
F=pd.read_pickle('/tmp/w/march/feats.pkl'); Q=F[F.inn==1].copy(); rng=np.random.default_rng(0)
# preseason top 25: wins against expectation, one ranked side only; three ratings to hold still
G=pd.concat([games(s)[games(s).postseason==1].assign(season=s) for s in YRS if s!='2010-11']); q=Q.set_index(['season','team'])
G=G[[((s,h) in q.index) and ((s,a) in q.index) for s,h,a in zip(G.season,G.home,G.away)]]
net={}
for s in YRS:
    p=f'/tmp/w/march/snap/{s}.pkl'
    if s>='2015-16': Z=pickle.load(open(p,'rb')); r=Z['snaps'][Z['sel']]; net.update({(s,t):v*r['lt']/100 for t,v in r['r'].net.items()})
c=lambda k: q[k].reindex(list(zip(G.season,G.home))).values-q[k].reindex(list(zip(G.season,G.away))).values
G['dR'],G['ds'],G['dp'],G['dm']=c('R'),np.sqrt(q.seed.reindex(list(zip(G.season,G.home))).values)-np.sqrt(q.seed.reindex(list(zip(G.season,G.away))).values),c('preseason_top25'),c('momentum')
G['dn']=[net.get((s,h),np.nan)-net.get((s,a),np.nan) for s,h,a in zip(G.season,G.home,G.away)]
def fit(g,X):
    A=g[X].values; b=np.linalg.lstsq(A,g.m,rcond=None)[0]; return b[-1]
def boot(g,X,n=2000):
    ys=g.season.unique(); d={y:g[g.season==y] for y in ys}; return np.quantile([fit(pd.concat([d[y] for y in rng.choice(ys,len(ys))]),X) for _ in range(n)],[.025,.975])
for nm,g,X in (('results rating + seed, all',G,['dR','ds']),('same, 2016 on',G[G.dn.notna()],['dR','ds']),("site's forecast rating + seed, 2016 on",G[G.dn.notna()],['dn','ds'])):
    for f in ('dp','dm'): print(nm,f,'points %.2f'%fit(g,X+[f]),boot(g,X+[f]).round(2),len(g))
o=G[(G.dp!=0)]; e=np.where(o.dp>0,1,-1); b=np.linalg.lstsq(G[['dR','ds']].values,G.m,rcond=None)[0]; ex=norm.cdf(o[['dR','ds']].values@b/11.4*e); won=(o.m*e>0); print('one preseason-ranked side:',len(o),'won',won.mean().round(3),'expected',ex.mean().round(3)); dg=ex<.5; print('  as the underdog:',dg.sum(),'won',won[dg].mean().round(3),'expected',ex[dg].mean().round(3))
# equal looking: seeds within 2 lines
sg=np.abs(q.seed.reindex(list(zip(o.season,o.home))).values-q.seed.reindex(list(zip(o.season,o.away))).values)<=2; print('  seeds within two lines:',sg.sum(),'won',won[sg].mean().round(3),'expected',ex[sg].mean().round(3))
# regular rating rank against 'top 20 in both'
t=0;n=0
for s in YRS:
    x=Q[Q.season==s]; k=int(x.both20.sum()); n+=k; t+=(x.sort_values('R',ascending=False).head(k).res=='CH').sum()
print('titles by the same number of top rated teams:',t,'with',n,'teams; both20 titles',((Q.both20==1)&(Q.res=='CH')).sum())
z=1.96; k=won[sg].sum(); n=sg.sum(); print('interval for seeds within two lines (Wilson): %.3f to %.3f'%tuple(((k/n+z*z/2/n)+s_*z*np.sqrt(k/n*(1-k/n)/n+z*z/4/n/n))/(1+z*z/n) for s_ in (-1,1)), n,'games')
# every claim again with the site's own forecast rating held still, 2016 on
g=G[G.dn.notna()].copy(); X=np.c_[g[['dn','ds']].values]; r=[]
for c_ in CLAIMS:
    v=(Q[c_]-Q.groupby('season')[c_].transform('mean')).fillna(0); sd=v.std(); m=dict(zip(zip(Q.season,Q.team),v/sd)); d=np.array([m[(s,h)]-m[(s,a)] for s,h,a in zip(g.season,g.home,g.away)]); A=np.c_[X,d]; b=np.linalg.lstsq(A,g.m,rcond=None)[0]; e=g.m-A@b; se=np.sqrt(e.var()*np.linalg.inv(A.T@A)[2,2]); r.append((c_,round(b[2],2),round(b[2]/se,2),round(2.8*se,2)))
print("site's forecast rating and seed held still, 2016 on: claim, points per SD, t, smallest effect we would usually catch\n",sorted(r,key=lambda x:-abs(x[2])))
s='2026-27'; now=pd.read_pickle('/tmp/w/march/now.pkl'); p=prog(); a=p[(p.season==s)].set_index('team').ap_pre; now['ap']=a.reindex(now.index); now['rk']=now.st.rank(ascending=False); n=allseasons
x=now[now.ap.notna()].sort_values('rk'); print('preseason ranked, rating rank now:',[(r_.name_,int(r_.ap),int(r_.rk),f'{int(r_.now_w)}-{int(r_.now_l)}',round(r_.inn,2)) for r_ in x.rename(columns={'name':'name_'}).itertuples()]); print('not ranked before, rated high now:',[(r_['name'],int(r_.rk),f'{int(r_.now_w)}-{int(r_.now_l)}',round(r_.inn,2)) for _,r_ in now[now.ap.isna()].sort_values('rk').head(10).iterrows()])
