from common import *
from multiprocessing import Pool
info=P.players()
def one(y):
    s=P.season_plays(y,info); f=P.on_field(s,y,info); f=f.merge(s[['game_id','play_id']].rename_axis('row').reset_index(),on='row').drop(columns='row'); f['season']=y; f.to_parquet(f'onf_{y}.parquet'); return len(f)
if __name__=='__main__':
    with Pool(3) as p: print(p.map(one,range(2018,2027),chunksize=1))
