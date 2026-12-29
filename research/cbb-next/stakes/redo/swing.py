import os,sys,json; sys.dont_write_bytecode=True; R='/home/user/western-conference-elitists/'; sys.path[:0]=[R+'pipeline/college']
import next_data as D, next_march as M, pandas as pd, numpy as np
def tell(x,nm):
    x=x[(x.now>=.2)&(x.now<=.8)]; g=x.groupby('team'); print(nm,'teams',g.ngroups,'mean swing',round(100*g.d.mean().mean(),1),'typical smallest',round(100*g.d.min().mean(),1),'biggest',round(100*g.d.max().mean(),1),'| expected move, smallest and biggest',round(100*g.move.min().mean(),1),round(100*g.move.max().mean(),1))
o=pd.read_pickle('/tmp/w/stakes/now_long.pkl'); tell(o[o.ok] if 'ok' in o else o,'old (ok only)'); tell(o,'old (all)')
got={}; real=M.simulate
def spy(*a,**k): got['r']=real(*a,**k); return got['r']
M.simulate=spy; g,_=M.coming(json.load(open('/tmp/nightly/sched.json')),D.NOW,'2026-12-29'); doc=M.docs(D.NOW,'2026-12-29',g)
f=D.load('/tmp/nightly/final/march.json.gz'); print('same March file as the one to be published:',D.pack(f)==D.pack(doc['march']))
t,_,_,more=got['r']; q=more['games']; L=[]
for s,(a,b) in enumerate((('home','away'),('away','home'))):
    p=more['home'] if s==0 else 1-more['home']; now=q[a].map(t.inn).values; both=more['won']['inn'][:,s]; w,l=both/p,(now-both)/(1-p); L.append(pd.DataFrame(dict(gid=q.gid,team=q[a],p=p,now=now,d=w-l,move=2*p*(1-p)*(w-l))))
x=pd.concat(L); k=np.minimum(x.p,1-x.p)>=.01; tell(x[k],'new (ok only)'); tell(x,'new (all)')
for v,d in (('old','old/'),('new','')):
    z=pd.read_pickle(f'/tmp/nightly/redo/{d}past_long.pkl'); z['team']=z.season+z.team; tell(z[np.minimum(z.p,1-z.p)>=.01],f'{v}, eight past seasons')
