"""A, step 4. What a fan would ask: do December's leaders last, how wide is the range, the last five seasons alone, one formula or one a date."""
from real import *; from scipy.stats import beta; import pickle
T=pd.read_parquet(W+'test_3.parquet'); rng=np.random.default_rng(4); S=sorted(T.season.unique())
def ci(f,d,n=2000):
    by={s:g for s,g in d.groupby('season')}; k=list(by); q=[f(pd.concat([by[x] for x in rng.choice(k,len(k))])) for _ in range(n)]; return f"{f(d):.3f} [{np.percentile(q,2.5):.3f}, {np.percentile(q,97.5):.3f}]"
r=lambda c:(lambda g:(g[c]*g.A).sum()/g.A.sum()); did=lambda g:g.M.sum()/g.A.sum()
for c in ('dec','jan','feb'):
    d=T[(T.cut==c)&(T.a0>=40)].copy(); d['k']=d.groupby('season').raw.rank(ascending=False,method='first'); t=d[d.k<=25]; e=t[t.A>=20]; full=(e.fg3m+e.M)/(e.a0+e.A)
    print(c,'top 25 by %, 40+ tries:',len(t),'raw %.3f'%t.raw.mean(),'said',ci(r('real'),t,500),'did',ci(did,t,500),'| 20+ more tries',len(e),'above 40%% the rest of the way: %d (%.0f%%)'%((e.M/e.A>=.4).sum(),100*(e.M/e.A>=.4).mean()),'finished the season at 40+: %d (%.0f%%)'%((full>=.4).sum(),100*(full>=.4).mean()),'by season',(e.M/e.A>=.4).groupby(e.season).sum().tolist())
    h=T[(T.cut==c)&(T.a0>=30)&(T.raw>=.45)]; print('   45%+ on 30 or more:',len(h),'raw %.3f'%h.raw.mean(),'said %.3f'%r('real')(h),'did',ci(did,h,500)); h=T[(T.cut==c)&(T.a0>=30)&(T.raw<=.25)]; print('   25%% or less on 30+: %d raw %.3f said %.3f did %s'%(len(h),h.raw.mean(),r('real')(h),ci(did,h,500)))
    d=T[(T.cut==c)&(T.a0>=20)]; w=beta.ppf(.9,d.real*d.phi,(1-d.real)*d.phi)-beta.ppf(.1,d.real*d.phi,(1-d.real)*d.phi); print('   width of 80%% range: median %.1f pts (10-90: %.1f to %.1f); spread of Real %.1f pts, 5th-95th %.1f to %.1f; raw spread %.1f'%(100*np.median(w),*np.percentile(100*w,[10,90]),100*d.real.std(),*np.percentile(100*d.real,[5,95]),100*d.raw.std()))
    d5=d[d.season>='2021-22']; sq=lambda g,k:(lambda x,z:(g.A*((x-g[k])**2-x*(1-x)/(g.A-1).clip(lower=1))).sum()/g.A.sum())(g.M/g.A,0)
    print('   last five seasons alone (never used to choose): cut in sq miss v pulled %s, v career pulled %s, v FT alone %s'%tuple(ci(lambda g,k=k:1-sq(g,'real')/sq(g,k),d5,500) for k in ('pull','cpull','one')))
    for nm,g in [('freshmen',d[d['class']=='Fr']),('no history',d[(d.p3a1+d.p3a2+d.p3a3)<20]),('200+ earlier tries',d[(d.p3a1+d.p3a2+d.p3a3)>=200]),('bigs',d[d.big==1]),('guards',d[d.guard==1]),('low volume <3 a 40',d[d.v3<3]),('high volume 8+ a 40',d[d.v3>=8]),('ft<60',d[d.ft+d.lgf<.62]),('ft>80',d[d.ft+d.lgf>.80])]: print(f"      {nm:20s} n {len(g):5d} raw {r('raw')(g):.3f} said {r('real')(g):.3f} did {did(g):.3f} | cut v career-pulled {100*(1-sq(g,'real')/sq(g,'cpull')):.0f}%")
# one formula for all dates or one a date
D=feats(pd.read_parquet(W+'base.parquet')); D=D[(D.cut!='end')&(D.season!='2026-27')&D['class'].notna()&(D.fg3a>=5)&(D.r_fg3a>0)]; TR=['2010-11']+[f'{y}-{str(y+1)[2:]}' for y in range(2014,2025)]
for c in ('dec','jan','feb'):
    tot=[0,0]
    for s in S[-5:]:
        th=fit(D[D.season.isin([x for x in TR if x<s])&(D.cut==c)],'3',X3[:-1]); g=T[(T.season==s)&(T.cut==c)&(T.a0>=20)]; tot[0]+=nll(mean(th,g,'3',X3[:-1])[0],g.M,g.A); tot[1]+=nll(g.real,g.M,g.A)
    print(c,'own fit a date against one for all, logloss/1000: %+.3f'%(1e3*(tot[0]-tot[1])/T[(T.season>=S[-5])&(T.cut==c)&(T.a0>=20)].A.sum()))
