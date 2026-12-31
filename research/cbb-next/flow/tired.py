"""5. Tired legs. Points per possession by how long each man has been on the floor without a break, holding all ten men, the score and the site fixed."""
import base,cbb,json,numpy as np,pandas as pd,scipy.sparse as sp,sys
from scipy.sparse.linalg import cg
B=[0,2,4,6,8,10,12,15,99]; NB=len(B)-1     # minutes since he checked in (half time is a break)
LB=[0,10,20,30,99]                          # minutes already played today
def build(s):
    g=base.games(s).set_index('gid'); d=cbb.table('coaching_stints',[s]); d=d[d.gid.isin(g.index)]; d=d[d.team==d.gid.map(g.home)]
    d=d.sort_values(['gid','period','start','end'],ascending=[True,True,False,False],kind='stable'); L=[]; 
    # back to back: team played yesterday
    days={}; 
    for h,a,t in zip(g.home,g.away,g.date): days.setdefault(h,set()).add(t); days.setdefault(a,set()).add(t)
    one=pd.Timedelta(days=1); m=0; cur=None; ins={}; tot={}
    for r in d.itertuples():
        if cur!=(r.gid,r.period):
            if cur is None or cur[0]!=r.gid: tot={}; m=0
            ins={}; cur=(r.gid,r.period); prev=None
        F=json.loads(r.five); O=json.loads(r.opp_five)
        now=set(F)|set(O); gap=(prev is not None and prev-r.start>20)
        if gap: ins={}; 
        for p in list(ins):
            if p not in now: del ins[p]
        full=1200 if r.period<=2 else 300
        for p in now:
            if p not in ins: ins[p]=r.start if (not gap or r.start==full) else None
        mid=(r.start+r.end)/2; ok=len(F)==5 and len(O)==5 and all(ins[p] is not None for p in now)
        if ok and r.poss+r.opp_poss>0: L.append((r.gid,r.period,r.start,r.end,F,O,[(ins[p]-mid)/60 for p in F],[(ins[p]-mid)/60 for p in O],[tot.get(p,0)/60 for p in F],[tot.get(p,0)/60 for p in O],r.poss,r.pts,r.opp_poss,r.opp_pts,m,r.garbage))
        for p in now: tot[p]=tot.get(p,0)+r.start-r.end
        m+=r.pts-r.opp_pts; prev=r.end
    x=pd.DataFrame(L,columns='gid period start end F O aF aO tF tO poss pts oposs opts m garb'.split()); x['season']=s
    x['neu']=x.gid.map(g.neutral); D=x.gid.map(g.date); x['bF']=[int(t-one in days[h]) for t,h in zip(D,x.gid.map(g.home))]; x['bO']=[int(t-one in days[h]) for t,h in zip(D,x.gid.map(g.away))]
    return x
def design(X):
    rows=[]
    for me,op,a,b,t,u,ps,pt,sg,bb in (('F','O','aF','aO','tF','tO','poss','pts',1,'bF'),('O','F','aO','aF','tO','tF','oposs','opts',-1,'bO')):
        z=X[X[ps]>0]; rows.append(dict(gid=z.gid,off=z.season.values+'_',O=np.array(z[me].tolist()),D=np.array(z[op].tolist()),a=np.array(z[a].tolist()),b=np.array(z[b].tolist()),t=np.array(z[t].tolist()),u=np.array(z[u].tolist()),w=z[ps].values.astype(float),y=(z[pt]/z[ps]*100).values,m=sg*z.m.values.astype(float),h=sg*(1-z.neu.values),left=np.where(z.period==1,1200+z.start,z.start).astype(float),bb=z[bb].values,per=z.period.values,seas=z.season.values))
    k=lambda n:np.concatenate([r[n] if not isinstance(r[n],pd.Series) else r[n].values for r in rows]); return {n:k(n) for n in rows[0]}
def fit(Z,cols,lam=300.):
    """player effects (ridge) swept out of everything, then game-clustered least squares on the few columns we care about."""
    n=len(Z['y']); s=np.repeat(Z['seas'],5); po=np.char.add(np.char.add('o'+s.astype(str),'_'),Z['O'].ravel().astype(str)); pd_=np.char.add(np.char.add('d'+s.astype(str),'_'),Z['D'].ravel().astype(str))
    c,_=pd.factorize(np.r_[po,pd_]); r=np.r_[np.repeat(np.arange(n),5),np.repeat(np.arange(n),5)]; P=sp.csr_matrix((np.ones(len(c),np.float32),(r,c)),shape=(n,c.max()+1)); w=Z['w']; PW=P.multiply(w[:,None]).tocsr(); A=(P.T@PW+lam*sp.identity(P.shape[1])).tocsr(); M=sp.diags(1/A.diagonal())
    X=np.c_[np.ones(n),Z['h'],Z['m']/10,np.clip(Z['m'],-15,15)/10*(Z['left']<600),cols]; V=np.c_[X,Z['y']]; Vm=np.average(V,axis=0,weights=w); V=V-Vm; V[:,0]=1
    R=V.copy()
    for j in range(1,V.shape[1]): b,_=cg(A,PW.T@V[:,j],rtol=1e-6,maxiter=400,M=M); R[:,j]=V[:,j]-P@b
    X=R[:,1:-1]; y=R[:,-1]; G=(X*w[:,None]).T@V[:,1:-1]; b=np.linalg.solve(G,(X*w[:,None]).T@V[:,-1]); e=y-X@b; gi=pd.factorize(Z['gid'])[0]; S=np.zeros((gi.max()+1,X.shape[1])); np.add.at(S,gi,X*(w*e)[:,None]); Gi=np.linalg.inv(G); C=Gi@(S.T@S)@Gi.T; k=cols.shape[1]; return b[-k:],C[-k:,-k:]
def buck(a,B): i=np.clip(np.digitize(a,B)-1,0,len(B)-2); return np.stack([(i==k).sum(1) for k in range(len(B)-1)],1).astype(float)
if __name__=='__main__':
    X=pd.concat([build(s) for s in (sys.argv[1:] or base.SE)]); X=X[X.garb==0]; X.to_pickle('/tmp/flow/tired.pkl'); print('stints',len(X),'games',X.gid.nunique(),'poss',X.poss.sum()+X.oposs.sum())
    Z=design(X); lab=[f'{B[k]}-{B[k+1]}' for k in range(NB)]
    ao,ad=buck(Z['a'],B),buck(Z['b'],B); print('share of man-possessions by minutes since check in',dict(zip(lab,((ao*Z['w'][:,None]).sum(0)/(5*Z['w'].sum())).round(3))))
    raw=[np.average(Z['y'],weights=Z['w']*ao[:,k]) for k in range(NB)]; print('raw offence',np.round(raw,1))
    to,td=buck(Z['t'],LB),buck(Z['u'],LB)
    b,C=fit(Z,np.c_[ao[:,1:],ad[:,1:],to[:,1:],td[:,1:]]); se=np.sqrt(np.diag(C)); k=NB-1
    print('points per 100 when ONE man goes from 0-2 min to the bucket (offence: minus is worse; defence: plus is worse)')
    for j in range(k): f=np.r_[np.zeros(0)]; print(f"  {lab[j+1]:6s} off {b[j]:+.2f} ({b[j]-1.96*se[j]:+.2f},{b[j]+1.96*se[j]:+.2f})  def {b[k+j]:+.2f} ({b[k+j]-1.96*se[k+j]:+.2f},{b[k+j]+1.96*se[k+j]:+.2f})")
    for j in range(len(LB)-2): i=2*k+j; print('  played already',LB[j+1],LB[j+2],'off',b[i].round(2),'+-',(1.96*se[i]).round(2),'def',b[i+len(LB)-2].round(2),'+-',(1.96*se[i+len(LB)-2]).round(2))
    np.savez('/tmp/flow/tired-fit.npz',b=b,C=C)
