"""B, step 4."""
import pickle; from real import *; from teams_test import G,R
T=pd.read_parquet(W+'teamluck.parquet'); K=['r_h3','r_hf','r_o_h3','r_o_hf']; KB=['r_b3','r_bf','r_o_b3','r_o_bf']; g=G[G.season.isin(T.season.unique())].merge(T.add_suffix('_x').rename(columns=dict(season_x='season',cut_x='cut',team_x='home')),on=['season','cut','home']).merge(T.add_suffix('_y').rename(columns=dict(season_y='season',cut_y='cut',team_y='away')),on=['season','cut','away'])
for c in K+KB: g[c]=(g[c+'_x']-g[c+'_y'])*(g.poss/100).fillna(.68)
g['hc']=(~g.neutral.astype(bool))*1.; S=sorted(g.season.unique()); rng=np.random.default_rng(3); BB=[list(rng.choice(S,len(S))) for _ in range(1000)]
def ols(d,X): Z=d[X].values.astype(float); return np.linalg.solve(Z.T@Z,Z.T@d.actual.values)
print('Points a game each point of hot shooting (per 100) is worth later, on top of the rating. -1 x this = the share to take out')
for c in ['dec','jan','feb']:
    d=g[g.cut==c]; print('\n',c,len(d))
    for base in ('none','site'):
        X=[base,'hc']+K; X2=X+KB; b=ols(d,X2); q=np.array([ols(pd.concat([d[d.season==s] for s in bb]),X2) for bb in BB[:200]]); print('  on',base,{k:f'{v:+.2f} [{lo:+.2f},{hi:+.2f}]' for k,v,lo,hi in zip(X2,b,*np.percentile(q,[2.5,97.5],axis=0))})
    # walk forward: calibrated rating alone against rating + hot shooting
    e={}
    for s in S[3:]:
        tr,te=d[d.season<s],d[d.season==s]
        for n,X in dict(none=['none','hc'],site=['site','hc'],none_hot=['none','hc']+K,site_hot=['site','hc']+K,site_hot_base=['site','hc']+K+KB,t30=['t30','hc'],site_opp=['site','hc']+K[2:]).items(): e[n,s]=((te[X].values.astype(float)@ols(tr,X)-te.actual)**2).agg(['sum','count']).values
    SS=S[3:]; B2=[list(rng.choice(SS,len(SS))) for _ in range(2000)]; f=lambda n,ss:np.sqrt(sum(e[n,s][0] for s in ss)/sum(e[n,s][1] for s in ss))
    for n in ('none','none_hot','site','site_hot','site_hot_base','site_opp','t30'):
        q=[f('site',b)-f(n,b) for b in B2]; q0=[f('none',b)-f(n,b) for b in B2]; print(f"   {n:14s} {f(n,SS):.4f}  v raw {f('none',SS)-f(n,SS):+.4f} [{np.percentile(q0,2.5):+.4f},{np.percentile(q0,97.5):+.4f}]  v site {f('site',SS)-f(n,SS):+.4f} [{np.percentile(q,2.5):+.4f},{np.percentile(q,97.5):+.4f}] {sum(f(n,[s])<f('site',[s]) for s in SS)}/{len(SS)}")
