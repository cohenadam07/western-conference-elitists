"""Idea 2, the honest test. Does what the twins did in the NCAA tournament say more than the rating? Walk-forward: twins only from earlier seasons, weights from earlier seasons.
Goodness = results through Selection Sunday. Style is the season's (a few tournament games in it: that can only help the twins)."""
from twins import *
W={'R64':0,'FF':0,'R32':1,'S16':2,'E8':3,'F4':4,'NC':5,'CH':6}
T=base(); A=pd.read_parquet('/tmp/teams/asof.parquet'); A=A[A.cut=='sel'].set_index(['season','team']).srs; T['srs']=[A.get(k,np.nan) for k in zip(T.season,T.team)]
D=T[T.ncaa_result.isin(list(W))&T.srs.notna()&(T.ncaa_result!='FF')].copy(); D['w']=D.ncaa_result.map(W).astype(float); D['z_srs']=D.groupby('season').srs.transform(lambda x:x/12.)
S=sorted(D.season.unique()); print(D.groupby('season').size().to_dict())
SZ=np.array([1,1,1,.6,1,1,1,.6,1.2,1.2,.6,1.2,.6,.8]); out=[]
def bs(tr,te):
    f=lambda d:np.c_[np.ones(len(d)),d.srs,np.maximum(d.srs-15,0)**2/50,np.log(d.ncaa_seed)]; X=f(tr); b=np.linalg.solve(X.T@X+np.diag([0,.1,.1,.1]),X.T@tr.w); return f(tr)@b,f(te)@b
for s in S[4:]:
    tr,te=D[D.season<s].copy(),D[D.season==s].copy(); rtr,rte=bs(tr,te); te['base']=rte; res=tr.w.values-rtr
    for wg in (0.,3.,10.):
        w=np.sqrt(np.r_[wg*2,SZ]); K=['z_srs']+['z_'+x for x in STY]; a=tr[K].fillna(0).values*w; b=te[K].fillna(0).values*w; d=np.sqrt(((b[:,None]-a[None])**2).sum(2)); o=np.argsort(d,1)
        for k in (5,10,25): te[f'raw_{wg:g}_{k}']=tr.w.values[o[:,:k]].mean(1); te[f'res_{wg:g}_{k}']=res[o[:,:k]].mean(1)
    out.append(te)
O=pd.concat(out); e0=(O.w-O.base)**2; print(len(O),'teams, seasons',S[4:],'rating+seed rmse',round(np.sqrt(e0.mean()),3),'seed-year mean rmse',round(O.w.std(),3)); g=O.season.values
for c in [c for c in O if c.startswith(('raw','res'))]:
    p=O[c] if c.startswith('raw') else O.base+O[c]; dl=(e0-(O.w-p)**2); m=dl.groupby(g).mean(); q=[m.sample(len(m),replace=True,random_state=i).mean() for i in range(1000)]
    print(c,'rmse',round(np.sqrt(((O.w-p)**2).mean()),3),'gain',round(dl.mean(),3),np.percentile(q,[2.5,97.5]).round(3),'r of twin surprise with own surprise' if c.startswith('res') else '',round(np.corrcoef(O[c],O.w-O.base)[0,1],3) if c.startswith('res') else '')
