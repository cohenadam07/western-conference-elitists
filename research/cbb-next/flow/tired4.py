"""5c. Stress tests of the total-minutes effect: subsets, a placebo, margin by clock controls."""
import base,cbb,numpy as np,pandas as pd,tired2 as T
from tired import buck
Zs=list(np.load('/tmp/flow/tz.npy',allow_pickle=True)); A=T.join(Zs)
bc=lambda Z:np.c_[buck(Z['a'],T.B)[:,1:],buck(Z['b'],T.B)[:,1:]]
ex=lambda Z:(Z['t'].clip(0,40).sum(1)/10,Z['u'].clip(0,40).sum(1)/10)
def go(n,z,extra=None):
    to,td=ex(z); c=np.c_[bc(z),to,td] if extra is None else np.c_[extra,bc(z),to,td]; b,C=T.fit(z,c); T.show(n+f' ({len(z["y"])})',b[-2:],C[-2:,-2:],['offence','defence'])
for i,s in enumerate(('2025-26','2026-27')):
    Z=Zs[i]
    for n,k in (('1st half',Z['per']==1),('2nd half',Z['per']==2),('margin<=10',abs(Z['m'])<=10),('conference part (Jan on)',pd.DatetimeIndex(Z['date']).month.isin([1,2,3]))):
        if k.sum()>50000: go(s+' '+n,{q:v[k] for q,v in Z.items()})
    tb=np.digitize(Z['left'],[300,600,1200,1800]); go(s+' margin x clock controls',Z,np.stack([(tb==j)*f for j in range(5) for f in (Z['m']/10,np.abs(Z['m'])/10)],1))
    # placebo: the minutes the SAME man will still play later cannot tire him now. Give each man his minutes-so-far from a random other possession of his at the same clock minute
    rng=np.random.default_rng(1); z=dict(Z)
    for a,o in (('t','O'),('u','D')):
        ids=Z[o].ravel(); cl=np.repeat((Z['left']//60).astype(int),5); key=ids*100+cl; f=Z[a].ravel().copy(); r=rng.random(len(f)); o1=np.lexsort((r,key)); o0=np.lexsort((np.arange(len(f)),key)); f2=np.empty_like(f); f2[o0]=f[o1]; z[a]=f2.reshape(-1,5)
    go(s+' placebo minutes',z)
# whole-five view, no player effects needed: total minutes on the five's legs against the same five's own average, 2025-26 and 2026-27
for i,Z in enumerate(Zs):
    d=pd.DataFrame({'five':[hash(tuple(sorted(x))) for x in Z['O'].tolist()],'t':Z['t'].mean(1),'y':Z['y'],'cl':(Z['left']//120).astype(int),'m':(Z['m'].clip(-20,20)//5).astype(int),'dq':0.,'g':Z['gid']})
    P=cbb.players(('2025-26','2026-27')[i]).set_index('id').prtg_d; P.index=P.index.astype(str); mp=P.to_dict(); d['dq']=[np.nansum([mp.get(str(q),0) or 0 for q in r]) for r in Z['D'].tolist()]
    n=d.groupby('five').y.transform('size'); d=d[n>=100]; d['late']=d.t
    for c in ('y','t','dq'):
        for _ in range(6):
            for k in ('five','cl','m'): d[c]-=d.groupby(k)[c].transform('mean')
    X=np.c_[d.t,d.dq]; b=np.linalg.lstsq(X,d.y,rcond=None)[0]; e=d.y-X@b; G=np.linalg.inv(X.T@X); S=pd.DataFrame(X*e.values[:,None]).groupby(d.g.values).sum().values; se=np.sqrt(np.diag(G@(S.T@S)@G)); print(('2025-26','2026-27')[i],'same five, per extra 10 minutes on ALL five men: offence',round(b[0]*10,2),'+-',round(19.6*se[0],2),'possessions',len(d),'fives',d.five.nunique(),'defence quality coef',b[1].round(2))
