"""Shared pieces: games, conference tournaments found from results, team info."""
import sys, functools, json, os
sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
@functools.lru_cache(None)
def prog():
    p=cbb.table('coaching_programs'); p['team']=p.team.astype(str)
    q=p.sort_values('season').groupby(['season','team']).agg(seed=('ncaa_seed','max'),res=('ncaa_result','first'),ap_pre=('ap_pre','min'),coach=('coach','last')).reset_index()
    return q
@functools.lru_cache(None)
def games(s):
    g=cbb.table('games',[s]); g=g[g.non_d1==0].copy()
    for c in ('gid','home','away'): g[c]=g[c].astype(str)
    c=conf(s); g['hc'],g['ac']=g.home.map(c),g.away.map(c); g['m']=g.home_pts-g.away_pts
    return g.sort_values(['date','gid']).reset_index(drop=True)
@functools.lru_cache(None)
def teams(s): return cbb.teams(s).assign(id=lambda x:x.id.astype(str)).set_index('id')
def conf(s): return teams(s).conf.astype(str).to_dict()
@functools.lru_cache(None)
def conf_tourneys(s):
    """{conf: dict(games, champ, start)}: the longest knockout at the end of a conference's season (games = teams-1, one loss each)."""
    g=games(s); g=g[(g.postseason==0)&(g.date>=f'{int(s[:4])+1}-02-24')&(g.hc==g.ac)]; out={}
    for c,x in g.groupby('hc'):
        best=None
        if c=='12':          # the Ivy League: no tournament before 2016-17, then its top four
            if s<'2016-17': continue
            x=x.tail(3)
        for d in sorted(x.date.unique())[::-1]:
            y=x[x.date>=d]; los=np.where(y.m>0,y.away,y.home); win=np.where(y.m>0,y.home,y.away); T=set(los)|set(win)
            if len(set(los))==len(y) and len(T)==len(y)+1:
                last=y[y.date==y.date.max()]
                if len(last)==1: best=dict(games=y,champ=(T-set(los)).pop(),start=pd.Timestamp(d),n=len(T))
        if best: out[c]=best
    return out
if __name__=='__main__':
    p=prog()
    for s in cbb.SEASONS[:-1]:
        t=conf_tourneys(s); f=set(p[(p.season==s)&p.seed.notna()].team); nm=teams(s).name
        bad=[(c,nm.get(v['champ']),v['n']) for c,v in t.items() if v['champ'] not in f]
        print(s,len(set(conf(s).values())),'confs',len(t),'tourneys; sizes',sorted(v['n'] for v in t.values()),'champ not in field:',bad)
