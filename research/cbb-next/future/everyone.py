"""Next season, for everyone who came back however little he then played: the page's number (the average of two models, by seasons over by then) against his rating so far, pulled to average and as it is.
python3 everyone.py WORK, the folder given to next_freeze.py after its roster part."""
import sys; import pandas as pd,numpy as np
rng=np.random.default_rng(0)
for c in ('12-23','01-20','02-20','end'):
    T=pd.read_pickle(f'{sys.argv[1]}/roster-{c}.pkl')['next'].copy(); m=pd.read_pickle(f'{sys.argv[1]}/roster-tables.pkl')[c][0]; m=m[(m.known==1)&(m.gap==0)&(m.n0>=50)&(m.c<=3)].copy()
    for d in (T,m): d['was']=d.r1.astype(float).fillna(-3)
    T['p']=np.nan; X=lambda d,k:np.column_stack([np.ones(len(d)),d.r0*d.n0/(d.n0+k),d.n0/(d.n0+k),d.c==1,d.c==2]).astype(float)
    for y in sorted(T.y.unique()):
        tr=m[m.y<y-(c!='end')]; best=None
        for k in (50,100,200,400,800):
            w=tr.mins1.values.astype(float); A=X(tr,k); b=np.linalg.solve((A.T*w)@A+1e-6*np.eye(5),(A.T*w)@tr.was.values); s=(w*(A@b-tr.was)**2).sum()
            if best is None or s<best[0]: best=(s,k,b)
        T.loc[T.y==y,'p']=X(T[T.y==y],best[1])@best[2]
    g=((T.p-T.was).abs()-(T.stay-T.was).abs()); u=T.groupby('y').apply(lambda d:pd.Series([g[d.index].sum(),len(d)])).values; b=u[rng.integers(0,len(u),(4000,len(u)))].sum(1); b=b[:,0]/b[:,1]
    print(c,len(T),'ours %.3f pulled %.3f same %.3f'%((T.stay-T.was).abs().mean(),(T.p-T.was).abs().mean(),(T.r0-T.was).abs().mean()),'gain %.3f [%.3f, %.3f]'%(g.mean(),*np.quantile(b,[.025,.975])),'| 300+',round((T.stay-T.was).abs()[T.mins1>=300].mean(),3),round((T.p-T.was).abs()[T.mins1>=300].mean(),3))
