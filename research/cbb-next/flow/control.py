"""3 and 4. Does average lead, share of time led, or 10-0 runs say more about future games than final margin? Walk-forward."""
import base,json,numpy as np,pandas as pd,cbb
from scipy.special import logit
def lead_from(d):
    """time-weighted average home margin and share of clock led, from rows sorted in game order with margin m at each start (margin carried to next row)."""
    d=d.copy(); d['abs']=np.where(d.period<=2,2400-d.left,2400+300*(d.period-3)+300-d.left); g=d.groupby('gid')
    e=g['abs'].shift(-1); d['end2']=e.fillna(d.groupby('gid')['abs'].transform('max')); d['nm']=g.m.shift(-1).fillna(d.fin)
    d['dt']=(d.end2-d['abs']).clip(lower=0); return d
def control(d,interp):
    d=lead_from(d); mm=(d.m+d.nm)/2 if interp else d.m
    f=pd.DataFrame({'gid':d.gid,'dt':d.dt,'a':mm*d.dt,'l':np.sign(mm)*d.dt}).groupby('gid').sum(); return (f.a/f.dt).rename('lead'),(f.l/f.dt).rename('led')
def runs(s,K=10):
    d=base.states(s); d=d[d.ok==1]; d=d[d.sp!=0] if 'sp' in d else d.assign(sp=np.where(d.home==1,d.pts,-d.pts)).query('sp!=0')
    k=(np.sign(d.sp)!=np.sign(d.groupby('gid').sp.shift())).cumsum(); r=d.groupby(['gid',k]).sp.sum().reset_index(level=0)
    o=r.groupby('gid').sp.agg(rh=lambda x:(x>=K).sum(),ra=lambda x:(x<=-K).sum()); return o
def metrics(s):
    g=base.games(s).set_index('gid')
    st=base.stint_states(s); st=st[st.ok==1]; a,b=control(st,True); g['lead']=a; g['led']=b
    if s>='2025-26':
        p=base.states(s); p=p[p.ok==1]; a2,b2=control(p,False); g['lead_p']=a2; g['led_p']=b2; g=g.join(runs(s)); g['runs']=g.rh-g.ra
    c=cbb.table('coaching_stints',[s]); c=c[(c.team==c.gid.map(g.home))&(c.garbage==0)]; x=c.groupby('gid')[['pts','opp_pts']].sum(); g['nogarb']=x.pts-x.opp_pts
    q=cbb.table('coaching_games',[s]); pr={(i,t):p for i,t,p in zip(q.gid,q.team,q.p_win_roster)}
    g['pre']=logit(np.clip([pr.get((i,h),np.nan) for i,h in zip(g.index,g.home)],.002,.998)); return g.reset_index().sort_values('date')
def ridge(g,y,lam):
    T=sorted(set(g.home)|set(g.away)); ix={t:i for i,t in enumerate(T)}; n=len(T); h=g.home.map(ix).values; a=g.away.map(ix).values
    X=np.zeros((len(g),n+1)); r=np.arange(len(g)); X[r,h]=1; X[r,a]=-1; X[r,n]=1-g.neutral.values
    A=X.T@X; A[np.arange(n),np.arange(n)]+=lam; b=np.linalg.solve(A,X.T@g[y].to_numpy(float)); return ix,b
def walk(g,ys,lam):
    g=g.dropna(subset=ys+['pre']).copy(); ds=pd.date_range(g.date.min()+pd.Timedelta(days=28),g.date.max(),freq='7D'); o=[]
    for d in ds:
        tr=g[g.date<d]; te=g[(g.date>=d)&(g.date<d+pd.Timedelta(days=7))].copy()
        if not len(te): continue
        for y in ys:
            ix,b=ridge(tr,y,lam[y]); f=lambda t:b[ix[t]] if t in ix else 0.
            te['p_'+y]=[f(h)-f(a) for h,a in zip(te.home,te.away)]
        o.append(te)
    o=pd.concat(o); o['hc']=1-o.neutral; return o
def ols(tr,te,cols):
    A=lambda d:np.c_[np.ones(len(d)),d[cols].to_numpy(float)]; b=np.linalg.lstsq(A(tr),tr.fin,rcond=None)[0]; return A(te)@b,b
def ci(e0,e1,date=None,n=2000):
    r=np.random.default_rng(0); d=e0**2-e1**2; i=r.integers(0,len(d),(n,len(d))); q=np.sqrt((e0**2)[i].mean(1))-np.sqrt((e1**2)[i].mean(1)); return np.percentile(q,[2.5,97.5]).round(3)
if __name__=='__main__':
    M={s:metrics(s) for s in base.SE}
    pd.concat(M.values()).to_parquet('/tmp/flow/metrics.parquet')
    x=M['2025-26']; print('lead two ways corr',x[['lead','lead_p']].corr().iloc[0,1],'led',x[['led','led_p']].corr().iloc[0,1],'sd fin',x.fin.std(),'sd lead',x.lead.std(),'corr lead,fin',x[['lead','fin']].corr().iloc[0,1])
    ys=['fin','lead','led','nogarb']
    # penalty per metric picked on 2023-24 only
    lam={}
    for y in ys:
        b=[]
        for L in (.1,.2,.35,.5,1,2,4,8):
            w=walk(M['2023-24'],[y],{y:L}); p,_=ols(w,w,['p_'+y,'hc']); b.append((((w.fin-p)**2).mean()**.5,L))
        lam[y]=min(b)[1]
    print('lam',lam); W={s:walk(M[s],ys,lam) for s in M}; tr=pd.concat([W['2023-24'],W['2024-25']])
    for name,te in (('2025-26',W['2025-26']),('2026-27',W['2026-27']),('both',pd.concat([W['2025-26'],W['2026-27']]))):
        print('TEST',name,len(te))
        sets={'margin':['p_fin'],'lead':['p_lead'],'led':['p_led'],'nogarb':['p_nogarb'],'margin+lead':['p_fin','p_lead'],'margin+led':['p_fin','p_led'],'margin+pre':['p_fin','pre'],'lead+pre':['p_lead','pre'],'margin+lead+pre':['p_fin','p_lead','pre'],'line':['mu']}
        E={k:te.fin.values-ols(tr,te,v+['hc'])[0] for k,v in sets.items()}
        for k,e in E.items(): print(f"  {k:18s} rmse {np.sqrt((e**2).mean()):.3f}",'gain over margin',ci(E['margin'],e) if k!='margin' else '','coef',ols(tr,te,sets[k]+['hc'])[1].round(2))
        print('  margin+lead+pre over margin+pre',ci(E['margin+pre'],E['margin+lead+pre']))
    # runs: fit 2025-26, test 2026-27 and the reverse
    ys=['fin','runs','lead']; lam['runs']=4; V={s:walk(M[s],ys,lam) for s in ('2025-26','2026-27')}
    for a,b in (('2025-26','2026-27'),('2026-27','2025-26')):
        e0=V[b].fin.values-ols(V[a],V[b],['p_fin','hc'])[0]
        for c in (['p_runs'],['p_fin','p_runs']): p,k=ols(V[a],V[b],c+['hc']); e=V[b].fin.values-p; print('RUNS fit',a,'test',b,len(e),c,'rmse',np.sqrt((e**2).mean()).round(3),'margin only',np.sqrt((e0**2).mean()).round(3),'gain',ci(e0,e),'coef',k.round(2))
