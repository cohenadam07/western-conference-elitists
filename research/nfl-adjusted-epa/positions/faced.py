# how much of what a defender faced lands on him, with the numbers production uses
import sys; sys.path.insert(0,'/tmp/w/pos'); from common import *; import others as O; from evalu import *
t=pd.read_pickle('/tmp/w/new/met.pkl'); info=P.players(); A=pd.concat([O.charted(y,info).assign(season=y) for y in range(2018,2026)]); t=t[t.season>=2018].merge(A.drop(columns='season'),on=['p','game_id'],how='left').fillna({'def_targets':0,'cov':0,'rush':0}); t['spot']=t.p.map(dict(zip(info.gsis_id,info.position))).map(O.SPOT); t=t[t.spot.notna()&(t.n>=1)]
def reg(z,xs,y,n):
    k=[z.p,z.season]; q=xs+[y]; m=z[q]-z[q].mul(n,axis=0).groupby(k).transform('sum').div(n.groupby(k).transform('sum'),axis=0); w_=np.sqrt(n.values); X=m[xs].values*w_[:,None]; Y=m[y].values*w_; b=np.linalg.lstsq(X,Y,rcond=None)[0]; r=Y-X@b; G=pd.DataFrame(X*r[:,None]).groupby(z.game_id.values).sum().values; V=np.linalg.inv(X.T@X); return b,np.sqrt(np.diag(V@(G.T@G)@V))
for s in('CB','S','LB'):
    z=t[t.spot==s].copy(); z['y']=z['cov']/z.n; print(s,'cov',reg(z,['offense','weather'],'y',z.n))
    z=z[z.def_targets>0]
for s in('ED','DI','LB'):
    z=t[t.spot==s].copy(); z['y']=z.rush/z.n; g=z.groupby(['p','season']); us=z.rush.sum()/z.n.sum(); z['x']=(g.rush.transform('sum')+us*250)/(g.n.transform('sum')+250)*z.pressure; print(s,'rush',reg(z,['x'],'y',z.n),'faced sd',z.pressure.std().round(3))
print('--- fitted on 2018-21 | on 2022-25')
T=t
for s in('CB','S','LB','ED','DI'):
    for y0,y1 in((2018,2021),(2022,2025)):
        z=T[(T.spot==s)&T.season.between(y0,y1)].copy()
        if s in('CB','S','LB'): z['y']=z['cov']/z.n; b,e=reg(z,['offense','weather'],'y',z.n); print(s,'cov',b.round(3),e.round(3),end=' | ')
        if s in('ED','DI','LB'): z['y']=z.rush/z.n; g=z.groupby(['p','season']); us=z.rush.sum()/z.n.sum(); z['x']=(g.rush.transform('sum')+us*250)/(g.n.transform('sum')+250)*z.pressure; b,e=reg(z,['x'],'y',z.n); print(s,'rush',b.round(2),e.round(2),end=' | ')
    print()
