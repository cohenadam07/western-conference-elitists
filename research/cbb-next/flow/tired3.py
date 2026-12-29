"""5b. Checks: (a) the total-minutes effect on two other seasons from a different table, (b) back to backs, (c) tired starter v fresh sub, (d) five-man version, (e) linear slope by season."""
import base,cbb,numpy as np,pandas as pd,tired,tired2 as T
from tired import buck
LB=T.LB
# (a) 2023-24 and 2024-25 lineup stints
for s in ('2023-24','2024-25'):
    X=tired.build(s); X=X[X.garb==0]; Z=tired.design(X); tb=np.digitize(Z['left'],[60,180,360,600,900,1200,1500,1800,2100]); ot=Z['per']>2; K=np.stack([(tb==j)&~ot for j in range(9)]+[ot],1).astype(float)
    ao,ad=buck(Z['a'],tired.B),buck(Z['b'],tired.B); to,td=Z['t'].clip(0,40).sum(1)/10,Z['u'].clip(0,40).sum(1)/10
    b,C=tired.fit(Z,np.c_[K,ao[:,1:],ad[:,1:],to,td],lam=20.); T.show(f'{s} stints table: per extra 10 minutes already played by one man',b[-2:],C[-2:,-2:],['offence','defence'])
    b,C=tired.fit(Z,np.c_[K,ao[:,1:],ad[:,1:],buck(Z['t'],LB)[:,1:],buck(Z['u'],LB)[:,1:]],lam=20.); T.show('  buckets',b[-6:],C[-6:,-6:],['off 10-20','20-30','30+','def 10-20','20-30','30+'])
Zs=list(np.load('/tmp/flow/tz.npy',allow_pickle=True)); A=T.join(Zs)
def base_cols(Z): return np.c_[buck(Z['a'],T.B)[:,1:],buck(Z['b'],T.B)[:,1:]]
for nm,Z in (('2025-26',Zs[0]),('2026-27',Zs[1]),('both',A)):
    to,td=Z['t'].clip(0,40).sum(1)/10,Z['u'].clip(0,40).sum(1)/10; b,C=T.fit(Z,np.c_[base_cols(Z),to,td]); T.show(f'{nm} possessions: per extra 10 minutes already played by one man',b[-2:],C[-2:,-2:],['offence','defence'])
Z=A; to,td=Z['t'].clip(0,40).sum(1)/10,Z['u'].clip(0,40).sum(1)/10; bo,bd=Z['bo'].astype(float),Z['bd'].astype(float); print('b2b offences',bo.sum(),'only one team',((bo!=bd)).sum())
b,C=T.fit(Z,np.c_[base_cols(Z),to,td,bo,bd]); T.show('second night, whole team, points per 100',b[-2:],C[-2:,-2:],['own offence','opponent offence facing it (their attack)'])
b,C=T.fit(Z,np.c_[base_cols(Z),to,td,bo,bd,to*bo,td*bd]); T.show('second night x minutes slope',b[-2:],C[-2:,-2:],['offence','defence'])
# (c) starter v the first men off the bench, this site's player rating (points per 100)
for s in ('2025-26','2026-27'):
    p=cbb.players(s); p=p[p.prtg.notna()&(p['min']/p.gp>=8)].sort_values(['team','min'],ascending=[True,False]); p['r']=p.groupby('team').cumcount(); q=p.groupby('team').apply(lambda x:x[x.r<5].prtg.mean()-x[(x.r>=5)&(x.r<8)].prtg.mean()); o=p.groupby('team').apply(lambda x:x[x.r<5].prtg_o.mean()-x[(x.r>=5)&(x.r<8)].prtg_o.mean()); print(s,'top five v next three, rating gap median',q.median().round(2),'offence',o.median().round(2),'share of teams with gap over 1.5',(q>1.5).mean().round(2))
