"""B, step 5. In plain terms: how much of a team's hot shooting comes back the rest of the way, and what happened to December's luckiest."""
from real import *; from teams_luck import table,CUT,shooters; from teams_test import G; import pickle,cbb
C3,CF=(pickle.load(open(W+f'coefs_{t}.pkl','rb')) for t in '3f'); D=feats(pd.read_parquet(W+'base.parquet')); rng=np.random.default_rng(5); out=[]
P={s:cbb.table('player_games',[s],['gid','team_id','opponent_id','player_id','date','non_d1','fg3m','fg3a','ftm','fta']).query('non_d1==0') for s in C3}
T=pd.read_parquet(W+'teamluck.parquet')
for s in C3:
    for c in CUT:
        R,l3,lf=shooters(s,c,D,C3[s],CF[s]); y=int(s[:4]); p=P[s]; p=p[p.date>pd.Timestamp(f"{y if c=='dec' else y+1}-{CUT[c]}")]; q3=p.player_id.astype(str).map(R.p3).astype(float).fillna(l3); qf=p.player_id.astype(str).map(R.pf).astype(float).fillna(lf)
        z=p.assign(h3=p.fg3m-p.fg3a*q3,hf=p.ftm-p.fta*qf); own=z.groupby('team_id')[['h3','hf','fg3a','fta']].sum(); opp=z.groupby('opponent_id')[['h3','hf','fg3a','fta']].sum().add_prefix('o_'); f=own.join(opp); f.index=f.index.astype(str)
        t=T[(T.season==s)&(T.cut==c)].set_index('team').join(f.add_prefix('f_'),how='inner'); out.append(t)
A=pd.concat(out); S=list(C3)
for c in CUT:
    a=A[A.cut==c]; print(c,len(a))
    for nm,pa,ha,k in (('own threes','fg3a','h3',3),('opponents threes','o_fg3a','o_h3',3),('own free throws','fta','hf',1),('opponents free throws','o_fta','o_hf',1)):
        x,yv,w=(a[ha]/k/a[pa]).values,(a['f_'+ha]/a['f_'+pa]).values,a['f_'+pa].values; se=a.season.values
        sl=lambda m:np.polyfit(x[m],yv[m],1,w=np.sqrt(w[m]))[0]; q=[sl(np.concatenate([np.flatnonzero(se==s) for s in rng.choice(S,len(S))])) for _ in range(500)]; print(f"   {nm:22s} gap now sd {100*x.std():.1f} pts; carries over {100*sl(np.arange(len(x))):.0f}% [{100*np.percentile(q,2.5):.0f},{100*np.percentile(q,97.5):.0f}]")
# the luckiest and unluckiest 25 a season: what the ratings said of the games to come, and what happened
A['hot']=A.r_h3+A.r_hf-A.r_o_h3-A.r_o_hf; A=A.reset_index(names='team')
for c in CUT:
    a=A[A.cut==c].copy(); a['k']=a.groupby('season').hot.rank(ascending=False); a['j']=a.groupby('season').hot.rank()
    g=G[(G.cut==c)&G.season.isin(S)]; L=pd.concat([g.assign(team=g.home,s=1),g.assign(team=g.away,s=-1)]).merge(a[['season','team','k','j','hot','r_o_h3','r_h3']],on=['season','team'])
    hc=L.s*(~L.neutral.astype(bool))*0
    for nm,m in (('luckiest 25',L.k<=25),('unluckiest 25',L.j<=25)):
        z=L[m]; f=lambda v,z:((z.actual-z[v])*z.s).mean(); by={s:x for s,x in z.groupby('season')}; q={v:[f(v,pd.concat([by[s] for s in rng.choice(S,len(S))])) for _ in range(300)] for v in ('none','site','full')}
        print(c,nm,'hot by %.1f per 100;'%z.drop_duplicates(['season','team']).hot.mean(),'actual less forecast, points a game:',{v:f"{f(v,z):+.2f} [{np.percentile(q[v],2.5):+.2f},{np.percentile(q[v],97.5):+.2f}]" for v in q})
