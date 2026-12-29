"""Is my lead safe? What happened to every leader at 13 times on the clock, 2025-26 and 2026-27 to Dec 23 or later -> public/cbb/next/lead.json.gz.
Counted from next_wild.states (the site's own files). Run from anywhere; the formula is next_wild.Q."""
import os,sys
R=os.path.abspath(os.path.join(os.path.dirname(__file__),'../../..')); sys.path.insert(0,R+'/pipeline/college')
import next_wild as W, next_data as D, numpy as np, pandas as pd
AT=[1200,900,720,600,480,360,300,240,180,120,90,60,30]; o=[]
for s in ('2025-26','2026-27'):
    d=W.states(s); d=d[d.period<=2]
    for t in AT:
        x=d[d.left>=t].groupby('gid').tail(1); x=x[x.m!=0]; o.append(pd.DataFrame({'t':t,'lead':x.m.abs(),'won':(np.sign(x.m)==np.sign(x.fin)).astype(int),'mu':x.mu*np.sign(x.m)}))
o=pd.concat(o); g=o[o.lead<=25].groupby(['t','lead']).won.agg(['size','sum']).reset_index()
rows=[[int(a),int(b),int(n),int(k)] for a,b,n,k in g.values]
last=D.logs('2026-27').query('non_d1==0').date.max().date().isoformat()
open(R+'/public/cbb/next/lead.json.gz','wb').write(D.pack(dict(through=last,seasons=['2025-26','2026-27'],q=W.Q,cols=['left','lead','teams','won'],rows=rows)))
f=lambda t,l,mu=0:float(W.chance(np.array(float(l)),np.array(float(t)),0,mu))
for t,l in ((1200,10),(600,10),(300,10),(300,5),(120,5),(60,3)): q=o[(o.t==t)&(o.lead==l)]; print(l,'up',t,'left: even',round(100*f(t,l),1),'said for these games',round(100*np.mean([f(t,l,v) for v in q.mu]),1),'won',int(q.won.sum()),'of',len(q),round(100*q.won.mean(),1))
b=o.assign(p=[f(t,l,v) for t,l,v in zip(o.t,o.lead,o.mu)]); b['k']=pd.cut(b.p,[0,.5,.6,.7,.8,.9,.95,.99,1]); print(b.groupby('k',observed=True).agg(n=('won','size'),said=('p','mean'),won=('won','mean')).round(3))
