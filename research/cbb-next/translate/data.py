"""Builds one row per player-season and one row per pair of seasons (this one, the next one he played). Cached in /tmp/w/translate."""
import sys,os; sys.path.insert(0,'/tmp/w/lib')
import cbb,numpy as np,pandas as pd
OUT='/tmp/w/translate/'; os.makedirs(OUT,exist_ok=True)
S=cbb.SEASONS; yr=lambda s:int(s[:4])
def team_levels():
    T=pd.concat([cbb.teams(s)[['id','name','conf','net','season']] for s in S],ignore_index=True)
    T['conf_net']=T.groupby(['season','conf']).net.transform('mean')          # actual level this season
    # known before the season: last season's rating of each team; conference = mean of this year's members last year
    prev=T[['id','season','net']].copy(); prev['y']=prev.season.map(yr)+1
    T['y']=T.season.map(yr); T=T.merge(prev[['id','y','net']].rename(columns={'net':'net_p'}),on=['id','y'],how='left')
    gap=T.y==2013; p11=T[T.season=='2010-11'].set_index('id').net                # 2011-13 not held: use 2010-11
    T.loc[gap,'net_p']=T.loc[gap,'id'].map(p11)
    T['conf_p']=T.groupby(['season','conf']).net_p.transform('mean')
    T['conf_p']=T.conf_p.fillna(T.conf_net); T['net_p']=T.net_p.fillna(T.conf_p-4)   # a new D1 team: below its league
    return T
def seasons():
    out=[]
    for s in S:
        p=cbb.players(s,'r').copy()
        g=cbb.table('player_games',[s]); g=g[(g.non_d1==0)&(g['min']>0)]
        a=g.groupby('player_id')[['min','pts','fgm','fga','fg3m','fg3a','ftm','fta','reb','ast','tov','stl','blk','pf']].sum(); a['g']=g.groupby('player_id').size()
        tg=g.groupby('team_id').gid.nunique()
        a.columns=['b_'+c for c in a.columns]
        p=p.merge(a,left_on='id',right_index=True,how='left'); p['tg']=p.team.map(tg)
        q=p.S_poss.where(p.S_poss>0)
        d=pd.DataFrame({'season':s,'id':p.id,'name':p.name,'team':p.team,'pos':p.pos,'cls':p.cls,'age':p.age,'ht':p.ht,'stars':p.stars,'qual':p.qual,
          'gp':p.b_g,'tg':p.tg,'mins':p.b_min,'poss':p.S_poss,
          'mpg':p.b_min/p.b_g,'ppg':p.b_pts/p.b_g,'rpg':p.b_reb/p.b_g,'apg':p.b_ast/p.b_g,
          'share':100*p.b_min/(40*p.tg),
          'pts70':70*p.pts,'usg':p.usg,'ts':p.ts,'fg3':p.fg3,'fg2':p.fg2,'ft':p.ft,'tpar':p.tpar,'fg3a70':70*p.S_n_fg3a/q,
          'ast70':70*p.ast,'tov':p.tov_pct,'reb70':70*p.reb,'orb':p.orb_pct,'drb':p.drb_pct,'stl':p.stl_pct,'blk':p.blk_pct,'pf70':70*p.pf,
          'prtg':p.prtg,'prtg_o':p.prtg_o,'prtg_d':p.prtg_d,
          'n_fg3':p.S_n_fg3a,'n_fg2':p.S_n_fg2a,'n_ft':p.S_n_fta,'n_ts':p.S_n_tsa/2 if 'S_n_tsa' in p else np.nan,'n_u':p.S_n_u,
          'c_ts':50*p.b_pts/(p.b_fga+.44*p.b_fta).replace(0,np.nan),'c_fg2':100*(p.b_fgm-p.b_fg3m)/(p.b_fga-p.b_fg3a).replace(0,np.nan),'c_fg3':100*p.b_fg3m/p.b_fg3a.replace(0,np.nan),
          'c_pts40':40*p.b_pts/p.b_min,'c_ast40':40*p.b_ast/p.b_min,'c_reb40':40*p.b_reb/p.b_min,
          # box-only line, no team in it: John Hollinger's game score per 40 minutes
          'gs40':40*(p.b_pts+.4*p.b_fgm-.7*p.b_fga-.4*(p.b_fta-p.b_ftm)+.4*p.b_reb+.7*p.b_ast+p.b_stl+.7*p.b_blk-.4*p.b_pf-p.b_tov)/p.b_min})
        out.append(d[d.gp>0])
    P=pd.concat(out,ignore_index=True); P['y']=P.season.map(yr)
    T=team_levels()[['id','season','name','conf','net','conf_net','net_p','conf_p']].rename(columns={'id':'team','name':'tname'})
    P=P.merge(T,on=['team','season'],how='left')
    return P.sort_values(['id','y','mins']).drop_duplicates(['id','y'],keep='last').reset_index(drop=True)
def pairs(P):
    a=P.copy(); b=P.copy()
    prev=P.copy(); 
    k=['id','y']; a['ny']=a.groupby('id').y.shift(-1); a=a[a.ny.notna()&((a.ny-a.y)<=2)]
    b=b.rename(columns={c:c+'1' for c in b.columns if c!='id'})
    d=a.merge(b,left_on=['id','ny'],right_on=['id','y1'])
    q=prev[['id','y','mins','poss','n_fg3','n_fg2','n_ft','n_ts','n_u']+STATS].copy(); q['y']+=1; q=q.rename(columns={c:c+'_b' for c in q.columns if c not in('id','y')})
    d=d.merge(q,on=['id','y'],how='left')
    d['move']=(d.team!=d.team1).astype(int); d['gap']=(d.y1-d.y-1).astype(int)
    return d[(d.move==1)|(d.gap==0)].reset_index(drop=True)
STATS=['mpg','ppg','rpg','apg','share','pts70','usg','ts','fg3','fg3a70','fg2','ft','ast70','tov','reb70','orb','drb','stl','blk','pf70','prtg','prtg_o','prtg_d','gs40']
if __name__=='__main__':
    P=seasons(); P.to_pickle(OUT+'P.pkl'); d=pairs(P); d.to_pickle(OUT+'D.pkl')
    print(len(P),len(d)); print(P[STATS].describe().T.round(2).to_string())
    print('missing levels',d.net_p1.isna().sum(),d.conf_p1.isna().sum())
    e=d[(d.mins>=300)]; print(e.groupby(['season1','move','gap']).size().unstack([1,2]))
    print('site vs box: ts',P[P.mins>300][['ts','c_ts']].corr().iloc[0,1],(P.ts-P.c_ts)[P.mins>300].abs().median())
