"""5. Tired legs, possession by possession (2025-26, 2026-27). Every man's minutes since check in, holding all ten men fixed plus score, clock, site and how the possession started."""
import base,cbb,json,os,glob,gzip,numpy as np,pandas as pd,scipy.sparse as sp,sys
from scipy.sparse.linalg import cg
from tired import buck
B=[0,2,4,6,8,10,12,15,99]; NB=len(B)-1; LB=[0,10,20,30,99]
def rows(s):
    g=base.games(s).set_index('gid'); L=[]
    for f in sorted(glob.glob(cbb.REPO+f'public/cbb/pos/{s}/*.json.gz')):
        x=json.load(gzip.open(f)); d=pd.DataFrame(x['rows'],columns=x['cols']); d['team']=x['team']; L.append(d[d.gid.isin(g.index)])
    d=pd.concat(L,ignore_index=True); d['date']=pd.to_datetime(d.date); d['home']=(d.team==d.gid.map(g.home)).astype(int); d['neu']=d.gid.map(g.neutral)
    return d.sort_values(['gid','period','start','end'],ascending=[True,True,False,False],kind='stable').reset_index(drop=True),g
def build(s):
    d,g=rows(s); n=len(d); a=np.full((n,5),np.nan,np.float32); b=a.copy(); t=a.copy(); u=a.copy(); OF=np.zeros((n,5),np.int64); DF=OF.copy(); k5=np.zeros(n,bool)
    days={}
    for h,w,q in zip(g.home,g.away,g.date): days.setdefault(h,set()).add(q); days.setdefault(w,set()).add(q)
    cur=None; one=pd.Timedelta(days=1); num=np.zeros(n,int)
    for i,(gid,per,st,en,F,O) in enumerate(zip(d.gid.values,d.period.values,d.start.values,d.end.values,d.five.values,d.opp_five.values)):
        if cur!=(gid,per):
            if cur is None or cur[0]!=gid: tot={}
            cur=(gid,per); ins={}; prev=None
        good=F is not None and O is not None and len(F)==5 and len(O)==5
        if not good: ins=None; prev=en; continue
        now=[int(p) for p in F+O]; NS=set(now)
        if ins is None: ins={p:None for p in now}          # lineup just came back: check in time not known
        for p in list(ins):
            if p not in NS: del ins[p]
        for p in now:
            if p not in ins: ins[p]=st
        num[i]=sum(ins[p]==st for p in now)
        v=[np.nan if ins[p] is None else (ins[p]-st)/60 for p in now]; w=[tot.get(p,0)/60 for p in now]
        a[i]=v[:5]; b[i]=v[5:]; t[i]=w[:5]; u[i]=w[5:]; OF[i]=now[:5]; DF[i]=now[5:]; k5[i]=True
        for p in now: tot[p]=tot.get(p,0)+max(0,st-en)
    k=k5&~np.isnan(a).any(1)&~np.isnan(b).any(1)&(d.garbage.values==0)
    left=np.where(d.period==1,1200+d.start,d.start).astype(float)
    Z=dict(gid=d.gid.values,O=OF,D=DF,a=a,b=b,t=t,u=u,y=d.pts.values*100.,m=d.margin.values.astype(float),h=(d.home.values*2-1)*(1-d.neu.values),left=left,sk=d.start_kind.values.astype(str),to=d.timeout_before.values.astype(str),new=num,date=d.date.values,team=d.team.values,opp=d.opp.values,
      bo=np.array([int(q-one in days.get(z,())) for q,z in zip(d.date,d.team)]),bd=np.array([int(q-one in days.get(z,())) for q,z in zip(d.date,d.opp)]),per=d.period.values)
    print(s,'possessions',n,'used',k.sum()); return {q:v[k] for q,v in Z.items()}
def controls(Z):
    c=[Z['h'],Z['m']/10,np.clip(Z['m'],-15,15)/10*(Z['left']<600),np.abs(Z['m'])/10]
    c+=[Z['sk']==q for q in ('made','steal','tov','ft','period','other')]+[Z['to']==q for q in ('media','own','opponent')]+[Z['new']>0]
    tb=np.digitize(Z['left'],[60,180,360,600,900,1200,1500,1800,2100]); ot=Z['per']>2; c+=[(tb==j)&~ot for j in range(9)]+[ot]
    return np.stack(c,1).astype(float)
def fit(Z,cols,lam=20.,ctl=True):
    n=len(Z['y']); s=np.repeat(Z['seas'],5)*10**9; c,_=pd.factorize(np.r_[s+Z['O'].ravel(),-(s+Z['D'].ravel())]); r=np.tile(np.repeat(np.arange(n),5),2)
    P=sp.csr_matrix((np.ones(len(c)),(r,c)),shape=(n,c.max()+1)); A=(P.T@P+lam*sp.identity(P.shape[1])).tocsr(); M=sp.diags(1/A.diagonal())
    V=np.c_[controls(Z),cols,Z['y']] if ctl else np.c_[cols,Z['y']]; V=V-V.mean(0); R=V.copy()
    for j in range(V.shape[1]): b,_=cg(A,P.T@V[:,j],rtol=1e-6,maxiter=500,M=M); R[:,j]-=P@b
    X=R[:,:-1]; y=R[:,-1]; G=np.linalg.pinv(X.T@X,rcond=1e-10); b=G@(X.T@y); e=y-X@b; gi=pd.factorize(Z['gid'])[0]; S=np.zeros((gi.max()+1,X.shape[1])); np.add.at(S,gi,X*e[:,None]); C=G@(S.T@S)@G; k=cols.shape[1]; return b[-k:],C[-k:,-k:]
def show(t,b,C,L):
    se=np.sqrt(np.diag(C)); print(t)
    for l,x,s in zip(L,b,se): print(f'   {l:22s} {x:+.2f} ({x-1.96*s:+.2f},{x+1.96*s:+.2f})')
def join(Zs): return {k:np.concatenate([z[k] for z in Zs]) for k in Zs[0]}
if __name__=='__main__':
    Zs=[]
    for i,s in enumerate(('2025-26','2026-27')): z=build(s); z['seas']=np.full(len(z['y']),i,np.int64); Zs.append(z)
    np.save('/tmp/flow/tz.npy',np.array(Zs,dtype=object),allow_pickle=True)
    lab=[f'{B[k]}-{B[k+1]}' for k in range(NB)]
    for nm,Z in (('2025-26',Zs[0]),('2026-27',Zs[1]),('both',join(Zs))):
        ao,ad=buck(Z['a'],B),buck(Z['b'],B); to,td=buck(Z['t'],LB),buck(Z['u'],LB); print('=====',nm,len(Z['y']),'raw points per 100 by minutes since check in',[round((ao[:,k]@Z['y'])/ao[:,k].sum(),1) for k in range(NB)])
        L=['off '+l for l in lab[1:]]+['def '+l for l in lab[1:]]+['off played 10-20','20-30','30+','def played 10-20','20-30','30+']
        b,C=fit(Z,np.c_[ao[:,1:],ad[:,1:],to[:,1:],td[:,1:]]); show('points per 100, one man, against his own first two minutes',b,C,L)
