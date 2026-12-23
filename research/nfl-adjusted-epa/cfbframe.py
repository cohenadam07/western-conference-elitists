import sys; sys.path.insert(0,'/tmp/w/src'); import pandas as pd,numpy as np,pyarrow.parquet as pq
W=['game_id','season','week','seasonType','period','pass','rush','sack','int','penalty_flag','start.down','start.distance','start.yardsToEndzone','start.pos_team.id','start.def_pos_team.id','start.is_home','start.pos_score_diff','start.adj_TimeSecsRem','start.TimeSecsRem','start.pos_team_spread','EPA','qb_epa','passer_player_id','rusher_player_id','receiver_player_id','passer_player_name','rusher_player_name','receiver_player_name','start.pos_team.name','start.def_pos_team.name','wp_before','scrimmage_play','type.text','sack_player_id','homeTeamId']
o=[]
for y in range(2016,2027):
    n=set(pq.read_schema(f'/tmp/w/cfb/p_{y}.parquet').names); d=pd.read_parquet(f'/tmp/w/cfb/p_{y}.parquet',columns=[c for c in W if c in n]); d['season']=y
    d=d[(d['pass'].astype(bool)|d['rush'].astype(bool))&d.EPA.notna()&d['start.down'].between(1,4)]; d['wk']=d.week+np.where(d.seasonType.astype(str).isin(['3','post','postseason']),20,0)
    print(y,len(d),'pass',int(d['pass'].sum()),'passer id',round(d.passer_player_id[d['pass'].astype(bool)].notna().mean(),3),'rusher id',round(d.rusher_player_id[d['rush'].astype(bool)].notna().mean(),3),'recv',round(d.receiver_player_id[d['pass'].astype(bool)].notna().mean(),3),'epa',round(d.EPA[d['pass'].astype(bool)].mean(),3),round(d.EPA.std(),2),flush=True); o.append(d)
d=pd.concat(o); 
for c in d.columns:
    if d[c].dtype==object: d[c]=d[c].astype(str).where(d[c].notna())
d.to_parquet('/tmp/w/cfb/all.parquet')
