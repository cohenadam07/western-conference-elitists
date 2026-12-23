import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
from multiprocessing import Pool
G,K,mu=pickle.load(open('G_rec.pkl','rb')); sig,se=pickle.load(open('sig_rec.pkl','rb'))
def job(Y):
    F=Fit(G,[s for s in G.G if s<Y],sig=sig,se=se).fit(0); D=pd.read_parquet('rec.parquet',columns=['who','season']); 
    return pd.DataFrame({'gsis_id':K['ME'],'rate':F.b[G.off['ME']],'season':Y})
if __name__=='__main__':
    with Pool(4) as P: R=pd.concat(P.map(job,range(2014,2027),chunksize=1))
    T=pd.read_parquet('talent.parquet')
    tg=pd.concat([pd.read_csv(f'/tmp/w/raw/reg_{y}.csv',low_memory=False,usecols=['player_id','targets','games','recent_team']).assign(season=y) for y in range(2010,2027)]); tg['tt']=tg.groupby(['season','recent_team']).targets.transform('sum')/17; tg['ts']=tg.targets/tg.tt/17
    p=0;w=0
    for j,q in enumerate((1,.6,.35),1): 
        m=tg.assign(season=tg.season+j).groupby(['player_id','season']).ts.sum(); i=pd.MultiIndex.from_frame(T[['gsis_id','season']]); p=p+m.reindex(i).fillna(0).values*q; w+=q
    T['tshare']=p/w; T=T.drop(columns=[c for c in ('rate',) if c in T]).merge(R,on=['gsis_id','season'],how='left'); T['rate']=T.rate.fillna(0); T.to_parquet('talent2.parquet')
    x=T[(T.season==2026)&(T.rate!=0)].sort_values('rate',ascending=False).head(14); print([(NAME[i],round(r,3),round(t,2)) for i,r,t in zip(x.gsis_id,x.rate,x.tshare)])
