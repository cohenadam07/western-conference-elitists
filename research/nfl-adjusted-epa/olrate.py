import os; os.environ['OPENBLAS_NUM_THREADS']='4'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle,copy
from multiprocessing import Pool
G,K,mu=pickle.load(open('G3.pkl','rb')); d=pd.read_parquet('pass.parquet',columns=['season','was_pressure','qb_hit','sack','who'] if False else ['season','was_pressure','qb_hit','sack'])
p=pd.to_numeric(d.was_pressure.astype('object').map({True:1,False:0,1.0:1,0.0:0}),errors='coerce'); h=((d.qb_hit.fillna(0)==1)|(d.sack==1)).astype(float); y=p.where(d.season.between(2016,2025)&p.notna()&~(p.groupby(d.season).transform('mean')<.05),h)
if __name__=='__main__': print(y.groupby(d.season).mean().round(3).to_dict())
y=((y-y.groupby(d.season).transform('mean'))/y.groupby(d.season).transform('std')).values
b={k:G.X[:,G.off[k]] for k in G.names if k!='t:SK' and k!='c:coverage/blitz'}
H=Gram(y,b,G.season,fixed=[k for k in G.fixed if k!='t:SK'])
def job(a):
    Y,sig,se=a; from threadpoolctl import threadpool_limits; threadpool_limits(1); F=Fit(H,[s for s in H.G if s<Y],sig=sig,se=se).fit(0); t=K['t:OL']; return pd.DataFrame({'gsis_id':K['OLc'],'prate':-F.b[H.off['OLc']],'season':Y})
if __name__=='__main__':
    s0=pickle.load(open('sig_press.pkl','rb')); F=Fit(H,sorted(H.G),sig=s0[0],se=s0[1]); t=time.time()
    for i in range(6):
        F.fit(1,probes=4,relax=1.4)
        if time.time()-t>75: break
    print(i,round(F.se,3),{k:round(v**.5,4) for k,v in F.sig.items() if k[1]!=':'}); pickle.dump((F.sig,F.se),open('sig_press.pkl','wb'))
    with Pool(4) as P: R=pd.concat(P.map(job,[(Y,F.sig,F.se) for Y in range(2014,2027)],chunksize=1))
    T=pd.read_parquet('talent2.parquet'); T=T.drop(columns=[c for c in ('prate',) if c in T]).merge(R,on=['gsis_id','season'],how='left'); T['prate']=T.prate.fillna(0); T.to_parquet('talent2.parquet')
    x=T[(T.season==2026)].sort_values('prate',ascending=False).head(14); print([(NAME[i],round(r,3)) for i,r in zip(x.gsis_id,x.prate)])
