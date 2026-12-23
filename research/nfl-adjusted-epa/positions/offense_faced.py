from common import *
from multiprocessing import Pool
info=P.players(); K=['game_id','play_id','season','week','season_type','posteam','defteam','who','qb','epa_','sack','qb_hit','was_pressure','yards_gained','down']
def one(y):
    s=P.season_plays(y,info); return [design.select(s,k)[K] for k in('pass','run')]
if __name__=='__main__':
    with Pool(3) as p: r=p.map(one,range(2013,2027),chunksize=1)
    o=[]
    for j,k in enumerate(('pass','run')):
        x=pd.concat([q[j] for q in r],ignore_index=True); i,c=pickle.load(open(f'/tmp/w/st/hold_{k}_real.pkl','rb')); assert i.max()==len(x)-1,(i.max(),len(x)); a=pd.concat([x.iloc[i].reset_index(drop=True),c.reset_index(drop=True).add_prefix('f_')],axis=1); a['kind']=k; o.append(a)
        z=a.assign(t=c.drop(columns='def_people').sum(axis=1)); print(k,len(a),c.std().round(4).to_dict(),'corr with epa',round(np.corrcoef(z.t,z.epa_)[0,1],4))
    pd.concat(o,ignore_index=True).to_parquet('faced.parquet')
