"""A, step 3. Walk forward: each test season forecast from the seasons before it."""
import sys; from real import *; from scipy.optimize import minimize_scalar
from scipy.stats import betabinom
t=sys.argv[1] if len(sys.argv)>1 else '3'; X=X3 if t=='3' else XF; LO=20
D=feats(pd.read_parquet(W+'base.parquet')); D=D[(D.cut!='end')&(D.season!='2026-27')&D['class'].notna()]
ma,aa,q,l=side(D,t); D=D[(D[aa]>=5)&(D['r_'+aa]>0)]
TR=['2010-11','2014-15','2015-16','2016-17','2017-18','2018-19','2019-20','2020-21','2021-22','2022-23','2023-24','2024-25']; TE=['2017-18','2018-19','2019-20','2020-21','2021-22','2022-23','2023-24','2024-25','2025-26']
def pull(m,a,l,M,A):
    K=minimize_scalar(lambda z:nll(np.clip((m+np.exp(z)*l)/(a+np.exp(z)),.01,.99),M,A),bounds=(1,8),method='bounded').x; return np.exp(K)
out=[]; coefs={}
for s in TE:
    tr=D[D.season.isin([x for x in TR if x<s])]; te=D[D.season==s].copy(); th=fit(tr,t,X); ce=fit_phi(tr,t,X,th); coefs[s]=(th,ce)
    m,a,m1,a1,m2,a2,m3,a3,M,A,L=arrays(tr,t); K1=pull(m,a,L,M,A); K2=pull(m+m1+m2+m3,a+a1+a2+a3,L,M,A)
    # free throws alone (for threes) / threes alone (for free throws): a weighted line
    o='z_ft' if t=='3' else 'z_sm'; Z=np.c_[np.ones(len(tr)),tr[o]]; b=np.linalg.solve((Z.T*A)@Z,(Z.T*A)@(M/A-L))
    m,a,m1,a1,m2,a2,m3,a3,M,A,L=arrays(te,t); te['real'],te['n'],te['mu']=mean(th,te,t,X); te['phi']=phi(ce,te.n)
    te['raw']=m/a; te['pull']=(m+K1*L)/(a+K1); te['career']=(m+m1+m2+m3)/(a+a1+a2+a3); te['cpull']=(m+m1+m2+m3+K2*L)/(a+a1+a2+a3+K2); te['one']=L+b[0]+b[1]*te[o]; te['lg']=L
    te['a0'],te['M'],te['A']=a,M,A; out.append(te); print(s,'w1 %.2f w2 %.2f k %.0f'%tuple(np.exp(th[:3])),'c %.2f e %.5f'%tuple(ce),'K1 %.0f K2 %.0f'%(K1,K2),dict(zip(['b0']+X,(th[3:]*100).round(2))),flush=True)
T=pd.concat(out); T.to_parquet(W+f'test_{t}.parquet'); import pickle; pickle.dump(coefs,open(W+f'coefs_{t}.pkl','wb'))
