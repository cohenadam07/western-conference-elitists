"""Idea 3, tried and not shipped: start each school from its altitude and from how far its conference visitors travel, not from the average home court.
Both weights are learned in the same joint fit. python3 home5.py test [first last]: each season judged by what was known before it (about 10 minutes for
all; split it) -> /tmp/teams/home5-*.csv. python3 home5.py score."""
from home import *
import home2 as h
PL=json.load(open(cbb.REPO+'pipeline/college/team_places.json')); PL.pop('_',None)
def trips(g):
    """log(1 + miles/100) of the usual conference visitor's trip"""
    d=g[(g.conf_game==1)&(g.neutral==0)&g.home.isin(PL)&g.away.isin(PL)]; mi=pd.Series([h.km(PL[a][:2],PL[b][:2]) for a,b in zip(d.home,d.away)],d.index); return np.log1p(mi.groupby(d.home).mean()/100)
def both(g,tau,tr=None):
    """home.fit, and with tr also altitude and trip: the two weights are free, a school's own edge is pulled (sd tau) to what they say. -> edge, the two weights, how likely the fit is"""
    f=fit(g,tau); E=f['edge'].index; k0=f['t']+f['q']; n=len(g); nn=(g.neutral.values==0)*1.; X,P=f['X'],np.r_[np.full(f['t'],SIG**2/RSD**2),np.full(f['q'],1e-6),np.full(len(E),SIG**2/tau**2)]; z=None
    if tr is not None:
        z=pd.DataFrame(dict(alt=[float(PL[t][2]) if t in PL else 0. for t in E],trip=tr.reindex(E).fillna(tr.mean()).values),E); z=z-z.mean(); X=sp.hstack([X,sp.csr_matrix(z.loc[g.home].values*nn[:,None])]).tocsr(); P=np.r_[P,1e-6,1e-6]
    lu=sl.splu((X.T@X+sp.diags(P)).tocsc()); b=lu.solve(X.T@g.m.values); e=b[k0:k0+len(E)]+(z.values@b[-2:] if z is not None else 0); r=g.m.values-X@b
    ld=np.log(np.abs(lu.U.diagonal())).sum(); return dict(edge=pd.Series(e-e.mean(),E),w=b[-2:] if z is not None else None,like=-.5*((r**2).sum()+(P*b*b).sum())/SIG**2-.5*ld+.5*np.log(P).sum())
g=load(); a=fit(g,1.2); g=g[np.abs(g.m-a['res'])<=15].reset_index(drop=True); SS=sorted(g.season.unique())       # games expected within 15 points
def clean(d,x): f=fit(d.assign(m=x).reset_index(drop=True),1e-3); return f['res']      # that season's ratings and its average home court taken out
if __name__=='__main__' and sys.argv[1]=='test':
    a,z=(int(v) for v in sys.argv[2:4]) if len(sys.argv)>3 else (4,len(SS)); out=[]
    for s in SS[4:][a-4:z-4]:
        p,d=g[g.season<s].reset_index(drop=True),g[g.season==s].reset_index(drop=True); tr=trips(p); y=clean(d,d.m.values); L={t:both(p,t,tr)['like'] for t in (.6,.8,1.)}; best=max(L,key=L.get); C=dict(old=both(p,1.)['edge'],new=both(p,best,tr)['edge'],t8=both(p,.8,tr)['edge'])
        for k,e in C.items(): x=clean(d,d.home.map(e).fillna(0).values*(d.neutral.values==0)); d[k]=(y**2-(y-x)**2)
        out.append(d[['season','gid','home','old','new','t8']].assign(tau=best)); print(s,len(d),'tau',best,d[['old','new','t8']].mean().round(3).to_dict(),flush=True)
    pd.concat(out).to_csv(f'/tmp/teams/home5-{a}.csv',index=False)
if __name__=='__main__' and sys.argv[1]=='score':
    import glob; R=pd.concat(pd.read_csv(f,dtype={'home':str}) for f in glob.glob('/tmp/teams/home5-*.csv')); rg=np.random.default_rng(0)
    for k in ('new','t8'):
        R['g']=R[k]-R.old
        for by in ('season','home'): t=R.groupby(by).g.agg(['sum','size']).values; B=[(lambda q:q[:,0].sum()/q[:,1].sum())(t[rg.integers(0,len(t),len(t))]) for _ in range(4000)]; print(k,'over',R.old.mean().round(3),': squared miss cut by %.3f more'%R.g.mean(),by,np.quantile(B,[.025,.975]).round(3),'better in',int((t[:,0]>0).sum()),'of',len(t))
