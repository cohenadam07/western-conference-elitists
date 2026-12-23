import pandas as pd,numpy as np,scipy.sparse as sp; from evalu import *; from scipy.optimize import minimize; from common import S
c=['season','week','season_type','game_id','posteam','defteam','home_team','play_id','field_goal_attempt','field_goal_result','kick_distance','punt_attempt','punt_blocked','epa','fg_prob','wind','temp','roof','surface','weather','kicker_player_id','kicker_player_name','punter_player_id','punter_player_name','yardline_100','qtr','half_seconds_remaining','game_seconds_remaining','score_differential','extra_point_attempt','extra_point_result','punt_returner_player_id','ydstogo']
p=pd.concat([pd.read_parquet(f'/tmp/w/pr/pbp/pbp_{y}.parquet',columns=c) for y in range(2006,2027)]); p=p[p.season_type=='REG']
dome=p.roof.isin(['dome','closed']); wx=p.weather.fillna('').str.lower(); p['wet']=(wx.str.contains('rain|shower|drizzle|snow|flurr|sleet')&~wx.str.contains('no rain|chance|0% rain')&~dome).astype(float); p['dome']=dome.astype(float); p['w']=np.where(dome,0,p.wind.fillna(8)).astype(float); p['cold']=np.where(dome,0,(50-p.temp.fillna(60)).clip(lower=0)/10); p['alt']=(p.home_team=='DEN').astype(float); p['grass']=p.surface.fillna('').str.contains('grass').astype(float)
f=p[(p.field_goal_attempt==1)&p.kick_distance.notna()].copy(); f['y']=(f.field_goal_result=='made').astype(float); f['late']=((f.game_seconds_remaining<=120)&(f.score_differential.between(-3,0))).astype(float); D=f.kick_distance.values
def bx(f,full):
    D=f.kick_distance.values/10; t=(f.season.values-2016)/5; B=[np.ones(len(f)),D,np.maximum(D-3.5,0),np.maximum(D-4.5,0),np.maximum(D-5.3,0),t,t*D,t**2]
    if full: far=np.maximum(D-3,0); B+=[f.w.values/10,f.w.values/10*far,f.cold.values,f.cold.values*far,f.wet.values,f.wet.values*far,f.alt.values*far,f.dome.values,f.grass.values,f.late.values]
    return np.column_stack(B)
def lg(X,y,l=1.):
    m=np.r_[0,np.full(X.shape[1]-1,l*.1)]
    b=np.zeros(X.shape[1]); 
    for _ in range(40): q=1/(1+np.exp(-X@b)); H=X.T@(X*(q*(1-q))[:,None])+np.diag(m)+1e-9*np.eye(len(b)); st=np.linalg.solve(H,X.T@(y-q)-m*b); b+=st; 
    return b,np.sqrt(np.diag(np.linalg.inv(H)))
b,se=lg(bx(f,True),f.y.values); print('kicks',len(f)); print(dict(zip(['w','w*far','cold','cold*far','wet','wet*far','denver*far','dome','grass','late'],zip(b[8:].round(3),(b[8:]/se[8:]).round(1)))))
L=[]
for full in(0,1):
    q=np.zeros(len(f))
    for y in range(2006,2027): tr=(f.season!=y).values; q[~tr]=1/(1+np.exp(-bx(f[~tr],full)@lg(bx(f[tr],full),f.y.values[tr])[0]))
    f['q%d'%full]=q; L.append(-(f.y*np.log(q)+(1-f.y)*np.log(1-q)))
d=(L[0]-L[1]); g=d.groupby(f.game_id).sum(); print('unseen season log loss distance only %.4f with weather %.4f t %.1f; nflverse fg_prob %.4f'%(L[0].mean(),L[1].mean(),g.sum()/np.sqrt((g**2).sum()),-(f.y*np.log(f.fg_prob.clip(.02,.98))+(1-f.y)*np.log(1-f.fg_prob.clip(.02,.98))).mean()))
f['plain']=3*(f.y-f.q0); f['adj']=3*(f.y-f.q1); f['h']=S.half(f.game_id); f=f.rename(columns={'kicker_player_id':'who'}); f=f.dropna(subset=['who'])
def tab(f,k='who'): return f.groupby([k,'season']).agg(n=('plain','size'),plain=('plain','mean'),adj=('adj','mean'),team=('posteam','last')).reset_index()
t=tab(f); nxt(t,20,'K points over expected'); halves(f.groupby(['who','season','h']).agg(n=('plain','size'),plain=('plain','sum'),adj=('adj','sum')).reset_index(),20,'K'); q=t[t.n>=20]; print('K change sd %.3f max %.3f spread %.3f'%((q.adj-q.plain).std(),(q.adj-q.plain).abs().max(),q.plain.std()))
# weather holds for the same kicker in the same season?
a=f.copy(); a['x']=a.q1-a.q0; a['r']=a.y-a.q0; m=a[['x','r']]-a.groupby(['who','season'])[['x','r']].transform('mean'); bb=(m.x*m.r).sum()/(m.x**2).sum(); e=m.r-bb*m.x; print('same kicker slope of weather part %.2f±%.2f'%(bb,np.sqrt((((m.x*e).groupby(a.game_id).sum())**2).sum())/(m.x**2).sum()))
f.to_parquet('fg.parquet')
# punts
u=p[(p.punt_attempt==1)&p.epa.notna()&p.punter_player_id.notna()].copy().reset_index(drop=True); u['h']=S.half(u.game_id); yl=pd.cut(u.yardline_100,[0,38,42,46,50,55,60,65,70,75,80,85,90,95,100],labels=False).astype(str)
u['e']=u.epa.clip(-4,4); H=u.season+.5*u.h
def one(k): z,ix=np.unique(k.astype(str),return_inverse=True); return sp.csr_matrix((np.ones(len(u)),(range(len(u)),ix)))
W=np.column_stack([u.w/10,(u.w/10)**2,u.cold,u.wet,u.dome,u.alt,u.grass]); s=u.season.astype(str); nv=u.e.var()
M=[('sea',one(s),1.),('spot',one(yl),1.),('wx',sp.csr_matrix(W),.2),('ret',one(u.defteam+s),.05),('me',one(u.punter_player_id),.05),('mes',one(u.punter_player_id+s),.05)]
X=sp.hstack([m[1] for m in M]).tocsr(); pen=np.concatenate([np.full(m[1].shape[1],nv/m[2]**2) for m in M]); at={};o=0
for m in M: at[m[0]]=slice(o,o+m[1].shape[1]); o+=m[1].shape[1]
import scipy.sparse.linalg as sl
def fit(tr): A=(X[tr].T@X[tr]+sp.diags(pen)).tocsc(); return sl.spsolve(A,X[tr].T@u.e.values[tr])
Q=pd.DataFrame(0.,index=u.index,columns=['spot','wx','ret'])
for q in sorted(H[H>=2008].unique()):
    te=(H==q).values; b=fit(~te)
    for k in Q: Q.loc[te,k]=X[te][:,at[k]]@b[at[k]]
u=pd.concat([u,Q.add_prefix('p_')],axis=1); u=u[u.season>=2008]; v=['p_spot','p_wx','p_ret']; m=u[v+['e']]-u.groupby(['punter_player_id','season','h'])[v+['e']].transform('mean'); b=np.linalg.lstsq(m[v].values,m.e.values,rcond=None)[0]; r=m.e-m[v].values@b; Gm=(m[v].mul(r,axis=0)).groupby(u.game_id).sum().values; Vi=np.linalg.inv(m[v].T@m[v]); print('punts',len(u),'same man',dict(zip(v,zip(b.round(2),np.sqrt(np.diag(Vi@Gm.T@Gm@Vi)).round(2)))))
u['plain']=u.e; u['adj']=u.e-(u[v]-u.groupby('season')[v].transform('mean')).sum(axis=1); u=u.rename(columns={'punter_player_id':'who'}); t=tab(u); nxt(t,40,'P EPA/punt'); halves(u.groupby(['who','season','h']).agg(n=('plain','size'),plain=('plain','sum'),adj=('adj','sum')).reset_index(),40,'P'); q=t[t.n>=40]; print('P change sd %.3f max %.3f spread %.3f'%((q.adj-q.plain).std(),(q.adj-q.plain).abs().max(),q.plain.std()))
