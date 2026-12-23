# season table (who, season, team, n, plain, adj): next season and odd/even
import numpy as np,pandas as pd
def w(a,b,n): a,b=np.asarray(a,float),np.asarray(b,float); a=a-np.average(a,weights=n); b=b-np.average(b,weights=n); return np.sum(n*a*b)/np.sqrt(np.sum(n*a*a)*np.sum(n*b*b))
def nxt(t,mn,lab,seed=1):
    a=t[t.n>=mn].copy(); b=a.copy(); a['season']+=1; m=a.merge(b,on=['who','season'],suffixes=('0','1')); rng=np.random.default_rng(seed)
    for nm,q in(('all',m),('moved',m[m.team0!=m.team1])):
        if len(q)<25: continue
        n=np.minimum(q.n0,q.n1).values; f=lambda z,nn:(w(z.plain0,z.plain1,nn),w(z.adj0,z.plain1,nn),w(z.adj0,z.adj1,nn))
        r=f(q,n); B=np.array([f(q.iloc[j],n[j]) for j in(rng.integers(0,len(q),len(q)) for _ in range(500))]); d=B[:,1]-B[:,0]; d2=B[:,2]-B[:,0]
        print(lab,'%-6s n=%d'%(nm,len(q)),'plain>next plain %.3f | adj>next plain %.3f (diff CI %.3f..%.3f) | adj>next adj %.3f (diff %.3f..%.3f)'%(*r[:2],*np.percentile(d,[2.5,97.5]),r[2],*np.percentile(d2,[2.5,97.5])),flush=True)
def halves(d,mn,lab):
    # d: who,season,h,n,plain,adj sums per half
    p=d.pivot_table(index=['who','season'],columns='h',values=['n','plain','adj'],aggfunc='sum').dropna(); p=p[(p['n'].sum(axis=1)>=mn)&(p['n'].min(axis=1)>mn/5)]; n=p['n'].min(axis=1).values
    print(lab,'two halves n=%d'%len(p),*('%s %.3f'%(k,w(p[k][0]/p['n'][0],p[k][1]/p['n'][1],n)) for k in('plain','adj')),flush=True)
