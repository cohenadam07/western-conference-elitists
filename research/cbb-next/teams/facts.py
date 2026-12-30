"""Idea 1, step 1. Roster facts by team-season, at season's end (or to date), and the same facts as they stood on a morning.
facts(season, upto=None): only games before `upto` count for minutes and starts; height, class and how he arrived are fixed labels.
As-of player rating: the site's prtg is a season's-end number, so mid-season tests use `boxrate`, a box-score stand-in fit on EARLIER seasons."""
import sys; sys.path.insert(0,'/tmp/w/lib')
import functools, numpy as np, pandas as pd, cbb
CL={'Fr':1,'So':2,'Jr':3,'Sr':4,'Gr':5}
BOX=['pts','fgm','fga','fg3m','fg3a','ftm','fta','reb','ast','tov','stl','blk','pf']
def prev(s):
    y=int(s[:4])-1; return f'{y}-{str(y+1)[2:]}'
@functools.lru_cache(4)
def logs(s):
    c=['season','team_id','player_id','gid','date','min','starter','non_d1']+BOX
    d=cbb.table('player_games',[s],c); d=d[d['min']>0].drop_duplicates(['gid','team_id','player_id']); 
    d['team_id']=d.team_id.astype(str); d['player_id']=d.player_id.astype(str); return d
@functools.lru_cache(None)
def moves():
    m=cbb.table('coaching_roster_moves',None,['season','team','player','source','from_team']); m['team']=m.team.astype(str); m['player']=m.player.astype(str)
    return m.drop_duplicates(['season','team','player'])
def men(s,upto=None):
    """one row a man a team: minutes, share of the team's games he could have played x 40, height, class, arrival"""
    d=logs(s)
    if upto is not None: d=d[d.date<pd.Timestamp(upto)]
    tm=d.groupby(['team_id','gid'])['min'].sum().groupby('team_id').agg(['sum','size']).rename(columns={'sum':'tmin','size':'tg'})
    a=d.groupby(['team_id','player_id']); m=a[['min']+BOX].sum(); ok=d.groupby(['gid','team_id']).starter.transform('sum')==5      # only games whose five starters are all listed (a quarter of 2009-11 list none)
    m['bmin']=d[ok&(d.starter==0)].groupby(['team_id','player_id'])['min'].sum(); m['bmin']=m.bmin.fillna(0); m['okmin']=d[ok].groupby(['team_id','player_id'])['min'].sum(); m['okmin']=m.okmin.fillna(0); m['g']=a.size(); m=m.reset_index().join(tm,on='team_id')
    p=cbb.players(s); p=p.assign(id=p.id.astype(str),team=p.team.astype(str)).drop_duplicates('id').set_index('id')
    for k in ('name','cls','ht','pos','prtg','age'): m[k]=m.player_id.map(p[k])
    m['c']=m.cls.map(CL); v=moves(); v=v[v.season==s].set_index(['team','player']).source
    m['src']=v.reindex(pd.MultiIndex.from_frame(m[['team_id','player_id']])).values
    m['share']=m['min']/m.tmin; m['season']=s
    return m
def end(m,frac,tall):
    """mean height of the tallest (or shortest) `frac` of the team's minutes: 0.4 = the two biggest spots on the floor"""
    x=m.dropna(subset=['ht']).sort_values('ht',ascending=not tall); w=x['min'].values.astype(float); T=w.sum()*frac
    c=np.minimum(np.cumsum(w),T); u=np.diff(np.r_[0,c]); return float((u*x.ht.values).sum()/T)
def facts(s,upto=None,rate='prtg',M=None):
    M=men(s,upto) if M is None else M; pm=None
    if prev(s) in cbb.SEASONS:
        q=logs(prev(s)); q=q.groupby(['team_id','player_id'])['min'].sum(); pm=q
    out=[]
    for t,m in M.groupby('team_id'):
        T=m['min'].sum(); known=lambda k:m.loc[m[k].notna(),'min'].sum()/T
        r=dict(season=s,team=t,games=int(m.tg.iloc[0]))
        r['ht'],r['ht_big'],r['ht_small']=(np.average(m.ht[m.ht.notna()],weights=m['min'][m.ht.notna()]),end(m,.4,True),end(m,.4,False)) if known('ht')>.8 else (np.nan,)*3
        r['exp']=np.average(m.c[m.c.notna()],weights=m['min'][m.c.notna()]) if known('c')>.7 else np.nan
        for k,z in (('ret','returning'),('new_tr','transfer')): r[k]=100*m.loc[m.src==z,'min'].sum()/T if known('src')>.9 else np.nan
        r['fr']=100*m.loc[m.cls=='Fr','min'].sum()/T if known('cls')>.7 else np.nan
        r['bench']=100*m.bmin.sum()/m.okmin.sum() if m.okmin.sum()>.5*T else np.nan
        if pm is not None and t in pm.index.get_level_values(0):
            q=pm[t]; r['back']=100*q[q.index.isin(m.player_id)].sum()/q.sum()
        else: r['back']=np.nan
        v=(m[rate].fillna(-6)*m['min']/T*5); v=v.sort_values(ascending=False); pos=v.clip(lower=0).sum()
        r['top1_pts'],r['top2_pts'],r['sum_pts'],r['pos_pts']=v.iloc[0],v.iloc[1],v.sum(),pos
        r['star1']=100*max(v.iloc[0],0)/pos if pos>0 else np.nan; r['star2']=100*v.iloc[:2].clip(lower=0).sum()/pos if pos>0 else np.nan
        r['gap']=v.iloc[0]-v.iloc[1:5].mean(); r['p1'],r['p2']=m.player_id[v.index[0]],m.player_id[v.index[1]]
        r['n1'],r['n2']=m.name[v.index[0]],m.name[v.index[1]]
        r['cls_known']=100*known('c'); r['ht_known']=100*known('ht'); out.append(r)
    return pd.DataFrame(out)
if __name__=='__main__':
    d1={s:cbb.teams(s).assign(id=lambda x:x.id.astype(str)).set_index('id') for s in cbb.SEASONS}
    F=[]
    for s in cbb.SEASONS:
        f=facts(s); f=f[f.team.isin(d1[s].index)]; f['name']=f.team.map(d1[s].name); f['conf']=f.team.map(d1[s].conf); f['net']=f.team.map(d1[s].net); F.append(f)
    F=pd.concat(F,ignore_index=True); F.to_parquet('/tmp/teams/facts.parquet')
    print(F.groupby('season')[['ht','ht_big','ht_small','exp','ret','back','new_tr','fr','bench','star1','star2','gap','cls_known']].mean().round(1).to_string())
    print(F.isna().sum()[lambda x:x>0]); print('sum of parts vs net',np.corrcoef(F.sum_pts,F.net)[0,1],(F.sum_pts-F.net).describe().round(2).to_dict())
    for s,n in (('2025-26','Duke'),('2014-15','Kentucky'),('2014-15','Duke'),('2025-26','Michigan'),('2026-27','Michigan')):
        print(F[(F.season==s)&(F.name==n)].round(1).T.squeeze().to_dict())
