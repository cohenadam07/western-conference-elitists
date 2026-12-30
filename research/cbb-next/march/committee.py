"""The committee: which facts best pick the at-large teams and the seeds, each season left out in turn."""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from resume import *; from sklearn.linear_model import LogisticRegression, Ridge
f=allseasons()
x=f[f.season=='2009-10']; print(x[(x.auto==0)&(x.inn==1)].merge(teams('2009-10').name,left_on='team',right_index=True)[['name','conf','seed']].sort_values('seed').tail(6).to_string())
from collections import Counter
f['hi']=f.conf.isin(['2','4','7','8','23','21']).astype(float); f['rkl']=np.log(f.rk); f['wabl']=np.log(f.wabrk); f['lwin']=f.w
f['badl']=f.q3l+f.q4l
sets={'raw wins':['w'],'win pct':['wp'],'R (rating)':['R'],'WAB':['wab'],'WAB+R':['wab','R'],'WAB+R+hi':['wab','R','hi'],'+Q1w':['wab','R','q1w'],'+q1,q2,bad':['wab','R','q1w','q2w','badl'],'all':['wab','R','q1w','q2w','badl','hi','sos','rw']}
for n,c in sets.items():
    ok=tot=0; e=[]; miss=[]; byl=[]; per={}
    for s in YRS:
        tr,te=f[f.season!=s],f[f.season==s]; tr=tr[tr.auto==0]; mu,sd=tr[c].mean(),tr[c].std()
        L=LogisticRegression(alpha=.1,max_iter=500).fit((tr[c]-mu)/sd,tr.inn); q=te[te.auto==0]; sc=L.decision_function((q[c]-mu)/sd); k=int(q.inn.sum()); top=q.iloc[np.argsort(-sc)[:k]]; ok+=top.inn.sum(); tot+=k; per[s]=int(k-top.inn.sum())
        trf=f[(f.season!=s)&(f.inn==1)]; tef=te[te.inn==1]; m=Ridge(1.).fit((trf[c]-mu)/sd,trf.seed); p=m.predict((tef[c]-mu)/sd); r=np.ceil(pd.Series(p).rank(method='first')/4.25).clip(1,16); e+=list(np.abs(r.values-tef.seed.values))
    print(f'{n:14s} at-large right {int(ok)}/{tot} = {ok/tot:.3f}; seed miss {np.mean(e):.2f}, within one line {np.mean(np.array(e)<=1):.2f}', list(per.values()))
