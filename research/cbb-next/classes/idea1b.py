"""Idea 1, second part: the checks (box score only, low minutes, NBA), and a second calculation of the headline numbers from game lines."""

from base import *; import cbb
rng=np.random.default_rng(6); f=pd.read_pickle(OUT+'fresh.pkl'); out={}
f['value']=f.value.fillna(0); sp=lambda a,b:float(spearmanr(a,b)[0])
def bc(d,x,t): return float(np.average([sp(v[x],v[t]) for _,v in d.groupby('y')],weights=[len(v) for _,v in d.groupby('y')]))
def boot(d,fn,n=400):
    g=[v for _,v in d.groupby('y')]; r=[fn(pd.concat([v.iloc[rng.integers(0,len(v),len(v))] for v in g])) for _ in range(n)]; return [round(float(q),3) for q in np.quantile(r,[.025,.975])]
P=f[(f.y>=2013)&(f.y<=2025)]; t=P[P.rr<=100]
out['top100_vs_freshman_value']=dict(r=round(bc(t,'lr','value'),3),ci=boot(t,lambda x:bc(x,'lr','value')),n=len(t))
out['top100_vs_best_value_classes_to_2022']=dict(r=round(bc(t[t.y<=2022].fillna({'bestv':0}),'lr','bestv'),3),n=int((t.y<=2022).sum()))
# box score only (Hollinger's game score per 40, no team, no opponent, no rating): first half against the rest, straight from game lines
g=pd.concat([cbb.table('player_games',[s],['season','date','player_id','non_d1','min','pts','fgm','fga','ftm','fta','reb','ast','stl','blk','pf','tov']) for s in cbb.SEASONS[2:-1]]); g=g[(g.non_d1==0)&(g['min']>0)&g.player_id.isin(P.id)]; g['y']=g.season.str[:4].astype(int)
g['gs']=g.pts+.4*g.fgm-.7*g.fga-.4*(g.fta-g.ftm)+.4*g.reb+.7*g.ast+g.stl+.7*g.blk-.4*g.pf-g.tov; g['half']=np.where(g.date<=pd.to_datetime(g.y.astype(str)+'-12-23'),'a','b')
h=g.groupby(['y','player_id','half'])[['gs','min']].sum().unstack(); h.columns=[a+b for a,b in h.columns]; h=h.reset_index().rename(columns={'player_id':'id'}); h=P[['id','y','lr','rr','now','value','name']].merge(h,on=['id','y']).dropna(subset=['mina','minb']); h=h[(h.mina>=100)&(h.minb>=150)]
h['d']=(40*h.gsa+200*9)/(h.mina+200); h['r']=40*h.gsb/h.minb
for nm,d in (('all',h),('top100',h[h.rr<=100])): out['box_only_'+nm]=dict(n=len(d),recruiting=round(bc(d,'lr','r'),3),december=round(bc(d,'d','r'),3),gap_ci=boot(d,lambda x:bc(x,'d','r')-bc(x,'lr','r')))
X=lambda d,c:np.column_stack([np.ones(len(d))]+[d[k] for k in c]); r=[]
for y in range(2017,2026):
    a,b=h[h.y<y],h[h.y==y].copy(); 
    for m,c in (('p1',['d']),('p2',['d','lr'])): b[m]=X(b,c)@np.linalg.lstsq(X(a,c),a.r.values,rcond=None)[0]
    r.append(b)
r=pd.concat(r); out['box_only_both']=dict(december=round(bc(r,'p1','r'),3),both=round(bc(r,'p2','r'),3),ci=boot(r,lambda x:bc(x,'p2','r')-bc(x,'p1','r')))
# men who have hardly played by Christmas: does the ranking still help there?
def wf(A,tgt,lag,cs,y0=2017):
    R_=[]
    for y in range(y0,int(A.y.max())+1):
        a=A[A.y<y-lag]; b=A[A.y==y].copy()
        if len(a)<200 or not len(b): continue
        for m,c in cs.items(): b[m]=X(b,c)@np.linalg.lstsq(X(a,c).astype(float),a[tgt].values.astype(float),rcond=None)[0]
        R_.append(b)
    return pd.concat(R_)
A=f[(f.dmins<100)&(f.dmins>=20)&f.rate1.notna()&(f.mins1>=300)&(f.y<=2024)]; q=wf(A,'rate1',1,{'p1':['now'],'p2':['now','lr'],'p0':['lr']}); out['under_100_minutes_next_season']=dict(n=len(q),**{k:round(bc(q,k,'rate1'),3) for k in('p0','p1','p2')},ci=boot(q,lambda x:bc(x,'p2','rate1')-bc(x,'p1','rate1')))
# the NBA: does the ranking still know something the December rating does not?
from sklearn.linear_model import LogisticRegression; from sklearn.metrics import roc_auc_score
O=pd.read_parquet('/tmp/w/future/outcomes.parquet').rename(columns={'player_id':'id'}); A=f[(f.dmins>=100)&(f.y>=2013)&(f.y<=2021)].merge(O[['id','t1']],on='id',how='left'); A['nba']=A.t1.notna()*1; R_=[]
for y in range(2017,2022):
    a,b=A[A.y<=y-1],A[A.y==y].copy()     # classes known by 2026; an ordering test, not a dated forecast
    for m,c in (('recruiting',['lr']),('december',['now']),('both',['now','lr'])): b[m]=LogisticRegression(C=1).fit(a[c],a.nba).predict_proba(b[c])[:,1]
    R_.append(b)
A=pd.concat(R_); au=lambda d,m:roc_auc_score(d.nba,d[m]); b=[]
for _ in range(400): i=rng.integers(0,len(A),len(A)); d=A.iloc[i]; b.append(au(d,'both')-au(d,'december'))
out['nba_auc']=dict(n=len(A),made=int(A.nba.sum()),**{m:round(au(A,m),3) for m in('recruiting','december','both')},both_minus_dec_ci=[round(float(x),3) for x in np.quantile(b,[.025,.975])],ranked=round(sum(1 for _ in A.itertuples())))
print(json.dumps(out,indent=0)); json.dump(out,open(OUT+'i1b.json','w'))
pd.set_option('display.width',200); n=f[(f.y==2026)&(f.dmins>=100)].copy(); n['pace']=n.now.rank(ascending=False); n['vr']=n.value.rank(ascending=False); c=['pace','vr','name','tname','rr','source','now','rate','prtg','value','sh','ppg_' if 'ppg_' in n else 'dppg']
print(n.nsmallest(30,'pace')[c].round(2).to_string()); print(n[n.rr<=30].nlargest(12,'pace')[c].round(2).to_string()); print(f[(f.y==2026)&(f.rr<=30)&~(f.dmins>=100)][['name','tname','rr','dmins']])
print('missing top 30 on file 2026:',sorted(set(range(1,51))-set(f[(f.y==2026)].rr.dropna().astype(int))))
for y in (2025,2024,2018): v=f[(f.y==y)&(f.mins>=300)]; print(y,[(a.name_,a.rr) for a in v.rename(columns={'name':'name_'}).nlargest(10,'value').itertuples()])
