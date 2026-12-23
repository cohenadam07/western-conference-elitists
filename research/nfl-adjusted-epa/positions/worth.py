# what a box line is worth: EPA of a target from catch, yards, touchdown, interception; EPA of a sack, hit, hurry
import pandas as pd,numpy as np
p=pd.concat([pd.read_parquet(f'/tmp/w/pr/pbp/pbp_{y}.parquet',columns=['season','game_id','play_id','play_type','sack','qb_hit','epa','qb_epa','complete_pass','yards_gained','pass_touchdown','interception','receiver_player_id','down','ydstogo','two_point_attempt','fumble_lost','defteam','qb_dropback','air_yards']) for y in range(2018,2027)])
t=p[(p.play_type=='pass')&p.receiver_player_id.notna()&(p.sack==0)&p.epa.notna()&(p.two_point_attempt==0)]
X=np.column_stack([np.ones(len(t)),t.complete_pass,t.yards_gained*t.complete_pass,t.pass_touchdown,t.interception]).astype(float); b,*_=np.linalg.lstsq(X,t.epa,rcond=None); r=t.epa-X@b
print('target: base, catch, yard, td, int',b.round(3),'R2',round(1-r.var()/t.epa.var(),3)); 
# charted targets against thrown targets, and how the charted game totals line up
d=pd.read_parquet('dg.parquet'); c=d.groupby('season')[['def_targets','def_completions_allowed','def_yards_allowed','def_receiving_td_allowed','def_ints','def_sacks','def_times_hitqb','def_times_hurried']].sum(); q=t.groupby('season').agg(tg=('epa','size'),cp=('complete_pass','sum'),yd=('yards_gained','sum'),td=('pass_touchdown','sum'),i=('interception','sum')); print(c.join(q).astype(int).to_string())
pl=pd.read_parquet('plays.parquet'); z=pl[pl.isdb&pl.was_pressure.notna()].copy(); z['pr']=z.was_pressure.astype(str).str.lower().eq('true'); z['k']=np.where(z.sack==1,'sack',np.where(z.qb_hit==1,'hit',np.where(z.pr,'pressure only','clean'))); print(z.groupby('k').qb_epa.agg(['mean','size'])); print(z.groupby(['season','k']).qb_epa.mean().unstack().round(2))
