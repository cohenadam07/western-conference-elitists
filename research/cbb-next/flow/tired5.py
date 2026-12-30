"""5d. The clean version: the same man at the same minute of the game, on days he has played more against days he has played less."""
import base,numpy as np,pandas as pd,tired2 as T,tired,cbb
from tired import buck
Zs=list(np.load('/tmp/flow/tz.npy',allow_pickle=True)); A=T.join(Zs)
def usual(Z,a,o):
    f=Z[a].clip(0,40).ravel(); d=pd.DataFrame({'k':np.repeat(Z['seas'],5),'p':Z[o].ravel(),'c':np.repeat((Z['left']//60).astype(int)+100*(Z['per']>2),5),'g':np.repeat(pd.factorize(Z['gid'])[0],5),'f':f})
    q=d.groupby(['k','p','c']).f.agg(['sum','size']); d=d.join(q,on=['k','p','c']); s=d.groupby(['k','p','c','g']).f.agg(['sum','size']).add_prefix('g_'); d=d.join(s,on=['k','p','c','g'])
    n=d['size']-d.g_size; u=np.where(n>0,(d['sum']-d.g_sum)/n.clip(lower=1),d.f); return u.reshape(-1,5)   # his average on OTHER days at this minute
def run(nm,Z,f=T.fit,K=None):
    uo,ud=usual(Z,'t','O'),usual(Z,'u','D'); to,td=(Z['t'].clip(0,40)-uo).sum(1)/10,(Z['u'].clip(0,40)-ud).sum(1)/10
    c=[buck(Z['a'],T.B)[:,1:],buck(Z['b'],T.B)[:,1:],uo.sum(1)/10,ud.sum(1)/10,to,td]; c=([K] if K is not None else [])+c
    b,C=f(Z,np.column_stack(c)); T.show(nm+' per 10 minutes more than his usual by this point, one man',b[-2:],C[-2:,-2:],['offence','defence']); v=np.array([1,-1]); s=(v@C[-2:,-2:]@v)**.5; x=v@b[-2:]; print(f'    net {x:+.2f} ({x-1.96*s:+.2f},{x+1.96*s:+.2f})'); return x,s
R=[]
for s,Z in (('2025-26',Zs[0]),('2026-27',Zs[1])): R.append(run(s,Z))
for s in ('2023-24','2024-25'):
    X=tired.build(s); X=X[X.garb==0]; Z=tired.design(X); Z['seas']=np.zeros(len(Z['y']),int); tb=np.digitize(Z['left'],[60,180,360,600,900,1200,1500,1800,2100]); ot=Z['per']>2; K=np.stack([(tb==j)&~ot for j in range(9)]+[ot],1).astype(float)
    R.append(run(s+' stints table',Z,lambda Z,c:tired.fit(Z,c,lam=20.),K))
x,s=np.array(R).T; w=1/s**2; m=(x*w).sum()/w.sum(); print('four seasons pooled net',m.round(2),'+-',(1.96/w.sum()**.5).round(2))
