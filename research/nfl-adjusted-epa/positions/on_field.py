# every defender: EPA allowed per play while he is on the field. plain; less the offense faced; and less his ten teammates too
import pandas as pd,numpy as np,scipy.sparse as sp,sys; from scipy.sparse.linalg import spsolve,cg; from evalu import *; from common import S
fa=pd.read_parquet('faced.parquet'); nmz=pd.read_csv('/tmp/w/pr/players.csv',low_memory=False).drop_duplicates('gsis_id').set_index('gsis_id')
POS=nmz.position.map({'CB':'CB','DB':'CB','FS':'S','SAF':'S','S':'S','SS':'S','LB':'LB','ILB':'LB','MLB':'LB','OLB':'ED','DE':'ED','DT':'DI','NT':'DI','DL':'DI'})
fa['off']=fa[[c for c in fa if c in('f_own','f_rec','f_line','f_blk','f_qb')]].sum(axis=1); fa['ctx']=fa[['f_sit','f_play','f_wx']].fillna(0).sum(axis=1)
fa['e0']=fa.epa_-fa.groupby(['season','kind']).epa_.transform('mean'); fa['e1']=fa.e0-(fa.off-fa.groupby(['season','kind']).off.transform('mean')); fa['e2']=fa.e1-(fa.ctx-fa.groupby(['season','kind']).ctx.transform('mean'))
T=[];HV=[]
for kind,lam in(('pass',(400,1500,5000)),('run',(400,1500,5000))):
    for y in range(2018,2026):
        a=fa[(fa.kind==kind)&(fa.season==y)&(fa.season_type=='REG')].reset_index(drop=True); a['row']=a.index
        f=pd.read_parquet(f'onf_{y}.parquet'); f=f[f.side=='D'].merge(a[['game_id','play_id','row']],on=['game_id','play_id']); p,ix=np.unique(f.p.values.astype(str),return_inverse=True)
        X=sp.csr_matrix((f.w.values,(f.row.values,ix)),shape=(len(a),len(p))); h=S.half(a.game_id)
        def solve(X,r,l): A=(X.T@X+sp.eye(X.shape[1])*l).tocsr(); return cg(A,X.T@r,rtol=1e-6)[0]
        n=np.asarray(X.sum(0)).ravel(); t=pd.DataFrame({'who':p,'season':y,'kind':kind,'n':n}); tm=f.assign(team=a.defteam.values[f.row]).groupby('p').team.agg('last'); t['team']=t.who.map(tm)
        for e in('e0','e1','e2'): t[e]=np.asarray(X.T@a[e].values).ravel()/n
        for l in lam: t[f'r{l}']=solve(X,a.e1.values,l)
        T.append(t)
        for q in(0,1):
            i=np.where(h==q)[0]; Z=X[i]; nn=np.asarray(Z.sum(0)).ravel(); u=pd.DataFrame({'who':p,'season':y,'kind':kind,'h':q,'n':nn})
            for e in('e0','e1','e2'): u[e]=np.asarray(Z.T@a[e].values[i]).ravel()/np.maximum(nn,1)
            for l in lam: u[f'r{l}']=solve(Z,a.e1.values[i],l)
            HV.append(u)
T=pd.concat(T);HV=pd.concat(HV); T['pos']=T.who.map(POS); HV['pos']=HV.who.map(POS); T.to_parquet('onoff.parquet')
for kind,mn in(('pass',300),('run',200)):
    a=T[(T.kind==kind)&(T.n>=mn)]; b=a.copy(); a=a.copy(); a['season']+=1; m=a.merge(b,on=['who','season'],suffixes=('0','1')); v=m[m.team0!=m.team1]; k=np.minimum(m.n0,m.n1); kv=np.minimum(v.n0,v.n1)
    H=HV[(HV.kind==kind)&(HV.n>=mn/2)]; H=H[H.h==0].merge(H[H.h==1],on=['who','season'],suffixes=('0','1')); kh=np.minimum(H.n0,H.n1)
    print(kind,'stayed+moved',len(m),'moved',len(v),'halves',len(H))
    for c in('e0','e1','e2','r400','r1500','r5000'):
        print('  %-6s same measure next year %.3f moved %.3f | next year plain on-field, moved %.3f | halves %.3f'%(c,w(m[c+'0'],m[c+'1'],k),w(v[c+'0'],v[c+'1'],kv),w(v[c+'0'],v.e11,kv),w(H[c+'0'],H[c+'1'],kh)),'| moved by pos',' '.join('%s %.2f(%d)'%(g,w(q[c+'0'],q[c+'1'],np.minimum(q.n0,q.n1)),len(q)) for g,q in v.groupby('pos0') if len(q)>40))
