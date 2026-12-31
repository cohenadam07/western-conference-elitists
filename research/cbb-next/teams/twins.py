"""Idea 2. Which old team are they? Nearest team-seasons since 2009-10 by how they play and how good they are; and whether what the twins did says anything the rating does not.
As of a morning for both sides: `asof` = regular season only (Selection Sunday) for past teams, so a twin's March is never in its own description."""
import sys; sys.path.insert(0,'/tmp/w/lib'); import json, numpy as np, pandas as pd, cbb
STY=['efg','tov','orb','ftr','oefg','otov','drb','oftr','tempo','r3','or3','ht','exp','gap']
LAB=dict(efg='shooting',tov='turnovers',orb='offensive boards',ftr='free throws',oefg="opponents' shooting",otov='turnovers forced',drb='defensive boards',oftr='fouling',tempo='pace',r3='threes taken',or3='threes allowed',ht='height',exp='experience',gap='a one-man team')
def base():
    T=pd.concat([cbb.teams(s) for s in cbb.SEASONS],ignore_index=True); T['id']=T.id.astype(str); F=pd.read_parquet('/tmp/teams/facts.parquet')[['season','team','ht','exp','star1','gap','ret','new_tr','fr','n1']]; T=T.merge(F,left_on=['season','id'],right_on=['season','team'],how='left')
    P=cbb.table('coaching_programs')[['season','team','ncaa_seed','ncaa_result','coach']]; P['team']=P.team.astype(str); T=T.merge(P.sort_values('ncaa_seed').drop_duplicates(['season','team']),on=['season','team'],how='left')
    X=[]
    for s in cbb.SEASONS:
        d=cbb.table('player_games',[s],['gid','team_id','opponent_id','fga','fg3a','non_d1']); d=d[d.non_d1==0]; q=d.groupby(['gid','team_id','opponent_id'])[['fga','fg3a']].sum().reset_index()
        a=q.groupby('team_id')[['fga','fg3a']].sum(); b=q.groupby('opponent_id')[['fga','fg3a']].sum(); X.append(pd.DataFrame(dict(r3=100*a.fg3a/a.fga,or3=100*b.fg3a/b.fga)).rename_axis('team').reset_index().assign(season=s))
    T=T.merge(pd.concat(X).astype({'team':str}),on=['season','team'],how='left')
    for k in STY+['adjo','adjd','net']:
        T[k]=pd.to_numeric(T[k],errors='coerce'); g=T.groupby('season')[k]; T['z_'+k]=((T[k]-g.transform('mean'))/g.transform('std'))
    return T
def weights(wg=3.,ws=1.): 
    k=['z_adjo','z_adjd']+['z_'+x for x in STY]; return k,np.sqrt(np.r_[wg,wg,np.full(len(STY),ws)*np.array([1,1,1,.6,1,1,1,.6,1.2,1.2,.6,1.2,.6,.8])])
def near(T,q,pool,n=5,**kw):
    k,w=weights(**kw); A=T.loc[pool,k].fillna(0).values*w; d=np.sqrt(((A-T.loc[q,k].fillna(0).values.astype(float)*w)**2).sum(1)); i=np.argsort(d); out=[];seen=set()
    for j in i:
        t=(T.at[pool[j],'id'],T.at[pool[j],'season'])
        out.append((pool[j],d[j])); 
        if len(out)>=n: break
    return out
if __name__=='__main__':
    T=base(); print(T[STY].isna().groupby(T.season).mean().mean(axis=1).round(2).to_dict()); T.to_parquet('/tmp/teams/twin_base.parquet')
    old=np.array(T.index[T.season<='2025-26'])
    for s,n in (('2025-26','Michigan'),('2023-24','UConn'),('2014-15','Kentucky'),('2017-18','Virginia'),('2017-18','Villanova'),('2025-26','Duke'),('2022-23','Purdue'),('2018-19','Texas Tech'),('2016-17','West Virginia'),('2025-26','Arizona'),('2018-19','Duke'),('2020-21','Gonzaga'),('2014-15','Wisconsin'),('2026-27','Illinois'),('2026-27','Duke'),('2026-27','Houston'),('2026-27','Michigan'),('2026-27','Purdue')):
        q=T.index[(T.season==s)&(T.name==n)][0]; pool=old[(T.loc[old,'season'].values!=s)]
        print(s,n,round(T.net[q],1),'->',[(T.season[i],T.name[i],T.ncaa_result[i],round(d,1)) for i,d in near(T,q,pool,6)])
