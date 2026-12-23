# cross-fitted pressure credit: half A's plays are priced with line/defence/QB pressure effects learned without half A
import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
from multiprocessing import Pool
G,K,mu=pickle.load(open('G3h.pkl','rb')); d=pd.read_parquet('pass.parquet',columns=['season','was_pressure','qb_hit','sack'])
p=pd.to_numeric(d.was_pressure.astype('object').map({True:1,False:0,1.0:1,0.0:0}),errors='coerce'); h=((d.qb_hit.fillna(0)==1)|(d.sack==1)).astype(float); raw=p.where(d.season.between(2016,2025)&p.notna(),h)
y=((raw-raw.groupby(d.season).transform('mean'))/raw.groupby(d.season).transform('std')).values
b={k:G.X[:,G.off[k]] for k in G.names if k not in('t:SK','c:coverage/blitz')}; H=Gram(y,b,G.season,fixed=[k for k in G.fixed if k!='t:SK']); sig,se=pickle.load(open('sig_press.pkl','rb'))
def job(a):   # a = (label, train keys, rows)
    lab,tr,te=a; F=Fit(H,tr,sig=sig,se=se).fit(0); r=np.where(np.isin(H.season,te))[0]
    return lab,r,np.column_stack([sum(F.part(k,r) for k in ks) for ks in (['OLc','OLs','t:OL'],['DEFs','DCALL','Dc','t:D'],['QBc','QBs','t:QB'])])
if __name__=='__main__':
    ks=sorted(H.G); A=[k for k in ks if k%1==0]; B=[k for k in ks if k%1]
    J=[('x',A,B),('x',B,A)]
    # honest version for the hold-out test: effects for test half from strictly earlier + other half
    J+=[('t%s'%k,[s for s in ks if int(s)<int(k) or (int(s)==int(k) and s!=k)],[k]) for k in ks if k>=2018]
    with Pool(4) as P: R=P.map(job,J,chunksize=1)
    Z=np.zeros((len(y),3)); 
    for l,r,z in R:
        if l=='x': Z[r]=z
    T=np.full((len(y),3),np.nan)
    for l,r,z in R:
        if l!='x': T[r]=z
    np.savez('zline.npz',Z=Z,T=T,y=y,raw=raw.values); s=d.season.values; m=s>=2018
    print('sd of line part (sd units of pressure)',Z.std(0).round(3)); 
    for nm,z in(('crossfit',Z),('honest',T)):
        q=m; print(nm,'corr with pressure on unseen plays',[round(np.corrcoef(z[q,j],y[q])[0,1],4) for j in range(3)])
