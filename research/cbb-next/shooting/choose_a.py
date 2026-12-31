"""Which facts belong. Fitted on seasons to 2016-17, judged on 2017-18 to 2020-21 only (the later five are kept for the test)."""
import sys; from real import *; from joblib import Parallel,delayed
t=sys.argv[1]; D=feats(pd.read_parquet(W+'base.parquet')); D=D[(D.cut!='end')&(D.season!='2026-27')&D['class'].notna()]; ma,aa,_,_=side(D,t); D=D[(D[aa]>=5)&(D['r_'+aa]>0)].copy()
D['day']=D.cut.map(dict(dec=0,jan=28,feb=59))/30.-1; D['lrec']=np.log(700.)-np.log(D.recruit_rank.fillna(700).clip(1,700)); D['r3xv3']=D.z_r3*D.z_v3; D['fr_v3']=D.fr*D.z_v3; D['fr_ft']=D.fr*D.z_ft; D['lmin']=np.log(D['min']/D.gp+1); D['sr_ft']=D.z_ft**2
tr=D[D.season.isin(['2010-11','2014-15','2015-16','2016-17'])]; te=D[D.season.isin(['2017-18','2018-19','2019-20','2020-21'])&(D[aa]>=(20 if t=='3' else 15))]
base=(['z_ft','z_r3','z_mpg','fr','day'] if t=='3' else ['z_sm','z_r3','z_r32','z_ht','z_mpg','fr','so','jr','day']); V={'base':base}
for c in ['guard','big','z_ht','so','jr','z_v3','z_r32','lrec','fr_ft','sr_ft','z_sm']:
    if c not in base and not (t=='3' and c=='z_sm') and not(t=='f' and c in('fr_ft','sr_ft')): V['+'+c]=base+[c]
for c in base: V['-'+c]=[x for x in base if x!=c]
def go(n,X):
    th=fit(tr,t,X); p=mean(th,te,t,X)[0]; M,A=arrays(te,t)[8:10]; return n,1e3*nll(p,M,A)/A.sum(),np.exp(th[:3]).round(2),{s:1e3*nll(p[te.season==s],M[te.season==s],A[te.season==s])/A[te.season==s].sum() for s in te.season.unique()}
R=Parallel(3)(delayed(go)(n,X) for n,X in V.items()); b=dict((r[0],r) for r in R)['base']
for n,l,w,ss in R: print(f"{n:18s} {l:.3f} ({l-b[1]:+.3f}) seasons better than base {sum(ss[s]<b[3][s] for s in ss)}/4 {w}")

from sklearn.ensemble import HistGradientBoostingRegressor as H
th=fit(tr,t,base); p0=mean(th,tr,t,base)[0]; p1,n1,_=mean(th,te,t,base); M,A=arrays(tr,t)[8:10]; Z=list(dict.fromkeys(base+['z_v3','z_ht','guard','big','lrec','so','jr',aa])); g=H(max_iter=60,learning_rate=.05,max_leaf_nodes=8,min_samples_leaf=300).fit(tr[Z],M/A-p0,sample_weight=A)
q=np.clip(p1+g.predict(te[Z]),.02,.98); M,A=arrays(te,t)[8:10]; print('trees on what is left: %+.3f'%(1e3*(nll(q,M,A)-nll(p1,M,A))/A.sum()))
