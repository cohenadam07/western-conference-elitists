import sys; sys.path.insert(0,'/tmp/w/src'); from model import *
def blocks(d,L,ctx=True,groups=None,run=False):
    n=len(d); B={};K={}; S=d.season.astype(str).values
    if ctx:
        for k,v in context(d,run).items():
            ms=[onehot(x) for x in v.values()]; B['c:'+k]=sp.hstack([m[0] for m in ms]).tocsr(); K['c:'+k]=sum([[f'{a}={c}' for c in m[1]] for a,m in zip(v,ms)],[])
    def add(k,m): 
        if groups is None or k in groups: B[k],K[k]=m
    q=d.qb if not run else d.qbf
    add('QBc',onehot(q)); add('QBs',onehot(q+'|'+S))
    o=L[L.side==0]; e=L[(L.side==1)]
    for g,nm in (('SK','SK'),('OL','OL')):
        x=o[o.g==g]; add(nm+'c',lin(x,n,x.p)); add(nm+'s',lin(x,n,x.p+'|'+S[x.row]))
    add('CALL',onehot(d.ocall)); add('OFFs',onehot(d.posteam+S)); add('DEFs',onehot(d.defteam+S)); add('DCALL',onehot(d.dcall))
    add('Dc',lin(e,n,e.p)); add('GAME',onehot(d.game_id+d.posteam))
    return B,K
if __name__=='__main__':
    d=pd.read_parquet('pass.parquet'); L=pd.read_parquet('passL.parquet')
    B,K=blocks(d,L); print({k:v.shape[1] for k,v in B.items()})
    import pickle; y=d.qb_epa.values; t=time.time()
    G=Gram(y-y.mean(),B,d.season,fixed=[k for k in B if k.startswith('c:')]); print('gram',time.time()-t,sum(v[0].nnz for v in G.G.values()))
    pickle.dump((G,K,y.mean()),open('G_pass.pkl','wb'),protocol=4); print(time.time()-t)
    F=Fit(G,range(2013,2027)); print(F.A.nnz); t=time.time(); F.solve(F.r); print('solve',time.time()-t,F.it)
