import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; from talent import cols; import pickle
G,K,mu=pickle.load(open('G3.pkl','rb')); sig,se=pickle.load(open('sig_p.pkl','rb')); d=pd.read_parquet('pass.parquet'); T=pd.read_parquet('talent2.parquet')
i=np.where(d.season==2025)[0]; e=d.iloc[i].reset_index(drop=True); L=lineups(e,snap_seasons=(2025,)); L=L[~((L.side==0)&(L.p==e.qb.values[L.row]))]; n=len(e)
def lk(L,key,cats): m={c:j for j,c in enumerate(cats)}; k=pd.Series(key).map(m); ok=k.notna().values; return sp.csr_matrix((L.w.values[ok],(L.row.values[ok],k[ok].astype(int))),shape=(n,len(cats)))
X=G.X[i].tolil(copy=True).tocsr(); blk={k:X[:,G.off[k]] for k in G.names}
for s,g,nm in ((0,'SK','SK'),(0,'OL','OL')): q=L[(L.side==s)&(L.g==g)]; blk[nm+'c']=lk(q,q.p.values,K[nm+'c']); blk[nm+'s']=lk(q,q.p.values+'|2025',K[nm+'s'])
q=L[L.side==1]; blk['Dc']=lk(q,q.p.values,K['Dc'])
# talent sums on the all-season scale: regress onto the original scaling per column
b0,_=cols(d.iloc[i].reset_index(drop=True),pd.read_parquet('passL.parquet').pipe(lambda z:z[z.row.isin(i)].assign(row=lambda z:z.row-i[0])),T); b1,_=cols(e,L,T)
for k in('t:SK','t:OL','t:D'): blk[k]=b1[k]*float(1)
blk['c:coverage/blitz']=blk['c:coverage/blitz'].multiply(0).tocsr()
def run(b): 
    H=Gram.__new__(Gram); H.__dict__.update(G.__dict__); Xn=sp.hstack([b[k] for k in G.names]).tocsr().astype(np.float32); H.G=dict(G.G); H.G[2025]=((Xn.T@Xn).tocsr(),Xn.T@G.y[i],G.y[i]@G.y[i],n)
    F=Fit(H,[s for s in H.G if s<=2025],sig=sig,se=se).fit(0); o=pd.DataFrame({'who':e.qb,'raw':G.y[i]})
    rm=[k for k in G.names if k not in('QBc','QBs','t:QB','GAME','CALL','OFFs','c:season')]; z=0
    for k in rm: z=z+Xn[:,G.off[k]]@F.b[G.off[k]]
    o['adj']=G.y[i]-(z-z.mean()); g=o.groupby('who').adj.agg(['mean','size']); return g[g['size']>=150]['mean']
a=run({k:G.X[i][:,G.off[k]] if k[:2]!='t:' or k=='t:QB' else b0[k] for k in G.names}); b=run(blk); print('2025 qbs',len(a),'r',round(np.corrcoef(a,b)[0,1],4),'mean abs diff',round((a-b).abs().mean(),4),'max',round((a-b).abs().max(),4), 'rank moves >2:',int(((a.rank()-b.rank()).abs()>2).sum()))
