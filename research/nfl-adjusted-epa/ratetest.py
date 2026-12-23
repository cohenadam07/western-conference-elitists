import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
from multiprocessing import Pool
G,K,mu=pickle.load(open('G3h.pkl','rb')); sig,se=pickle.load(open('sig_p.pkl','rb')); X=G.X.tocsc(); sl=G.off['t:SK']; ks=K['t:SK']; print(ks)
DROP=['c:qb playing hurt','c:rest/travel','c:stadium','c:referee','c:body clock','c:defense tired','c:home field','OLc','OLs','t:OL']
b={k:X[:,G.off[k]] for k in G.names if k!='t:SK' and k not in DROP}; i=ks.index('rate'); b['t:SK']=X[:,[sl.start+j for j in range(len(ks)) if j!=i]]; b['t:rate']=X[:,[sl.start+i]]
z=np.load('zline.npz'); Z=np.where(np.isnan(z['T'][:,0]),z['Z'][:,0],z['T'][:,0]); y=G.y+.42*(Z-Z.mean())
H=Gram(y,b,G.season,fixed=[k for k in G.fixed if k not in DROP]+['t:rate'])
V={'all':[],'no rate':['t:rate'],'no t:SK':['t:rate','t:SK'],'no t:D':['t:D'],'no t:QB':['t:QB'],'no personnel':['c:personnel'],'no tempo':['c:tempo/formation'],'no play design':['c:play design'],'no Dc':['Dc','t:D'],'no CALL':['CALL']}
def job(a):
    k,v=a; ss=sorted(H.G); F=Fit(H,[s for s in ss if int(s)<int(k) or (int(s)==int(k) and s!=k)],sig=sig,se=se,drop=V[v]).fit(0); r=np.where(H.season==k)[0]; e=H.y[r]-F.pred(r); return v,r,e-e.mean()
if __name__=='__main__':
    te=[k for k in sorted(H.G) if k>=2018 and int(k)%2==0]; n=len(y); E={v:np.full(n,np.nan) for v in V}
    with Pool(4) as P:
        for v,r,e in P.imap_unordered(job,[(k,v) for k in te for v in V]): E[v][r]=e
    m=~np.isnan(E['all']); g=np.asarray(G.X[:,G.off['GAME']].argmax(1)).ravel()[m]; tot=np.var(y[m]); print('R2 all',100*(1-np.mean(E['all'][m]**2)/tot))
    for v in V:
        if v=='all': continue
        dd=E[v][m]**2-E['all'][m]**2; q=pd.Series(dd).groupby(g).sum(); print(v,'R2 lost',round(100*dd.mean()/tot,4),'t',round(q.sum()/np.sqrt((q**2).sum()),2))
