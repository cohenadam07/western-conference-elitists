"""Shared base for the flow studies: one row per possession start with the rebuilt home margin. Cached in /tmp/flow."""
import sys,os; sys.path.insert(0,'/tmp/w/lib'); import cbb,pandas as pd,numpy as np
C='/tmp/flow/'; os.makedirs(C,exist_ok=True)
SE={'2023-24':0,'2024-25':1,'2025-26':2,'2026-27':3}
def games(s):
    """D1 v D1 games with mu = pregame expected home margin (closing spread, else the site's own walk-forward prediction)."""
    g=cbb.table('games',[s]); g=g[g.non_d1==0].copy()
    x=cbb.J('predictions/games-replay-'+s); T=[t[0] for t in x['teams']]
    r={(x['days'][d],T[h],T[a]):m/10 for d,h,a,m in zip(x['d'],x['h'],x['a'],x['m'])}
    g['ours']=[r.get((str(d)[:10],h,a),np.nan) for d,h,a in zip(g.date,g.home,g.away)]
    c=cbb.table('coaching_games',[s]).dropna(subset=['spread']); sp={(a,b):v for a,b,v in zip(c.gid,c.team,c.spread)}
    g['line']=(-g.home_spread).fillna(pd.Series([-sp.get((a,b),np.nan) for a,b in zip(g.gid,g.home)],index=g.index))
    g['mu']=g.line.fillna(g.ours); g['fin']=g.home_pts-g.away_pts; g['win']=(g.fin>0).astype(int)
    return g
def states(s,refresh=False):
    f=C+f'states-{s}.parquet'
    if os.path.exists(f) and not refresh: return pd.read_parquet(f)
    g=games(s).set_index('gid')
    p=cbb.table('possessions',[s]); p=p[p.gid.isin(g.index)].copy()
    p['home']=(p.team_id==p.gid.map(g.home)).astype(int)
    p=p.sort_values(['gid','period','start','end','first_action'],ascending=[True,True,False,False,False],kind='stable')
    # home margin before the possession, two ways: the table's own column, and adding up the points
    p['m']=np.where(p.home==1,p.margin,-p.margin); sp=np.where(p.home==1,p.pts,-p.pts); p['sp']=sp
    cs=p.groupby('gid').sp.cumsum(); p['m2']=cs-p.sp
    p['left']=np.where(p.period<=2,p.start+1200*(p.period==1),p.start); p['ot']=(p.period>2).astype(int)
    p['n']=p.groupby('gid').cumcount()
    for c in ('mu','win','fin'): p[c]=p.gid.map(g[c])
    tot=cs.groupby(p.gid).last(); p['ok']=(p.gid.map(tot)==p.fin).astype(int)
    # a few games carry the margin column with the wrong sign (checked: the points still add to the final score): use the added-up margin there
    bad=((p.m-p.m2).abs()>3)&(p.ok==1); p['m']=np.where(bad,p.m2,p.m)
    p=p[['gid','date','team_id','opp','home','period','start','end','left','ot','n','start_kind','timeout_before','pts','m','m2','mu','win','fin','ok','lineup_ok','garbage','clutch']]
    p.to_parquet(f); return p
def stint_states(s):
    """2023-24 and 2024-25 have no possession table: the score at every lineup change, from the home team's stints."""
    g=games(s).set_index('gid'); d=cbb.table('coaching_stints',[s]); d=d[d.gid.isin(g.index)]
    d=d[d.team==d.gid.map(g.home)].sort_values(['gid','period','start','end'],ascending=[True,True,False,False],kind='stable')
    sp=d.pts-d.opp_pts; cs=sp.groupby(d.gid).cumsum(); d['m']=cs-sp
    d['left']=np.where(d.period<=2,d.start+1200*(d.period==1),d.start); d['ot']=(d.period>2).astype(int)
    for c in ('mu','win','fin'): d[c]=d.gid.map(g[c])
    d['ok']=(d.gid.map(cs.groupby(d.gid).last())==d.fin).astype(int)
    return d[['gid','period','left','ot','m','mu','win','fin','ok']]
if __name__=='__main__':
    for s in ('2025-26','2026-27'):
        p=states(s,True); print(s,len(p),p.gid.nunique(),'games whose points add to the final margin',p.groupby('gid').ok.first().mean(),'column margin = added margin',(p.m==p.m2).mean(),'within 3',((p.m-p.m2).abs()<=3).mean(),'mu missing',p.groupby('gid').mu.first().isna().mean())
