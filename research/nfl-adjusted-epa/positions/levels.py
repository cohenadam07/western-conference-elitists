# everyone / same man same half / games: slope of each part on unseen plays
import pandas as pd,numpy as np
def run(c,y,who,season,half,game,team,ps,lab,wt=None):
    c=c.reset_index(drop=True); d=c[ps+['own']].copy(); d['y']=np.asarray(y); d['who']=np.asarray(who); d['s']=np.asarray(season); d['h']=np.asarray(half); d['g']=np.asarray(game); d['t']=np.asarray(team)
    def fit(X,Y,w,g,nm,cols):
        X,Y=X.values*np.sqrt(w)[:,None],np.asarray(Y)*np.sqrt(w); b=np.linalg.lstsq(X,Y,rcond=None)[0]; r=Y-X@b
        G=pd.DataFrame(X*r[:,None]).groupby(np.asarray(g)).sum().values; V=np.linalg.pinv(X.T@X); se=np.sqrt(np.maximum(0,np.diag(V@(G.T@G)@V)))
        print(lab,'%-22s'%nm,' '.join('%s %.2f±%.2f'%(p,a,q) for p,a,q in zip(cols,b,se)),flush=True)
    tg=d.g.astype(str)+d.t.astype(str); w=np.ones(len(d)) if wt is None else np.asarray(wt,float)
    def dm(cols,key):
        ww=pd.Series(w,index=d.index); k=[d[a] for a in key]
        return d[cols]-(d[cols].mul(ww,axis=0)).groupby(k).transform('sum').div(ww.groupby(k).transform('sum'),axis=0)
    a=dm(ps+['own','y'],['s']); fit(a[ps+['own']],a.y,w,tg,'everyone',ps+['own'])
    res=a.y-a[ps+['own']].sum(axis=1); V=np.average(a.y**2,weights=w)
    print(lab,'explained %.3f%%'%(100*(1-np.average(res**2,weights=w)/V)),'| lost without:',' '.join('%s %.4f(t%.1f)'%(p,100*np.average((res+a[p])**2-res**2,weights=w)/V,(lambda s:s.sum()/np.sqrt((s**2).sum()))((((res+a[p])**2-res**2)*w).groupby(tg.values).sum())) for p in ps))
    b=dm(ps+['y'],['who','s','h']); fit(b[ps],b.y,w,d.g,'same man, same half',ps)
