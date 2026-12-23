# the same man, same half of the same season (one training set, so his own luck cannot leak in): do the plays and games
# where the model says he had more help go better by as much as it says?
from common import *
k,mode=sys.argv[1:3]
x=pickle.load(open('h_%s.pkl'%k,'rb'))[0]; i,c=pickle.load(open('hold_%s_%s.pkl'%(k,mode),'rb')); ps=[p for p,_ in spec.PARTS[k]]
ps=[p for p in ps if c[p].std()>1e-9]; d=c[ps].copy(); d['y']=x.epa_.values[i]; d['who']=x.who.values[i]; g=x.game_id.values[i]; d['s']=x.season.values[i]+.5*S.half(pd.Series(g)); d['g']=g
def fit(X,Y,w,g,nm):
    X,Y=X.values*np.sqrt(w)[:,None],np.asarray(Y)*np.sqrt(w); b=np.linalg.lstsq(X,Y,rcond=None)[0]; r=Y-X@b
    G=pd.DataFrame(X*r[:,None]).groupby(np.asarray(g)).sum().values; V=np.linalg.pinv(X.T@X); se=np.sqrt(np.maximum(0,np.diag(V@(G.T@G)@V)))
    print(k,mode,'%-32s'%nm,' '.join('%s %.2f±%.2f'%(p,a,q) for p,a,q in zip(ps,b,se)))
v=ps+['y']; W=d[v]-d.groupby(['who','s'])[v].transform('mean'); fit(W[ps],W.y,np.ones(len(d)),d.g,'plays, same man and half')
ga=d.groupby(['who','s','g']); G=ga[v].mean(); n=ga.size()
m=G.mul(n,axis=0).groupby(level=[0,1]).sum().div(n.groupby(level=[0,1]).sum(),axis=0); D=G-m.reindex(G.index.droplevel(2)).values
fit(D[ps],D.y,n.values,G.index.get_level_values(2),'games, same man and half')
