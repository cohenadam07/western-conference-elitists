"""Step 1: every D1-vs-D1 box line with minutes, possessions, opponent strength -> /tmp/w/gw/base.parquet and teamgames.parquet"""
import sys, os; sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
OUT='/tmp/w/gw/'; os.makedirs(OUT,exist_ok=True)
EV=['pts','fgm','fga','fg3m','fg3a','ftm','fta','reb','ast','tov','stl','blk','pf']
def season(s):
    p=cbb.table('player_games',[s]); p=p[(p.non_d1==0)&(p['min']>0)].copy()
    T=cbb.teams(s).set_index('id'); T.index=T.index.astype(str)
    p=p[p.team_id.isin(T.index)&p.opponent_id.isin(T.index)]
    g=p.groupby(['gid','team_id']); t=g[EV+['min']].sum()
    t=t.join(g[['opponent_id','home','neutral','team_pts','opp_pts','date','postseason']].first()).reset_index()
    t=t[(t.team_pts-t.pts).abs()<=0]                                  # the men's points add up to the score
    n=t.groupby('gid').gid.transform('size'); t=t[n==2]
    T['orb']=T.orb.astype(float); 
    t['pe']=t.fga+.475*t.fta+t.tov-(t.fga-t.fgm+.12*t.fta)*t.team_id.map(T.orb)/100
    t['poss']=t.groupby('gid').pe.transform('mean')
    for c in ['adjo','adjd']:
        T[c]=T[c].astype(float); m=T[c].mean() if False else (T[c]*T.gp).sum()/T.gp.sum()
        t['o_'+c]=t.opponent_id.map(T[c])-m; t['t_'+c]=t.team_id.map(T[c])-m
    t['margin']=t.team_pts-t.opp_pts
    t['site']=np.where(t.neutral==1,0,np.where(t.home==1,1,-1))
    t['season']=s
    p=p.merge(t[['gid','team_id','min','poss','site','o_adjo','o_adjd','t_adjo','t_adjd','margin']].rename(columns={'min':'tmin'}),on=['gid','team_id'])
    p['pp']=p['min']*5/p.tmin*p.poss
    keep=['season','gid','date','team_id','opponent_id','player_id','site','neutral','postseason','starter','min','tmin','poss','pp','o_adjo','o_adjd','t_adjo','t_adjd','margin','team_pts','opp_pts']+EV
    p=p[keep]
    for c in p.select_dtypes('float64'): p[c]=p[c].astype('float32')
    for c in p.select_dtypes('int64'): p[c]=p[c].astype('int16')
    return p,t
if __name__=='__main__':
    P,TT=[],[]
    for s in cbb.SEASONS:
        p,t=season(s); P.append(p); TT.append(t)
    P=pd.concat(P,ignore_index=True); TT=pd.concat(TT,ignore_index=True)
    for c in ['season','team_id','opponent_id','player_id']: P[c]=P[c].astype('category')
    P.to_parquet(OUT+'base.parquet'); TT.to_parquet(OUT+'teamgames.parquet')
    c=cbb.table('coaching_games',None,['gid','team','poss']).rename(columns={'team':'team_id','poss':'poss_c'})
    m=TT.merge(c,on=['gid','team_id']); m['poss_c']=m.poss_c.astype(float); m=m.dropna(subset=['poss_c','poss'])
    print(P.shape,TT.shape,'poss est vs tracked: r %.3f mean diff %.2f mae %.2f'%(np.corrcoef(m.poss,m.poss_c)[0,1],(m.poss-m.poss_c).mean(),(m.poss-m.poss_c).abs().mean()))
    print(TT.groupby('season')[['poss','margin','o_adjo','o_adjd']].mean().round(2).tail(4)); print(P.isna().sum()[lambda x:x>0])
