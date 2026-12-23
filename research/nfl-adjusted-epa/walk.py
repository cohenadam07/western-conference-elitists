import os; os.environ['OPENBLAS_NUM_THREADS']='1'
import sys; sys.path.insert(0,'/tmp/w/src'); from model import *; import pickle
from multiprocessing import Pool
m=sys.argv[1]; gf,sf,fr={'pass':('G3.pkl','sig_p.pkl','pass.parquet'),'run':('G_run.pkl','sig_run.pkl','run.parquet'),'rec':('G_rec.pkl','sig_rec.pkl','rec.parquet')}[m]
full=len(sys.argv)>2
G,K,mu=pickle.load(open(gf,'rb')); sig,se=pickle.load(open(sf,'rb')); D=pd.read_parquet(fr); D['who']=D.qb if m=='pass' else D.who
me=('QBc','QBs','t:QB') if m=='pass' else ('ME','MEs')
def job(Y):
    F=Fit(G,[s for s in G.G if s<=Y] if not full else sorted(G.G),sig=sig,se=se).fit(0); r=np.where((G.season==Y)&(D.season_type=='REG').values)[0]
    out=pd.DataFrame({'who':D.who.values[r],'team':D.posteam.values[r],'season':Y,'raw':G.y[r]+mu})
    for k in G.names: out[k]=F.part(k,r)
    # leave-one-game-out defence the site uses today
    x=pd.DataFrame({'g':D.game_id.values[r],'d':D.defteam.values[r],'y':G.y[r]}); a=x.groupby('d').y.agg(['sum','size']); b=x.groupby(['d','g']).y.agg(['sum','size'])
    i=pd.MultiIndex.from_frame(x[['d','g']]); s=(a['sum'].reindex(x.d).values-b['sum'].reindex(i).values)/(a['size'].reindex(x.d).values-b['size'].reindex(i).values); out['loo']=s-x.y.mean()
    # season average of every nuisance part removed, so a league-average situation moves nothing
    for k in list(G.names)+['loo']:
        if k not in me: out[k]-=out[k].mean()
    g=out.groupby(['who','season']); t=g.mean(numeric_only=True); t['n']=g.size(); t['team']=g.team.agg(lambda s:s.value_counts().index[0]); t['teams']=g.team.nunique(); return t.reset_index()
if __name__=='__main__':
    with Pool(4) as P: R=P.map(job,range(2016,2027) if not full else range(2013,2027),chunksize=1)
    pd.concat(R).to_parquet(f'walk_{m}{"_full" if full else ""}.parquet')
