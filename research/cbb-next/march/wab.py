"""Idea 2: wins above bubble. Tests against who got in and the seed; the list for this season (wab.json)."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from resume import *; import json
f=allseasons(); rng=np.random.default_rng(0); ys=YRS
def right(col,g): q=g[g.auto==0]; k=int(q.inn.sum()); return int(q.sort_values(col,ascending=False).head(k).inn.sum()),k
f['hR']=f.R; M={'raw wins':'w','win percentage':'wp','our rating':'R','wins above bubble':'wab'}; res={n:np.array([right(c,f[f.season==s]) for s in ys]) for n,c in M.items()}; i=rng.integers(0,len(ys),(5000,len(ys)))
for n,a in res.items(): b=a[i,0].sum(1)/a[i,1].sum(1); d=(res['wins above bubble'][i,0].sum(1)-a[i,0].sum(1))/len(ys); print(f'{n:18s} at-large right {a[:,0].sum()} of {a[:,1].sum()} = {a[:,0].sum()/a[:,1].sum():.1%} [{np.quantile(b,.025):.1%},{np.quantile(b,.975):.1%}]; WAB better by {d.mean():.1f} teams a year [{np.quantile(d,.025):.1f},{np.quantile(d,.975):.1f}]')
q=f[f.inn==1]; print('rank correlation with seed inside the field:',{n:round(float(np.mean([-x[c].corr(x.seed,method='spearman') for _,x in q.groupby('season')])),3) for n,c in M.items()})
nt=pd.concat([teams(s)[['netrank']].assign(season=s).reset_index(names='team') for s in ys if 'netrank' in teams(s)]); nt=nt[nt.netrank.notna()]; f=f.merge(nt,on=['team','season'],how='left'); print('NET rank on the site by season',nt.groupby('season').size().to_dict()); f['net_']=-f.netrank
yn=[s for s in ys if f[(f.season==s)].netrank.notna().sum()>300]
if yn: print('same seasons',yn,{n:sum(right(c,f[f.season==s])[0] for s in yn) for n,c in {**M,'NET rank on the site':'net_'}.items()},'of',sum(right('wab',f[f.season==s])[1] for s in yn))
# who wins once there: wins above bubble or the rating
G=pd.concat([games(s)[games(s).postseason==1].assign(season=s) for s in ys]); k=q.set_index(['season','team']); G=G[[((s,h) in k.index) and ((s,a) in k.index) for s,h,a in zip(G.season,G.home,G.away)]]; z=lambda c: k[c].reindex(list(zip(G.season,G.home))).values-k[c].reindex(list(zip(G.season,G.away))).values
w=(G.m.values>0); print('NCAA games won by the side with more:',{n:round(float(np.where(z(c)==0,.5,(z(c)>0)==w).mean()),3) for n,c in M.items()},len(G),'games; margin fit, points per SD: ',np.round(np.linalg.lstsq(np.c_[z('R')/k.R.std(),z('wab')/k.wab.std()],G.m,rcond=None)[0],2),'(rating, wab)')
# bubble definition
for lo,hi in ((30,40),(40,50),(45,45),(50,60)):
    r=0
    for s in ys: g=season(s,lo=lo,hi=hi); r+=right('wab',g)[0]
    print('bubble = teams',lo,'to',hi,': right',r)
# chance of an at-large bid by WAB
q=f[f.auto==0]; print('share of non-champions let in by WAB:',q.groupby(pd.cut(q.wab,[-30,-2,-1,-.5,0,.5,1,2,3,20])).inn.agg(['size','mean']).round(2).to_dict('index'))
x=q[(q.inn==0)].sort_values('wab',ascending=False).head(6); print('best left out:',[(teams(s).name.get(t),s,round(v,1)) for s,t,v in zip(x.season,x.team,x.wab)]); x=q[(q.inn==1)].sort_values('wab').head(6); print('worst let in:',[(teams(s).name.get(t),s,round(v,1)) for s,t,v in zip(x.season,x.team,x.wab)])
# second calculation: one team by hand, plain loops
s='2025-26'; g=PRE(s); R=f[f.season==s].set_index('team').R; he=f[f.season==s].he.iloc[0]; b=np.mean(sorted(R,reverse=True)[39:50]); import math
for t in ('130','12','248'):
    v=0
    for h,a,n,m in g[['home','away','neutral','m']].itertuples(index=False):
        if t in (h,a): o=a if t==h else h; e=0 if n else (he if t==h else -he); v+=((m>0)==(t==h))-.5*(1+math.erf((b-R[o]+e)/11/math.sqrt(2)))
    print(teams(s).name[t],'by hand',round(v,4),'table',round(float(f[(f.season==s)&(f.team==t)].wab.iloc[0]),4))
# this season
s='2026-27'; g=games(s); c=season_now=None
import resume as RS; RS.conf_tourneys=lambda s: {}; n=season(s,g); n['name']=n.team.map(teams(s).name); n=n.sort_values('wab',ascending=False); n['wr']=n.w.rank(ascending=False,method='min')
print(n[['name','w','l','wab','wabrk','rk','sos']].head(12).round(1).to_string()); y=n[n.l<=2].sort_values('wab').head(6); print('good record, little in it:\n',y[['name','w','l','wab','wabrk','rk','sos']].round(1).to_string()); y=n[(n.l>=3)].head(5); print('losses that hide a good season:\n',y[['name','w','l','wab','wabrk','rk','sos']].round(1).to_string())
json.dump(dict(season=s,through=str(g.date.max().date()),cols=['id','w','l','wab','wab_rank','rating_rank','avg_opp','q1w','q1l','q4l'],rows=[[a.team,int(a.w),int(a.l),round(a.wab,2),int(a.wabrk),int(a.rk),round(a.sos,1),int(a.q1w),int(a.q1l),int(a.q4l)] for a in n.itertuples()]),open('wab.json','w'),separators=(',',':'))
