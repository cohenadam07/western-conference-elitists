import sys; from real import *; from scipy.stats import betabinom
t=sys.argv[1] if len(sys.argv)>1 else '3'; T=pd.read_parquet(W+f'test_{t}.parquet'); rng=np.random.default_rng(1); LO=20 if t=='3' else 15
MO=['raw','career','one','lg','pull','cpull','real']
def tab(d):
    """squared miss per attempt less the coin-flip part (a man's own binomial noise, unbiased: p(1-p)/A = r(1-r)/(A-1)) -> how far from his true rest-of-season rate"""
    d=d[d.A>1]; r=d.M/d.A; nz=r*(1-r)/(d.A-1); return {k:np.array([(d.A*((r-d[k])**2-nz)).sum(),d.A.sum()]) for k in MO}|{'ll_'+k:np.array([nll(np.clip(d[k],.02,.98),d.M,d.A),d.A.sum()]) for k in MO}
for c in ['dec','jan','feb']:
    d=T[(T.cut==c)&(T.a0>=LO)]; by={s:tab(g) for s,g in d.groupby('season')}; S=list(by); tot=lambda ss,k:sum(by[s][k] for s in ss)
    v=lambda ss,k:(lambda z:100*np.sqrt(max(z[0]/z[1],0)))(tot(ss,k)); ll=lambda ss,k:(lambda z:1e3*z[0]/z[1])(tot(ss,'ll_'+k)); print(f'\n{c}: {len(d):,} men, {int(d.A.sum()):,} attempts to come, {len(S)} seasons')
    B=[rng.choice(S,len(S)) for _ in range(1000)]
    for k in MO:
        q=[(1-(tot(b,'real')[0]/tot(b,k)[0]))*100 for b in B]; dl=[ll(b,k)-ll(b,'real') for b in B]
        print(f"  {k:7s} miss {v(S,k):5.2f} pts  logloss/1000 {ll(S,k):7.2f}  real cuts sq miss by {100*(1-tot(S,'real')[0]/tot(S,k)[0]):5.1f}% [{np.percentile(q,2.5):.1f},{np.percentile(q,97.5):.1f}]  ll gain {ll(S,k)-ll(S,'real'):.2f} [{np.percentile(dl,2.5):.2f},{np.percentile(dl,97.5):.2f}]  seasons better {sum(ll([s],k)>ll([s],'real') for s in S)}/{len(S)}")
    for nm,g in [('real<30',d[d.real<.30]),('30-32',d[(d.real>=.30)&(d.real<.32)]),('32-34',d[(d.real>=.32)&(d.real<.34)]),('34-36',d[(d.real>=.34)&(d.real<.36)]),('36-38',d[(d.real>=.36)&(d.real<.38)]),('38+',d[d.real>=.38])] if t=='3' else [(str(i),g) for i,g in d.groupby(pd.qcut(d.real,6))]:
        if len(g): print(f"   {nm:16s} n {len(g):5d} said {100*(g.real*g.A).sum()/g.A.sum():.1f} did {100*g.M.sum()/g.A.sum():.1f} raw was {100*(g.raw*g.A).sum()/g.A.sum():.1f}")
    lo,hi=betabinom.ppf(.1,d.A,d.real*d.phi,(1-d.real)*d.phi),betabinom.ppf(.9,d.A,d.real*d.phi,(1-d.real)*d.phi); u=betabinom.cdf(d.M-1,d.A,d.real*d.phi,(1-d.real)*d.phi)+rng.random(len(d))*betabinom.pmf(d.M,d.A,d.real*d.phi,(1-d.real)*d.phi)
    inn=(u>.1)&(u<.9); ps=pd.Series(inn,d.season.values).groupby(level=0).mean(); print('   80%% range holds %.1f%% (seasons %.1f to %.1f); below %.1f%% above %.1f%%'%(100*inn.mean(),100*ps.min(),100*ps.max(),100*(u<=.1).mean(),100*(u>=.9).mean()),' by attempts so far',{str(k):round(100*float(v),1) for k,v in pd.Series(inn,index=d.index).groupby(pd.cut(d.a0,[LO-1,35,60,100,999])).mean().items()})
