import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
from multiprocessing import Pool
G,K,mu=pickle.load(open('Gh_run.pkl','rb')); d=pd.read_parquet('run.parquet'); x=d.yards_gained.astype(float)
ly=np.where(x<0,1.2*x.clip(-6,0),np.where(x<=4,x,np.where(x<=10,4+.5*(x-4),7.0))); ly=pd.Series(ly); raw=ly
y=((ly-ly.groupby(d.season).transform('mean'))/ly.groupby(d.season).transform('std')).values
b={k:G.X[:,G.off[k]] for k in G.names}; H=Gram(y,b,G.season,fixed=G.fixed); sig,se=pickle.load(open('sig_run.pkl','rb')); sc=1/se
if os.path.exists('sig_ly.pkl'): sig,se=pickle.load(open('sig_ly.pkl','rb'))
OLB=['OLc','OLs','t:OL']
def job(a):
    lab,tr,te=a; F=Fit(H,tr,sig=sig,se=se).fit(0); r=np.where(np.isin(H.season,te))[0]; return lab,r,sum(F.part(k,r) for k in OLB)
def epa(a):
    k,dr=a; s0,e0=pickle.load(open('sig_run.pkl','rb')); ks=sorted(G.G); F=Fit(G,[s for s in ks if int(s)<int(k) or (int(s)==int(k) and s!=k)],sig=s0,se=e0,drop=dr).fit(0); r=np.where(G.season==k)[0]; e=G.y[r]-F.pred(r); return bool(dr),r,e-e.mean()
if __name__=='__main__':
    ks=sorted(H.G)
    if not os.path.exists('sig_ly.pkl'):
        F=Fit(H,ks,sig=sig,se=.95); t=time.time()
        for i in range(5):
            F.fit(1,probes=3,relax=1.4)
            if time.time()-t>50: break
        sig,se=F.sig,F.se; pickle.dump((sig,se),open('sig_ly.pkl','wb')); print(i,round(se,3),{k:round(v**.5,4) for k,v in sig.items() if k[1]!=':'},flush=True)
    A=[k for k in ks if k%1==0]; B=[k for k in ks if k%1]; te=[k for k in ks if k>=2018]
    with Pool(4) as P: R=P.map(job,[('x',A,B),('x',B,A)]+[('t',[s for s in ks if int(s)<int(k) or (int(s)==int(k) and s!=k)],[k]) for k in te],chunksize=1); E=P.map(epa,[(k,dr) for k in te for dr in ([],OLB)],chunksize=1)
    n=len(y); Z=np.zeros(n);T=np.full(n,np.nan);eA=np.full(n,np.nan);eL=np.full(n,np.nan)
    for l,r,z in R: (Z if l=='x' else T)[r]=z
    for l,r,e in E: (eL if l else eA)[r]=e
    np.savez('zrun.npz',Z=Z,T=T,eA=eA,eL=eL); m=~np.isnan(T); g=np.asarray(G.X[:,G.off['GAME']].argmax(1)).ravel()[m]; tot=np.var(G.y[m])
    print('corr with line yards unseen',np.corrcoef(T[m],y[m])[0,1].round(4),'EPA per sd of line yards',np.polyfit(y[m],G.y[m],1)[0].round(3))
    def ols(x,e): x=x-x.mean(); b=(x@e)/(x@x); s=pd.Series(x*(e-b*x)).groupby(g).sum(); return round(b,3),round(b/(np.sqrt((s**2).sum())/(x@x)),2)
    print('line-yards rating on EPA, no line in model',ols(T[m],eL[m])); o=(eL-eA)[m]; print('current line block slope',ols(o,eL[m]))
    for nm,a in (('current block',eA[m]),('ly rating x .15',eL[m]-.15*(T[m]-T[m].mean())),('ly x .25',eL[m]-.25*(T[m]-T[m].mean()))):
        dd=eL[m]**2-a**2; q=pd.Series(dd).groupby(g).sum(); print(nm,'R2 gain',round(100*dd.mean()/tot,4),'t',round(q.sum()/np.sqrt((q**2).sum()),2))
