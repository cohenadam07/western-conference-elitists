"""The win chance with our own pregame prediction for every game (no betting line anywhere). Fit on 2025-26, tested on 2026-27."""
import base,numpy as np,json
from scipy.stats import norm
from wp import prep,form,fit,ll,boot
D={}
for s in ('2025-26','2026-27'):
    d=prep(s); g=base.games(s).set_index('gid'); d['line_mu']=d.mu; d['mu']=d.gid.map(g.ours); print(s,'games',d.gid.nunique(),'without our prediction',d[d.mu.isna()].gid.nunique()); D[s]=d[d.mu.notna()]
tr,te=D['2025-26'],D['2026-27']; q=fit(tr); q1=fit(tr.assign(mu=tr.line_mu)); print('ours',q.round(4),'line',q1.round(4))
m,t,h,y,w=te.m.values.astype(float),te.left.values.astype(float),2.*te.home.values-1,te.win.values,te.w.values
P={'ours':form(q,m,t,h,te.mu.values),'line':form(q1,m,t,h,te.line_mu.values),'ours, short formula':form([q[0],q[1],q[2],q[3],q[4],0],m,t,h,te.mu.values),'textbook':norm.cdf((m+te.mu.values*t/2400)/np.sqrt(121*t/2400+.5)),'score and clock':form(fit(tr.assign(mu=0.),False),m,t,0*h,0*m)}
for k,p in P.items(): print(f'{k:22s}',*(np.average(ll(y,p)[z],weights=w[z]).round(4) for z in (t>=0,t<=300,t<=60)))
for k in ('line','textbook','score and clock'): print('gain over',k,boot(te.gid.values,ll(y,P[k]),ll(y,P['ours']),w))
for s,d in D.items():
    p=form(q,d.m.values.astype(float),d.left.values.astype(float),2.*d.home.values-1,d.mu.values); b=np.clip((p*10).astype(int),0,9); W=d.w.values; Y=d.win.values
    print(s,'said/happened',[(round(100*np.average(p[b==i],weights=W[b==i])),round(100*np.average(Y[b==i],weights=W[b==i]))) for i in range(10)])
    g=d.assign(p=p).groupby('gid').agg(mn=('p','min'),mx=('p','max'),y=('win','first'))
    for x in (.01,.05,.1): n=(g.mn<x).sum()+(g.mx>1-x).sum(); k=((g.mn<x)&(g.y==1)).sum()+((g.mx>1-x)&(g.y==0)).sum(); print('  fell under',x,n,'won',k,round(100*k/n,2))
json.dump({'q':[round(float(x),4) for x in q]},open('wp-ours.json','w'))
