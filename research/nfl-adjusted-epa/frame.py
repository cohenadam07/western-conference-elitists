import sys,os,re,numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
sys.path.insert(0,'/home/user/western-conference-elitists/pipeline/football')
import play_callers as pc
R='raw/'
C='''play_id game_id home_team away_team season_type week posteam defteam yardline_100 half_seconds_remaining game_seconds_remaining game_half qtr down goal_to_go ydstogo desc play_type yards_gained shotgun no_huddle qb_dropback qb_kneel qb_spike qb_scramble air_yards yards_after_catch run_location run_gap score_differential wp epa qb_epa air_epa yac_epa comp_yac_epa xyac_epa sack qb_hit complete_pass interception fumble fumble_lost penalty touchdown two_point_attempt passer_player_id receiver_player_id rusher_player_id season cp cpoe weather temp wind roof surface location home_coach away_coach aborted_play success xpass vegas_wp spread_line drive posteam_timeouts_remaining'''.split()
pl=pd.read_csv(R+'players.csv',low_memory=False)
pos=dict(zip(pl.gsis_id,pl.position)); p2g=pl.dropna(subset=['pfr_id']).drop_duplicates('pfr_id').set_index('pfr_id').gsis_id.to_dict()
name=dict(zip(pl.gsis_id,pl.display_name))
OLP={'T','G','C','OL','OT','OG','LS'}; SK={'WR','TE','RB','FB','HB'}
gm=pd.read_csv(R+'games.csv',low_memory=False); gm=pc.fix_head_coaches(gm).set_index('game_id')
norm={'OAK':'LV','SD':'LAC','STL':'LA','JAC':'JAX','LAR':'LA','ARZ':'ARI','BLT':'BAL','CLV':'CLE','HST':'HOU','SL':'LA'}
def build(y):
    d=pd.read_parquet(R+f'pbp_{y}.parquet',columns=C)
    num=['qb_dropback','qb_scramble','qb_kneel','qb_spike','two_point_attempt','sack','aborted_play','interception','fumble','fumble_lost','complete_pass','penalty','goal_to_go','no_huddle','shotgun']
    for c in num: d[c]=pd.to_numeric(d[c],errors='coerce').fillna(0)
    threw=d.passer_player_id[d.play_type=='pass'].value_counts()
    s=(d.qb_scramble==1)&(d.play_type=='run')&d.rusher_player_id.isin(threw.index[threw>=5]); d.loc[s,'qb_dropback']=1
    d=d[d.play_type.isin(['pass','run'])&(d.qb_kneel==0)&(d.qb_spike==0)&(d.two_point_attempt==0)&d.posteam.notna()&d.defteam.notna()&d.epa.notna()].copy()
    # participation or snap shares
    f=R+f'part_{y}.parquet'
    if os.path.exists(f):
        p=pd.read_parquet(f).rename(columns={'nflverse_game_id':'game_id'})
        p['play_id']=p.play_id.astype(float)
        keep=['game_id','play_id','offense_players','defense_players','offense_personnel','offense_formation','defenders_in_box','number_of_pass_rushers','time_to_throw','was_pressure','route','defense_man_zone_type','defense_coverage_type']
        d['play_id']=d.play_id.astype(float); d=d.merge(p[keep].drop_duplicates(['game_id','play_id']),on=['game_id','play_id'],how='left')
    f=R+f'ftn_{y}.csv'
    if os.path.exists(f):
        t=pd.read_csv(f,low_memory=False).rename(columns={'nflverse_game_id':'game_id','nflverse_play_id':'play_id'})
        t['play_id']=t.play_id.astype(float); 
        k=['n_defense_box','is_motion','is_play_action','is_screen_pass','is_rpo','is_trick_play','is_qb_out_of_pocket','is_interception_worthy','is_throw_away','read_thrown','is_catchable_ball','is_contested_ball','is_created_reception','is_drop','n_blitzers','n_pass_rushers','is_qb_fault_sack','n_offense_backfield','qb_location']
        d['play_id']=d.play_id.astype(float); d=d.merge(t[['game_id','play_id']+k].drop_duplicates(['game_id','play_id']),on=['game_id','play_id'],how='left')
        ok=d.groupby('game_id').n_pass_rushers.transform('sum')>20
        d['ftn_ok']=(ok&d.n_defense_box.notna()).astype(int)
    d['isdb']=(d.qb_dropback==1).astype(int)
    d['isrun']=((d.play_type=='run')&(d.qb_scramble==0)&(d.aborted_play==0)&(d.isdb==0)).astype(int)
    d['qb']=d.passer_player_id.where(d.passer_player_id.notna(),d.rusher_player_id).where(d.isdb==1)
    # quarterback of runs: most common passer of that team-game-drive -> fill
    d=d.sort_values(['game_id','play_id'])
    d['qbf']=d.groupby(['game_id','posteam']).qb.ffill(); d['qbf']=d.qbf.fillna(d.groupby(['game_id','posteam']).qb.bfill())
    g=gm.reindex(d.game_id); home=(d.posteam==d.home_team).values
    d['neutral']=(g.location.values=='Neutral').astype(int)
    d['is_home']=np.where(d.neutral==1,0,np.where(home,1,-1))
    d['rest']=np.where(home,g.home_rest.values,g.away_rest.values); d['opp_rest']=np.where(home,g.away_rest.values,g.home_rest.values)
    d['hc']=np.where(home,g.home_coach.values,g.away_coach.values); d['dhc']=np.where(home,g.away_coach.values,g.home_coach.values)
    d['gametime']=g.gametime.values; d['weekday']=g.weekday.values; d['referee']=g.referee.values
    o={k:(pc.caller(y,k[0],'O',k[1]) or (None,))[0] for k in {(a,b) for a,b in zip(d.posteam,d.week)}}
    q={k:(pc.caller(y,k[0],'D',k[1]) or (None,))[0] for k in {(a,b) for a,b in zip(d.defteam,d.week)}}
    d['ocall']=[o[(a,b)] for a,b in zip(d.posteam,d.week)]; d['dcall']=[q[(a,b)] for a,b in zip(d.defteam,d.week)]
    d['ocall']=d.ocall.fillna(d.hc); d['dcall']=d.dcall.fillna(d.dhc)
    for c in ['posteam','defteam']: d[c]=d[c].replace(norm)
    return d
if __name__=='__main__':
    for y in range(int(sys.argv[1]),int(sys.argv[2])+1):
        d=build(y); d.to_parquet(f'fr_{y}.parquet')
        print(y,len(d),'db',d.isdb.sum(),'run',d.isrun.sum(),'part',round(d.offense_players.notna().mean(),3) if 'offense_players' in d else None,
          'n_off11', round((d.offense_players.fillna('').str.count(';')==10).mean(),3) if 'offense_players' in d else None, 'ftn',round(d.ftn_ok.mean(),3) if 'ftn_ok' in d else None, 'xyac',round(d.xyac_epa[(d.complete_pass==1)].notna().mean(),3), flush=True)
