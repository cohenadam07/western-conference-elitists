"""Second calculation: daily.py (other files, other code) against real.py for this season and for two test seasons with the numbers those seasons were tested with;
the same test on Dec 1; and the fit itself by another method."""
import daily,pickle; from real import *; D=feats(pd.read_parquet(W+'base.parquet')); keep=dict(daily.Cf)
r=json=None; import json; Cf=json.load(open('coefs.json'))
def th_of(c,X): return np.r_[np.log([c['last'],c['older'],c['usual_tries']]),c['base'],[c['line'][k] for k in X]]
d=D[D.season=='2026-27'].copy(); d['days']=5.; d=feats(d); d.index=d.player_id.astype(str); o,_,_=daily.run('2026-27','2026-12-28')
for t,X,lab in (('3',X3,'threes'),('f',XF,'free_throws')):
    p,n,_=mean(th_of(Cf[lab],X),d,t,X); q=pd.Series({i:v[lab][2] for i,v in o.items()}); a=pd.Series({i:v[lab][1] for i,v in o.items()}); j=pd.concat([pd.Series(np.asarray(p),d.index),q,a,d['fg3a' if t=='3' else 'fta']],axis=1).dropna(); j.columns=['p','q','a','b']; print(lab,len(j),'men; tries differ for',int((j.a!=j.b).sum()),'; largest gap in the answer %.5f pts'%(100*(j.p-j.q).abs().max()))
def with_test_coefs(s):
    for t,X,lab in (('3',X3,'threes'),('f',XF,'free_throws')):
        th,ce=pickle.load(open(W+f'coefs_{t}.pkl','rb'))[s]; w=np.exp(th[:3]); daily.Cf[lab]=dict(last=w[0],older=w[1],usual_tries=w[2],base=th[3],line=dict(zip(X,th[4:])),sure=list(ce))
T=pd.read_parquet(W+'test_3.parquet'); from scipy.stats import betabinom; rng=np.random.default_rng(0)
for s in ('2023-24','2024-25','2025-26'):
    with_test_coefs(s); y=s[:4]
    for dd in ('12-01','12-23'):
        g=daily.N.logs(s); g=g[(g.non_d1==0)&(g.date>f'{y}-{dd}')].groupby('player_id')[['fg3m','fg3a']].sum(); o,L3,_=daily.run(s,f'{y}-{dd}'); R=[(i,*v['threes'],*g.loc[i]) for i,v in o.items() if v['threes'][1]>=20 and i in g.index and g.loc[i].fg3a>1]
        z=pd.DataFrame(R,columns=['i','m','a','p','f','u','M','A']); r_=z.M/z.A; nz=r_*(1-r_)/(z.A-1); sq=lambda k:(z.A*((r_-k)**2-nz)).sum()/z.A.sum(); pl=(z.m+270*L3)/(z.a+270); u=betabinom.cdf(z.M-1,z.A,z.p*z.f,(1-z.p)*z.f)+rng.random(len(z))*betabinom.pmf(z.M,z.A,z.p*z.f,(1-z.p)*z.f)
        h=T[(T.season==s)&(T.cut=='dec')&(T.a0>=20)&(T.A>1)]; hr=h.M/h.A; first=100*np.sqrt((h.A*((hr-h.real)**2-hr*(1-hr)/(h.A-1))).sum()/h.A.sum())
        print(s,dd,len(z),'men; said %.1f did %.1f; miss: raw %.2f, pulled %.2f, Real %.2f'%(100*(z.p*z.A).sum()/z.A.sum(),100*z.M.sum()/z.A.sum(),*(100*np.sqrt(max(sq(k),0)) for k in (z.m/z.a,pl,z.p))),'; range holds %.1f%%'%(100*((u>.1)&(u<.9)).mean()),f'| first code {len(h)} men, {first:.2f}' if dd=='12-23' else '')
# the fit by another method: weights of the seasons and the pull from a grid, the line by weighted least squares
tr=D[(D.cut!='end')&(D.season<'2025-26')&~D.season.isin(['2009-10','2013-14'])&D['class'].notna()&(D.fg3a>=5)&(D.r_fg3a>0)]; te=T[(T.season=='2025-26')&(T.a0>=20)]; best=None
def rows(d,w1,w2,k): n=d.fg3a+w1*d.p3a1+w2*(d.p3a2+d.p3a3)+k; f=(d.fg3m+w1*d.p3m1+w2*(d.p3m2+d.p3m3)+k*d.lg3)/n; return f.values,(k/n).values[:,None]*np.c_[np.ones(len(d)),d[X3].values]
for w1 in (.6,.8,1.):
    for w2 in (.4,.6,.8):
        for k in (350,450,550,650,800):
            f,Z=rows(tr,w1,w2,k); w=tr.r_fg3a.values; yv=(tr.r_fg3m/tr.r_fg3a).values-f; b=np.linalg.solve((Z.T*w)@Z,(Z.T*w)@yv); e=(w*(yv-Z@b)**2).sum()
            if best is None or e<best[0]: best=(e,w1,w2,k,b)
f,Z=rows(te,*best[1:4]); q=f+Z@best[4]; print('second fit: last %.1f older %.1f pull %d'%best[1:4],'line',(100*best[4]).round(2),'| 2025-26 answers: correlation %.4f, mean gap %.2f pts, largest %.2f; logloss/1000 first %.3f second %.3f'%(np.corrcoef(q,te.real)[0,1],100*np.abs(q-te.real).mean(),100*np.abs(q-te.real).max(),1e3*nll(te.real,te.M,te.A)/te.A.sum(),1e3*nll(q,te.M,te.A)/te.A.sum()))
