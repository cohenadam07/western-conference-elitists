"""Selection Sunday facts for every team, every season: a results-only rating, wins above bubble, and who got in. (Ideas 1 and 2)
R: one rating a team, points better than an average D1 team on a neutral floor: ridge on final margins of D1 games before the NCAA draw (no preseason, no recency).
WAB: each game's result (1 or 0) less the chance a bubble team (average R of the teams ranked 40 to 50) would have had against that opponent at that site."""
from base import *
from scipy.stats import norm
from scipy.special import expit
LAM,CAP,SD=1.5,30,11.0
PRE=lambda s: games(s)[games(s).postseason==0]
def design(g,ids,lam=LAM):
    """-> inverse matrix of the ridge with a free home edge; its right side is made by rhs()"""
    n=len(ids); ix={t:i for i,t in enumerate(ids)}; h,a=g.home.map(ix).values,g.away.map(ix).values; hs=1.-g.neutral.values
    A=np.zeros((n+1,n+1)); np.add.at(A,(h,h),1); np.add.at(A,(a,a),1); np.add.at(A,(h,a),-1); np.add.at(A,(a,h),-1)
    np.add.at(A,(h,np.full(len(g),n)),hs); np.add.at(A,(np.full(len(g),n),h),hs); np.add.at(A,(a,np.full(len(g),n)),-hs); np.add.at(A,(np.full(len(g),n),a),-hs); A[n,n]=hs.sum()
    A[range(n),range(n)]+=lam; return np.linalg.inv(A),h,a,hs
def rhs(m,h,a,hs,n):
    b=np.zeros(n+1); np.add.at(b,h,m); np.add.at(b,a,-m); b[n]=(m*hs).sum(); return b
def rating(g,ids):
    Ai,h,a,hs=design(g,ids); x=Ai@rhs(np.clip(g.m.values.astype(float),-CAP,CAP),h,a,hs,len(ids)); return pd.Series(x[:-1],index=ids),x[-1]
def long(g):
    c=lambda t,o,s,site: pd.DataFrame(dict(gid=g.gid,date=g.date,team=g[t],opp=g[o],m=s*g.m,site=np.where(g.neutral==1,0,site),conf=(g.hc==g.ac)&(g.conf_game==1)))
    return pd.concat([c('home','away',1,1),c('away','home',-1,-1)],ignore_index=True)
def season(s,g=None,lo=40,hi=50):
    g=PRE(s) if g is None else g; ids=sorted(set(g.home)|set(g.away)); R,he=rating(g,ids); bub=R.sort_values(ascending=False).iloc[lo-1:hi].mean()
    x=long(g); x['ro']=x.opp.map(R); x['pb']=norm.cdf((bub-x.ro+he*x.site)/SD); x['w']=(x.m>0)*1.; x['wab']=x.w-x.pb
    # opponent quality in four tiers by R rank and site, in the spirit of the NCAA's quadrants
    rk=R.rank(ascending=False); k=x.opp.map(rk); q1=np.select([x.site==1,x.site==0],[k<=30,k<=50],k<=75); q2=np.select([x.site==1,x.site==0],[k<=75,k<=100],k<=135); q3=np.select([x.site==1,x.site==0],[k<=160,k<=200],k<=240)
    x['q']=np.where(q1.astype(bool),1,np.where(q2.astype(bool),2,np.where(q3.astype(bool),3,4)))
    f=x.groupby('team').agg(gp=('w','size'),w=('w','sum'),wab=('wab','sum'),sos=('ro','mean'))
    for a in (1,2,3,4): f[f'q{a}w'],f[f'q{a}l']=x[(x.q==a)&(x.w==1)].groupby('team').size(),x[(x.q==a)&(x.w==0)].groupby('team').size()
    f=f.fillna(0); f['l']=f.gp-f.w; f['wp']=f.w/f.gp; f['R']=R; f['rk']=rk; f['wabrk']=f.wab.rank(ascending=False); f['rw']=x[x.site<=0].groupby('team').w.sum(); f['rw']=f.rw.fillna(0)
    f['conf']=pd.Series(conf(s)).reindex(f.index); f['season']=s; f['bubble']=bub; f['he']=he
    p=prog(); p=p[p.season==s].set_index('team'); f['seed'],f['res']=p.seed.reindex(f.index),p.res.reindex(f.index); f['inn']=f.seed.notna()*1
    ct=conf_tourneys(s); ch={v['champ'] for v in ct.values()} & set(f.index[f.inn==1]); f['auto']=[int(t in ch) for t in f.index]
    # a league in the field with no detected champion (Ivy before 2017, a banned winner): its only entrant is the automatic bid
    for c,y in f[f.inn==1].groupby('conf'):
        if not y.auto.any() and (len(y)==1 or c=='12'): f.loc[y.wp.idxmax(),'auto']=1
    return f.reset_index(names='team')
YRS=[s for s in cbb.SEASONS if s not in ('2019-20','2026-27')]
def allseasons():
    p='/tmp/w/march/resume.pkl'
    if not os.path.exists(p): pd.concat([season(s) for s in YRS],ignore_index=True).to_pickle(p)
    return pd.read_pickle(p)
if __name__=='__main__':
    f=allseasons(); print(f.groupby('season').agg(n=('team','size'),inn=('inn','sum'),auto=('auto','sum'),bub=('bubble','first'),he=('he','first')))
    print(f[f.season=='2025-26'].merge(teams('2025-26').name,left_on='team',right_index=True).sort_values('wab',ascending=False)[['name','w','l','wab','R','rk','seed']].head(12).round(2).to_string())
