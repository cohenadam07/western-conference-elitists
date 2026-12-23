# one row per defender per game: charted pressures and coverage, his snaps, and the pass plays and runs he was on for
import pandas as pd,numpy as np,sys,os; sys.path.insert(0,'/tmp/w/pos'); from common import *
info=P.players(); pf=info.dropna(subset=['pfr_id']).drop_duplicates('pfr_id').set_index('pfr_id').gsis_id; out=[];pl=[]
for y in range(2018,2027):
    s=P.season_plays(y,info); s['row']=np.arange(len(s)); f=P.on_field(s,y,info); f=f[f.side=='D']
    f=f.merge(s[['row','game_id','defteam','posteam','isdb','isrun','qb','down','week','season_type']],on='row')
    g=f.groupby(['p','game_id']).agg(team=('defteam','first'),opp=('posteam','first'),week=('week','first'),st=('season_type','first'),ps=('w',lambda w:0)).reset_index()
    for k in('isdb','isrun'): g[k]=(f.w*f[k]).groupby([f.p,f.game_id]).sum().reindex(pd.MultiIndex.from_frame(g[['p','game_id']])).values
    a=pd.read_csv(f'/tmp/w/adv/def_{y}.csv'); a['p']=a.pfr_player_id.map(pf); print(y,'unmatched',a.p.isna().sum(),'of',len(a),flush=True); a=a.dropna(subset=['p']).drop_duplicates(['p','game_id'])
    c=[k for k in a if k.startswith('def_') and k not in('def_completion_pct','def_yards_allowed_per_cmp','def_yards_allowed_per_tgt','def_passer_rating_allowed','def_missed_tackle_pct')]
    g=g.merge(a[['p','game_id']+c],on=['p','game_id'],how='left'); g[c]=g[c].fillna(0); g['season']=y; out.append(g.drop(columns='ps'))
    s=s.drop(columns=['offense_players','defense_players']); pl.append(s[['game_id','play_id','season','week','season_type','posteam','defteam','qb','isdb','isrun','epa','qb_epa','sack','qb_hit','was_pressure','down','ydstogo','yards_gained','receiver']])
d=pd.concat(out); d['pos']=d.p.map(info.set_index('gsis_id').position); d.to_parquet('dg.parquet'); pd.concat(pl).to_parquet('plays.parquet'); print(d.pos.value_counts().head(20).to_dict(),len(d))
