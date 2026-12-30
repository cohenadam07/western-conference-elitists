"""Step 3: the lists the page loads -> best-games-<season>.json (this season) and best-games-alltime.json; plus checks and an independent recomputation."""
import sys, json; sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
W='/tmp/w/gw/'; HERE='/mnt/project-files/cbb-new-analytics/games/'; NOW='2026-27'
def named():
    B=pd.read_parquet(W+'scored.parquet')
    nm=pd.concat([cbb.table('player_games',[s],['season','player_id','player']).drop_duplicates(['season','player_id']) for s in cbb.SEASONS])
    return B.merge(nm,on=['season','player_id'],how='left')
C=['season','gid','date','player_id','player','team_id','opponent_id','site','min','pts','fgm','fga','fg3m','ftm','fta','reb','ast','stl','blk','tov','team_pts','opp_pts','postseason','score','opp']
def pack(d):
    d=d.copy(); d['score']=d.gs.round(1).astype(float); d['opp']=d.adj.round(1).astype(float); d['date']=d.date.dt.strftime('%Y-%m-%d'); d['min']=d['min'].astype(int)
    return json.loads(d[C].to_json(orient='values'))
if __name__=='__main__':
    B=named(); n=len(B)
    top=B.nlargest(200,'gs'); S=B[B.season==NOW]; last=S.date.max()
    json.dump(dict(cols=C,rows=pack(top),march=pack(B[B.postseason==1].nlargest(50,'gs')),games_scored=n,seasons=cbb.SEASONS,note='2011-12 and 2012-13 not tracked; box line only'),open(HERE+'best-games-alltime.json','w'),separators=(',',':'))
    g=S.sort_values('date').groupby('player_id'); best=S.loc[g.gs.idxmax()]
    pl=[[r.player_id,int(k),round(float(a),2),round(float(b),1),gid] for r,k,a,b,gid in zip(best.itertuples(),g.size(),g.gs.mean(),g.gs.max(),best.gid) if k>=1]
    json.dump(dict(season=NOW,through=str(last)[:10],cols=C,season_top=pack(S.nlargest(100,'gs')),week_top=pack(S[S.date>last-pd.Timedelta(days=7)].nlargest(40,'gs')),last_night=pack(S[S.date==last].nlargest(10,'gs')),player_cols=['id','gp','avg','best','best_gid'],players=pl),open(HERE+f'best-games-{NOW}.json','w'),separators=(',',':'))
    for k in [5,10,15,20]: print(f'{k}+ games: {(B.gs>=k).sum()} = 1 in {n/(B.gs>=k).sum():.0f}')
    x=S[S.date>last-pd.Timedelta(days=7)].nlargest(8,'gs'); print('week to',last.date()); print(x[['date','player','team_id','pts','reb','ast','stl','blk','tov','gs']].to_string(index=False))
    pos=pd.read_parquet(W+'pl.parquet')[['season','id','pos','prtg']].rename(columns={'id':'player_id'}); Z=B.merge(pos,on=['season','player_id']); 
    a=Z.groupby('pos').apply(lambda d:pd.Series(dict(per100=d.gs.sum()/d.pp.sum()*100,rating=np.average(d.prtg.fillna(0),weights=d.pp),share10=(d.gs>=10).mean()))); print(a.round(3)); t2=top.merge(pos,on=['season','player_id']); print(t2.pos.value_counts().to_dict())
    # independent recomputation: plain python from the raw table, event by event
    w=json.load(open(HERE+'weights.json')); mx=0
    for r in pd.concat([top.head(25),S.nlargest(25,'gs'),B.sample(50,random_state=1)]).itertuples():
        raw=cbb.table('player_games',[r.season]); G=raw[raw.gid==r.gid]; me=G[G.player_id==r.player_id].iloc[0]; T=cbb.teams(r.season); T['id']=T.id.astype(str); ti=T.set_index('id')
        def ps(t): d=G[(G.team_id==t)&(G['min']>0)]; return d.fga.sum()+.475*d.fta.sum()+d.tov.sum()-(d.fga.sum()-d.fgm.sum()+.12*d.fta.sum())*float(ti.orb[t])/100
        poss=(ps(r.team_id)+ps(r.opponent_id))/2; mine=G[(G.team_id==r.team_id)&(G['min']>0)]; on=me['min']/mine['min'].sum()*5*poss
        s=sum(v*(me[k]-on*w['rates'][r.season][k]) for k,v in w['value'].items())
        lo=(T.adjo*T.gp).sum()/T.gp.sum(); ld=(T.adjd*T.gp).sum()/T.gp.sum(); u=lambda d:d.fga+.44*d.fta+d.tov
        s+=-(ti.adjd[r.opponent_id]-ld)/100*poss*u(me)/u(mine).sum()+w['oO']*(ti.adjo[r.opponent_id]-lo)/100*on/5+w['site']*r.site*on/poss/5
        mx=max(mx,abs(s-r.gs))
    print('independent recomputation of 100 games: largest difference %.3f'%mx)
