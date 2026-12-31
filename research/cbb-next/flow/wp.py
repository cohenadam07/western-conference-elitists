"""1. Win probability. Fit on 2025-26 possessions, test on 2026-27; and fit on 2023-25 lineup-change scores, test on 2025-26."""
import base,numpy as np,pandas as pd,json
from scipy.optimize import minimize
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingClassifier as H
def ll(y,p): p=np.clip(p,1e-6,1-1e-6); return -(y*np.log(p)+(1-y)*np.log(1-p))
def form(q,m,t,h,mu):
    """P(home wins): margin + a*ball + expected margin still to come, over the spread of what can still happen."""
    s0,s1,a,b,c,d=q; T=t/2400
    return norm.cdf((m+a*h*np.exp(-T*d)+ b*mu*T**c)/np.sqrt(s0**2+s1**2*T))
def fit(d,poss=True):
    m,t,mu,y,w=[d[k].to_numpy(float) for k in ('m','left','mu','win','w')]; h=(2*d.home.to_numpy(float)-1) if poss else np.zeros(len(d))
    def f(q): return np.average(ll(y,form(q,m,t,h,mu)),weights=w)
    if len(d)>200000: return fit(d.sample(200000,random_state=1),poss)
    r=minimize(f,[1.5,11,.5,1,1,0],method='Nelder-Mead',options=dict(maxiter=1500,xatol=1e-3,fatol=1e-7)); return r.x
def prep(s):
    d=base.states(s); d=d[(d.ok==1)&d.mu.notna()].copy(); d=d[(d.m-d.m2).abs()<=3]
    nx=d.groupby('gid').left.shift(-1); d['w']=np.where(nx.notna()&(nx<=d.left),d.left-nx,d.left); d['w']=d.w.clip(0,60)+1.; return d
def boot(g,a,b,w,n=500,seed=1):
    x=pd.DataFrame({'g':g,'a':a*w,'b':b*w,'w':w}).groupby('g').sum().to_numpy(); r=np.random.default_rng(seed); o=[]
    for _ in range(n): i=r.integers(0,len(x),len(x)); s=x[i].sum(0); o.append((s[0]-s[1])/s[2])
    return np.percentile(o,[2.5,97.5]).round(4)
if __name__=='__main__':
    tr=prep('2025-26'); te=prep('2026-27'); print('train',len(tr),tr.gid.nunique(),'test',len(te),te.gid.nunique())
    st=pd.concat([base.stint_states(s) for s in ('2023-24','2024-25')]); print('stints ok',st.groupby('gid').ok.first().mean()); st=st[st.ok==1]; st['w']=1.
    q=fit(tr); q0=fit(st,False); print('q possessions',q.round(3),'q stints 23-25',q0.round(3))
    X=lambda d,h=1:np.c_[d.m,d.left,(2*d.home-1),d.mu,form(q,d.m.values,d.left.values,2*d.home.values-1,d.mu.values)]
    u=tr.sample(300000,random_state=2); gb=H(max_iter=120,learning_rate=.07,max_leaf_nodes=12,min_samples_leaf=1000,monotonic_cst=[1,0,1,1],random_state=0).fit(X(u)[:,:4],u.win,sample_weight=u.w)
    # baselines, each fit on the training season
    from sklearn.linear_model import LogisticRegression as L
    pre=L(C=1e6).fit(tr[['mu']],tr.win,sample_weight=tr.w)
    def bf(d,mu0=True): x=d.copy(); x['mu']=0.; return x
    q1=fit(bf(tr),False); hm=tr.win.mean()
    P={}
    m,t,h,mu=te.m.values.astype(float),te.left.values.astype(float),2.*te.home.values-1,te.mu.values
    P['home rate']=np.full(len(te),hm); P['pregame only']=pre.predict_proba(te[['mu']])[:,1]; P['score and clock only']=form(q1,m,t,0*h,0*mu)
    P['ours']=form(q,m,t,h,mu); P['ours no ball']=form(q,m,t,0*h,mu); P['fit on 2023-25 stints']=form(q0,m,t,0*h,mu); P['boosted trees']=gb.predict_proba(X(te)[:,:4])[:,1]
    y=te.win.values; w=te.w.values
    for k,p in P.items(): print(f"{k:24s} logloss {np.average(ll(y,p),weights=w):.4f} brier {np.average((y-p)**2,weights=w):.4f} last5 {np.average(ll(y,p)[t<=300],weights=w[t<=300]):.4f} last1 {np.average(ll(y,p)[t<=60],weights=w[t<=60]):.4f}")
    for k in ('score and clock only','pregame only','ours no ball','fit on 2023-25 stints','boosted trees'): print('gain over',k,boot(te.gid.values,ll(y,P[k]),ll(y,P['ours']),w))
    p=P['ours']; b=np.clip((p*10).astype(int),0,9)
    print('calibration', [(f'{np.average(p[b==i],weights=w[b==i]):.3f}',f'{np.average(y[b==i],weights=w[b==i]):.3f}') for i in range(10)])
    for lo,hi in ((1200,2401),(600,1200),(300,600),(120,300),(30,120),(0,30)):
        z=(t>lo)&(t<=hi) if lo else t<=hi; bb=np.clip((p[z]*5).astype(int),0,4); print(lo,hi,[(round(np.average(p[z][bb==i],weights=w[z][bb==i]),3),round(np.average(y[z][bb==i],weights=w[z][bb==i]),3)) for i in range(5)])
    for n,z in (('big fav |mu|>=15',abs(mu)>=15),('close |mu|<4',abs(mu)<4),('ot',te.ot.values==1)): print(n,np.average(p[z],weights=w[z]).round(3),np.average(y[z],weights=w[z]).round(3),np.average(ll(y,p)[z],weights=w[z]).round(4),np.average(ll(y,P['boosted trees'])[z],weights=w[z]).round(4))
    json.dump({'q':list(q),'q_stints':list(q0),'q_noline':list(q1)},open('wp-fit.json','w'))
