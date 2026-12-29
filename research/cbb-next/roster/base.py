"""Roster builder, the model. Everything a man or a team brings is known in the spring before (cut='full') or at Christmas (cut='dec').
men(cut): one row a man who played for a team in season y1, with his last line. Three lines, each a small ridge fitted on earlier seasons only:
 1 rating   what he will rate (site player rating), from his last two seasons, class, size, ranking, move and where he goes
 2 minutes  share = CAP x logistic(his score + one number for the team), that number set so the shares add up to 5
 3 team     net rating = sum(share x rating) + what the program's past and its margins so far say. The men count as they are: a multiplier
            that made the team total fit (1.15 in December) oversold every man by as much
A man with a "nx" (what the Next tab's model says of him, fitted without knowing where he goes) gets halfway to it: better than either, and one number on the site."""
import os, sys, json, warnings; warnings.filterwarnings('ignore')
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS'): os.environ.setdefault(k,'2')
sys.path.insert(0,'/tmp/w/lib'); import cbb, numpy as np, pandas as pd
HERE=os.path.dirname(os.path.abspath(__file__))+'/'; W='/tmp/w/roster/'
CAP=.95; K=100.; WB=.5
FIRST=2016; TEST=list(range(2016,2026)); DEV=[y for y in TEST if y<=2021]; CHECK=[y for y in TEST if y>=2022]

def people(): return pd.read_pickle('/tmp/w/classes/N2.pkl')          # next_freeze.py puts the committed files' table here
def men(cut='full'):
    N=people(); N['id']=N.id.astype(str); N['team']=N.team.astype(str)
    N['rk']=pd.to_numeric(N.rr); N['ht']=pd.to_numeric(N.ht).fillna(N.pos.map({'Guard':74.,'Wing':77.,'Forward':80.,'Center':82.})).fillna(77.)
    if cut=='full': N['r0'],N['n0'],N['s0']=N.prtg.astype(float),N.mins,N.sh
    else: N['r0'],N['n0'],N['s0']=N.now.astype(float),N.dmins.fillna(0),N.dshare.fillna(0)
    N['r0']=N.r0.fillna(-3.); N['c']=N.ci.clip(1,5)
    # the team as known at the cut: its rating, or at Christmas its men added up
    if cut=='full': T=N.groupby(['y','team']).net.first().astype(float)
    else: T=(N.r0*N.s0).groupby([N.y,N.team]).sum()
    T=T[T.notna()]; F=N[N.sh>0].groupby(['y','team']).agg(net=('net','first'),conf=('tconf','first')).reset_index()
    F['net']=F.net.astype(float)
    F1=N.groupby(['y','team']).net.first().astype(float)          # finished ratings, for the seasons before last
    look=lambda S,y,t: S.reindex(pd.MultiIndex.from_arrays([y,t])).values
    F['p1']=look(T,F.y-1,F.team); F['p2']=look(F1,F.y-2,F.team); F['p3']=look(F1,F.y-3,F.team)
    F['new']=F.p1.isna()*1; F['p1']=F.p1.fillna(F.groupby(['y','conf']).p1.transform('mean')-4).fillna(-10); F['p2']=F.p2.fillna(F.p1); F['p3']=F.p3.fillna(F.p2)
    F['top']=(F.p1-20).clip(lower=0)
    F['cp']=F.groupby(['y','conf']).p1.transform('mean')
    F['ms']=pd.Series(look(N.groupby(['y','team']).ms.first(),F.y-1,F.team)).fillna(F.p1).values if 'ms' in N and cut!='full' else 0.     # his team by its margins so far; a finished season's rating already has them
    co=cbb.table('coaching_programs'); co=co.assign(y=co.season.str[:4].astype(int),team=co.team.astype(str)); a=co.drop_duplicates(['y','team'],keep='first').set_index(['y','team']); z=co.drop_duplicates(['y','team'],keep='last').set_index(['y','team'])
    F['ap']=pd.to_numeric(look(a.ap_pre,F.y,F.team)); c1,c0=look(a.coach,F.y,F.team),look(z.coach,F.y-1,F.team); F['newc']=(pd.notna(c1)&pd.notna(c0)&(c1!=c0))*1
    m=N[N.mins>0][['id','name','y','team','pos','c','cls','ht','rk','sh','mins','source','prtg']].rename(columns=dict(sh='sh1',mins='mins1',prtg='r1',c='c1',cls='cls1'))
    a=N[(N.n0>0)][['id','y','team','r0','n0','s0','c','start','g','tg']+(['dgp'] if cut!='full' else [])+(['nx'] if 'nx' in N else [])].copy()
    b=N[N.mins>0][['id','y','prtg','mins','sh','team','c']].copy(); b['prtg']=b.prtg.astype(float).fillna(-3)
    l1=a.assign(y=a.y+1).rename(columns=dict(team='from1'))
    m=m.merge(l1[['id','y','from1','r0','n0','s0','c']+(['nx'] if 'nx' in l1 else [])],on=['id','y'],how='left')
    b1=b.assign(y=b.y+2).set_axis(['id','y','rb','nb','sb','from2','cb'],axis=1); m=m.merge(b1,on=['id','y'],how='left')
    m['gap']=(m.n0.isna()&m.nb.notna())*1                          # sat out last season: his line of two seasons ago is his last
    g=m.gap==1
    for x,z in (('r0','rb'),('n0','nb'),('s0','sb'),('from1','from2'),('c','cb')): m.loc[g,x]=m.loc[g,z]
    m.loc[g,'nb']=0; m['nb']=m.nb.fillna(0); m['rb']=m.rb.fillna(0); m['sb']=np.where(m.nb>0,m.sb,m.s0)
    m['known']=(m.n0.fillna(0)>0)*1; m['move']=((m.known==1)&(m.from1!=m.team))*1
    q=F.set_index(['y','team']); 
    for c in ('p1','cp'): m[c]=look(q[c],m.y,m.team)
    m['o1']=np.where(m.gap==1,look(F1,m.y-2,m.from1.fillna('')),look(T,m.y-1,m.from1.fillna(''))); m['o1']=m.o1.astype(float).fillna(-6)
    m['oc']=look(q.cp,m.y,m.from1.fillna('')); m['oc']=m.oc.astype(float).fillna(m.cp)                # his old league
    m['s0']=m.s0.clip(upper=1.); m['sb']=m.sb.clip(upper=1.)
    m['cc']=np.where(m.known==1,(m.c+1+m.gap).clip(2,5),m.c1)         # the class he will be in
    m['rec']=np.log(700/m.rk.clip(1,700)).fillna(0.)
    return m.sort_values(['y','team','id']).reset_index(drop=True),F

def who(m):
    return np.column_stack([np.ones(len(m)),(m.pos=='Guard')*1,m.pos.isin(['Forward','Center'])*1,(m.ht-77)/3,(m.cc<=2)*1,(m.cc==3)*1,m.rec,m.o1/10]).astype(float)
def pull(m,mu):
    n,nb=m.n0.fillna(0).values,m.nb.values*WB; return (n*m.r0.fillna(0).values+nb*m.rb.values+K*(who(m)@mu))/(n+nb+K)
def xr(m,s):
    """rating: men with a line, then newcomers. Linear in where he goes (p1, cp)."""
    k,mv=m.known.values*1.,m.move.values*1.; n=1-k; s=s*k; j=(m.p1-m.o1).values/10*mv; rec=m.rec.values; c=m.cc.values; p=m.p1.values/10; cp=m.cp.values/10
    fr=n*(c==1); it=n*(m.source=='intl'); return np.column_stack([k,s,k*(c==2),k*(c==3),k*(c>=5),s*(c==2),k*rec,k*rec*(c==2),k*m.s0.fillna(0),k*m.gap,mv,mv*s,j,j*s,k*p,k*cp,k*(m.ht-77)/3,
        n,fr,fr*rec,fr*np.maximum(rec-2.6,0),n*p,n*cp,fr*rec*p,it,n*(m.ht-77)/3,(n-fr)*rec]).astype(float)
def xm(m,r):
    """minutes score: the same men, their forecast rating, last season's minutes"""
    k,mv=m.known.values*1.,m.move.values*1.; n=1-k; rec=m.rec.values; c=m.cc.values; s0=m.s0.fillna(0).values; l=np.log((s0+.02)/(1.02-s0))*k; j=(m.p1-m.o1).values/10*mv; fr=n*(c==1); p=m.p1.values/10
    return np.column_stack([k,l,k*s0,k*np.log((m.sb.fillna(0)+.02)/(1.02-m.sb.fillna(0).clip(0,1))),k*r,n*r,mv,mv*l,mv*r,j,j*l,k*(c==2),k*(c==3),k*(c>=5),k*rec,k*m.gap,k*p,
        fr*rec,fr*np.maximum(rec-2.6,0),n*p,fr,n*(m.source=='intl'),n*(m.ht-77)/3,(n-fr)*rec]).astype(float)
def ridge(X,y,w,lam):
    sd=X.std(0)+1e-9; A=X/sd; w=w/w.mean(); b=np.linalg.solve((A.T*w)@A+lam*np.eye(A.shape[1]),(A.T*w)@y); return b/sd
def solve(z,ix,nt,tot=5.):
    """shares: CAP x logistic(z + a), a set by team so they add up to tot (bisection, all teams at once)"""
    tot=np.minimum(tot,CAP*np.bincount(ix,minlength=nt)*.999); lo,hi=np.full(nt,-40.),np.full(nt,40.)
    for _ in range(60):
        a=(lo+hi)/2; s=np.bincount(ix,CAP/(1+np.exp(-(z+a[ix]))),nt); up=s<tot; lo=np.where(up,a,lo); hi=np.where(up,hi,a)
    return CAP/(1+np.exp(-(z+a[ix])))
def fit_minutes(X,y,ix,nt,lam=20.,it=14,w=1.):
    sd=X.std(0)+1e-9; A=X/sd; b=np.zeros(A.shape[1]); q=y*5/np.bincount(ix,y,nt)[ix]
    for _ in range(it):
        s=solve(A@b,ix,nt); d=s*(1-s/CAP); den=np.bincount(ix,d,nt); G=np.column_stack([A[:,k]-(np.bincount(ix,d*A[:,k],nt)/den)[ix] for k in range(A.shape[1])])*d[:,None]
        st=np.linalg.solve((G.T*w)@G+lam*.02*np.eye(len(b)),(G.T*w)@(q-s)-lam*.02*b); b=b+np.clip(st,-2,2)
        if np.abs(st).max()<1e-4: break
    return b/sd
def tix(m):
    k=m.y.astype(str)+'|'+m.team; u,ix=np.unique(k.values,return_inverse=True); return u,ix
PROG=['p1','p2','p3','cp','newc','new']
HALF=4.; STAR=True; STAR0=0.; OTHER=False
def age(y): return .5**((max(y)-np.asarray(y,float))/HALF) if HALF else np.ones(len(y))
def fit(m,F):
    """all three lines on the seasons given; a season HALF years older counts half. By this study's own ratings: "nx" starts in 2013-14, and lines fitted on a mix of both were worse"""
    m=m.drop(columns='nx') if 'nx' in m else m
    ag=age(m.y)
    kn=(m.known==1).values; w=m.n0.fillna(0).values[kn]; X=who(m)[kn]; mu=ridge(X,m.r0.values[kn],(np.minimum(w,900)+1)*ag[kn],1.); s=pull(m,mu)
    br=ridge(xr(m,s),m.r1.astype(float).fillna(-3).values,(m.mins1.values+5.)*ag,8.); r=xr(m,s)@br
    u,ix=tix(m); bm=fit_minutes(xm(m,r),m.sh1.values,ix,len(u),w=ag)
    M=dict(mu=mu,br=br,bm=bm); S=project(m,M); f=F.merge(S,on=['y','team'])
    A=XT(f); wt=age(f.y); i=np.r_[0,2:A.shape[1]]; X=A[:,i]; L=np.eye(len(i))*3; L[0,0]=0; b=np.linalg.solve((X.T*wt)@X+L,(X.T*wt)@(f.net.values-f.S.values)); M['bt']=np.r_[b[0],1.,b[1:]]; return M
def own(m,M): return xr(m,pull(m,M['mu']))@M['br']
def score(m,M):
    """his rating, and his claim on the minutes (by this study's own rating of him, as it was fitted)"""
    r=own(m,M); z=xm(m,r)@M['bm']
    if 'nx' in m: d=(m.nx.astype(float)-own(m.assign(move=0,p1=np.where(m.known==1,m.o1,m.p1),cp=np.where(m.known==1,m.oc,m.cp)),M))/2; r=r+d.where((m.known==1)&(m.gap==0)).fillna(0).values
    return r,z
def project(m,M):
    r,z=score(m,M); u,ix=tix(m); sh=solve(z,ix,len(u)); S=np.bincount(ix,sh*r,len(u)); d=pd.DataFrame(dict(k=u,S=S,SF=np.bincount(ix,sh*star(m,r),len(u)),SO=np.bincount(ix,sh*r*((m.known==0)&(m.cc!=1)),len(u)))); d['y']=d.k.str[:4].astype(int); d['team']=d.k.str[5:]; return d.drop(columns='k')
def star(m,r):
    """the part of a freshman's forecast above an average D1 man: star freshmen's teams gain less than the freshmen's own ratings say"""
    return np.maximum(r-STAR0,0)*((m.known==0)&(m.cc==1)).values
def XT(f):
    return np.column_stack([np.ones(len(f)),f.S,f.SF*STAR,f.SO*OTHER]+[f[c] for c in PROG]+[f.ms]).astype(float)
def team(f,M): return XT(f)@M['bt']
def val(m,M):
    """what each man counts for in the team line (his rating, a star freshman's marked down) and his minutes score"""
    r,z=score(m,M); b=M['bt']; return r+(star(m,r)*b[2]*STAR+r*((m.known==0)&(m.cc!=1)).values*b[3]*OTHER)/b[1],z
