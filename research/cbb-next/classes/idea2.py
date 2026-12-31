"""Idea 2: what a recruit is worth, by rank band, and whether a top-100 freshman is worth less since the portal opened."""
from base import *
N=pd.read_pickle(OUT+'N.pkl'); rng=np.random.default_rng(2); out={}
TOP=['23','7','8','2','4']; N['top']=N.conf.isin(TOP)|((N.conf=='21')&(N.y<2024))
O=pd.read_parquet('/tmp/w/future/outcomes.parquet').rename(columns={'player_id':'id'})
N=N.merge(O[['id','t1','t1000']],on='id',how='left')
# all-league level: among the top 15 of his league that season by rating without recruiting, playing 40% of the minutes (three teams of five)
q=N[(N.sh>=.4)&N.rate.notna()].copy(); q['lk']=q.groupby(['season','conf']).rate.rank(ascending=False,method='first'); N['al']=False; N.loc[q.index[q.lk<=15],'al']=True; N['al5']=False; N.loc[q.index[q.lk<=5],'al5']=True
g=N.groupby('id'); any_=lambda m:N.id.map(m.groupby(N.id).any())
N['al_top']=any_(N.al&N.top); N['al_any']=any_(N.al); N['al5_top']=any_(N.al5&N.top)
N['fresh']=(N.cls=='Fr')&(N.first_y==N.y)&(N.mins>0)
B=['1-10','11-25','26-50','51-100','101+','Unranked']
def band(r): return np.select([r<=10,r<=25,r<=50,r<=100,r>100],B[:5],'Unranked')
f=N[N.fresh&~N.y.isin([2009,2010])].copy(); f['band']=band(f.rr); f=f[(f.band!='Unranked')|f.top]; f['intl']=(f.source=='intl')
f['nba']=f.t1.notna(); f['stuck']=f.t1000.notna(); f['starter']=f.start>=.5; f['m10']=f.sh>=.25
def wil(k,n):
    from scipy.stats import beta; return [round(100*float(x)) for x in (beta.ppf(.025,k+.5,n-k+.5),beta.ppf(.975,k+.5,n-k+.5))]
def pct(s): s=s.astype(float); return dict(pct=round(100*s.mean()),ci=wil(s.sum(),len(s)),k=int(s.sum()),n=len(s))
now=f[(f.y>=2021)&(f.y<=2025)]; old=f[(f.y>=2013)&(f.y<=2021)]           # today's freshman year: the five portal-era classes; careers: classes with at least five seasons to look back on
T=[]
for b in B:
    a=now[now.band==b]; c=old[old.band==b]; r=a[a.mins>=200].rate; rc=c[c.mins>=200].rate
    T.append(dict(band=b,starts=pct(a.starter),plays10=pct(a.m10),under200=pct(a.mins<200),rating=[round(float(x),1) for x in np.quantile(r,[.1,.5,.9])]+[len(r)],rating_old=round(float(rc.median()),1),fr_allleague=pct(a.al&a.top),allleague=pct(c.al_top),allleague_any=pct(c.al_any),firstteam=pct(c.al5_top),nba=pct(c.nba),stuck=pct(c.stuck),ontfile=None))
    print(json.dumps(T[-1]))
out['bands']=T
un=old[(old.band=='Unranked')]; print('unranked: intl share now',now[now.band=='Unranked'].intl.mean(), 'intl NBA',pct(un[un.intl].nba),'hs',pct(un[~un.intl].nba))
out['found_top100_by_year']={int(y):int((v.rr<=100).sum()) for y,v in f.groupby('y')}
# trend. value of a top-100 freshman by year; the men and the league both change, so also his place among all top-league players
Z=N[N.top&(N.mins>0)].copy(); Z['pr']=np.nan
for y,v in Z.groupby('y'): Z.loc[v.index[v.sh>=.25],'pr']=v[v.sh>=.25].rate.rank(pct=True)
h=f[f.rr<=100].copy(); h['pr']=h.id.map(Z[Z.index.isin(h.index)].set_index('id').pr); Y=[]
L=N[(N.mins>0)].copy()
for y,v in h.groupby('y'):
    z=Z[Z.y==y]; w=z.mins.sum(); 
    bs=lambda s:[round(float(x),3) for x in np.quantile([rng.choice(s,len(s)).mean() for _ in range(1000)],[.025,.975])]
    full=v[v.mins>=200]; Y.append(dict(y=int(y),n=len(v),share=round(v.sh.mean(),3),share_ci=bs(v.sh.values),start=round(v.starter.mean(),3),rate=round(full.rate.mean(),2),rate_ci=bs(full.rate.values),value=round((v.rate.fillna(0)*v.sh).mean(),2),value_ci=bs((v.rate.fillna(0)*v.sh).values),pr=round(full.pr.mean(),3),
      fr_min=round(z[z.fresh].mins.sum()/w,3),tr_min=round(z[z.source=='transfer'].mins.sum()/w,3),fr_min_t100=round(z[z.fresh&(z.rr<=100)].mins.sum()/w,3),topyr=round(v.top.mean(),2),t25_share=round(v[v.rr<=25].sh.mean(),3),t25_rate=round(v[(v.rr<=25)&(v.mins>=200)].rate.mean(),2),rest_share=round(v[v.rr>25].sh.mean(),3),rest_rate=round(v[(v.rr>25)&(v.mins>=200)].rate.mean(),2)))
Y=pd.DataFrame(Y); print(Y.to_string()); out['years']=json.loads(Y.to_json(orient='records'))
a=h[h.y.between(2013,2020)]; b=h[h.y.between(2021,2025)]
def dif(fn,n=2000):
    A=[v for _,v in a.groupby('y')]; Bb=[v for _,v in b.groupby('y')]; r=[]
    for _ in range(n):   # classes drawn first, then men: a year is one draw
        p=[A[i] for i in rng.integers(0,len(A),len(A))]; q=[Bb[i] for i in rng.integers(0,len(Bb),len(Bb))]
        r.append(np.mean([fn(x.iloc[rng.integers(0,len(x),len(x))]) for x in q])-np.mean([fn(x.iloc[rng.integers(0,len(x),len(x))]) for x in p]))
    return [round(float(x),3) for x in (np.mean([fn(v) for v in A]),np.mean([fn(v) for v in Bb]),*np.quantile(r,[.025,.975]))]
out['before_after']={k:dif(fn,500) for k,fn in {'minutes share':lambda v:v.sh.mean(),'started half':lambda v:v.starter.mean(),'rating':lambda v:v[v.mins>=200].rate.mean(),'points added':lambda v:(v.rate.fillna(0)*v.sh).mean(),'percentile among rotation men in the top leagues':lambda v:v[v.mins>=200].pr.mean(),
   'share top 25':lambda v:v[v.rr<=25].sh.mean(),'share 26-100':lambda v:v[v.rr>25].sh.mean(),'rating top 25':lambda v:v[(v.rr<=25)&(v.mins>=200)].rate.mean(),'rating 26-100':lambda v:v[(v.rr>25)&(v.mins>=200)].rate.mean()}.items()}
print(json.dumps(out['before_after'],indent=0)); 
# did he stay? leaving after year one
h['left']=h.next; m=h[h.y<2026]; print(m.assign(p=np.where(m.y<2021,'before','after')).groupby('p').next.value_counts(normalize=True).unstack().round(3)); out['after_year_one']=m.assign(p=np.where(m.y<2021,'before','after')).groupby('p').next.value_counts(normalize=True).unstack().round(3).to_dict('index')
json.dump(out,open(OUT+'i2.json','w'),default=str); N.to_pickle(OUT+'N2.pkl')
