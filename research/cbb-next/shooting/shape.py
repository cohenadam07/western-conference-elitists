"""Do last season's shot types (assisted share of his made threes, corner share of his attempts) add anything?"""
import sys; sys.path.insert(0,'/mnt/project-files/cbb-new-analytics/shooting'); sys.dont_write_bytecode=True
from real import *; sys.path.insert(0,'/tmp/w/lib'); import cbb
D=feats(pd.read_parquet(W+'base.parquet')); D=D[(D.cut!='end')&D.season.isin(['2023-24','2024-25','2025-26'])&(D.fg3a>=20)&(D.r_fg3a>0)&D['class'].notna()]; X=X3; L=[]
for s,u in (('2023-24','2022-23'),('2024-25','2023-24'),('2025-26','2024-25')):
    p=cbb.players(u,'r'); p=p[p.S_n_fg3a>=60]; n=lambda c:pd.to_numeric(p[c]).astype(float); c=n('S_n_c3').fillna(0)/(n('S_n_c3').fillna(0)+n('S_n_ab3').fillna(0)); L.append(pd.DataFrame(dict(season=s,player_id=p.id.astype(str),ast3=n('three_ast')/100,cor=c)))
D['player_id']=D.player_id.astype(str); d=D.merge(pd.concat(L),on=['season','player_id']); d=d[d.ast3.notna()&d.cor.notna()].copy(); print(len(d),d.player_id.nunique(),'means',d.ast3.mean().round(3),d.cor.mean().round(3))
d['z_ast']=(d.ast3-.85)/.12; d['z_cor']=(d.cor-.22)/.14
tr,te=d[d.season<'2025-26'],d[d.season=='2025-26']; M,A=arrays(te,'3')[8:10]; b=fit(tr,'3',X); l0=nll(mean(b,te,'3',X)[0],M,A)
for add in (['z_ast'],['z_cor'],['z_ast','z_cor']):
    t=fit(tr,'3',X+add); a=fit(d,'3',X+add); print(add,'2025-26 logloss/1000 %+.3f'%(1e3*(nll(mean(t,te,'3',X+add)[0],M,A)-l0)/A.sum()),'weight a standard step, pts:',(100*t[-len(add):]).round(2),'all three',(100*a[-len(add):]).round(2))
rng=np.random.default_rng(0); ids=d.player_id.unique(); q=[]
for i in range(40):
    z=d[d.player_id.isin(ids[rng.random(len(ids))<.5])]; q.append(100*fit(z,'3',X+['z_ast','z_cor'])[-2:])
print('half-sample spread (sd, about the se)',np.std(q,0).round(2))
