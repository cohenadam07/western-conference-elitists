import sys; sys.path.insert(0,'/tmp/w/src'); from model import *
t0=time.time(); d=load(2013,2026); d=d[d.isdb==1].reset_index(drop=True); d=d[d.qb.notna()&d.qb_epa.notna()].reset_index(drop=True); n=len(d); print(n)
L=lineups(d); print('lineups',len(L),round(time.time()-t0)); print(L.groupby(['side','g']).w.sum()/n)
L=L[~((L.side==0)&(L.p==d.qb.values[L.row]))]
d.to_parquet('pass.parquet'); L.to_parquet('passL.parquet')
