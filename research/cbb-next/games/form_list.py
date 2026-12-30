"""Idea 2, page file: who's heating up, with the pulled-back number -> form-2026-27.json. Also the plain check: what the hottest and coldest tenth did next."""
import numpy as np, pandas as pd, json, sys
sys.path.insert(0,'/mnt/project-files/cbb-new-analytics/games'); from lists import named
HERE='/mnt/project-files/cbb-new-analytics/games/'; NOW='2026-27'
A=named().sort_values(['season','player_id','date','gid'],kind='stable'); A['use']=A.fga+.44*A.fta+A.tov
g=A.groupby(['season','player_id']); A['i']=g.cumcount()+1; A['n']=g.gs.transform('size')
VAR={'score':'gs','min':'min','pts':'pts'}
def windows(H,t,extra=True):
    a=H[H.n>=t+(5 if extra else 0)]; k=a.groupby(['season','player_id'])
    o=a[a.i<=t-5].groupby(['season','player_id'])[['gs','min','pts','fg3m','fg3a']].sum().add_prefix('p_'); r=a[(a.i>t-5)&(a.i<=t)].groupby(['season','player_id'])[['gs','min','pts','fg3m','fg3a']].sum().add_prefix('r_')
    o=o.join(r)
    if extra: o=o.join(a[(a.i>t)&(a.i<=t+5)].groupby(['season','player_id'])[['gs','min','pts','fg3m','fg3a']].sum().add_prefix('n_'))
    for v in ['gs','min','pts']: o['p_'+v]/=t-5; o['r_'+v]/=5; 
    if extra:
        for v in ['gs','min','pts']: o['n_'+v]/=5
    return o[(o.p_min*(t-5)+o.r_min*5)/t>=10].reset_index()
H=A[A.season<NOW]; OUT={}
Wt={}
for t in range(8,27):
    d=windows(H,t); Wt[t]={}
    for v in ['gs','min','pts']:
        X=np.c_[np.ones(len(d)),d['p_'+v],d['r_'+v]]; Wt[t][v]=np.linalg.lstsq(X,d['n_'+v],rcond=None)[0].tolist()
    if t in (10,15,20,25): print(t,'share of the vote for the last 5 (if all games counted the same: %.2f):'%(5/t),{v:round(w[2]/(w[1]+w[2]),2) for v,w in Wt[t].items()},'total weight',{v:round(w[1]+w[2],2) for v,w in Wt[t].items()})
T=windows(A[(A.season>='2021-22')&(A.season<NOW)],15); print('hot/cold tenth, 2021-22 to 2025-26, after 15 games, n',len(T))
for v in ['gs','min','pts']:
    d=T['r_'+v]-T['p_'+v]; 
    for nm,m in [('hot',d>=d.quantile(.9)),('cold',d<=d.quantile(.1))]:
        x=T[m]; j=(x['n_'+v]-x['p_'+v]); s=(x['r_'+v]-x['p_'+v]); k=j.sum()/s.sum(); rng=np.random.default_rng(0); bs=[]
        for _ in range(500): i=rng.integers(0,len(x),len(x)); bs.append(j.values[i].sum()/s.values[i].sum())
        print(v,nm,'first ten %.1f, last five %.1f, next five %.1f'%(x['p_'+v].mean(),x['r_'+v].mean(),x['n_'+v].mean()),'kept %.0f%% [%.0f,%.0f]'%(100*k,100*np.percentile(bs,2.5),100*np.percentile(bs,97.5)),len(x))
x=T[(T.r_fg3a>=15)&(T.p_fg3a>=25)&(T.n_fg3a>=10)].copy(); 
for c in 'prn': x[c]=x[c+'_fg3m']/x[c+'_fg3a']
d=x.r-x.p; 
for nm,m in [('hot',d>=d.quantile(.9)),('cold',d<=d.quantile(.1))]: print('3P%',nm,x[m][['p','r','n']].mean().round(3).to_dict(),m.sum())
S=A[A.season==NOW]; rows=[]; last=S.date.max()
for t,q in S[S.n>=8].groupby('n'):
    d=windows(q,int(t),False); w=Wt[min(max(int(t),8),26)]
    for v in ['gs','min','pts']:
        a,b,c=w[v]; m=np.average(d['p_'+v]); before=None
        d['now_'+v]=a+b*d['p_'+v]+c*d['r_'+v]; d['real_'+v]=c*(d['r_'+v]-d['p_'+v])   # what his last five moved the forecast, against five at his old level
    rows.append(d.assign(t=t))
F=pd.concat(rows); lastd=S.groupby('player_id').agg(d=('date','max'),player=('player','last'),team=('team_id','last')); F=F.merge(lastd,left_on='player_id',right_index=True); F=F[(last-F.d).dt.days<=14]
print('current',len(F),str(last)[:10]); C=['player','team','t','p_gs','r_gs','real_gs','p_min','r_min','real_min','p_pts','r_pts','real_pts']
F['big']=(F.r_min>=20)
for v in ['gs','min','pts']: print(v,'UP\n',F[F.big].nlargest(8,'real_'+v)[C].round(1).to_string(index=False),'\nDOWN\n',F[F.p_min>=20].nsmallest(6,'real_'+v)[C].round(1).to_string(index=False))
cols=['player_id','team','t','p_gs','r_gs','real_gs','p_min','r_min','real_min','p_pts','r_pts','real_pts']
json.dump(dict(season=NOW,through=str(last)[:10],cols=['id','team','gp','score_before','score_last5','score_real','min_before','min_last5','min_real','pts_before','pts_last5','pts_real'],rows=[[a,b,int(c)]+[round(float(x),1) for x in z] for a,b,c,*z in F[cols].itertuples(index=False)]),open(HERE+'form-2026-27.json','w'),separators=(',',':'))
