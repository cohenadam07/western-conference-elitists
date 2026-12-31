"""The last two minutes played out trip by trip (next_lead.py) against the formula alone. Learned on one season, scored on the other, both ways. -> ends.json
Then the ideas that did not help, each put inside the formula, fitted on 2025-26 and scored on 2026-27: python3 ends.py factors"""
import os,sys,json; R=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../../..')); sys.path.insert(0,R+'/pipeline/college')
import next_lead as L, next_wild as W, next_data as D, numpy as np, pandas as pd
from scipy.special import ndtr,ndtri
from scipy.optimize import minimize
S=L.SEASONS; ll=lambda y,p:-(y*np.log(np.clip(p,1e-6,1-1e-6))+(1-y)*np.log(1-np.clip(p,1e-6,1-1e-6)))
def smooth(m,t,b,mu): T=t/2400; Q=W.Q; return ndtr((m+Q[2]*b+Q[3]*mu*T**Q[4])/np.sqrt(Q[0]**2+Q[1]**2*T))
def rows(s):
    p=W.states(s).reset_index(drop=True); same=p.gid.eq(p.gid.shift(-1))&p.period.eq(p.period.shift(-1)); p['used']=np.where(same,p.start-p.start.shift(-1),p.start); p['w']=p.used.clip(0,60)+1; p['y']=(p.fin>0).astype(float)
    p['old']=smooth(p.m.values.astype(float),p.left.values.astype(float),p.ball.values,p.mu.values); return p
def boot(g,x,w,n=600,seed=1):
    i=pd.factorize(g)[0]; k=i.max()+1; a,b=np.bincount(i,x*w,k),np.bincount(i,w,k); r=np.random.default_rng(seed); o=[(lambda q:(q*a).sum()/(q*b).sum())(np.bincount(r.integers(0,k,k),minlength=k)) for _ in range(n)]
    return [round(1000*float(v),2) for v in (a.sum()/b.sum(),*np.percentile(o,[2.5,97.5]))]
def ends():
    P={s:rows(s) for s in S}; out={}; al=[]
    for s,o in (S,S[::-1]):
        t=L.trips(o); E=L.table(L.solve(L.cells(t),L.theta(t)))/1000.; W.ending=lambda E=E:(E,[int(L.MUS[0]),L.STEP]); p=P[s]; p['new']=W.chance(p.m.values,p.left.values,p.ball.values,p.mu.values); al.append(p.assign(s=s))
        for n,z in (('all',p.left>=0),('last 2:00',(p.period>1)&(p.left<=120)),('last 0:30',(p.period>1)&(p.left<=30))): out[f'{s} {n}']=dict(old=round(np.average(ll(p.y,p.old)[z],weights=p.w[z]),4),new=round(np.average(ll(p.y,p.new)[z],weights=p.w[z]),4),gain_x1000=boot(p.gid[z],(ll(p.y,p.old)-ll(p.y,p.new))[z].values,p.w[z].values))
    a=pd.concat(al); a=a[(a.period>1)&(a.left<=120)&(a.left>0)&(a.m!=0)]; g=np.sign(a.m); a['lead']=a.m.abs(); a['has']=np.where(a.ball==g,'has it','other side has it')
    for c in ('old','new','y'): a[c]=np.where(g>0,a[c],1-a[c])
    a['clock']=pd.cut(a.left,[0,10,30,60,120],labels=['0:01-0:10','0:11-0:30','0:31-1:00','1:01-2:00']); b=a[a.lead<=8]
    q=b.groupby(['clock','lead','has'],observed=True).agg(n=('y','size'),old=('old','mean'),new=('new','mean'),won=('y','mean')).reset_index(); v=lambda c:round(float(((q.won-q[c])**2/(q[c]*(1-q[c])/q.n).clip(1e-5)).mean()),2)
    out['situations']=dict(n=len(q),old=v('old'),new=v('new'),rows=[[*map(str,r[:3]),int(r[3]),*[round(100*float(x),1) for x in r[4:]]] for r in q.values.tolist()])
    for k,z in (('up 1, last 10 seconds, with the ball',(b.lead==1)&(b.left<=10)&(b.has=='has it')),('up 3, last 10 seconds, other side has it',(b.lead==3)&(b.left<=10)&(b.has!='has it')),('up 5, last 30 seconds, other side has it',(b.lead==5)&(b.left<=30)&(b.has!='has it'))): x=b[z]; out[k]=[len(x),*[round(100*float(x[c].mean()),1) for c in ('old','new','y')]]
    json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'ends.json'),'w'),indent=1)
    for k,v in out.items(): print(k,v if k!='situations' else {x:y for x,y in v.items() if x!='rows'})
    for r in out['situations']['rows']: print(*r)
def ideas(s):
    """what was known at that second: both teams' pace in earlier games, this game's pace, points from threes, the last four minutes, whose floor"""
    p=rows(s); g=D.games(s).set_index('gid'); n=p.groupby('gid').agg(k=('ball','size'),per=('period','max')); n['k']=n.k/2*np.where(n.per>2,40/(40+5*(n.per-2)),1); av=n.k.mean()
    x=pd.concat([pd.DataFrame(dict(gid=n.index,date=g.date.reindex(n.index).values,team=g[c].reindex(n.index).values,k=n.k.values)) for c in ('home','away')]).sort_values(['date','gid'],kind='stable'); c=x.groupby('team'); x['pre']=(c.k.cumsum()-x.k+4*av)/(c.cumcount()+4)-av; p['pace']=p.gid.map(x.groupby('gid').pre.sum())
    th=p.ball*3*(p.pts==3); p['threes']=th.groupby(p.gid).cumsum()-th; el=np.where(p.period<3,2400-p.left,2400); p['now']=(p.groupby('gid').cumcount()-2*av*el/2400)*(p.period<3); p['ha']=1-p.gid.map(g.neutral).fillna(0); run=np.zeros(len(p))
    for _,q in p.groupby('gid',sort=False): e,m=el[q.index],q.m.values; j=np.minimum(np.searchsorted(e,e-240),len(m)-1); run[q.index]=m-np.where(e<240,0,m[j])
    p['run']=run; return p
def factors():
    a,b=ideas(S[0]),ideas(S[1]); T=lambda d:np.sqrt(d.left.values/2400); z=lambda d:ndtri(np.clip(d.old.values,1e-6,1-1e-6)); out={}
    X={'pace of the two teams':lambda d:[d.pace*z(d)],'pace of this game':lambda d:[d.now*z(d)],'points from threes so far':lambda d:[d.threes*T(d)],'the last four minutes':lambda d:[d.run*T(d)],'home floor beyond the prediction':lambda d:[d.ha*T(d),d.ha*(1-T(d))]}
    s=np.random.default_rng(0).choice(len(a),200000,replace=False)
    for k,f in X.items():
        A,B=np.column_stack(f(a)),np.column_stack(f(b)); sd=A.std(0); za,zb=z(a),z(b); w,y=a.w.values[s],a.y.values[s]
        q=minimize(lambda q:np.average(ll(y,ndtr(za[s]*q[0]+(A[s]/sd)@q[1:])),weights=w),np.r_[1.,np.zeros(A.shape[1])],method='BFGS').x; out[k]=boot(b.gid,ll(b.y.values,b.old.values)-ll(b.y.values,ndtr(zb*q[0]+(B/sd)@q[1:])),b.w.values,300); print(k,'gain x1000',out[k])
    json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'factors.json'),'w'),indent=1)
(factors if 'factors' in sys.argv else ends)()
